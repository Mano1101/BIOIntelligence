"""No page may draw its controls on top of each other.

Qt does not refuse to fit a layout. When a container is given less height than
its children need, it keeps squeezing past their minimum size hints and the
rows overlap -- which is exactly what made the Imaging control column
unreadable: it needs about 690 px and a 1366x768 window gave it 490.

The fix is structural (ScrollSplitter / ScrollTabWidget), so the test is
structural too: open every page at laptop sizes and assert that nothing is
drawn shorter than the minimum it asked for.
"""
import pytest

pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtWidgets import (QAbstractScrollArea, QAbstractSpinBox,
                               QScrollArea, QTabWidget, QWidget)

from biointel import shell as shell_mod
from biointel.ui_tabs import ScrollSplitter, scrollable

#: A few pixels of rounding is not an overlap.
SLACK = 6
SIZES = [(1366, 768), (1280, 720)]


def _squashed(root):
    out = []
    for child in root.findChildren(QWidget):
        if not child.isVisible():
            continue
        if isinstance(child, (QScrollArea, QAbstractScrollArea)):
            continue
        # A spin box insets its own line edit; that is by design.
        if isinstance(child.parentWidget(), QAbstractSpinBox):
            continue
        # Qt builds its own helpers inside a scroll area and names them with a
        # qt_ prefix. qt_scrollarea_hcontainer holds the horizontal scrollbar
        # and sits at 11 px against a 23 px hint whenever that scrollbar is
        # hidden. It is not an application control, the application cannot
        # size it, and flagging it hid the question this test exists to
        # answer: it reported eight pages as broken while no control on any of
        # them was squashed.
        if child.objectName().startswith("qt_"):
            continue
        need = child.minimumSizeHint().height()
        if need > 0 and child.height() < need - SLACK:
            label = ""
            if hasattr(child, "title"):
                try:
                    label = child.title()
                except Exception:
                    label = ""
            out.append(f"{child.__class__.__name__}({label}) "
                       f"{child.height()}px < {need}px")
    return out


@pytest.fixture(scope="module")
def window(qapp):
    win = shell_mod.Shell()
    win.show()
    qapp.processEvents()
    yield win
    win.close()


def test_the_imaging_control_column_scrolls_instead_of_squashing(window, qapp):
    """The column that started this: it must keep its full height."""
    window.resize(1366, 768)
    window.go(shell_mod.PAGE_INDEX["Imaging"])
    for _ in range(3):
        qapp.processEvents()
    panel = window.imaging_panel
    column = panel.btn_run.parentWidget()
    assert column.height() >= column.minimumSizeHint().height() - SLACK, (
        f"the control column got {column.height()}px but needs "
        f"{column.minimumSizeHint().height()}px")
    assert _squashed(column) == []


@pytest.mark.parametrize("page", ["Imaging", "Dynamics", "Flow Cytometry",
                                  "Chemistry", "Transcriptomics", "Proteomics",
                                  "Genome Variants", "Molecular Biology",
                                  "Lab Assays", "Sequence Analysis"])
def test_no_page_squashes_its_controls(window, qapp, page):
    for width, height in SIZES:
        window.resize(width, height)
        window.go(shell_mod.PAGE_INDEX[page])
        for _ in range(3):
            qapp.processEvents()
        current = window.pages.currentWidget()
        bad = _squashed(current)
        assert not bad, f"{page} at {width}x{height}: " + "; ".join(bad[:6])


def test_every_tab_of_the_imaging_page_survives_a_small_window(window, qapp):
    window.resize(1280, 720)
    window.go(shell_mod.PAGE_INDEX["Imaging"])
    qapp.processEvents()
    tabs = window.imaging_panel.tabs
    for i in range(tabs.count()):
        tabs.setCurrentIndex(i)
        for _ in range(3):
            qapp.processEvents()
        bad = _squashed(window.pages.currentWidget())
        assert not bad, f"tab {tabs.tabText(i)}: " + "; ".join(bad[:6])


def test_a_splitter_pane_that_already_scrolls_is_not_wrapped_twice():
    from PySide6.QtWidgets import QTextBrowser
    view = QTextBrowser()
    assert scrollable(view) is view


def test_the_scrolling_splitter_hands_back_the_pane_it_was_given(qapp):
    inner = QWidget()
    split = ScrollSplitter()
    split.addWidget(inner)
    assert split.pane(0) is inner
