"""Ortholog transfer, through Ensembl's homology endpoints.

For every organism except human and mouse, this is the only way the blueprint
can say anything about a gene at all — and it is the weakest thing it says.
So the whole module is built to stop a transfer from being mistaken for a
measurement:

* every result carries Ensembl's own ``ortholog_type``
  (``ortholog_one2one``, ``ortholog_one2many``, ``ortholog_many2many``) and the
  percentage identity, because a one-to-many transfer at 38% identity and a
  one-to-one at 95% are not the same claim;
* nothing is flattened to a boolean "has an ortholog";
* :func:`transfer` returns a Tier C label from ``core_tiers`` rather than a
  bare value, so a caller cannot put the result in a column headed with the
  target organism's name without the badge coming too;
* a one-to-many result is **not** silently reduced to its best hit. The
  alternatives are returned, because picking one is a judgement the user
  should see.

Ensembl asks for no more than 15 requests a second; the connector layer paces
this at 10.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from . import core_tiers as tiers

BASE = "https://rest.ensembl.org"

#: Ensembl's own vocabulary. ``projection`` is a call between alternative
#: assemblies of one species, which is not a cross-species ortholog and is
#: excluded from transfers.
ONE_TO_ONE = "ortholog_one2one"
CONFIDENCE_NOTE = {
    ONE_TO_ONE: ("One-to-one: the strongest ortholog call Ensembl makes. Still "
                 "an inference, not a measurement in this organism."),
    "ortholog_one2many": ("One-to-many: the source gene corresponds to several "
                          "genes here. Which one carries the function is not "
                          "settled by the ortholog call."),
    "ortholog_many2many": ("Many-to-many: a gene family expansion on both "
                           "sides. A transferred annotation is weak evidence."),
}


class HomologyProblem(Exception):
    """A homology lookup could not be answered."""


@dataclass(frozen=True)
class Ortholog:
    """One ortholog relationship, with everything that qualifies it."""

    source_species: str
    source_id: str
    target_species: str
    target_id: str
    target_symbol: str = ""
    ortholog_type: str = ""
    #: Percentage identity of the protein alignment, as Ensembl reports it.
    identity: float | None = None
    #: Identity in the other direction. Ensembl gives both, and a large gap
    #: between them usually means a partial or fragmentary gene model.
    source_identity: float | None = None
    method: str = ""
    taxonomy_level: str = ""

    @property
    def is_one_to_one(self) -> bool:
        return self.ortholog_type == ONE_TO_ONE

    @property
    def confidence_note(self) -> str:
        base = CONFIDENCE_NOTE.get(
            self.ortholog_type,
            f"Ortholog type {self.ortholog_type or 'unstated'}: this build "
            f"does not rank it, so treat it as weak.")
        if (self.identity is not None and self.source_identity is not None
                and abs(self.identity - self.source_identity) > 25):
            base += (" The two alignment identities differ widely "
                     f"({self.identity:.0f}% vs {self.source_identity:.0f}%), "
                     "which often means one gene model is partial.")
        return base

    def tier(self) -> tiers.Tier:
        """The Tier C label for anything transferred along this relationship."""
        return tiers.classify(
            "ensembl_homology", organism=self.target_species,
            transferred_from=self.source_species,
            ortholog_type=self.ortholog_type,
            ortholog_identity=self.identity)

    def as_dict(self) -> dict:
        return {
            "source_species": self.source_species, "source_id": self.source_id,
            "target_species": self.target_species, "target_id": self.target_id,
            "target_symbol": self.target_symbol,
            "ortholog_type": self.ortholog_type or "unstated",
            "identity": self.identity, "source_identity": self.source_identity,
            "one_to_one": self.is_one_to_one,
            "method": self.method, "taxonomy_level": self.taxonomy_level,
            "confidence_note": self.confidence_note,
            "badge": self.tier().badge(),
        }


def _ask(url: str, *, offline: bool, refresh: bool = False,
         fetcher: Callable[..., dict] | None = None) -> dict:
    from . import core_cache as cache
    from . import core_resources as resources

    if not refresh:
        held = cache.read(url, allow_stale=offline)
        if held is not None:
            return {"data": held.data, "release": held.release,
                    "from_cache": True,
                    "note": cache.offline_note(held) if offline else ""}
    if offline:
        raise HomologyProblem(
            "Offline, and this homology query is not in the cache. No "
            "ortholog can be shown; that is not evidence there is none.")
    call = fetcher or resources.fetch_json
    envelope = call(url)
    cache.write(url, envelope.get("data"), resource="ensembl",
                release=envelope.get("release", ""))
    return {"data": envelope.get("data"), "release": envelope.get("release", ""),
            "from_cache": False, "note": ""}


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _read_homologies(data: Any, source_species: str,
                     source_id: str) -> list[Ortholog]:
    """Parse Ensembl's homology payload.

    The shape is ``{"data": [{"id": ..., "homologies": [...]}]}`` where each
    homology has ``source`` and ``target`` blocks. A shape we cannot read is
    raised, never returned as an empty list: "no orthologs" is a finding and
    must not be manufactured by a parser miss.
    """
    if not isinstance(data, dict) or "data" not in data:
        raise HomologyProblem(
            "Ensembl answered in a shape this build does not read. That is an "
            "API change, not an absence of orthologs.")
    found: list[Ortholog] = []
    for block in data.get("data") or []:
        if not isinstance(block, dict):
            continue
        for row in block.get("homologies") or []:
            if not isinstance(row, dict):
                continue
            kind = str(row.get("type", ""))
            if not kind.startswith("ortholog"):
                continue        # paralogues and projections are not transfers
            target = row.get("target") or {}
            source = row.get("source") or {}
            found.append(Ortholog(
                source_species=str(source.get("species") or source_species),
                source_id=str(source.get("id") or source_id),
                target_species=str(target.get("species") or ""),
                target_id=str(target.get("id") or ""),
                target_symbol=str(target.get("gene_symbol") or ""),
                ortholog_type=kind,
                identity=_number(target.get("perc_id")),
                source_identity=_number(source.get("perc_id")),
                method=str(row.get("method_link_type") or ""),
                taxonomy_level=str(row.get("taxonomy_level") or "")))
    return found


def orthologs_for_symbol(symbol: str, *, source_species: str = "human",
                         target_species: str = "", offline: bool = False,
                         fetcher: Callable[..., dict] | None = None) -> dict:
    """Orthologs of a gene symbol, optionally in one target organism."""
    from urllib.parse import quote

    name = (symbol or "").strip()
    if not name:
        return {"ok": False, "orthologs": [],
                "error": "Give a gene symbol, such as EGFR."}

    url = (f"{BASE}/homology/symbol/{quote(source_species)}/{quote(name)}"
           f"?type=orthologues&format=condensed"
           f"&content-type=application/json")
    if target_species:
        url += f"&target_species={quote(target_species)}"
    return _report(url, name, source_species, target_species,
                   offline=offline, fetcher=fetcher)


def orthologs_for_id(gene_id: str, *, source_species: str = "human",
                     target_species: str = "", offline: bool = False,
                     fetcher: Callable[..., dict] | None = None) -> dict:
    """Orthologs of an Ensembl gene identifier."""
    from urllib.parse import quote

    identifier = (gene_id or "").strip()
    if not identifier:
        return {"ok": False, "orthologs": [],
                "error": "Give an Ensembl gene identifier, such as "
                         "ENSG00000146648."}
    url = (f"{BASE}/homology/id/{quote(source_species)}/{quote(identifier)}"
           f"?type=orthologues&format=condensed"
           f"&content-type=application/json")
    if target_species:
        url += f"&target_species={quote(target_species)}"
    return _report(url, identifier, source_species, target_species,
                   offline=offline, fetcher=fetcher)


def _report(url: str, query: str, source_species: str, target_species: str,
            *, offline: bool, fetcher: Callable[..., dict] | None) -> dict:
    from . import core_resources as resources

    try:
        answer = _ask(url, offline=offline, fetcher=fetcher)
        found = _read_homologies(answer["data"], source_species, query)
    except HomologyProblem as error:
        return {"ok": False, "query": query, "orthologs": [],
                "error": str(error)}
    except resources.NotFound:
        return {"ok": False, "query": query, "orthologs": [],
                "error": (f"Ensembl has no gene {query!r} in "
                          f"{source_species}. Check the symbol or the source "
                          f"organism.")}
    except resources.ResourceError as error:
        return {"ok": False, "query": query, "orthologs": [],
                "error": str(error), "kind": error.kind}

    if target_species:
        found = [item for item in found
                 if item.target_species.lower() == target_species.lower()]

    kinds: dict[str, int] = {}
    for item in found:
        kinds[item.ortholog_type] = kinds.get(item.ortholog_type, 0) + 1

    return {
        "ok": True, "query": query,
        "source_species": source_species,
        "target_species": target_species or "all",
        "orthologs": [item.as_dict() for item in found],
        "count": len(found),
        "one_to_one": sum(1 for item in found if item.is_one_to_one),
        "by_type": dict(sorted(kinds.items())),
        "from_cache": answer.get("from_cache", False),
        "note": answer.get("note", ""),
        "nothing_found": ("" if found else
                          f"Ensembl reports no ortholog of {query!r} in "
                          f"{target_species or 'any other organism'}. The "
                          f"gene may still exist there without an ortholog "
                          f"call, and an absent call is not an absent gene."),
        "method": ("Ensembl Compara orthologues, with the ortholog type and "
                   "alignment identity kept as Ensembl reports them."),
        "limitations": LIMITATIONS,
    }


def transfer(value: Any, ortholog: Ortholog, *, what: str = "") -> dict:
    """Carry one fact across an ortholog relationship, labelled Tier C.

    The only sanctioned way to show a human annotation under another
    organism's name. The returned row carries the badge, the ortholog type,
    the identity and the caveat, so there is nowhere for a caller to display
    the value without them.
    """
    row = tiers.labelled(value, ortholog.tier())
    row.update({
        "what": what,
        "transferred_from_id": ortholog.source_id,
        "transferred_to_id": ortholog.target_id,
        "target_symbol": ortholog.target_symbol,
        "identity": ortholog.identity,
        "ortholog_type": ortholog.ortholog_type,
        "confidence_note": ortholog.confidence_note,
        "caveat": (f"This is {ortholog.source_species} evidence shown against "
                   f"{ortholog.target_species}. No experiment in "
                   f"{ortholog.target_species} is claimed."),
    })
    return row


def best_and_alternatives(report: dict) -> dict:
    """Separate the strongest ortholog from the ones not chosen.

    A one-to-many relationship is not reduced to a single answer silently.
    The best hit is offered, and the alternatives are returned alongside it,
    because choosing between them is the user's judgement, not the parser's.
    """
    rows = report.get("orthologs") or []
    if not rows:
        return {"best": None, "alternatives": [],
                "choice_note": report.get("nothing_found", "")}

    def rank(row: dict) -> tuple:
        return (0 if row.get("one_to_one") else 1,
                -(row.get("identity") or 0.0))

    ordered = sorted(rows, key=rank)
    best, rest = ordered[0], ordered[1:]
    if best.get("one_to_one") and not rest:
        note = ("A single one-to-one ortholog, which is the clearest case "
                "this layer can offer. It is still an inference.")
    elif best.get("one_to_one"):
        note = (f"One one-to-one ortholog was chosen out of {len(ordered)} "
                f"calls. The other {len(rest)} are listed and not discarded.")
    else:
        note = (f"No one-to-one ortholog. {len(ordered)} candidate(s) are "
                f"shown and the highest identity is offered first; which one "
                f"carries the function is not settled by an ortholog call, so "
                f"this choice is yours, not the application's.")
    return {"best": best, "alternatives": rest, "choice_note": note,
            "ambiguous": not best.get("one_to_one") or bool(rest)}


LIMITATIONS = (
    "An ortholog call is a computational inference about shared ancestry, not "
    "evidence that a gene does the same thing in the other organism. Anything "
    "transferred along one is Tier C and is never shown as measured. "
    "One-to-many and many-to-many calls are not reduced to a single answer. "
    "Percentage identity is sequence similarity, which is not function: a "
    "95%-identical protein can be regulated or localised quite differently, "
    "and the further apart two organisms are the weaker the transfer. Ensembl "
    "Compara's calls also change between releases, so the release is recorded "
    "with every cached answer."
)


def status() -> dict:
    return {
        "service": "Ensembl REST Compara homology",
        "endpoints": ["homology/symbol/:species/:symbol",
                      "homology/id/:species/:id"],
        "licence": "Apache 2.0 (code); data with no restriction",
        "excluded": ("Paralogues and assembly projections are not treated as "
                     "orthologs and are filtered out."),
        "method": ("Orthologues only, with ortholog_type, both alignment "
                   "identities, the Compara method and the taxonomy level "
                   "kept."),
        "limitations": LIMITATIONS,
    }
