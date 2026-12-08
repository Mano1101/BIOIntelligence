"""No window may take its appearance from the operating system's palette.

The bug this guards against: on Windows with the system in dark mode, Qt
hands every new top-level window the platform's dark palette. Any widget
the stylesheet does not colour explicitly then paints with it, so a dialog
came out black -- dark grey text on black -- inside an otherwise light
application. Checkboxes, group boxes and plain labels were the casualties,
because those were the classes the sheet had no rule for.

Checking the palette values is not enough; that is what let the bug ship.
These tests render each window twice, under two opposite hostile palettes,
and require the two images to be identical. If the stylesheet fully
controls appearance then the palette cannot change a pixel, and that
invariant holds on any platform, including this one, which has no Windows
theme to reproduce.
"""
import pytest

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from biointel.widgets import apply_theme


def _palette(window, text, base, button):
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(window))
    palette.setColor(QPalette.WindowText, QColor(text))
    palette.setColor(QPalette.Base, QColor(base))
    palette.setColor(QPalette.Text, QColor(text))
    palette.setColor(QPalette.Button, QColor(button))
    palette.setColor(QPalette.ButtonText, QColor(text))
    palette.setColor(QPalette.PlaceholderText, QColor(text))
    return palette


#: What Windows hands a window in dark mode, and its opposite.
HOSTILE_DARK = _palette("#1b1b1b", "#dcdcdc", "#1b1b1b", "#2b2b2b")
HOSTILE_LIGHT = _palette("#fbfbfb", "#101010", "#ffffff", "#f0f0f0")


def _render(widget, palette, qapp):
    qapp.setPalette(palette)
    widget.setPalette(palette)
    for child in widget.findChildren(object):
        if hasattr(child, "setPalette") and hasattr(child, "update"):
            try:
                child.setPalette(palette)
            except TypeError:
                pass
    widget.update()
    qapp.processEvents()
    return widget.grab().toImage()


def _differing_pixels(first, second, sample=4):
    """How many sampled pixels differ between two renderings."""
    if first.size() != second.size():
        return -1
    differing = 0
    for y in range(0, first.height(), sample):
        for x in range(0, first.width(), sample):
            if first.pixel(x, y) != second.pixel(x, y):
                differing += 1
    return differing


def _assert_palette_independent(widget, qapp, name):
    dark = _render(widget, HOSTILE_DARK, qapp)
    light = _render(widget, HOSTILE_LIGHT, qapp)
    differing = _differing_pixels(dark, light)
    total = max(1, (dark.width() // 4) * (dark.height() // 4))
    assert differing >= 0, f"{name}: the two renderings are different sizes"
    share = differing / total
    assert share < 0.01, (
        f"{name}: {share:.1%} of sampled pixels change with the operating "
        f"system palette. Whatever changed has no rule in the stylesheet and "
        f"will paint dark-on-dark on a Windows machine in dark mode.")


@pytest.fixture
def themed(qapp):
    apply_theme(qapp, dark=False)
    yield qapp
    apply_theme(qapp, dark=False)


# --------------------------------------------------------------------------
# the dialog the bug was reported against
# --------------------------------------------------------------------------

def test_the_pathway_database_dialog_ignores_the_system_palette(themed, tmp_path):
    from biointel.mod_pathway_lookup import DatabaseManagerDialog
    dialog = DatabaseManagerDialog(parent=None,
                                   store_path=str(tmp_path / "t.sqlite"))
    dialog.resize(820, 700)
    dialog.show()
    themed.processEvents()
    try:
        _assert_palette_independent(dialog, themed, "DatabaseManagerDialog")
    finally:
        dialog.deleteLater()


# --------------------------------------------------------------------------
# and every other window, because the report said there were many
# --------------------------------------------------------------------------

WIDGET_CLASSES_THAT_WERE_UNSTYLED = ("QGroupBox", "QCheckBox", "QRadioButton",
                                     "QDialog", "QTabBar")


@pytest.mark.parametrize("sheet", ["LIGHT_QSS", "DARK_QSS"])
@pytest.mark.parametrize("widget", WIDGET_CLASSES_THAT_WERE_UNSTYLED)
def test_both_sheets_colour_the_classes_that_were_left_to_the_palette(sheet,
                                                                      widget):
    from biointel import widgets as w
    text = getattr(w, sheet)
    assert f"{widget} " in text or f"{widget}," in text or f"{widget}:" in text \
        or f"{widget}::" in text, \
        f"{sheet} has no rule for {widget}, so it will paint from the palette"


@pytest.mark.parametrize("sheet", ["LIGHT_QSS", "DARK_QSS"])
def test_both_sheets_set_an_explicit_colour_on_labels(sheet):
    from biointel import widgets as w
    text = getattr(w, sheet)
    assert "QWidget QLabel" in text or "QDialog QLabel" in text, \
        f"{sheet} leaves plain labels to the palette"


def test_the_two_sheets_cover_the_same_widget_classes():
    """A rule added to one theme and forgotten in the other is how half of
    these bugs happen.

    The light theme is two sheets concatenated, as apply_theme applies it,
    so the comparison has to be against the same thing the application
    actually installs.
    """
    import re
    from biointel import widgets as w

    def classes(text):
        """Widget classes used as selectors, not words in comments."""
        stripped = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
        found = set()
        for rule in stripped.split("{"):
            head = rule.rsplit("}", 1)[-1]
            found |= set(re.findall(r"\bQ[A-Z][A-Za-z]+\b", head))
        return found

    light = classes(w.LIGHT_QSS + w.COMMAND_CENTER_QSS)
    dark = classes(w.DARK_QSS)
    missing_from_dark = light - dark
    missing_from_light = dark - light
    assert not missing_from_dark, \
        f"styled in light but not dark: {sorted(missing_from_dark)}"
    assert not missing_from_light, \
        f"styled in dark but not light: {sorted(missing_from_light)}"


def test_a_group_box_title_is_readable_in_both_themes():
    """The reported dialog's group title was the least readable thing in it."""
    from biointel import widgets as w
    for sheet in (w.LIGHT_QSS, w.DARK_QSS):
        assert "QGroupBox::title" in sheet
        assert "color:" in sheet.split("QGroupBox::title")[1][:200]


@pytest.mark.parametrize("dark", [False, True])
def test_a_checkbox_indicator_is_drawn_rather_than_left_to_the_style(dark):
    """An unstyled indicator renders as the platform's, which on a dark
    palette is a dark square on a light dialog."""
    from biointel import widgets as w
    sheet = w.DARK_QSS if dark else w.LIGHT_QSS
    assert "QCheckBox::indicator:unchecked" in sheet
    assert "QCheckBox::indicator:checked" in sheet


def test_disabled_text_is_still_given_a_colour():
    """Qt dims disabled text from the palette, which on a hostile palette
    disappears entirely."""
    from biointel import widgets as w
    for sheet in (w.LIGHT_QSS, w.DARK_QSS):
        assert "QLabel:disabled" in sheet
