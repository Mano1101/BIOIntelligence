"""The cache: time limits, the size cap, clearing, and the offline label.

Every test redirects BIOINTELLIGENCE_DATA_DIR at a temporary folder, so none
of this touches a real user's cache.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from biointel import core_cache as cache


@pytest.fixture(autouse=True)
def temporary_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    return tmp_path


def days_ago(count):
    return (datetime.now(timezone.utc)
            - timedelta(days=count)).isoformat(timespec="seconds")


# ------------------------------------------------------- writing and reading

def test_an_answer_comes_back_with_everything_needed_to_cite_it():
    cache.write("https://rest.uniprot.org/uniprotkb/P00533.json",
                {"primaryAccession": "P00533"},
                resource="uniprot", release="2026_03", status=200)
    item = cache.read("https://rest.uniprot.org/uniprotkb/P00533.json")
    assert item is not None
    assert item.data["primaryAccession"] == "P00533"
    assert item.resource == "uniprot"
    assert item.release == "2026_03"
    assert item.status == 200
    assert item.sha256 and len(item.sha256) == 64
    assert item.retrieved_on == datetime.now(timezone.utc).date().isoformat()


def test_a_question_never_asked_returns_nothing_rather_than_an_empty_record():
    """The distinction the whole module exists for."""
    assert cache.read("https://rest.uniprot.org/uniprotkb/P99999.json") is None


def test_the_same_url_with_different_filters_is_a_different_question():
    url = "https://census.cellxgene.cziscience.com/x"
    cache.write(url, {"cells": 10}, query={"cell_type": "macrophage"})
    cache.write(url, {"cells": 99}, query={"cell_type": "neuron"})
    assert cache.read(url, {"cell_type": "macrophage"}).data == {"cells": 10}
    assert cache.read(url, {"cell_type": "neuron"}).data == {"cells": 99}
    assert cache.read(url) is None, "no filter is its own question"


def test_the_key_does_not_change_with_a_dicts_key_order():
    url = "https://rest.ensembl.org/x"
    cache.write(url, {"ok": 1}, query={"a": 1, "b": 2})
    assert cache.read(url, {"b": 2, "a": 1}) is not None


def test_a_write_in_progress_cannot_leave_a_truncated_entry(temporary_cache):
    cache.write("https://rest.uniprot.org/x", {"ok": 1})
    assert list(cache.cache_root().glob("*.part")) == []


# -------------------------------------------------------------- expiry

def test_an_entry_past_its_time_limit_is_not_served():
    url = "https://rest.uniprot.org/x"
    cache.write(url, {"ok": 1}, retrieved=days_ago(31))
    assert cache.read(url, ttl_days=30) is None
    assert cache.read(url, ttl_days=60) is not None


def test_offline_mode_serves_an_expired_entry_rather_than_nothing():
    url = "https://rest.uniprot.org/x"
    cache.write(url, {"ok": 1}, resource="uniprot", retrieved=days_ago(400))
    assert cache.read(url) is None
    stale = cache.read(url, allow_stale=True)
    assert stale is not None
    assert stale.age_days() > 390


def test_an_entry_with_no_usable_date_is_treated_as_stale_not_fresh():
    """The safe direction is to ask again."""
    url = "https://rest.uniprot.org/x"
    cache.write(url, {"ok": 1}, retrieved="not a date")
    assert cache.read(url) is None
    assert cache.read(url, allow_stale=True).age_days() is None


def test_a_damaged_entry_is_discarded_quietly():
    url = "https://rest.uniprot.org/x"
    cache.entry_path(url).write_text("{ this is not json",
                                     encoding="utf-8")
    assert cache.read(url) is None
    assert not cache.entry_path(url).exists()


def test_an_entry_from_an_older_schema_is_discarded_not_misread():
    url = "https://rest.uniprot.org/x"
    cache.entry_path(url).write_text(
        json.dumps({"url": url, "data": {"ok": 1}, "schema": 1}),
        encoding="utf-8")
    assert cache.read(url) is None


# ------------------------------------------------------------- the label

def test_the_label_names_the_resource_the_release_and_the_date():
    cache.write("https://rest.uniprot.org/x", {"ok": 1}, resource="uniprot",
                release="2026_03", retrieved="2026-11-20T10:00:00+00:00")
    item = cache.read("https://rest.uniprot.org/x", ttl_days=None)
    label = item.label()
    assert "uniprot" in label
    assert "2026_03" in label
    assert "2026-11-20" in label


def test_the_label_does_not_invent_a_date_it_does_not_have():
    item = cache.Entry(url="https://rest.uniprot.org/x", data=None)
    assert "unrecorded date" in item.label()


def test_the_offline_note_says_how_old_the_answer_is():
    cache.write("https://rest.uniprot.org/x", {"ok": 1}, resource="uniprot",
                retrieved=days_ago(12))
    item = cache.read("https://rest.uniprot.org/x", allow_stale=True)
    note = cache.offline_note(item)
    assert "Offline mode" in note
    assert "12 day(s) ago" in note
    assert "may have changed" in note


def test_a_miss_in_offline_mode_is_not_reported_as_an_absent_record():
    note = cache.offline_note(None)
    assert "not in the cache" in note
    assert "not evidence that the record does not exist" in note


# -------------------------------------------------------------- the status

def test_the_status_panel_counts_what_is_there_and_what_is_stale():
    cache.write("https://rest.uniprot.org/a", {"n": 1}, resource="uniprot")
    cache.write("https://rest.uniprot.org/b", {"n": 2}, resource="uniprot",
                retrieved=days_ago(99))
    cache.write("https://rest.ensembl.org/c", {"n": 3}, resource="ensembl")
    report = cache.status()
    assert report["entries"] == 3
    assert report["stale"] == 1
    assert report["by_resource"] == {"ensembl": 1, "uniprot": 2}
    assert report["megabytes"] >= 0
    assert report["ttl_days"] == cache.DEFAULT_TTL_DAYS


def test_the_status_says_no_database_is_mirrored():
    text = cache.status()["limitations"]
    assert "No database is mirrored" in text
    assert "only as current as its" in text


# --------------------------------------------------------------- pruning

def test_pruning_removes_what_has_expired_and_keeps_what_has_not():
    cache.write("https://rest.uniprot.org/old", {"n": 1},
                retrieved=days_ago(90))
    cache.write("https://rest.uniprot.org/new", {"n": 2})
    report = cache.prune(ttl_days=30)
    assert report["expired_removed"] == 1
    assert cache.read("https://rest.uniprot.org/new") is not None
    assert cache.read("https://rest.uniprot.org/old", allow_stale=True) is None


def test_the_size_cap_drops_the_oldest_first():
    for index in range(6):
        cache.write(f"https://rest.uniprot.org/{index}",
                    {"padding": "x" * 20000},
                    retrieved=days_ago(index))     # 0 newest, 5 oldest
    before = cache.status()["megabytes"]
    report = cache.prune(ttl_days=365, max_megabytes=before * 0.5)
    assert report["removed_for_size"] >= 1
    assert cache.read("https://rest.uniprot.org/0", ttl_days=365) is not None, \
        "the newest entry must survive"
    assert cache.read("https://rest.uniprot.org/5", ttl_days=365) is None, \
        "the oldest should go first"


def test_pruning_an_empty_cache_is_not_an_error():
    report = cache.prune()
    assert report["expired_removed"] == 0
    assert report["megabytes_remaining"] == 0


# --------------------------------------------------------------- clearing

def test_clearing_removes_every_answer_and_says_what_it_did_not_touch():
    cache.write("https://rest.uniprot.org/a", {"n": 1})
    cache.write("https://rest.ensembl.org/b", {"n": 2})
    report = cache.clear()
    assert report["removed"] == 2
    assert cache.status()["entries"] == 0
    assert "Projects, results" in report["note"]


def test_clearing_leaves_a_users_other_files_where_they_are(temporary_cache):
    """A misconfigured data folder must not turn "clear cache" into a deletion
    of whatever else is in that folder."""
    cache.write("https://rest.uniprot.org/a", {"n": 1})
    bystander = cache.cache_root() / "my_notes.txt"
    bystander.write_text("do not delete me", encoding="utf-8")
    nested = cache.cache_root() / "important"
    nested.mkdir()
    (nested / "data.csv").write_text("1,2,3", encoding="utf-8")

    cache.clear()

    assert bystander.read_text(encoding="utf-8") == "do not delete me"
    assert (nested / "data.csv").is_file()


def test_clearing_an_empty_cache_is_not_an_error():
    assert cache.clear()["removed"] == 0


def test_the_application_still_works_after_a_clear():
    url = "https://rest.uniprot.org/a"
    cache.write(url, {"n": 1})
    cache.clear()
    assert cache.read(url) is None
    cache.write(url, {"n": 2})
    assert cache.read(url).data == {"n": 2}


# -------------------------------------------------------------- migration

def test_entries_from_the_earlier_cache_are_brought_forward_with_their_dates(
        temporary_cache):
    old = temporary_cache / "cell_view_cache"
    old.mkdir()
    url = "https://rest.uniprot.org/uniprotkb/P00533.json"
    (old / "abc.json").write_text(json.dumps({
        "ok": True, "url": url, "status": 200,
        "data": {"primaryAccession": "P00533"},
        "retrieved": "2026-11-20T10:00:00+00:00"}), encoding="utf-8")

    report = cache.migrate_from()
    assert report["moved"] == 1
    item = cache.read(url, ttl_days=None)
    assert item.data["primaryAccession"] == "P00533"
    assert item.retrieved_on == "2026-11-20", \
        "a migrated entry must not be stamped with today's date"
    assert not old.exists(), "a fully migrated folder is removed"


def test_migration_with_nothing_to_migrate_says_so():
    assert cache.migrate_from()["moved"] == 0


def test_an_unreadable_old_entry_is_skipped_and_the_folder_is_kept(
        temporary_cache):
    old = temporary_cache / "cell_view_cache"
    old.mkdir()
    (old / "broken.json").write_text("not json", encoding="utf-8")
    report = cache.migrate_from()
    assert report["moved"] == 0 and report["skipped"] == 1
    assert old.exists(), "a folder with unmigrated entries is left in place"
