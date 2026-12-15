"""Tests for the owner's supplied image set and how the interface labels it.

The failure this guards against is a picture being shown as something it is
not. 115 of these images were made by an image model and 51 were drawn by code
from invented numbers; several of them look exactly like micrographs, gels and
flow plots. If the interface ever calls one of them a photograph, or shows one
beside a result without saying what it is, the application is making a claim
its own manifest denies.
"""

from __future__ import annotations

import json

import pytest

from biointel import ui_item_pictures as pics
from biointel import ui_supplied_images as supplied


# -- the manifest ----------------------------------------------------------

def test_known_kinds_are_the_two_the_manifest_uses():
    assert set(supplied.KINDS.values()) == {"illustration", "example plot"}


def test_an_unrecognised_method_is_not_guessed(tmp_path):
    """An unknown origin must stay unknown, not become an illustration."""
    path = tmp_path / "manifest.csv"
    path.write_text(
        "topic_id,name,category,file,method,description\n"
        "X-1,Thing,Omics Intelligence,a/b.png,photographed by a person,d\n",
        encoding="utf-8")
    only = supplied.read_manifest(path)[0]
    assert only.kind == "unknown"
    assert "not recorded" in only.label


def test_no_supplied_image_is_ever_a_photograph(tmp_path):
    path = tmp_path / "manifest.csv"
    path.write_text(
        "topic_id,name,category,file,method,description\n"
        "X-1,Gel,Omics Intelligence,a/b.png,AI-generated illustration,d\n",
        encoding="utf-8")
    only = supplied.read_manifest(path)[0]
    assert only.is_photograph is False
    assert "not a photograph" in only.label.lower()


def test_an_example_plot_says_the_numbers_are_invented(tmp_path):
    path = tmp_path / "manifest.csv"
    path.write_text(
        "topic_id,name,category,file,method,description\n"
        "X-1,Volcano,Omics Intelligence,a/b.png,"
        "code-drawn example plot (illustrative data),d\n", encoding="utf-8")
    only = supplied.read_manifest(path)[0]
    assert only.kind == "example plot"
    assert "invented" in only.label.lower()


def test_a_manifest_missing_columns_is_refused(tmp_path):
    path = tmp_path / "manifest.csv"
    path.write_text("topic_id,name\nX-1,Thing\n", encoding="utf-8")
    with pytest.raises(supplied.SuppliedImageError) as caught:
        supplied.read_manifest(path)
    assert "missing columns" in str(caught.value)


def test_an_absent_manifest_is_refused(tmp_path):
    with pytest.raises(supplied.SuppliedImageError):
        supplied.read_manifest(tmp_path / "nothing.csv")


# -- mapping ---------------------------------------------------------------

def _items():
    return [
        {"kind": "Subcategory", "id": "", "category": "05 Omics Intelligence",
         "name": "5.1 Bulk RNA-seq", "term": "sequencer"},
        {"kind": "Method", "id": "BI-05-5.1-004",
         "category": "05 Omics Intelligence",
         "name": "Differential expression", "term": "sequencer"},
        {"kind": "Method", "id": "BI-05-5.1-002",
         "category": "05 Omics Intelligence",
         "name": "Alignment & counting", "term": "sequencer"},
    ]


def _image(topic, name, category="Omics Intelligence", file="x/y.png"):
    return supplied.Supplied(topic_id=topic, name=name, category=category,
                             file=file, kind="illustration", description="",
                             sha256="")


def test_a_prompt_image_lands_on_the_method_of_the_same_name():
    chosen = supplied.map_to_items(
        [_image("PROMPT-043", "Differential expression")], _items())
    assert chosen == {"BI-05-5.1-004": "x/y.png"}


def test_an_override_wins_over_the_name_match():
    """PROMPT-050's name matches nothing well; the override decides."""
    image = _image("PROMPT-050", "Long-read transcriptomics")
    chosen = supplied.map_to_items([image], _items())
    assert chosen == {"BI-05-5.1-002": "x/y.png"}     # Alignment & counting


def test_an_override_naming_a_missing_item_fails_loudly():
    """A typo in an override must not quietly send a picture elsewhere."""
    image = _image("PROMPT-074", "qPCR")          # override names a 2.6 method
    with pytest.raises(supplied.SuppliedImageError) as caught:
        supplied.map_to_items([image], _items())  # which is not in this pool
    assert "not an item in the master" in str(caught.value)


def test_base_images_cover_items_by_subject():
    base = _image("BASE-001", "Sequencer")
    plan = supplied.install_plan([base], _items())
    assert plan["subject"] == 3 and plan["none"] == 0
    assert all(r["file"] == "x/y.png" for r in plan["rows"])


def test_a_specific_picture_beats_the_subject_picture():
    plan = supplied.install_plan(
        [_image("BASE-001", "Sequencer", file="base.png"),
         _image("PROMPT-043", "Differential expression", file="de.png")],
        _items())
    rows = {r["name"]: r for r in plan["rows"]}
    assert rows["Differential expression"]["file"] == "de.png"
    assert rows["Differential expression"]["source"] == "specific"
    assert rows["Alignment & counting"]["file"] == "base.png"
    assert rows["Alignment & counting"]["source"] == "subject"


def test_an_item_with_nothing_is_reported_not_filled():
    plan = supplied.install_plan([], _items())
    assert plan["none"] == 3
    assert all(r["file"] == "" for r in plan["rows"])


# -- the installed set -----------------------------------------------------

def test_every_item_has_a_picture():
    """12 categories + 53 subcategories + 326 methods, after the 289-topic
    map was merged in and its duplicates folded. Read from the unified catalogue rather than written
    here, so the count follows the registry."""
    import json
    from pathlib import Path
    unified = json.loads((Path(__file__).resolve().parents[1] / "biointel" /
                          "data" / "catalogue_unified.json").read_text(encoding="utf-8"))
    methods = unified["methods"]
    expected = (len({m["category"] for m in methods})
                + len({(m["category"], m["sub"]) for m in methods if m["sub"]})
                + len(methods))
    assert pics.covered() == expected


def test_every_indexed_picture_is_on_disk():
    assert pics.missing() == []


def test_the_installed_set_claims_no_photographs():
    assert pics.report()["photographs"] == 0
    kinds = pics.report()["by_kind"]
    assert set(kinds) <= {"illustration", "example plot", "unknown"}


def test_the_installed_counts_match_what_arrived():
    report = pics.report()
    assert report["images"] == len(pics.index()["images"])
    assert (report["by_fit"]["specific"] + report["by_fit"]["subject"]
            == report["items"])


@pytest.mark.parametrize("key", [
    "01 Research Command Center",
    "7.1 Flow Cytometry",
    "10.1 Public Repositories",           # where the map's NCBI topics now sit
])
def test_known_items_resolve_to_a_labelled_picture(key, qapp):
    found = pics.supplied_for(key)
    assert found is not None, key
    assert found.ok
    assert found.source == "supplied"
    assert found.label
    assert found.is_photograph is False
    assert found.is_evidence is False


def test_a_picture_never_calls_itself_evidence(qapp):
    for key in list(pics.index()["items"])[:40]:
        found = pics.supplied_for(key)
        if found is None:
            continue
        assert found.is_evidence is False
        assert "result" not in found.label.lower()
        assert "photo" not in found.label.lower() or "not a photo" in found.label.lower()


def test_an_index_naming_a_picture_with_no_record_shows_nothing(monkeypatch, qapp):
    """A broken install shows no picture rather than an unlabelled one."""
    broken = {"images": {}, "items": {"K": {"image": "ghost.jpg",
                                            "source": "subject"}}}
    monkeypatch.setattr(pics, "index", lambda: broken)
    assert pics.supplied_for("K") is None


def test_an_unreadable_index_is_an_error_not_an_empty_set(tmp_path, monkeypatch):
    bad = tmp_path / "index.json"
    bad.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(pics, "INDEX", bad)
    pics.index.cache_clear()
    try:
        with pytest.raises(pics.PictureError) as caught:
            pics.index()
        assert "provenance" in str(caught.value)
    finally:
        pics.index.cache_clear()


def test_the_index_records_a_kind_for_every_picture():
    for name, meta in pics.index()["images"].items():
        assert meta.get("kind") in ("illustration", "example plot", "unknown"), name
        assert meta.get("label"), name
