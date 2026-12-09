"""The blueprint: (species × cell type) → compartments → proteins.

This is the layer that puts the others together, and the only place where a
fact from one resource is shown beside a fact from another. So it is where the
rules about not mixing them have to hold:

* every row carries the tier it was given by ``core_tiers``, and the tier is
  decided where the fact is read, not here;
* a protein list for a compartment is **curated annotation** (Tier B) with
  measured expression (Tier A) overlaid where it exists, in a separate column,
  never merged into one number;
* for an organism with no measured source, the expression column is
  unavailable (Tier D) or inferred (Tier C) — it is never filled from human;
* a per-session manifest records every query, resource, release and tier used,
  so an exported report can be checked rather than believed.

What a blueprint is not: a simulation. Nothing here models a cell. It is an
evidence-linked view of what databases record about one cell type, assembled
on demand and cached, with the gaps left visible.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from . import core_cell_locations as locations
from . import core_tiers as tiers
from .version import APP_VERSION

QUICKGO = "https://www.ebi.ac.uk/QuickGO/services"
#: How many annotated proteins to pull for one compartment at a time. A
#: compartment such as the cytoplasm has tens of thousands; a page is what
#: gets loaded, and the report says it was a page.
PAGE_SIZE = 100
MAX_PAGE_SIZE = 200


class BlueprintProblem(Exception):
    """A blueprint or one of its parts could not be assembled."""


# ---------------------------------------------------------------------------
# the manifest
# ---------------------------------------------------------------------------

@dataclass
class Manifest:
    """Everything a session asked, and of whom. Exported with the report."""

    species: str = ""
    cell_type: str = ""
    cell_type_label: str = ""
    tissue: str = ""
    app_version: str = APP_VERSION
    started: str = ""
    queries: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.started:
            self.started = _stamp()

    def record(self, *, what: str, resource: str, url: str = "",
               release: str = "", tier: str = "", from_cache: bool = False,
               rows: int = 0, note: str = "") -> None:
        self.queries.append({
            "what": what, "resource": resource, "url": url,
            "release": release or "unrecorded", "tier": tier or "-",
            "from_cache": from_cache, "rows": rows,
            "at": _stamp(), "note": note})

    def warn(self, text: str) -> None:
        if text and text not in self.warnings:
            self.warnings.append(text)

    def as_dict(self) -> dict:
        resources = sorted({row["resource"] for row in self.queries
                            if row["resource"]})
        used = sorted({row["tier"] for row in self.queries
                       if row["tier"] and row["tier"] != "-"})
        return {
            "application": f"BIOINTELLIGENCE {self.app_version}",
            "species": self.species,
            "cell_type": self.cell_type,
            "cell_type_label": self.cell_type_label,
            "tissue": self.tissue or "any",
            "started": self.started,
            "exported": _stamp(),
            "resources": resources,
            "releases": {row["resource"]: row["release"]
                         for row in self.queries if row["resource"]},
            "tiers_used": used,
            "queries": list(self.queries),
            "query_count": len(self.queries),
            "served_from_cache": sum(1 for row in self.queries
                                     if row["from_cache"]),
            "warnings": list(self.warnings),
            "ortholog_method": ("Ensembl Compara orthologues, type and "
                                "alignment identity retained"
                                if "ensembl" in resources else "not used"),
            "limitations": LIMITATIONS,
        }


def _stamp() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# proteins in a compartment
# ---------------------------------------------------------------------------

@dataclass
class ProteinRow:
    """One protein in one compartment, with where each part came from."""

    symbol: str
    accession: str = ""
    name: str = ""
    go_id: str = ""
    evidence_codes: tuple[str, ...] = ()
    #: The tier of the *annotation* that places it here.
    placement_tier: dict = field(default_factory=dict)
    #: The tier and value of its expression, if any resource has one.
    expression: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"symbol": self.symbol, "accession": self.accession,
                "name": self.name, "go_id": self.go_id,
                "evidence_codes": list(self.evidence_codes),
                "placement": self.placement_tier,
                "expression": self.expression}


def compartment_proteins(go_id: str, *, species: str = "human",
                         page: int = 1, page_size: int = PAGE_SIZE,
                         experimental_only: bool = False,
                         offline: bool = False,
                         manifest: Manifest | None = None,
                         fetcher: Callable[..., dict] | None = None) -> dict:
    """Proteins annotated to one GO Cellular Component, in one organism.

    Tier B: this is curated annotation, from GO, for this organism. It is not
    a measurement and it is not filtered by cell type — GO annotates proteins
    to compartments, not to cell types, and pretending otherwise would be the
    easiest wrong claim in the whole blueprint.
    """
    from urllib.parse import quote

    from . import core_cache as cache
    from . import core_resources as resources
    from . import core_species as species_registry

    site = locations.by_go(go_id)
    try:
        organism = species_registry.get(species)
    except KeyError as error:
        return {"ok": False, "proteins": [], "error": str(error)}

    size = max(1, min(int(page_size), MAX_PAGE_SIZE))
    url = (f"{QUICKGO}/annotation/search"
           f"?goId={quote(go_id)}&goUsage=descendants"
           f"&taxonId={organism.taxon_id}&taxonUsage=exact"
           f"&geneProductType=protein&limit={size}&page={max(1, int(page))}")
    if experimental_only:
        # GO's own grouping for experimental evidence. Narrowing here rather
        # than filtering afterwards keeps the page counts honest.
        url += "&evidenceCode=ECO:0000006&evidenceCodeUsage=descendants"

    held = cache.read(url, allow_stale=offline)
    if held is not None:
        data, release, cached = held.data, held.release, True
    elif offline:
        return {"ok": False, "proteins": [], "go_id": go_id,
                "error": ("Offline, and this compartment's protein list is "
                          "not in the cache. Nothing is shown; that is not "
                          "evidence the compartment is empty.")}
    else:
        call = fetcher or resources.fetch_json
        try:
            envelope = call(url)
        except resources.ResourceError as error:
            return {"ok": False, "proteins": [], "go_id": go_id,
                    "error": str(error), "kind": error.kind}
        data, release, cached = envelope.get("data"), envelope.get("release", ""), False
        cache.write(url, data, resource="go", release=release)

    if not isinstance(data, dict) or "results" not in data:
        return {"ok": False, "proteins": [], "go_id": go_id,
                "error": ("The GO annotation service answered in a shape this "
                          "build does not read. That is an API change, not an "
                          "empty compartment.")}

    grouped: dict[str, ProteinRow] = {}
    for row in data.get("results") or []:
        if not isinstance(row, dict):
            continue
        accession = str(row.get("geneProductId") or "").split(":")[-1]
        symbol = str(row.get("symbol") or "") or accession
        if not symbol:
            continue
        code = str(row.get("goEvidence") or row.get("evidenceCode") or "")
        existing = grouped.get(symbol)
        codes = tuple(sorted(set((existing.evidence_codes if existing else ())
                                 + ((code,) if code else ()))))
        grouped[symbol] = ProteinRow(
            symbol=symbol, accession=accession,
            name=str(row.get("name") or (existing.name if existing else "")),
            go_id=str(row.get("goId") or go_id),
            evidence_codes=codes,
            placement_tier=tiers.classify(
                "go", organism=organism.key,
                evidence_codes=codes).as_dict())

    found = sorted(grouped.values(), key=lambda item: item.symbol)
    total = int((data.get("pageInfo") or {}).get("total", len(found)) or
                len(found))

    if manifest is not None:
        manifest.record(what=f"proteins annotated to {go_id}", resource="go",
                        url=url, release=release, tier="B", from_cache=cached,
                        rows=len(found))
        if total > len(found):
            manifest.warn(
                f"{go_id}: {total} annotated proteins exist and {len(found)} "
                f"were loaded. The list shown is a page, not the compartment.")

    return {
        "ok": True, "go_id": go_id,
        "compartment": site.name if site is not None else "",
        "species": organism.key, "taxon_id": organism.taxon_id,
        "proteins": [item.as_dict() for item in found],
        "count": len(found), "total_available": total,
        "page": max(1, int(page)), "page_size": size,
        "is_a_page": total > len(found),
        "experimental_only": experimental_only,
        "release": release or "unrecorded",
        "from_cache": cached,
        "tier": "B",
        "method": ("GO annotations to this Cellular Component term and its "
                   "descendants, for this organism's taxon only, protein "
                   "products, with the evidence code of each annotation kept."),
        "limitations": (
            "GO annotates proteins to compartments, not to cell types: this "
            "list is for the organism, not for the cell type you chose. "
            "Annotation coverage differs enormously between organisms, so a "
            "short list usually means little has been annotated rather than "
            "that few proteins are there. Nothing here is a measurement."),
        "nothing_found": ("" if found else
                          f"GO records no protein annotations to {go_id} for "
                          f"{organism.common_name}. For most organisms this "
                          f"means nothing has been annotated, not that the "
                          f"compartment is empty."),
    }


# ---------------------------------------------------------------------------
# the blueprint
# ---------------------------------------------------------------------------

def blueprint(species: str, cell_type_term_id: str, *, tissue: str = "",
              offline: bool = False,
              ontology_fetcher: Callable[..., dict] | None = None) -> dict:
    """The compartment map for one organism and cell type, nothing loaded yet.

    Deliberately cheap: it resolves the cell type, decides which tiers are
    possible for this organism, and lists the compartments. The proteins in a
    compartment are loaded when the compartment is opened, which is what keeps
    local storage small and the first view fast.
    """
    from . import core_cell_ontology as onto
    from . import core_species as species_registry

    try:
        organism = species_registry.get(species)
    except KeyError as error:
        return {"ok": False, "error": str(error)}

    manifest = Manifest(species=organism.key, tissue=tissue)

    label, provisional, warning = "", False, ""
    try:
        term = onto.term(cell_type_term_id, offline=offline,
                         fetcher=ontology_fetcher)
        label, provisional = term.label, term.provisional
        manifest.record(what="cell-type term", resource="ols",
                        release="", tier="-")
    except onto.NotInOntology as error:
        warning = str(error)
    except Exception as error:
        warning = (f"The cell-type term could not be resolved "
                   f"({type(error).__name__}). The blueprint is shown with "
                   f"the identifier only.")

    try:
        identifier = onto.normalise(cell_type_term_id)
    except onto.NotInOntology as error:
        return {"ok": False, "error": str(error)}

    manifest.cell_type = identifier
    manifest.cell_type_label = label
    if warning:
        manifest.warn(warning)
    if provisional:
        manifest.warn(
            f"{identifier} is a Provisional Cell Ontology term: usable, but "
            f"not a settled Cell Ontology cell type.")

    tier_map = organism.tiers()
    if not tier_map["A_measured"]["available"]:
        manifest.warn(
            f"No measured expression source covers {organism.common_name}. "
            f"Expression is unavailable, and anything carried over from "
            f"another organism is an inference, not a measurement here.")

    compartments = []
    for layer in locations.LAYERS:
        for site in locations.sites_in_layer(layer):
            compartments.append({
                "key": site.key, "name": site.name, "go_id": site.go_id,
                "layer": site.layer,
                "proteins_loaded": False,
                "load_hint": ("Open this compartment to load its annotated "
                              "proteins; nothing is fetched until then."),
            })

    return {
        "ok": True,
        "species": organism.key,
        "species_name": organism.scientific_name,
        "taxon_id": organism.taxon_id,
        "cell_type": identifier,
        "cell_type_label": label or identifier,
        "provisional_term": provisional,
        "tissue": tissue or "any",
        "layers": list(locations.LAYERS),
        "compartments": compartments,
        "compartment_count": len(compartments),
        "tiers": tier_map,
        "measured_expression_available": tier_map["A_measured"]["available"],
        "manifest": manifest.as_dict(),
        "_manifest": manifest,
        "method": ("A compartment map from this build's cell atlas, each "
                   "compartment carrying its GO Cellular Component "
                   "identifier. Proteins and expression are loaded per "
                   "compartment, on demand."),
        "limitations": LIMITATIONS,
    }


def with_expression(protein_report: dict, cell_type_term_id: str, *,
                    species: str = "human", tissue: str = "",
                    limit: int = 25, offline: bool = False,
                    manifest: Manifest | None = None,
                    census_reader: Callable[..., dict] | None = None) -> dict:
    """Overlay measured expression onto a compartment's protein list.

    The expression goes in its own column with its own tier. It is never
    combined with the placement annotation into a single score: they answer
    different questions and have different provenance.
    """
    from . import core_expression_census as census
    from . import core_species as species_registry

    rows = list(protein_report.get("proteins") or [])
    if not rows:
        return dict(protein_report, expression_note=(
            "No proteins to overlay expression onto."))

    try:
        organism = species_registry.get(species)
    except KeyError as error:
        return dict(protein_report, expression_note=str(error))

    if not organism.has_measured_expression():
        tier = tiers.unavailable(
            "census", organism.key,
            why=(f"No resource in this build holds measured single-cell "
                 f"expression for {organism.common_name}."))
        for row in rows:
            row["expression"] = tiers.labelled(None, tier)
        if manifest is not None:
            manifest.warn(
                f"Expression column left unavailable for "
                f"{organism.common_name}: no measured source exists.")
        return dict(protein_report, proteins=rows,
                    expression_tier="D",
                    expression_note=(
                        f"{organism.common_name} has no measured expression "
                        f"source. The column is marked unavailable rather "
                        f"than filled from another organism."))

    # Only the first page's worth is queried: a compartment can hold thousands
    # of proteins and the Census is charged per slice read.
    symbols = [row["symbol"] for row in rows[:max(1, int(limit))]]
    report = census.expression(symbols, cell_type_term_id,
                               organism=organism.key, tissue=tissue,
                               offline=offline, reader=census_reader)

    if manifest is not None:
        manifest.record(what=f"expression in {cell_type_term_id}",
                        resource="census",
                        release=str(report.get("release", "")),
                        tier=str(report.get("tier", "")),
                        from_cache=bool(report.get("from_cache")),
                        rows=len(report.get("genes") or []))

    if not report.get("ok"):
        tier = tiers.unavailable("census", organism.key,
                                 why=str(report.get("error", "")))
        for row in rows:
            row["expression"] = tiers.labelled(None, tier)
        if manifest is not None:
            manifest.warn(f"Expression not loaded: {report.get('error', '')}")
        return dict(protein_report, proteins=rows, expression_tier="D",
                    expression_note=str(report.get("error", "")))

    measured = {item["symbol"]: item for item in report.get("genes") or []}
    nothing = report.get("nothing_measured", "")
    for row in rows:
        found = measured.get(row["symbol"])
        if found is None:
            row["expression"] = tiers.labelled(None, tiers.unavailable(
                "census", organism.key,
                why=(nothing or
                     ("Not queried: only the first "
                      f"{len(symbols)} proteins on this page were, to keep "
                      "the number of Census reads down."))))
            continue
        tier = tiers.classify("census", organism=organism.key,
                              datasets=found["datasets"],
                              cell_type_matched=found["cells"] > 0)
        row["expression"] = dict(
            tiers.labelled(found["mean"] if tier.tier == "A" else None, tier),
            mean=found["mean"],
            percent_expressing=found["percent_expressing"],
            cells=found["cells"], datasets=found["datasets"],
            caution=found.get("caution", ""))

    return dict(protein_report, proteins=rows,
                expression_tier=report.get("tier", "D"),
                cells_measured=report.get("cells", 0),
                datasets=report.get("datasets", 0),
                expression_note=(
                    f"Expression queried for the {len(symbols)} protein(s) on "
                    f"this page, in {report.get('cells', 0)} cell(s) from "
                    f"{report.get('datasets', 0)} dataset(s). mRNA, not "
                    f"protein abundance."),
                expression_limitations=census.LIMITATIONS)


# ---------------------------------------------------------------------------
# comparing species
# ---------------------------------------------------------------------------

def species_comparison(symbol: str, species_keys: Iterable[str], *,
                       cell_type_term_id: str = "",
                       source_species: str = "human",
                       offline: bool = False,
                       manifest: Manifest | None = None,
                       homology_fetcher: Callable[..., dict] | None = None,
                       census_reader: Callable[..., dict] | None = None
                       ) -> dict:
    """One gene across several organisms: ortholog, identity, expression.

    The row for an organism with no measured source carries an ortholog and
    an unavailable expression cell. It does not carry human expression under
    that organism's name, which is the comparison's whole temptation.
    """
    from . import core_expression_census as census
    from . import core_orthologs as homology
    from . import core_species as species_registry

    name = (symbol or "").strip()
    if not name:
        return {"ok": False, "rows": [], "error": "Name a gene."}

    wanted = []
    for key in species_keys:
        try:
            wanted.append(species_registry.get(key))
        except KeyError:
            continue
    if not wanted:
        return {"ok": False, "rows": [],
                "error": "None of those organisms is in the registry."}

    homology_report = homology.orthologs_for_symbol(
        name, source_species=source_species, offline=offline,
        fetcher=homology_fetcher)
    if manifest is not None:
        manifest.record(what=f"orthologs of {name}", resource="ensembl",
                        tier="C", rows=homology_report.get("count", 0),
                        from_cache=bool(homology_report.get("from_cache")))

    by_species: dict[str, list[dict]] = {}
    for row in homology_report.get("orthologs") or []:
        by_species.setdefault(row["target_species"].lower(), []).append(row)

    rows = []
    for organism in wanted:
        is_source = organism.ensembl_name.lower() == source_species.lower() \
            or organism.key == source_species
        calls = by_species.get(organism.ensembl_name.lower(), [])
        choice = homology.best_and_alternatives({"orthologs": calls,
                                                 "nothing_found": ""})
        best = choice["best"]

        if organism.has_measured_expression() and cell_type_term_id:
            query_symbol = (best or {}).get("target_symbol") or name \
                if not is_source else name
            measured = census.expression([query_symbol], cell_type_term_id,
                                         organism=organism.key,
                                         offline=offline,
                                         reader=census_reader)
            genes = measured.get("genes") or []
            if measured.get("ok") and genes:
                cell = genes[0]
                expression_cell = {
                    "tier": cell["tier"], "badge": cell["badge"],
                    "mean": cell["mean"],
                    "percent_expressing": cell["percent_expressing"],
                    "cells": cell["cells"], "datasets": cell["datasets"]}
            else:
                expression_cell = {
                    "tier": "D", "badge": "D UNAVAILABLE", "mean": None,
                    "why": (measured.get("error")
                            or measured.get("nothing_measured", ""))}
        else:
            expression_cell = {
                "tier": "D", "badge": "D UNAVAILABLE", "mean": None,
                "why": (f"No measured expression source covers "
                        f"{organism.common_name}."
                        if not organism.has_measured_expression() else
                        "No cell type was chosen, so nothing was measured.")}

        rows.append({
            "species": organism.key,
            "common_name": organism.common_name,
            "scientific_name": organism.scientific_name,
            "is_source": is_source,
            "ortholog": best,
            "ortholog_alternatives": choice["alternatives"],
            "ortholog_note": ("the reference organism for this comparison"
                              if is_source else choice["choice_note"]),
            "ambiguous_ortholog": bool(choice.get("ambiguous")) and not is_source,
            "expression": expression_cell,
            "measured_available": organism.has_measured_expression(),
        })

    measured_rows = [row for row in rows if row["expression"]["tier"] == "A"]
    return {
        "ok": True, "gene": name, "source_species": source_species,
        "cell_type": cell_type_term_id or "none chosen",
        "rows": rows, "count": len(rows),
        "measured_in": [row["common_name"] for row in measured_rows],
        "inferred_only": [row["common_name"] for row in rows
                          if not row["measured_available"]],
        "method": ("Ensembl Compara orthologues for the relationship, and "
                   "CELLxGENE Census for expression where an organism has a "
                   "measured source. The two columns are kept apart."),
        "limitations": (
            "An organism with no measured source shows an unavailable "
            "expression cell. Human expression is never shown under another "
            "organism's name, however good the ortholog. Where the ortholog "
            "is one-to-many, the alternatives are listed rather than one "
            "being chosen silently, and a comparison built on an ambiguous "
            "ortholog is comparing two things that may not correspond. "
            "Expression figures are not comparable between organisms as "
            "absolute numbers: they come from different datasets, protocols "
            "and depths."),
    }


LIMITATIONS = (
    "A blueprint is an evidence-linked knowledge view, not a simulation of a "
    "living cell: nothing here models anything, and no part of it predicts "
    "behaviour. Compartment membership comes from GO annotation for the "
    "organism, which is not specific to the cell type chosen. Measured "
    "expression exists for human and mouse only, is mRNA rather than protein, "
    "and is aggregated across datasets whose authors each applied their own "
    "definition of the cell type. Anything transferred between organisms is "
    "an inference and is labelled Tier C. An unavailable tier means no source "
    "in this build holds the fact, which is never evidence that the fact is "
    "false. No claim is made about the effect of any drug or particle."
)


def status() -> dict:
    return {
        "layers": list(locations.LAYERS),
        "compartments": len(locations.SITES),
        "tiers": {tier: tiers.EXPLANATION[tier] for tier in tiers.TIERS},
        "method": ("Compartments from this build's atlas with GO identifiers; "
                   "proteins from GO annotation on demand; expression from the "
                   "Census where it exists; orthologs from Ensembl Compara. "
                   "Nothing is mirrored locally and nothing is preloaded."),
        "limitations": LIMITATIONS,
    }
