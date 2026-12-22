"""What this project holds: its sequences, its analyses and its files.

This was the one part of the Home page that existed nowhere else. Home was
the previous interface's front page and the application now opens on
Overview, so the two were two front pages for the same application -- but
the shell writes the project's saved sequences, its analysis history and
its files straight into the tables below, so deleting the page would have
deleted the only record of them along with it.

The block moved here instead, and Overview shows it under the module cards,
beside the counters that were already there and said how many of each there
were without ever saying which.
"""
from __future__ import annotations

from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton, QSizePolicy,
                               QTableWidget, QVBoxLayout)

from .ui_tabs import ScrollTabWidget


class ProjectRecord(QFrame):
    """The project's own contents, as three tables."""

    def __init__(self, shell=None):
        super().__init__()
        self.shell = shell
        self.setObjectName("group")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(8)

        head = QHBoxLayout()
        title = QLabel("This project")
        title.setObjectName("groupTitle")
        head.addWidget(title)
        head.addStretch(1)
        self.status_label = QLabel()
        self.status_label.setObjectName("hint")
        head.addWidget(self.status_label)
        button = QPushButton("What is built and what is not  \u2192")
        button.clicked.connect(self._open_status)
        head.addWidget(button)
        lay.addLayout(head)

        self.proj_counts = QLabel("No project open")
        self.proj_counts.setWordWrap(True)
        lay.addWidget(self.proj_counts)

        self.tabs = ScrollTabWidget()
        self.seq_table = QTableWidget(0, 5)
        self.seq_table.setHorizontalHeaderLabels(
            ["Name", "Type", "Length", "Source", "Added"])
        self.seq_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.seq_table.cellDoubleClicked.connect(self._open_sequence)
        self.hist_table = QTableWidget(0, 5)
        self.hist_table.setHorizontalHeaderLabels(
            ["When", "Module", "What", "Subject", "Provenance"])
        self.hist_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.file_table = QTableWidget(0, 3)
        self.file_table.setHorizontalHeaderLabels(["File", "Kind", "Created"])
        self.file_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for table, label in ((self.seq_table, "Sequences"),
                             (self.hist_table, "Analyses"),
                             (self.file_table, "Files")):
            table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            table.setSelectionBehavior(QAbstractItemView.SelectRows)
            table.verticalHeader().hide()
            table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            table.setMinimumHeight(160)
            self.tabs.addTab(table, label)
        lay.addWidget(self.tabs)
        hint = QLabel("Double-click a saved sequence to load it into "
                      "Sequence Analysis.")
        hint.setObjectName("hint")
        lay.addWidget(hint)

    def focus(self, tab: int = 0):
        """Show one of the three tabs."""
        self.tabs.setCurrentIndex(tab)

    def _open_status(self):
        from . import shell as shell_mod
        if self.shell:
            self.shell.go(shell_mod.PAGE_STATUS)

    def _open_sequence(self, row, column):
        if self.shell:
            self.shell._open_saved_sequence(row, column)
