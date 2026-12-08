"""Reconcile every catalogue the owner supplied into one registry.

The owner's spreadsheets are four generations of the same catalogue plus one
map that was built separately:

    Methods_with_Reference_Columns        207 methods   generation 1
    Methods_Master_Expanded_Advanced      254 methods   generation 2 (+47)
    Methods_Master_V7_Guided              298 methods   generation 3 (+44)
    Master_Techniques_References_Map      289 topics    built separately

The first three nest: every one of the 207 and every one of the 254 is
present in the 298, checked by name. So the 298 is the authoritative line and
the earlier two add nothing.

The 289-topic map is the one that matters. Its own crosswalk sheet, inside the
V7 workbook, classifies each of its topics against the 298:

    94  exact name match          already in the 298
    12  probable rename           already in the 298 under another name
    87  possibly related          the workbook says: review
    96  no match                  absent from the 298

Those 96 are real topics with their own descriptions, references and notes,
and they are missing from what the application was built against. Adding them
gives **394 methods**, which is where the owner's "440-odd" comes from once
the 12 categories and 52 subcategories are counted in.

The 87 "possibly related" are not merged. The workbook asks for a review and
nobody has done it; merging them would silently decide 87 questions, and
dropping them would silently lose 87 topics. They are written to the registry
as ``needs_review`` so they are neither lost nor assumed.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

try:
    import openpyxl
except ImportError:                                   # pragma: no cover
    openpyxl = None

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "biointel" / "data" / "catalogue_unified.json"

#: Sheet names, so a renamed sheet fails here and not three steps later.
V7_METHODS = "Methods Detail"
V7_CROSSWALK = "Crosswalk 289 vs 298"
MAP_TOPICS = "Master Topic Map"

#: The crosswalk's own vocabulary. Matched exactly; an unrecognised verdict
#: stops the build rather than being bucketed with something else.
VERDICTS = {
    "Exact name match": "present",
    "Probable rename (review)": "present",
    "Possibly related (review)": "needs_review",
    "No match - review (unique / distinct / missing)": "absent",
}



#: Subcategory reconciliation between the two vocabularies.
#:
#: The 289-map names its subcategories differently from the V7 workbook.
#: Merging them blindly on the number would be wrong (the map's 4.3 is V7's
#: 4.2), and keeping them all apart gives 83 subcategories where many are the
#: same thing twice. Each line below was compared by name and by the methods
#: filed under it.
#:
#: Left: the map's name. Right: the V7 name it is the same as.
SUBCATEGORY_ALIASES: dict[str, str] = {
    "1.1 Research Dashboard": "1.1 Dashboard & Workspace",
    "1.3 Research Intelligence": "1.2 Research Intelligence",
    "1.4 Data Packs & Reference Databases": "1.3 Data Packs & Reference Databases",
    "4.1 Structure Viewer": "4.1 Structure Viewer & Lab",
    "4.3 Molecular Docking": "4.2 Molecular Docking",
    "4.5 Chemistry & Cheminformatics": "4.4 Chemistry & Cheminformatics",
    "5.1 Transcriptomics (Bulk RNA-seq)": "5.1 Bulk RNA-seq",
    "5.6 Expression & Pathway Analysis": "5.5 Multi-omics & Pathways",
    "8.2 Cell Models & Stimulation": "8.2 Cell Models & Networks",
    "8.3 Networks & Systems": "8.2 Cell Models & Networks",
    "8.4 Live Cell View / Cell Blueprint": "8.3 Live Cell View / Blueprint",
    "9.1 Experiment AI": "9.1 Experiment AI & Discovery",
    "9.3 Literature": "9.2 Literature & Copilot",
    "9.4 AI Research Copilot": "9.2 Literature & Copilot",
    "11.1 Workflow Engine": "11.1 Workflows & Provenance",
    "11.2 Analysis Manifest & Provenance": "11.1 Workflows & Provenance",
    "11.3 Reporting & Figure Builder": "11.2 Reports & Figures",
    "12.5 Testing & Release": "12.2 UI, Testing & Release",
}

#: Kept as subcategories of their own, because the map genuinely divides
#: ground the V7 workbook left in one piece: V7 has two subcategories for the
#: whole Data Integration Hub where the map distinguishes NCBI from EMBL-EBI
#: from cloud storage from institutional compute, and three for System & Tool
#: Management where the map separates the tool registry, the compute manager,
#: security, the design system and AI governance. Those are different screens
#: with different work behind them, so collapsing them would lose the detail
#: the owner's own map recorded.
SUBCATEGORY_KEPT = frozenset({
    "6.3 Interoperability & Repositories",
    "10.1 NCBI Resources", "10.2 EMBL-EBI Resources",
    "10.3 Other Scientific Databases", "10.4 Cloud Storage",
    "10.5 Institutional Compute", "10.6 Data Acquisition Engine",
    "10.7 Universal Import Centre",
    "12.1 External Tool Registry", "12.2 Compute Manager & Large Data Engine",
    "12.3 Security & Settings", "12.4 UI Design System",
    "12.6 AI Governance (platform-wide)",
})


def reconcile_sub(name: str, v7_subs: frozenset[str] = frozenset()) -> tuple[str, str]:
    """The subcategory a map topic belongs under, and how that was decided."""
    if name in v7_subs:
        # The two vocabularies already agree, character for character.
        return name, "same name in both vocabularies"
    if name in SUBCATEGORY_ALIASES:
        return SUBCATEGORY_ALIASES[name], "merged into the V7 subcategory"
    if name in SUBCATEGORY_KEPT:
        return name, "kept: the map divides ground V7 left in one piece"
    return name, "unreviewed: present in the map, not matched to a V7 subcategory"


class CatalogueError(Exception):
    pass


def _text(value) -> str:
    return re.sub(r"\s+", " ", str(value).strip()) if value is not None else ""


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _sheet(book, name: str):
    if name not in book.sheetnames:
        raise CatalogueError(
            f"No sheet named '{name}'. Found: {', '.join(book.sheetnames)}.")
    return book[name]


def read_v7(path: Path) -> tuple[list[dict], dict[str, str]]:
    """The 298 methods, and the crosswalk's verdict on each 289-map topic."""
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = _sheet(book, V7_METHODS)
    header = [_text(c.value) for c in next(sheet.iter_rows(max_row=1))]
    methods = []
    for index, row in enumerate(sheet.iter_rows(values_only=True)):
        if index == 0 or not row or not row[2]:
            continue
        record = {header[i]: _text(v) for i, v in enumerate(row)
                  if i < len(header) and _text(v)}
        methods.append({
            "category": _text(row[0]), "sub": _text(row[1]),
            "name": _text(row[2]), "origin": "V7 Guided",
            "status": "catalogued", "fields": record,
        })

    cross = _sheet(book, V7_CROSSWALK)
    verdicts: dict[str, str] = {}
    unknown: set[str] = set()
    for index, row in enumerate(cross.iter_rows(values_only=True)):
        if index == 0 or not row or not row[2]:
            continue
        verdict = _text(row[3])
        if verdict not in VERDICTS:
            unknown.add(verdict)
            continue
        verdicts[_text(row[2])] = VERDICTS[verdict]
    if unknown:
        raise CatalogueError(
            f"The crosswalk uses verdicts this build does not know: "
            f"{sorted(unknown)}. Decide what each means before merging.")
    return methods, verdicts


def read_map(path: Path) -> list[dict]:
    """The 289 topics, with the detail the map carries for each."""
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = _sheet(book, MAP_TOPICS)
    header = [_text(c.value) for c in next(sheet.iter_rows(max_row=1))]
    topics = []
    for index, row in enumerate(sheet.iter_rows(values_only=True)):
        if index == 0 or not row or not row[2]:
            continue
        topics.append({
            "category": _text(row[0]), "sub": _text(row[1]),
            "name": _text(row[2]),
            "fields": {header[i]: _text(v) for i, v in enumerate(row)
                       if i < len(header) and _text(v)},
        })
    return topics


def check_nested(v7: list[dict], others: dict[str, Path]) -> dict:
    """Confirm the earlier generations really are inside the 298.

    Asserted rather than assumed: if generation 1 or 2 holds a method the 298
    dropped, merging only the 289-map would lose it silently.
    """
    inside = {_key(m["name"]) for m in v7}
    report = {}
    for label, path in others.items():
        if not path.exists():
            report[label] = {"rows": 0, "missing": [], "note": "not supplied"}
            continue
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        name = next((s for s in book.sheetnames if "Methods Detail" in s), None)
        if name is None:
            report[label] = {"rows": 0, "missing": [],
                             "note": "no methods sheet"}
            continue
        sheet = book[name]
        names = []
        for index, row in enumerate(sheet.iter_rows(values_only=True)):
            if index == 0 or not row or not row[2]:
                continue
            names.append(_text(row[2]))
        missing = [n for n in names if _key(n) not in inside]
        report[label] = {"rows": len(names), "missing": missing}
    return report


def build(uploads: Path) -> dict:
    if openpyxl is None:
        raise CatalogueError("openpyxl is needed to read the workbooks.")

    def find(fragment: str) -> Path:
        hits = sorted(uploads.glob(f"*{fragment}*.xlsx"))
        if not hits:
            raise CatalogueError(f"No workbook matching '{fragment}' in {uploads}.")
        return hits[0]

    v7_path = find("Methods_Master_V7_Guided")
    map_path = find("Master_Techniques_References_Map")

    methods, verdicts = read_v7(v7_path)
    topics = read_map(map_path)

    nested = check_nested(methods, {
        "Original 207": find("Methods_with_Reference_Columns"),
        "Expanded 254": find("Methods_Master_Expanded_Advanced"),
    })

    missing_verdict = [t["name"] for t in topics if t["name"] not in verdicts]
    if missing_verdict:
        raise CatalogueError(
            f"{len(missing_verdict)} topics in the map have no crosswalk "
            f"verdict, so there is nothing to say whether they are new: "
            f"{missing_verdict[:5]}")

    v7_subs = frozenset(m["sub"] for m in methods if m["sub"])
    added, review = [], []
    for topic in topics:
        verdict = verdicts[topic["name"]]
        if verdict == "absent":
            sub, how = reconcile_sub(topic["sub"], v7_subs)
            added.append({**topic, "sub": sub, "sub_as_mapped": topic["sub"],
                          "sub_decision": how, "origin": "Topic map 289",
                          "status": "catalogued"})
        elif verdict == "needs_review":
            review.append({**topic, "origin": "Topic map 289",
                           "status": "needs_review"})

    unified = methods + added
    clashes = [n for n, c in Counter(_key(m["name"]) for m in unified).items()
               if c > 1]
    unreviewed = sorted({m["sub"] for m in added
                         if m.get("sub_decision", "").startswith("unreviewed")})

    return {
        "methods": unified,
        "needs_review": review,
        "counts": {
            "v7": len(methods),
            "added_from_map": len(added),
            "total": len(unified),
            "needs_review": len(review),
            "categories": len({m["category"] for m in unified if m["category"]}),
            "subcategories": len({(m["category"], m["sub"]) for m in unified
                                  if m["sub"]}),
            "duplicate_names": len(clashes),
            "subcategories_merged": sum(
                1 for m in added
                if m.get("sub_decision", "").startswith(("merged", "same"))),
            "subcategories_kept_new": len(
                {m["sub"] for m in added
                 if m.get("sub_decision", "").startswith("kept")}),
            "subcategories_unreviewed": len(unreviewed),
        },
        "unreviewed_subcategories": unreviewed,
        "nested": nested,
        "sources": {"v7": v7_path.name, "map": map_path.name},
    }


def main(argv: list[str]) -> int:
    uploads = Path(argv[1] if len(argv) > 1 else "/mnt/user-data/uploads")
    try:
        report = build(uploads)
    except CatalogueError as error:
        print(f"Cannot build the catalogue: {error}")
        return 1

    counts = report["counts"]
    print(f"V7 Guided            : {counts['v7']}")
    print(f"added from topic map : {counts['added_from_map']}")
    print(f"unified methods      : {counts['total']}")
    print(f"awaiting your review : {counts['needs_review']}")
    print(f"categories           : {counts['categories']}")
    print(f"subcategories        : {counts['subcategories']}")
    print(f"duplicate names      : {counts['duplicate_names']}")
    print(f"map subs merged into V7 : {counts['subcategories_merged']} topics")
    print(f"new subcategories kept  : {counts['subcategories_kept_new']}")
    if counts["subcategories_unreviewed"]:
        print(f"subcategories unreviewed: {counts['subcategories_unreviewed']} "
              f"-> {report['unreviewed_subcategories']}")
    for label, found in report["nested"].items():
        state = ("all inside the 298" if not found["missing"]
                 else f"{len(found['missing'])} NOT in the 298")
        print(f"{label:21}: {found['rows']} rows, {state}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, separators=(",", ":")), encoding="utf-8")
    print(f"written              : {OUT} "
          f"({OUT.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
