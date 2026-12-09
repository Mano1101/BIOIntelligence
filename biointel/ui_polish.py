"""Shared responsive layout cleanup for BIOINTELLIGENCE module pages.

Keeps existing scientific workflows intact while preventing clipped labels,
compressed controls and overcrowded tab strips on smaller displays.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QFormLayout, QGroupBox, QLabel, QLayout, QPushButton,
    QScrollArea, QSizePolicy, QSplitter, QTabWidget, QTableView, QTableWidget,
    QWidget,
)


def polish_module(widget: QWidget) -> None:
    """Apply conservative readability rules to a module and its descendants."""
    if widget is None:
        return
    for child in widget.findChildren(QWidget):
        if isinstance(child, QLabel):
            txt = child.text() or ""
            # Short field captions remain compact; explanatory labels can wrap.
            if len(txt) > 34 or "\n" in txt or "<br" in txt.lower():
                child.setWordWrap(True)
                child.setMinimumHeight(max(child.minimumHeight(), 18))
                child.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        elif isinstance(child, QPushButton):
            child.setMinimumHeight(max(child.minimumHeight(), 34))
            child.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
            if len(child.text()) > 28 and not child.toolTip():
                child.setToolTip(child.text().replace("&&", "&"))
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
