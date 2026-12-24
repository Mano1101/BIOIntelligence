import pytest
from biointel.core_ai_mechanism_discovery import rank_candidate_mechanisms, flatten_hypotheses

def _inputs():
    evidence=[
        {"source":"TP53","target":"MDM2","relation":"activation","direction":"directed","sign":1,
         "evidence_type":"genetic_perturbation","review_weight":4.0,"pmid":"111","source_database":"DB1"},
        {"source":"MDM2","target":"BAX","relation":"inhibition","direction":"directed","sign":-1,
         "evidence_type":"direct_biochemical","review_weight":4.0,"pmid":"222","source_database":"DB2"},
        {"source":"TP53","target":"BAX","relation":"physical_interaction","direction":"undirected",
         "sign":None,"evidence_type":"coimmunoprecipitation","pmid":"333"},
    ]
    overlay={
        "nodes":[
            {"node":"TP53","n_layers":3,"layers_present":["transcriptomics","proteomics","ptm"]},
            {"node":"MDM2","n_layers":2,"layers_present":["transcriptomics","proteomics"]},
            {"node":"BAX","n_layers":1,"layers_present":["transcriptomics"]},
        ],
        "n_nodes":3,"n_omics_matched_nodes":3
    }
    return evidence,overlay

def test_rank_candidate_signed_paths_and_trace_evidence():
    evidence,overlay=_inputs()
    result=rank_candidate_mechanisms(evidence,overlay)
    assert result["n_hypotheses"]==3
    h=next(x for x in result["hypotheses"] if len(x["nodes"])==3)
    assert h["nodes"]==["TP53","MDM2","BAX"]
    assert h["net_sign"]==-1
    assert h["pmids"]==["111","222"]
    assert h["priority_score"]<=100
    assert h["status"]=="candidate_hypothesis_not_validated"

def test_unsigned_interactions_do_not_create_path():
    evidence,overlay=_inputs()
    evidence=[evidence[2]]
    result=rank_candidate_mechanisms(evidence,overlay)
    assert result["n_hypotheses"]==0
    assert result["n_contextual_records"]==1

def test_omics_missing_nodes_are_flagged():
    evidence,overlay=_inputs()
    overlay["nodes"]=[{"node":"TP53","n_layers":1,"layers_present":["transcriptomics"]}]
    result=rank_candidate_mechanisms(evidence,overlay)
    assert "MDM2" in result["omics_coverage_gaps"]
    assert "BAX" in result["omics_coverage_gaps"]

def test_conflicting_signed_records_flagged_and_penalised():
    evidence,overlay=_inputs()
    evidence.append({"source":"TP53","target":"MDM2","relation":"inhibition",
                     "direction":"directed","sign":-1,"evidence_type":"genetic_perturbation",
                     "review_weight":4.0,"pmid":"444"})
    result=rank_candidate_mechanisms(evidence,overlay)
    h=next(x for x in result["hypotheses"] if "TP53 -> MDM2" in x["conflicting_edges"])
    assert h["score_components"]["conflict_penalty"]==5.0

def test_flatten_export():
    evidence,overlay=_inputs()
    rows=flatten_hypotheses(rank_candidate_mechanisms(evidence,overlay))
    assert rows[0]["rank"]==1
    assert "TP53 -> MDM2 -> BAX"==rows[0]["path"]

def test_required_inputs_and_limits():
    evidence,overlay=_inputs()
    with pytest.raises(ValueError,match="evidence records"):
        rank_candidate_mechanisms([],overlay)
    with pytest.raises(ValueError,match="network overlay"):
        rank_candidate_mechanisms(evidence,{})
    large=[{"source":f"N{i}","target":f"N{i+1}","direction":"directed","sign":1} for i in range(300)]
    with pytest.raises(ValueError,match="more than 300"):
        rank_candidate_mechanisms(large,{"nodes":[]})
