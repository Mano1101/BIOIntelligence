"""Each method is listed once, and each sub-category number is used once.

The catalogue was put together from the V7 workbook and a separately built
topic map. The map named many workbook methods a second time ("Clustering
(FlowSOM)" beside "FlowSOM clustering", four "NCBI Resources" topics beside
"NCBI services"), and brought its own sub-category numbers, so Data
Integration Hub had two 10.1s and two 10.2s. tools/fold_duplicate_methods.py
folds them; these tests keep them folded.
"""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import fold_duplicate_methods as fold  # noqa: E402

CATALOGUE = ROOT / "biointel" / "data" / "catalogue" / "catalogue.json"


@pytest.fixture(scope="module")
def catalogue():
    return json.loads(CATALOGUE.read_text(encoding="utf-8"))


def _methods(catalogue):
    return [m for c in catalogue["categories"] for s in c["subs"]
            for m in s["methods"]]


def test_the_fold_is_applied_and_running_it_again_changes_nothing():
    run = subprocess.run([sys.executable, str(ROOT / "tools" /
                                              "fold_duplicate_methods.py"),
                          "--check"], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


def test_no_sub_category_number_is_used_twice(catalogue):
    for cat in catalogue["categories"]:
        numbers = [s["name"].split(" ", 1)[0] for s in cat["subs"]]
        assert len(numbers) == len(set(numbers)), (cat["name"], numbers)


def test_sub_categories_count_up_from_one_in_order(catalogue):
    for cat in catalogue["categories"]:
        major = int(cat["name"][:2])
        numbers = [s["name"].split(" ", 1)[0] for s in cat["subs"]]
        assert numbers == [f"{major}.{i}" for i in range(1, len(numbers) + 1)], (
            cat["name"], numbers)


def test_no_two_methods_in_a_sub_category_share_a_name(catalogue):
    def key(name):
        return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    for cat in catalogue["categories"]:
        for sub in cat["subs"]:
            clash = [n for n, c in Counter(key(m["name"])
                                           for m in sub["methods"]).items() if c > 1]
            assert not clash, (sub["name"], clash)


def test_every_folded_method_is_still_findable_by_its_own_name(catalogue):
    """Nothing is lost: the other name and ID stay on the entry that took
    the method in, and its page is that entry's page."""
    by_id = {m["id"]: m for m in _methods(catalogue)}
    for gone_id, (kept_id, why) in fold.FOLDS.items():
        assert gone_id not in by_id
        kept = by_id[kept_id]
        assert gone_id in kept["folded_ids"], (gone_id, kept_id)
        assert kept["also_known_as"], kept_id
        assert why


@pytest.mark.parametrize("kept_name, other_name", [
    ("FlowSOM clustering", "Clustering (FlowSOM)"),
    ("BLAST search", "BLAST (BLASTN/P/X, TBLASTN/X)"),
    ("FCS import & validation", "FCS import (2.0/3.0/3.1)"),
    ("Transformations", "Transformations (logicle, biexponential, arcsinh)"),
    ("NCBI services", "SRA / GEO / BioProject / BioSample"),
    ("Metabolic modelling (FBA)",
     "Constraint-based metabolic modelling (FBA / pFBA / FVA)"),
])
def test_the_duplicates_the_owner_named_are_one_entry(catalogue, kept_name,
                                                      other_name):
    names = [m["name"] for m in _methods(catalogue)]
    assert names.count(kept_name) == 1
    assert other_name not in names
    kept = next(m for m in _methods(catalogue) if m["name"] == kept_name)
    assert other_name in kept["also_known_as"]


def test_a_fold_never_moves_a_page_onto_a_method():
    """Folding is bookkeeping: the absorbing method keeps the page it had,
    and the folded one's page is never copied across."""
    kept = {"page": "", "id": "K", "name": "Kept"}
    fold._absorb(kept, {"id": "G", "name": "Gone", "page": "Imaging",
                        "no_page_reason": ""})
    assert kept["page"] == ""
    assert kept["also_known_as"] == ["Gone"]
    assert kept["folded_ids"] == ["G"]


def test_the_unified_registry_records_every_fold_with_a_reason():
    unified = json.loads((ROOT / "biointel" / "data" /
                          "catalogue_unified.json").read_text(encoding="utf-8"))
    assert unified["counts"]["total"] == len(unified["methods"])
    assert len(unified["folded"]) == len(fold.FOLDS)
    assert all(r["reason"] and r["into"] for r in unified["folded"])
