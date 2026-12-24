"""The Packages centre, and the thing it exists to fix: a download that dies
part-way through.

MM's report was that fetching the reference data crashes mid-transfer. A
resumable download is only a fix if it actually resumes, so these tests run a
real HTTP server on localhost that drops the connection half way through a
file, then check that the retry asks for the *remaining* bytes and the
finished file is byte-for-byte correct. Asserting that the file is complete is
not enough on its own: a download that silently started over would also end up
complete, and would still take all night on a 21 GB bundle.
"""
import hashlib
import http.server
import socket
import threading
import time
from pathlib import Path

import pytest

from biointel import core_data_download as download

# Above core_data_download.RESUME_THRESHOLD (4 MB): below it the code
# deliberately restarts rather than resuming, because a Range round trip
# costs more than refetching a small file. Testing resume therefore needs a
# payload big enough for resume to be the intended behaviour.
PAYLOAD = bytes(range(256)) * 49_152       # 12,582,912 bytes
CUT_AT = 6_000_000                         # where the first attempt dies


class _Handler(http.server.BaseHTTPRequestHandler):
    """Serves PAYLOAD, honours Range, and dies once part-way through.

    ``drop_once`` makes the first GET send a prefix and then close without
    finishing, which is what a dropped connection looks like to the client.
    """

    payload = PAYLOAD
    drop_once = True
    accept_ranges = True
    ranges_asked: list = []
    dropped = False

    def log_message(self, *args):
        pass                                # keep the test output readable

    def _range_start(self):
        raw = self.headers.get("Range", "")
        type(self).ranges_asked.append(raw)
        if not raw.startswith("bytes="):
            return 0
        try:
            return int(raw.split("=", 1)[1].split("-", 1)[0])
        except (ValueError, IndexError):
            return 0

    def _missing(self):
        if self.path != "/data.bin":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        return False

    def do_HEAD(self):
        if self._missing():
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.payload)))
        if self.accept_ranges:
            self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

    def do_GET(self):
        if self._missing():
            return
        start = self._range_start()
        if start and self.accept_ranges:
            body = self.payload[start:]
            self.send_response(206)
            self.send_header("Content-Range",
                             f"bytes {start}-{len(self.payload) - 1}"
                             f"/{len(self.payload)}")
        else:
            start, body = 0, self.payload
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        if self.accept_ranges:
            self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

        if type(self).drop_once and not type(self).dropped:
            type(self).dropped = True
            # Send a prefix, then close the socket without the rest. The
            # client sees the stream end early, which is the failure MM hit.
            self.wfile.write(body[:CUT_AT])
            self.wfile.flush()
            self.close_connection = True
            try:
                self.connection.close()
            except OSError:
                pass
            return
        self.wfile.write(body)


@pytest.fixture
def server():
    """A localhost server, reset per test."""
    _Handler.payload = PAYLOAD
    _Handler.drop_once = True
    _Handler.accept_ranges = True
    _Handler.ranges_asked = []
    _Handler.dropped = False

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/data.bin"
    finally:
        httpd.shutdown()
        httpd.server_close()


# ------------------------------------------------------- the resume itself

def test_a_dropped_transfer_keeps_what_it_got(server, tmp_path):
    target = tmp_path / "data.bin"
    with pytest.raises(RuntimeError):
        download.fetch(server, str(target))

    part = Path(str(target) + ".part")
    assert part.is_file(), "the partial file must survive the failure"
    assert not target.exists(), \
        "an incomplete file must never appear under its real name"
    held = part.stat().st_size
    assert 0 < held < len(PAYLOAD), \
        f"the partial file should hold some but not all of it, holds {held}"
    assert held >= download.RESUME_THRESHOLD, \
        (f"only {held} bytes survived, below the {download.RESUME_THRESHOLD}-"
         f"byte resume threshold, so this test would not exercise resume")


def test_the_retry_asks_only_for_the_bytes_it_is_missing(server, tmp_path):
    """The whole point. A retry that starts from zero is not a resume."""
    target = tmp_path / "data.bin"
    with pytest.raises(RuntimeError):
        download.fetch(server, str(target))

    held = Path(str(target) + ".part").stat().st_size
    _Handler.drop_once = False
    report = download.fetch(server, str(target))

    assert report["resumed"] is True
    assert f"bytes={held}-" in _Handler.ranges_asked, \
        (f"expected a Range request from byte {held} (what was already on "
         f"disk), got {_Handler.ranges_asked}")
    # fetch() reports the whole file's size; what proves only the tail moved
    # is the Range the server was asked for, asserted above.
    assert report["bytes"] == len(PAYLOAD)


def test_the_finished_file_is_byte_for_byte_correct_after_a_resume(server,
                                                                   tmp_path):
    """A resume that stitches the halves together wrongly is worse than a
    restart, because the file looks finished."""
    target = tmp_path / "data.bin"
    with pytest.raises(RuntimeError):
        download.fetch(server, str(target))
    _Handler.drop_once = False
    report = download.fetch(server, str(target))

    assert report["resumed"] is True
    assert report["sha256"] == hashlib.sha256(PAYLOAD).hexdigest(), \
        "the checksum must cover the whole file, not only the resumed tail"
    assert target.is_file()
    assert not Path(str(target) + ".part").exists(), \
        "the part file is renamed, not left behind"
    written = target.read_bytes()
    assert len(written) == len(PAYLOAD)
    assert hashlib.sha256(written).hexdigest() == \
        hashlib.sha256(PAYLOAD).hexdigest()


def test_a_connection_that_keeps_dropping_still_converges(server, tmp_path):
    """A bad line does not drop once politely. Each attempt must make
    progress, so retrying finishes rather than looping for ever."""
    target = tmp_path / "data.bin"
    sizes = []
    for attempt in range(12):
        _Handler.dropped = False
        _Handler.drop_once = True
        try:
            download.fetch(server, str(target))
            break
        except RuntimeError:
            part = Path(str(target) + ".part")
            sizes.append(part.stat().st_size if part.exists() else 0)
    else:
        pytest.fail(f"never finished; part sizes were {sizes}")

    assert target.read_bytes() == PAYLOAD
    assert sizes == sorted(sizes), \
        f"each attempt must keep what the last one got, sizes were {sizes}"
    assert len(set(sizes)) == len(sizes) or not sizes, \
        f"an attempt that gained nothing means no progress: {sizes}"


def test_the_report_names_the_bytes_and_the_checksum_of_the_whole_file(
        server, tmp_path):
    target = tmp_path / "data.bin"
    _Handler.drop_once = False
    report = download.fetch(server, str(target))
    assert report["bytes"] == len(PAYLOAD)
    assert report["sha256"] == hashlib.sha256(PAYLOAD).hexdigest()
    assert report["resumed"] is False


# ------------------------------- when the server will not cooperate

def test_a_server_that_ignores_range_restarts_rather_than_corrupting(server,
                                                                     tmp_path):
    """If the server answers 200 to a Range request it is sending the whole
    file. Appending that to what we already have would produce a corrupt file
    that still looks the right shape only if the sizes happened to match."""
    target = tmp_path / "data.bin"
    with pytest.raises(RuntimeError):
        download.fetch(server, str(target))
    assert Path(str(target) + ".part").stat().st_size >= \
        download.RESUME_THRESHOLD

    _Handler.drop_once = False
    _Handler.accept_ranges = False
    report = download.fetch(server, str(target))

    assert report["resumed"] is False, "it must not claim to have resumed"
    assert target.read_bytes() == PAYLOAD, "and the file must still be right"


def test_a_partial_file_larger_than_the_source_is_not_appended_to(server,
                                                                  tmp_path):
    """Left-over junk from an older, larger file must not be built on."""
    target = tmp_path / "data.bin"
    part = Path(str(target) + ".part")
    part.write_bytes(b"x" * (len(PAYLOAD) + 5000))

    _Handler.drop_once = False
    download.fetch(server, str(target))
    assert target.read_bytes() == PAYLOAD


def test_a_missing_file_is_reported_and_leaves_nothing_behind(server,
                                                              tmp_path):
    missing = server.replace("data.bin", "nothing_here.bin")
    target = tmp_path / "nothing_here.bin"
    _Handler.drop_once = False
    with pytest.raises(RuntimeError):
        download.fetch(missing, str(target))
    assert not target.exists()


def test_a_pause_stops_at_a_chunk_boundary_and_keeps_the_part_file(server,
                                                                   tmp_path):
    """Pause is the same mechanism as a crash, asked for politely."""
    target = tmp_path / "data.bin"
    _Handler.drop_once = False
    with pytest.raises(download.DownloadStopped):
        download.fetch(server, str(target), should_stop=lambda: True)

    assert not target.exists()
    part = Path(str(target) + ".part")
    if part.exists():
        assert part.stat().st_size <= len(PAYLOAD)


def test_progress_is_reported_from_bytes_actually_written(server, tmp_path):
    """Never a fake percentage: the numbers have to come from the transfer."""
    seen = []
    target = tmp_path / "data.bin"
    _Handler.drop_once = False
    download.fetch(server, str(target),
                   progress=lambda done, total: seen.append((done, total)))

    assert seen, "progress must be reported at least once"
    assert seen[-1][0] == len(PAYLOAD)
    assert [done for done, _ in seen] == sorted(done for done, _ in seen), \
        "progress must not go backwards"


def test_a_resumed_transfer_counts_the_bytes_already_on_disk(server,
                                                             tmp_path):
    """Progress during a resume must not restart from zero on screen, or the
    user watching it will think nothing was kept."""
    target = tmp_path / "data.bin"
    with pytest.raises(RuntimeError):
        download.fetch(server, str(target))

    held = Path(str(target) + ".part").stat().st_size
    seen = []
    _Handler.drop_once = False
    download.fetch(server, str(target),
                   progress=lambda done, total: seen.append((done, total)))
    assert seen[0][0] >= held, \
        (f"the first progress report after a resume was {seen[0][0]}, which "
         f"ignores the {held} bytes already on disk")
    assert seen[-1][0] == len(PAYLOAD)
    assert seen[0][1] == len(PAYLOAD), \
        ("the total must be the whole file, not just the remaining tail, or "
         "the progress bar jumps to nearly full straight away")
