import pytest
from biointel import core_sim
from biointel import core_molecular_perturbation as mp


MODEL = """# species
A = 1
B = 0
# parameters
k = 1
# reactions
activation: A -> B ; k*A
"""


def model():
    return core_sim.parse_model_text(MODEL)


def test_knockout_requires_explicit_reaction_mapping_and_blocks_flux():
    m = model()
    scenario = mp.build_molecular_perturbation(
        m, "GENE_A", "Gene knockout", "reaction_block", "activation")
    assert scenario["blocked_reactions"] == ["activation"]
    result = mp.compare_molecular_perturbation(
        m, "B", "GENE_A", "Gene knockout", "reaction_block", "activation",
        t_end=2, n_points=50)
    assert result["perturbed_final"] == pytest.approx(0)
    assert result["molecular_scenario"]["biological_target"] == "GENE_A"


def test_knockdown_scales_user_mapped_parameter():
    scenario = mp.build_molecular_perturbation(
        model(), "GENE_A", "Gene knockdown", "parameter_scale", "k", 0.25)
    assert scenario["parameter_overrides"] == {"k": 0.25}
    assert scenario["baseline_model_value"] == 1
    assert scenario["perturbed_model_value"] == 0.25


def test_overexpression_scales_initial_species():
    scenario = mp.build_molecular_perturbation(
        model(), "GENE_A", "Gene overexpression",
        "species_initial_scale", "A", 3)
    assert scenario["initial_overrides"] == {"A": 3}
    assert scenario["perturbed_model_value"] == 3


def test_receptor_activation_can_set_explicit_parameter():
    scenario = mp.build_molecular_perturbation(
        model(), "EGFR", "Receptor activation", "parameter_set", "k", 2.5)
    assert scenario["parameter_overrides"] == {"k": 2.5}


def test_incompatible_mapping_rejected():
    with pytest.raises(ValueError, match="requires one"):
        mp.build_molecular_perturbation(
            model(), "GENE_A", "Gene knockout", "parameter_scale", "k", 0.5)


def test_unknown_model_element_rejected():
    with pytest.raises(ValueError, match="not a parameter"):
        mp.build_molecular_perturbation(
            model(), "GENE_A", "Gene knockdown", "parameter_scale", "bad", 0.5)


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf")])
def test_invalid_magnitude_rejected(value):
    with pytest.raises(ValueError, match="finite and non-negative"):
        mp.build_molecular_perturbation(
            model(), "GENE_A", "Gene knockdown", "parameter_scale", "k", value)


def test_original_model_not_mutated_after_comparison():
    m = model()
    mp.compare_molecular_perturbation(
        m, "B", "GENE_A", "Gene knockdown", "parameter_scale", "k", 0.1,
        t_end=2, n_points=50)
    assert m.parameters["k"] == 1
