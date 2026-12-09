"""The species registry: which organisms the blueprint can be built for.

An extensible list, stored as JSON in the user's data folder so that adding a
species does not need a new build. Each record says what the organism is
called, what its NCBI taxon ID is, what Ensembl calls it, and — crucially —
**which data tiers actually exist for it**, rather than implying that every
feature works for every organism.

Two deliberate decisions about honesty:

**No UniProt proteome ID is hard-coded.** A proteome accession is a database
record, and this module was written in an environment with no access to
UniProt, so any accession written in by hand would be a recollection
presented as a fact. Instead ``proteome_id`` starts empty and
:func:`resolve_proteome` asks UniProt for it on a connected machine, after
which it is cached. An empty proteome ID is shown as "not resolved yet", never
as a guess.

**Measured expression is recorded per organism, not assumed.** The CELLxGENE
Census holds human and mouse only. The Human Protein Atlas is human, with a
mouse and pig brain section limited to one-to-one orthologues. So for rat,
rabbit, guinea pig and everything else, the expression tier is *unavailable* —
and the registry says so, so the interface can grey the panel out rather than
show an ortholog number in a column headed "expression".
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

REGISTRY_FILE = "species_registry.json"
SCHEMA = 1

#: Resources that hold *measured* expression, and the organisms they cover.
#: Everything not listed here has no measured source, which is the normal
#: case rather than the exception.
MEASURED_EXPRESSION = {
    "census": ("human", "mouse"),
    #: HPA's non-human data is the Brain Atlas only, for one-to-one
    #: orthologues, so it is not a general expression source for mouse or pig
    #: and is not listed as one.
    "hpa": ("human",),
}


@dataclass
class Species:
    """One organism and what can honestly be shown for it."""

    key: str
    common_name: str
    scientific_name: str
    taxon_id: int
    #: What Ensembl calls it in a REST path, e.g. ``homo_sapiens``.
    ensembl_name: str
    #: Filled by resolve_proteome(); empty means "not resolved yet".
    proteome_id: str = ""
    #: True once the taxon ID and Ensembl name have been confirmed against
    #: the live resources. False means the values are this build's best
    #: knowledge and have not been checked.
    verified: bool = False
    #: Where this record came from: "built in" or "added by user".
    origin: str = "built in"
    note: str = ""

    def measured_sources(self) -> list[str]:
        return sorted(key for key, organisms in MEASURED_EXPRESSION.items()
                      if self.key in organisms)

    def has_measured_expression(self) -> bool:
        return bool(self.measured_sources())

    def tiers(self) -> dict:
        """Which tiers exist for this organism, and why.

        This is the function the interface asks before drawing a panel, so
        that an unavailable tier is a greyed panel with a reason rather than
        an empty table a user reads as "nothing is expressed here".
        """
        measured = self.measured_sources()
        return {
            "A_measured": {
                "available": bool(measured),
                "sources": measured,
                "why": (f"measured single-cell expression from "
                        f"{', '.join(measured)}" if measured else
                        "no resource in this build holds measured single-cell "
                        "expression for this organism"),
            },
            "B_curated": {
                # UniProt and GO cover essentially all of these organisms,
                # though the proportion of *reviewed* entries varies enormously
                # and is a per-species question this build measures rather
                # than assumes.
                "available": True,
                "sources": (["uniprot", "go", "reactome", "hpa"]
                            if self.key == "human" else ["uniprot", "go"]),
                "why": ("curated annotation; the share that is reviewed "
                        "rather than automatic varies by organism and is "
                        "reported per query, not assumed"),
            },
            "C_inferred": {
                "available": self.key != "human",
                "sources": ["ensembl"] if self.key != "human" else [],
                "why": ("ortholog transfer from a better-annotated organism, "
                        "carrying the ortholog type and confidence"
                        if self.key != "human" else
                        "human is the reference; nothing is transferred to it"),
            },
        }

    def as_dict(self) -> dict:
        return asdict(self)


#: The organisms this build knows about. Taxon IDs and Ensembl names are this
#: build's knowledge and are marked unverified until confirmed against the
#: live resources by verify(); nothing here is presented as checked.
BUILT_IN: tuple[Species, ...] = (
    Species("human", "Human", "Homo sapiens", 9606, "homo_sapiens",
            note="The reference organism for every curated resource here."),
    Species("mouse", "Mouse", "Mus musculus", 10090, "mus_musculus",
            note="The only other organism with measured Census expression."),
    Species("rat", "Rat", "Rattus norvegicus", 10116, "rattus_norvegicus",
            note="No measured single-cell expression source in this build."),
    Species("rabbit", "Rabbit", "Oryctolagus cuniculus", 9986,
            "oryctolagus_cuniculus",
            note=("No measured expression source, and a largely unreviewed "
                  "UniProt proteome: most annotation will be automatic.")),
    Species("guinea_pig", "Guinea pig", "Cavia porcellus", 10141,
            "cavia_porcellus",
            note=("No measured expression source, and a largely unreviewed "
                  "UniProt proteome: most annotation will be automatic.")),
    Species("pig", "Pig", "Sus scrofa", 9823, "sus_scrofa"),
    Species("dog", "Dog", "Canis lupus familiaris", 9615,
            "canis_lupus_familiaris"),
    Species("macaque", "Rhesus macaque", "Macaca mulatta", 9544,
            "macaca_mulatta"),
    Species("zebrafish", "Zebrafish", "Danio rerio", 7955, "danio_rerio"),
)


def registry_path() -> Path:
    override = os.environ.get("BIOINTELLIGENCE_DATA_DIR", "").strip()
    base = Path(override).expanduser() if override else (
        Path.home() / "BIOINTELLIGENCE Data")
    base.mkdir(parents=True, exist_ok=True)
    return base / REGISTRY_FILE


def load() -> dict[str, Species]:
    """Every known species: the built-in ones, plus anything the user added.

    A user record with the same key as a built-in one wins, so a corrected
    taxon ID or a resolved proteome accession survives an update.
    """
    found = {item.key: Species(**item.as_dict()) for item in BUILT_IN}
    path = registry_path()
    if not path.is_file():
        return found
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return found
    if int(held.get("schema", 0)) != SCHEMA:
        return found
    for row in held.get("species", []):
        try:
            item = Species(
                key=str(row["key"]), common_name=str(row["common_name"]),
                scientific_name=str(row["scientific_name"]),
                taxon_id=int(row["taxon_id"]),
                ensembl_name=str(row.get("ensembl_name", "")),
                proteome_id=str(row.get("proteome_id", "")),
                verified=bool(row.get("verified", False)),
                origin=str(row.get("origin", "added by user")),
                note=str(row.get("note", "")))
        except (KeyError, TypeError, ValueError):
            continue        # one bad row must not lose the rest
        found[item.key] = item
    return found


def save(items: dict[str, Species]) -> Path:
    """Write the registry. Only records that differ from a built-in are kept.

    Writing the built-ins back would freeze them: a later build that corrects
    an Ensembl name would be overridden by the stale copy on disk.
    """
    defaults = {item.key: item.as_dict() for item in BUILT_IN}
    keep = [item.as_dict() for key, item in sorted(items.items())
            if defaults.get(key) != item.as_dict()]
    path = registry_path()
    temporary = path.with_suffix(".part")
    temporary.write_text(json.dumps({"schema": SCHEMA, "species": keep},
                                    indent=2), encoding="utf-8")
    temporary.replace(path)
    return path


def get(key: str) -> Species:
    items = load()
    text = (key or "").strip().lower().replace(" ", "_").replace("-", "_")
    if text in items:
        return items[text]
    for item in items.values():
        if text in (item.common_name.lower().replace(" ", "_"),
                    item.scientific_name.lower().replace(" ", "_"),
                    item.ensembl_name.lower()):
            return item
        if text.isdigit() and int(text) == item.taxon_id:
            return item
    raise KeyError(
        f"{key!r} is not a known species. Known: "
        f"{', '.join(sorted(items))}. Add one with add_species().")


def add_species(key: str, common_name: str, scientific_name: str,
                taxon_id: int, ensembl_name: str = "",
                note: str = "") -> Species:
    """Add an organism the build does not ship.

    Nothing is validated against the live resources here, because this has to
    work offline. The record is marked unverified, and :func:`verify` is what
    confirms it later. A species whose Ensembl name is wrong will simply
    return no orthologs, with the error naming the species rather than
    silently producing nothing.
    """
    text = (key or "").strip().lower().replace(" ", "_").replace("-", "_")
    if not text:
        raise ValueError("A species needs a short key, such as 'ferret'.")
    if not scientific_name.strip():
        raise ValueError("A species needs its scientific name.")
    try:
        taxon = int(taxon_id)
    except (TypeError, ValueError):
        raise ValueError("The NCBI taxon ID has to be a number.") from None
    if taxon <= 0:
        raise ValueError("The NCBI taxon ID has to be a positive number.")

    items = load()
    item = Species(
        key=text, common_name=common_name.strip() or scientific_name.strip(),
        scientific_name=scientific_name.strip(), taxon_id=taxon,
        ensembl_name=(ensembl_name.strip().lower().replace(" ", "_")
                      or scientific_name.strip().lower().replace(" ", "_")),
        verified=False, origin="added by user", note=note.strip())
    items[item.key] = item
    save(items)
    return item


def remove_species(key: str) -> bool:
    """Remove a user-added species. A built-in one cannot be removed."""
    items = load()
    item = items.get(key)
    if item is None:
        return False
    if item.origin == "built in" and key in {b.key for b in BUILT_IN}:
        raise ValueError(
            f"{item.common_name} ships with the application and cannot be "
            f"removed. It can be corrected with add_species() instead.")
    del items[key]
    save(items)
    return True


def resolve_proteome(key: str, *, offline: bool = False,
                     fetcher: Any = None) -> dict:
    """Ask UniProt for this organism's reference proteome accession.

    Returns a report rather than a bare string, because "we could not ask" and
    "UniProt has no reference proteome for this organism" are different
    answers and the interface has to show which one happened.
    """
    item = get(key)
    if item.proteome_id:
        return {"ok": True, "species": item.key,
                "proteome_id": item.proteome_id, "from": "registry",
                "note": "already resolved and stored."}

    url = (f"https://rest.uniprot.org/proteomes/search"
           f"?query=organism_id:{item.taxon_id}+AND+proteome_type:1"
           f"&fields=upid,organism_id,proteome_type&format=json&size=5")

    from . import core_cache as cache
    cached = cache.read(url, allow_stale=offline)
    envelope = None
    if cached is not None:
        envelope = {"data": cached.data, "release": cached.release,
                    "cached": cached}
    elif offline:
        return {"ok": False, "species": item.key, "proteome_id": "",
                "from": "cache",
                "error": ("Offline, and this organism's proteome accession is "
                          "not in the cache. It is unresolved, not absent.")}
    else:
        from . import core_resources as resources
        call = fetcher or resources.fetch_json
        try:
            envelope = call(url)
        except resources.ResourceError as error:
            return {"ok": False, "species": item.key, "proteome_id": "",
                    "from": "uniprot", "error": str(error),
                    "kind": getattr(error, "kind", "refused")}
        cache.write(url, envelope.get("data"), resource="uniprot",
                    release=envelope.get("release", ""))

    data = (envelope or {}).get("data") or {}
    results = data.get("results") or []
    if not results:
        return {"ok": False, "species": item.key, "proteome_id": "",
                "from": "uniprot",
                "error": (f"UniProt lists no reference proteome for "
                          f"{item.scientific_name} (taxon {item.taxon_id}). "
                          f"Curated annotation may still exist for individual "
                          f"proteins.")}
    accession = str(results[0].get("id") or results[0].get("upid") or "")
    if not accession:
        return {"ok": False, "species": item.key, "proteome_id": "",
                "from": "uniprot",
                "error": ("UniProt answered, but not in the shape this build "
                          "reads. The proteome accession is unresolved; this "
                          "is an API change, not a missing proteome.")}

    items = load()
    stored = items[item.key]
    items[item.key] = Species(**dict(stored.as_dict(),
                                     proteome_id=accession))
    save(items)
    return {"ok": True, "species": item.key, "proteome_id": accession,
            "from": "uniprot",
            "release": (envelope or {}).get("release", ""),
            "note": "resolved from UniProt and stored in the registry."}


def verify(key: str, *, fetcher: Any = None) -> dict:
    """Confirm an organism's Ensembl name against Ensembl's own species list.

    Until this runs, a record's taxon ID and Ensembl name are this build's
    knowledge, not a checked fact, and ``verified`` stays False.
    """
    item = get(key)
    url = ("https://rest.ensembl.org/info/species"
           "?content-type=application/json")
    from . import core_cache as cache
    from . import core_resources as resources

    cached = cache.read(url)
    if cached is not None:
        data = cached.data
    else:
        call = fetcher or resources.fetch_json
        try:
            data = call(url).get("data")
        except resources.ResourceError as error:
            return {"ok": False, "species": item.key, "verified": False,
                    "error": str(error), "kind": getattr(error, "kind", "")}
        cache.write(url, data, resource="ensembl")

    listed = {str(row.get("name", "")).lower(): row
              for row in (data or {}).get("species", [])}
    row = listed.get(item.ensembl_name.lower())
    if row is None:
        close = sorted(name for name in listed
                       if item.scientific_name.split()[0].lower() in name)
        return {"ok": False, "species": item.key, "verified": False,
                "error": (f"Ensembl does not list {item.ensembl_name!r}. "
                          f"Ortholog lookups for {item.common_name} will "
                          f"return nothing until the name is corrected."),
                "did_you_mean": close[:5]}

    stated = row.get("taxon_id")
    mismatch = (stated is not None and str(stated) != str(item.taxon_id))
    items = load()
    items[item.key] = Species(**dict(items[item.key].as_dict(),
                                     verified=not mismatch))
    save(items)
    return {"ok": not mismatch, "species": item.key, "verified": not mismatch,
            "ensembl_name": item.ensembl_name,
            "ensembl_taxon_id": stated, "registry_taxon_id": item.taxon_id,
            "assembly": row.get("assembly"),
            "error": ("" if not mismatch else
                      f"Ensembl gives taxon {stated} for "
                      f"{item.ensembl_name}, but the registry says "
                      f"{item.taxon_id}. One of them is wrong; nothing is "
                      f"assumed until it is corrected.")}


def table() -> dict:
    """The registry as rows, for the species selector and the docs."""
    items = load()
    rows = []
    for item in sorted(items.values(), key=lambda s: (
            not s.has_measured_expression(), s.common_name)):
        tiers = item.tiers()
        rows.append({
            "key": item.key,
            "common_name": item.common_name,
            "scientific_name": item.scientific_name,
            "taxon_id": item.taxon_id,
            "ensembl_name": item.ensembl_name,
            "proteome_id": item.proteome_id or "not resolved yet",
            "verified": item.verified,
            "origin": item.origin,
            "measured_expression": tiers["A_measured"]["available"],
            "tier_summary": ("A, B" + (", C" if tiers["C_inferred"]["available"]
                                       else "")
                             if tiers["A_measured"]["available"]
                             else "B, C only — no measured expression"),
            "note": item.note,
        })
    measured = [row for row in rows if row["measured_expression"]]
    return {
        "species": rows,
        "total": len(rows),
        "with_measured_expression": len(measured),
        "method": ("An extensible registry. Built-in records can be "
                   "corrected and new organisms added without a new build; "
                   "user records are stored separately and survive updates."),
        "limitations": (
            f"Only {len(measured)} of {len(rows)} organisms have a measured "
            f"single-cell expression source in this build "
            f"({', '.join(row['common_name'] for row in measured)}), because "
            f"the CELLxGENE Census holds human and mouse only and the Human "
            f"Protein Atlas is human. For every other organism the expression "
            f"panel is unavailable and only curated annotation and ortholog "
            f"transfer are offered. Taxon IDs and Ensembl names are this "
            f"build's knowledge until verify() confirms them; proteome "
            f"accessions are never hard-coded and show as 'not resolved yet' "
            f"until UniProt is asked."),
    }
