import pytest
from biointel import core_literature as lit

class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def raise_for_status(self):
        pass
    def json(self):
        return self.payload

def test_search_parses_europe_pmc_metadata(monkeypatch):
    payload = {"hitCount": 1, "resultList": {"result": [{
        "title": "TP53 interacts with MDM2", "authorString": "Smith J",
        "journalTitle": "Example Journal", "pubYear": "2024", "pmid": "123",
        "pmcid": "PMC123", "doi": "10.1/example", "abstractText": "TP53 binds MDM2.",
        "isOpenAccess": "Y", "source": "MED"
    }]}}
    monkeypatch.setattr(lit.requests, "get",
        lambda *a, **k: FakeResponse(payload))
    result = lit.search_literature("TP53 AND MDM2")
    assert result["hit_count"] == 1
    article = result["articles"][0]
    assert article["pmid"] == "123"
    assert article["is_open_access"] is True
    assert article["article_url"].endswith("/123")

def test_search_rejects_empty_query():
    with pytest.raises(ValueError, match="query"):
        lit.search_literature(" ")

def test_pair_extraction_is_candidate_only():
    articles = [{"title":"Study", "abstract":"TP53 directly binds MDM2 and inhibits its activity.",
                 "pmid":"123", "year":"2022"}]
    rows = lit.extract_pair_candidates(articles, "TP53", "MDM2")
    assert len(rows) == 1
    assert "physical_interaction" in rows[0]["candidate_relation_terms"]
    assert "inhibition" in rows[0]["candidate_relation_terms"]
    assert rows[0]["review_status"] == "needs_manual_review"
    assert "candidate only" in rows[0]["interpretation"]

def test_pair_extraction_does_not_invent_relationship_from_co_mention():
    articles = [{"abstract":"TP53 and MDM2 were measured in the same cohort."}]
    rows = lit.extract_pair_candidates(articles, "TP53", "MDM2")
    assert rows[0]["candidate_relation_terms"] == []

def test_pair_validation():
    with pytest.raises(ValueError, match="two distinct"):
        lit.extract_pair_candidates([], "TP53", "TP53")

def test_citation_metadata_validation():
    result = lit.validate_citation_fields({"title":"Title", "year":"2024", "pmid":"123"})
    assert result["has_stable_identifier"]
    assert result["metadata_status"] == "metadata_present"
    assert "do not verify" in result["warning"]

def test_bad_xml_rejected():
    with pytest.raises(ValueError, match="well formed"):
        lit.fulltext_xml_to_text("<article>")
