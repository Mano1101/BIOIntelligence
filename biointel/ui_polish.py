"""Shared responsive layout cleanup for BIOINTELLIGENCE module pages.

Keeps existing scientific workflows intact while preventing clipped labels,
compressed controls and overcrowded tab strips on smaller displays.
"""
from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QCheckBox, QComboBox, QFormLayout,
    QGroupBox, QLabel, QLayout, QPushButton, QRadioButton, QScrollArea,
    QSizePolicy, QSplitter, QTabWidget, QTableView, QTableWidget, QWidget,
)

from .ui_flow import align_caption_columns, reflow_wide_rows

#: The widest a single line of text in a control column may be. Anything
#: longer wraps onto a second line instead of pushing the column wider than
#: the window. 250 px is the width of a control column on a 1366-wide laptop
#: once its margins are taken off.
WRAP_AT = 250

#: How many characters a drop-down asks room for. Longer entries are still
#: shown in full in the list that opens; only the closed box is narrower.
COMBO_CHARACTERS = 12

_TAG = re.compile(r"<[^>]+>")


def _text_width(widget, text: str) -> int:
    plain = _TAG.sub("", text.replace("&&", "&")).replace("&nbsp;", " ")
    return max((widget.fontMetrics().horizontalAdvance(line)
                for line in plain.splitlines() or [""]), default=0)


def wrap_words(text: str, fits) -> str:
    """Break *text* into lines at spaces so that each line ``fits``.

    Used for check boxes, radio buttons and buttons, which cannot wrap by
    themselves: Qt asks for the whole sentence on one line, and one long
    check box was enough to make a control column 335 px wide.
    """
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and not fits(trial):
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return "\n".join(lines)


def _wrap_button_text(button: QAbstractButton, limit: int) -> None:
    text = button.text()
    if "\n" in text or _text_width(button, text) <= limit:
        return
    if not button.toolTip():
        button.setToolTip(text.replace("&&", "&"))
    button.setProperty("fullText", text)
    button.setText(wrap_words(text, lambda t: _text_width(button, t) <= limit))


def _fit_combo(combo: QComboBox) -> None:
    """Let a drop-down be narrower than its longest entry.

    By default a combo box is as wide as the longest thing it can hold, so a
    single long preset name made the whole column 350 px wide. The closed box
    now asks for about twelve characters and stretches with the layout; the
    list that opens is still wide enough to read every entry.
    """
    if combo.minimumWidth() > 0:
        return                       # the page chose a width on purpose
    combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(COMBO_CHARACTERS)
    if combo.sizePolicy().horizontalPolicy() == QSizePolicy.Fixed:
        combo.setSizePolicy(QSizePolicy.Preferred, combo.sizePolicy().verticalPolicy())

    def widen_list(*_):
        view = combo.view()
        need = view.sizeHintForColumn(0) + 2 * view.frameWidth() + 24
        view.setMinimumWidth(max(0, need))
    widen_list()
    combo.model().rowsInserted.connect(widen_list)
    combo.model().modelReset.connect(widen_list)


def polish_module(widget: QWidget) -> None:
    """Apply conservative readability rules to a module and its descendants."""
    if widget is None:
        return
    for child in widget.findChildren(QWidget):
        if isinstance(child, QLabel):
            txt = child.text() or ""
            # Short field captions remain compact; explanatory labels can wrap.
            if (len(txt) > 34 or "\n" in txt or "<br" in txt.lower()
                    or _text_width(child, txt) > WRAP_AT):
                child.setWordWrap(True)
                child.setMinimumHeight(max(child.minimumHeight(), 18))
                child.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        elif isinstance(child, QPushButton):
            child.setMinimumHeight(max(child.minimumHeight(), 34))
            child.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
            if len(child.text()) > 28 and not child.toolTip():
                child.setToolTip(child.text().replace("&&", "&"))
            _wrap_button_text(child, WRAP_AT + 30)
        elif isinstance(child, (QCheckBox, QRadioButton)):
            _wrap_button_text(child, WRAP_AT - 24)
        elif isinstance(child, QComboBox):
            _fit_combo(child)
        elif isinstance(child, QTabWidget):
            child.setUsesScrollButtons(True)
            child.setElideMode(Qt.ElideNone)
            child.tabBar().setExpanding(False)
            child.tabBar().setMovable(False)
        elif isinstance(child, QSplitter):
            child.setChildrenCollapsible(False)
            child.setHandleWidth(max(5, child.handleWidth()))
        elif isinstance(child, (QTableWidget, QTableView)):
            child.setWordWrap(True)
            child.setTextElideMode(Qt.ElideRight)
            child.setAlternatingRowColors(True)
            child.setSelectionBehavior(QAbstractItemView.SelectRows)
            child.horizontalHeader().setMinimumSectionSize(72)
            child.horizontalHeader().setStretchLastSection(True)
        elif isinstance(child, QGroupBox):
            child.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

    # Layout spacing is normalized only when it is unusually tight. Existing
    # carefully spaced layouts are left alone.
    for layout in widget.findChildren(QLayout):
        if layout.spacing() >= 0 and layout.spacing() < 7:
            layout.setSpacing(8)
        margins = layout.contentsMargins()
        if margins.left() + margins.right() + margins.top() + margins.bottom() < 12:
            layout.setContentsMargins(
                max(6, margins.left()), max(6, margins.top()),
                max(6, margins.right()), max(6, margins.bottom())
            )
        if isinstance(layout, QFormLayout):
            layout.setRowWrapPolicy(QFormLayout.WrapLongRows)
            layout.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

    # Stacked "Caption [field]" rows share one caption width, so their
    # fields start at the same place.
    align_caption_columns(widget)

    # Long toolbar rows wrap onto a second line instead of running off the
    # right edge. Done last so the rows' own spacing is already settled.
    reflow_wide_rows(widget)


def settle_after_interface(widget: QWidget) -> None:
    """Redo the steps an editable interface file can undo.

    A page's ``.ui`` file is applied after the page is polished, and it sets
    each control's wording and sizes back to what the file says. Long button
    labels are wrapped again here, and stacked captions lined up again, so
    an edited (or older) file never brings back a cut-off button or a ragged
    column of fields. Running it twice changes nothing.
    """
    if widget is None:
        return
    for child in widget.findChildren(QAbstractButton):
        if isinstance(child, QPushButton):
            _wrap_button_text(child, WRAP_AT + 30)
        elif isinstance(child, (QCheckBox, QRadioButton)):
            _wrap_button_text(child, WRAP_AT - 24)
    align_caption_columns(widget)


def make_module_scroll_area(widget: QWidget, parent=None) -> QScrollArea:
    """Place a whole module in a vertical viewport without changing its logic."""
    area = QScrollArea(parent)
    area.setObjectName("moduleScrollArea")
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    area.setWidget(widget)
    return area
