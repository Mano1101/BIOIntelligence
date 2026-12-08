"""A tab widget whose pages scroll instead of crushing their own contents.

Qt gives a tab page exactly the height of the tab area. When a page's layout
needs more than that, Qt does not stop at the children's minimum size hints --
it keeps squeezing, so label/field rows are drawn on top of one another. That
is the overlap seen on dense pages such as Proteomics -> Peptide identification,
where thirteen form rows plus buttons, a preview box and a result table were
asked to fit in roughly 150 px.

Wrapping every page in a QScrollArea fixes it at the source: each child keeps
its own minimum height and the page gains a scrollbar when the window is too
short. When the window is tall enough nothing changes visually, because
``setWidgetResizable(True)`` lets the page expand to fill the viewport.

Pages that are themselves scroll areas (QTableWidget, QTextBrowser, a plot
canvas in a QScrollArea) are left alone -- nesting two scroll areas would give
the user two scrollbars for one view.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractScrollArea, QFrame, QScrollArea,
                               QSplitter, QTabWidget)

__all__ = ["ScrollTabWidget", "ScrollSplitter", "scrollable"]


def scrollable(widget):
    """Return *widget* wrapped in a scroll area, or unchanged if it scrolls."""
    if widget is None or isinstance(widget, QAbstractScrollArea):
        return widget
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    area.setWidget(widget)
    # Remembered so setCurrentWidget(page) still works after wrapping.
    widget._scroll_host = area
    return area


class ScrollTabWidget(QTabWidget):
    """QTabWidget that scrolls each page rather than compressing it."""

    def addTab(self, widget, *args):
        return super().addTab(scrollable(widget), *args)

    def insertTab(self, index, widget, *args):
        return super().insertTab(index, scrollable(widget), *args)

    def setCurrentWidget(self, widget):
        super().setCurrentWidget(getattr(widget, "_scroll_host", widget))

    def page(self, index):
        """The widget handed to addTab for *index*, unwrapped."""
        held = self.widget(index)
        if isinstance(held, QScrollArea) and held.widget() is not None:
            return held.widget()
        return held


class ScrollSplitter(QSplitter):
    """A splitter whose panes scroll rather than crush their own contents.

    A splitter hands each pane whatever space is left after the others, and
    when that is less than the pane needs Qt does not stop at the children's
    minimum heights -- it keeps squeezing, so a label ends up drawn over the
    field below it. That is what made the Imaging control column unreadable on
    a 1366x768 screen: the column needs about 690 px and the window gave it
    490. Wrapping each pane in a scroll area keeps every row at its real height
    and adds a scrollbar when the window is too small.

    Panes that already scroll (a table, a text view) are added unchanged, so
    no pane ends up with two scrollbars.
    """

    def addWidget(self, widget):
        return super().addWidget(scrollable(widget))

    def insertWidget(self, index, widget):
        return super().insertWidget(index, scrollable(widget))

    def pane(self, index):
        """The widget handed to addWidget for *index*, unwrapped."""
        held = self.widget(index)
        if isinstance(held, QScrollArea) and held.widget() is not None:
            return held.widget()
        return held
