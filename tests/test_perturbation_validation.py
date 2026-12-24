import csv
import pytest
from biointel import core_sim
from biointel import core_molecular_perturbation as mp
from biointel import core_perturbation_validation as pv


MODEL = """# species
A = 1
B = 0
# parameters
k = 1
# reactions
activation: A -> B ; k*A
"""


def make_model():
    return core_sim.parse_model_text(MODEL)


def make_csv(tmp_path, rows=None):
    path = tmp_path / "measured.csv"
    rows = rows or [
        (0, "A", "control", 1, "c1"),
        (1, "A", "control", 1, "c1"),
        (0, "A", "treated", 1, "t1"),
        (1, "A", "treated", 1, "t1"),
        (0, "B", "control", 0, "c1"),
        (1, "B", "control", 0.5, "c1"),
        (0, "B", "treated", 0, "t1"),
        (1, "B", "treated", 0.1, "t1"),
    ]
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time", "species", "condition", "value", "replicate"])
        w.writerows(rows)
    return path


def test_load_retains_replicate_rows_and_conditions(tmp_path):
    ds = pv.load_perturbation_observations(str(make_csv(tmp_path)))
    assert ds["n_observations"] == 8
    assert ds["conditions"] == ["control", "treated"]
    assert ds["observations"][0]["replicate"] == "c1"


def test_load_requires_schema(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("time,species,value\n0,A,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="condition"):
        pv.load_perturbation_observations(str(p))


def test_validation_compares_control_and_perturbed_conditions(tmp_path):
    ds = pv.load_perturbation_observations(str(make_csv(tmp_path)))
    m = make_model()
    scenario = mp.build_molecular_perturbation(
        m, "GENE_A", "Gene knockdown", "parameter_scale", "k", 0.1)
    result = pv.validate_perturbation_experiment(
        m, ds, scenario, "control", "treated")
    assert result["n_compared_observations"] == 8
    assert {x["condition"] for x in result["condition_metrics"]} == {"control", "treated"}
    assert result["effects"]
    assert all("model_prediction" in x for x in result["rows"])


def test_validation_rejects_missing_condition(tmp_path):
    ds = pv.load_perturbation_observations(str(make_csv(tmp_path)))
    scenario = mp.build_molecular_perturbation(
        make_model(), "GENE_A", "Gene knockdown", "parameter_scale", "k", 0.1)
    with pytest.raises(ValueError, match="not found"):
        pv.validate_perturbation_experiment(make_model(), ds, scenario, "control", "KO")


def test_validation_rejects_unknown_species(tmp_path):
    ds = pv.load_perturbation_observations(str(make_csv(
        tmp_path, [(0, "NOT_IN_MODEL", "control", 0, "r1"),
                   (1, "NOT_IN_MODEL", "treated", 1, "r2")])))
    scenario = mp.build_molecular_perturbation(
        make_model(), "GENE_A", "Gene knockdown", "parameter_scale", "k", 0.1)
    with pytest.raises(ValueError, match="absent from ODE model"):
        pv.validate_perturbation_experiment(make_model(), ds, scenario, "control", "treated")


def test_export_contains_observed_and_predicted_values(tmp_path):
    ds = pv.load_perturbation_observations(str(make_csv(tmp_path)))
    m = make_model()
    scenario = mp.build_molecular_perturbation(
        m, "GENE_A", "Gene knockdown", "parameter_scale", "k", 0.1)
    result = pv.validate_perturbation_experiment(m, ds, scenario, "control", "treated")
    out = tmp_path / "out.csv"
    pv.export_validation_csv(result, str(out))
    content = out.read_text(encoding="utf-8-sig")
    assert "model_prediction" in content
    assert "residual_model_minus_observed" in content
