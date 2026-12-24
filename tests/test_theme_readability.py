"""Nothing in the window may be dark-on-dark, whichever theme is active.

The light theme used ``style().standardPalette()``, which follows the
operating system: on a Windows machine set to dark mode it came back dark, so
the menu bar, combo-box popups and tooltips rendered black inside an otherwise
light window -- the menu bar was invisible, and the user could not see what
was in it. Several panels also hard-coded a dark-theme background in rich
text, which became a black box holding dark text.
"""
import re

import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QLabel, QTextBrowser, QTextEdit, QWidget

from biointel import widgets
from biointel.shell import PAGE_INDEX, Shell
from biointel.widgets import COMMAND_CENTER_QSS, DARK_QSS, apply_theme, code_block_style

# WCAG's threshold for large text. Below this a label is hard to read; the
# faults this test was written for scored under 1.5:1.
MIN_CONTRAST = 3.0


def _luminance(colour: QColor) -> float:
    channels = []
    for value in (colour.redF(), colour.greenF(), colour.blueF()):
        channels.append(value / 12.92 if value <= 0.03928
                        else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(first: QColor, second: QColor) -> float:
    a, b = _luminance(first), _luminance(second)
    high, low = max(a, b), min(a, b)
    return (high + 0.05) / (low + 0.05)


def test_contrast_helper_agrees_with_known_values():
    """Black on white is 21:1; a colour against itself is 1:1."""
    assert contrast(QColor("#000000"), QColor("#ffffff")) == pytest.approx(21.0, abs=0.05)
    assert contrast(QColor("#0b2033"), QColor("#0b2033")) == pytest.approx(1.0, abs=0.01)


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_menus_popups_and_tooltips_are_styled_not_inherited(dark):
    """Qt paints these from the palette, so they need explicit rules."""
    sheet = DARK_QSS if dark else COMMAND_CENTER_QSS
    for selector in ("QMenuBar", "QMenu", "QComboBox QAbstractItemView", "QToolTip"):
        assert selector in sheet, f"{selector} is unstyled in the {'dark' if dark else 'light'} theme"


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_every_styled_rule_that_sets_a_background_also_sets_a_colour(dark):
    """A background without a text colour is what makes text vanish."""
    sheet = DARK_QSS if dark else COMMAND_CENTER_QSS
    problems = []
    for selector in ("QMenuBar", "QMenu", "QComboBox QAbstractItemView", "QToolTip",
                     "QLabel#statusDetail"):
        block = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", sheet)
        if block is None:
            continue
        body = block.group(1)
        if "background" in body and "color" not in body.replace("background-color", ""):
            problems.append(selector)
    assert not problems, f"these set a background but no text colour: {problems}"


def test_light_palette_is_light_regardless_of_the_host_system(qapp):
    """The whole point: it must not come back dark on a dark-mode machine."""
    palette = widgets._light_palette()
    window = palette.color(QPalette.Window)
    base = palette.color(QPalette.Base)
    text = palette.color(QPalette.Text)
    assert window.lightness() > 200, f"Window is not light: {window.name()}"
    assert base.lightness() > 200, f"Base is not light: {base.name()}"
    assert contrast(text, base) >= 7.0, "body text is not readable on the input background"


def test_apply_theme_does_not_use_the_systems_own_palette():
    """Checked as code, not as text: the docstrings here name it on purpose."""
    source = __import__("pathlib").Path(widgets.__file__).read_text(encoding="utf-8")
    code = [line for line in source.splitlines()
            if "standardPalette()" in line and not line.lstrip().startswith(("#", "*"))
            and "``" not in line]
    assert not code, (
        "style().standardPalette() follows the host system's dark mode; "
        "the light theme must set its own colours: " + "; ".join(code))


def test_code_blocks_follow_the_active_theme(qapp):
    apply_theme(qapp, dark=False)
    light = code_block_style()
    apply_theme(qapp, dark=True)
    dark = code_block_style()
    assert light != dark, "the <pre> blocks do not change with the theme"
    for style in (light, dark):
        background = QColor(re.search(r"background:(#[0-9a-fA-F]+)", style).group(1))
        colour = QColor(re.search(r"color:(#[0-9a-fA-F]+)", style).group(1))
        assert contrast(colour, background) >= MIN_CONTRAST, \
            f"code block {colour.name()} on {background.name()} is unreadable"
    apply_theme(qapp, dark=False)


def test_no_panel_hard_codes_a_dark_surface_for_text():
    """The fault in Build Status, Simulation and Experimental Design."""
    import pathlib
    package = pathlib.Path(widgets.__file__).parent
    offenders = []
    for path in sorted(package.glob("mod_*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"background\s*:\s*#0b2033", line) and "edgecolor" not in line:
                offenders.append(f"{path.name}:{number}")
    assert not offenders, (
        "these paint a dark-theme surface behind text regardless of theme: "
        + ", ".join(offenders))


@pytest.fixture(scope="module")
def shell(qapp):
    apply_theme(qapp, dark=False)
    window = Shell()
    window.resize(1400, 860)
    window.show()
    qapp.processEvents()
    yield window
    window.close()


@pytest.mark.parametrize("page_name", sorted(PAGE_INDEX))
def test_no_visible_text_sits_on_a_background_it_cannot_be_read_on(shell, qapp, page_name):
    index = PAGE_INDEX[page_name]
    shell.go(index)
    qapp.processEvents()
    frame = shell.module_frames.get(index)
    if frame is None:
        pytest.skip(f"{page_name} has no module frame")

    problems = []
    for widget in frame.findChildren(QWidget):
        if not isinstance(widget, (QLabel, QTextBrowser, QTextEdit)) or not widget.isVisible():
            continue
        found = re.search(r"background\s*:\s*(#[0-9a-fA-F]{3,8})", widget.styleSheet())
        if not found:
            continue
        background = QColor(found.group(1))
        foreground = widget.palette().color(QPalette.WindowText)
        ratio = contrast(foreground, background)
        if ratio < MIN_CONTRAST:
            problems.append(f"{type(widget).__name__}({widget.objectName()}) "
                            f"{foreground.name()} on {background.name()} = {ratio:.2f}:1")
    assert not problems, f"{page_name} has unreadable text:\n" + "\n".join(problems)


def test_menu_bar_is_present_and_carries_the_pages_the_sidebar_lost(shell):
    """Build Status and Help were moved here, so it must be usable.

    Workspace opened the Home page, which was the previous interface's front
    page; it was retired, and the menu entry went with it.
    """
    bar = shell.menuBar()
    assert not bar.isHidden(), "the menu bar is hidden; its pages would be unreachable"
    menus = {action.text().replace("&", ""): action.menu() for action in bar.actions()}
    assert {"Project", "View", "Help"} <= set(menus)
    view = [a.text().replace("&", "") for a in menus["View"].actions()]
    for needed in ("Build Status",):
        assert needed in view, f"View menu has no {needed}: {view}"
    help_items = [a.text().replace("&", "") for a in menus["Help"].actions()]
    assert any("How to use" in t for t in help_items), help_items
