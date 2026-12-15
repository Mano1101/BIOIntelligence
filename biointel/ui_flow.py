"""Rows of controls that wrap onto a second line instead of running off-screen.

Many pages put a whole toolbar in one horizontal row: a load button, then
"Gene column" with its drop-down, "Normalise" with its drop-down, a test, a
threshold and so on. On a 1366-wide laptop such a row can need 1,200-1,500 px,
and Qt then either cut it off or made the whole page scroll sideways.

``reflow_wide_rows`` finds those rows after a page is built and moves their
controls into a :class:`FlowLayout`, which places them left to right and starts
a new line when the next one does not fit -- the way words wrap in a
paragraph. A caption stays on the same line as the field it names. Nothing is
removed or re-created, so every signal and every reference a page keeps to
its controls still works.

Only layouts are added, never widgets, and every one is named ``qt_...``. A
control keeps the parent it had, so the keys the editable interface files in
``biointel/ui`` use (see ``ui_blueprint``) still find it, and the blueprint
looks through ``qt_`` layouts the way it looks through Qt's own viewports.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractSpinBox, QComboBox, QHBoxLayout, QLabel, QLayout,
    QVBoxLayout,
    QLineEdit, QPlainTextEdit, QWidget,
)

__all__ = ["FlowLayout", "reflow_wide_rows", "align_caption_columns", "WIDE_ROW"]

#: A row of controls wider than this is allowed to wrap. Narrower rows keep
#: their own layout, so short button bars look exactly as before.
WIDE_ROW = 360

#: Controls a toolbar row may hold. A row with anything else in it (a table,
#: a plot, a text box, another layout) is left alone.
_SIMPLE = (QAbstractButton, QAbstractSpinBox, QComboBox, QLabel, QLineEdit)

_FIELDS = (QAbstractSpinBox, QComboBox, QLineEdit, QPlainTextEdit)


class FlowLayout(QLayout):
    """Lays its items out in lines, wrapping like text."""

    def __init__(self, parent=None, h_spacing=10, v_spacing=8):
        super().__init__(parent)
        self._items = []
        self._h = h_spacing
        self._v = v_spacing
        # The height the items took the last time they were placed. Not every
        # parent layout asks a nested layout for its height-for-width (a form
        # or a grid does not), so the height is also reported as this
        # layout's own minimum: when a row wraps onto a second line, the rows
        # under it move down instead of being drawn over.
        self._placed_height = 0
        self.setContentsMargins(0, 0, 0, 0)

    # --- QLayout interface ------------------------------------------------
    def addItem(self, item):
        self._items.append(item)

    def addLayout(self, layout):
        """Place a whole layout -- a caption and its field -- as one item."""
        self.addChildLayout(layout)
        self.addItem(layout)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._place(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        height = self._place(rect, apply=True)
        if height != self._placed_height:
            self._placed_height = height
            self.invalidate()            # ask the parents for room again

    def sizeHint(self):
        # Ask for everything on one line when there is room for it.
        m = self.contentsMargins()
        shown = [i for i in self._items if not i.isEmpty()]
        width = sum(i.sizeHint().width() for i in shown)
        width += self._h * max(0, len(shown) - 1)
        height = max((i.sizeHint().height() for i in shown), default=0)
        height = max(height + m.top() + m.bottom(), self._placed_height)
        return QSize(width + m.left() + m.right(), height)

    def minimumSize(self):
        # The narrowest it can go is its widest single item; the shortest is
        # what the items took the last time they were placed.
        m = self.contentsMargins()
        size = QSize()
        for item in self._items:
            if not item.isEmpty():
                size = size.expandedTo(item.minimumSize())
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return QSize(size.width(), max(size.height(), self._placed_height))

    # --- placement --------------------------------------------------------
    def _place(self, rect, apply):
        m = self.contentsMargins()
        area = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = area.x(), area.y(), 0
        for item in self._items:
            if item.isEmpty():
                continue
            hint = item.sizeHint()
            w = min(hint.width(), max(item.minimumSize().width(), area.width()))
            if x > area.x() and x + w > area.right() + 1:
                x = area.x()
                y += line_h + self._v
                line_h = 0
            h = hint.height()
            if apply:
                item.setGeometry(QRect(QPoint(x, y), QSize(w, h)))
            x += w + self._h
            line_h = max(line_h, h)
        return y + line_h - rect.y() + m.bottom()


def _row_widgets(row: QHBoxLayout):
    """The row's controls in order, or None if it holds anything else."""
    widgets = []
    for i in range(row.count()):
        item = row.itemAt(i)
        if item.spacerItem() is not None:
            continue
        w = item.widget()
        if w is None:
            return None
        one_line_box = (isinstance(w, QPlainTextEdit)
                        and 0 < w.maximumHeight() <= 60)
        if not (isinstance(w, _SIMPLE) or one_line_box):
            return None
        if isinstance(w, QLabel) and (w.wordWrap() or w.pixmap() is not None
                                      and not w.pixmap().isNull()):
            return None
        widgets.append(w)
    return widgets


def _width(widgets, spacing):
    return (sum(max(w.minimumSizeHint().width(), w.minimumWidth()) for w in widgets)
            + spacing * max(0, len(widgets) - 1))


def _group(widgets):
    """Keep each caption next to the field it names."""
    units, i = [], 0
    while i < len(widgets):
        w = widgets[i]
        nxt = widgets[i + 1] if i + 1 < len(widgets) else None
        if isinstance(w, QLabel) and isinstance(nxt, _FIELDS):
            units.append([w, nxt])
            i += 2
        else:
            units.append([w])
            i += 1
    return units


def _reflow(row: QHBoxLayout, widgets) -> None:
    flow = FlowLayout(h_spacing=max(10, row.spacing()), v_spacing=8)
    flow.setObjectName("qt_flowRow")
    while row.count():
        row.takeAt(0)                    # widgets stay alive; spacers go
    row.addLayout(flow)
    for unit in _group(widgets):
        if len(unit) == 1:
            flow.addWidget(unit[0])
            continue
        # A caption and its field travel together. A hidden one simply
        # takes no room, so a page that shows it later still works.
        pair = QHBoxLayout()
        pair.setObjectName("qt_flowPair")
        pair.setContentsMargins(0, 0, 0, 0)
        pair.setSpacing(6)
        for w in unit:
            pair.addWidget(w)
        flow.addLayout(pair)
    row.invalidate()


def reflow_wide_rows(root: QWidget, limit: int = WIDE_ROW) -> int:
    """Let every over-wide toolbar row under *root* wrap. Returns how many."""
    done = 0
    for row in root.findChildren(QHBoxLayout):
        if row.objectName() == "keepOneLine" or row.objectName().startswith("qt_"):
            continue
        widgets = _row_widgets(row)
        if not widgets or len(widgets) < 2:
            continue
        if _width(widgets, row.spacing()) <= limit:
            continue
        _reflow(row, widgets)
        done += 1
    return done


def _caption_row(item, limit):
    """(caption, field) when *item* is a 'Caption [field]' row, else None."""
    row = item.layout()
    if not isinstance(row, QHBoxLayout):
        return None
    widgets = []
    for i in range(row.count()):
        sub = row.itemAt(i)
        if sub.spacerItem() is not None:
            continue
        if sub.widget() is None:
            return None
        widgets.append(sub.widget())
    # "Caption [field]", or "Caption [field] [unit]" -- what lines up is
    # where the field starts.
    if len(widgets) < 2 or len(widgets) > 3:
        return None
    caption, field = widgets[0], widgets[1]
    if not isinstance(caption, QLabel) or not isinstance(field, _FIELDS):
        return None
    if caption.wordWrap() or caption.sizeHint().width() > limit:
        return None
    return caption, field


def align_caption_columns(root: QWidget, limit: int = 200) -> int:
    """Line up the fields of consecutive 'Caption [field]' rows.

    Pages often stack rows such as "Group column [ v ]", "Target Ct column
    [ v ]", each in its own horizontal row, so every field started at a
    different place depending on how long its caption was. Here the captions
    of each run of such rows get one shared width, so the fields form one
    straight column, as they would in a form.
    """
    done = 0
    for column in root.findChildren(QVBoxLayout):
        run = []
        for i in range(column.count() + 1):
            hit = _caption_row(column.itemAt(i), limit) if i < column.count() else None
            if hit is not None:
                run.append(hit)
                continue
            if len(run) >= 2:
                width = max(c.sizeHint().width() for c, _ in run)
                for caption, _ in run:
                    caption.setMinimumWidth(max(caption.minimumWidth(), width))
                done += 1
            run = []
    return done
