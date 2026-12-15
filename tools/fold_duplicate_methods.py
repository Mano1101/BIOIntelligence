"""Fold methods that the catalogue lists twice into one entry each.

The catalogue was assembled from two documents that were never reconciled
line by line: the V7 methods workbook (298 methods) and a separately built
289-topic map. The workbook's own crosswalk called 96 map topics "no match",
and ``build_unified_catalogue.py`` added them as new methods. Read side by
side, a large share of those 96 are the same job under a second name:

    FlowSOM clustering          and  Clustering (FlowSOM)
    BLAST search                and  BLAST (BLASTN/P/X, TBLASTN/X)
    FCS import & validation     and  FCS import (2.0/3.0/3.1)
    NCBI services               and  four "NCBI Resources" topics naming
                                     the NCBI databases that service covers

The map also brought its own sub-category numbers, so three categories had
two sub-categories with the same number (6.3, 10.1, 10.2, 12.1, 12.2), and a
reader could not tell which "10.1" a method belonged to. A few duplicates
were already inside the workbook itself, where a later generation re-added a
method that an earlier one had (FBA twice, power analysis twice).

This tool applies one reviewed table, ``FOLDS``, to both catalogue files:

* the folded entry disappears as a separate method;
* the entry it folds into keeps its own ID, name and page, lists the other
  name under ``also_known_as`` and the other ID under ``folded_ids``, and
  takes any field it had left empty from the folded entry;
* topics with no counterpart are kept and only moved (``MOVES``) out of a
  sub-category that would otherwise be left with a clashing number;
* sub-categories left empty are removed and the rest renumbered
  (``RENAMES``), so each category counts 1, 2, 3 ... with no repeats.

Nothing is lost: every folded name and ID stays searchable on the entry
that absorbed it, and ``catalogue_unified.json`` records each fold with its
reason under ``folded``. Folding a topic into a method never claims that the
method's page does more than it did -- the page link is the absorbing
method's, exactly as before.

Run it again and it changes nothing.

    python tools/fold_duplicate_methods.py          # apply
    python tools/fold_duplicate_methods.py --check  # exit 1 if not applied
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "biointel" / "data" / "catalogue" / "catalogue.json"
UNIFIED = ROOT / "biointel" / "data" / "catalogue_unified.json"
PICTURES = ROOT / "biointel" / "data" / "images" / "index.json"

#: folded ID -> (ID it folds into, why). Reviewed one by one: each pair is the
#: same job, in the same place, described twice.
FOLDS: dict[str, tuple[str, str]] = {
    # --- the map's topics that the workbook already had ---------------------
    "BI-02-NEW-001": ("BI-02-2.1-001", "GC/AT composition is part of sequence composition"),
    "BI-02-NEW-004": ("BI-02-2.2-001", "same BLAST search, with its program names"),
    "BI-02-NEW-005": ("BI-02-2.2-005", "tree viewing belongs with tree construction"),
    "BI-04-NEW-001": ("BI-04-4.1-002", "residue, chain and ligand selection is 3D selection"),
    "BI-04-NEW-003": ("BI-04-4.2-003", "binding-site grid box is the docking box"),
    "BI-04-NEW-004": ("BI-04-4.4-001", "drug-likeness rules are the drug-likeness method"),
    "BI-05-NEW-001": ("BI-05-5.1-003", "Salmon/kallisto pseudoalignment is the quantification step"),
    "BI-05-NEW-002": ("BI-05-5.1-006", "PCA and sample clustering are the same overview plots"),
    "BI-05-NEW-003": ("BI-05-5.1-006", "volcano, MA and heatmaps, named twice"),
    "BI-05-NEW-004": ("BI-05-5.1-007", "the same nf-core/rnaseq run"),
    "BI-05-NEW-005": ("BI-05-5.1-008", "the same GEO/SRA import"),
    "BI-05-NEW-006": ("BI-05-5.2-011", "H5AD and Zarr are how large single-cell data is held"),
    "BI-05-NEW-007": ("BI-05-5.3-007", "the same PRIDE/ProteomeXchange data access"),
    "BI-05-NEW-009": ("BI-05-5.5-005", "network views, named twice"),
    "BI-06-NEW-001": ("BI-06-6.1-011", "tracking, named twice"),
    "BI-06-NEW-002": ("BI-06-6.2-006", "the same Fiji/QuPath interoperability"),
    "BI-06-NEW-003": ("BI-06-6.1-001", "OME-Zarr/NGFF is an image format to import"),
    "BI-06-NEW-004": ("BI-06-6.2-007", "IDR and BioImage Archive are the public image data"),
    "BI-07-NEW-001": ("BI-07-7.1-001", "the same FCS import, with its format versions"),
    "BI-07-NEW-002": ("BI-07-7.1-003", "the same transformations, with their names"),
    "BI-07-NEW-003": ("BI-07-7.1-006", "the same FlowSOM clustering"),
    "BI-07-NEW-004": ("BI-07-7.1-008", "FlowRepository is the public data step"),
    "BI-09-NEW-001": ("BI-09-9.1-001", "hypothesis generation, named twice"),
    "BI-09-NEW-002": ("BI-09-9.1-001", "protocol discovery is the protocol half of it"),
    "BI-09-NEW-004": ("BI-09-9.2-001", "PubMed/Europe PMC search is literature search"),
    "BI-09-NEW-009": ("BI-09-9.2-005", "the same AI provenance record"),
    "BI-11-NEW-001": ("BI-11-11.1-001", "the same DAG workflow engine"),
    "BI-11-NEW-005": ("BI-11-11.1-003", "re-run and compare is provenance re-run"),
    "BI-11-NEW-007": ("BI-11-11.2-003", "export formats are data export"),
    "BI-12-NEW-012": ("BI-12-12.2-003", "the same test suite"),
    "BI-12-NEW-013": ("BI-12-12.1-005", "versioning, SBOM and dependency audit, named twice"),
    # --- the map's per-database topics: what the workbook's service covers --
    "BI-10-NEW-001": ("BI-10-10.1-001", "PubMed/PMC is one of the NCBI services"),
    "BI-10-NEW-002": ("BI-10-10.1-001", "Gene/RefSeq/Nucleotide/Protein are NCBI services"),
    "BI-10-NEW-003": ("BI-10-10.1-001", "SRA/GEO/BioProject/BioSample are NCBI services"),
    "BI-10-NEW-004": ("BI-10-10.1-001", "Assembly/ClinVar/BLAST are NCBI services"),
    "BI-10-NEW-005": ("BI-10-10.1-002", "ENA/Ensembl/InterPro are EMBL-EBI services"),
    "BI-10-NEW-006": ("BI-10-10.1-002", "Expression Atlas is an EMBL-EBI service"),
    "BI-10-NEW-007": ("BI-10-10.1-002", "PRIDE/MetaboLights/BioStudies are EMBL-EBI services"),
    "BI-10-NEW-008": ("BI-10-10.1-002", "MGnify/OLS/Proteins/Europe PMC are EMBL-EBI services"),
    "BI-10-NEW-009": ("BI-10-10.1-003", "UniProt/PDB/AlphaFold DB are the other databases"),
    "BI-10-NEW-010": ("BI-10-10.1-003", "cell atlases are among the other databases"),
    "BI-10-NEW-011": ("BI-10-10.1-003", "gnomAD/GTEx/GWAS Catalog are other databases"),
    "BI-10-NEW-012": ("BI-10-10.1-003", "pathway and interaction databases"),
    "BI-10-NEW-013": ("BI-10-10.1-003", "compound and target databases"),
    "BI-10-NEW-014": ("BI-10-10.1-003", "model and kinetics databases"),
    "BI-10-NEW-015": ("BI-10-10.1-004", "Zenodo/Figshare/Dryad are the general repositories"),
    "BI-10-NEW-016": ("BI-10-10.2-001", "consumer cloud drives are cloud storage connectors"),
    "BI-10-NEW-017": ("BI-10-10.2-001", "object stores are cloud storage connectors"),
    "BI-10-NEW-018": ("BI-10-10.2-002", "Globus/SFTP reach institutional compute"),
    "BI-10-NEW-019": ("BI-10-10.2-002", "Galaxy is an institutional compute target"),
    "BI-10-NEW-020": ("BI-10-10.2-002", "Nextflow/Snakemake run on institutional compute"),
    "BI-10-NEW-021": ("BI-10-10.2-002", "SLURM/LSF/PBS are institutional compute"),
    "BI-10-NEW-022": ("BI-10-10.1-005", "the same federated search"),
    "BI-10-NEW-023": ("BI-10-10.2-003", "the same download queue with resume and checksum"),
    "BI-10-NEW-024": ("BI-10-10.2-004", "format detection and validation is universal import"),
    "BI-10-NEW-025": ("BI-10-10.2-004", "quality inspection is the import check"),
    "BI-12-NEW-001": ("BI-12-12.1-001", "tool detection is the tool registry"),
    "BI-12-NEW-002": ("BI-12-12.1-001", "the managed tools list is the tool registry"),
    "BI-12-NEW-003": ("BI-12-12.1-003", "CPU/RAM/disk monitoring is the compute manager"),
    "BI-12-NEW-004": ("BI-10-10.2-005", "streaming and chunking is large-file streaming"),
    "BI-12-NEW-005": ("BI-12-12.1-003", "optional remote compute is part of the compute manager"),
    "BI-12-NEW-006": ("BI-12-12.1-004", "the same credential security"),
    "BI-12-NEW-009": ("BI-12-12.2-001", "design tokens and icons are the design system"),
    "BI-12-NEW-011": ("BI-12-12.2-001", "UI fixes from review are design-system work"),
    # --- added twice inside the workbook, by a later generation ------------
    "BI-08-8.1-008": ("BI-08-8.1-006", "FBA with pFBA/FVA is the same FBA method"),
    "BI-07-7.3-009": ("BI-07-7.3-002", "multiplicity-aware power is the power analysis"),
    "BI-11-11.1-005": ("BI-11-11.1-001", "DAG execution with caching is the DAG engine"),
    "BI-10-10.2-006": ("BI-10-10.2-003", "resumable checksummed download is the download queue"),
}

#: Topics with no counterpart, moved out of a sub-category that is otherwise
#: emptied, into the workbook's sub-category for the same subject.
MOVES: dict[str, str] = {
    "BI-10-NEW-026": "10.2 Cloud, Compute & Acquisition",   # dataset versioning
    "BI-12-NEW-007": "12.1 Tools, Compute & Security",      # network & privacy
    "BI-12-NEW-008": "12.1 Tools, Compute & Security",      # app settings
    "BI-12-NEW-010": "12.2 UI, Testing & Release",          # embedded viewers
}

#: Sub-categories whose number repeated another one's.
RENAMES: dict[str, str] = {
    "12.6 AI Governance (platform-wide)": "12.3 AI Governance (platform-wide)",
}

_MERGE_LIST_FIELDS = ("refs", "skills", "session_skills")


def _as_list(value):
    if isinstance(value, list):
        return value
    if not value:
        return []
    try:
        parsed = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return [value]
    return parsed if isinstance(parsed, list) else [value]


def _union(first, second):
    out, seen = [], set()
    for item in _as_list(first) + _as_list(second):
        key = json.dumps(item, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _absorb(kept: dict, gone: dict) -> None:
    names = kept.setdefault("also_known_as", [])
    for name in [gone["name"]] + gone.get("also_known_as", []):
        if name != kept["name"] and name not in names:
            names.append(name)
    ids = kept.setdefault("folded_ids", [])
    for ident in [gone["id"]] + gone.get("folded_ids", []):
        if ident not in ids:
            ids.append(ident)
    for key, value in gone.items():
        if key in ("id", "name", "also_known_as", "folded_ids", "page",
                   "no_page_reason", "new", "origin", "image", "image_label"):
            continue
        if key in _MERGE_LIST_FIELDS:
            merged = _union(kept.get(key), value)
            # Keep the stored form: these fields are written as the text of
            # a Python list in the source file.
            kept[key] = str(merged) if isinstance(kept.get(key), str) else merged
        elif not kept.get(key) and value:
            kept[key] = value


def _sub_number(name: str):
    head = name.split(" ", 1)[0]
    try:
        return tuple(int(p) for p in head.split("."))
    except ValueError:
        return (999,)


def fold_catalogue(data: dict) -> int:
    """Apply the folds to the app catalogue in place. Returns how many."""
    where = {}
    for cat in data["categories"]:
        for sub in cat["subs"]:
            for method in sub["methods"]:
                where[method["id"]] = (cat, sub, method)
    done = 0
    for gone_id, (kept_id, _why) in FOLDS.items():
        if gone_id not in where:
            continue                      # already folded
        if kept_id not in where:
            raise SystemExit(f"{gone_id} folds into {kept_id}, which is missing")
        _cat, sub, gone = where.pop(gone_id)
        _absorb(where[kept_id][2], gone)
        sub["methods"].remove(gone)
        done += 1
    for method_id, target in MOVES.items():
        if method_id not in where:
            raise SystemExit(f"{method_id} is to move but is missing")
        cat, sub, method = where[method_id]
        if sub["name"] == target:
            continue
        dest = next((s for s in cat["subs"] if s["name"] == target), None)
        if dest is None:
            raise SystemExit(f"{target} is not in {cat['name']}")
        sub["methods"].remove(method)
        dest["methods"].append(method)
        where[method_id] = (cat, dest, method)
        done += 1
    for cat in data["categories"]:
        before = len(cat["subs"])
        cat["subs"] = [s for s in cat["subs"] if s["methods"]]
        done += before - len(cat["subs"])
        for sub in cat["subs"]:
            if sub["name"] in RENAMES:
                sub["name"] = RENAMES[sub["name"]]
                done += 1
        cat["subs"].sort(key=lambda s: _sub_number(s["name"]))
    return done


def fold_unified(data: dict, catalogue: dict) -> int:
    """Mirror the same folds in the unified registry, matched by name."""
    by_id = {m["id"]: (c["name"], s["name"], m)
             for c in catalogue["categories"] for s in c["subs"]
             for m in s["methods"]}
    folded_names = {}
    for kept_id in {k for k, _ in FOLDS.values()}:
        if kept_id in by_id:
            kept = by_id[kept_id][2]
            for alias in kept.get("also_known_as", []):
                folded_names[alias] = kept["name"]
    reasons = {}
    for gone_id, (kept_id, why) in FOLDS.items():
        if kept_id in by_id:
            reasons[kept_id] = reasons.get(kept_id, []) + [(gone_id, why)]

    record = data.setdefault("folded", [])
    recorded = {r["name"] for r in record}
    kept_methods, done = [], 0
    for method in data["methods"]:
        target = folded_names.get(method["name"])
        if target is None:
            kept_methods.append(method)
            continue
        if method["name"] not in recorded:
            why = next((w for kid, pairs in reasons.items()
                        for gid, w in pairs
                        if by_id[kid][2]["name"] == target), "")
            record.append({"name": method["name"], "into": target,
                           "category": method["category"],
                           "sub": method["sub"], "reason": why})
        done += 1
    data["methods"] = kept_methods

    # Moves and renames, by the name each method has in the app catalogue.
    sub_of = {m["name"]: (cat, sub) for cat, sub, m in by_id.values()}
    for method in data["methods"]:
        place = sub_of.get(method["name"])
        if place and method["sub"] != place[1]:
            method["sub"] = place[1]
            done += 1

    methods = data["methods"]
    counts = data.setdefault("counts", {})
    counts["total"] = len(methods)
    counts["folded_duplicates"] = len(record)
    counts["categories"] = len({m["category"] for m in methods if m["category"]})
    counts["subcategories"] = len({(m["category"], m["sub"])
                                   for m in methods if m["sub"]})
    return done


def fold_pictures(data: dict, catalogue: dict) -> int:
    """Drop pictures of items that no longer exist on their own."""
    live = {m["id"] for c in catalogue["categories"] for s in c["subs"]
            for m in s["methods"]}
    live |= {c["name"] for c in catalogue["categories"]}
    live |= {s["name"] for c in catalogue["categories"] for s in c["subs"]}
    items = data.get("items", {})
    for old, new in RENAMES.items():
        if old in items and new not in items:
            items[new] = items.pop(old)
    stale = [k for k in items if k not in live]
    for key in stale:
        del items[key]
    return len(stale)


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


#: Each file is written back in the form it is stored in, so a fold shows
#: in a diff as the entries it changed and nothing else.
_FORMAT = {
    CATALOGUE: dict(ensure_ascii=False, separators=(",", ":")),
    UNIFIED: dict(ensure_ascii=True, separators=(",", ":")),
    PICTURES: dict(ensure_ascii=True, indent=1),
}


def _write(path: Path, data) -> None:
    path.write_text(json.dumps(data, **_FORMAT[path]), encoding="utf-8")


def main(argv: list[str]) -> int:
    check = "--check" in argv
    catalogue = _read(CATALOGUE)
    changes = fold_catalogue(catalogue)
    unified = _read(UNIFIED)
    changes += fold_unified(unified, catalogue)
    pictures = _read(PICTURES)
    changes += fold_pictures(pictures, catalogue)
    if check:
        if changes:
            print(f"{changes} folds not applied yet; run without --check.")
            return 1
        print("catalogue already folded")
        return 0
    _write(CATALOGUE, catalogue)
    _write(UNIFIED, unified)
    _write(PICTURES, pictures)
    total = sum(len(s["methods"]) for c in catalogue["categories"] for s in c["subs"])
    subs = sum(len(c["subs"]) for c in catalogue["categories"])
    print(f"{changes} changes; {total} methods in {subs} sub-categories")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
