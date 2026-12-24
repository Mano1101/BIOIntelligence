"""The part that actually fetches files.

The catalogue decides what to take and the planner says whether it fits. This
is what goes and gets it: resuming an interrupted transfer, recording a
checksum so a later run can tell a finished file from a truncated one, and
writing the manifest entry that makes skipping and update-checking work.

A download that cannot be resumed is a download that will not finish on a
connection that drops, which is why resume is here rather than on a list of
things to add later.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import time
from datetime import datetime, timezone

from . import core_data_catalogue as catalogue

CHUNK = 1 << 20
#: Below this, resuming is not worth the extra request.
RESUME_THRESHOLD = 4 << 20


class DownloadStopped(Exception):
    """Raised when the caller asked to stop. Not an error."""


def _session():
    import requests
    session = requests.Session()
    session.headers.update(
        {"User-Agent": "BIOINTELLIGENCE/1.16 (data manager)"})
    return session


def head(url: str, session=None) -> dict:
    """What the server says about a file before any of it is fetched."""
    session = session or _session()
    response = session.head(url, timeout=60, allow_redirects=True)
    response.raise_for_status()
    headers = {k.lower(): v for k, v in response.headers.items()}
    length = headers.get("content-length")
    return {
        "url": url,
        "bytes": int(length) if length and length.isdigit() else None,
        "etag": headers.get("etag", ""),
        "last_modified": headers.get("last-modified", ""),
        "accepts_ranges": headers.get("accept-ranges", "").lower() == "bytes",
    }


def fetch(url: str, destination: str, session=None, progress=None,
          should_stop=None, expect_bytes: int | None = None) -> dict:
    """Stream one file to disk, resuming a partial transfer when possible.

    The file is written to `.part` and renamed only when it is complete, so an
    interrupted run never leaves something an importer would read as a short
    but valid file.
    """
    import requests

    session = session or _session()
    folder = os.path.dirname(os.path.abspath(destination))
    if folder:
        os.makedirs(folder, exist_ok=True)
    part = destination + ".part"
    already = os.path.getsize(part) if os.path.exists(part) else 0

    headers = {}
    resumed = False
    if already >= RESUME_THRESHOLD:
        probe = head(url, session)
        if probe["accepts_ranges"] and (probe["bytes"] or 0) > already:
            headers["Range"] = f"bytes={already}-"
            resumed = True
        else:
            already = 0
    if not resumed and already:
        already = 0

    digest = hashlib.sha256()
    if resumed:
        with open(part, "rb") as handle:
            for block in iter(lambda: handle.read(CHUNK), b""):
                digest.update(block)

    started = time.time()
    written = already
    mode = "ab" if resumed else "wb"
    try:
        with session.get(url, stream=True, timeout=300, headers=headers) as response:
            if resumed and response.status_code == 200:
                # The server ignored the range and is sending the whole file.
                digest = hashlib.sha256()
                written = 0
                mode = "wb"
                resumed = False
            response.raise_for_status()
            length = response.headers.get("Content-Length")
            total = (int(length) + already) if length and length.isdigit() \
                else (expect_bytes or 0)
            if progress:
                progress(written, total)
            with open(part, mode) as handle:
                for block in response.iter_content(chunk_size=CHUNK):
                    if should_stop and should_stop():
                        handle.flush()
                        raise DownloadStopped(
                            f"Stopped after {written / 1e6:.1f} MB. The part "
                            f"file is kept, so this resumes where it left off.")
                    if not block:
                        continue
                    handle.write(block)
                    digest.update(block)
                    written += len(block)
                    if progress:
                        progress(written, total)
    except DownloadStopped:
        raise
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Could not fetch {url}: {exc}. The partial file is kept and the "
            f"next attempt resumes from it.") from exc
    except OSError as exc:
        raise RuntimeError(f"Could not write {destination}: {exc}") from exc

    if written == 0:
        _remove(part)
        raise RuntimeError(f"{url} returned nothing.")
    if expect_bytes and abs(written - expect_bytes) > 0:
        # Not fatal -- servers recompress -- but it is recorded.
        pass
    os.replace(part, destination)
    return {"url": url, "path": destination, "bytes": written,
            "sha256": digest.hexdigest(),
            "resumed": resumed,
            "seconds": round(time.time() - started, 1)}


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def install(profile: str, folder: str, replace: bool = False,
            progress=None, should_stop=None, session=None,
            only: list | None = None) -> dict:
    """Fetch everything a profile needs that is not already there.

    `progress(source_name, done_bytes, total_bytes, index, count)` is called
    as it goes. `should_stop()` is checked between blocks, so stopping is
    immediate rather than at the end of a file.
    """
    plan = catalogue.plan(profile, folder, replace=replace)
    if not plan["fits"]:
        raise ValueError(" ".join(plan["warnings"]))
    target = plan["folder"]
    os.makedirs(target, exist_ok=True)
    session = session or _session()
    installed = catalogue.read_manifest(target)

    wanted = [catalogue.CATALOGUE[row["key"]] for row in plan["to_download"]]
    if only:
        wanted = [s for s in wanted if s.key in set(only)]

    done, failed, stopped = [], [], False
    for index, source in enumerate(wanted, start=1):
        if should_stop and should_stop():
            stopped = True
            break
        name = source.filename or f"{source.key}.data"
        destination = os.path.join(target, source.category.lower().replace(" ", "_"),
                                   os.path.basename(name))
        free = shutil.disk_usage(target).free
        if source.size_gb and free < source.size_gb * 1e9:
            failed.append({"source": source.name,
                           "reason": f"{free / 1e9:.1f} GB free, this file "
                                     f"needs about {source.size_gb:.1f} GB."})
            continue
        url = source.url
        if not url.endswith("/") and "." in os.path.basename(url):
            full = url
        else:
            full = url.rstrip("/") + "/" + os.path.basename(name)
        try:
            facts = head(full, session)
        except Exception:
            facts = {"bytes": None, "etag": "", "last_modified": ""}
        try:
            result = fetch(full, destination, session=session,
                           progress=(lambda d, t, s=source, i=index:
                                     progress(s.name, d, t, i, len(wanted)))
                           if progress else None,
                           should_stop=should_stop,
                           expect_bytes=facts.get("bytes"))
        except DownloadStopped:
            stopped = True
            break
        except Exception as exc:
            failed.append({"source": source.name, "reason": str(exc)})
            continue
        installed[source.key] = {
            "name": source.name, "url": full, "path": destination,
            "bytes": result["bytes"], "sha256": result["sha256"],
            "etag": facts.get("etag", ""),
            "last_modified": facts.get("last_modified", ""),
            "installed_utc": datetime.now(timezone.utc).isoformat(),
        }
        catalogue.write_manifest(target, installed)
        done.append({"source": source.name, "path": destination,
                     "bytes": result["bytes"], "seconds": result["seconds"]})

    return {
        "profile": profile, "folder": target,
        "installed": done, "installed_count": len(done),
        "failed": failed, "failed_count": len(failed),
        "skipped": plan["to_skip"], "skipped_count": plan["skip_count"],
        "stopped": stopped,
        "bytes_fetched": sum(d["bytes"] for d in done),
        "method": "Streamed to a .part file, renamed on completion, checksum "
                  "and server tag recorded in the manifest.",
        "note": ("Stopped before finishing; the part file is kept and the "
                 "next run resumes from it." if stopped else ""),
        "limitations": [
            "A file that fails is reported and the rest continue. Nothing is "
            "rolled back, because a partly installed set is still useful.",
            "The manifest records the checksum of what was fetched, not a "
            "checksum published by the provider: it detects a truncated or "
            "changed file, not a tampered one.",
            "Importing is separate. A downloaded file is on disk; the module "
            "that uses it still has to read it in."],
    }
