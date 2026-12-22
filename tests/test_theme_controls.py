"""The drop-downs and spin boxes must be drawn by the application, not twice.

Found by photographing all 34 pages and looking at them. In the default
Ocean Blue theme every combo box and every spin box carried a black line
down its right edge and along its bottom: a stylesheet border on QComboBox
with nothing said about ::drop-down leaves Fusion drawing its own frame for
that sub-control on top of ours.

Two wrong fixes were tried and are guarded against here, because each looks
right in the file and is wrong on screen:

* styling ::drop-down but not ::down-arrow -- Qt then renders the arrow from
  the stylesheet, with no image, so there is no arrow and a drop-down looks
  like a plain text box;
* building the arrow out of borders, as CSS does -- Qt draws image:none with
  borders as a filled rectangle.
"""
from pathlib import Path

import pytest

from biointel import core_theme_files as themes


SHEET = "command_center"


def sheet_text() -> str:
    return themes.load_sheet(SHEET, "")[0]


def test_the_drop_down_frame_is_removed_and_the_arrow_is_an_image():
    text = sheet_text()
    assert "QComboBox::drop-down" in text, "Fusion will draw its own frame"
    assert "QComboBox::down-arrow" in text, "a styled drop-down draws no arrow"
    assert "image: url(" in text, "the arrow must be a real image"


def test_the_arrow_is_not_built_out_of_borders():
    """The CSS triangle trick draws a filled rectangle in Qt."""
    text = sheet_text()
    assert "image: none" not in text


def test_the_spin_buttons_are_styled_too():
    text = sheet_text()
    assert "QDoubleSpinBox::up-button" in text
    assert "QSpinBox::down-button" in text


def test_the_arrow_images_ship():
    for name in ("chevron_down.png", "chevron_down_disabled.png"):
        path = themes.assets_directory() / name
        assert path.is_file(), f"{name} is referenced by the theme but not shipped"
        assert path.stat().st_size > 0


def test_the_assets_token_becomes_this_build_s_folder():
    """A relative url() resolves against the working directory, and an
    absolute one written into the file would be the build machine's."""
    text = sheet_text()
    assert themes.ASSETS_TOKEN not in text, "the token was not replaced"
    assert themes.assets_directory().as_posix() in text


def test_the_token_is_what_is_written_in_the_file_on_disk():
    path = themes.sheet_path(SHEET)
    if not path.is_file():
        pytest.skip("this build uses the built-in sheet")
    raw = path.read_text(encoding="utf-8")
    assert themes.ASSETS_TOKEN in raw
    for machine in ("/root/", "/home/", "/tmp/", "C:\\"):
        assert machine not in raw, f"a build machine path is in {path.name}"


def test_no_stylesheet_on_disk_carries_a_machine_path():
    folder = themes.theme_directory()
    carried = {}
    for path in sorted(folder.glob("*.qss")):
        raw = path.read_text(encoding="utf-8")
        for machine in ("/root/", "/home/", "/tmp/", "/mnt/"):
            if machine in raw:
                carried.setdefault(path.name, []).append(machine)
    assert not carried, f"machine paths in shipped stylesheets: {carried}"
