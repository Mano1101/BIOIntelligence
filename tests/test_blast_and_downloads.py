"""The BLAST links that went nowhere, and the downloads that never ran."""
import hashlib
import http.server
import os
import threading

import pytest

from biointel import core_blast_urlapi as blast
from biointel import core_data_download as dl


# ------------------------------------------------------------------ BLAST
def test_the_browser_url_opens_the_search_form_not_the_front_page():
    """Without PAGE_TYPE the parameters are ignored and the page loads empty."""
    url = blast.web_url("ATGCGTACGT")
    assert "PAGE_TYPE=BlastSearch" in url
    assert "QUERY=ATGCGTACGT" in url


def test_primer_blast_uses_the_field_names_the_form_reads():
    url = blast.primer_blast_url("ATGCATGC", "GCATGCAT")
    assert "PRIMER_LEFT_INPUT=ATGCATGC" in url
    assert "PRIMER_RIGHT_INPUT=GCATGCAT" in url
    assert "PRIMER5" not in url


def test_a_template_can_be_sent_with_the_primers():
    url = blast.primer_blast_url("ATGC", "GCAT", template="ATGCGGGGGCAT")
    assert "INPUT_SEQUENCE=ATGCGGGGGCAT" in url


def test_an_empty_query_is_refused_rather_than_opening_a_blank_page():
    with pytest.raises(ValueError):
        blast.web_url("   ")
    with pytest.raises(ValueError):
        blast.primer_blast_url("", "")


def test_an_unknown_program_names_the_real_ones():
    with pytest.raises(ValueError) as err:
        blast.submit("ATGC", program="blastimus")
    assert "blastn" in str(err.value)


def test_the_result_url_points_at_the_request():
    assert blast.result_url("ABC123").endswith("CMD=Get&RID=ABC123")


def test_hits_are_parsed_out_of_a_text_report():
    report = (
        "Sequences producing significant alignments:\n"
        "NM_000546.6  Homo sapiens tumor protein p53 (TP53)   440   1e-120\n"
        "XM_011000.2  Pan troglodytes p53                     420   2e-115\n"
        "\n>NM_000546.6\n")
    hits = blast.parse_hits(report)
    assert len(hits) == 2
    assert hits[0]["accession"] == "NM_000546.6"
    assert hits[0]["e_value"] == "1e-120"


def test_a_report_with_no_hit_table_gives_an_empty_list():
    assert blast.parse_hits("***** No hits found *****") == []


def test_the_poll_interval_respects_what_ncbi_asks():
    assert blast.MIN_POLL_SECONDS >= 15


# -------------------------------------------------------------- downloads
class _Range(http.server.BaseHTTPRequestHandler):
    payload = b""

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.payload)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"v1"')
        self.end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            start = int(rng.split("=")[1].split("-")[0])
            body = self.payload[start:]
            self.send_response(206)
            self.send_header("Content-Range",
                             f"bytes {start}-{len(self.payload) - 1}/"
                             f"{len(self.payload)}")
        else:
            body = self.payload
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def server():
    _Range.payload = os.urandom(5 << 20)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Range)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/file.bin", _Range.payload
    httpd.shutdown()


def test_a_file_is_fetched_whole_with_a_checksum(server, tmp_path):
    url, payload = server
    out = str(tmp_path / "out.bin")
    result = dl.fetch(url, out)
    assert result["bytes"] == len(payload)
    assert result["sha256"] == hashlib.sha256(payload).hexdigest()
    assert os.path.getsize(out) == len(payload)


def test_an_interrupted_transfer_resumes_rather_than_restarting(server, tmp_path):
    url, payload = server
    out = str(tmp_path / "out.bin")
    with open(out + ".part", "wb") as handle:
        handle.write(payload[: 4 << 20])
    result = dl.fetch(url, out)
    assert result["resumed"] is True
    assert result["sha256"] == hashlib.sha256(payload).hexdigest()


def test_stopping_keeps_the_partial_file_and_writes_no_final_one(server, tmp_path):
    url, _payload = server
    out = str(tmp_path / "out.bin")
    calls = {"n": 0}

    def stop():
        calls["n"] += 1
        return calls["n"] > 2

    with pytest.raises(dl.DownloadStopped):
        dl.fetch(url, out, should_stop=stop)
    assert os.path.exists(out + ".part")
    assert not os.path.exists(out)


def test_progress_is_reported_as_it_goes(server, tmp_path):
    url, payload = server
    seen = []
    dl.fetch(url, str(tmp_path / "out.bin"),
             progress=lambda done, total: seen.append(done))
    assert seen
    assert seen[-1] == len(payload)


def test_head_reports_what_the_server_says(server):
    url, payload = server
    facts = dl.head(url)
    assert facts["bytes"] == len(payload)
    assert facts["accepts_ranges"] is True
    assert facts["etag"] == '"v1"'


def test_nothing_is_written_until_the_transfer_completes(server, tmp_path):
    url, _ = server
    out = str(tmp_path / "out.bin")
    dl.fetch(url, out)
    assert not os.path.exists(out + ".part")
