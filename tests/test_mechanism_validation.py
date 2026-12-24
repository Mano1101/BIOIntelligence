import pytest
from biointel.core_mechanism_validation import (
    parse_observation_table, validate_mechanism_observations,
    propose_validation_experiments
)

def test_parse_observation_csv():
    parsed=parse_observation_table(
        "mechanism_id,expected_direction,observed_direction,perturbation,readout,species,cell_type,timepoint\n"
        "M1,increase,increase,EGFR stimulation,ERK phosphorylation,9606,HEK293,15min\n"
    )
    assert parsed["n_observations"] == 1
    assert parsed["observations"][0]["species"] == "9606"

def test_rejects_invalid_direction():
    with pytest.raises(ValueError,match="Invalid direction"):
        parse_observation_table(
            "mechanism_id,expected_direction,observed_direction\nM1,up,down\n"
        )

def test_qualitative_validation_statuses():
    rows=[
        {"mechanism_id":"M1","expected_direction":"increase","observed_direction":"increase"},
        {"mechanism_id":"M2","expected_direction":"increase","observed_direction":"decrease"},
        {"mechanism_id":"M3","expected_direction":"decrease","observed_direction":"mixed"},
        {"mechanism_id":"M4","expected_direction":"unknown","observed_direction":"increase"},
    ]
    result=validate_mechanism_observations(rows)
    assert result["n_concordant"] == 1
    assert result["n_discordant"] == 1
    assert result["n_indeterminate"] == 2
    assert result["concordance_fraction"] == 0.5

def test_concordance_not_estimable_when_all_indeterminate():
    result=validate_mechanism_observations([
        {"expected_direction":"unknown","observed_direction":"mixed"}
    ])
    assert result["concordance_fraction"] is None

def test_experiment_suggestions_from_path():
    mechanism={"paths":[{
        "nodes":["EGFR","RAS","RAF"],
        "edges":[
            {"source":"EGFR","target":"RAS","relation":"activation","sign":1,"pmid":"1"},
            {"source":"RAS","target":"RAF","relation":"inhibition","sign":-1,"pmid":"2"},
        ]
    }]}
    suggestions=propose_validation_experiments(mechanism)
    assert len(suggestions)==2
    assert suggestions[0]["perturbation_node"]=="EGFR"
    assert "rescue experiment" in suggestions[0]["orthogonal_validation"][1].lower()
    assert suggestions[0]["evidence_pmids"] == ["1","2"]

def test_no_path_rejects_suggestions():
    with pytest.raises(ValueError,match="Reconstruct"):
        propose_validation_experiments({"paths":[]})

def test_observation_required_columns():
    with pytest.raises(ValueError,match="Missing required"):
        parse_observation_table("gene,readout\nA,B")

def test_empty_validation_rejected():
    with pytest.raises(ValueError,match="No independent"):
        validate_mechanism_observations([])
