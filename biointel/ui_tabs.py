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
from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import (QAbstractScrollArea, QFrame, QScrollArea,
                               QSplitter, QTabWidget)

__all__ = ["ScrollTabWidget", "ScrollSplitter", "scrollable", "FitWidthScrollArea"]


class FitWidthScrollArea(QScrollArea):
    """Scrolls up and down only, and is never narrower than what it holds.

    A plain scroll area reports a tiny minimum width, so a splitter could
    squeeze a control column to half the width its buttons need. The
    controls were then cut off at the right edge, and the only way to reach
    them was a horizontal scrollbar most people never noticed. That was the
    single most common layout fault in the application: 39 panes on 19
    pages at the default window size.

    This one asks its splitter (or tab widget) for the full width of its
    contents plus room for the vertical scrollbar, and turns the horizontal
    scrollbar off, so a column is either shown whole or the window as a
    whole scrolls. Height still scrolls as before.
    """

    #: Only how it is sized differs, so the editable interface files keep
    #: knowing it as the scroll area it replaced (see ui_blueprint).
    BLUEPRINT_CLASS = "QScrollArea"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

    def setWidget(self, widget):
        super().setWidget(widget)
        if widget is not None:
            widget.installEventFilter(self)
        self.updateGeometry()

    def eventFilter(self, watched, event):
        # The contents changed what they need (a row was added, a label got
        # longer): ask the splitter to look again.
        if watched is self.widget() and event.type() == QEvent.LayoutRequest:
            self.updateGeometry()
        return super().eventFilter(watched, event)

    def _extra_width(self):
        bar = self.verticalScrollBar().sizeHint().width()
        return bar + 2 * self.frameWidth()

    def minimumSizeHint(self):
        inner = self.widget()
        base = super().minimumSizeHint()
        if inner is None:
            return base
        width = inner.minimumSizeHint().width() + self._extra_width()
        return QSize(max(base.width(), width), base.height())

    def sizeHint(self):
        inner = self.widget()
        base = super().sizeHint()
        if inner is None:
            return base
        width = max(inner.sizeHint().width(),
                    inner.minimumSizeHint().width()) + self._extra_width()
        return QSize(width, base.height())


def scrollable(widget, fit_width=True):
    """Return *widget* wrapped in a scroll area, or unchanged if it scrolls.

    With ``fit_width`` (the default, used for splitter panes) the area is
    never narrower than its contents. Without it, as for a tab page holding
    wide results, the page may scroll sideways instead.
    """
    if widget is None or isinstance(widget, QAbstractScrollArea):
        return widget
    if fit_width:
        area = FitWidthScrollArea()
    else:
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

    #: Tab pages usually hold results -- tables and plots side by side --
    #: which may scroll sideways on a small screen rather than force the
    #: whole page wider. A tab widget that is itself a control column sets
    #: this to True so its pages are shown whole, like a splitter pane.
    fit_width = False

    def addTab(self, widget, *args):
        return super().addTab(scrollable(widget, self.fit_width), *args)

    def insertTab(self, index, widget, *args):
        return super().insertTab(index, scrollable(widget, self.fit_width), *args)

    def setCurrentWidget(self, widget):
        super().setCurrentWidget(getattr(widget, "_scroll_host", widget))

    def _in_control_column(self):
        parent = self.parentWidget()
        while parent is not None:
            if isinstance(parent, FitWidthScrollArea):
                return True
            if isinstance(parent, QAbstractScrollArea):
                return False
            parent = parent.parentWidget()
        return False

    def minimumSizeHint(self):
        # Inside a control column the tabs are shown whole, like the rest of
        # the column, so their buttons are never cut off at the right edge.
        base = super().minimumSizeHint()
        if not (self.fit_width or self._in_control_column()):
            return base
        need = 0
        for i in range(self.count()):
            held = self.widget(i)
            if isinstance(held, QScrollArea) and held.widget() is not None:
                width = (held.widget().minimumSizeHint().width()
                         + held.verticalScrollBar().sizeHint().width()
                         + 2 * held.frameWidth())
            else:
                width = held.minimumSizeHint().width()
            need = max(need, width)
        return QSize(max(base.width(), need + 4), base.height())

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
