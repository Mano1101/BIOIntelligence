import pytest
from biointel.core_multiomics import parse_layer_table, integrate_layers
from biointel.core_multiomics_network import integrate_multiomics_network, flatten_network_overlay

def _multiomics():
    layers={
        "transcriptomics":parse_layer_table(
            "feature_id,effect,adjusted_p_value\nTP53,1.2,0.01\nMDM2,-0.8,0.03\n","transcriptomics")["rows"],
        "proteomics":parse_layer_table(
            "feature_id,gene_id,effect,adjusted_p_value\nP53,0.5,0.04\n","proteomics")["rows"],
    }
    return integrate_layers(layers)

def test_overlay_preserves_evidence_edges_and_adds_omics_annotations():
    records=[
        {"source":"TP53","target":"MDM2","relation":"activation","direction":"directed",
         "sign":1,"evidence_type":"genetic_perturbation","pmid":"123"},
        {"source":"MDM2","target":"BAX","relation":"physical_interaction","direction":"undirected",
         "sign":None,"evidence_type":"coip"},
    ]
    result=integrate_multiomics_network(records,_multiomics())
    assert result["n_edges"]==2
    assert result["edges"][0]["relation"]=="activation"
    assert result["edges"][0]["sign"]==1
    assert result["edges"][0]["omics_coverage"]=="both_endpoints"
    assert result["edges"][1]["omics_coverage"]=="source_only"
    assert result["edges"][1]["edge_relation_class"]=="contextual_or_unsigned"

def test_omics_does_not_create_network_edges():
    records=[{"source":"TP53","target":"MDM2","relation":"activation","direction":"directed","sign":1}]
    result=integrate_multiomics_network(records,_multiomics())
    assert result["n_edges"]==1

def test_node_alias_mapping_is_explicit():
    records=[{"source":"P53","target":"MDM2","relation":"activation","direction":"directed","sign":1}]
    result=integrate_multiomics_network(records,_multiomics(),{"P53":"TP53"})
    assert result["edges"][0]["source_omics_match"] is True

def test_reports_no_omics_match():
    records=[{"source":"EGFR","target":"BRAF","relation":"physical_interaction","direction":"undirected"}]
    result=integrate_multiomics_network(records,_multiomics())
    assert result["n_omics_matched_nodes"]==0
    assert result["edge_coverage"]["neither_endpoint"]==1

def test_missing_inputs_rejected():
    with pytest.raises(ValueError,match="evidence records"):
        integrate_multiomics_network([],_multiomics())
    with pytest.raises(ValueError,match="Run multi-omics"):
        integrate_multiomics_network([{"source":"A","target":"B"}],{})

def test_flatten_export_retains_pmids_and_coverage():
    records=[{"source":"TP53","target":"MDM2","relation":"activation","direction":"directed",
              "sign":1,"pmid":"321"}]
    rows=flatten_network_overlay(integrate_multiomics_network(records,_multiomics()))
    assert rows[0]["pmid"]=="321"
    assert rows[0]["omics_coverage"]=="both_endpoints"
