import csv
import pytest
from biointel import core_advanced_design as ad


def test_independent_ttest_sample_size():
    r = ad.sample_size_ttest(0.8, 0.05, 0.8)
    assert r["n_group1"] > 1
    assert r["n_group1"] == r["n_group2"]


def test_paired_ttest_sample_size():
    r = ad.sample_size_paired_t(0.5)
    assert r["n_pairs"] > 1
    assert r["method"] == "Paired t-test"


def test_factorial_power_estimate():
    r = ad.sample_size_factorial(0.25, groups=4)
    assert r["per_cell"] >= 1
    assert r["total_n_balanced"] == 4*r["per_cell"]
    assert "does not separately power" in r["assumptions"]


def test_attrition_adjustment():
    assert ad.attrition_adjustment(20, 20)["recruit_or_enrol"] == 25


def test_factorial_2x2_builds_four_cells():
    r = ad.factorial_2x2("Diet", ["NC", "HFD"], "Exposure", ["Vehicle", "MBP"])
    assert r["n_cells"] == 4
    assert r["cells"][0]["Diet"] == "NC"


def test_factorial_rejects_duplicate_levels():
    with pytest.raises(ValueError, match="unique"):
        ad.factorial_2x2("A", ["x", "x"], "B", ["y", "z"])


def subjects():
    return [
        {"animal_id": f"M{i}", "sex": "M", "litter_id": "L1", "cage_id": f"C{i}"}
        for i in range(1, 7)
    ] + [
        {"animal_id": f"F{i}", "sex": "F", "litter_id": "L2", "cage_id": f"D{i}"}
        for i in range(1, 7)
    ]


def test_randomization_is_reproducible_and_balanced_within_sex():
    a = ad.randomize_subjects(subjects(), ["Control", "Treated"], seed=42, stratify_by=["sex"])
    b = ad.randomize_subjects(subjects(), ["Control", "Treated"], seed=42, stratify_by=["sex"])
    assert a["assignments"] == b["assignments"]
    for sex in ["M", "F"]:
        counts = {g: sum(1 for x in a["assignments"]
                         if x["sex"] == sex and x["assigned_group"] == g)
                  for g in ["Control", "Treated"]}
        assert abs(counts["Control"]-counts["Treated"]) <= 1


def test_cage_randomization_keeps_cages_together():
    sub = [
        {"animal_id":"a1","sex":"M","litter_id":"L1","cage_id":"C1"},
        {"animal_id":"a2","sex":"M","litter_id":"L1","cage_id":"C1"},
        {"animal_id":"b1","sex":"F","litter_id":"L2","cage_id":"C2"},
        {"animal_id":"b2","sex":"F","litter_id":"L2","cage_id":"C2"},
    ]
    r = ad.randomize_subjects(sub, ["A","B"], seed=1, allocation_unit="cage")
    groups = {}
    for x in r["assignments"]:
        groups.setdefault(x["cage_id"], set()).add(x["assigned_group"])
    assert all(len(v)==1 for v in groups.values())


def test_cage_randomization_requires_cage_id():
    with pytest.raises(ValueError, match="cage_id"):
        ad.randomize_subjects([{"animal_id":"a"}], ["A","B"], allocation_unit="cage")


def test_allocation_export(tmp_path):
    r = ad.randomize_subjects(subjects(), ["A","B"], seed=2)
    path = tmp_path/"allocation.csv"
    ad.export_allocation_csv(r, str(path))
    assert "assigned_group" in path.read_text(encoding="utf-8-sig")
