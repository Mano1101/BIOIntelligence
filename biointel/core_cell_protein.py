"""Fetch a protein from a database and place it in the cell.

Two things make this more than a wrapper around an HTTP call.

The raw response is kept, separately from the parsed one. A parser is a guess
about a schema, and schemas change; keeping the bytes that were actually
returned, with the URL, the status and a hash, means a result can be checked
later against what the database really said rather than against what this
build understood. It is also what makes offline work honest: a cached answer
is shown as cached, with the date it was fetched, and never as fresh.

And nothing is merged. A protein at the plasma membrane and in the nucleus is
ordinary biology. Two sources disagreeing about where it is, or one source
asserting a location from an experiment while another predicts it from
sequence, are different claims and stay visibly different.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from . import core_cell_locations as locations
from . import core_db_links as links

#: Where raw responses are cached. Beside the project data, not in the
#: installation folder, so an update does not discard them.
CACHE_FOLDER = "cell_view_cache"

#: How long a cached response is treated as current before a refetch is
#: preferred. A subcellular location does not change weekly; the point of the
#: window is to notice a database release, not to chase one.
CACHE_DAYS = 30

USER_AGENT_NOTE = ("Requests carry the application's own user agent and "
                   "version, as the public services ask.")


def cache_folder() -> Path:
    """The cache folder, honouring the data-folder choice made at install."""
    override = os.environ.get("BIOINTELLIGENCE_DATA_DIR", "").strip()
    base = Path(override).expanduser() if override else (
        Path.home() / "BIOINTELLIGENCE Data")
    folder = base / CACHE_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _cache_path(url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]
    return cache_folder() / f"{digest}.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch_json(url: str, offline: bool = False, refresh: bool = False,
               timeout: int = 25) -> dict:
    """Fetch a URL, or return what was cached for it, saying which happened.

    The envelope that comes back always carries where the data came from and
    when, because a figure in a report is only checkable if that travels with
    it.
    """
    path = _cache_path(url)
    cached = None
    if path.is_file():
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            cached = None

    if offline or (cached and not refresh and _fresh(cached)):
        if cached:
            return {**cached, "from_cache": True,
                    "note": f"Cached on {cached.get('retrieved', 'an unknown date')}."}
        if offline:
            return {"ok": False, "from_cache": False, "url": url,
                    "status": None, "data": None, "retrieved": None,
                    "error": "Offline, and this record is not in the cache."}

    from .core_protein import _http_json          # one HTTP client, not two

    started = time.monotonic()
    try:
        data = _http_json(url, timeout=timeout)
        payload = {
            "ok": True, "url": url, "status": 200, "data": data,
            "retrieved": _now(),
            "seconds": round(time.monotonic() - started, 2),
            "sha256": hashlib.sha256(
                json.dumps(data, sort_keys=True, default=str).encode()
            ).hexdigest(),
        }
        try:
            path.write_text(json.dumps(payload, default=str), encoding="utf-8")
        except OSError:
            pass
        return {**payload, "from_cache": False}
    except Exception as error:
        if cached:
            return {**cached, "from_cache": True,
                    "error": f"{type(error).__name__}: {error}",
                    "note": (f"The request failed, so the copy cached on "
                             f"{cached.get('retrieved')} is shown instead.")}
        return {"ok": False, "from_cache": False, "url": url, "status": None,
                "data": None, "retrieved": None,
                "error": f"{type(error).__name__}: {error}"}


def _fresh(cached: dict) -> bool:
    stamp = cached.get("retrieved")
    if not stamp:
        return False
    try:
        when = datetime.fromisoformat(stamp)
    except ValueError:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - when).days < CACHE_DAYS


# ------------------------------------------------------------- UniProt

def parse_uniprot_locations(entry: dict, source_url: str = "",
                            retrieved: str = "") -> tuple[list, list]:
    """Read the subcellular locations out of a UniProt entry.

    Returns the placements it could map and the raw strings it could not. The
    second list is the honest half: a location this build does not recognise
    is named rather than dropped, so the gap is visible instead of looking
    like the protein simply has fewer locations.
    """
    placed, unmatched = [], []
    topology = _topology(entry)
    for comment in entry.get("comments", []) or []:
        if comment.get("commentType") != "SUBCELLULAR LOCATION":
            continue
        for item in comment.get("subcellularLocations", []) or []:
            holder = item.get("location") or {}
            stated = str(holder.get("value", "")).strip()
            if not stated:
                continue
            site = locations.match_location(stated)
            codes = [e.get("evidenceCode") for e in holder.get("evidences", []) or []]
            if site is None:
                unmatched.append({
                    "stated_as": stated,
                    "evidence": locations.classify_evidence(codes),
                    "why": ("This build's compartment table has no entry for "
                            "this location, so it is reported rather than "
                            "placed somewhere approximate."),
                })
                continue
            placed.append(locations.Placement(
                site=site, stated_as=stated, source="UniProt",
                source_url=source_url,
                evidence=locations.classify_evidence(codes),
                topology=topology, retrieved=retrieved))
    return placed, unmatched


def _topology(entry: dict) -> str:
    """Whether the protein crosses the membrane, sits on it, or is soluble."""
    kinds = {f.get("type") for f in entry.get("features", []) or []}
    if "Transmembrane" in kinds:
        count = sum(1 for f in entry.get("features", []) or []
                    if f.get("type") == "Transmembrane")
        return f"transmembrane ({count} predicted span"\
               f"{'s' if count != 1 else ''})"
    if "Intramembrane" in kinds:
        return "intramembrane"
    if "Signal" in kinds:
        return "carries a signal peptide"
    if "Lipidation" in kinds:
        return "lipid-anchored"
    return "soluble or peripheral (no membrane span annotated)"


def protein_card(accession: str, offline: bool = False,
                 refresh: bool = False) -> dict:
    """Everything this application can say about one protein, with sources.

    The card is deliberately shallow: it reports what UniProt holds and links
    out for the rest. Pulling six databases into one card would take six times
    as long to fail and would bury which statement came from where.
    """
    reference = links.resolve_identifier(accession)[0] if not str(
        accession).startswith("http") else links.resolve_url(accession)
    if reference.source not in ("uniprot", "alphafold"):
        raise ValueError(
            f"{accession} resolves to {reference.source_name}, not UniProt. "
            "A protein card needs a UniProt accession or a UniProt link.")
    api = f"https://rest.uniprot.org/uniprotkb/{reference.identifier}.json"
    answer = fetch_json(api, offline=offline, refresh=refresh)
    if not answer.get("ok") or not answer.get("data"):
        return {"ok": False, "accession": reference.identifier,
                "source_url": api, "error": answer.get("error", "no data"),
                "from_cache": answer.get("from_cache", False),
                "method": "UniProt REST entry fetch.",
                "limitations": "Nothing was retrieved, so nothing is shown. "
                               "This is not evidence that the protein has no "
                               "recorded location."}
    entry = answer["data"]
    placed, unmatched = parse_uniprot_locations(
        entry, source_url=reference.page_url, retrieved=answer.get("retrieved", ""))

    reviewed = str(entry.get("entryType", "")).lower()
    # "unreviewed" contains "reviewed", so a substring test the obvious way
    # round labels every TrEMBL entry as curated -- an automatic annotation
    # presented as a curator's judgement. Exclude the negative form first.
    is_reviewed = ("swiss-prot" in reviewed
                   or ("reviewed" in reviewed and "unreviewed" not in reviewed))
    sequence = entry.get("sequence", {}) or {}
    genes = [g.get("geneName", {}).get("value") for g in entry.get("genes", []) or []]
    protein_name = (entry.get("proteinDescription", {})
                    .get("recommendedName", {}).get("fullName", {})
                    .get("value", ""))

    card = {
        "ok": True,
        "accession": entry.get("primaryAccession", reference.identifier),
        "name": protein_name or reference.identifier,
        "genes": [g for g in genes if g],
        "organism": (entry.get("organism", {}) or {}).get("scientificName", ""),
        "reviewed": is_reviewed,
        "entry_type": entry.get("entryType", ""),
        "length": sequence.get("length"),
        "mass_da": sequence.get("molWeight"),
        "topology": _topology(entry),
        "function": _function_text(entry),
        "domains": _features(entry, {"Domain", "Region", "Zinc finger",
                                     "Repeat", "Coiled coil"}),
        "ptms": _features(entry, {"Modified residue", "Glycosylation",
                                  "Disulfide bond", "Lipidation",
                                  "Cross-link"}),
        "locations": locations.summarise(placed),
        "locations_not_recognised": unmatched,
        "source": "UniProt",
        "source_url": reference.page_url,
        "api_url": api,
        "licence": reference.licence,
        "retrieved": answer.get("retrieved"),
        "from_cache": answer.get("from_cache", False),
        "response_sha256": answer.get("sha256"),
        "links": _outward_links(entry, reference.identifier, genes),
        "method": (
            "One UniProt REST entry, parsed for subcellular location, "
            "topology, function and features. Locations are mapped to cell "
            "compartments through the GO-identified synonym table in "
            "core_cell_locations and each carries the evidence code UniProt "
            "attributed to it. " + USER_AGENT_NOTE),
        "limitations": (
            ("This is an unreviewed (TrEMBL) entry: much of its annotation is "
             "produced automatically and should be read as predicted."
             if not is_reviewed else
             "This is a reviewed (Swiss-Prot) entry, which means a curator "
             "has been over it; individual statements still carry their own "
             "evidence codes and some of those are predictions.")
            + " Locations are what UniProt records across the organisms and "
            "cell types that were studied, not a measurement in any "
            "particular cell. Nothing here is experimental confirmation of a "
            "location in the user's own system."),
        "reference": locations.reference() + [
            {"what": "the entry itself",
             "citation": f"UniProt entry {reference.identifier}, retrieved "
                         f"{answer.get('retrieved')}, {reference.licence}.",
             "doi": "10.1093/nar/gkac1052"}],
    }
    return card


def _function_text(entry: dict) -> str:
    for comment in entry.get("comments", []) or []:
        if comment.get("commentType") == "FUNCTION":
            for text in comment.get("texts", []) or []:
                value = str(text.get("value", "")).strip()
                if value:
                    return value
    return ""


def _features(entry: dict, kinds: set[str]) -> list[dict]:
    out = []
    for feature in entry.get("features", []) or []:
        if feature.get("type") not in kinds:
            continue
        where = feature.get("location", {}) or {}
        out.append({
            "type": feature.get("type"),
            "description": feature.get("description", ""),
            "start": (where.get("start", {}) or {}).get("value"),
            "end": (where.get("end", {}) or {}).get("value"),
        })
    return out[:60]


def _outward_links(entry: dict, accession: str, genes: list) -> list[dict]:
    """Where to go next, as real addresses rather than names of databases."""
    out = [
        {"what": "UniProt entry", "url":
            f"https://www.uniprot.org/uniprotkb/{accession}/entry"},
        {"what": "AlphaFold predicted structure (predicted, not experimental)",
         "url": f"https://alphafold.ebi.ac.uk/entry/{accession}"},
        {"what": "InterPro domains",
         "url": f"https://www.ebi.ac.uk/interpro/protein/UniProt/{accession}/"},
        {"what": "Europe PMC literature",
         "url": f"https://europepmc.org/search?query={accession}"},
    ]
    pdbs = sorted({x.get("id") for x in entry.get("uniProtKBCrossReferences", []) or []
                   if x.get("database") == "PDB" and x.get("id")})
    if pdbs:
        out.append({"what": f"experimental structures ({len(pdbs)} in the PDB)",
                    "url": f"https://www.rcsb.org/structure/{pdbs[0]}",
                    "all": pdbs[:25]})
    ensembl = sorted({x.get("id") for x in entry.get("uniProtKBCrossReferences", []) or []
                      if x.get("database") == "Ensembl" and x.get("id")})
    gene_ids = sorted({p.get("value") for x in entry.get("uniProtKBCrossReferences", []) or []
                       if x.get("database") == "Ensembl"
                       for p in (x.get("properties") or [])
                       if p.get("key") == "GeneId" and p.get("value")})
    base_gene = (gene_ids[0].split(".")[0] if gene_ids else "")
    if base_gene:
        out.append({"what": "Human Protein Atlas subcellular location",
                    "url": f"https://www.proteinatlas.org/{base_gene}"})
        out.append({"what": "Open Targets (research context, not diagnosis)",
                    "url": f"https://platform.opentargets.org/target/{base_gene}"})
    elif ensembl:
        out.append({"what": "Ensembl", "url":
                    f"https://www.ensembl.org/id/{ensembl[0]}"})
    if genes and genes[0]:
        out.append({"what": "STRING interaction network",
                    "url": f"https://string-db.org/network/{genes[0]}"})
        out.append({"what": "Reactome pathways",
                    "url": f"https://reactome.org/content/query?q={genes[0]}"})
    return out


def locate(query: str, offline: bool = False, refresh: bool = False) -> dict:
    """Place whatever the user typed: a gene symbol, an accession, or a link.

    A gene symbol is not an accession, so it is searched rather than fetched,
    and the search is reported: a symbol can name different proteins in
    different organisms, and silently taking the first hit would hide that.
    """
    text = (query or "").strip()
    if not text:
        raise ValueError("Nothing was given to look up.")

    if text.startswith("http") or "/" in text:
        reference = links.resolve_url(text)
        if reference.source not in ("uniprot", "alphafold"):
            return {"ok": False, "query": text,
                    "error": (f"That link points at {reference.source_name}. "
                              "The cell map places proteins, so it needs a "
                              "UniProt entry; open the protein's UniProt page "
                              "and paste that instead."),
                    "page_url": reference.page_url,
                    "method": "Link resolved through the database allowlist.",
                    "limitations": "No protein was placed."}
        card = protein_card(reference.identifier, offline, refresh)
        card["query"] = text
        return card

    try:
        candidates = links.resolve_identifier(text)
    except links.UnsupportedLink:
        candidates = []
    accession = next((c.identifier for c in candidates
                      if c.source == "uniprot"), "")
    if accession:
        card = protein_card(accession, offline, refresh)
        card["query"] = text
        return card

    search = links.gene_symbol_query(text)
    answer = fetch_json(search.api_url, offline=offline, refresh=refresh)
    results = ((answer.get("data") or {}).get("results")
               if isinstance(answer.get("data"), dict) else None) or []
    if not results:
        return {"ok": False, "query": text, "api_url": search.api_url,
                "error": (answer.get("error")
                          or f"UniProt returned no reviewed human entry for "
                             f"the gene symbol {text!r}. Try the accession, "
                             "or paste the UniProt page link."),
                "from_cache": answer.get("from_cache", False),
                "method": "UniProt gene-symbol search, reviewed entries only.",
                "limitations": ("A symbol that returns nothing here may still "
                                "exist in another organism or as an "
                                "unreviewed entry.")}
    first = results[0].get("primaryAccession")
    card = protein_card(first, offline, refresh)
    card["query"] = text
    card["searched_as"] = {
        "gene_symbol": text,
        "api_url": search.api_url,
        "matched": first,
        "other_matches": [r.get("primaryAccession") for r in results[1:5]],
        "note": search.note,
    }
    return card


def _read_identifier_column(path: str) -> tuple[list[str], str]:
    """Pull the gene or accession column out of a table.

    The column is found by its heading where there is one the file names, and
    otherwise the first column is used and the report says so -- rather than
    guessing which of several columns holds identifiers.
    """
    suffix = Path(path).suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        sheet = load_workbook(path, read_only=True, data_only=True).active
        rows = [[("" if cell is None else str(cell)) for cell in row]
                for row in sheet.iter_rows(values_only=True)]
    else:
        import csv
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
        except csv.Error:
            dialect = csv.excel_tab if "\t" in sample else csv.excel
        rows = list(csv.reader(text.splitlines(), dialect))
    if not rows:
        raise ValueError(f"{Path(path).name} has no rows.")

    wanted = ("gene", "symbol", "gene_symbol", "genes", "accession",
              "uniprot", "protein", "id", "uniprot_id", "gene_name")
    header = [str(cell).strip().lower() for cell in rows[0]]
    index, how = 0, ""
    for position, name in enumerate(header):
        if name in wanted:
            index, how = position, f"the column headed {rows[0][position]!r}"
            break
    body = rows[1:] if how else rows
    if not how:
        how = ("the first column, because no heading named a gene or "
               "accession column")
    values, seen = [], set()
    for row in body:
        if index >= len(row):
            continue
        value = str(row[index]).strip()
        if value and value.lower() not in seen:
            seen.add(value.lower())
            values.append(value)
    return values, how


def overlay_list(path: str, offline: bool = False, limit: int = 120) -> dict:
    """Place a list of genes or proteins on the cell, counting per compartment.

    This is the overlay a differential-expression or proteomics result turns
    into: which compartments the hits sit in. It counts placements, which is
    not the same as counting proteins -- a protein in three compartments is
    counted in all three, because dividing it between them would invent a
    distribution the data does not have.
    """
    identifiers, how = _read_identifier_column(path)
    requested = len(identifiers)
    truncated = identifiers[:limit]
    per_compartment: dict[str, int] = {}
    per_site: dict[str, int] = {}
    placed, not_found, unmatched = 0, [], []

    for value in truncated:
        try:
            card = locate(value, offline=offline)
        except Exception as error:
            not_found.append({"identifier": value, "why": str(error)[:160]})
            continue
        if not card.get("ok"):
            not_found.append({"identifier": value,
                              "why": str(card.get("error", ""))[:160]})
            continue
        rows = card["locations"]["placements"]
        if not rows:
            not_found.append({"identifier": value,
                              "why": "no subcellular location recorded"})
            continue
        placed += 1
        for row in rows:
            per_compartment[row["compartment"]] = \
                per_compartment.get(row["compartment"], 0) + 1
            per_site[row["site"]] = per_site.get(row["site"], 0) + 1
        for entry in card.get("locations_not_recognised", []):
            unmatched.append({"identifier": value,
                              "stated_as": entry["stated_as"]})

    ranked = sorted(per_site.items(), key=lambda item: -item[1])
    heaviest = (f"Most placements: {ranked[0][0]} ({ranked[0][1]})."
                if ranked else "No placements.")
    return {
        "file": str(path),
        "identifier_column": how,
        "requested": requested,
        "looked_up": len(truncated),
        "placed": placed,
        "per_compartment": per_compartment,
        "per_site": per_site,
        "ranked_sites": ranked,
        "heaviest": heaviest,
        "not_found": not_found,
        "unmatched_locations": unmatched,
        "method": (
            f"Identifiers were read from {how}. Each was placed through the "
            "same UniProt lookup the single-protein view uses, and "
            "placements were counted per compartment."
            + (f" Only the first {limit} were looked up, of {requested}."
               if requested > limit else "")),
        "limitations": (
            "Placements are counted, not proteins: a protein recorded in "
            "three compartments contributes to all three, because splitting "
            "it between them would invent a distribution the annotation does "
            "not contain. A compartment with many placements may simply be "
            "one that is better annotated — UniProt's coverage is uneven, "
            "and this is not an enrichment test. Identifiers that could not "
            "be resolved are listed rather than dropped silently."),
    }
