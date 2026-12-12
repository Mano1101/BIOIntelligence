"""Which sources live on disk, which are fetched on use, which stay online."""
import json
import os

import pytest

from biointel import core_data_catalogue as cat


def test_every_source_declares_a_tier_a_profile_and_a_reason():
    for key, source in cat.CATALOGUE.items():
        assert source.tier in cat.TIERS, key
        assert source.profile in cat.PROFILES, key
        assert source.why, key


def test_anything_downloaded_has_somewhere_to_download_from():
    for source in cat.CATALOGUE.values():
        if source.tier == "local":
            assert source.url.startswith("http"), source.key
            assert source.licence, source.key


def test_profiles_are_cumulative():
    essential = {s.key for s in cat.sources_for("essential")}
    research = {s.key for s in cat.sources_for("research")}
    complete = {s.key for s in cat.sources_for("complete")}
    assert essential < research < complete


def test_each_profile_is_bigger_than_the_one_before():
    sizes = [cat.profile_summary(p)["size_total_gb"] for p in cat.PROFILE_ORDER]
    assert sizes == sorted(sizes)
    assert sizes[0] < sizes[1] < sizes[2]


def test_an_unknown_profile_names_the_real_ones():
    with pytest.raises(ValueError) as err:
        cat.sources_for("everything")
    assert "essential" in str(err.value)


def test_a_verified_size_is_separated_from_an_estimate():
    summary = cat.profile_summary("complete")
    assert summary["size_verified_gb"] > 0
    assert summary["size_estimated_gb"] > 0
    assert "estimate" in summary["size_caveat"].lower()


def test_a_source_with_no_size_is_reported_unknown_not_counted_as_zero():
    """The only unsized source is nr, which now sits outside every profile."""
    row = cat.CATALOGUE["blast_nr"].as_row()
    assert row["size_gb"] is None
    assert row["size_is"] == "unknown"
    assert cat.CATALOGUE["blast_nr"].tier == "bulk"


def test_the_pdb_archive_carries_its_published_size():
    row = cat.CATALOGUE["pdb_archive"].as_row()
    assert row["size_is"] == "verified"
    assert 1400 < cat.CATALOGUE["pdb_archive"].size_gb < 1500


def test_things_that_loop_are_downloaded_and_single_lookups_are_not():
    assert cat.CATALOGUE["ncbi_gene_info"].tier == "local"
    assert cat.CATALOGUE["reactome"].tier == "local"
    assert cat.CATALOGUE["pdb_entry"].tier == "cache"
    assert cat.CATALOGUE["clinvar"].tier == "online"


def test_kegg_stays_online_for_the_licence_not_the_size():
    source = cat.CATALOGUE["kegg"]
    assert source.tier == "online"
    assert "licence" in source.why.lower() or "licence" in source.note.lower()


# --------------------------------------------------------------- the disk
def test_free_space_is_measured_where_the_folder_would_go(tmp_path):
    disk = cat.inspect_disk(str(tmp_path / "not" / "created" / "yet"))
    assert disk["free_gb"] > 0
    assert disk["exists"] is False


def test_a_folder_that_does_not_exist_yet_names_the_disk_it_measured():
    """The free space is the nearest existing parent's, and it says so."""
    disk = cat.inspect_disk("/nonexistent-folder-xyz/data")
    assert disk["exists"] is False
    assert disk["measured_at_is_the_folder"] is False
    # The root of the disk the path lands on: "/" here, but on Windows a
    # leading slash means the current drive's root, such as "D:\\".
    root = os.path.splitdrive(os.path.abspath("/nonexistent-folder-xyz"))[0]
    assert disk["measured_at"] == root + os.sep


def test_an_unmounted_drive_letter_is_refused(monkeypatch):
    """On Windows a missing drive must not silently measure another disk."""
    monkeypatch.setattr(os.path, "splitdrive", lambda p: ("Q:", p))
    monkeypatch.setattr(os.path, "isdir", lambda p: False)
    with pytest.raises(ValueError) as err:
        cat.inspect_disk("Q:/biointel")
    assert "not mounted" in str(err.value)


def test_a_plan_that_does_not_fit_says_so(tmp_path, monkeypatch):
    real = cat.inspect_disk

    def tiny(folder):
        disk = real(folder)
        disk["free_gb"] = 3.0
        return disk

    monkeypatch.setattr(cat, "inspect_disk", tiny)
    result = cat.plan("complete", str(tmp_path))
    assert result["fits"] is False
    assert any("is free" in w for w in result["warnings"])


def test_a_plan_that_barely_fits_still_warns_about_headroom(tmp_path, monkeypatch):
    real = cat.inspect_disk

    def snug(folder):
        disk = real(folder)
        disk["free_gb"] = cat.profile_summary("research")["size_total_gb"] + 1
        return disk

    monkeypatch.setattr(cat, "inspect_disk", snug)
    result = cat.plan("research", str(tmp_path))
    assert result["fits"] is True
    assert any("only" in w for w in result["warnings"])


def test_a_plan_downloads_nothing(tmp_path):
    before = set(os.listdir(tmp_path))
    cat.plan("research", str(tmp_path))
    assert set(os.listdir(tmp_path)) == before


# ------------------------------------------------------- skip and replace
def _install(folder, key, **extra):
    sources = cat.read_manifest(folder)
    sources[key] = {"installed_utc": "2026-01-01T00:00:00+00:00",
                    "bytes": 1234, **extra}
    cat.write_manifest(folder, sources)


def test_a_file_already_there_is_skipped(tmp_path):
    _install(str(tmp_path), "reactome")
    result = cat.plan("essential", str(tmp_path))
    assert result["skip_count"] == 1
    assert result["to_skip"][0]["key"] == "reactome"
    assert all(d["key"] != "reactome" for d in result["to_download"])


def test_replace_overrides_the_skip(tmp_path):
    _install(str(tmp_path), "reactome")
    result = cat.plan("essential", str(tmp_path), replace=True)
    assert result["skip_count"] == 0
    assert any(d["key"] == "reactome" for d in result["to_download"])


def test_a_skipped_file_is_not_counted_against_the_disk(tmp_path):
    with_skip = cat.plan("essential", str(tmp_path))
    _install(str(tmp_path), "human_genome")
    after = cat.plan("essential", str(tmp_path))
    assert after["estimated_download_gb"] < with_skip["estimated_download_gb"]


def test_a_corrupt_manifest_is_treated_as_empty(tmp_path):
    (tmp_path / cat.MANIFEST_NAME).write_text("{not json")
    assert cat.read_manifest(str(tmp_path)) == {}


# ---------------------------------------------------------------- updates
def test_a_changed_size_is_reported_as_an_update(tmp_path):
    _install(str(tmp_path), "reactome", bytes=1000, etag='"old"',
             url="https://example.invalid/reactome.txt")
    report = cat.check_updates(
        str(tmp_path),
        head=lambda url: {"etag": '"new"', "content-length": "2000"})
    assert report["update_count"] == 1
    assert any("tag changed" in c for c in report["updates"][0]["changed"])
    assert any("size changed" in c for c in report["updates"][0]["changed"])


def test_an_unchanged_file_is_not_reported_as_an_update(tmp_path):
    _install(str(tmp_path), "reactome", bytes=1000, etag='"same"',
             url="https://example.invalid/reactome.txt")
    report = cat.check_updates(
        str(tmp_path),
        head=lambda url: {"etag": '"same"', "content-length": "1000"})
    assert report["update_count"] == 0
    assert len(report["unchanged"]) == 1


def test_a_server_that_says_nothing_is_unknown_not_unchanged(tmp_path):
    _install(str(tmp_path), "reactome", url="https://example.invalid/x")
    report = cat.check_updates(str(tmp_path), head=lambda url: {})
    assert report["unknown"]
    assert report["update_count"] == 0


def test_a_server_that_cannot_be_reached_is_unknown(tmp_path):
    def broken(url):
        raise OSError("no route to host")

    _install(str(tmp_path), "reactome", url="https://example.invalid/x")
    report = cat.check_updates(str(tmp_path), head=broken)
    assert "could not ask" in report["unknown"][0]["reason"]


def test_an_empty_folder_says_nothing_is_installed(tmp_path):
    report = cat.check_updates(str(tmp_path))
    assert report["installed"] == 0
    assert "Nothing is installed" in report["note"]


def test_updates_warn_that_replacing_a_reference_changes_results(tmp_path):
    _install(str(tmp_path), "reactome", url="https://example.invalid/x")
    report = cat.check_updates(str(tmp_path), head=lambda url: {})
    assert any("changes results" in l for l in report["limitations"])


# ------------------------------------------------------------ rate limit
def test_the_rate_limit_without_a_key_is_three_a_second():
    note = cat.rate_limit_note(False)
    assert note["requests_per_second"] == 3
    assert "free API key" in note["how_to_raise_it"]


def test_the_rate_limit_with_a_key_is_ten_and_offers_no_advice():
    note = cat.rate_limit_note(True)
    assert note["requests_per_second"] == 10
    assert note["how_to_raise_it"] == ""


def test_the_manifest_survives_a_round_trip(tmp_path):
    cat.write_manifest(str(tmp_path), {"a": {"bytes": 1}})
    assert cat.read_manifest(str(tmp_path)) == {"a": {"bytes": 1}}


# ------------------------------------------------- bulk archives are opt-in
def test_no_profile_contains_a_bulk_archive():
    """1,437 GB of PDB to open fifty structures is not a default."""
    for profile in cat.PROFILE_ORDER:
        assert all(s.tier != "bulk" for s in cat.sources_for(profile)), profile


def test_the_complete_profile_is_no_longer_a_terabyte():
    assert cat.profile_summary("complete")["size_total_gb"] < 100


def test_every_bulk_archive_names_what_to_use_instead():
    report = cat.bulk_archives()
    assert report["count"] >= 4
    for archive in report["archives"]:
        assert archive["use_instead"], archive["name"]


def test_the_pdb_alternative_is_the_per_entry_route():
    report = cat.bulk_archives()
    pdb = [a for a in report["archives"] if "PDB Core" in a["name"]][0]
    assert "per-entry" in pdb["use_instead"].lower()
    assert cat.CATALOGUE["pdb_entry"].tier == "cache"


def test_the_bulk_total_is_called_a_floor_because_one_size_is_unknown():
    report = cat.bulk_archives()
    assert any("floor" in l for l in report["limitations"])


# --------------------------------------------------------- cache ceiling
def _fill_cache(folder, count=5, size=300_000):
    import time
    root = os.path.join(str(folder), cat.CACHE_FOLDER)
    os.makedirs(root, exist_ok=True)
    for i in range(count):
        with open(os.path.join(root, f"entry{i}.cif"), "wb") as handle:
            handle.write(b"x" * size)
        time.sleep(0.01)
    return root


def test_a_cache_under_its_ceiling_evicts_nothing(tmp_path):
    _fill_cache(tmp_path, count=2)
    status = cat.cache_status(str(tmp_path), budget_gb=1.0)
    assert status["within_budget"] is True
    assert status["would_evict"] == 0


def test_an_oversized_cache_names_what_would_go(tmp_path):
    _fill_cache(tmp_path, count=5)
    status = cat.cache_status(str(tmp_path), budget_gb=0.001)
    assert status["within_budget"] is False
    assert 0 < status["would_evict"] < 5


def test_a_dry_run_deletes_nothing(tmp_path):
    root = _fill_cache(tmp_path, count=5)
    before = set(os.listdir(root))
    result = cat.prune_cache(str(tmp_path), budget_gb=0.001, dry_run=True)
    assert result["removed"] > 0
    assert set(os.listdir(root)) == before


def test_pruning_brings_the_cache_back_under_the_ceiling(tmp_path):
    root = _fill_cache(tmp_path, count=5)
    cat.prune_cache(str(tmp_path), budget_gb=0.001, dry_run=False)
    assert cat.cache_status(str(tmp_path), budget_gb=0.001)["within_budget"]
    assert len(os.listdir(root)) < 5


def test_the_oldest_used_file_goes_first(tmp_path):
    root = _fill_cache(tmp_path, count=4)
    oldest = sorted(os.listdir(root))[0]
    cat.prune_cache(str(tmp_path), budget_gb=0.0005, dry_run=False)
    assert oldest not in os.listdir(root)


def test_eviction_costs_a_download_not_data():
    status = cat.cache_status(".", budget_gb=1.0)
    assert any("fetched again" in l for l in status["limitations"])


def test_a_missing_cache_folder_is_simply_empty(tmp_path):
    status = cat.cache_status(str(tmp_path / "nothing-here"))
    assert status["files"] == 0
    assert status["within_budget"] is True


# ------------------------------------------------------- the AI model list
def test_the_ai_models_mentioned_are_actually_listed():
    """'Large AI models' was a phrase with four entries behind it."""
    models = [s for s in cat.CATALOGUE.values() if s.category == "AI models"]
    assert len(models) >= 10
    names = " ".join(s.name for s in models)
    for expected in ("ESMFold", "AlphaFold", "ProteinMPNN", "RFdiffusion",
                     "scGPT", "Geneformer", "Boltz", "Chai"):
        assert expected in names, expected


def test_a_model_with_no_published_size_says_unknown():
    row = cat.CATALOGUE["esm2_15b"].as_row()
    assert row["size_is"] == "unknown"
    assert row["size_gb"] is None


def test_model_weights_say_there_is_no_online_alternative():
    report = cat.bulk_archives()
    weights = [a for a in report["archives"] if a["category"] == "AI models"]
    assert weights
    for entry in weights:
        assert "no online alternative" in entry["use_instead"]


def test_every_model_carries_a_licence():
    for source in cat.CATALOGUE.values():
        if source.category == "AI models":
            assert source.licence, source.key


def test_the_models_are_outside_every_profile():
    for profile in cat.PROFILE_ORDER:
        assert all(s.category != "AI models" or s.tier != "bulk"
                   for s in cat.sources_for(profile))


def test_rfdiffusion_says_it_needs_proteinmpnn_with_it():
    assert "ProteinMPNN" in cat.CATALOGUE["rfdiffusion"].note


def test_alphafold_parameters_warn_that_the_databases_are_the_real_cost():
    note = cat.CATALOGUE["alphafold2_params"].note
    assert "terabytes" in note
    assert "AlphaFold DB" in note
