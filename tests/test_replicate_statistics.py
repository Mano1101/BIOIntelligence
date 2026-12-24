import csv
import pytest
from biointel import core_replicate_statistics as rs


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["group", "biological_replicate", "technical_replicate",
                    "time", "species", "value"])
        w.writerows(rows)
    return path


def sample(tmp_path):
    rows = []
    # Three biological replicates per independent group, two technical wells each.
    for group, vals in [("control", [1.0, 1.2, 0.9]), ("treated", [2.0, 2.2, 1.8])]:
        for i, value in enumerate(vals, 1):
            for tech, delta in [("w1", -0.05), ("w2", 0.05)]:
                rows.append((group, f"{group}_{i}", tech, 0, "ERK_P", value + delta))
    return rs.load_replicate_dataset(str(write_csv(tmp_path / "data.csv", rows)))


def test_technical_replicates_averaged_before_testing(tmp_path):
    ds = sample(tmp_path)
    agg = rs.aggregate_technical_replicates(ds, "ERK_P", 0)
    assert agg["n_biological"] == 6
    assert agg["technical_rows"] == 12
    assert all(x["technical_n"] == 2 for x in agg["biological_observations"])


def test_welch_anova_uses_biological_n_and_pairwise_holm(tmp_path):
    result = rs.between_group_analysis(sample(tmp_path), "ERK_P", 0, "welch_anova")
    assert result["n_biological"] == 6
    assert result["n_technical_rows"] == 12
    assert result["p_value"] < 0.05
    assert result["pairwise_welch_holm"][0]["p_holm"] >= result["pairwise_welch_holm"][0]["p_raw"]


def test_ordinary_anova(tmp_path):
    result = rs.between_group_analysis(sample(tmp_path), "ERK_P", 0, "one_way_anova")
    assert result["method"] == "Ordinary one-way ANOVA"


def test_invalid_between_group_design_requires_two_replicates():
    ds = {"rows": [
        {"group":"A","biological_replicate":"a1","time":0,"species":"X","value":1},
        {"group":"B","biological_replicate":"b1","time":0,"species":"X","value":2},
    ]}
    with pytest.raises(ValueError, match="at least two"):
        rs.between_group_analysis(ds, "X", 0)


def test_paired_t_uses_matching_biological_ids(tmp_path):
    rows = []
    for rep, a, b in [("m1", 1, 2), ("m2", 2, 3), ("m3", 1.5, 2.5)]:
        rows.extend([("before", rep, "t1", 0, "X", a),
                     ("after", rep, "t1", 0, "X", b)])
    ds = rs.load_replicate_dataset(str(write_csv(tmp_path / "paired.csv", rows)))
    result = rs.paired_group_analysis(ds, "X", 0, "before", "after")
    assert result["n_matched_biological"] == 3
    assert result["mean_difference_a_minus_b"] == pytest.approx(-1)


def test_paired_t_requires_matched_replicates(tmp_path):
    rows = [("A", "a1", "t1", 0, "X", 1), ("A", "a2", "t1", 0, "X", 2),
            ("B", "b1", "t1", 0, "X", 3), ("B", "b2", "t1", 0, "X", 4)]
    ds = rs.load_replicate_dataset(str(write_csv(tmp_path / "unpaired.csv", rows)))
    with pytest.raises(ValueError, match="matched"):
        rs.paired_group_analysis(ds, "X", 0, "A", "B")


def test_friedman_repeated_measures(tmp_path):
    rows = []
    for rep, vals in [("m1", [1, 2, 3]), ("m2", [1.1, 2.1, 3.1]), ("m3", [0.9, 1.9, 2.9])]:
        for t, val in enumerate(vals):
            rows.append(("treated", rep, "t1", t, "X", val))
    ds = rs.load_replicate_dataset(str(write_csv(tmp_path / "rm.csv", rows)))
    result = rs.repeated_measures_friedman(ds, "X", "treated")
    assert result["n_biological"] == 3
    assert result["p_value"] < 0.05


def test_friedman_requires_three_times():
    ds = {"rows": [], "times": [0, 1]}
    with pytest.raises(ValueError, match="at least three"):
        rs.repeated_measures_friedman(ds, "X", "G")


def test_load_rejects_missing_biological_replicate(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("group,time,species,value\nA,0,X,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="biological_replicate"):
        rs.load_replicate_dataset(str(p))



def repeated_sample(tmp_path):
    rows = []
    for group, offset in [("control", 0.0), ("treated", 1.0)]:
        for i in range(1, 5):
            for t in [0, 1, 2]:
                value = 1 + offset + 0.4*t + i*0.03
                for tech in ["w1", "w2"]:
                    rows.append((group, f"animal{i}", tech, t, "ERK_P", value))
    return rs.load_replicate_dataset(str(write_csv(tmp_path / "repeated.csv", rows)))


def test_two_way_anova_group_time_terms(tmp_path):
    result = rs.two_way_anova(repeated_sample(tmp_path), "ERK_P")
    terms = {x["term"] for x in result["terms"]}
    assert "C(group)" in terms
    assert "C(time)" in terms
    assert "C(group):C(time)" in terms


def test_mixed_effects_repeated_measure_fit(tmp_path):
    result = rs.mixed_effects_group_time(repeated_sample(tmp_path), "ERK_P")
    assert result["n_biological_replicates"] == 8
    assert result["fixed_effects"]
    assert result["method"].startswith("Linear mixed-effects")
