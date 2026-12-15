"""Workflows: build an analysis from steps, run it, record it and share it.

The page for catalogue section 11.1. Everything it does is in
core_workflow; this file only lays it out. The tabs follow the order the
work happens in: build the steps, run them, look at where a result came
from, share the run, and come back to a saved workflow or an earlier run.
"""
from __future__ import annotations

import html
import json
import os
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListWidget, QMessageBox, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_workflow as cw
from .ui_tabs import ScrollSplitter, ScrollTabWidget
from .widgets import explain_error

STATE_COLOURS = {
    cw.DONE: "#2e9e5b", cw.CACHED: "#2e7d9e", cw.RUNNING: "#d08a00",
    cw.WAITING: "#8a6d00", cw.FAILED: "#c0392b", cw.CANCELLED: "#7f8c8d",
    cw.SKIPPED: "#7f8c8d", cw.QUEUED: "#7f8c8d",
}

LICENCES = [
    ("No licence stated", "", ""),
    ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/",
     "Creative Commons Attribution 4.0 International"),
    ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/",
     "Creative Commons Zero 1.0 Universal"),
    ("MIT", "https://spdx.org/licenses/MIT", "MIT License"),
]


class _Events(QObject):
    """Carries the runner's events from its thread to the page."""
    event = Signal(dict)
    finished = Signal(object, str)


def _item(text, colour=None):
    item = QTableWidgetItem(str(text))
    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
    if colour:
        item.setForeground(QColor(colour))
    return item


def _table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.verticalHeader().hide()
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


class WorkflowPanel(QWidget):
    """Runs on its own thread, not JobMixin, because a run reports every
    step's state while it goes and can be paused or cancelled."""
    TITLE = "Workflows"

    def __init__(self, shell=None, home=None):
        super().__init__()
        self.shell = shell
        self.home = home
        self.templates = cw.TemplateStore(home)
        self.history = cw.RunHistory(home)
        self.workflow = self.templates.load("RNA-seq quick look")
        self.runner = None
        self.result = None
        self.manifest_path = ""
        self._thread = None
        self._editors = {}
        self._events = _Events()
        self._events.event.connect(self._on_event)
        self._events.finished.connect(self._on_finished)
        self._build()
        self._fill_templates()
        self._refresh_steps()
        self._refresh_history()

    # ------------------------------------------------------------------ layout
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Workflows")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Join analysis steps into a workflow, run it, see where every "
                     "result came from, and share the run so someone else can "
                     "repeat it. Runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._build_tab(), "Build")
        self.tabs.addTab(self._run_tab(), "Run")
        self.tabs.addTab(self._provenance_tab(), "Provenance && re-run")
        self.tabs.addTab(self._share_tab(), "Share")
        self.tabs.addTab(self._history_tab(), "Templates && history")
        root.addWidget(self.tabs, 1)

    # -- Build ----------------------------------------------------------------
    def _build_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        split = ScrollSplitter(Qt.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        about = QGroupBox("Workflow")
        form = QFormLayout(about)
        self.wf_name = QLineEdit()
        self.wf_name.editingFinished.connect(self._name_changed)
        form.addRow("Name", self.wf_name)
        self.wf_template = QComboBox()
        form.addRow("Start from", self.wf_template)
        ll.addWidget(about)
        row = QHBoxLayout()
        load = QPushButton("Use this template")
        load.clicked.connect(self._use_template)
        row.addWidget(load)
        empty = QPushButton("Start empty")
        empty.clicked.connect(self._start_empty)
        row.addWidget(empty)
        row.addStretch(1)
        ll.addLayout(row)

        self.steps = _table(["Step", "Operation", "Takes input from"])
        self.steps.itemSelectionChanged.connect(self._step_selected)
        ll.addWidget(self.steps, 1)

        row = QHBoxLayout()
        self.add_op = QComboBox()
        for op in cw.OPERATIONS.values():
            self.add_op.addItem(op.title, op.name)
        row.addWidget(self.add_op, 1)
        add = QPushButton("Add step")
        add.clicked.connect(self._add_step)
        row.addWidget(add)
        remove = QPushButton("Remove step")
        remove.clicked.connect(self._remove_step)
        row.addWidget(remove)
        ll.addLayout(row)

        row = QHBoxLayout()
        open_file = QPushButton("Open workflow file…")
        open_file.clicked.connect(self._open_workflow)
        row.addWidget(open_file)
        save_file = QPushButton("Save workflow file…")
        save_file.clicked.connect(self._save_workflow)
        row.addWidget(save_file)
        save_tpl = QPushButton("Save as template")
        save_tpl.clicked.connect(self._save_template)
        row.addWidget(save_tpl)
        row.addStretch(1)
        ll.addLayout(row)
        self.problems = QLabel("")
        self.problems.setObjectName("hint")
        self.problems.setWordWrap(True)
        ll.addWidget(self.problems)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.editor_box = QGroupBox("Step settings")
        self.editor_layout = QFormLayout(self.editor_box)
        rl.addWidget(self.editor_box)
        self.op_help = QLabel("Choose a step on the left to change its settings.")
        self.op_help.setObjectName("hint")
        self.op_help.setWordWrap(True)
        rl.addWidget(self.op_help)
        row = QHBoxLayout()
        self.apply_step = QPushButton("Apply to step")
        self.apply_step.setObjectName("primary")
        self.apply_step.clicked.connect(self._apply_step)
        self.apply_step.setEnabled(False)
        row.addWidget(self.apply_step)
        row.addStretch(1)
        rl.addLayout(row)
        rl.addStretch(1)
        split.addWidget(right)
        split.setSizes([520, 480])
        lay.addWidget(split, 1)
        return w

    # -- Run ------------------------------------------------------------------
    def _run_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        budget = QGroupBox("Resources the run may use")
        form = QFormLayout(budget)
        self.cpu = QSpinBox()
        self.cpu.setRange(1, max(1, os.cpu_count() or 1))
        self.cpu.setValue(min(4, os.cpu_count() or 1))
        self.cpu.setToolTip("Steps that do not depend on each other run side by "
                            "side, as long as they fit within this many threads.")
        form.addRow("Processor threads", self.cpu)
        self.memory = QSpinBox()
        self.memory.setRange(64, 262144)
        self.memory.setSingleStep(256)
        self.memory.setValue(2048)
        self.memory.setSuffix(" MB")
        self.memory.setToolTip("Estimated from each step's input size. A step "
                               "larger than this still runs, on its own.")
        form.addRow("Memory", self.memory)
        self.reuse = QCheckBox("Reuse a step's result when its inputs and settings "
                               "have not changed")
        self.reuse.setChecked(True)
        form.addRow("", self.reuse)
        lay.addWidget(budget)

        row = QHBoxLayout()
        self.run_btn = QPushButton("Run workflow")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self.start_run)
        row.addWidget(self.run_btn)
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.clicked.connect(self._pause_resume)
        self.pause_btn.setEnabled(False)
        row.addWidget(self.pause_btn)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self._cancel)
        self.cancel_btn.setEnabled(False)
        row.addWidget(self.cancel_btn)
        row.addStretch(1)
        lay.addLayout(row)
        note = QLabel("Pause and Cancel act between steps: a step that has "
                      "started finishes first. A failed step is tried again as "
                      "many times as its Retries setting allows.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)

        self.run_table = _table(["Step", "State", "Tries", "Seconds", "Rows × columns",
                                 "Message"])
        self.run_table.itemSelectionChanged.connect(self._preview_selected)
        lay.addWidget(self.run_table, 1)
        self.run_status = QLabel("Not run yet.")
        self.run_status.setWordWrap(True)
        lay.addWidget(self.run_status)
        self.preview = _table([""])
        self.preview.setMinimumHeight(160)
        lay.addWidget(self.preview, 1)
        return w

    # -- Provenance -----------------------------------------------------------
    def _provenance_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        row = QHBoxLayout()
        self.manifest_label = QLabel("No run selected.")
        self.manifest_label.setWordWrap(True)
        row.addWidget(self.manifest_label, 1)
        pick = QPushButton("Open a manifest…")
        pick.clicked.connect(self._open_manifest)
        row.addWidget(pick)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Where did this step's result come from?"))
        self.lineage_step = QComboBox()
        self.lineage_step.currentIndexChanged.connect(self._show_lineage)
        row.addWidget(self.lineage_step, 1)
        lay.addLayout(row)
        self.lineage = QTextBrowser()
        self.lineage.setMinimumHeight(180)
        lay.addWidget(self.lineage, 1)

        row = QHBoxLayout()
        self.rerun_btn = QPushButton("Re-run this manifest")
        self.rerun_btn.setObjectName("primary")
        self.rerun_btn.clicked.connect(self._rerun)
        self.rerun_btn.setEnabled(False)
        row.addWidget(self.rerun_btn)
        edit = QPushButton("Open its workflow in Build")
        edit.clicked.connect(self._manifest_to_build)
        row.addWidget(edit)
        row.addStretch(1)
        lay.addLayout(row)
        note = QLabel("A re-run reuses every step whose operation, settings and "
                      "inputs are unchanged, and runs the rest. An input file "
                      "whose SHA-256 differs from the recorded one is reported.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)
        return w

    # -- Share ----------------------------------------------------------------
    def _share_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        self.share_label = QLabel("Run a workflow or open a manifest first.")
        self.share_label.setWordWrap(True)
        lay.addWidget(self.share_label)

        bundle = QGroupBox("Reproducibility bundle (.zip)")
        bl = QVBoxLayout(bundle)
        self.include_inputs = QCheckBox("Include the input files (up to 200 MB each)")
        bl.addWidget(self.include_inputs)
        row = QHBoxLayout()
        self.bundle_btn = QPushButton("Write bundle…")
        self.bundle_btn.setObjectName("primary")
        self.bundle_btn.clicked.connect(self._write_bundle)
        row.addWidget(self.bundle_btn)
        row.addStretch(1)
        bl.addLayout(row)
        hint = QLabel("Holds the workflow, manifest, provenance, every step's "
                      "table, the software versions and a README on re-running it.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        bl.addWidget(hint)
        lay.addWidget(bundle)

        crate = QGroupBox("FAIR research package (RO-Crate 1.1)")
        form = QFormLayout(crate)
        self.crate_author = QLineEdit()
        self.crate_author.setPlaceholderText("Optional")
        form.addRow("Author", self.crate_author)
        self.crate_licence = QComboBox()
        for name, _url, _full in LICENCES:
            self.crate_licence.addItem(name)
        form.addRow("Licence", self.crate_licence)
        self.crate_btn = QPushButton("Write RO-Crate folder…")
        self.crate_btn.setObjectName("primary")
        self.crate_btn.clicked.connect(self._write_crate)
        form.addRow("", self.crate_btn)
        lay.addWidget(crate)
        self.share_out = QTextBrowser()
        self.share_out.setMinimumHeight(120)
        lay.addWidget(self.share_out, 1)
        return w

    # -- Templates & history ---------------------------------------------------
    def _history_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        tpl = QGroupBox("Templates")
        tl = QVBoxLayout(tpl)
        self.template_list = QListWidget()
        self.template_list.setMaximumHeight(140)
        tl.addWidget(self.template_list)
        row = QHBoxLayout()
        open_tpl = QPushButton("Open in Build")
        open_tpl.setObjectName("primary")
        open_tpl.clicked.connect(self._open_listed_template)
        row.addWidget(open_tpl)
        delete = QPushButton("Delete template")
        delete.clicked.connect(self._delete_template)
        row.addWidget(delete)
        row.addStretch(1)
        tl.addLayout(row)
        lay.addWidget(tpl)

        runs = QGroupBox("Earlier runs on this computer")
        rl = QVBoxLayout(runs)
        self.history_table = _table(["Run", "Workflow", "Status", "Started", "Steps",
                                     "Reused"])
        rl.addWidget(self.history_table, 1)
        row = QHBoxLayout()
        open_run = QPushButton("Open run")
        open_run.clicked.connect(self._open_history_run)
        row.addWidget(open_run)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self._refresh_history)
        row.addWidget(refresh)
        clear = QPushButton("Clear reusable results")
        clear.setToolTip("Deletes the stored step results that re-runs reuse. "
                         "The runs and their manifests stay.")
        clear.clicked.connect(self._clear_cache)
        row.addWidget(clear)
        row.addStretch(1)
        rl.addLayout(row)
        lay.addWidget(runs, 1)
        return w

    # ------------------------------------------------------------------ build
    def _fill_templates(self):
        names = self.templates.names()
        self.wf_template.clear()
        self.wf_template.addItems(names)
        if hasattr(self, "template_list"):   # built after the Build tab
            self.template_list.clear()
            self.template_list.addItems(names)

    def _use_template(self):
        self.set_workflow(self.templates.load(self.wf_template.currentText()))

    def _start_empty(self):
        self.set_workflow(cw.Workflow("Untitled workflow"))

    def set_workflow(self, workflow: cw.Workflow):
        self.workflow = workflow
        self._refresh_steps()

    def load_example(self, counts_path: str):
        """The RNA-seq template pointed at a count table, ready to run."""
        wf = self.templates.load("RNA-seq quick look")
        wf.step("counts").params["path"] = counts_path
        wf.step("de").params.update(
            sample_groups="control,control,control,treated,treated,treated",
            group_a="control", group_b="treated")
        self.set_workflow(wf)

    def _name_changed(self):
        self.workflow.name = self.wf_name.text().strip() or "Untitled workflow"

    def _refresh_steps(self, select: str = ""):
        self.wf_name.setText(self.workflow.name)
        self.steps.setRowCount(len(self.workflow.steps))
        for r, s in enumerate(self.workflow.steps):
            self.steps.setItem(r, 0, _item(s.id))
            self.steps.setItem(r, 1, _item(cw.OPERATIONS[s.operation].title
                                           if s.operation in cw.OPERATIONS
                                           else s.operation))
            self.steps.setItem(r, 2, _item(", ".join(s.inputs) or "a file"
                                           if s.operation == "read_table"
                                           else ", ".join(s.inputs)))
            if s.id == select:
                self.steps.selectRow(r)
        problems = self.workflow.validate()
        self.problems.setText("Ready to run." if not problems else
                              "Before it can run: " + "; ".join(problems[:4]))
        self._fill_run_table()

    def _selected_step(self):
        rows = self.steps.selectionModel().selectedRows()
        if not rows:
            return None
        return self.workflow.steps[rows[0].row()]

    def _add_step(self):
        name = self.add_op.currentData()
        op = cw.OPERATIONS[name]
        current = self._selected_step()
        source = current.id if current else (self.workflow.steps[-1].id
                                             if self.workflow.steps else "")
        inputs = [source] * op.n_inputs if source and op.n_inputs else []
        step = self.workflow.add(name, inputs)
        self._refresh_steps(select=step.id)

    def _remove_step(self):
        step = self._selected_step()
        if step is None:
            return
        try:
            self.workflow.remove(step.id)
        except cw.WorkflowError as error:
            QMessageBox.information(self, "Workflows", explain_error(error))
            return
        self._refresh_steps()

    def _clear_editor(self):
        while self.editor_layout.rowCount():
            self.editor_layout.removeRow(0)
        self._editors = {}

    def _step_selected(self):
        self._clear_editor()
        step = self._selected_step()
        self.apply_step.setEnabled(step is not None)
        if step is None:
            return
        op = cw.OPERATIONS[step.operation]
        self.editor_box.setTitle(f"{step.id}: {op.title}")
        self.op_help.setText(op.description)
        ident = QLineEdit(step.id)
        self.editor_layout.addRow("Step name", ident)
        self._editors["__id__"] = ident
        if op.n_inputs:
            src = QLineEdit(", ".join(step.inputs))
            src.setToolTip(f"Names of the {op.n_inputs} step(s) whose table this "
                           f"step reads, comma-separated.")
            self.editor_layout.addRow("Input from", src)
            self._editors["__inputs__"] = src
        for p in op.params:
            value = step.params.get(p.key, p.default)
            if p.kind == "choice":
                ed = QComboBox()
                ed.addItems(list(p.choices))
                ed.setCurrentText(str(value))
            elif p.kind == "integer":
                ed = QSpinBox()
                ed.setRange(0, 10_000_000)
                ed.setValue(int(float(value or 0)))
            elif p.kind == "number":
                ed = QDoubleSpinBox()
                ed.setRange(-1e12, 1e12)
                ed.setDecimals(6)
                ed.setValue(float(value or 0))
            elif p.kind == "path":
                ed = QWidget()
                row = QHBoxLayout(ed)
                row.setContentsMargins(0, 0, 0, 0)
                line = QLineEdit(str(value))
                row.addWidget(line, 1)
                browse = QPushButton("Browse…")
                writes = op.writes_file == p.key
                browse.clicked.connect(lambda _=False, l=line, wr=writes:
                                       self._browse(l, wr))
                row.addWidget(browse)
                ed.line = line
            else:
                ed = QLineEdit(str(value))
            if p.help:
                ed.setToolTip(p.help)
            self.editor_layout.addRow(p.key.replace("_", " ").capitalize(), ed)
            self._editors[p.key] = ed
        retries = QSpinBox()
        retries.setRange(0, 5)
        retries.setValue(step.retries)
        retries.setToolTip("How many times to try again if this step fails.")
        self.editor_layout.addRow("Retries", retries)
        self._editors["__retries__"] = retries

    def _browse(self, line: QLineEdit, writes: bool):
        if writes:
            path, _ = QFileDialog.getSaveFileName(self, "Write table to", line.text(),
                                                  "Tables (*.csv *.tsv)")
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Read table", line.text(),
                                                  "Tables (*.csv *.tsv *.txt)")
        if path:
            line.setText(path)

    def _apply_step(self):
        step = self._selected_step()
        if step is None:
            return
        op = cw.OPERATIONS[step.operation]
        new_id = self._editors["__id__"].text().strip()
        if new_id != step.id:
            if any(s.id == new_id for s in self.workflow.steps):
                QMessageBox.information(self, "Workflows",
                                        f"There is already a step called {new_id}.")
                return
            for s in self.workflow.steps:
                s.inputs = [new_id if i == step.id else i for i in s.inputs]
            step.id = new_id
        if "__inputs__" in self._editors:
            step.inputs = [x.strip() for x in
                           self._editors["__inputs__"].text().split(",") if x.strip()]
        for p in op.params:
            ed = self._editors[p.key]
            if isinstance(ed, QComboBox):
                step.params[p.key] = ed.currentText()
            elif isinstance(ed, (QSpinBox, QDoubleSpinBox)):
                step.params[p.key] = ed.value()
            elif hasattr(ed, "line"):
                step.params[p.key] = ed.line.text().strip()
            else:
                step.params[p.key] = ed.text().strip()
        step.retries = self._editors["__retries__"].value()
        self._refresh_steps(select=step.id)

    def _open_workflow(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open workflow", "",
                                              "Workflow (*.json)")
        if not path:
            return
        try:
            self.set_workflow(cw.Workflow.load(path))
        except (OSError, ValueError, KeyError) as error:
            QMessageBox.warning(self, "Workflows", f"Could not open it: {explain_error(error)}")

    def _save_workflow(self):
        self._name_changed()
        path, _ = QFileDialog.getSaveFileName(self, "Save workflow",
                                              f"{self.workflow.name}.json",
                                              "Workflow (*.json)")
        if path:
            self.workflow.save(path)

    def _save_template(self):
        self._name_changed()
        try:
            self.templates.save(self.workflow)
        except cw.WorkflowError as error:
            QMessageBox.information(self, "Workflows", explain_error(error))
            return
        self._fill_templates()
        self.wf_template.setCurrentText(self.workflow.name)

    # -------------------------------------------------------------------- run
    def _fill_run_table(self, records=None):
        steps = self.workflow.steps if records is None else \
            [self.result.workflow.step(i) for i in self.result.workflow.order()]
        self.run_table.setRowCount(len(steps))
        self._run_rows = {}
        for r, s in enumerate(steps):
            self._run_rows[s.id] = r
            rec = records.get(s.id) if records else None
            self._set_run_row(r, s.id, rec)

    def _set_run_row(self, r, sid, rec):
        state = rec.state if rec else cw.QUEUED
        colour = STATE_COLOURS.get(state)
        self.run_table.setItem(r, 0, _item(sid))
        self.run_table.setItem(r, 1, _item(state, colour))
        self.run_table.setItem(r, 2, _item(rec.attempts if rec else 0))
        self.run_table.setItem(r, 3, _item(f"{rec.duration:.2f}" if rec and rec.duration
                                           else ""))
        self.run_table.setItem(r, 4, _item(f"{rec.rows} × {rec.columns}"
                                           if rec and rec.output else ""))
        self.run_table.setItem(r, 5, _item(rec.error if rec else ""))

    def start_run(self):
        self._name_changed()
        problems = self.workflow.validate()
        if problems:
            QMessageBox.information(self, "Workflows",
                                    "Before it can run:\n" + "\n".join(problems))
            return
        try:
            self.runner = cw.Runner(self.workflow, home=self.home,
                                    cpu_budget=self.cpu.value(),
                                    memory_budget_mb=self.memory.value(),
                                    reuse=self.reuse.isChecked(),
                                    on_event=self._events.event.emit)
        except cw.WorkflowError as error:
            QMessageBox.information(self, "Workflows", explain_error(error))
            return
        self._launch(self.runner.run)

    def _launch(self, job):
        self.run_btn.setEnabled(False)
        self.rerun_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.pause_btn.setText("Pause")
        self.cancel_btn.setEnabled(True)
        self.run_status.setText("Running…")
        self.tabs.setCurrentIndex(1)
        if self.shell is not None and hasattr(self.shell, "set_busy"):
            self.shell.set_busy(True, "Running workflow…")

        def work():
            try:
                outcome = job()
                self._events.finished.emit(outcome, "")
            except Exception as error:          # noqa: BLE001 - shown
                self._events.finished.emit(None, explain_error(error))

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def wait(self, timeout: float = 60.0) -> bool:
        """Block until the run thread ends; for tests and scripts."""
        if self._thread is None:
            return True
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _on_event(self, event: dict):
        if event["kind"] == "started" and self.runner and self.runner.result:
            self.result = self.runner.result
            self._fill_run_table(self.result.records)
            return
        sid = event.get("step")
        if sid and self.runner and self.runner.result and sid in self._run_rows:
            self._set_run_row(self._run_rows[sid], sid, self.runner.result.records[sid])
        if event["kind"] == "paused":
            self.run_status.setText("Paused: no new step starts until you resume.")
        elif event["kind"] == "resumed":
            self.run_status.setText("Running…")
        elif event["kind"] == "cancelling":
            self.run_status.setText("Cancelling: waiting for the running step to finish.")
        elif event["kind"] == "retry":
            self.run_status.setText(f"{sid} failed and is being tried again: "
                                    f"{event.get('error', '')}")

    def _on_finished(self, outcome, error: str):
        self.run_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        if self.shell is not None and hasattr(self.shell, "set_busy"):
            self.shell.set_busy(False)
        if error:
            self.run_status.setText(f"The run stopped: {error}")
            return
        result, warnings = outcome if isinstance(outcome, tuple) else (outcome, [])
        self.result = result
        self._fill_run_table(result.records)
        counts = {}
        for rec in result.records.values():
            counts[rec.state] = counts.get(rec.state, 0) + 1
        summary = ", ".join(f"{n} {state}" for state, n in counts.items())
        text = f"Run {result.run_id}: {result.status} ({summary})."
        if warnings:
            text += " " + " ".join(warnings)
        self.run_status.setText(text)
        self.load_manifest(result.manifest_path)
        self._refresh_history()

    def _pause_resume(self):
        if not self.runner:
            return
        if self.runner.paused:
            self.runner.resume()
            self.pause_btn.setText("Pause")
        else:
            self.runner.pause()
            self.pause_btn.setText("Resume")

    def _cancel(self):
        if self.runner:
            self.runner.cancel()
            self.pause_btn.setEnabled(False)

    def _preview_selected(self):
        rows = self.run_table.selectionModel().selectedRows()
        if not rows or not self.result:
            return
        sid = self.run_table.item(rows[0].row(), 0).text()
        rec = self.result.records.get(sid)
        if not rec or not rec.output:
            return
        frame = self.result.output(sid).reset_index().head(200)
        self.preview.clear()
        self.preview.setColumnCount(len(frame.columns))
        self.preview.setHorizontalHeaderLabels([str(c) for c in frame.columns])
        self.preview.setRowCount(len(frame))
        for r in range(len(frame)):
            for c in range(len(frame.columns)):
                v = frame.iat[r, c]
                self.preview.setItem(r, c, _item(f"{v:.4g}" if isinstance(v, float)
                                                 else v))

    # ------------------------------------------------------------- provenance
    def _open_manifest(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open manifest", "",
                                              "Manifest (manifest.json *.json)")
        if path:
            self.load_manifest(path)

    def load_manifest(self, path: str):
        try:
            manifest = cw.load_manifest(path)
        except (OSError, ValueError, cw.WorkflowError) as error:
            QMessageBox.warning(self, "Workflows", f"Not a manifest: {explain_error(error)}")
            return
        self.manifest_path = path
        self._manifest = manifest
        text = (f"{manifest['workflow']['name']}, run {manifest['run_id']}, "
                f"{manifest['status']}, started {manifest['started']}.")
        self.manifest_label.setText(text)
        self.share_label.setText("Sharing " + text)
        self.lineage_step.blockSignals(True)
        self.lineage_step.clear()
        for s in manifest["steps"]:
            self.lineage_step.addItem(s["id"])
        self.lineage_step.blockSignals(False)
        self.rerun_btn.setEnabled(True)
        self._show_lineage()

    def _show_lineage(self):
        if not getattr(self, "_manifest", None):
            return
        sid = self.lineage_step.currentText()
        if not sid:
            return
        esc = html.escape
        step = next(s for s in self._manifest["steps"] if s["id"] == sid)
        files = {f["path"]: f for f in self._manifest.get("input_files", [])}
        head = f"<b>{esc(sid)}</b>: {esc(step['operation_title'])}, {esc(step['state'])}"
        if step["output_csv"]:
            head += f", {step['rows']} × {step['columns']}"
        lines = [head, "Settings: " + esc(json.dumps(step["params"], sort_keys=True))]
        if step["output_sha256"]:
            lines.append(f"Result SHA-256: <code>{esc(step['output_sha256'])}</code>")
        lines.append("<b>Came from</b>, nearest first:")
        for entry in cw.lineage(self._manifest, sid) or ["nothing: it reads no input"]:
            if entry.startswith("file "):
                sha = files.get(entry[5:], {}).get("sha256", "")
                entry += f" (SHA-256 {sha[:16]}…)" if sha else ""
            lines.append("&nbsp;&nbsp;• " + esc(entry))
        sw = self._manifest["software"]
        lines.append("<b>Software</b>: " + esc(", ".join(
            f"{k} {v}" for k, v in sw.items() if k != "platform")))
        self.lineage.setHtml("<br>".join(lines))

    def _rerun(self):
        if not self.manifest_path:
            return
        try:
            workflow, warnings = cw.prepare_rerun(self.manifest_path)
            self.runner = cw.Runner(workflow, home=self.home,
                                    cpu_budget=self.cpu.value(),
                                    memory_budget_mb=self.memory.value(),
                                    on_event=self._events.event.emit)
        except (cw.WorkflowError, OSError, ValueError) as error:
            QMessageBox.warning(self, "Workflows", f"Could not re-run it: {explain_error(error)}")
            return
        self.workflow = workflow
        self._refresh_steps()
        runner = self.runner
        self._launch(lambda: (runner.run(), warnings))

    def _manifest_to_build(self):
        if getattr(self, "_manifest", None):
            self.set_workflow(cw.Workflow.from_dict(self._manifest["workflow"]))
            self.tabs.setCurrentIndex(0)

    # ------------------------------------------------------------------ share
    def _need_manifest(self) -> bool:
        if not self.manifest_path:
            QMessageBox.information(self, "Workflows",
                                    "Run a workflow or open a manifest first.")
            return False
        return True

    def _write_bundle(self):
        if not self._need_manifest():
            return
        run_id = self._manifest["run_id"]
        path, _ = QFileDialog.getSaveFileName(self, "Write bundle",
                                              f"{run_id}-bundle.zip", "Zip (*.zip)")
        if path:
            self.write_bundle_to(path)

    def write_bundle_to(self, path: str) -> str:
        out = cw.write_bundle(self.manifest_path, path,
                              include_inputs=self.include_inputs.isChecked())
        self.share_out.setPlainText(f"Bundle written: {out}")
        return out

    def _write_crate(self):
        if not self._need_manifest():
            return
        folder = QFileDialog.getExistingDirectory(self, "Folder for the RO-Crate")
        if folder:
            self.write_crate_to(os.path.join(folder, f"{self._manifest['run_id']}-crate"))

    def write_crate_to(self, folder: str) -> str:
        _name, url, full = LICENCES[self.crate_licence.currentIndex()]
        out = cw.write_ro_crate(self.manifest_path, folder,
                                include_inputs=self.include_inputs.isChecked(),
                                license_url=url, license_name=full,
                                author=self.crate_author.text().strip())
        self.share_out.setPlainText(f"RO-Crate written: {out}")
        return out

    # ---------------------------------------------------------------- history
    def _open_listed_template(self):
        item = self.template_list.currentItem()
        if item:
            self.set_workflow(self.templates.load(item.text()))
            self.tabs.setCurrentIndex(0)

    def _delete_template(self):
        item = self.template_list.currentItem()
        if not item:
            return
        try:
            self.templates.delete(item.text())
        except cw.WorkflowError as error:
            QMessageBox.information(self, "Workflows", explain_error(error))
            return
        self._fill_templates()

    def _refresh_history(self):
        runs = self.history.runs()
        self._history_rows = runs
        self.history_table.setRowCount(len(runs))
        for r, run in enumerate(runs):
            values = [run["run_id"], run["name"], run["status"], run["started"],
                      run["steps"], run["reused"]]
            for c, v in enumerate(values):
                self.history_table.setItem(
                    r, c, _item(v, STATE_COLOURS.get(run["status"]) if c == 2 else None))

    def _open_history_run(self):
        rows = self.history_table.selectionModel().selectedRows()
        if not rows:
            return
        self.load_manifest(self._history_rows[rows[0].row()]["manifest"])
        self.tabs.setCurrentIndex(2)

    def _clear_cache(self):
        n = self.history.clear_cache()
        QMessageBox.information(self, "Workflows",
                                f"Removed {n} stored step result(s). The next run "
                                f"of each step will calculate it again.")
