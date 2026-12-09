from pathlib import Path
from biointel import core_dataset_workflow as flow


def test_geo_file_discovery_lists_only_real_links(monkeypatch):
    monkeypatch.setattr(flow,"_html_links",lambda url:[url+"GSE123_series_matrix.txt.gz",url+"../",url+"supplementary_files/"] if not url.endswith("suppl/") else [url+"sample_counts.csv"])
    result=flow.list_dataset_files({"source_database":"NCBI GEO","source_record_id":"GSE123","title":"test","url":"https://geo.test"})
    assert result["file_count"]==2
    assert all(x["url"].startswith("https://") for x in result["files"])


def test_sra_file_parser_returns_fastq_links(monkeypatch):
    monkeypatch.setattr(flow,"_json",lambda url:[{"fastq_ftp":"ftp.sra.ebi.ac.uk/vol1/a.fastq.gz;ftp.sra.ebi.ac.uk/vol1/b.fastq.gz","fastq_bytes":"10;20","fastq_md5":"a"*32+";"+"b"*32}])
    rows=flow._sra_files("SRR1")
    assert len(rows)==2 and rows[0]["file_type"]=="gz"
    assert rows[0]["size_bytes"]==10


def test_file_walk_extracts_direct_urls():
    rows=flow._walk_files({"files":[{"fileName":"counts.csv","url":"https://www.ebi.ac.uk/files/counts.csv","size":42}]},"BioStudies")
    assert rows[0]["name"]=="counts.csv"
    assert rows[0]["size_bytes"]==42


def test_download_rejects_untrusted_hosts(tmp_path):
    try: flow.download_dataset_file({"url":"https://example.com/data.csv"},tmp_path)
    except ValueError as e: assert "blocked" in str(e).lower()
    else: raise AssertionError("untrusted host should be rejected")


def test_download_streams_and_hashes(monkeypatch,tmp_path):
    class Response:
        headers={"Content-Length":"5"}
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def geturl(self): return "https://ftp.ncbi.nlm.nih.gov/data.csv"
        def read(self,n=-1):
            if not hasattr(self,"sent"): self.sent=True; return b"hello"
            return b""
    monkeypatch.setattr(flow.urllib.request,"urlopen",lambda *a,**k:Response())
    result=flow.download_dataset_file({"url":"https://ftp.ncbi.nlm.nih.gov/data.csv"},tmp_path)
    assert Path(result["path"]).read_bytes()==b"hello"
    assert len(result["sha256"])==64


def test_comparison_marks_sources_without_hits():
    rows=[{"record_type":"dataset","source_database":"NCBI GEO","source_record_id":"GSE1","modality":"expression"}]
    result=flow.compare_dataset_records(rows,"TP53",{"NCBI GEO":{"status":"success"},"IDR":{"status":"no_results"}})
    assert result["missing_data"]["sources_without_hits"]==["IDR"]
    assert "not assessed" in result["agreement_assessment"].lower()


def test_synthesis_does_not_invent_confidence():
    result=flow.synthesize_dataset_evidence([{"record_type":"dataset","source_database":"GEO","source_record_id":"GSE1","evidence_type":"dataset_metadata"}],"TP53")
    assert result["confidence"]["score"] is None
    assert result["overall_status"]=="metadata_only"
