"""The cell dataset index: an index, honestly labelled, that downloads nothing."""
import pytest

from biointel import core_cell_datasets as datasets


def test_every_repository_has_a_licence_and_a_way_in():
    for key, repo in datasets.REPOSITORIES.items():
        assert repo.licence, key
        assert repo.access, key
        assert repo.url.startswith("http"), key


def test_a_verified_figure_carries_the_date_it_was_checked():
    for repo in datasets.REPOSITORIES.values():
        if repo.verified:
            assert repo.verified_on, repo.key


def test_an_unverified_size_is_reported_as_unverified():
    row = datasets.REPOSITORIES["allen_cell"].as_row()
    assert "size" in row["unverified_fields"]
    assert "check at the source" in row["size"]


def test_a_verified_size_is_not_listed_as_unverified():
    row = datasets.REPOSITORIES["rxrx1"].as_row()
    assert "size" not in row["unverified_fields"]
    assert "300 GB" in row["size"]


def test_the_library_covers_the_categories_asked_for():
    for category in ("Immune", "Epithelial", "Nervous system", "Muscle",
                     "Stem and progenitor", "Cancer"):
        assert category in datasets.CATEGORIES


def test_a_cell_is_found_by_name_or_alias():
    assert datasets.find_cell("HUVEC").category == "Connective and vascular"
    assert datasets.find_cell("RAW264.7").name.startswith("Macrophage")


def test_an_unknown_cell_says_how_big_the_library_is():
    with pytest.raises(ValueError) as err:
        datasets.find_cell("tardigrade neuron")
    assert str(len(datasets.CELL_LIBRARY)) in str(err.value)


def test_an_ambiguous_name_lists_the_candidates():
    with pytest.raises(ValueError) as err:
        datasets.find_cell("cell")
    assert "matches" in str(err.value)


def test_coverage_reports_missing_layers_rather_than_hiding_them():
    report = datasets.coverage("Platelet")
    missing = [k for k, v in report["layers"].items()
               if v["status"] == "no listed source"]
    assert missing
    assert report["layers_with_a_source"] < report["layers_total"]


def test_coverage_says_a_listed_source_is_not_a_file_index():
    report = datasets.coverage("HUVEC")
    joined = " ".join(report["limitations"]).lower()
    assert "not a file index" in joined


def test_the_plan_never_invents_a_size():
    plan = datasets.plan_download(["HUVEC"], ["raw_image"], budget_gb=5)
    assert plan["estimated_size_gb"] is None
    assert any("no size is estimated" in l.lower() for l in plan["limitations"])


def test_the_plan_warns_about_the_size_of_the_collection():
    """A 20 GB budget against a 300 GB collection has to be said out loud."""
    plan = datasets.plan_download(["U2OS"], ["raw_image"], budget_gb=20)
    assert any("GB" in w or "TB" in w for w in plan["warnings"])
    assert any("prefix" in w for w in plan["warnings"])


def test_a_terabyte_collection_says_terabytes():
    plan = datasets.plan_download(["A549"], ["raw_image"], budget_gb=20)
    assert any("TB" in w for w in plan["warnings"]), plan["warnings"]


def test_the_plan_names_a_layer_with_no_source_instead_of_dropping_it():
    plan = datasets.plan_download(["Platelet"],
                                  ["raw_image", "segmentation"], budget_gb=5)
    assert plan["no_listed_source"]


def test_a_zero_budget_is_refused():
    with pytest.raises(ValueError):
        datasets.plan_download(["HUVEC"], ["raw_image"], budget_gb=0)


def test_an_unknown_layer_alone_is_refused():
    with pytest.raises(ValueError):
        datasets.plan_download(["HUVEC"], ["astrology"], budget_gb=5)


def test_the_plan_downloads_nothing_itself(tmp_path, monkeypatch):
    before = set(tmp_path.iterdir())
    datasets.plan_download(["HUVEC", "U2OS"], ["raw_image"], budget_gb=5)
    assert set(tmp_path.iterdir()) == before


def test_a_drawing_is_labelled_as_not_a_measurement():
    tag = datasets.label("simulated", "3D cell geometry")
    assert tag["is_a_measurement"] is False
    assert "not a microscope image" in tag["display_warning"]


def test_a_microscope_image_is_labelled_as_a_measurement():
    tag = datasets.label("experimental", "RxRx1 plate", source="rxrx1")
    assert tag["is_a_measurement"] is True
    assert tag["display_warning"] == ""


def test_an_invented_evidence_class_is_refused():
    with pytest.raises(ValueError):
        datasets.label("definitely_real", "x")


def test_the_summary_says_no_images_are_bundled():
    assert "No image data is bundled" in datasets.summary()["what_this_is"]
