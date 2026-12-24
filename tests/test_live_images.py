"""Tests for the live image resolver and the search-term map.

Nothing here touches the network. Every call goes through an injected
fetcher that returns a hand-built answer, so what is being tested is this
build's reading of an answer, not Wikimedia's uptime.

The answers below are shaped to match the Commons API as documented for
``formatversion=2``: ``query.pages`` is a list, ``imageinfo`` is a list of
one, and licence text sits in ``extmetadata.LicenseShortName.value``.
"""

from __future__ import annotations

import json

import pytest

from biointel import core_resources as res
from biointel import ui_image_terms as terms
from biointel import ui_live_images as live

MASTER = None


def _page(title="File:Example.jpg", licence="CC BY-SA 4.0",
          artist="A Photographer", mime="image/jpeg", width=1200,
          url="https://upload.wikimedia.org/wikipedia/commons/a/a0/Ex.jpg"):
    return {
        "title": title,
        "imageinfo": [{
            "url": url,
            "thumburl": url.replace("/commons/", "/commons/thumb/") + "/640px.jpg",
            "thumbwidth": 640, "thumbheight": 480,
            "descriptionurl": "https://commons.wikimedia.org/wiki/" + title,
            "mime": mime, "width": width, "height": int(width * 0.75),
            "extmetadata": {
                "LicenseShortName": {"value": licence},
                "Artist": {"value": f'<a href="/wiki/User:X">{artist}</a>'},
                "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0/"},
            },
        }],
    }


def _answer(*pages):
    return {"data": {"batchcomplete": True, "query": {"pages": list(pages)}}}


def _fetcher(payload):
    def call(url, **kwargs):
        call.urls.append(url)
        if isinstance(payload, Exception):
            raise payload
        return payload
    call.urls = []
    return call


# -- the licence gate -------------------------------------------------------

@pytest.mark.parametrize("statement", [
    "CC0", "CC0 1.0", "Public domain", "PD-US", "PD-old-70",
    "CC BY 4.0", "CC BY-SA 3.0", "CC-BY-SA-4.0", "cc by 2.0",
])
def test_free_licences_are_allowed(statement):
    assert live.licence_allowed(statement)


@pytest.mark.parametrize("statement", [
    "CC BY-NC 4.0", "CC BY-NC-SA 3.0", "CC BY-ND 4.0",
    "Fair use", "Non-free logo", "GFDL", "All rights reserved",
    "", "   ", "Copyrighted free use with restrictions",
])
def test_unfree_licences_are_refused(statement):
    assert not live.licence_allowed(statement)


def test_noncommercial_cannot_pass_on_the_by_pattern():
    """The reason refusals are tested before permissions.

    "CC BY-NC 4.0" contains "CC BY". If the allow patterns ran first it
    would be accepted, and this build would redistribute a file it may not.
    """
    assert "CC BY" in "CC BY-NC 4.0"
    assert not live.licence_allowed("CC BY-NC 4.0")


def test_a_licence_that_is_not_stated_is_not_assumed_free():
    answer = _answer(_page(licence=""))
    found = live.resolve("flow cytometer", fetch=_fetcher(answer))
    assert found.reason == "licence_blocked"
    assert "licence not stated" in found.refused


# -- the five outcomes ------------------------------------------------------

def test_ok_carries_the_api_s_own_licence_and_artist():
    answer = _answer(_page(licence="CC BY 4.0", artist="Jane Doe"))
    found = live.resolve("western blot", fetch=_fetcher(answer))
    assert found.ok
    assert found.licence == "CC BY 4.0"
    assert found.artist == "Jane Doe"          # HTML stripped
    assert found.attribution == "Wikimedia Commons · Jane Doe · CC BY 4.0"


def test_no_result_when_the_api_answered_with_nothing():
    found = live.resolve("x", fetch=_fetcher({"data": {"batchcomplete": True}}))
    assert found.reason == "no_result"
    assert "has no photograph" in found.explain()


def test_empty_page_list_is_no_result():
    found = live.resolve("x", fetch=_fetcher(_answer()))
    assert found.reason == "no_result"


def test_licence_blocked_names_what_it_refused():
    answer = _answer(_page(licence="CC BY-NC 4.0"),
                     _page(licence="All rights reserved"))
    found = live.resolve("x", fetch=_fetcher(answer))
    assert found.reason == "licence_blocked"
    assert found.refused == ("CC BY-NC 4.0", "All rights reserved")
    assert "CC BY-NC 4.0" in found.explain()


def test_api_change_is_not_reported_as_absence():
    """The failure this whole project guards against.

    A changed API must never read as "there are no photographs"; that is an
    absence of data presented as a finding.
    """
    for payload in ({"data": {"query": {"pages": "not a list"}}},
                    {"data": ["unexpected"]},
                    {"data": {"error": {"code": "badvalue"}}}):
        found = live.resolve("x", fetch=_fetcher(payload))
        assert found.reason == "api_change", payload
        assert "API change" in found.explain()
        assert "no photograph" not in found.explain()


def test_bad_json_from_the_fetcher_is_an_api_change():
    error = res.BadResponse("not json", url=live.API, status=200)
    found = live.resolve("x", fetch=_fetcher(error))
    assert found.reason == "api_change"


def test_offline_is_distinct_from_no_result():
    found = live.resolve("x", fetch=_fetcher(res.Offline("offline")))
    assert found.reason == "offline"
    assert "not been fetched before" in found.explain()


# -- which candidate is chosen ---------------------------------------------

def test_drawings_and_thumbnails_are_skipped():
    answer = _answer(
        _page(title="File:Diagram.svg", mime="image/svg+xml"),
        _page(title="File:Icon.png", mime="image/png", width=64),
        _page(title="File:Photo.jpg", mime="image/jpeg", width=2000),
    )
    found = live.resolve("x", fetch=_fetcher(answer))
    assert found.ok
    assert found.title == "File:Photo.jpg"


def test_a_non_https_url_is_refused():
    answer = _answer(_page(url="http://upload.wikimedia.org/a/b.jpg"))
    answer["data"]["query"]["pages"][0]["imageinfo"][0]["thumburl"] = \
        "http://upload.wikimedia.org/a/b.jpg"
    found = live.resolve("x", fetch=_fetcher(answer))
    assert found.reason == "no_result"


def test_pick_spreads_tiles_across_the_same_search():
    answer = _answer(_page(title="File:A.jpg"), _page(title="File:B.jpg"),
                     _page(title="File:C.jpg"))
    fetch = _fetcher(answer)
    titles = [live.resolve("x", pick=i, fetch=fetch).title for i in range(4)]
    assert titles == ["File:A.jpg", "File:B.jpg", "File:C.jpg", "File:A.jpg"]


def test_pick_never_reaches_past_the_licence_gate():
    """Variation must not become a way to show a file that was refused."""
    answer = _answer(_page(title="File:Free.jpg", licence="CC BY 4.0"),
                     _page(title="File:Paid.jpg", licence="CC BY-NC 4.0"))
    for i in range(6):
        found = live.resolve("x", pick=i, fetch=_fetcher(answer))
        assert found.title == "File:Free.jpg"


# -- the query --------------------------------------------------------------

def test_query_asks_for_licence_metadata_in_the_same_call():
    """So the licence is known before any image bytes are requested."""
    url = live.query_url("flow cytometer")
    assert "extmetadata" in url
    assert "generator=search" in url
    assert "gsrnamespace=6" in url
    assert "filetype%3Abitmap" in url


def test_query_url_refuses_an_empty_term():
    for empty in ("", "   "):
        with pytest.raises(live.LiveImageError):
            live.query_url(empty)


def test_the_commons_host_is_on_the_allowlist():
    found = res.check_url(live.query_url("x"))
    assert found.key == "reference_images"


# -- downloading ------------------------------------------------------------

def test_nothing_downloads_without_a_passing_licence():
    for reason in ("no_result", "licence_blocked", "api_change", "offline"):
        blocked = live.Resolution(term="x", reason=reason)
        with pytest.raises(live.LiveImageError):
            live.image_bytes(blocked, fetch=_fetcher({}))


def test_a_tampered_resolution_still_cannot_download():
    """``ok`` alone is not enough; the licence is re-read at download time."""
    forged = live.Resolution(term="x", reason="ok", licence="All rights reserved",
                             url="https://upload.wikimedia.org/a.jpg")
    with pytest.raises(live.LiveImageError) as caught:
        live.image_bytes(forged, fetch=_fetcher({}))
    assert "All rights reserved" in str(caught.value)


def test_a_clean_resolution_downloads():
    clean = live.Resolution(term="x", reason="ok", licence="CC0",
                            url="https://upload.wikimedia.org/a.jpg")
    data = live.image_bytes(clean, fetch=_fetcher({"body": b"\x89PNG"}))
    assert data == b"\x89PNG"


# -- cache ------------------------------------------------------------------

def test_raw_and_parsed_are_stored_under_different_keys():
    assert live._raw_key("x") != live._parsed_key("x")


def test_pick_is_part_of_the_cache_key():
    assert live._parsed_key("x", 0) != live._parsed_key("x", 1)


def test_a_cached_resolution_comes_back_whole(tmp_path, monkeypatch):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    answer = _answer(_page(licence="CC BY-SA 4.0", artist="P Q"))
    fetch = _fetcher(answer)
    first = live.resolve_cached("gel electrophoresis", fetch=fetch)
    assert first.ok and len(fetch.urls) == 1

    again = live.resolve_cached("gel electrophoresis", fetch=fetch)
    assert len(fetch.urls) == 1               # served from cache
    assert again.title == first.title
    assert again.licence == first.licence
    assert again.attribution == first.attribution


def test_offline_miss_says_not_asked_not_nothing_found(tmp_path, monkeypatch):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    fetch = _fetcher(_answer(_page()))
    found = live.resolve_cached("never fetched", offline=True, fetch=fetch)
    assert found.reason == "offline"
    assert fetch.urls == []                   # offline asked nothing


def test_a_cache_record_from_an_older_build_is_a_miss(tmp_path, monkeypatch):
    from biointel import core_cache as cache
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    cache.write(live._parsed_key("x", 0), {"unexpected": "shape"},
                resource="reference_images")
    assert live.cached("x") is None


# -- the term map -----------------------------------------------------------

def _master():
    global MASTER
    if MASTER is None:
        from pathlib import Path
        path = Path(__file__).resolve().parents[1] / "biointel" / "data" / \
            "methods_master.json"
        MASTER = json.loads(path.read_text(encoding="utf-8"))
    return MASTER


def test_every_category_and_subcategory_has_a_term():
    """The lookups return the canonical name for a subject.

    CATEGORY_TERMS holds what each category was first written as; several of
    those are synonyms of one subject, and the lookup now resolves them so a
    picture is sourced once rather than twice. So the check is that the term
    comes back canonical, not that it is the raw table value.
    """
    data = _master()
    canonical = {terms.canonical(v) for v in terms.CATEGORY_TERMS.values()}
    for category in data["categories"]:
        assert terms.term_for_category(category["name"]) in canonical
        for sub in category["subcategories"]:
            assert sub["name"] in terms.SUBCATEGORY_TERMS, sub["name"]


def test_every_method_gets_a_term():
    for method in _master()["methods"]:
        term = terms.term_for_method(method)
        assert term and term.strip(), method["name"]


def test_no_method_falls_through_to_its_category():
    """A category term is the last resort; reaching it means a gap."""
    report = terms.coverage(_master()["methods"])
    assert report["by_source"]["category"] == 0
    assert report["methods"] == 298


def test_terms_are_matched_on_the_name_not_the_subcategory():
    """The bug that made BLAST draw a phylogenetic tree."""
    blast = {"name": "BLAST search", "sub": "2.2 Alignment & Phylogeny",
             "category": "02 Molecular & Genomic Intelligence"}
    assert "phylogen" not in terms.term_for_method(blast).lower()
    assert terms.term_for_method(blast) == "sequence alignment screen"


@pytest.mark.parametrize("name, wanted", [
    ("qPCR efficiency & standard curve", "real-time PCR thermal cycler"),
    ("Sholl analysis", "neuron micrograph stained"),
    ("Western blot densitometry", "western blot membrane"),
    ("Gating hierarchy", "flow cytometer laboratory"),
    ("CRISPR guide design & off-targets", "CRISPR Cas9 gene editing"),
    ("Spatial transcriptomics", "histology stained tissue section"),
    ("Alchemical free energy (FEP / TI / BAR / MBAR)",
     "molecular dynamics simulation"),
    ("Genetic circuit design and SBOL import/export",
     "bacterial colonies agar plate"),
    ("Population frequency (gnomAD)",
     "population genetics human diversity"),
])
def test_named_methods_land_on_the_right_subject(name, wanted):
    assert terms.term_for_method({"name": name, "sub": "", "category": ""}) \
        == wanted


def test_the_term_map_names_no_urls():
    """Terms are searched for; addresses are never asserted from here."""
    import inspect
    source = inspect.getsource(terms)
    assert "http://" not in source
    assert "https://" not in source
