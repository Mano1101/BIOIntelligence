"""Tests for the catalogue front door and its hand-off to the working pages.

The thing being guarded here is the join between a catalogue of 394 described
methods and an application that implements 34 pages. Two ways that join can
lie:

* offering to open a page that does not exist, or opening the wrong one;
* leaving a method looking implemented when nothing implements it.

Both are checked. The page names are checked against ``shell.NAV_ITEMS``
rather than against a list written here, so a page renamed in the shell fails
these tests instead of producing a dead button in the interface.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from biointel import catalogue_pages as pages
from biointel.shell import NAV_ITEMS, PAGE_INDEX

CATALOGUE = (Path(__file__).resolve().parents[1] / "biointel" / "data" /
             "catalogue" / "catalogue.json")


@pytest.fixture(scope="module")
def catalogue():
    return json.loads(CATALOGUE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def methods(catalogue):
    return [m for c in catalogue["categories"] for s in c["subs"]
            for m in s["methods"]]


@pytest.fixture(scope="module")
def subcategories(catalogue):
    return [s["name"] for c in catalogue["categories"] for s in c["subs"]]


# -- the catalogue ships and is whole --------------------------------------

def test_the_catalogue_is_installed():
    assert CATALOGUE.exists(), f"no catalogue at {CATALOGUE}"


def test_the_catalogue_holds_what_was_reconciled(catalogue, methods):
    assert len(catalogue["categories"]) == 12
    assert len({(c["name"], s["name"]) for c in catalogue["categories"]
                for s in c["subs"]}) == 65
    assert len(methods) == 394


def test_every_method_has_an_id_and_a_name(methods):
    for method in methods:
        assert method["id"], method
        assert method["name"], method


def test_method_ids_are_unique(methods):
    seen = [m["id"] for m in methods]
    assert len(seen) == len(set(seen))


def test_the_v7_methods_kept_their_canonical_ids(methods):
    """298 came from the workbook with an ID of their own; 96 are new."""
    canonical = [m for m in methods if "-NEW-" not in m["id"]]
    assert len(canonical) == 298
    assert len(methods) - len(canonical) == 96


def test_every_method_has_a_picture(methods):
    assert all(m["image"] for m in methods)


def test_no_picture_is_called_a_photograph(methods):
    """They are illustrations and example plots. Saying otherwise is the
    failure this project names first."""
    for method in methods:
        assert "photo" not in method["image_label"].lower(), method["id"]
        assert method["image_label"]


# -- the page mapping ------------------------------------------------------

def test_every_mapped_page_exists_in_the_shell():
    missing = sorted({p for p in pages.PAGE_FOR_SUBCATEGORY.values()
                      if p not in NAV_ITEMS})
    assert missing == [], (
        f"these subcategories point at pages the shell does not have: "
        f"{missing}")


def test_every_mapped_page_has_an_index():
    for page in set(pages.PAGE_FOR_SUBCATEGORY.values()):
        assert page in PAGE_INDEX


def test_every_subcategory_is_either_mapped_or_explained(subcategories):
    """A subcategory with no page must say why, not say nothing."""
    report = pages.report(subcategories)
    assert report["no_page_unexplained"] == 0, report["unexplained"]


def test_a_method_without_a_page_carries_its_reason(methods):
    for method in methods:
        if not method["page"]:
            assert method["no_page_reason"], method["id"]


def test_a_method_with_a_page_names_a_real_one(methods):
    for method in methods:
        if method["page"]:
            assert method["page"] in NAV_ITEMS, method["id"]


def test_the_split_between_implemented_and_not_is_what_was_measured(methods):
    with_page = [m for m in methods if m["page"]]
    assert len(with_page) == 340
    assert len(methods) - len(with_page) == 54


def test_reason_for_an_unknown_subcategory_is_still_a_reason():
    assert pages.reason_for("9.9 Something Nobody Wrote")


# -- the catalogue window --------------------------------------------------

def test_the_window_loads_the_catalogue(qapp):
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    assert window.catalogue.error == ""
    assert window.catalogue.counts == {"categories": 12, "subcategories": 65,
                                       "methods": 394}


def test_the_sidebar_lists_overview_plus_every_category(qapp):
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    assert len(window.sidebar.items) == 13
    assert window.sidebar.items[0].text == "Overview"


def test_opening_a_category_shows_it(qapp):
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    window.open_category(6)
    assert window.stack.currentWidget() is window.category_page
    window.show_overview()
    assert window.stack.currentWidget() is window.overview


def test_opening_a_method_shows_its_workspace(qapp):
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    window.open_category(6)
    first = window.catalogue.category(6)["subs"][0]["methods"][0]
    window.open_method(first)
    assert window.stack.currentWidget() is window.workspace
    assert window.workspace.method["id"] == first["id"]


def test_every_workspace_tab_renders_for_a_method_with_a_page(qapp):
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    window.open_category(6)
    method = window.catalogue.category(6)["subs"][0]["methods"][0]
    window.open_method(method)
    for index in range(len(window.workspace.TABS)):
        window.workspace._switch(index)
        assert window.workspace.body is not None


def test_a_method_with_no_page_renders_too(qapp):
    """The tab that says nothing is implemented must itself render."""
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    for index in range(12):
        category = window.catalogue.category(index)
        for sub in category["subs"]:
            for method in sub["methods"]:
                if not method["page"]:
                    window.open_category(index)
                    window.open_method(method)
                    for tab in range(len(window.workspace.TABS)):
                        window.workspace._switch(tab)
                        assert window.workspace.body is not None
                    return
    pytest.skip("every method in this catalogue has a page")


# -- the hand-off ----------------------------------------------------------

@pytest.mark.slow
def test_opening_a_method_opens_the_right_page(qapp):
    """The join itself: catalogue -> the shell, on the page that serves it.

    Builds the whole shell (34 panels, about 15 seconds), which is why this
    is marked slow and why it checks one page rather than all thirty.
    """
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    window.open_category(6)
    method = next(m for s in window.catalogue.category(6)["subs"]
                  for m in s["methods"] if m["page"])
    window.open_method(method)
    window.open_application_page(method["page"], method)
    shell = getattr(window, "_shell", None)
    assert shell is not None, "the shell did not open"
    assert NAV_ITEMS[shell.pages.currentIndex()] == method["page"]


def test_a_page_the_shell_does_not_have_is_reported_not_opened(qapp,
                                                               monkeypatch):
    """A wrong page name must not open the shell on whatever page it likes."""
    from biointel import catalogue_ui
    said = []
    monkeypatch.setattr(catalogue_ui.MainWindow, "_say",
                        staticmethod(said.append))
    window = catalogue_ui.MainWindow()
    window.open_application_page("No Such Page", {"id": "x"})
    assert said and "No Such Page" in said[0]
    assert getattr(window, "_shell", None) is None


# -- the header and sidebar rework ---------------------------------------

def test_the_dashboard_header_is_full_height_and_the_method_header_is_not(qapp):
    from biointel.catalogue_ui import MainWindow, Header
    window = MainWindow()
    window.show_overview()
    assert window.header.height() == Header.FULL
    first = window.catalogue.categories[0]["subs"][0]["methods"][0]
    window.open_category(0)
    assert window.header.height() == Header.COMPACT
    window.open_method(first)
    assert window.header.height() == Header.COMPACT
    window.show_overview()
    assert window.header.height() == Header.FULL


def test_system_online_is_a_sidebar_button_not_a_header_pill(qapp):
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    assert window.sidebar.status is not None
    assert "SYSTEM ONLINE" in window.sidebar.status.text
    # Nothing beside it: no notification bell, no gear, no user chip, no
    # Active Project box and no "all systems nominal" line.
    names = {type(child).__name__ for child in window.header.findChildren(object)}
    assert "HeaderIconButton" not in names
    assert "PillButton" not in names
    kinds = {type(c).__name__ for c in window.sidebar.findChildren(object)}
    assert "ActiveProject" not in kinds
    assert "StatusLine" not in kinds


def test_the_window_shows_one_version_and_it_comes_from_version_py(qapp):
    from biointel.catalogue_ui import MainWindow
    from biointel.version import APP_VERSION
    window = MainWindow()
    assert window.windowTitle() == f"BIOINTELLIGENCE {APP_VERSION}"
    assert APP_VERSION == "1.0.0"


def test_the_skills_tab_names_the_biomni_tools_it_found(qapp):
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    docking = None
    for category in window.catalogue.categories:
        for sub in category["subs"]:
            for method in sub["methods"]:
                if "docking" in method["name"].lower():
                    docking = (category, sub, method)
                    break
    assert docking, "the catalogue has no docking method to test with"
    category, sub, method = docking
    window.workspace.show_method(method, [category["name"], sub["name"]])
    window.workspace._switch(6)
    text = " ".join(str(t) + " " + str(v)
                    for t, v, _ in window.workspace._fields())
    assert "Biomni" in text
    # It must never read as something this window can run.
    assert "runs on your Phylo account" in text or "not run here" in text


# -- collecting reference data by stage ----------------------------------

def test_the_packages_centre_offers_the_twelve_stages(qapp):
    from biointel.mod_packages import PackagesPanel
    panel = PackagesPanel()
    from biointel import core_stage_resources as stages
    assert list(panel.stage_boxes) == list(stages.stages())
    # Nothing ticked: nothing to collect, and the button says so.
    assert panel.chosen_stages() == []
    assert panel.stage_go.isEnabled() is False


def test_ticking_a_stage_plans_only_that_stage_s_data(qapp):
    from biointel.mod_packages import PackagesPanel
    panel = PackagesPanel()
    panel.stage_boxes["06 Microscopy & Image Intelligence"].setChecked(True)
    plan = panel.stage_plan()
    keys = {s.key for s in plan["downloadable"]}
    assert "cellpose_models" in keys
    assert "human_genome" not in keys        # a different stage's data
    assert panel.stage_go.isEnabled() is True
    assert "GB" in panel.stage_plan_label.text()


def test_a_stage_with_nothing_mapped_disables_the_button_and_explains(qapp):
    from biointel.mod_packages import PackagesPanel
    panel = PackagesPanel()
    panel.stage_boxes["11 Workflow & Reproducibility Center"].setChecked(True)
    assert panel.stage_go.isEnabled() is False
    assert "No reference dataset is mapped" in panel.stage_plan_label.text()


def test_a_stage_collection_is_not_recorded_as_a_whole_profile(qapp):
    # Writing a slice down as the profile would tell the next run that files
    # it never fetched are already on disk.
    from biointel.mod_packages import DownloadWorker
    worker = DownloadWorker("research", "/tmp", only=["cellpose_models"])
    assert worker.only == ["cellpose_models"]
    whole = DownloadWorker("research", "/tmp")
    assert whole.only is None
