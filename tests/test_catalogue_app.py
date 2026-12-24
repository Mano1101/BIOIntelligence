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
    """340 and 54 until the Home page was retired.

    Home was the previous interface's front page and the application already
    opened on Overview, so it was a second front page for the same thing. The
    seven methods of "1.1 Dashboard & Workspace" pointed at it and now carry a
    written reason instead. What they asked for -- project archive, restore
    and export bundles -- is genuinely not implemented anywhere, so counting
    them as served was the catalogue overstating itself by seven.
    """
    with_page = [m for m in methods if m["page"]]
    assert len(with_page) == 333
    assert len(methods) - len(with_page) == 61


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


def test_opening_a_method_with_no_page_shows_its_record(qapp):
    """A method with nothing to run is the only one that lands here now."""
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    for index in range(12):
        for sub in window.catalogue.category(index)["subs"]:
            for method in sub["methods"]:
                if not method["page"]:
                    window.open_category(index)
                    window.open_method(method)
                    assert window.stack.currentWidget() is window.workspace
                    assert window.workspace.method["id"] == method["id"]
                    return
    pytest.skip("every method in this catalogue has a page")


def test_opening_a_method_goes_straight_to_the_page_that_runs_it(qapp):
    """Choosing a method is choosing to run it.

    It used to open the catalogue record -- seven tabs of specification --
    with the page that does the work behind a further button. 340 of the
    394 methods name a page, and for those the record was never what was
    being asked for.
    """
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    window.open_category(6)
    method = next(m for s in window.catalogue.category(6)["subs"]
                  for m in s["methods"] if m["page"])
    window.open_method(method)
    assert window.stack.currentWidget() is not window.workspace
    assert window._page_open == method["page"]


def test_a_working_page_opens_in_this_window_and_not_a_second_one(qapp):
    """The fault this replaced: a whole second application appeared.

    The shell is still built -- every panel calls back into it -- but it is
    never shown, and its pages are moved into this window's stack.
    """
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    window.open_category(6)
    method = next(m for s in window.catalogue.category(6)["subs"]
                  for m in s["methods"] if m["page"])
    window.open_method(method)
    assert window._shell.isVisible() is False, "a second window was shown"
    assert window.stack.currentWidget() in window._page_frames
    # The band stays, compact: hiding it took the logo off every screen
    # where work actually happens.
    from biointel.catalogue_ui import Header
    assert window.header.isHidden() is False
    assert window.header.height() == Header.COMPACT


def test_back_from_a_working_page_returns_to_the_methods(qapp):
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    window.open_category(6)
    method = next(m for s in window.catalogue.category(6)["subs"]
                  for m in s["methods"] if m["page"])
    window.open_method(method)
    window.back_from_page()
    assert window.stack.currentWidget() is window.category_page
    assert window.header.isHidden() is False


def test_every_record_tab_renders(qapp):
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    window.open_category(6)
    method = window.catalogue.category(6)["subs"][0]["methods"][0]
    window.workspace.show_method(method, ["Category", "Subcategory"])
    assert len(window.workspace.TABS) == 3, (
        "seven tabs of specification was the thing that was too much")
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
def test_the_page_shown_is_the_one_the_method_names(qapp):
    """The join itself: the method's page, drawn in this window.

    Builds the whole shell (34 panels, about 15 seconds), which is why this
    is marked slow and why it checks one page rather than all thirty.
    """
    from biointel.catalogue_ui import MainWindow
    from biointel.shell import PAGE_INDEX
    window = MainWindow()
    window.open_category(6)
    method = next(m for s in window.catalogue.category(6)["subs"]
                  for m in s["methods"] if m["page"])
    window.open_method(method)
    shown = window.stack.currentWidget()
    assert window._page_frames[shown] == method["page"]
    assert shown is window._shell.module_frames[PAGE_INDEX[method["page"]]]


def test_a_page_the_shell_does_not_have_is_reported_not_opened(qapp,
                                                               monkeypatch):
    """A wrong page name must say so, not draw whatever page it likes."""
    from biointel import catalogue_ui
    said = []
    monkeypatch.setattr(catalogue_ui.MainWindow, "_say",
                        staticmethod(said.append))
    window = catalogue_ui.MainWindow()
    before = window.stack.currentWidget()
    window.open_application_page("No Such Page", {"id": "x"})
    assert said and "No Such Page" in said[0]
    assert window.stack.currentWidget() is before, "it moved anyway"
    assert window._page_open is None
    # The shell gets built looking the name up, but is never shown.
    assert window._shell.isVisible() is False


# -- the header and sidebar rework ---------------------------------------

def test_the_dashboard_header_is_full_height_and_shrinks_then_goes(qapp):
    from biointel.catalogue_ui import MainWindow, Header
    window = MainWindow()
    window.show_overview()
    assert window.header.height() == Header.FULL
    window.open_category(0)
    assert window.header.height() == Header.COMPACT
    # A method with no page keeps the compact bar. Not every category has
    # one, so take the first that does rather than assuming category 0.
    found = next(((index, m)
                  for index, c in enumerate(window.catalogue.categories)
                  for s in c["subs"] for m in s["methods"] if not m["page"]),
                 None)
    if found is not None:
        index, record = found
        window.open_category(index)
        window.open_method(record)
        assert window.header.height() == Header.COMPACT
    window.open_category(0)
    # ...and so does a working page, which needs the height but not the
    # artwork, and needs the logo.
    page = next(m for s in window.catalogue.categories[0]["subs"]
                for m in s["methods"] if m["page"])
    window.open_method(page)
    assert window.header.isHidden() is False
    assert window.header.height() == Header.COMPACT
    window.show_overview()
    assert window.header.isHidden() is False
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


# -- one technique, one view ---------------------------------------------

def test_the_brand_band_is_on_every_screen(qapp):
    """Hiding it on working pages took the logo off most of the application."""
    from biointel.catalogue_ui import MainWindow, Header
    window = MainWindow()
    window.open_category(6)
    method = next(m for s in window.catalogue.category(6)["subs"]
                  for m in s["methods"] if m["page"])
    window.open_method(method)
    assert window.header.isHidden() is False
    assert window.header.height() == Header.COMPACT


def test_the_reference_data_is_one_click_from_a_working_page(qapp):
    """"Where do I get the 21 GB" is asked while looking at a method."""
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    assert window.header.data_button is not None
    window.show_reference_data()
    assert window._page_open == "Packages"


def test_choosing_a_method_narrows_the_page_to_one_tool(qapp):
    """The reported fault: choosing ELISA showed qPCR beside it."""
    from PySide6.QtWidgets import QTabWidget
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    found = None
    for index, category in enumerate(window.catalogue.categories):
        for sub in category["subs"]:
            for method in sub["methods"]:
                if method["name"] == "Enzyme kinetics":
                    found = (index, method)
    assert found, "the catalogue no longer has Enzyme kinetics"
    window.open_category(found[0])
    window.open_method(found[1])
    frame = window.stack.currentWidget()
    tabs = frame.findChildren(QTabWidget)[0]
    assert tabs.tabText(tabs.currentIndex()) == "Enzyme kinetics"
    assert tabs.tabBar().isHidden() is True, "the other tools are still on screen"
    assert window.show_all_button.isHidden() is False
    assert "Enzyme kinetics" in window.page_status.text()


def test_the_other_tools_can_be_put_back(qapp):
    """Narrowing must never be a trap."""
    from PySide6.QtWidgets import QTabWidget
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    found = next((index, m) for index, c in enumerate(window.catalogue.categories)
                 for s in c["subs"] for m in s["methods"]
                 if m["name"] == "Enzyme kinetics")
    window.open_category(found[0])
    window.open_method(found[1])
    window.show_all_tools()
    tabs = window.stack.currentWidget().findChildren(QTabWidget)[0]
    assert tabs.tabBar().isHidden() is False


def test_a_method_it_cannot_place_leaves_the_page_whole(qapp):
    """203 of them, and the footer has to say so rather than guess."""
    from PySide6.QtWidgets import QTabWidget
    from biointel import core_method_focus as focus
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    for index, category in enumerate(window.catalogue.categories):
        for sub in category["subs"]:
            for method in sub["methods"]:
                if not method["page"]:
                    continue
                window.open_category(index)
                window.open_method(method)
                frame = window.stack.currentWidget()
                tabs = frame.findChildren(QTabWidget)
                if not tabs or tabs[0].count() < 2:
                    continue
                names = [tabs[0].tabText(i) for i in range(tabs[0].count())]
                if focus.focus_for(method, names)[0] is None:
                    assert tabs[0].tabBar().isHidden() is False
                    assert "not recorded" in window.page_status.text()
                    return
    pytest.skip("every method could be placed")


def test_the_band_shows_the_real_logo(qapp):
    """The application has a logo; the band drew a coded DNA glyph instead.

    biointel/assets/logo.png has been in the package the whole time and
    appeared nowhere in the application.
    """
    from pathlib import Path
    from biointel.catalogue_ui import brand_logo, pix
    import biointel
    found = Path(biointel.__file__).resolve().parent / "assets" / "logo.png"
    assert found.is_file(), "the logo file is not shipped"
    assert not brand_logo().isNull()
    assert brand_logo().size() != pix("logo").size(), \
        "the band is still drawing the built-in mark"


def test_the_window_icon_is_the_logo_not_a_drawing(qapp):
    from biointel.catalogue_ui import app_icon
    sizes = {s.width() for s in app_icon().availableSizes()}
    assert {16, 32, 48, 256} <= sizes, sizes


def test_the_logo_is_the_same_size_after_visiting_a_page(qapp):
    """Going to a method and back used to leave it in a box 22px too wide."""
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    original = window.header._logo.size()
    window.header.set_compact(True)
    window.header.set_compact(False)
    assert window.header._logo.size() == original


def test_a_method_cannot_open_the_old_interface(qapp):
    """Seven methods pointed at the previous application's dashboard.

    Choosing one put the whole old interface -- its module grid, its own
    breadcrumb, its "Open <module>" panel -- back on screen.
    """
    from biointel.catalogue_ui import MainWindow
    window = MainWindow()
    blocked = next(((index, m)
                    for index, c in enumerate(window.catalogue.categories)
                    for s in c["subs"] for m in s["methods"]
                    if m.get("page") in MainWindow.NOT_A_DESTINATION), None)
    if blocked is None:
        pytest.skip("no method points at the old interface any more")
    index, method = blocked
    window.open_category(index)
    window.open_method(method)
    assert window.stack.currentWidget() is window.workspace
    assert window._page_open is None
    assert "not part of this application" in window.page_status.text()


def test_a_long_method_name_is_shortened_at_a_word(qapp):
    """Qt clips wrapped text, so a name was cut mid-word with no sign of it."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QFont
    from biointel.catalogue_ui import fit_in_box, font
    typeface = font(14, QFont.Bold)
    box = QRectF(0, 0, 182, 44)
    long_name = "De novo binder / scaffold generation (RFdiffusion-style)"
    shortened = fit_in_box(long_name, typeface, box)
    assert shortened != long_name
    assert shortened.endswith("\u2026")
    assert not shortened.rstrip("\u2026").endswith("-")
    assert fit_in_box("BLAST search", typeface, box) == "BLAST search"
