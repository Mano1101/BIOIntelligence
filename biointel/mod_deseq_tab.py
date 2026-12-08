"""The DESeq2 tab of the Transcriptomics module.

Kept in its own file because PyDESeq2 is optional: the tab exists either way and
says what is missing rather than failing when the button is pressed.
"""
from __future__ import annotations

import importlib.util
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)
from .ui_tabs import ScrollSplitter

from . import core_deseq


def have_pydeseq2() -> bool:
    try:
        return importlib.util.find_spec("pydeseq2") is not None
    except Exception:
        return False


class DeseqTab(QWidget):
    """Owns its widgets; the parent panel supplies run_job and the shell."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.shell = panel.shell
        self.result = None
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        if not have_pydeseq2():
            warn = QLabel("PyDESeq2 is not installed, so this tab cannot run. Install it "
                          "with:  pip install pydeseq2    — the rest of the module, "
                          "including the simpler differential-expression tab, works "
                          "without it.")
            warn.setWordWrap(True)
            warn.setStyleSheet("background:#4a2d10; color:#ffcf8a; border:1px solid #7a4a16;"
                               "border-radius:6px; padding:9px;")
            lay.addWidget(warn)

        split = ScrollSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 8, 8, 0)

        for label, attr in (("Raw count matrix CSV — features in rows, samples in columns",
                             "counts"),
                            ("Sample metadata CSV — must have a sample_id column", "meta")):
            ll.addWidget(QLabel(f"<b>{label}</b>"))
            row = QHBoxLayout()
            edit = QLineEdit()
            setattr(self, attr, edit)
            row.addWidget(edit, 1)
            btn = QPushButton("Browse…")
            btn.clicked.connect(lambda _=False, e=edit: self._pick(e))
            row.addWidget(btn)
            ll.addLayout(row)

        ll.addWidget(QLabel("<b>Design</b>"))
        row = QHBoxLayout()
        self.design = QLineEdit("~condition")
        self.design.setToolTip("Additive categorical factors only, e.g. ~batch+condition")
        row.addWidget(self.design, 1)
        self.btn_levels = QPushButton("Read levels")
        self.btn_levels.clicked.connect(self.read_levels)
        row.addWidget(self.btn_levels)
        ll.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Contrast factor"))
        self.factor = QComboBox(); self.factor.setEditable(True)
        self.factor.currentTextChanged.connect(self._factor_changed)
        row.addWidget(self.factor, 1)
        ll.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Tested"))
        self.tested = QComboBox(); self.tested.setEditable(True)
        row.addWidget(self.tested, 1)
        row.addWidget(QLabel("vs reference"))
        self.reference = QComboBox(); self.reference.setEditable(True)
        row.addWidget(self.reference, 1)
        ll.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Alpha"))
        self.alpha = QDoubleSpinBox()
        self.alpha.setRange(0.001, 0.5); self.alpha.setSingleStep(0.01)
        self.alpha.setDecimals(3); self.alpha.setValue(0.05)
        row.addWidget(self.alpha)
        row.addStretch(1)
        ll.addLayout(row)

        self.btn_run = QPushButton("Run DESeq2")
        self.btn_run.setObjectName("primary")
        self.btn_run.setEnabled(have_pydeseq2())
        self.btn_run.clicked.connect(self.run)
        ll.addWidget(self.btn_run)
        self.btn_save = QPushButton("Save results CSV")
        self.btn_save.setEnabled(False)
        self.btn_save.clicked.connect(self.save)
        ll.addWidget(self.btn_save)
        ll.addStretch(1)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 8, 0, 0)
        self.summary = QLabel("No run yet.")
        self.summary.setObjectName("hint")
        self.summary.setWordWrap(True)
        rl.addWidget(self.summary)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Feature", "Base mean", "log2 FC", "lfcSE", "p", "p adjusted"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        rl.addWidget(self.table, 1)
        self.notes = QTextBrowser()
        self.notes.setMaximumHeight(150)
        self.notes.setHtml(self._notes_html())
        rl.addWidget(self.notes)
        split.addWidget(right)
        split.setSizes([460, 900])
        lay.addWidget(split)

    def _pick(self, edit):
        path, _ = QFileDialog.getOpenFileName(self, "Choose CSV", "", "CSV (*.csv)")
        if path:
            edit.setText(path)

    # --------------------------------------------------------------- levels
    def read_levels(self):
        """Fill the factor and level boxes from the metadata file."""
        path = self.meta.text().strip()
        if not os.path.isfile(path):
            QMessageBox.information(self, "DESeq2", "Choose the metadata CSV first.")
            return
        try:
            import pandas as pd
            meta = pd.read_csv(path, dtype=str)
        except Exception as exc:
            QMessageBox.warning(self, "DESeq2", f"Could not read the metadata CSV:\n{exc}")
            return
        self._meta = meta
        cols = [c for c in meta.columns if c != "sample_id"]
        self.factor.clear()
        self.factor.addItems(cols)
        if cols:
            self._factor_changed(cols[0])

    def _factor_changed(self, name):
        meta = getattr(self, "_meta", None)
        if meta is None or name not in meta.columns:
            return
        levels = sorted(set(meta[name].dropna().astype(str)))
        for box in (self.tested, self.reference):
            box.clear()
            box.addItems(levels)
        if len(levels) >= 2:
            self.tested.setCurrentText(levels[-1])
            self.reference.setCurrentText(levels[0])

    # ------------------------------------------------------------------ run
    def run(self):
        self.panel.run_job(
            core_deseq.run_deseq2,
            (self.counts.text().strip(), self.meta.text().strip(), self.design.text().strip(),
             self.factor.currentText().strip(), self.tested.currentText().strip(),
             self.reference.currentText().strip(), self.alpha.value(), 1),
            self._done, "Fitting the negative-binomial model...", (self.btn_run,))

    def _done(self, res):
        self.result = res
        c = res["contrast"]
        sig = [r for r in res["results"]
               if r["adjusted_p_value"] is not None and r["adjusted_p_value"] < res["alpha"]]
        self.summary.setText(
            f"<b>{len(sig)} of {res['features_tested']} features</b> below adjusted "
            f"p &lt; {res['alpha']} for <b>{c['tested_level']} vs {c['reference_level']}</b> "
            f"in {res['design_formula']}.<br>"
            f"{res['sample_count']} samples, {res['features_filtered_low_count']} features "
            f"dropped below 10 total reads, "
            f"{res['minimum_replicates_per_contrast_level']} replicates in the smaller group. "
            f"{res['engine']} {res['engine_version']}.")
        rows = res["results"][:3000]
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            def fmt(v, p=3):
                return "—" if v is None else (f"{v:.{p}g}")
            cells = [row["feature"], fmt(row["base_mean"], 4), fmt(row["log2_fold_change"], 4),
                     fmt(row["log2_fold_change_se"], 3), fmt(row["p_value"], 3),
                     fmt(row["adjusted_p_value"], 3)]
            for col, text in enumerate(cells):
                self.table.setItem(r, col, QTableWidgetItem(text))
        self.btn_save.setEnabled(True)
        self.notes.setHtml(self._notes_html() +
                           f"<p><b>This run:</b> {res['method']}</p>"
                           f"<p><b>Limits:</b> {res['limitations']}</p>")
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Transcriptomics", f"DESeq2 {c['tested_level']} vs {c['reference_level']}",
                subject=res["design_formula"],
                params={"design": res["design_formula"], "contrast": c,
                        "alpha": res["alpha"]},
                result={"features_tested": res["features_tested"], "significant": len(sig),
                        "top": res["results"][:50], "method": res["method"],
                        "limitations": res["limitations"]},
                provenance=f"{res['engine']} {res['engine_version']}")
            self.shell.refresh_history()

    def save(self):
        if not self.result or not self.shell:
            return
        path = self.shell.ask_save("deseq2_results.csv", "CSV (*.csv)")
        if not path:
            return
        import csv
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["feature", "base_mean", "log2_fold_change", "log2_fold_change_se",
                        "wald_statistic", "p_value", "adjusted_p_value"])
            for r in self.result["results"]:
                w.writerow([r["feature"], r["base_mean"], r["log2_fold_change"],
                            r["log2_fold_change_se"], r["wald_statistic"],
                            r["p_value"], r["adjusted_p_value"]])
        self.shell.saved(path, "DESeq2 results")

    @staticmethod
    def _notes_html() -> str:
        return """
<p><b>What this is.</b> PyDESeq2: size-factor normalisation, dispersion estimation and
shrinkage, a Wald test per feature, Cook's filtering and independent filtering, with
Benjamini-Hochberg adjusted p-values. It needs <b>raw integer counts</b> — TPM, FPKM, CPM
or anything already normalised is rejected, not silently accepted.</p>
<p><b>What it is not.</b> PyDESeq2 is a reimplementation of R's DESeq2 and can differ from
it numerically and in features. Only additive categorical designs are offered here
(<code>~batch+condition</code>); interactions, continuous covariates, paired designs and
custom contrast vectors are not. The low-count filter is a plain total-count threshold, not
<code>filterByExpr</code>.</p>
<p>An adjusted p-value below your alpha means the model found a difference it does not
attribute to chance given your design. It does not mean the difference is large, real in
another cohort, or biologically meaningful — and it cannot rescue a confounded design.</p>
"""
