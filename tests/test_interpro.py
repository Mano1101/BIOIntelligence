"""InterProScan input handling, TSV parsing and polling, with no network calls.

The live EMBL-EBI service is not contacted here. What is checked is everything
this side of the wire: which inputs are refused before anything is sent, that a
real-format TSV is read into the right fields, that coordinates outside the
submitted protein are rejected rather than displayed, and that the polling loop
reacts correctly to each status the service can return. Whether the service
itself is up, and whether its signatures are right, is not something a test here
can establish.
"""
import io
import urllib.error

import pytest

from biointel import core_interpro as ip

# A real InterProScan TSV layout: accession, MD5, length, analysis, signature
# accession, signature description, start, stop, score, status, date, InterPro
# accession, InterPro description, GO terms, pathways.
TSV = (
    "BIOINTELLIGENCE_query\td41d8\t146\tPfam\tPF00042\tGlobin\t"
    "27\t126\t3.2E-40\tT\t23-11-2026\tIPR000971\tGlobin\t"
    "GO:0005344|GO:0020037\tReactome: R-HSA-2168880\n"
    "BIOINTELLIGENCE_query\td41d8\t146\tPROSITE\tPS01033\tGlobin profile\t"
    "1\t146\t-\tT\t23-11-2026\tIPR009050\tGlobin-like superfamily\t-\t-\n"
)


def test_a_single_fasta_record_keeps_only_its_sequence():
    """The header must not end up inside the protein.

    Collapsing whitespace before splitting the header is what breaks this: the
    '>' line and the sequence merge into one, and the record is then either
    refused or submitted with header letters prepended.
    """
    assert ip.clean_protein(">sp|P69905|HBA_HUMAN\nMVLSPADKTNVKAAW\n") == "MVLSPADKTNVKAAW"
    assert ip.clean_protein(">query\nMVLSPADK\nTNVKAAW") == "MVLSPADKTNVKAAW"


def test_a_bare_sequence_is_accepted_with_its_whitespace_removed():
    assert ip.clean_protein("MVLSPADK TNVKAAW\n") == "MVLSPADKTNVKAAW"
    assert ip.clean_protein("mvlspadktnvkaaw") == "MVLSPADKTNVKAAW"


def test_several_fasta_records_are_refused():
    with pytest.raises(ValueError):
        ip.clean_protein(">a\nMVLSPADKTNVKAAW\n>b\nMVLSPADKTNVKAAW\n")


def test_a_trailing_stop_is_dropped_and_an_internal_one_is_refused():
    assert ip.clean_protein("MVLSPADKTNVKAAW*") == "MVLSPADKTNVKAAW"
    with pytest.raises(ValueError):
        ip.clean_protein("MVLSP*ADKTNVKAAW")


@pytest.mark.parametrize("bad", ["", "   ", "MVLS", "MVLSPADKTNV123", "MVLSPADKTNV-KA"])
def test_unusable_sequences_are_refused_before_anything_is_sent(bad):
    with pytest.raises(ValueError):
        ip.clean_protein(bad)


def test_an_over_long_sequence_is_refused():
    with pytest.raises(ValueError):
        ip.clean_protein("M" * 10_001)


@pytest.mark.parametrize("email", ["", "nobody", "no@body", "a@b@c.com", "x" * 250 + "@b.com"])
def test_an_invalid_contact_email_is_refused(email):
    with pytest.raises(ValueError):
        ip.check_email(email)


def test_a_valid_contact_email_is_accepted():
    assert ip.check_email(" researcher@example.org ") == "researcher@example.org"


def test_the_tsv_is_read_into_the_documented_fields():
    matches = ip.parse_tsv(TSV, input_length=146)
    assert len(matches) == 2
    # sorted by start position, so the PROSITE profile covering 1-146 comes first
    first, second = matches
    assert first["analysis"] == "PROSITE"
    assert first["signature_accession"] == "PS01033"
    assert first["start_1based"] == 1 and first["end_1based"] == 146
    assert first["score"] is None, "a '-' score must become None, not 0.0"
    assert first["go_terms"] == [] and first["pathways"] == []

    assert second["analysis"] == "Pfam"
    assert second["signature_accession"] == "PF00042"
    assert second["signature_description"] == "Globin"
    assert second["start_1based"] == 27 and second["end_1based"] == 126
    assert second["score"] == pytest.approx(3.2e-40)
    assert second["interpro_accession"] == "IPR000971"
    assert second["go_terms"] == ["GO:0005344", "GO:0020037"]
    assert second["pathways"] == ["Reactome: R-HSA-2168880"]
    assert second["interpro_url"].endswith("/IPR000971")


def test_blank_lines_and_comments_are_skipped():
    assert ip.parse_tsv("# header\n\n" + TSV + "\n", input_length=146) == \
           ip.parse_tsv(TSV, input_length=146)


def test_an_empty_result_is_not_an_error():
    """No signature match is a real answer for a short or unusual protein."""
    assert ip.parse_tsv("", input_length=146) == []


def test_coordinates_outside_the_submitted_protein_are_refused():
    beyond = TSV.replace("27\t126", "27\t999")
    with pytest.raises(ValueError):
        ip.parse_tsv(beyond, input_length=146)


def test_reversed_coordinates_are_refused():
    reversed_row = TSV.replace("27\t126", "126\t27")
    with pytest.raises(ValueError):
        ip.parse_tsv(reversed_row, input_length=146)


def test_a_truncated_row_is_refused_rather_than_padded():
    with pytest.raises(ValueError):
        ip.parse_tsv("a\tb\tc\tPfam\tPF00042\tGlobin\t27\t126\n", input_length=146)


def test_an_unreadable_score_is_refused():
    with pytest.raises(ValueError):
        ip.parse_tsv(TSV.replace("3.2E-40", "not-a-number"), input_length=146)


# ----------------------------------------------------------------- polling
# The polling tests submit a 47-residue query, so their result must describe
# a 47-residue protein: a TSV whose coordinates exceed the submitted sequence is
# refused, which is the behaviour tested separately above.
SHORT_TSV = (
    "BIOINTELLIGENCE_query\td41d8\t47\tPfam\tPF00042\tGlobin\t"
    "5\t44\t3.2E-40\tT\t23-11-2026\tIPR000971\tGlobin\t"
    "GO:0005344|GO:0020037\tReactome: R-HSA-2168880\n"
    "BIOINTELLIGENCE_query\td41d8\t47\tPROSITE\tPS01033\tGlobin profile\t"
    "1\t47\t-\tT\t23-11-2026\tIPR009050\tGlobin-like superfamily\t-\t-\n"
)


class _FakeService:
    """Stands in for the REST service so the polling logic can be exercised."""

    def __init__(self, statuses, tsv=SHORT_TSV, job_id="iprscan5-R20261123-000000-0000-0000-p1m",
                 resulttypes='<types><type identifier="tsv"/><type identifier="xml"/></types>'):
        self.statuses = list(statuses)
        self.tsv = tsv
        self.job_id = job_id
        self.resulttypes = resulttypes
        self.sent = []

    def __call__(self, request, timeout=None):
        url = request.full_url if hasattr(request, "full_url") else str(request)
        self.sent.append((url, getattr(request, "data", None)))
        if url.endswith("/run/"):
            body = self.job_id.encode()
        elif "/status/" in url:
            body = self.statuses.pop(0).encode()
        elif "/resulttypes/" in url:
            body = self.resulttypes.encode()
        elif url.endswith("/tsv"):
            body = self.tsv.encode()
        else:                                           # pragma: no cover
            raise AssertionError(f"unexpected request to {url}")
        return _Response(body)


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _run(monkeypatch, service, **kwargs):
    monkeypatch.setattr(ip, "urlopen", service)
    monkeypatch.setattr(ip.time, "sleep", lambda _s: None)
    return ip.scan_protein_interpro("MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHF",
                                    "researcher@example.org", **kwargs)


def test_a_finished_job_returns_its_matches(monkeypatch):
    service = _FakeService(["RUNNING", "FINISHED"])
    res = _run(monkeypatch, service)
    assert res["match_count"] == 2
    assert res["job_id"] == service.job_id
    assert res["sequence_length"] == 47
    assert "InterProScan" in res["method"]
    assert "not proof of function" in res["limitations"]
    assert "EMBL-EBI" in res["limitations"], "the result must say the data left the machine"


def test_the_sequence_is_sent_as_fasta_with_the_contact_email(monkeypatch):
    service = _FakeService(["FINISHED"])
    _run(monkeypatch, service)
    url, data = service.sent[0]
    assert url.endswith("/run/")
    body = data.decode()
    assert "researcher%40example.org" in body
    assert "stype=p" in body


def test_a_failed_job_is_reported_and_not_retried(monkeypatch):
    service = _FakeService(["ERROR"])
    with pytest.raises(RuntimeError, match="ERROR"):
        _run(monkeypatch, service)


def test_an_unknown_status_is_refused_rather_than_polled_forever(monkeypatch):
    service = _FakeService(["WHAT"])
    with pytest.raises(RuntimeError):
        _run(monkeypatch, service)


def test_waiting_too_long_raises_a_timeout(monkeypatch):
    service = _FakeService(["QUEUED"] * 50)
    monkeypatch.setattr(ip.time, "monotonic", _clock())
    with pytest.raises(TimeoutError):
        _run(monkeypatch, service, poll_interval=1, max_wait_seconds=30)


def _clock():
    state = {"t": 0.0}

    def monotonic():
        state["t"] += 10.0
        return state["t"]
    return monotonic


def test_a_missing_tsv_result_is_reported(monkeypatch):
    service = _FakeService(["FINISHED"], resulttypes='<types><type identifier="xml"/></types>')
    with pytest.raises(RuntimeError, match="TSV"):
        _run(monkeypatch, service)


def test_an_unrecognisable_job_id_is_refused(monkeypatch):
    service = _FakeService(["FINISHED"], job_id="<html>service unavailable</html>")
    with pytest.raises(RuntimeError):
        _run(monkeypatch, service)


def test_an_http_error_names_the_service(monkeypatch):
    def failing(request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", {},
                                     io.BytesIO(b"rate limited"))
    monkeypatch.setattr(ip, "urlopen", failing)
    with pytest.raises(RuntimeError, match="429"):
        ip.scan_protein_interpro("MVLSPADKTNVKAAWGKVGAHAGEY", "researcher@example.org")


def test_an_unreachable_service_is_reported_plainly(monkeypatch):
    def failing(request, timeout=None):
        raise urllib.error.URLError("name resolution failed")
    monkeypatch.setattr(ip, "urlopen", failing)
    with pytest.raises(RuntimeError, match="name resolution failed"):
        ip.scan_protein_interpro("MVLSPADKTNVKAAWGKVGAHAGEY", "researcher@example.org")
