from biointel import core_gene_intelligence as gi

def test_string_expansion_bounded_and_edge_labeling(monkeypatch):
    calls=[]
    def fake(url):
        calls.append(url)
        if "identifiers=TP53" in url:
            return [{"preferredName_A":"TP53","preferredName_B":"MDM2","score":0.9}]
        if "identifiers=MDM2" in url:
            return [{"preferredName_A":"MDM2","preferredName_B":"ATM","score":0.8}]
        return []
    monkeypatch.setattr(gi,"_get_json",fake)
    result=gi._string_expanded_network("TP53","human",2,5,400)
    assert result["actual_max_degree"]==2
    assert any(e["target"]=="ATM" for e in result["edges"])
    assert all(e["direct_physical_binding_proven"] is False for e in result["edges"])

def test_gene_map_integrates_new_public_sources(monkeypatch,tmp_path):
    monkeypatch.setattr(gi,"_ensembl_gene",lambda s,o:[{"source_database":"Ensembl","data":{"ensembl_gene_id":"ENSG_TEST","transcripts":[]}}])
    monkeypatch.setattr(gi,"_string_expanded_network",lambda *a:{"edges":[],"nodes":[],"actual_max_degree":1})
    monkeypatch.setattr(gi,"_reactome_gene_pathways",lambda *a:[])
    monkeypatch.setattr(gi,"_clinvar_gene_variants",lambda *a:[{"source_database":"NCBI ClinVar","title":"variant"}])
    monkeypatch.setattr(gi,"_geo_gene_datasets",lambda *a:[{"source_database":"NCBI GEO","title":"dataset"}])
    monkeypatch.setattr(gi,"_ensembl_regulatory",lambda *a:[{"source_database":"Ensembl Regulation","title":"enhancer"}])
    result=gi.build_gene_intelligence("TP53","Homo sapiens",True,tmp_path/"cache.sqlite",network_degree=2)
    assert len(result["variant_records"])==1
    assert len(result["expression_dataset_candidates"])==1
    assert len(result["regulatory_features"])==1
    assert result["interaction_network"]["degree"]==2

def test_clinvar_species_guard():
    import pytest
    with pytest.raises(ValueError): gi._clinvar_gene_variants("Trp53","Mus musculus")
