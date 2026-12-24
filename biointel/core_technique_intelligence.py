"""Searchable experimental-technique knowledge base.

This module is the stable interface other code calls. The content lives in
`core_techniques`, which holds the full catalogue; this file maps it onto
the record shape `research_cli`, `core_universal_intelligence` and the
panels already expect, so deepening the catalogue does not break them.

It began with eighteen techniques written inline as examples. The
specification's lists are examples too, so the catalogue now covers them and
goes well past them across histology, immunostaining, molecular biology,
protein and biochemical methods, cell assays and microscopy.

Every record still carries `record_type='educational_catalogue'` and
`validated_protocol=False` unless a verified protocol exists in this build,
in which case `validated_protocol` is True and `protocol_method` names it.
That distinction is the point: a catalogue entry describes what a method
measures and deliberately stops short of concentrations, times and
temperatures, because stating those without a checked reference would be
inventing a protocol.
"""
from __future__ import annotations

from . import core_techniques

#: Categories as this interface reports them, mapped from the catalogue's
#: own keys. The older labels are kept so existing callers and saved
#: workspaces keep matching.
_CATEGORY_LABEL = {
    "histology": "histology",
    "immunostaining": "immunology",
    "molecular": "molecular biology",
    "protein": "protein",
    "cell_assay": "cell biology",
    "microscopy": "microscopy",
    "structural": "structural biology",
    "sequencing": "omics",
}


def _record(technique) -> dict:
    return {
        "name": technique.name,
        "category": _CATEGORY_LABEL.get(technique.category,
                                        technique.category),
        "target": technique.measures,
        "principle": technique.principle,
        "instrument": technique.readout,
        "workflow_summary": _workflow(technique),
        "limitations": technique.limitation,
        "controls": "; ".join(technique.controls),
        "related": list(technique.related),
        "aliases": list(technique.aliases),
        "record_type": "educational_catalogue",
        "validated_protocol": technique.depth == "protocol",
        "protocol_method": technique.linked_method or None,
    }


def _workflow(technique) -> str:
    """What the entry can honestly say about carrying the method out.

    At catalogue depth that is the controls the method's logic requires and
    nothing more; a step list with timings would be a protocol, and there
    is no reference behind one here.
    """
    if technique.depth == "protocol":
        return (f"A full protocol with conditions and a verified reference "
                f"is in this build as '{technique.linked_method}'.")
    if technique.controls:
        return ("No protocol at this depth. The controls its logic requires: "
                + "; ".join(technique.controls) + ".")
    return ("No protocol at this depth: this entry describes what the method "
            "measures, not how to run it.")


def technique_catalog() -> list[dict]:
    """Every technique, alphabetically."""
    return [_record(t) for t in sorted(core_techniques.TECHNIQUES.values(),
                                       key=lambda t: t.name)]


def search_techniques(query: str, limit: int = 30) -> list[dict]:
    """Techniques matching a keyword, best match first.

    An empty query returns the head of the catalogue, as it always has, so
    a panel opening with a blank search box still shows something.
    """
    text = (query or "").strip()
    cap = max(1, limit)
    if not text:
        return technique_catalog()[:cap]
    return [_record(t) for t in core_techniques.find(text, limit=cap)]


def get_technique(name: str) -> dict | None:
    found = core_techniques.get(name)
    return _record(found) if found else None


def categories() -> dict:
    """Category label to the number of techniques in it."""
    counts: dict[str, int] = {}
    for technique in core_techniques.TECHNIQUES.values():
        label = _CATEGORY_LABEL.get(technique.category, technique.category)
        counts[label] = counts.get(label, 0) + 1
    return dict(sorted(counts.items()))


def compare_techniques(first: str, second: str) -> dict:
    return core_techniques.compare(first, second)


def catalogue_statistics() -> dict:
    stats = core_techniques.statistics()
    stats["depth_note"] = core_techniques.DEPTH_NOTE
    return stats
