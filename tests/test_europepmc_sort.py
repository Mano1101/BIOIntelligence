"""Europe PMC sorting.

"Newest first" folded the sort into the query as
``... AND FIRST_PDATE_D:[* TO *] sort_date:y``. FIRST_PDATE_D is a sort field,
not a searchable one, so that clause matched nothing and the sort returned an
empty result. Europe PMC sorts through its own ``sort`` request parameter,
written "<field> asc|desc".
"""
import pytest

from biointel import core_literature as lit

PAYLOAD = {"hitCount": 12,
           "resultList": {"result": [
               {"title": "A paper", "authorString": "Author A", "pmid": "123",
                "pmcid": "PMC9", "doi": "10.1/x", "pubYear": "2021",
                "firstPublicationDate": "2021-03-15", "abstractText": "Text.",
                "isOpenAccess": "Y", "journalTitle": "J Test", "source": "MED"}]}}


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return PAYLOAD


@pytest.fixture
def captured(monkeypatch):
    seen = {}

    def fake_get(url, **kwargs):
        seen.update(kwargs.get("params") or {})
        return FakeResponse()

    monkeypatch.setattr(lit.requests, "get", fake_get)
    return seen


def test_date_sort_uses_the_sort_parameter(captured):
    lit.search_literature("malaria", sort="FIRST_PDATE_D")
    assert captured.get("sort") == "P_PDATE_D desc"


def test_citation_sort_uses_the_sort_parameter(captured):
    lit.search_literature("malaria", sort="CITED")
    assert captured.get("sort") == "CITED desc"


def test_relevance_sends_no_sort_parameter(captured):
    lit.search_literature("malaria", sort="RELEVANCE")
    assert "sort" not in captured


@pytest.mark.parametrize("sort", ["FIRST_PDATE_D", "CITED", "RELEVANCE"])
def test_no_sort_token_leaks_into_the_query(captured, sort):
    """The old form put sort tokens and a bogus field filter in the query."""
    lit.search_literature("malaria", sort=sort)
    query = captured["query"]
    for leak in ("sort_date:y", "sort_cited:y", "FIRST_PDATE_D"):
        assert leak not in query, f"{leak!r} is still being sent in the query: {query}"


def test_open_access_filter_still_goes_in_the_query(captured):
    lit.search_literature("malaria", sort="CITED", open_access_only=True)
    assert "OPEN_ACCESS:y" in captured["query"]
    assert captured["sort"] == "CITED desc"


def test_year_is_a_year_and_the_full_date_is_kept_separately(captured):
    """The 'year' field held a full ISO date, so it read as 2021-03-15."""
    article = lit.search_literature("malaria")["articles"][0]
    assert article["year"] == "2021"
    assert article["first_publication_date"] == "2021-03-15"


def test_an_unsupported_sort_is_refused(monkeypatch):
    monkeypatch.setattr(lit.requests, "get",
                        lambda *a, **k: pytest.fail("no request should be made"))
    with pytest.raises(ValueError):
        lit.search_literature("malaria", sort="BY_VIBES")


def test_user_agent_matches_the_shipped_version():
    from biointel.shell import APP_VERSION
    assert APP_VERSION in lit.USER_AGENT
