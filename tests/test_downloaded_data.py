"""Keeping, and getting rid of, what was fetched from online.

The reported problem: fetch a gene, fetch a structure, use them, and the
disk fills with things nobody decided to keep.
"""
import os
import tempfile

import pytest


@pytest.fixture()
def cache(monkeypatch):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", tempfile.mkdtemp())
    from biointel import core_cache
    # cache_root reads the variable each call, so nothing is carried over.
    assert not list(core_cache.cache_root().glob("*.json"))
    return core_cache


def test_what_is_on_the_disk_is_listed_with_its_size(cache):
    cache.write("https://rest.uniprot.org/uniprotkb/P69905", {"a": 1},
                resource="UniProt")
    report = cache.status()
    assert report["entries"] == 1
    row = report["rows"][0]
    assert row["resource"] == "UniProt"
    assert row["kilobytes"] > 0
    assert row["name"].endswith(".json")
    assert row["keep"] is False


def test_one_item_can_be_deleted_on_its_own(cache):
    cache.write("https://a/1", {"a": 1})
    cache.write("https://a/2", {"a": 2})
    name = cache.status()["rows"][0]["name"]
    assert cache.remove(name)["removed"] == 1
    assert cache.status()["entries"] == 1


def test_deleting_something_already_gone_is_not_an_error(cache):
    """The user asked for it not to be there, and it is not there."""
    assert cache.remove("deadbeef" * 4 + ".json")["removed"] == 0


@pytest.mark.parametrize("bad", ["../escape.json", "sub/dir.json", "x.txt"])
def test_a_name_that_is_not_a_cache_entry_is_refused(cache, bad):
    with pytest.raises(ValueError):
        cache.remove(bad)


def test_kept_items_survive_the_age_limit(cache):
    """A structure you are working on must not vanish on its own."""
    cache.write("https://a/old", {"a": 1}, retrieved="2001-01-01T00:00:00Z")
    name = cache.status()["rows"][0]["name"]
    cache.set_keep(name, True)
    outcome = cache.prune(ttl_days=1)
    assert outcome["expired_removed"] == 0
    assert outcome["kept_untouched"] == 1
    assert cache.status()["entries"] == 1


def test_an_unkept_item_still_expires(cache):
    cache.write("https://a/old", {"a": 1}, retrieved="2001-01-01T00:00:00Z")
    assert cache.prune(ttl_days=1)["expired_removed"] == 1


def test_kept_items_survive_the_size_limit(cache):
    cache.write("https://a/big", {"a": "x" * 5000})
    name = cache.status()["rows"][0]["name"]
    cache.set_keep(name, True)
    outcome = cache.prune(ttl_days=3650, max_megabytes=0.000001)
    assert outcome["removed_for_size"] == 0
    assert cache.status()["entries"] == 1


def test_delete_everything_not_kept(cache):
    """The disk-is-full case: clear the lot, keep the two that matter."""
    for index in range(4):
        cache.write(f"https://a/{index}", {"a": index})
    rows = cache.status()["rows"]
    cache.set_keep(rows[0]["name"], True)
    outcome = cache.purge_unkept()
    assert outcome["removed"] == 3
    assert outcome["kept"] == 1
    assert cache.status()["entries"] == 1


def test_refetching_does_not_unmark_something_the_user_kept(cache):
    cache.write("https://a/1", {"a": 1})
    name = cache.status()["rows"][0]["name"]
    cache.set_keep(name, True)
    cache.write("https://a/1", {"a": 2})            # fetched again
    assert cache.status()["rows"][0]["keep"] is True


def test_the_summary_separates_kept_from_the_rest(cache):
    cache.write("https://a/1", {"a": 1})
    cache.write("https://a/2", {"a": 2})
    cache.set_keep(cache.status()["rows"][0]["name"], True)
    report = cache.status()
    assert report["kept"] == 1
    assert report["kept_megabytes"] >= 0
    assert report["entries"] == 2


def test_the_page_lists_them_and_offers_to_delete(qapp, cache):
    from biointel.mod_packages import PackagesPanel
    cache.write("https://files.rcsb.org/download/1AKE.pdb", {"x": 1},
                resource="RCSB PDB")
    panel = PackagesPanel()
    assert panel.downloads_table.rowCount() == 1
    assert "1AKE" in panel.downloads_table.item(0, 2).text()
    assert panel.delete_unkept.isEnabled() is True
    assert "MB" in panel.downloads_summary.text()


def test_refreshing_the_page_does_not_change_what_is_kept(qapp, cache):
    """Filling the table fires itemChanged for every row it writes."""
    from biointel.mod_packages import PackagesPanel
    for index in range(3):
        cache.write(f"https://a/{index}", {"a": index})
    panel = PackagesPanel()
    cache.set_keep(panel._download_names[0], True)
    panel.refresh_downloads()
    panel.refresh_downloads()
    assert cache.status()["kept"] == 1
