from biointel import core_cross_dataset as cross


def test_geo_parser_normalises_accession(monkeypatch):
    calls=[]
    def fake(url, timeout=22):
        calls.append(url)
        if "esearch.fcgi" in url:
            return {"esearchresult":{"idlist":["123"]}}
        return {"result":{"123":{"accession":"GSE123","title":"RNA-seq in microglia",
            "summary":"LPS response","taxon":"10090","n_samples":"12","gpl":"GPL1"}}}
    monkeypatch.setattr(cross,"_get_json",fake)
    rows=cross.search_geo("microglia LPS","Mus musculus",5)
    assert len(rows)==1
    assert rows[0]["source_record_id"]=="GSE123"
    assert rows[0]["module_route"]=="Transcriptomics"
    assert "GSE123" in rows[0]["url"]


def test_biostudies_parser(monkeypatch):
    monkeypatch.setattr(cross,"_get_json",lambda *a,**k:{"hits":[
        {"accession":"S-BIAD10","title":"Confocal microscopy of neurons","description":"Brain images"}]})
    rows=cross.search_biostudies("neurons")
    assert rows[0]["source_record_id"]=="S-BIAD10"
    assert rows[0]["module_route"]=="Imaging"


def test_cellxgene_parser(monkeypatch):
    monkeypatch.setattr(cross,"_get_json",lambda *a,**k:[
        {"collection_id":"abc-123","name":"Human brain cell atlas","description":"Single-cell brain data","organism":["Homo sapiens"]},
        {"collection_id":"def-456","name":"Mouse liver atlas","description":"Liver"}])
    rows=cross.search_cellxgene("brain")
    assert len(rows)==1
    assert rows[0]["source_record_id"]=="abc-123"
    assert rows[0]["module_route"]=="Multi-omics"


def test_idr_gene_annotation_parser(monkeypatch):
    monkeypatch.setattr(cross,"_get_json",lambda *a,**k:{"results":{"results":[
        {"id":77,"key_values":[{"name":"Gene Symbol","value":"TP53"}]}]}})
    rows=cross.search_idr("TP53")
    assert rows[0]["source_record_id"]=="77"
    assert "img_detail/77" in rows[0]["url"]


def test_cross_dataset_search_aggregates_sources_and_portals(monkeypatch,tmp_path):
    monkeypatch.setattr(cross,"search_geo",lambda *a,**k:[
        cross._record("NCBI GEO","GSE1","Test GEO","https://example.org/GSE1",route="Transcriptomics")])
    monkeypatch.setattr(cross,"search_sra",lambda *a,**k:[])
    monkeypatch.setattr(cross,"search_biostudies",lambda *a,**k:[])
    monkeypatch.setattr(cross,"search_cellxgene",lambda *a,**k:[])
    monkeypatch.setattr(cross,"search_idr",lambda *a,**k:[])
    result=cross.search_cross_datasets("TP53",categories=["datasets"],cache_path=tmp_path/"cache.sqlite")
    assert result["summary"]["live_records"]==1
    assert result["summary"]["portal_links"]>=1
    assert any(r["source_database"]=="NCBI GEO" for r in result["records"])
    assert result["result_navigation"]["double_click"].startswith("Open")


def test_offline_search_uses_cached_records(monkeypatch,tmp_path):
    monkeypatch.setattr(cross,"search_geo",lambda *a,**k:[
        cross._record("NCBI GEO","GSE2","Cached","https://example.org/GSE2")])
    cache=tmp_path/"cache.sqlite"
    cross.search_cross_datasets("TP53",categories=["datasets"],cache_path=cache)
    result=cross.search_cross_datasets("TP53",categories=["datasets"],online=False,cache_path=cache)
    assert any(r["source_record_id"]=="GSE2" for r in result["records"])
    assert result["source_status"]["NCBI GEO"]["status"]=="offline_cache"


def test_legacy_connector_rows_receive_module_route(monkeypatch,tmp_path):
    from biointel import core_universal_research
    monkeypatch.setitem(core_universal_research.CONNECTORS,"UniProt",
        lambda *a:[{"source_database":"UniProt","source_record_id":"P04637",
                    "title":"TP53","url":"https://www.uniprot.org/uniprotkb/P04637",
                    "data":{},"evidence_type":"curated protein annotation"}])
    result=cross.search_cross_datasets("TP53",categories=["proteins"],cache_path=tmp_path/"cache.sqlite")
    row=next(r for r in result["records"] if r["source_database"]=="UniProt")
    assert row["module_route"]=="Protein Analysis"
    assert row["record_type"]=="annotation"
