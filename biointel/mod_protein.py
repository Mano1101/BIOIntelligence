"""MODULE 04 — Protein sequence analysis and structural biology hand-off."""
from __future__ import annotations

import html
import json
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel,
                               QMessageBox, QPlainTextEdit,
    QPushButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
    QTextBrowser, QVBoxLayout, QWidget, QHeaderView, QLineEdit)
from . import core_interpro, core_protein as cp
from . import core_sequence_watermark as watermark
from .widgets import Plot, explain_error
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class ProteinPanel(QWidget):
    TITLE = "Protein Analysis"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.result = None
        self.batch_rows = []
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        title = QLabel("Protein Analysis")
        title.setObjectName("h1")
        root.addWidget(title)
        hint = QLabel("Sequence-derived physicochemical properties, amino-acid composition, hydropathy and motif scanning. Use Structure for 3D models and confidence analysis.")
        hint.setObjectName("hint"); hint.setWordWrap(True); root.addWidget(hint)
        split = ScrollSplitter(Qt.Horizontal)
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 8, 8, 0)
        ll.addWidget(QLabel("Protein sequence (FASTA or plain sequence)"))
        self.name = QPlainTextEdit(); self.name.setMaximumHeight(70); self.name.setPlaceholderText("Optional protein name / accession"); ll.addWidget(self.name)
        self.seq = QPlainTextEdit(); self.seq.setPlaceholderText(">P04637 TP53\nMEEPQSDPSVEPPLSQETF...\nPaste a protein FASTA sequence here"); self.seq.setStyleSheet("font-family: Consolas, monospace;"); ll.addWidget(self.seq, 1)
        row = QHBoxLayout()
        load = QPushButton("Load FASTA..."); load.clicked.connect(self.load_fasta); row.addWidget(load)
        self.window = QSpinBox(); self.window.setRange(3, 101); self.window.setSingleStep(2); self.window.setValue(19); row.addWidget(QLabel("Hydropathy window")); row.addWidget(self.window)
        ll.addLayout(row)
        run = QPushButton("Analyse protein"); run.setObjectName("primary"); run.clicked.connect(self.analyse); ll.addWidget(run)
        batch = QPushButton("Analyse all FASTA records"); batch.clicked.connect(self.analyse_batch); ll.addWidget(batch)
        export = QPushButton("Export batch results (CSV)"); export.clicked.connect(self.export_batch); ll.addWidget(export)
        self.tabs = ScrollTabWidget()
        self.properties = QTextBrowser(); self.tabs.addTab(self.properties, "Properties")
        self.comp_plot = Plot(height=3.8); self.tabs.addTab(self.comp_plot, "Amino-acid composition")
        self.hydro_plot = Plot(height=3.8); self.tabs.addTab(self.hydro_plot, "Hydropathy")
        self.motifs = QTableWidget(0, 4); self.motifs.setHorizontalHeaderLabels(["Motif", "Start", "End", "Match"]); self.motifs.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch); self.tabs.addTab(self.motifs, "Motif scan")
        self.batch = QTableWidget(0, 6); self.batch.setHorizontalHeaderLabels(["Protein", "Length", "MW (Da)", "pI", "GRAVY", "Error"]); self.batch.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch); self.batch.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch); self.tabs.addTab(self.batch, "Batch analysis")
        self.tabs.addTab(self._watermark_tab(), "Design provenance")

        self.annotation = QWidget()
        al = QVBoxLayout(self.annotation)
        ar = QHBoxLayout()
        ar.addWidget(QLabel("UniProt accession"))
        self.accession = QLineEdit()
        self.accession.setPlaceholderText("e.g. P04637 (TP53)")
        ar.addWidget(self.accession, 1)
        self.fetch_uniprot_btn = QPushButton("Fetch UniProt")
        self.fetch_uniprot_btn.clicked.connect(self.fetch_uniprot)
        ar.addWidget(self.fetch_uniprot_btn)
        self.fetch_interpro_btn = QPushButton("Fetch InterPro")
        self.fetch_interpro_btn.clicked.connect(self.fetch_interpro)
        ar.addWidget(self.fetch_interpro_btn)
        al.addLayout(ar)
        self.annotation_hint = QLabel("Retrieve curated UniProtKB protein features and InterPro family/domain matches. Internet access is required.")
        self.annotation_hint.setObjectName("hint")
        self.annotation_hint.setWordWrap(True)
        al.addWidget(self.annotation_hint)
        self.annotation_tabs = ScrollTabWidget()
        self.uniprot_table = QTableWidget(0, 5)
        self.uniprot_table.setHorizontalHeaderLabels(["Feature type", "Description", "Start", "End", "Evidence"])
        self.uniprot_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.annotation_tabs.addTab(self.uniprot_table, "UniProt features")
        self.interpro_table = QTableWidget(0, 5)
        self.interpro_table.setHorizontalHeaderLabels(["InterPro accession", "Name", "Type", "Database", "Residue ranges"])
        self.interpro_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.annotation_tabs.addTab(self.interpro_table, "InterPro matches")
        self.functional_table = QTableWidget(0, 4)
        self.functional_table.setHorizontalHeaderLabels(["Category", "Annotation", "GO ID", "Evidence"])
        self.functional_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.annotation_tabs.addTab(self.functional_table, "Functional annotation")
        # --- de-novo signature scan: a sequence with no accession yet
        self.iprscan = QWidget()
        il = QVBoxLayout(self.iprscan)
        il.setContentsMargins(8, 8, 8, 8)
        self.iprscan_hint = QLabel(
            "Scans the sequence in the Properties tab against the InterPro member "
            "databases, for a protein that has no UniProt accession yet. "
            "<b>The sequence and your email are sent to EMBL-EBI</b> — the service "
            "requires a contact address and keeps the job for a limited period. "
            "Nothing is sent until you press Submit.")
        self.iprscan_hint.setObjectName("hint")
        self.iprscan_hint.setWordWrap(True)
        il.addWidget(self.iprscan_hint)
        ir = QHBoxLayout()
        ir.addWidget(QLabel("Contact email"))
        self.iprscan_email = QLineEdit()
        self.iprscan_email.setPlaceholderText("you@institution.edu")
        ir.addWidget(self.iprscan_email, 1)
        ir.addWidget(QLabel("Give up after (s)"))
        self.iprscan_wait = QDoubleSpinBox()
        self.iprscan_wait.setRange(30, 900)
        self.iprscan_wait.setSingleStep(30)
        self.iprscan_wait.setValue(600)
        ir.addWidget(self.iprscan_wait)
        self.iprscan_btn = QPushButton("Submit to InterProScan")
        self.iprscan_btn.clicked.connect(self.run_iprscan)
        ir.addWidget(self.iprscan_btn)
        il.addLayout(ir)
        self.iprscan_table = QTableWidget(0, 7)
        self.iprscan_table.setHorizontalHeaderLabels(
            ["Analysis", "Signature", "Description", "Start", "End", "Score", "InterPro"])
        self.iprscan_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.iprscan_table.verticalHeader().hide()
        il.addWidget(self.iprscan_table, 1)
        self.iprscan_limits = QLabel("")
        self.iprscan_limits.setObjectName("hint")
        self.iprscan_limits.setWordWrap(True)
        il.addWidget(self.iprscan_limits)
        self.annotation_tabs.addTab(self.iprscan, "Signature scan (sequence)")

        self.annotation_summary_view = QTextBrowser()
        self.annotation_tabs.addTab(self.annotation_summary_view, "Record summary")
        al.addWidget(self.annotation_tabs, 1)
        export_ann = QPushButton("Export annotation JSON...")
        export_ann.clicked.connect(self.export_annotation)
        al.addWidget(export_ann)
        self.tabs.addTab(self.annotation, "Domains && PTMs")
        self.uniprot_record = None
        self.iprscan_result = None
        self.interpro_records = None

        split.addWidget(left); split.addWidget(self.tabs); split.setSizes([390, 950]); split.setChildrenCollapsible(False); root.addWidget(split, 1)
        foot = QLabel("Interpretation note: these are sequence-based calculations. They do not measure folding, stability in a cell, expression, solubility, PTMs, signal peptides or transmembrane topology. Use Structure for PDB/mmCIF and predicted structure workflows.")
        foot.setObjectName("hint"); foot.setWordWrap(True); root.addWidget(foot)

    # ------------------------------------------------------ design provenance
    def _watermark_tab(self):
        """Read a SynthID Bio watermark out of a designed protein sequence."""
        page = QWidget()
        lay = QVBoxLayout(page)
        intro = QLabel(
            "Checks whether a protein sequence carries a SynthID Bio "
            "watermark — the mark Google DeepMind's watermarked design models "
            "leave while they are writing a sequence. It answers one question: "
            "does this sequence carry <i>this</i> watermark, with <i>these</i> "
            "keys. It cannot tell you whether a sequence was designed by an AI, "
            "and a score at chance is not evidence that it was not.")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)

        form = QHBoxLayout()
        form.addWidget(QLabel("Watermark keys"))
        self.wm_keys = QLineEdit()
        self.wm_keys.setPlaceholderText(
            "The keys the sequence was generated with, e.g. 0,1,2,3,4,...")
        self.wm_keys.setToolTip(
            "Without the generating keys every sequence scores at chance, so "
            "there is no default that could be right. The number of keys is "
            "the watermark depth.")
        form.addWidget(self.wm_keys, 1)
        form.addWidget(QLabel("n-gram length"))
        self.wm_ngram = QSpinBox()
        self.wm_ngram.setRange(2, 16)
        self.wm_ngram.setValue(4)
        self.wm_ngram.setToolTip(
            "Must match the length used at generation. SynthID Bio's own "
            "sequence examples use 4.")
        form.addWidget(self.wm_ngram)
        lay.addLayout(form)

        actions = QHBoxLayout()
        self.btn_wm_run = QPushButton("Check the sequence box")
        self.btn_wm_run.setObjectName("primary")
        self.btn_wm_run.clicked.connect(self.check_watermark)
        self.btn_wm_file = QPushButton("Check a FASTA file...")
        self.btn_wm_file.clicked.connect(self.check_watermark_file)
        self.btn_wm_export = QPushButton("Export results (CSV)")
        self.btn_wm_export.clicked.connect(self.export_watermark)
        actions.addWidget(self.btn_wm_run)
        actions.addWidget(self.btn_wm_file)
        actions.addWidget(self.btn_wm_export)
        actions.addStretch(1)
        lay.addLayout(actions)

        self.wm_status = QLabel(
            "Paste sequences in the box on the left, give the watermark keys, "
            "and check.")
        self.wm_status.setWordWrap(True)
        self.wm_status.setObjectName("hint")
        lay.addWidget(self.wm_status)

        self.wm_table = QTableWidget(0, 7)
        self.wm_table.setHorizontalHeaderLabels(
            ["Sequence", "Mean g-value", "Expected", "z", "p", "q (FDR)",
             "Reading"])
        self.wm_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        self.wm_table.horizontalHeader().setSectionResizeMode(
            6, QHeaderView.Stretch)
        self.wm_table.setMinimumHeight(200)
        lay.addWidget(self.wm_table, 2)

        self.wm_out = QTextBrowser()
        self.wm_out.setMinimumHeight(150)
        self.wm_out.setHtml(
            "<p style='color:#8899aa'>What the numbers mean, and what they "
            "cannot mean, appear here.</p>")
        lay.addWidget(self.wm_out, 1)
        lay.addWidget(self._watermark_cross_check_row())
        return page

    @staticmethod
    def _watermark_html(report):
        """Render the result with the method, the limits and the sources last."""
        head = {k: v for k, v in report.items()
                if k not in ("method", "limitations", "reference")}
        parts = [f"<pre>{html.escape(json.dumps(head, indent=2, default=str))}</pre>"]
        for key in ("method", "limitations"):
            if report.get(key):
                parts.append(
                    f"<p><b>{key.capitalize()}:</b> "
                    f"{html.escape(str(report[key]))}</p>")
        sources = report.get("reference") or []
        if sources:
            items = "".join(
                "<li><i>" + html.escape(str(entry.get("what", ""))) + "</i>: "
                + html.escape(str(entry.get("citation", "")))
                + (f" doi:{html.escape(str(entry['doi']))}" if entry.get("doi") else "")
                + "</li>" for entry in sources)
            parts.append("<p style='color:#667'><b>Sources</b></p>"
                         f"<ul style='color:#667'>{items}</ul>")
        return "".join(parts)

    def _watermark_cross_check_row(self):
        """Point at a SynthID Bio checkout and score the same file with it.

        The reader here is a reimplementation, checked against the three mean
        g-values that project publishes. Running the original end to end on
        the user's own sequences is the stronger check, and it is the one to
        reach for before a result is relied on. It needs that project's own
        environment -- Python 3.9, PyTorch, JAX and its bundled synthid-text
        package -- which is why it is optional and why the environment is
        chosen here rather than assumed.
        """
        box = QGroupBox("Cross-check with Google DeepMind's own script (optional)")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        checkout_row = QHBoxLayout()
        self.wm_checkout = QLineEdit()
        self.wm_checkout.setPlaceholderText(
            "Folder of a synthidbio checkout, or compute_g_values.py itself")
        browse = QPushButton("Browse")
        browse.clicked.connect(self._pick_synthid_checkout)
        checkout_row.addWidget(self.wm_checkout, 1)
        checkout_row.addWidget(browse)
        form.addRow("SynthID Bio checkout", checkout_row)

        python_row = QHBoxLayout()
        self.wm_python = QLineEdit()
        self.wm_python.setPlaceholderText(
            "Leave empty to use this application's Python")
        self.wm_python.setToolTip(
            "That script needs PyTorch, JAX and its own synthid-text package. "
            "If they live in a separate environment, choose that "
            "environment's Python here.")
        python_browse = QPushButton("Browse")
        python_browse.clicked.connect(
            lambda: self._chem_pick_executable(self.wm_python))
        python_row.addWidget(self.wm_python, 1)
        python_row.addWidget(python_browse)
        form.addRow("Its Python", python_row)

        self.btn_wm_official = QPushButton("Run the official script and compare")
        self.btn_wm_official.clicked.connect(self.cross_check_watermark)
        form.addRow("", self.btn_wm_official)
        return box

    def _pick_synthid_checkout(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Choose the SynthID Bio checkout")
        if isinstance(folder, str) and folder:
            self.wm_checkout.setText(folder)

    def _chem_pick_executable(self, edit):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a Python executable", "", "All files (*)")
        if isinstance(path, str) and path:
            edit.setText(path)

    def cross_check_watermark(self):
        report = getattr(self, "_watermark_report", None)
        if not report:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Check some sequences first.")
            return
        checkout = self.wm_checkout.text().strip()
        if not checkout:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Choose a checkout of https://github.com/google-deepmind/"
                "synthidbio, so the original script can be run over the same "
                "sequences.")
            return
        source = getattr(self, "_watermark_source_file", "")
        if not source:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "The original script reads a file. Use “Check a FASTA "
                "file...” so there is a file on disk for it to read.")
            return
        theirs = watermark.cross_check_with_official_script(
            source, checkout, report["keys"], report["ngram_len"],
            python=self.wm_python.text().strip())
        comparison = watermark.compare_with_official(report, theirs)
        self._watermark_cross_check = {"official": theirs,
                                       "comparison": comparison}
        if not theirs.get("ran"):
            self.wm_status.setText(
                "The original script did not run: "
                + theirs.get("reason", "")
                + (" " + theirs["hint"] if theirs.get("hint") else ""))
        else:
            disagreements = comparison.get("disagreements") or []
            self.wm_status.setText(
                f"Compared {comparison['sequences_compared']} sequence(s) "
                "against the original script: "
                + ("every mean g-value agrees."
                   if not disagreements else
                   "these differ, which is worth understanding before relying "
                   "on either number: " + ", ".join(disagreements)))
        self.wm_out.setHtml(self._watermark_html({
            "official_script": theirs,
            "comparison": comparison,
            "method": comparison.get("method", theirs.get("method", "")),
            "limitations": comparison.get("limitations",
                                          theirs.get("limitations", "")),
            "reference": watermark.reference(),
        }))
        if self.shell:
            self.shell.set_status("Cross-check against the original finished")

    def check_watermark(self):
        self._watermark_source_file = ""
        self._run_watermark(self.seq.toPlainText().strip(), "the sequence box")

    def check_watermark_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a FASTA file", "",
            "FASTA (*.fa *.fasta *.faa *.txt);;All files (*)")
        if isinstance(path, str) and path:
            self._watermark_source_file = path
            self._run_watermark(path, path)

    def _run_watermark(self, source, what):
        if not source:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Paste one or more protein sequences first, or choose a "
                "FASTA file.")
            return
        try:
            keys = watermark.parse_keys(self.wm_keys.text())
            report = watermark.scan(source, keys, self.wm_ngram.value())
        except ValueError as problem:
            QMessageBox.information(self, "BIOINTELLIGENCE", str(problem))
            return
        self._watermark_report = report
        rows = report["sequences"]
        self.wm_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = [row["name"], f"{row['mean_g_value']:.4f}",
                      f"{row['expected_without_watermark']:.2f}",
                      f"{row['z_score']:.2f}", f"{row['p_value']:.3g}",
                      (f"{row['p_value_fdr_adjusted']:.3g}"
                       if "p_value_fdr_adjusted" in row else "—"),
                      row["evidence"]]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.wm_table.setItem(index, column, item)
        strong = report["with_strong_evidence"]
        self.wm_status.setText(
            f"{len(rows)} sequence(s) from {what}, scored with "
            f"{report['key_count']} keys at n={report['ngram_len']}. "
            + (f"Strong evidence of this watermark in: {', '.join(strong)}."
               if strong else
               "No sequence shows strong evidence of this watermark — which "
               "means it is absent or the keys are not the ones it was made "
               "with, not that the sequence is natural.")
            + (f" {len(report['skipped'])} skipped." if report["skipped"] else ""))
        self.wm_out.setHtml(self._watermark_html({
            "keys": report["keys"],
            "ngram_len": report["ngram_len"],
            "multiple_testing": report["multiple_testing"],
            "skipped": report["skipped"],
            "per_sequence": [
                {k: v for k, v in row.items()
                 if k not in ("method", "limitations")} for row in rows],
            "method": report["method"],
            "limitations": report["limitations"],
            "reference": report["reference"],
        }))
        if self.shell and getattr(self.shell, "project", None):
            self.shell.project.log_analysis(
                "Design provenance",
                f"SynthID Bio watermark check: {len(rows)} sequence(s)",
                subject=str(what),
                params={"watermark_keys": report["keys"],
                        "ngram_len": report["ngram_len"],
                        "minimum_shift_called_a_watermark":
                            watermark.MINIMUM_SHIFT},
                result={"sequences": [
                    {"name": row["name"],
                     "mean_g_value": row["mean_g_value"],
                     "p_value": row["p_value"],
                     "evidence": row["evidence"]} for row in rows],
                    "with_strong_evidence": strong},
                provenance=("Read with this application's own implementation "
                            "of the SynthID Bio g-values; see "
                            "THIRD_PARTY_NOTICES.md."))
            self.shell.refresh_history()
        if self.shell:
            self.shell.set_status(
                f"Watermark check: {len(strong)} of {len(rows)} sequences "
                "carry this mark")

    def export_watermark(self):
        report = getattr(self, "_watermark_report", None)
        if not report:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Check some sequences first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the watermark results", "watermark_scores.csv",
            "CSV (*.csv)")
        if not isinstance(path, str) or not path:
            return
        import csv
        fields = ["name", "mean_g_value", "expected_without_watermark",
                  "z_score", "p_value", "p_value_fdr_adjusted", "evidence",
                  "ngram_count", "watermark_depth", "g_value_count",
                  "residues_scored", "repeated_contexts",
                  "repeated_context_fraction", "ngram_len", "key_count"]
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields,
                                    extrasaction="ignore", restval="")
            writer.writeheader()
            writer.writerows(report["sequences"])
        if self.shell:
            self.shell.set_status(f"Watermark results written to {path}")

    def load_fasta(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(self, "Open protein FASTA", "", "FASTA (*.fa *.fasta *.faa *.fas *.txt);;All files (*)")
        else:
            path = path
        if path:
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh: self.seq.setPlainText(fh.read())
            except OSError as exc: QMessageBox.warning(self, "Open FASTA", explain_error(exc))

    def _current(self):
        records = cp.parse_fasta(self.seq.toPlainText())
        if not records: raise ValueError("Enter a protein sequence first.")
        if len(records) > 1: raise ValueError("Multiple FASTA records detected. Use 'Analyse all FASTA records'.")
        return records[0]

    def analyse(self):
        try:
            rec = self._current()
            name = self.name.toPlainText().strip() or rec["name"]
            self.result = cp.analyse_sequence(rec["sequence"], name)
            self._show_result(self.result)
        except ValueError as exc: QMessageBox.warning(self, "Protein analysis", explain_error(exc))

    def _show_result(self, r):
        labels = [("Protein", r["name"]), ("Length", f'{r["length"]:,} aa'),
            ("Molecular weight", f'{r["molecular_weight_da"]:,.3f} Da'), ("Theoretical pI", r["isoelectric_point"]),
            ("GRAVY", r["gravy"]), ("Instability index", r["instability_index"]),
            ("Aliphatic index", r["aliphatic_index"]), ("Aromaticity", r["aromaticity"]),
            ("Extinction coefficient (reduced cysteines)", r["extinction_reduced_m1cm"]),
            ("Extinction coefficient (cystine pairs)", r["extinction_oxidised_m1cm"]),
            ("Net charge at pH 7", r["charge_at_pH7"])]
        body = "".join(f"<tr><th align='left'>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k,v in labels)
        self.properties.setHtml("<h3>Sequence-derived properties</h3><table cellspacing='8'>"+body+"</table><p><i>Calculated using Biopython ProtParam. Extinction coefficient assumes the standard model for Trp/Tyr and cystine.</i></p>")
        aa = r["amino_acid_percent"]
        ax = self.comp_plot.fresh(); xs = list(aa); ax.bar(xs, [aa[x] for x in xs]); ax.set_ylabel("Residues (%)"); ax.set_title("Amino-acid composition"); ax.grid(axis="y", alpha=.25); self.comp_plot.draw_idle()
        profile = cp.hydropathy_profile(r["sequence"], min(self.window.value(), r["length"]))
        ax = self.hydro_plot.fresh(); ax.plot([x["start"] for x in profile], [x["mean_hydropathy"] for x in profile]); ax.axhline(0, color="grey", lw=.8); ax.set_xlabel("Residue position (window start)"); ax.set_ylabel("Mean Kyte-Doolittle score"); ax.set_title("Sliding-window hydropathy"); ax.grid(alpha=.25); self.hydro_plot.draw_idle()
        hits = cp.scan_motifs(r["sequence"]); self.motifs.setRowCount(len(hits))
        for i, hit in enumerate(hits):
            for j, key in enumerate(("motif", "start", "end", "match")): self.motifs.setItem(i,j,QTableWidgetItem(str(hit[key])))
        if not hits: self.motifs.setRowCount(1); self.motifs.setItem(0,0,QTableWidgetItem("No matches in included motif set"))

    def export_batch(self):
        if not self.batch_rows:
            QMessageBox.information(self, "Export", "Run batch analysis first."); return
        path, _ = QFileDialog.getSaveFileName(self, "Export protein results", "protein_analysis.csv", "CSV (*.csv)")
        if path:
            try:
                cp.export_results_csv(self.batch_rows, path)
                QMessageBox.information(self, "Export", f"Saved {len(self.batch_rows)} protein records.")
            except OSError as exc: QMessageBox.warning(self, "Export", explain_error(exc))

    def analyse_batch(self):
        try:
            self.batch_rows = cp.batch_analyse(self.seq.toPlainText())
            if not self.batch_rows: raise ValueError("No FASTA records found.")
            self.batch.setRowCount(len(self.batch_rows))
            for i, r in enumerate(self.batch_rows):
                vals = [r.get("name",""), r.get("length",""), r.get("molecular_weight_da",""), r.get("isoelectric_point",""), r.get("gravy",""), r.get("error","")]
                for j, val in enumerate(vals): self.batch.setItem(i,j,QTableWidgetItem(str(val)))
            self.tabs.setCurrentWidget(self.batch)
        except ValueError as exc: QMessageBox.warning(self, "Batch analysis", explain_error(exc))

    def _render_uniprot(self):
        if not self.uniprot_record:
            return
        record = self.uniprot_record
        rows = record.get("domains", []) + record.get("ptms", []) + record.get("other_features", [])
        self.uniprot_table.setRowCount(len(rows))
        for i, feature in enumerate(rows):
            values = [feature.get("type", ""), feature.get("description", ""),
                      feature.get("start") or "", feature.get("end") or "",
                      feature.get("evidence", "")]
            for j, value in enumerate(values):
                self.uniprot_table.setItem(i, j, QTableWidgetItem(str(value)))
        functional_rows = []
        for item in record.get("functional_comments", []):
            functional_rows.append((item.get("type", ""), item.get("text", "") or
                                    ", ".join(item.get("locations", [])), "", ""))
        for item in record.get("go_terms", []):
            functional_rows.append(("Gene Ontology", item.get("term", ""),
                                    item.get("go_id", ""), item.get("evidence", "")))
        for keyword in record.get("keywords", []):
            functional_rows.append(("Keyword", keyword, "", ""))
        self.functional_table.setRowCount(len(functional_rows))
        for i, values in enumerate(functional_rows):
            for j, value in enumerate(values):
                self.functional_table.setItem(i, j, QTableWidgetItem(str(value)))
        self.annotation_summary_view.setHtml(
            "<h3>UniProtKB record</h3>"
            f"<p><b>Accession:</b> {html.escape(str(record.get('accession','')))}</p>"
            f"<p><b>Protein:</b> {html.escape(str(record.get('protein_name','')))}</p>"
            f"<p><b>Gene:</b> {html.escape(', '.join(record.get('gene_names',[])))}</p>"
            f"<p><b>Organism:</b> {html.escape(str(record.get('organism','')))}</p>"
            f"<p><b>Sequence length:</b> {html.escape(str(record.get('sequence_length','')))} aa</p>"
            f"<p><b>Domain/region features:</b> {len(record.get('domains',[]))}</p>"
            f"<p><b>PTM/processing features:</b> {len(record.get('ptms',[]))}</p>"
            f"<p><b>GO terms:</b> {len(record.get('go_terms',[]))}</p>"
            f"<p><b>Functional comments:</b> {len(record.get('functional_comments',[]))}</p>"
            f"<p><b>Retrieved:</b> {html.escape(str(record.get('retrieved_at','')))}</p>"
            f"<p><a href='{html.escape(str(record.get('url','')), quote=True)}'>Open UniProt record</a></p>"
            "<p><i>Features are database annotations. They are not evidence that the modification "
            "is present in a particular experimental sample.</i></p>"
        )
        self.annotation_hint.setText(
            f"UniProtKB: {len(record.get('domains',[]))} domain/region features, "
            f"{len(record.get('ptms',[]))} PTM/processing features, "
            f"{len(record.get('go_terms',[]))} GO terms."
        )

    def fetch_uniprot(self):
        accession = self.accession.text().strip()
        if not accession:
            QMessageBox.information(self, "UniProt annotation", "Enter a UniProt accession first.")
            return
        self.fetch_uniprot_btn.setEnabled(False)
        try:
            self.uniprot_record = cp.fetch_uniprot_annotation(accession)
            self._render_uniprot()
            if self.shell.project:
                self.shell.project.log_analysis(
                    "Protein Annotation", f"UniProtKB annotation: {self.uniprot_record['accession']}",
                    params={"accession": self.uniprot_record["accession"]},
                    result={"domains": len(self.uniprot_record.get("domains", [])),
                            "ptm_features": len(self.uniprot_record.get("ptms", [])),
                            "go_terms": len(self.uniprot_record.get("go_terms", []))},
                    provenance=f"UniProtKB REST API, retrieved {self.uniprot_record.get('retrieved_at', '')}")
                self.shell.refresh_history()
            self.tabs.setCurrentWidget(self.annotation)
            self.annotation_tabs.setCurrentWidget(self.uniprot_table)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "UniProt annotation", explain_error(exc))
        finally:
            self.fetch_uniprot_btn.setEnabled(True)


    # ------------------------------------------------- InterProScan submission
    def run_iprscan(self):
        """Submit the sequence for signature scanning, after the user says so."""
        sequence = self.seq.toPlainText().strip()
        if not sequence:
            QMessageBox.information(self, "InterProScan", "Enter a protein sequence first.")
            return
        try:
            protein = core_interpro.clean_protein(sequence)
            email = core_interpro.check_email(self.iprscan_email.text())
        except ValueError as exc:
            QMessageBox.warning(self, "InterProScan", explain_error(exc))
            return
        confirm = QMessageBox.question(
            self, "Send this sequence to EMBL-EBI?",
            f"{len(protein)} residues and the address {email} will be sent to the "
            "EMBL-EBI InterProScan service, which keeps the job for a limited "
            "period.\n\nSubmit?")
        if confirm != QMessageBox.Yes:
            return
        self.iprscan_btn.setEnabled(False)
        self.iprscan_limits.setText("Submitted — the queue at EMBL-EBI can take a few minutes.")
        try:
            res = core_interpro.scan_protein_interpro(
                protein, email, max_wait_seconds=int(self.iprscan_wait.value()))
        except (ValueError, RuntimeError, TimeoutError) as exc:
            self.iprscan_limits.setText("")
            QMessageBox.warning(self, "InterProScan", explain_error(exc))
            return
        finally:
            self.iprscan_btn.setEnabled(True)
        self._iprscan_done(res)

    def _iprscan_done(self, res):
        self.iprscan_result = res
        matches = res["matches"]
        self.iprscan_table.setRowCount(len(matches))
        for i, hit in enumerate(matches):
            score = "-" if hit["score"] is None else f"{hit['score']:g}"
            cells = [hit["analysis"], hit["signature_accession"],
                     hit["signature_description"], str(hit["start_1based"]),
                     str(hit["end_1based"]), score,
                     hit["interpro_accession"] or "-"]
            for j, text in enumerate(cells):
                self.iprscan_table.setItem(i, j, QTableWidgetItem(text))
        if not matches:
            self.iprscan_hint.setText(
                f"<b>No signature matched</b> this {res['sequence_length']}-residue "
                "sequence. For a short or unusual protein that is a real answer, not "
                "a failure — but it does not establish that no domain is present.")
        else:
            self.iprscan_hint.setText(
                f"<b>{res['match_count']} signature match(es)</b> across the member "
                f"databases for {res['sequence_length']} residues (job {res['job_id']}).")
        self.iprscan_limits.setText(f"<b>Method.</b> {res['method']} "
                                    f"<b>Limitations.</b> {res['limitations']}")
        self.annotation_tabs.setCurrentWidget(self.iprscan)
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Protein Analysis", f"InterProScan signature scan ({res['match_count']} matches)",
                subject=f"{res['sequence_length']} aa",
                params={"job_id": res["job_id"], "submitted_at_utc": res["submitted_at_utc"]},
                result={"match_count": res["match_count"], "method": res["method"],
                        "limitations": res["limitations"]},
                provenance=res["provenance"])
            self.shell.refresh_history()

    def fetch_interpro(self):
        accession = self.accession.text().strip()
        if not accession:
            QMessageBox.information(self, "InterPro annotation", "Enter a UniProt accession first.")
            return
        self.fetch_interpro_btn.setEnabled(False)
        try:
            self.interpro_records = cp.fetch_interpro_annotation(accession)
            self.interpro_table.setRowCount(len(self.interpro_records))
            for i, record in enumerate(self.interpro_records):
                ranges = ", ".join(
                    f"{x.get('start','?')}-{x.get('end','?')}"
                    for x in record.get("locations", [])
                )
                values = [record.get("accession",""), record.get("name",""),
                          record.get("type",""), record.get("source_database",""), ranges]
                for j, value in enumerate(values):
                    self.interpro_table.setItem(i, j, QTableWidgetItem(str(value)))
            if self.shell.project:
                self.shell.project.log_analysis(
                    "Protein Annotation", f"InterPro annotation: {accession}",
                    params={"accession": accession},
                    result={"matches": len(self.interpro_records)},
                    provenance="InterPro API")
                self.shell.refresh_history()
            self.tabs.setCurrentWidget(self.annotation)
            self.annotation_tabs.setCurrentWidget(self.interpro_table)
            self.annotation_hint.setText(
                f"InterPro returned {len(self.interpro_records)} matches. "
                "Only the first five API pages are retrieved in this version."
            )
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "InterPro annotation", explain_error(exc))
        finally:
            self.fetch_interpro_btn.setEnabled(True)

    def export_annotation(self):
        if not self.uniprot_record and self.interpro_records is None:
            QMessageBox.information(self, "Export annotation", "Fetch UniProt or InterPro annotations first.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export protein annotation", "protein_annotation.json", "JSON (*.json)")
        if path:
            try:
                cp.export_annotation_json(self.uniprot_record or {}, self.interpro_records, path)
                QMessageBox.information(self, "Export annotation", "Annotation JSON exported with source provenance.")
            except OSError as exc:
                QMessageBox.warning(self, "Export annotation", explain_error(exc))

