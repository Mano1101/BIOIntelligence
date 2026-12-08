"""The Literature panel's PubMed search.

The Search button called ``core_literature.search_pubmed``, which did not
exist. Qt swallows exceptions raised inside a slot, so the AttributeError went
to sys.excepthook and the button simply did nothing -- which looked like a
broken search service rather than a missing function.

These tests run offline: the two E-utilities calls are stubbed with response
shapes taken from the documented formats, so the parsing and the contract the
panel depends on are checked without needing the network.
"""
import pytest

from biointel import core_literature as lit

# -- an esearch response, as documented: esearchresult.count and .idlist ----
ESEARCH = {"esearchresult": {"count": "4821", "retmax": "2",
                             "idlist": ["11846609", "2440339"]}}

# -- an efetch PubmedArticleSet covering the shapes that actually occur:
#    a structured abstract, a collective author, a MedlineDate, and a record
#    with neither abstract nor DOI.
EFETCH = """<?xml version="1.0"?>
<PubmedArticleSet>
 <PubmedArticle>
  <MedlineCitation>
   <PMID Version="1">11846609</PMID>
   <Article>
    <Journal>
     <JournalIssue><PubDate><Year>2001</Year><Month>Dec</Month></PubDate></JournalIssue>
     <Title>Methods (San Diego, Calif.)</Title>
     <ISOAbbreviation>Methods</ISOAbbreviation>
    </Journal>
    <ArticleTitle>Analysis of relative gene expression data.</ArticleTitle>
    <Abstract>
     <AbstractText Label="BACKGROUND">The two most commonly used methods.</AbstractText>
     <AbstractText Label="RESULTS">The 2(-Delta Delta C(T)) method.</AbstractText>
    </Abstract>
    <AuthorList>
     <Author><LastName>Livak</LastName><Initials>KJ</Initials></Author>
     <Author><LastName>Schmittgen</LastName><Initials>TD</Initials></Author>
    </AuthorList>
   </Article>
  </MedlineCitation>
  <PubmedData><ArticleIdList>
   <ArticleId IdType="pubmed">11846609</ArticleId>
   <ArticleId IdType="doi">10.1006/meth.2001.1262</ArticleId>
  </ArticleIdList></PubmedData>
 </PubmedArticle>
 <PubmedArticle>
  <MedlineCitation>
   <PMID Version="1">2440339</PMID>
   <Article>
    <Journal>
     <JournalIssue><PubDate><MedlineDate>1987 Apr-Jun</MedlineDate></PubDate></JournalIssue>
     <Title>Analytical Biochemistry</Title>
    </Journal>
    <ArticleTitle>Single-step method of RNA isolation.</ArticleTitle>
    <AuthorList>
     <Author><CollectiveName>The Study Group</CollectiveName></Author>
    </AuthorList>
   </Article>
  </MedlineCitation>
 </PubmedArticle>
</PubmedArticleSet>
"""


class FakeResponse:
    def __init__(self, payload=None, text=""):
        self._payload, self.text = payload, text

    def raise_for_status(self):
        return None

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


@pytest.fixture
def stub_eutils(monkeypatch):
    """Answer esearch and efetch, and record what was asked for."""
    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs.get("params") or {}))
        if "esearch" in url:
            return FakeResponse(payload=ESEARCH)
        return FakeResponse(text=EFETCH)

    monkeypatch.setattr(lit.requests, "get", fake_get)
    return calls


# -- the contract the panel reads -----------------------------------------

def test_the_function_the_panel_calls_exists():
    assert hasattr(lit, "search_pubmed"), \
        "mod_literature.run_search calls core_literature.search_pubmed"


def test_result_carries_every_field_the_panel_reads(stub_eutils):
    result = lit.search_pubmed("rna isolation", 2)
    for field in ("query", "total_matches", "articles", "method", "limitations"):
        assert field in result, f"the panel reads res[{field!r}]"
    for article in result["articles"]:
        for field in ("pmid", "title", "journal", "pubdate", "doi", "authors",
                      "abstract", "url"):
            assert field in article, f"the panel reads article[{field!r}]"


def test_total_matches_is_the_whole_count_not_the_page(stub_eutils):
    result = lit.search_pubmed("rna isolation", 2)
    assert result["total_matches"] == 4821
    assert len(result["articles"]) == 2


# -- parsing ---------------------------------------------------------------

def test_structured_abstract_keeps_its_section_labels():
    first = lit.parse_pubmed_xml(EFETCH)[0]
    assert first["abstract"].startswith("BACKGROUND: ")
    assert "RESULTS: The 2(-Delta Delta C(T)) method." in first["abstract"]


def test_doi_is_read_from_the_article_id_list():
    assert lit.parse_pubmed_xml(EFETCH)[0]["doi"] == "10.1006/meth.2001.1262"


def test_journal_prefers_the_iso_abbreviation_then_falls_back():
    articles = lit.parse_pubmed_xml(EFETCH)
    assert articles[0]["journal"] == "Methods"
    assert articles[1]["journal"] == "Analytical Biochemistry"


def test_dates_handle_both_year_month_and_medline_date():
    articles = lit.parse_pubmed_xml(EFETCH)
    assert articles[0]["pubdate"] == "2001 Dec"
    assert articles[1]["pubdate"] == "1987 Apr-Jun"


def test_collective_authors_are_kept():
    assert lit.parse_pubmed_xml(EFETCH)[1]["authors"] == ["The Study Group"]


def test_a_record_with_no_abstract_or_doi_is_still_returned():
    """The panel shows its own message for these; dropping them would be wrong."""
    second = lit.parse_pubmed_xml(EFETCH)[1]
    assert second["pmid"] == "2440339"
    assert second["abstract"] == ""
    assert second["doi"] == ""


def test_pmid_link_points_at_the_record():
    assert lit.parse_pubmed_xml(EFETCH)[0]["url"] == "https://pubmed.ncbi.nlm.nih.gov/11846609/"


def test_relevance_order_from_ncbi_is_preserved(stub_eutils, monkeypatch):
    """efetch returns records in PMID order, not the order they were asked for."""
    reversed_set = EFETCH.replace("11846609", "TMP").replace("2440339", "11846609") \
                         .replace("TMP", "2440339")

    def fake_get(url, **kwargs):
        return FakeResponse(payload=ESEARCH) if "esearch" in url \
            else FakeResponse(text=reversed_set)

    monkeypatch.setattr(lit.requests, "get", fake_get)
    result = lit.search_pubmed("anything", 2)
    assert [a["pmid"] for a in result["articles"]] == ESEARCH["esearchresult"]["idlist"]


# -- requests ---------------------------------------------------------------

def test_both_calls_identify_the_tool_as_ncbi_asks(stub_eutils):
    lit.search_pubmed("rna isolation", 2)
    assert len(stub_eutils) == 2, "a search is esearch then efetch"
    for url, params in stub_eutils:
        assert params["tool"] == "BIOINTELLIGENCE"
        assert params["db"] == "pubmed"


def test_an_api_key_and_email_are_passed_through_when_given(stub_eutils):
    lit.search_pubmed("x", 1, email="me@lab.org", api_key="KEY")
    for _url, params in stub_eutils:
        assert params["email"] == "me@lab.org"
        assert params["api_key"] == "KEY"


def test_nothing_is_fetched_when_the_search_found_nothing(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return FakeResponse(payload={"esearchresult": {"count": "0", "idlist": []}})

    monkeypatch.setattr(lit.requests, "get", fake_get)
    result = lit.search_pubmed("zzzz", 5)
    assert result["articles"] == [] and result["total_matches"] == 0
    assert len(calls) == 1, "efetch must not be called with an empty id list"


# -- failures the user can act on ------------------------------------------

@pytest.mark.parametrize("query", ["", "   "])
def test_an_empty_query_is_refused_before_any_request(query, monkeypatch):
    monkeypatch.setattr(lit.requests, "get",
                        lambda *a, **k: pytest.fail("no request should be made"))
    with pytest.raises(ValueError):
        lit.search_pubmed(query)


@pytest.mark.parametrize("count", [0, -1, 101])
def test_an_impossible_result_count_is_refused(count, monkeypatch):
    monkeypatch.setattr(lit.requests, "get",
                        lambda *a, **k: pytest.fail("no request should be made"))
    with pytest.raises(ValueError):
        lit.search_pubmed("tp53", count)


def test_a_network_failure_says_so_in_words(monkeypatch):
    def boom(*a, **k):
        raise lit.requests.ConnectionError("no route to host")

    monkeypatch.setattr(lit.requests, "get", boom)
    with pytest.raises(RuntimeError, match="Could not reach PubMed"):
        lit.search_pubmed("tp53", 5)


def test_an_error_from_ncbi_is_reported_not_swallowed(monkeypatch):
    monkeypatch.setattr(lit.requests, "get", lambda *a, **k: FakeResponse(
        payload={"esearchresult": {"ERROR": "Invalid field"}}))
    with pytest.raises(RuntimeError, match="Invalid field"):
        lit.search_pubmed("bad[[field]", 5)


def test_unparseable_xml_is_reported_not_swallowed():
    with pytest.raises(RuntimeError, match="could not be parsed"):
        lit.parse_pubmed_xml("<PubmedArticleSet><unclosed>")


def test_method_and_limitations_are_stated(stub_eutils):
    result = lit.search_pubmed("tp53", 1)
    assert "E-utilities" in result["method"]
    assert "not evidence" in result["limitations"]
