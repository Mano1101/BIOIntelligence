import json
from biointel.core_universal_research import classify_input, ResearchCache, run_research

def test_classifier_recognizes_common_inputs():
    assert classify_input("GSE12345")["type"] == "geo_dataset"
    assert classify_input("PMID:12345678")["type"] == "publication"
    assert classify_input("ATGCGTACGTACGTACGTACGT")["type"] == "nucleic_acid_sequence"
    assert classify_input("TP53")["type"] == "gene_or_protein_candidate"

def test_cache_round_trip(tmp_path):
    cache=ResearchCache(tmp_path/"cache.sqlite")
    cache.put("UnitTest","TP53",[{"id":"1"}])
    assert cache.get("UnitTest","TP53") == [{"id":"1"}]

def test_offline_report_does_not_invent_missing_data(tmp_path):
    result=run_research("TP53",online=False,cache_path=tmp_path/"cache.sqlite",
                        selected_sources=["NCBI Gene","UniProt"])
    assert result["mode"] == "offline_cache_only"
    assert result["records"] == []
    assert result["ai_synthesis"]["status"] == "not_run"
    assert result["conflicts"]["status"] == "not_assessed"
    assert all(v["status"] == "not_cached" for v in result["source_status"].values())
