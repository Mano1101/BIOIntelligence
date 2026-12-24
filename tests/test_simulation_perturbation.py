import pytest
from biointel import core_sim as sim


MODEL = """# species
A = 1
B = 0
# parameters
k = 1
# reactions
activation: A -> B ; k*A
"""


def test_parameter_stimulation_changes_trajectory():
    model = sim.parse_model_text(MODEL)
    result = sim.compare_perturbation(model, "B", {"k": 2.0}, t_end=2, n_points=50)
    assert result["perturbed_final"] > result["baseline_final"]
    assert result["fold_change"] > 1


def test_blocked_reaction_removes_flux():
    model = sim.parse_model_text(MODEL)
    result = sim.compare_perturbation(model, "B", blocked_reactions=["activation"],
                                      t_end=2, n_points=50)
    assert result["perturbed_final"] == pytest.approx(0.0)
    assert result["baseline_final"] > 0


def test_initial_species_override_applied_to_copy():
    model = sim.parse_model_text(MODEL)
    result = sim.compare_perturbation(model, "B", initial_overrides={"A": 2.0},
                                      t_end=1, n_points=50)
    assert result["perturbed_final"] > result["baseline_final"]
    assert model.species["A"] == 1.0


def test_unknown_parameter_and_reaction_rejected():
    model = sim.parse_model_text(MODEL)
    with pytest.raises(ValueError, match="Unknown parameter"):
        sim.simulate_perturbation(model, {"bad": 2})
    with pytest.raises(ValueError, match="Unknown reaction"):
        sim.simulate_perturbation(model, blocked_reactions=["bad"])


def test_negative_initial_value_rejected():
    model = sim.parse_model_text(MODEL)
    with pytest.raises(ValueError, match="non-negative"):
        sim.simulate_perturbation(model, initial_overrides={"A": -1})


def test_mapk_preset_parses_and_simulates():
    model = sim.parse_model_text(
        sim.PRESETS["MAPK/ERK receptor signalling cascade"]["text"])
    result = sim.simulate_ode(model, t_end=10, n_points=100)
    assert result.success
    assert result.series("ERK_P")[-1] > 0
