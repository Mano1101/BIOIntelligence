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


def test_every_connector_is_called_with_the_arguments_it_takes(monkeypatch, tmp_path):
    """No connector may fail before it reaches the network.

    Ensembl, STRING and Open Targets take the organism, and a hard-coded list
    of which connectors take it had left them out: all three failed every
    search with a TypeError, online or not.
    """
    import functools
    from biointel import core_universal_research as engine

    called = {}

    def stand_in(name, real):
        @functools.wraps(real)
        def connector(*args):
            called[name] = args
            return []
        return connector

    for name, real in list(engine.CONNECTORS.items()):
        monkeypatch.setitem(engine.CONNECTORS, name, stand_in(name, real))

    report = engine.run_research("TP53", "Homo sapiens", online=True,
                                 cache_path=tmp_path / "cache.sqlite")
    statuses = report.get("source_status") or {}
    failed = {k: v for k, v in statuses.items() if v.get("status") == "unavailable"}
    assert not failed, failed
    assert set(called) == set(engine.CONNECTORS)
    for name in ("Ensembl", "STRING", "Open Targets"):
        assert called[name] == ("TP53", "Homo sapiens"), name


def test_gene_page_ensembl_lookups_reach_the_network(monkeypatch, tmp_path):
    """Both Ensembl lookups on the gene page imported urllib.request inside
    the function after using urllib.parse, which made "urllib" local and
    raised UnboundLocalError before any request was made."""
    import urllib.error
    import urllib.request
    from biointel import core_gene_intelligence as gene

    asked = []

    def unreachable(request, timeout=None):
        asked.append(getattr(request, "full_url", request))
        raise urllib.error.URLError("no network in this test")

    monkeypatch.setattr(urllib.request, "urlopen", unreachable)
    for call in (lambda: gene._ensembl_gene("TP53", "Homo sapiens"),
                 lambda: gene._ensembl_regulatory("ENSG00000141510", "Homo sapiens")):
        try:
            call()
        except urllib.error.URLError:
            pass
    assert len(asked) == 2 and all("rest.ensembl.org" in url for url in asked)
