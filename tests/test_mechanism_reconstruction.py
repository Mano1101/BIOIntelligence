import pytest
from biointel.core_mechanism_reconstruction import (
    reconstruct_mechanism, to_mermaid, export_path_rows
)

def test_reconstructs_signed_path_and_net_positive_effect():
    records = [
        {"source":"EGFR","target":"RAS","relation":"activation","direction":"directed","pmid":"1"},
        {"source":"RAS","target":"RAF","relation":"activation","direction":"directed","pmid":"2"},
        {"source":"RAF","target":"MEK","relation":"activation","direction":"directed","pmid":"3"},
    ]
    result = reconstruct_mechanism(records, "EGFR", "MEK")
    assert result["n_nodes"] == 4
    assert len(result["paths"]) == 1
    assert result["paths"][0]["net_sign"] == 1
    assert result["paths"][0]["pmids"] == ["1","2","3"]

def test_two_inhibitions_produce_positive_sign_propagation():
    records = [
        {"source":"A","target":"B","relation":"inhibition","direction":"directed"},
        {"source":"B","target":"C","relation":"inhibition","direction":"directed"},
    ]
    result = reconstruct_mechanism(records, "A", "C")
    assert result["paths"][0]["net_sign"] == 1

def test_one_inhibition_produces_negative_sign_propagation():
    records = [
        {"source":"A","target":"B","relation":"activation","direction":"directed"},
        {"source":"B","target":"C","relation":"inhibition","direction":"directed"},
    ]
    result = reconstruct_mechanism(records, "A", "C")
    assert result["paths"][0]["net_sign"] == -1

def test_unsigned_physical_interaction_not_used_as_regulatory_edge():
    records = [
        {"source":"A","target":"B","relation":"physical_interaction","direction":"undirected"},
        {"source":"B","target":"C","relation":"activation","direction":"directed"},
    ]
    result = reconstruct_mechanism(records, "A", "C")
    assert result["n_contextual_records"] == 1
    assert result["n_regulatory_records"] == 1
    assert result["paths"] == []

def test_confidence_threshold_filters_edges():
    records = [
        {"source":"A","target":"B","relation":"activation","direction":"directed","confidence":0.4},
        {"source":"B","target":"C","relation":"activation","direction":"directed","confidence":0.9},
    ]
    result = reconstruct_mechanism(records, min_confidence=0.5)
    assert result["n_regulatory_records"] == 1
    assert result["rejected_records"][0]["reason"] == "below_confidence_threshold"

def test_mermaid_and_csv_exports():
    result = reconstruct_mechanism([
        {"source":"A","target":"B","relation":"activation","direction":"directed","pmid":"9"}
    ], "A", "B")
    diagram = to_mermaid(result)
    assert "activates" in diagram
    rows = export_path_rows(result)
    assert rows[0]["nodes"] == "A -> B"
    assert rows[0]["pmids"] == "9"

def test_cycle_detection():
    result = reconstruct_mechanism([
        {"source":"A","target":"B","relation":"activation","direction":"directed"},
        {"source":"B","target":"A","relation":"inhibition","direction":"directed"},
    ])
    assert result["cycles"]

def test_requires_both_endpoints():
    with pytest.raises(ValueError, match="both start and end"):
        reconstruct_mechanism([{"source":"A","target":"B","relation":"activation","direction":"directed"}],
                              source="A")

def test_invalid_confidence_threshold():
    with pytest.raises(ValueError, match="confidence"):
        reconstruct_mechanism([{"source":"A","target":"B","relation":"activation","direction":"directed"}],
                              min_confidence=2)
