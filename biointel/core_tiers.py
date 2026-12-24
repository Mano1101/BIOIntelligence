"""Data tiers: one place that decides what a number is allowed to be called.

Four tiers, from the request:

====  ==========  ===================================================
A     MEASURED    An experiment in this organism and this cell type.
B     CURATED     A curator's annotation, or an experiment recorded in
                  a database, for this organism.
C     INFERRED    Transferred from another organism by orthology, or
                  otherwise predicted. Not evidence in this organism.
D     UNAVAILABLE No source in this build holds it.
====  ==========  ===================================================

Why this is a module and not a convention: the rule "never present Tier C as
measured" cannot be kept by every caller remembering it. One forgotten badge
puts an ortholog guess in a column headed "expression", and the user has no
way to tell. So every tier decision in the application comes from
:func:`classify`, every badge from :func:`badge`, and a value that has not
been through here has no tier at all — :func:`labelled` refuses it.

The tier is about **where a fact came from**, not how confident anyone is.
A Tier A measurement in one cell line can be weaker evidence than a careful
Tier B curation, and the interface says so rather than ranking them.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: Resources whose answers are measurements in a named organism and cell type.
MEASURED_SOURCES = frozenset({"census"})
#: Resources whose answers are curated or recorded annotation.
CURATED_SOURCES = frozenset({"uniprot", "go", "reactome", "hpa", "pdb",
                             "string", "chembl", "opentargets", "europepmc"})
#: Resources whose answers are predictions or transfers.
INFERRED_SOURCES = frozenset({"ensembl_homology", "alphafold", "interpro"})

TIERS = ("A", "B", "C", "D")

MEANING = {
    "A": "measured",
    "B": "curated",
    "C": "inferred",
    "D": "unavailable",
}

#: What each badge means in a sentence, for a tooltip or a legend.
EXPLANATION = {
    "A": ("Measured: from an experiment in this organism, in cells annotated "
          "as this cell type. Expression is mRNA unless the source says "
          "otherwise, which is not the same as protein abundance."),
    "B": ("Curated: recorded in a database for this organism. Whether a "
          "curator saw an experiment or a program assigned it automatically "
          "is shown separately, by evidence code."),
    "C": ("Inferred: transferred from another organism by orthology, or "
          "otherwise predicted. It is not evidence in this organism, and the "
          "ortholog type and confidence are on the row."),
    "D": ("Unavailable: no resource in this build holds this for this "
          "organism and cell type. That is not evidence that it is absent."),
}


class TierError(Exception):
    """Raised when something would be displayed without a tier."""


@dataclass(frozen=True)
class Tier:
    """One tier decision, with everything needed to defend it."""

    tier: str
    source: str
    organism: str = ""
    #: For Tier C: the organism the fact was transferred from.
    transferred_from: str = ""
    #: For Tier C: Ensembl's ortholog type, e.g. ortholog_one2one.
    ortholog_type: str = ""
    #: For Tier C: percentage identity, where the source gives one.
    ortholog_identity: float | None = None
    #: For Tier A: how many datasets the number was aggregated over.
    datasets: int = 0
    #: For Tier B: the evidence codes behind the annotation.
    evidence_codes: tuple[str, ...] = ()
    why: str = ""

    @property
    def meaning(self) -> str:
        return MEANING[self.tier]

    @property
    def is_measured(self) -> bool:
        return self.tier == "A"

    @property
    def available(self) -> bool:
        return self.tier != "D"

    def badge(self) -> str:
        """The short text the interface shows. Deliberately not a colour.

        Colour alone would make the tiers indistinguishable to a colour-blind
        reader and invisible in a printed export, which is exactly where a
        mislabelled number does the most damage.
        """
        if self.tier == "A":
            count = f" · {self.datasets} dataset(s)" if self.datasets else ""
            return f"A MEASURED{count}"
        if self.tier == "B":
            return "B CURATED"
        if self.tier == "C":
            parts = ["C INFERRED"]
            if self.transferred_from:
                parts.append(f"from {self.transferred_from}")
            if self.ortholog_type:
                parts.append(self.ortholog_type.replace("ortholog_", ""))
            if self.ortholog_identity is not None:
                parts.append(f"{self.ortholog_identity:.0f}% identity")
            return " · ".join(parts)
        return "D UNAVAILABLE"

    def as_dict(self) -> dict:
        return {"tier": self.tier, "meaning": self.meaning,
                "badge": self.badge(), "source": self.source,
                "organism": self.organism,
                "transferred_from": self.transferred_from,
                "ortholog_type": self.ortholog_type,
                "ortholog_identity": self.ortholog_identity,
                "datasets": self.datasets,
                "evidence_codes": list(self.evidence_codes),
                "why": self.why or EXPLANATION[self.tier]}


def classify(source: str, *, organism: str = "",
             transferred_from: str = "", ortholog_type: str = "",
             ortholog_identity: float | None = None,
             datasets: int = 0,
             evidence_codes: tuple[str, ...] = (),
             cell_type_matched: bool = True) -> Tier:
    """Decide the tier for one fact. The only way to get one.

    ``transferred_from`` is what forces Tier C. A fact carried across from
    another organism is an inference whatever resource it was read out of:
    a human UniProt annotation shown for rabbit is Tier C, not Tier B,
    because UniProt never said it about rabbit.
    """
    key = (source or "").strip().lower()

    if not key:
        return Tier("D", source="", organism=organism,
                    why="No source was recorded, so nothing can be shown.")

    if transferred_from and transferred_from != organism:
        return Tier("C", source=key, organism=organism,
                    transferred_from=transferred_from,
                    ortholog_type=ortholog_type,
                    ortholog_identity=ortholog_identity,
                    why=(f"Transferred from {transferred_from} by orthology. "
                         f"{key} holds no such record for {organism or 'this '
                         'organism'}."))

    if key in MEASURED_SOURCES:
        if not cell_type_matched:
            # A Census answer for a cell type the dataset does not annotate is
            # not a measurement of that cell type. Keeping it at Tier A would
            # be the worst mislabel available here.
            return Tier("D", source=key, organism=organism,
                        why=(f"{key} has no cells annotated as this cell type "
                             f"in {organism or 'this organism'}, so there is "
                             f"nothing measured to show."))
        if datasets <= 0:
            return Tier("D", source=key, organism=organism,
                        why=(f"{key} returned no datasets for this query. "
                             f"That is an absence of data, not a measurement "
                             f"of zero."))
        return Tier("A", source=key, organism=organism, datasets=datasets,
                    why=(f"Measured in {datasets} dataset(s) from {key}, in "
                         f"cells annotated as this cell type."))

    if key in INFERRED_SOURCES:
        return Tier("C", source=key, organism=organism,
                    ortholog_type=ortholog_type,
                    ortholog_identity=ortholog_identity,
                    why=f"{key} produces predictions, not measurements.")

    if key in CURATED_SOURCES:
        return Tier("B", source=key, organism=organism,
                    evidence_codes=tuple(evidence_codes),
                    why=(f"Curated annotation from {key} for "
                         f"{organism or 'this organism'}."))

    # An unregistered source is not quietly promoted to curated. Tier D with
    # a reason is recoverable; a wrong badge is not.
    return Tier("D", source=key, organism=organism,
                why=(f"{key!r} is not a source this build knows how to rank, "
                     f"so nothing read from it is given a tier."))


def unavailable(source: str = "", organism: str = "", why: str = "") -> Tier:
    """Tier D with a stated reason. Used where a lookup found nothing."""
    return Tier("D", source=source, organism=organism,
                why=why or EXPLANATION["D"])


def labelled(value: Any, tier: Tier | None) -> dict:
    """Pair a value with its tier, refusing a value that has none.

    This is what the interface renders. A caller that forgot to classify gets
    an exception here, during development, instead of shipping a number with
    no provenance.
    """
    if tier is None:
        raise TierError(
            "A value cannot be displayed without a tier. Call classify() "
            "first: a number with no provenance is the thing this module "
            "exists to prevent.")
    if tier.tier not in TIERS:
        raise TierError(f"{tier.tier!r} is not one of {', '.join(TIERS)}.")
    if tier.tier == "D" and value not in (None, "", [], {}):
        raise TierError(
            "Tier D means no source holds this, so there is no value to "
            "show. Pass None, and let the interface show the reason.")
    return {"value": value, **tier.as_dict()}


def best(tiers: tuple[Tier, ...]) -> Tier:
    """The strongest-provenance tier in a set, for a summary row.

    Order is A, B, C, D — about provenance, not confidence. The individual
    rows keep their own tiers; this only decides what a collapsed row says.
    """
    if not tiers:
        return unavailable(why="Nothing was found to rank.")
    return sorted(tiers, key=lambda t: TIERS.index(t.tier))[0]


def summarise(tiers: tuple[Tier, ...]) -> dict:
    """Counts per tier, for the header of a results table."""
    counts = {tier: 0 for tier in TIERS}
    for item in tiers:
        counts[item.tier] = counts.get(item.tier, 0) + 1
    shown = [f"{counts[tier]} {MEANING[tier]}" for tier in TIERS
             if counts[tier]]
    return {
        "counts": counts,
        "total": len(tiers),
        "summary": ", ".join(shown) if shown else "nothing found",
        "has_measured": counts["A"] > 0,
        "legend": {tier: EXPLANATION[tier] for tier in TIERS
                   if counts[tier]},
        "limitations": (
            "A tier says where a fact came from, not how strong it is: a "
            "measurement in one cell line can be weaker than a careful "
            "curation, and these are not ranked by confidence. Inferred rows "
            "are not evidence in this organism. Unavailable means no source "
            "in this build holds it, which is not evidence of absence."),
    }
