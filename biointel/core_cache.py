"""The cache manager: time-limited, size-capped, and clearable by the user.

The storage policy this implements is deliberate. **No database is mirrored.**
What is kept is the answer to a question somebody actually asked, for a while,
so that the same question asked again does not become another request to a
public service that is paying for the bandwidth.

Every entry records what it is and when it came from where:

``url`` ``query`` ``resource`` ``release`` ``status`` ``retrieved`` ``sha256``

so that an answer served from the cache can say *which release of which
resource, retrieved on which day* — which is the difference between a cached
fact and a stale one presented as current.

Three rules the rest of the application relies on:

* **A cache miss is never an empty result.** ``read`` returns ``None``, and the
  caller has to decide what that means. Returning an empty record would make
  "we have not asked" look like "there is nothing there".
* **Offline mode serves the cache only**, and every answer carries the date it
  was cached, in words, where a user will read it.
* **The user can delete all of it** without hunting for a folder, and nothing
  in the application breaks when they do.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

FOLDER_NAME = "online_cache"
#: How long an entry is served before it is refetched. Thirty days suits
#: annotation, which changes on a release cycle of weeks; a caller with
#: faster-moving data passes its own ttl_days.
DEFAULT_TTL_DAYS = 30
#: The cache stops growing here. Reached, the oldest entries go first.
DEFAULT_MAX_MEGABYTES = 500
#: Entries written by a build before this are discarded rather than read: an
#: entry whose shape we no longer understand is worse than no entry.
SCHEMA = 2


def cache_root() -> Path:
    """The cache folder, honouring the data-folder choice made at install."""
    override = os.environ.get("BIOINTELLIGENCE_DATA_DIR", "").strip()
    base = Path(override).expanduser() if override else (
        Path.home() / "BIOINTELLIGENCE Data")
    folder = base / FOLDER_NAME
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _key(url: str, query: Any = None) -> str:
    """A stable name for one question.

    The query is part of the key, because two POST-like calls to the same
    endpoint with different filters are different questions. ``sort_keys``
    keeps a dict's key order from changing the name.
    """
    material = url if query is None else (
        url + "\n" + json.dumps(query, sort_keys=True, default=str))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]


def entry_path(url: str, query: Any = None) -> Path:
    return cache_root() / f"{_key(url, query)}.json"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp() -> str:
    return _now().isoformat(timespec="seconds")


@dataclass
class Entry:
    """One cached answer and where it came from."""

    url: str
    data: Any
    resource: str = ""
    release: str = ""
    status: int = 200
    retrieved: str = ""
    sha256: str = ""
    query: Any = None
    schema: int = SCHEMA
    #: Kept until the user says otherwise.
    #:
    #: Everything in this folder is a copy of an answer that can be asked
    #: for again, so the cache is free to drop any of it -- which is right
    #: until someone fetches a structure, works on it for an afternoon, and
    #: finds it gone because the folder went over its size limit. Marking an
    #: entry keeps it: neither the age limit nor the size limit touches it,
    #: and only an explicit delete removes it.
    keep: bool = False

    @property
    def retrieved_on(self) -> str:
        """The date, for showing a person. Empty if it was never recorded."""
        return (self.retrieved or "")[:10]

    def age_days(self) -> float | None:
        when = _parse(self.retrieved)
        if when is None:
            return None
        return (_now() - when).total_seconds() / 86400.0

    def is_fresh(self, ttl_days: float = DEFAULT_TTL_DAYS) -> bool:
        age = self.age_days()
        # An entry with no usable timestamp is treated as stale rather than
        # fresh: the safe direction is to ask again.
        return age is not None and age < ttl_days

    def label(self) -> str:
        """What the interface puts next to data that came from here."""
        where = self.resource or "the source"
        when = self.retrieved_on or "an unrecorded date"
        release = f", release {self.release}" if self.release else ""
        return f"cached from {where}{release} on {when}"

    def as_dict(self) -> dict:
        return {"url": self.url, "query": self.query, "data": self.data,
                "resource": self.resource, "release": self.release,
                "status": self.status, "retrieved": self.retrieved,
                "sha256": self.sha256, "schema": self.schema,
                "keep": bool(self.keep)}


def _parse(text: str) -> datetime | None:
    if not text:
        return None
    try:
        when = datetime.fromisoformat(text)
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def write(url: str, data: Any, *, resource: str = "", release: str = "",
          status: int = 200, query: Any = None,
          retrieved: str = "", keep: bool | None = None) -> Entry:
    """Store one answer. Returns the entry as stored.

    ``keep`` left as None preserves whatever the existing entry was marked,
    so refetching something the user asked to keep does not quietly unmark
    it.
    """
    body = json.dumps(data, sort_keys=True, default=str)
    if keep is None:
        existing = read(url, query, ttl_days=None)
        keep = bool(existing.keep) if existing is not None else False
    item = Entry(url=url, data=data, resource=resource, release=release,
                 status=int(status), retrieved=retrieved or _stamp(),
                 sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
                 query=query, keep=bool(keep))
    path = entry_path(url, query)
    # Written beside the target and moved into place, so a crash or a full
    # disk halfway through leaves the old entry rather than a truncated one.
    temporary = path.with_suffix(".part")
    temporary.write_text(json.dumps(item.as_dict(), default=str),
                         encoding="utf-8")
    temporary.replace(path)
    return item


def read(url: str, query: Any = None, *,
         ttl_days: float | None = DEFAULT_TTL_DAYS,
         allow_stale: bool = False) -> Entry | None:
    """Return a cached entry, or ``None``.

    ``None`` means *we have not asked, or the answer has expired* — never
    *there is nothing there*. With ``allow_stale`` an expired entry is
    returned anyway, which is what offline mode does: an old answer that says
    how old it is beats no answer.
    """
    path = entry_path(url, query)
    if not path.is_file():
        return None
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        # A damaged entry is removed rather than reported: it is a cache.
        path.unlink(missing_ok=True)
        return None
    if int(held.get("schema", 0)) != SCHEMA:
        path.unlink(missing_ok=True)
        return None
    item = Entry(url=held.get("url", url), data=held.get("data"),
                 resource=held.get("resource", ""),
                 release=held.get("release", ""),
                 status=int(held.get("status", 200) or 200),
                 retrieved=held.get("retrieved", ""),
                 sha256=held.get("sha256", ""), query=held.get("query"),
                 schema=SCHEMA, keep=bool(held.get("keep", False)))
    if allow_stale or ttl_days is None:
        return item
    return item if item.is_fresh(ttl_days) else None


def entries() -> Iterator[tuple[Path, dict]]:
    """Every readable entry on disk, with its path."""
    for path in sorted(cache_root().glob("*.json")):
        try:
            yield path, json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            continue


def status(*, ttl_days: float = DEFAULT_TTL_DAYS,
           max_megabytes: float = DEFAULT_MAX_MEGABYTES) -> dict:
    """What is in the cache, for the interface's "clear cache" panel."""
    rows, total = [], 0
    for path, held in entries():
        size = path.stat().st_size
        total += size
        item = Entry(url=held.get("url", ""), data=None,
                     resource=held.get("resource", ""),
                     release=held.get("release", ""),
                     retrieved=held.get("retrieved", ""))
        rows.append({"resource": item.resource or "unknown",
                     "url": item.url, "release": item.release,
                     "retrieved": item.retrieved_on,
                     "age_days": (None if item.age_days() is None
                                  else round(item.age_days(), 1)),
                     "fresh": item.is_fresh(ttl_days),
                     "keep": bool(held.get("keep", False)),
                     "name": path.name,
                     "kilobytes": round(size / 1024, 1)})
    by_resource: dict[str, int] = {}
    for row in rows:
        by_resource[row["resource"]] = by_resource.get(row["resource"], 0) + 1
    return {
        "folder": str(cache_root()),
        "entries": len(rows),
        "megabytes": round(total / 1e6, 2),
        "limit_megabytes": max_megabytes,
        "ttl_days": ttl_days,
        "stale": sum(1 for row in rows if not row["fresh"]),
        "kept": sum(1 for row in rows if row["keep"]),
        "kept_megabytes": round(
            sum(row["kilobytes"] for row in rows if row["keep"]) / 1000, 2),
        "by_resource": dict(sorted(by_resource.items())),
        "rows": rows,
        "method": ("Raw answers from online resources, stored per question "
                   "with the resource, release, HTTP status, retrieval time "
                   "and a SHA-256 of the body."),
        "limitations": ("No database is mirrored here; this holds only "
                        "answers to questions that were asked. Entries are "
                        "refetched once older than the time limit, and "
                        "nothing watches for an upstream revision before "
                        "then, so an entry is only as current as its "
                        "retrieval date."),
    }


def prune(*, ttl_days: float = DEFAULT_TTL_DAYS,
          max_megabytes: float = DEFAULT_MAX_MEGABYTES) -> dict:
    """Drop expired entries, then the oldest, until under the size cap."""
    expired, removed_bytes = 0, 0
    surviving: list[tuple[Path, float, int]] = []

    kept = 0
    for path, held in entries():
        size = path.stat().st_size
        if held.get("keep"):
            # Marked by the user. Neither limit applies.
            kept += 1
            continue
        when = _parse(held.get("retrieved", ""))
        age = None if when is None else (_now() - when).total_seconds() / 86400.0
        if age is None or age >= ttl_days:
            path.unlink(missing_ok=True)
            expired += 1
            removed_bytes += size
            continue
        surviving.append((path, when.timestamp() if when else 0.0, size))

    over = 0
    total = sum(size for _, _, size in surviving)
    cap = max_megabytes * 1e6
    # Oldest first, so what is dropped to make room is what is least likely
    # to be asked for again.
    for path, _, size in sorted(surviving, key=lambda row: row[1]):
        if total <= cap:
            break
        path.unlink(missing_ok=True)
        total -= size
        removed_bytes += size
        over += 1

    return {"expired_removed": expired, "removed_for_size": over,
            "kept_untouched": kept,
            "megabytes_freed": round(removed_bytes / 1e6, 2),
            "megabytes_remaining": round(total / 1e6, 2),
            "ttl_days": ttl_days, "limit_megabytes": max_megabytes}


def remove(name: str) -> dict:
    """Delete one entry, by the file name :func:`status` reported for it.

    A name is taken rather than a URL because that is what the interface
    has in front of it, and because a URL has to be hashed with its query to
    find the file -- two ways of naming the same thing is one way too many.

    Deleting something that is already gone is not an error: the user asked
    for it to not be there, and it is not there.
    """
    if "/" in name or "\\" in name or not name.endswith(".json"):
        raise ValueError(f"{name!r} is not a cache entry name")
    path = cache_root() / name
    if not path.is_file():
        return {"removed": 0, "megabytes_freed": 0.0, "name": name}
    size = path.stat().st_size
    path.unlink(missing_ok=True)
    return {"removed": 1, "megabytes_freed": round(size / 1e6, 4),
            "name": name}


def set_keep(name: str, keep: bool) -> bool:
    """Mark or unmark one entry as kept. True if the entry was there."""
    if "/" in name or "\\" in name or not name.endswith(".json"):
        raise ValueError(f"{name!r} is not a cache entry name")
    path = cache_root() / name
    if not path.is_file():
        return False
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return False
    held["keep"] = bool(keep)
    temporary = path.with_suffix(".part")
    temporary.write_text(json.dumps(held, default=str), encoding="utf-8")
    temporary.replace(path)
    return True


def purge_unkept() -> dict:
    """Delete everything the user has not marked to keep.

    This is the one the disk-is-full case needs: fetch a gene, fetch a
    structure, work with them, then clear the lot without losing the two
    things worth holding on to.
    """
    removed, freed = 0, 0
    for path, held in entries():
        if held.get("keep"):
            continue
        freed += path.stat().st_size
        path.unlink(missing_ok=True)
        removed += 1
    after = status()
    return {"removed": removed, "megabytes_freed": round(freed / 1e6, 2),
            "kept": after["entries"],
            "megabytes_remaining": after["megabytes"]}


def clear() -> dict:
    """Delete every cached answer. Nothing else is stored in this folder."""
    folder = cache_root()
    before = status()
    # Only this application's own entries are removed, by extension, so a
    # misconfigured BIOINTELLIGENCE_DATA_DIR cannot take a user's files with
    # it. The folder itself is left in place.
    for path in folder.glob("*.json"):
        path.unlink(missing_ok=True)
    for path in folder.glob("*.part"):
        path.unlink(missing_ok=True)
    return {"removed": before["entries"],
            "megabytes_freed": before["megabytes"],
            "folder": str(folder),
            "note": ("Only cached online answers were deleted. Projects, "
                     "results and downloaded reference data are stored "
                     "elsewhere and are untouched.")}


def migrate_from(old_folder_name: str = "cell_view_cache") -> dict:
    """Move entries written by the earlier Live Cell View cache, if any.

    The old folder held the same information under different key names. It is
    read, converted and moved rather than left behind, so the first run after
    an update does not refetch everything the user already has.
    """
    override = os.environ.get("BIOINTELLIGENCE_DATA_DIR", "").strip()
    base = Path(override).expanduser() if override else (
        Path.home() / "BIOINTELLIGENCE Data")
    old = base / old_folder_name
    if not old.is_dir():
        return {"moved": 0, "folder": str(old), "note": "nothing to migrate"}
    moved, skipped = 0, 0
    for path in old.glob("*.json"):
        try:
            held = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            skipped += 1
            continue
        url = held.get("url", "")
        if not url or "data" not in held:
            skipped += 1
            continue
        write(url, held["data"], resource="uniprot",
              status=int(held.get("status", 200) or 200),
              retrieved=held.get("retrieved", ""))
        moved += 1
    if moved and not skipped:
        shutil.rmtree(old, ignore_errors=True)
    return {"moved": moved, "skipped": skipped, "folder": str(old),
            "note": ("Entries from the earlier cell-view cache were brought "
                     "forward with their original retrieval dates, so "
                     "nothing is presented as newer than it is.")}


def offline_note(item: Entry | None) -> str:
    """One sentence for the interface when offline mode served the answer."""
    if item is None:
        return ("Offline mode: this question is not in the cache, so there is "
                "no answer to show. That is not evidence that the record does "
                "not exist.")
    age = item.age_days()
    how_old = "" if age is None else f" ({age:.0f} day(s) ago)"
    return (f"Offline mode: shown from the cache, {item.label()}{how_old}. "
            f"It may have changed since.")
