import pytest
from biointel.core_metabolic import (
    validate_fba_model, flux_variability_analysis, reaction_deletion_screen
)

# A small pathway: A -> B -> product; uptake and product secretion are bounded.
S = {
    "A": {"UPTAKE": 1, "R1": -1},
    "B": {"R1": 1, "R2": -1},
    "P": {"R2": 1, "EXPORT": -1},
}
BOUNDS = {"UPTAKE": (0, 10), "R1": (0, 1000), "R2": (0, 1000), "EXPORT": (0, 1000)}
OBJECTIVE = {"EXPORT": 1}

def test_validate_model_accepts_consistent_network():
    result = validate_fba_model(S, BOUNDS, OBJECTIVE)
    assert result["valid"] is True
    assert result["reaction_count"] == 4

def test_validate_model_reports_unknown_reaction():
    result = validate_fba_model({"A": {"NOPE": 1}}, BOUNDS, OBJECTIVE)
    assert result["valid"] is False
    assert any("unknown reactions" in e for e in result["errors"])

def test_fva_returns_flux_ranges():
    result = flux_variability_analysis(S, BOUNDS, OBJECTIVE, 0.9)
    assert result["status"] == "complete"
    assert result["ranges"]["R1"]["maximum"] == pytest.approx(10)
    assert result["ranges"]["R2"]["minimum"] == pytest.approx(9)

def test_reaction_deletion_screen_detects_essential_route_step():
    result = reaction_deletion_screen(S, BOUNDS, OBJECTIVE, ["R1", "R2"])
    assert result["status"] == "complete"
    assert result["deletions"]["R1"]["objective_value"] == pytest.approx(0)
    assert result["deletions"]["R2"]["objective_value"] == pytest.approx(0)

def test_fva_rejects_invalid_fraction():
    with pytest.raises(ValueError):
        flux_variability_analysis(S, BOUNDS, OBJECTIVE, 1.2)
