"""The theme and the page files have to be editable, and safe to get wrong.

Two properties matter more than any single feature here. An edit must land on
the widget it was made for and on no other, and a bad file must change how the
application looks without changing whether it starts.
"""
import re
from pathlib import Path

import pytest

from biointel import core_theme_files, ui_blueprint

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------- theme files

def test_every_stylesheet_ships_as_a_file():
    for name in core_theme_files.SHEETS:
        path = core_theme_files.sheet_path(name)
        assert path.is_file(), f"{name}.qss is missing"
        assert path.read_text(encoding="utf-8").strip()


def test_a_shipped_stylesheet_is_read_from_its_file():
    text, source = core_theme_files.load_sheet("dark", "FALLBACK")
    assert source == "file"
    assert text != "FALLBACK"
    assert "QPushButton" in text or "QWidget" in text


def test_a_missing_file_falls_back_instead_of_failing(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_THEME_DIR", str(tmp_path))
    text, source = core_theme_files.load_sheet("dark", "FALLBACK")
    assert source == "built in"
    assert text == "FALLBACK"


def test_an_empty_file_falls_back_too(monkeypatch, tmp_path):
    (tmp_path / "dark.qss").write_text("   \n", encoding="utf-8")
    monkeypatch.setenv("BIOINTELLIGENCE_THEME_DIR", str(tmp_path))
    assert core_theme_files.load_sheet("dark", "FALLBACK")[1] == "built in"


def test_the_theme_folder_can_be_moved_out_of_the_installation(monkeypatch, tmp_path):
    (tmp_path / "light.qss").write_text("QWidget { color: red; }", encoding="utf-8")
    monkeypatch.setenv("BIOINTELLIGENCE_THEME_DIR", str(tmp_path))
    text, source = core_theme_files.load_sheet("light", "FALLBACK")
    assert source == "file" and "red" in text


def test_an_unknown_stylesheet_name_is_refused():
    with pytest.raises(KeyError):
        core_theme_files.load_sheet("neon", "")


def test_a_broken_theme_cannot_stop_the_application(qapp, monkeypatch, tmp_path):
    """Qt ignores rules it cannot parse; what matters is that nothing raises."""
    (tmp_path / "dark.qss").write_text("QPushButton { this is not css",
                                       encoding="utf-8")
    monkeypatch.setenv("BIOINTELLIGENCE_THEME_DIR", str(tmp_path))
    from biointel import widgets
    widgets.apply_theme(qapp, dark=True)
    widgets.apply_theme(qapp, dark=False)


# -------------------------------------------------------------- page files

@pytest.fixture
def panel(qapp):
    from biointel.mod_protein import ProteinPanel
    return ProteinPanel(None)


def test_every_page_key_is_unique(panel):
    """Object names are style classes here and repeat; keys must not."""
    keys = ui_blueprint.assign_names(panel)
    assert len(keys) == len(set(keys))
    assert any(widget.objectName() == "primary"
               for widget in keys.values() if hasattr(widget, "objectName"))


def test_keys_describe_where_a_widget_sits(panel):
    keys = ui_blueprint.assign_names(panel)
    key = next(k for k, w in keys.items() if w is panel.btn_wm_run)
    assert key.startswith("ProteinPanel")
    assert "." in key, "a key is a path, not a running number"


def test_the_same_page_twice_gives_the_same_keys(qapp):
    from biointel.mod_protein import ProteinPanel
    first = ui_blueprint.assign_names(ProteinPanel(None))
    second = ui_blueprint.assign_names(ProteinPanel(None))
    assert set(first) == set(second)


def test_naming_does_not_rename_anything_on_the_page(panel):
    """Stylesheets select on object names; the keys must not disturb them."""
    before = [(id(w), w.objectName()) for w in panel.findChildren(type(panel).__bases__[0])]
    ui_blueprint.assign_names(panel)
    after = [(id(w), w.objectName()) for w in panel.findChildren(type(panel).__bases__[0])]
    assert before == after


def test_a_page_exports_as_designer_xml(panel, tmp_path):
    import xml.etree.ElementTree as ET
    text = ui_blueprint.export_page(panel, "Protein Analysis")
    target = tmp_path / "page.ui"
    target.write_text(text, encoding="utf-8")
    root = ET.parse(target).getroot()
    assert root.tag == "ui" and root.get("version") == "4.0"
    assert root.find("widget") is not None
    assert len(list(root.iter("widget"))) > 40, "the export is not reaching the page"
    # Nested layouts carry the spacing of every row built with addLayout, so
    # the file has to hold more than the one layout the page itself owns.
    assert len(list(root.iter("layout"))) > 1
    assert any(item.find("layout") is not None for item in root.iter("item"))


def test_the_export_names_custom_widgets_so_designer_can_open_it(panel):
    text = ui_blueprint.export_page(panel, "Protein Analysis")
    assert "<customwidgets>" in text
    assert "<extends>" in text


def test_an_edit_lands_on_the_widget_it_was_made_for(qapp, tmp_path):
    """The property that makes this feature safe rather than dangerous."""
    from biointel.mod_protein import ProteinPanel
    panel = ProteinPanel(None)
    text = ui_blueprint.export_page(panel, "Protein Analysis")
    keys = ui_blueprint.assign_names(panel)
    key = next(k for k, w in keys.items() if w is panel.btn_wm_run)
    before = {k: w.text() for k, w in keys.items() if hasattr(w, "text")}

    edited = re.sub(
        r'(name="%s">.*?<property name="text">\s*<string>)[^<]*(</string>)'
        % re.escape(key), r"\1CHANGED\2", text, count=1, flags=re.S)
    assert edited != text
    target = tmp_path / "page.ui"
    target.write_text(edited, encoding="utf-8")

    fresh = ProteinPanel(None)
    report = ui_blueprint.apply_page(fresh, target, "Protein Analysis")
    assert report["applied"] and not report["unmatched_names"]
    fresh_keys = ui_blueprint.assign_names(fresh)
    changed = [k for k, w in fresh_keys.items()
               if hasattr(w, "text") and k in before and w.text() != before[k]]
    assert changed == [key]
    assert fresh.btn_wm_run.text() == "CHANGED"


def test_tab_titles_travel(qapp, tmp_path):
    from biointel.mod_protein import ProteinPanel
    panel = ProteinPanel(None)
    text = ui_blueprint.export_page(panel, "Protein Analysis")
    edited = text.replace("<string>Design provenance</string>",
                          "<string>Provenance</string>")
    assert edited != text
    target = tmp_path / "page.ui"
    target.write_text(edited, encoding="utf-8")
    fresh = ProteinPanel(None)
    ui_blueprint.apply_page(fresh, target, "Protein Analysis")
    titles = [fresh.tabs.tabText(i) for i in range(fresh.tabs.count())]
    assert "Provenance" in titles


def test_a_name_that_matches_nothing_is_reported_not_ignored(panel, tmp_path):
    target = tmp_path / "page.ui"
    target.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<ui version="4.0"><class>x</class>'
        '<widget class="QWidget" name="NoSuchWidget1">'
        '<property name="toolTip"><string>hello</string></property>'
        "</widget></ui>\n", encoding="utf-8")
    report = ui_blueprint.apply_page(panel, target, "Protein Analysis")
    assert report["applied"]
    assert report["unmatched_names"] == ["NoSuchWidget1"]
    assert report["changes"] == 0


def test_a_broken_file_leaves_the_page_alone(panel, tmp_path):
    target = tmp_path / "page.ui"
    target.write_text("this is not xml at all", encoding="utf-8")
    before = panel.btn_wm_run.text()
    report = ui_blueprint.apply_page(panel, target, "Protein Analysis")
    assert report["applied"] is False
    assert "Qt Designer XML" in report["problem"]
    assert panel.btn_wm_run.text() == before


def test_no_file_is_the_normal_case(panel, tmp_path):
    report = ui_blueprint.apply_page(panel, tmp_path / "absent.ui", "Nothing")
    assert report["applied"] is False
    assert report["problem"] == "no interface file for this page"


def test_a_property_the_widget_cannot_take_is_listed(panel, tmp_path):
    keys = ui_blueprint.assign_names(panel)
    key = next(k for k, w in keys.items() if w is panel.tabs)
    target = tmp_path / "page.ui"
    target.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<ui version="4.0"><class>x</class><widget class="QTabWidget" name="{key}">'
        "<property name=\"placeholderText\"><string>nope</string></property>"
        "</widget></ui>\n", encoding="utf-8")
    report = ui_blueprint.apply_page(panel, target, "Protein Analysis")
    assert any(entry.endswith(".placeholderText")
               for entry in report["not_applicable"])


def test_the_page_folder_can_be_moved_out_of_the_installation(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_UI_DIR", str(tmp_path))
    assert ui_blueprint.ui_directory() == tmp_path
    assert ui_blueprint.page_path("Molecular Docking").name == "molecular_docking.ui"


def test_slugs_are_file_names():
    assert ui_blueprint.slug("Alignment & Phylogeny") == "alignment_phylogeny"
    assert ui_blueprint.slug("Domains && PTMs") == "domains_ptms"
    assert ui_blueprint.slug("") == "page"


def test_every_navigation_page_ships_with_a_file():
    from biointel import shell as shell_module
    missing = [name for name in shell_module.NAV_ITEMS
               if not (ROOT / "biointel" / "ui"
                       / f"{ui_blueprint.slug(name)}.ui").is_file()]
    assert not missing, f"no interface file for: {missing}"


def test_the_shipped_files_match_the_pages_they_came_from(qapp):
    """Every key in every shipped file has to resolve, or an edit silently
    lands on nothing -- which is how this feature would rot unnoticed."""
    from biointel import shell as shell_module
    window = shell_module.Shell()
    try:
        # The pages are built when they are opened, so the reports exist
        # only for pages that have been. Ask for all of them.
        reports = [r for r in window.interface_report_all() if r.get("applied")]
        assert len(reports) == len(shell_module.NAV_ITEMS)
        stale = {r["page"]: r["unmatched_names"][:3]
                 for r in reports if r["unmatched_names"]}
        assert not stale, f"interface files out of date: {stale}"
        assert sum(r["changes"] for r in reports) > 1000
    finally:
        window.close()


def test_the_build_status_page_says_what_the_files_did(qapp):
    from biointel import shell as shell_module
    window = shell_module.Shell()
    try:
        window.status_page.refresh_interface()
        text = window.status_page.interface.text()
        assert "stylesheets read from file" in text
        assert "Page files found" in text
        assert "export_ui.py" in text
    finally:
        window.close()


def test_a_stale_file_does_not_rename_the_wrong_tabs(qapp, tmp_path):
    """Tab titles are matched by position, so a file written before a tab was
    inserted renames every tab after it.

    This is how the Molecular Docking page came to show "Staged precision"
    labelled "Interaction chemistry", with every later tab shifted by one and
    the last name duplicated -- silently, because each index was still in
    range and each title was still a valid string. A count mismatch means the
    file's titles are not this widget's titles.
    """
    from PySide6 import QtWidgets

    from biointel import ui_blueprint

    built = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(built)
    tabs = QtWidgets.QTabWidget()
    for title in ("First", "Inserted", "Second", "Third"):
        tabs.addTab(QtWidgets.QWidget(), title)
    layout.addWidget(tabs)

    # A file describing the page as it was before "Inserted" existed.
    stale = QtWidgets.QWidget()
    stale_layout = QtWidgets.QVBoxLayout(stale)
    stale_tabs = QtWidgets.QTabWidget()
    for title in ("First", "Second", "Third"):
        stale_tabs.addTab(QtWidgets.QWidget(), title)
    stale_layout.addWidget(stale_tabs)
    path = tmp_path / "stale.ui"
    path.write_text(ui_blueprint.export_page(stale, "Stale"), encoding="utf-8")

    before = [tabs.tabText(i) for i in range(tabs.count())]
    report = ui_blueprint.apply_page(built, path, title="Stale")

    assert report["applied"] is True
    assert [tabs.tabText(i) for i in range(tabs.count())] == before, \
        "a stale file must not rename tabs by position"
    assert report["stale_tabs"], "the mismatch has to be reported, not ignored"
    assert "4" in report["stale_tabs"][0] and "3" in report["stale_tabs"][0]
    assert "Re-export" in report["stale_tabs"][0]


def test_a_matching_file_still_applies_its_tab_titles(qapp, tmp_path):
    """The guard must not switch off editing tab names, which is the point."""
    from PySide6 import QtWidgets

    from biointel import ui_blueprint

    built = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(built)
    tabs = QtWidgets.QTabWidget()
    for title in ("First", "Second"):
        tabs.addTab(QtWidgets.QWidget(), title)
    layout.addWidget(tabs)

    path = tmp_path / "same.ui"
    text = ui_blueprint.export_page(built, "Same")
    path.write_text(text.replace("<string>Second</string>",
                                 "<string>Renamed</string>"), encoding="utf-8")

    report = ui_blueprint.apply_page(built, path, title="Same")
    assert report["stale_tabs"] == []
    assert tabs.tabText(1) == "Renamed"
