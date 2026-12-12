"""Every tab page must lay out without drawing widgets on top of one another.

Qt does not stop squeezing a tab page at its children's minimum size hints: a
page needing more height than the tab area simply overlaps its own rows. That
shipped as unreadable forms (Proteomics -> Peptide identification put thirteen
label/field rows in ~150 px). ScrollTabWidget wraps each page in a scroll area
so children keep their minimum height; this test fails if a page stops being
wrapped, or if a new page is built with a plain QTabWidget.

The sweep runs at the window's own minimum size, which is the worst case the
user can produce without a high DPI scale factor.
"""
import pytest

from PySide6.QtWidgets import QTabWidget, QWidget

from biointel.shell import Shell, PAGE_INDEX
from biointel.ui_tabs import ScrollTabWidget

MIN_W, MIN_H = 1060, 680
# An intersection this small is a border or a focus ring, not an overlap.
TOLERANCE_PX = 2


def _name(widget):
    """Class, object name and visible text: most widgets here have no object
    name, so the text is what says which one it is."""
    words = ""
    for reader in ("text", "placeholderText", "title"):
        value = getattr(widget, reader, None)
        if callable(value):
            try:
                words = str(value())[:40]
            except TypeError:
                continue
            if words:
                break
    return (f"{type(widget).__name__}({widget.objectName()})"
            + (f" '{words}'" if words else ""))


def _overlapping_siblings(page):
    bad = []
    for parent in [page] + page.findChildren(QWidget):
        kids = [c for c in parent.children()
                if isinstance(c, QWidget) and c.isVisible() and not c.isWindow()]
        for i, first in enumerate(kids):
            for second in kids[i + 1:]:
                box = first.geometry().intersected(second.geometry())
                if box.width() > TOLERANCE_PX and box.height() > TOLERANCE_PX:
                    bad.append(
                        f"{_name(first)} over {_name(second)} "
                        f"by {box.width()}x{box.height()}px")
    return bad


@pytest.fixture(scope="module")
def shell(qapp):
    window = Shell()
    window.resize(MIN_W, MIN_H)
    window.show()
    qapp.processEvents()
    yield window
    window.close()


@pytest.mark.parametrize("page_name", sorted(PAGE_INDEX))
def test_page_tabs_do_not_overlap(shell, qapp, page_name):
    index = PAGE_INDEX[page_name]
    shell.go(index)
    qapp.processEvents()
    frame = shell.module_frames.get(index)
    if frame is None:
        pytest.skip(f"{page_name} has no module frame")

    problems = []
    tabsets = frame.findChildren(QTabWidget)
    if not tabsets:
        problems += _overlapping_siblings(frame)
    for tabs in tabsets:
        for i in range(tabs.count()):
            tabs.setCurrentIndex(i)
            qapp.processEvents()
            for line in _overlapping_siblings(tabs.widget(i)):
                problems.append(f"[{tabs.tabText(i)}] {line}")

    assert not problems, f"{page_name} draws widgets on top of each other:\n" + "\n".join(
        problems[:12])


def test_every_tab_widget_is_a_scrolling_one(shell):
    """A plain QTabWidget anywhere means a new page can crush itself again."""
    plain = [t for t in shell.findChildren(QTabWidget)
             if not isinstance(t, ScrollTabWidget)]
    assert not plain, (
        "plain QTabWidget found -- use ScrollTabWidget from biointel.ui_tabs: "
        + ", ".join(sorted({t.objectName() or type(t.parent()).__name__ for t in plain})))
