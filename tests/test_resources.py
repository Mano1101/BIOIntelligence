"""The connector layer: the allowlist, the retry policy, the classification.

No test here touches the network. Every response is supplied by a fake
opener, which is the only way to test "what happens on a 429 that asks for
400 seconds" without waiting 400 seconds or depending on a server to misbehave
on cue.
"""
import io
import json
import urllib.error

import pytest

from biointel import core_resources as res


# --------------------------------------------------------------- fakes

class FakeResponse(io.BytesIO):
    def __init__(self, body, status=200, headers=None):
        super().__init__(body.encode("utf-8") if isinstance(body, str) else body)
        self.status = status
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class Opener:
    """Returns, or raises, whatever the test lines up — one item per call."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, url, timeout, accept):
        self.calls.append({"url": url, "timeout": timeout, "accept": accept})
        answer = self.answers.pop(0) if self.answers else FakeResponse("{}")
        if isinstance(answer, BaseException):
            raise answer
        return answer


def http_error(status, retry_after=None):
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else {}
    return urllib.error.HTTPError("https://rest.uniprot.org/x", status,
                                  "no", headers, None)


@pytest.fixture(autouse=True)
def no_pacing():
    """The paced gap is tested on its own; elsewhere it would only add waits."""
    res.PACE.forget()
    yield
    res.PACE.forget()


def slept(log):
    return lambda seconds: log.append(seconds)


# ---------------------------------------------------------- the allowlist

@pytest.mark.parametrize("url,key", [
    ("https://rest.uniprot.org/uniprotkb/P00533.json", "uniprot"),
    ("https://www.ebi.ac.uk/ols4/api/ontologies/cl", "ols"),
    ("https://rest.ensembl.org/info/ping", "ensembl"),
    ("https://reactome.org/ContentService/data/database/version", "reactome"),
    ("https://string-db.org/api/json/version", "string"),
    ("https://alphafold.ebi.ac.uk/api/prediction/P00533", "alphafold"),
    ("https://data.rcsb.org/rest/v1/core/entry/1M17", "pdb"),
    ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi", "taxonomy"),
    # Four databases share www.ebi.ac.uk; the path says which one is called.
    ("https://www.ebi.ac.uk/QuickGO/services/ontology/go/terms/GO:0005886", "go"),
    ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=x", "europepmc"),
    ("https://www.ebi.ac.uk/chembl/api/data/status.json", "chembl"),
])
def test_a_registered_host_resolves_to_its_resource(url, key):
    assert res.check_url(url).key == key


@pytest.mark.parametrize("url", [
    "https://evil.example.com/uniprotkb/P00533.json",
    "https://rest.uniprot.org.evil.com/uniprotkb/P00533.json",
    "https://sub.rest.uniprot.org/uniprotkb/P00533.json",
])
def test_a_host_that_is_not_listed_is_refused(url):
    """A lookalike host and an unlisted subdomain are both refused.

    "rest.uniprot.org.evil.com" ends with a trusted name and is not one; a
    suffix test rather than an exact one would let it through, which is how
    allowlists are got past in practice.
    """
    with pytest.raises(res.HostNotAllowed):
        res.check_url(url)


@pytest.mark.parametrize("url", [
    "http://rest.uniprot.org/uniprotkb/P00533.json",
    "ftp://rest.uniprot.org/x",
    "file:///etc/passwd",
    "javascript:alert(1)",
    "rest.uniprot.org/uniprotkb/P00533.json",
    "",
])
def test_anything_but_https_is_refused(url):
    with pytest.raises((res.NotHttps, res.HostNotAllowed)):
        res.check_url(url)


def test_a_refused_url_is_never_opened():
    """The point of the check is that the request does not happen."""
    opener = Opener(FakeResponse('{"should": "never be read"}'))
    with pytest.raises(res.HostNotAllowed):
        res.fetch("https://evil.example.com/x", opener=opener)
    assert opener.calls == []


def test_the_allowed_hosts_set_is_built_from_the_records():
    for item in res.RESOURCES:
        for host in item.hosts:
            assert host in res.ALLOWED_HOSTS
    assert "evil.example.com" not in res.ALLOWED_HOSTS


# ------------------------------------------------------------- the registry

def test_every_resource_is_described_well_enough_to_show_a_user():
    for item in res.RESOURCES:
        assert item.hosts, item.key
        assert item.licence, f"{item.key} has no licence recorded"
        assert item.used_for, f"{item.key} does not say what it is used for"
        assert item.rate_per_second > 0, item.key
        if not item.is_package:
            assert item.base.startswith("https://"), item.key


def test_the_human_only_resource_says_so_where_someone_will_read_it():
    """HPA has no rat, rabbit or guinea pig data at all. A species selector
    that offered it would be offering nothing."""
    note = res.BY_KEY["hpa"].note
    assert "HUMAN ONLY" in note
    for species in ("rat", "rabbit", "guinea pig"):
        assert species in note.lower()


def test_the_census_record_states_its_two_species_limit():
    note = res.BY_KEY["census"].note
    assert "human and mouse" in note.lower()
    assert res.BY_KEY["census"].is_package is True


def test_the_unverified_endpoint_is_marked_unverified():
    """OLS could not be checked when the registry was written. Saying so is
    the difference between a known gap and a wrong assumption."""
    assert "NOT verified" in res.BY_KEY["ols"].note


def test_an_unknown_key_names_what_is_available():
    with pytest.raises(res.ResourceError) as problem:
        res.resource("nope")
    assert "uniprot" in str(problem.value)


def test_the_registry_renders_as_rows_for_the_interface():
    rows = res.registry()
    assert len(rows) == len(res.RESOURCES)
    assert {r["kind"] for r in rows} == {"HTTP API", "python package"}


def test_the_user_agent_identifies_the_application_and_its_version():
    from biointel.version import APP_VERSION
    assert "BIOINTELLIGENCE" in res.USER_AGENT
    assert APP_VERSION in res.USER_AGENT


# ---------------------------------------------------------------- fetching

def test_a_good_answer_comes_back_with_its_provenance():
    opener = Opener(FakeResponse('{"primaryAccession": "P00533"}', 200,
                                 {"X-UniProt-Release": "2026_03"}))
    envelope = res.fetch_json("https://rest.uniprot.org/uniprotkb/P00533.json",
                              opener=opener)
    assert envelope["ok"] is True
    assert envelope["data"]["primaryAccession"] == "P00533"
    assert envelope["status"] == 200
    assert envelope["release"] == "2026_03"
    assert envelope["resource"] == "uniprot"
    assert envelope["retrieved"].endswith("+00:00")
    assert envelope["attempts"] == 1


def test_the_request_identifies_itself():
    opener = Opener(FakeResponse("{}"))
    res.fetch("https://rest.uniprot.org/x", opener=opener)
    assert opener.calls[0]["accept"] == "application/json"


def test_a_404_is_an_absent_record_and_is_not_retried():
    """Retrying a 404 cannot make the record exist."""
    opener = Opener(http_error(404), FakeResponse("{}"))
    with pytest.raises(res.NotFound):
        res.fetch("https://rest.uniprot.org/uniprotkb/P99999.json",
                  opener=opener)
    assert len(opener.calls) == 1


@pytest.mark.parametrize("status", [401, 403])
def test_a_refusal_is_reported_as_a_refusal_not_as_absence(status):
    opener = Opener(http_error(status))
    with pytest.raises(res.ResourceError) as problem:
        res.fetch("https://rest.uniprot.org/x", opener=opener)
    assert problem.value.kind == "refused"
    assert len(opener.calls) == 1


def test_a_transient_server_error_is_retried_and_can_succeed():
    opener = Opener(http_error(503), http_error(502),
                    FakeResponse('{"ok": 1}'))
    log = []
    envelope = res.fetch_json("https://rest.ensembl.org/info/ping",
                              opener=opener, sleep=slept(log))
    assert envelope["data"] == {"ok": 1}
    assert envelope["attempts"] == 3
    assert log == [1.0, 2.0], "backoff must double, not repeat"


def test_a_permanent_server_error_is_not_retried():
    opener = Opener(http_error(418))
    with pytest.raises(res.ServerError):
        res.fetch("https://rest.uniprot.org/x", opener=opener)
    assert len(opener.calls) == 1


def test_attempts_run_out_and_the_last_reason_is_the_one_reported():
    opener = Opener(http_error(503), http_error(503), http_error(503))
    log = []
    with pytest.raises(res.ServerError) as problem:
        res.fetch("https://rest.uniprot.org/x", opener=opener, sleep=slept(log))
    assert problem.value.status == 503
    assert len(opener.calls) == 3
    assert len(log) == 2, "no sleep after the final attempt"


def test_a_rate_limit_waits_as_long_as_the_server_asked():
    opener = Opener(http_error(429, retry_after=7), FakeResponse('{"ok": 1}'))
    log = []
    res.fetch("https://string-db.org/api/json/version", opener=opener,
              sleep=slept(log))
    assert log == [7.0], "the server's own number, not our backoff"


def test_a_rate_limit_asking_for_too_long_gives_up_instead_of_blocking():
    """A desktop user cannot be left waiting ten minutes with no explanation."""
    opener = Opener(http_error(429, retry_after=600))
    log = []
    with pytest.raises(res.RateLimited) as problem:
        res.fetch("https://string-db.org/api/json/version", opener=opener,
                  sleep=slept(log))
    assert problem.value.retry_after == 600
    assert "longer than this build will block for" in str(problem.value)
    assert log == [], "it must not have waited"


def test_an_unreadable_retry_after_falls_back_to_our_own_backoff():
    opener = Opener(http_error(429, retry_after="Wed, 21 Oct 2026 07:28:00 GMT"),
                    FakeResponse('{"ok": 1}'))
    log = []
    res.fetch("https://string-db.org/api/json/version", opener=opener,
              sleep=slept(log))
    assert log == [1.0]


def test_a_timeout_is_classified_as_a_timeout():
    opener = Opener(TimeoutError(), TimeoutError(), TimeoutError())
    with pytest.raises(res.Timeout) as problem:
        res.fetch("https://rest.uniprot.org/x", opener=opener,
                  sleep=slept([]), timeout=9)
    assert "within 9s" in str(problem.value)
    assert problem.value.kind == "timeout"


def test_a_dead_network_is_classified_as_offline_and_points_at_the_cache():
    opener = Opener(urllib.error.URLError("Name or service not known"),
                    urllib.error.URLError("Name or service not known"),
                    urllib.error.URLError("Name or service not known"))
    with pytest.raises(res.Offline) as problem:
        res.fetch("https://rest.uniprot.org/x", opener=opener, sleep=slept([]))
    assert "offline mode" in str(problem.value)


def test_a_timeout_wrapped_in_a_urlerror_is_still_a_timeout():
    opener = Opener(urllib.error.URLError(TimeoutError()))
    with pytest.raises(res.Timeout):
        res.fetch("https://rest.uniprot.org/x", opener=opener, attempts=1)


def test_html_where_json_was_expected_is_a_changed_api_not_an_empty_result():
    """The failure that matters most: a user told a protein has no annotation
    will believe it. This must say the answer was unreadable."""
    opener = Opener(FakeResponse("<html>down for maintenance</html>"))
    with pytest.raises(res.BadResponse) as problem:
        res.fetch_json("https://rest.uniprot.org/x", opener=opener)
    message = str(problem.value)
    assert "not JSON" in message
    assert "not the same as the record being absent" in message


def test_every_error_can_be_reported_without_raising():
    error = res.RateLimited("slow down", url="https://string-db.org/x",
                            status=429, retry_after=3)
    assert error.as_dict() == {
        "ok": False, "error": "slow down", "kind": "rate_limited",
        "url": "https://string-db.org/x", "status": 429, "retry_after": 3}


# ------------------------------------------------------------ rate limiting

def test_two_calls_in_a_row_are_spaced_by_the_resources_own_rate():
    pace = res._Pace()
    clock = [100.0]
    log = []

    def sleep(seconds):
        log.append(seconds)
        clock[0] += seconds

    assert pace.wait("string", 1.0, sleep=sleep, now=lambda: clock[0]) == 0.0
    waited = pace.wait("string", 1.0, sleep=sleep, now=lambda: clock[0])
    assert waited == pytest.approx(1.0)
    assert log == [pytest.approx(1.0)]


def test_a_call_after_a_long_gap_is_not_delayed():
    pace = res._Pace()
    clock = [100.0]
    pace.wait("uniprot", 1.0, sleep=lambda s: None, now=lambda: clock[0])
    clock[0] += 60
    assert pace.wait("uniprot", 1.0, sleep=lambda s: None,
                     now=lambda: clock[0]) == 0.0


def test_resources_do_not_share_one_budget():
    pace = res._Pace()
    clock = [100.0]
    pace.wait("uniprot", 1.0, sleep=lambda s: None, now=lambda: clock[0])
    assert pace.wait("string", 1.0, sleep=lambda s: None,
                     now=lambda: clock[0]) == 0.0


# ------------------------------------------------------------------ health

def test_health_reports_a_resource_that_answers():
    def fetcher(url, **kwargs):
        return {"ok": True, "status": 200, "release": "2026_03", "url": url}

    report = res.health("uniprot", fetcher=fetcher)
    assert report["ok"] is True
    assert report["release"] == "2026_03"
    assert "HTTP 200" in report["detail"]


def test_health_reports_why_a_resource_did_not_answer():
    def fetcher(url, **kwargs):
        raise res.Offline("could not be reached", url=url)

    report = res.health("ensembl", fetcher=fetcher)
    assert report["ok"] is False
    assert report["kind_of_problem"] == "offline"
    assert "could not be reached" in report["detail"]


def test_health_for_a_package_resource_checks_the_import():
    report = res.health("census")
    if report["ok"]:
        assert report["release"], "an importable package should report a version"
        assert "not that its data can be reached" in report["detail"]
    else:
        assert report["kind_of_problem"] == "missing_package"


def test_the_health_report_admits_nothing_has_been_called_live():
    def fetcher(url, **kwargs):
        raise res.Offline("blocked", url=url)

    report = res.health_report(("uniprot", "ensembl"), fetcher=fetcher)
    assert report["total"] == 2 and report["answering"] == 0
    assert "No live call has been made" in report["limitations"]


# ----------------------------------------------------------------- release

def test_a_release_is_read_from_the_path_the_record_names():
    def fetcher(url, **kwargs):
        return {"body": json.dumps({"chembl_db_version": "CHEMBL35"})}

    assert res.release("chembl", fetcher=fetcher) == "CHEMBL35"


def test_a_release_can_be_read_from_a_list_position():
    def fetcher(url, **kwargs):
        return {"body": json.dumps({"releases": [114, 113]})}

    assert res.release("ensembl", fetcher=fetcher) == "114"


def test_a_bare_number_body_is_read_when_no_path_is_given():
    def fetcher(url, **kwargs):
        return {"body": '"93"'}

    assert res.release("reactome", fetcher=fetcher) == "93"


def test_a_resource_with_no_version_endpoint_returns_empty_not_a_guess():
    assert res.release("pdb") == ""


def test_a_release_that_cannot_be_read_is_empty_rather_than_wrong():
    def fetcher(url, **kwargs):
        return {"body": json.dumps({"something": "else"})}

    assert res.release("chembl", fetcher=fetcher) == ""

    def broken(url, **kwargs):
        return {"body": "not json at all"}

    assert res.release("chembl", fetcher=broken) == ""


def test_a_release_probe_that_fails_does_not_take_the_caller_down():
    def fetcher(url, **kwargs):
        raise res.Timeout("too slow", url=url)

    assert res.release("ensembl", fetcher=fetcher) == ""


# ---------------------------------------------------- plain failure messages

def test_a_failure_outside_fetch_is_explained_in_plain_words():
    """Pages that call a database directly showed the raw exception, such as
    "URLError: <urlopen error [Errno 11001] getaddrinfo failed>". The message
    has to say whether to check the network, wait, or report the problem."""
    import socket
    import urllib.error
    import requests

    def http(code):
        return urllib.error.HTTPError("https://x", code, "msg", {}, None)

    offline = urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))
    assert "Check the internet connection" in res.plain_failure("UniProt", offline)
    assert "did not answer in time" in res.plain_failure(
        "UniProt", urllib.error.URLError(socket.timeout("timed out")))
    assert "did not answer in time" in res.plain_failure("STRING", TimeoutError())
    assert "HTTP 404" in res.plain_failure("Ensembl", http(404))
    assert "Wait a minute" in res.plain_failure("Ensembl", http(429))
    assert "on its side (HTTP 503)" in res.plain_failure("Ensembl", http(503))
    assert "Check the internet connection" in res.plain_failure(
        "Reactome", requests.ConnectionError("refused"))
    assert "did not answer in time" in res.plain_failure(
        "Reactome", requests.Timeout("slow"))
    import json
    try:
        json.loads("<html>")
    except ValueError as error:
        assert "cannot read" in res.plain_failure("ChEMBL", error)
    for message in (res.plain_failure("UniProt", offline),
                    res.plain_failure("Ensembl", http(503))):
        assert "URLError" not in message and "<urlopen" not in message
