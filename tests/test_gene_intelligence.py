from biointel import core_gene_intelligence as gi

def test_gene_map_explicitly_reports_unavailable_domains(tmp_path, monkeypatch):
    def fake_ensembl(symbol, organism):
        return [{"source_database":"Ensembl","data":{
            "ensembl_gene_id":"ENSG_TEST","description":"test gene","biotype":"protein_coding",
            "chromosome":"17","start":100,"end":200,"strand":1,"assembly_name":"GRCh38",
            "transcripts":[{"id":"ENST_TEST","translation":{"id":"ENSP_TEST"}}]}}]
    def fake_string(symbol, organism, limit, score):
        return [{"source_database":"STRING","title":"MDM2","data":{"score":0.9}}]
    def fake_reactome(symbol, organism):
        return [{"source_database":"Reactome","title":"p53 pathway","data":{"species":"Homo sapiens"}}]
    monkeypatch.setattr(gi,"_ensembl_gene",fake_ensembl)
    monkeypatch.setattr(gi,"_string_network",fake_string)
    monkeypatch.setattr(gi,"_reactome_gene_pathways",fake_reactome)
    result=gi.build_gene_intelligence("TP53","Homo sapiens",True,tmp_path/"cache.sqlite")
    assert result["gene_overview"]["genomic_location"]["chromosome"]=="17"
    assert result["transcripts"][0]["id"]=="ENST_TEST"
    assert result["interaction_network"]["records"][0]["title"]=="MDM2"
    assert result["pathways"]["records"][0]["title"]=="p53 pathway"
    assert "expression" in result["not_yet_integrated"]

def test_gene_map_offline_without_cache_is_transparent(tmp_path):
    result=gi.build_gene_intelligence("TP53","Homo sapiens",False,tmp_path/"empty.sqlite")
    assert result["records"]==[]
    assert all(v["status"]=="not_cached" for v in result["source_status"].values())
    assert any("No knockout" in x for x in result["limitations"])

def test_unknown_species_not_silently_mapped():
    import pytest
    with pytest.raises(ValueError):
        gi._ensembl_gene("TP53","Unknown organism")
