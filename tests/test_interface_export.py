"""What tools/export_ui.py must not do.

Three real defects, each of which shipped at least once:

1. Pages are built on demand, so the page stack holds a placeholder for every
   page nobody has opened. Asking the stack by position returned a
   placeholder, which is not None, so the "has this been built" guard passed
   and the placeholder's own empty blueprint overwrote a real interface file
   with a bare QWidget -- 4,673 lines deleted from research_hub.ui.
2. Exporting a page that had already had its .ui file applied read the file's
   own text back out of the page and wrote it into the same file, so anything
   stale in it survived every re-export.
3. Text a page works out when it runs -- a data folder, an edition -- was
   frozen into the shipped file. Research Hub told every user their data was
   on /tmp/bio_data_research, which was true of the container that built it.
"""
from pathlib import Path

import pytest

from biointel import ui_blueprint


UI = Path(ui_blueprint.__file__).resolve().parent / "ui"


def test_no_shipped_interface_file_is_an_empty_widget():
    """A file reduced to a bare QWidget is the placeholder bug, shipped."""
    # Overview and Modules have no ModuleFrame, so the exporter writes no
    # file for them; the empty files of those two names were written by the
    # placeholder bug before it was fixed and apply to nothing. The two
    # prototypes are not pages. Everything else must be a real page.
    not_pages = {"overview.ui", "modules.ui",
                 "workspace_v3.ui", "proposed_interface.ui"}
    empty = []
    for path in sorted(p for p in UI.glob("*.ui") if p.name not in not_pages):
        text = path.read_text(encoding="utf-8")
        if "<class />" in text or '<widget class="QWidget" name="QWidget">' in text:
            empty.append(path.name)
    assert not empty, f"exported from a placeholder, not a page: {empty}"


def test_no_shipped_interface_file_carries_a_build_machine_path():
    """The build runs on Linux; MM's machine is Windows. A path from the
    build machine in a shipped file is that machine's state presented as
    the user's."""
    carried = {}
    for path in sorted(UI.glob("*.ui")):
        text = path.read_text(encoding="utf-8")
        for marker in ("/tmp/", "/home/", "/root/", "/mnt/", "GB free of"):
            if marker in text:
                carried.setdefault(path.name, []).append(marker)
    assert not carried, f"build machine paths in shipped files: {carried}"


def test_runtime_text_is_not_exported(qapp):
    from PySide6.QtWidgets import QLabel
    label = QLabel("data on /tmp/whatever")
    assert not ui_blueprint.computed_at_runtime(label)
    label.setProperty(ui_blueprint.RUNTIME_TEXT, True)
    assert ui_blueprint.computed_at_runtime(label)


def test_runtime_text_is_not_applied_back_either(qapp):
    """A file exported before the guard existed still carries the path. It
    must be refused on the way in as well, or the path comes back."""
    from PySide6.QtWidgets import QLabel
    label = QLabel("computed")
    label.setProperty(ui_blueprint.RUNTIME_TEXT, True)
    assert ui_blueprint.PROPERTIES["text"][1](label, "from the file") is False
    assert label.text() == "computed"


def test_an_ordinary_label_still_takes_its_text_from_the_file(qapp):
    """The guard must not switch editing off for everything else."""
    from PySide6.QtWidgets import QLabel
    label = QLabel("shipped")
    assert ui_blueprint.PROPERTIES["text"][1](label, "edited") is True
    assert label.text() == "edited"


def test_apply_can_be_switched_off_and_says_so(qapp):
    from PySide6.QtWidgets import QLabel
    label = QLabel("shipped")
    try:
        ui_blueprint.disable_apply()
        report = ui_blueprint.apply_page(label, title="Research Hub")
        assert report["applied"] is False
        assert "not being applied" in report["problem"]
    finally:
        ui_blueprint.disable_apply(False)
    assert ui_blueprint.apply_is_disabled() is False


def test_the_exporter_asks_for_the_frame_not_the_stack_position():
    """Guards the fix itself: a future edit back to pages.widget(index)
    reintroduces the file-wiping bug, and nothing else would catch it."""
    source = (Path(ui_blueprint.__file__).resolve().parent.parent
              / "tools" / "export_ui.py").read_text(encoding="utf-8")
    assert "window.frame(index)" in source
    assert "window.pages.widget(index)" not in source
    assert "disable_apply()" in source
