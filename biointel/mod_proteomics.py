"""MODULE 06 — quantitative proteomics and PTM analysis."""
from __future__ import annotations

import os
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget, QComboBox, QCheckBox,
    QSpinBox, QAbstractItemView, QHeaderView, QFormLayout, QDoubleSpinBox
)
from . import core_proteomics as pro
from . import core_search as search
from . import core_ptm as ptm
from . import core_ptm_advanced as ptma
from .widgets import Plot, explain_error
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class ProteomicsPanel(QWidget):
    TITLE = "Proteomics"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.protein_df = None
        self.protein_meta = None
        self.protein_matrix = None
        self.protein_results = None
        self.ptm_df = None
        self.ptm_meta = None
        self.ptm_matrix = None
        self.ptm_results = None
        self.search_psms = None
        self.search_params_path = None
        self.search_db_path = None
        self.localized_ptms = None
        self.mapped_ptms = None
        self.advanced_ptm_df = None
        self.advanced_ptm_results = None
        self.advanced_domain_map = None
        self.advanced_kinase_map = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        title = QLabel("Proteomics & Quantitative PTM Analysis")
        title.setObjectName("h1")
        root.addWidget(title)
        hint = QLabel(
            "Import protein or PTM-site abundance matrices, compare experimental groups, "
            "and control multiple testing with Benjamini–Hochberg FDR. Optional mzML import "
            "provides acquisition QC only."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        root.addWidget(hint)
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._quant_tab("protein"), "Protein abundance")
        self.tabs.addTab(self._quant_tab("ptm"), "PTM-site abundance")
        self.tabs.addTab(self._mzml_tab(), "mzML acquisition QC")
        self.tabs.addTab(self._search_tab(), "Peptide identification")
        self.tabs.addTab(self._ptm_localization_tab(), "PTM localization")
        self.tabs.addTab(self._advanced_ptm_tab(), "Advanced PTM impact")
        self.tabs.addTab(self._notes_tab(), "Methods && limitations")
        root.addWidget(self.tabs, 1)

    def _quant_tab(self, kind):
        w = QWidget()
        lay = QVBoxLayout(w)
        controls = QHBoxLayout()
        load = QPushButton("Load quantitative table...")
        load.clicked.connect(lambda: self.load_table(kind))
        controls.addWidget(load)
        demo = QPushButton("Load demo data")
        demo.clicked.connect(lambda: self.load_demo(kind))
        controls.addWidget(demo)
        controls.addStretch(1)
        lay.addLayout(controls)

        self._widgets = getattr(self, "_widgets", {})
        cfg = {}
        cfg["status"] = QLabel("No table loaded.")
        cfg["status"].setObjectName("hint")
        cfg["status"].setWordWrap(True)
        lay.addWidget(cfg["status"])
        row = QHBoxLayout()
        row.addWidget(QLabel("Feature identifier"))
        cfg["feature"] = QComboBox()
        cfg["feature"].setMinimumWidth(180)
        row.addWidget(cfg["feature"])
        row.addWidget(QLabel("Minimum valid replicates"))
        cfg["minrep"] = QSpinBox()
        cfg["minrep"].setRange(2, 20)
        cfg["minrep"].setValue(2)
        row.addWidget(cfg["minrep"])
        cfg["log"] = QCheckBox("Log2-transform raw intensities")
        cfg["log"].setChecked(True)
        row.addWidget(cfg["log"])
        row.addStretch(1)
        lay.addLayout(row)

        split = ScrollSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(QLabel("Select sample columns"))
        cfg["samples"] = QListWidget()
        cfg["samples"].setSelectionMode(QAbstractItemView.MultiSelection)
        ll.addWidget(cfg["samples"], 1)
        groups = QHBoxLayout()
        ga = QVBoxLayout()
        ga.addWidget(QLabel("Group A sample names (comma-separated)"))
        cfg["group_a"] = QLineEdit()
        cfg["group_a"].setPlaceholderText("Control_1, Control_2, Control_3")
        ga.addWidget(cfg["group_a"])
        gb = QVBoxLayout()
        gb.addWidget(QLabel("Group B sample names (comma-separated)"))
        cfg["group_b"] = QLineEdit()
        cfg["group_b"].setPlaceholderText("Treatment_1, Treatment_2, Treatment_3")
        gb.addWidget(cfg["group_b"])
        groups.addLayout(ga)
        groups.addLayout(gb)
        ll.addLayout(groups)
        cfg["run"] = QPushButton("Run differential analysis")
        cfg["run"].setObjectName("primary")
        cfg["run"].clicked.connect(lambda: self.run_analysis(kind))
        ll.addWidget(cfg["run"])
        cfg["export"] = QPushButton("Export results CSV...")
        cfg["export"].clicked.connect(lambda: self.export_results(kind))
        ll.addWidget(cfg["export"])
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        cfg["table"] = QTableWidget(0, 8)
        cfg["table"].setHorizontalHeaderLabels([
            "Feature", "n A", "n B", "Mean A (log2)", "Mean B (log2)",
            "log2FC (A-B)", "p-value", "q-value (FDR)"
        ])
        cfg["table"].horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        cfg["table"].horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        cfg["table"].setSortingEnabled(False)
        rl.addWidget(cfg["table"], 1)
        cfg["plot"] = Plot(height=2.4)
        rl.addWidget(cfg["plot"])
        split.addWidget(right)
        split.setSizes([430, 850])
        lay.addWidget(split, 1)
        self._widgets[kind] = cfg
        return w

    def _mzml_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        b = QPushButton("Select mzML file...")
        b.clicked.connect(self.run_mzml_qc)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.mzml_out = QTextBrowser()
        self.mzml_out.setPlaceholderText("Select an mzML file to inspect acquisition-level scan metadata.")
        lay.addWidget(self.mzml_out, 1)
        return w

    def _search_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel(
            "Prepare target-decoy databases, configure an installed search engine, run MS/MS searches, "
            "then import pepXML/TSV results for PSM-level target-decoy q-value analysis."
        )
        intro.setObjectName("hint")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.search_engine = QComboBox()
        self.search_engine.addItems(["Comet", "MSFragger"])
        form.addRow("Search engine", self.search_engine)
        self.search_exe = QLineEdit()
        self.search_exe.setPlaceholderText("Comet executable path or 'comet' on PATH")
        exe_row = QHBoxLayout()
        exe_row.addWidget(self.search_exe)
        exe_btn = QPushButton("Browse...")
        exe_btn.clicked.connect(self._browse_search_exe)
        exe_row.addWidget(exe_btn)
        form.addRow("Comet executable", exe_row)
        self.java_exe = QLineEdit("java")
        form.addRow("Java executable", self.java_exe)
        self.fragger_jar = QLineEdit()
        jar_row = QHBoxLayout()
        jar_row.addWidget(self.fragger_jar)
        jar_btn = QPushButton("Browse...")
        jar_btn.clicked.connect(self._browse_jar)
        jar_row.addWidget(jar_btn)
        form.addRow("MSFragger JAR", jar_row)
        self.search_fasta = QLineEdit()
        fasta_row = QHBoxLayout()
        fasta_row.addWidget(self.search_fasta)
        fasta_btn = QPushButton("Browse...")
        fasta_btn.clicked.connect(self._browse_search_fasta)
        fasta_row.addWidget(fasta_btn)
        form.addRow("Target FASTA", fasta_row)
        self.search_spectra = QLineEdit()
        spectra_row = QHBoxLayout()
        spectra_row.addWidget(self.search_spectra)
        spectra_btn = QPushButton("Select files...")
        spectra_btn.clicked.connect(self._browse_spectra)
        spectra_row.addWidget(spectra_btn)
        form.addRow("Spectra files", spectra_row)
        self.search_template = QLineEdit()
        template_row = QHBoxLayout()
        template_row.addWidget(self.search_template)
        template_btn = QPushButton("Browse...")
        template_btn.clicked.connect(self._browse_template)
        template_row.addWidget(template_btn)
        form.addRow("Engine parameter template", template_row)
        self.search_output = QLineEdit()
        output_row = QHBoxLayout()
        output_row.addWidget(self.search_output)
        output_btn = QPushButton("Browse...")
        output_btn.clicked.connect(self._browse_search_output)
        output_row.addWidget(output_btn)
        form.addRow("Output directory", output_row)
        self.search_threads = QSpinBox()
        self.search_threads.setRange(1, 256)
        self.search_threads.setValue(max(1, os.cpu_count() or 4))
        form.addRow("CPU threads", self.search_threads)
        self.search_heap = QSpinBox()
        self.search_heap.setRange(2, 512)
        self.search_heap.setValue(8)
        form.addRow("MSFragger Java heap (GB)", self.search_heap)
        self.search_enzyme = QComboBox()
        self.search_enzyme.addItems(["trypsin", "trypsin/P", "Lys-C", "Arg-C", "Glu-C", "Asp-N", "other"])
        form.addRow("Enzyme (decoy/digest preview)", self.search_enzyme)
        self.digest_missed = QSpinBox()
        self.digest_missed.setRange(0, 5)
        self.digest_missed.setValue(2)
        form.addRow("Missed cleavages (preview only)", self.digest_missed)
        self.search_decoy_prefix = QLineEdit("DECOY_")
        form.addRow("Decoy prefix", self.search_decoy_prefix)
        lay.addLayout(form)

        buttons = QHBoxLayout()
        b = QPushButton("Create target-decoy FASTA")
        b.clicked.connect(self._create_search_database)
        buttons.addWidget(b)
        b = QPushButton("Preview digestion")
        b.clicked.connect(self._preview_digest)
        buttons.addWidget(b)
        b = QPushButton("Prepare engine parameters")
        b.clicked.connect(self._prepare_search_params)
        buttons.addWidget(b)
        b = QPushButton("Run search engine")
        b.setObjectName("primary")
        b.clicked.connect(self._run_search_engine)
        buttons.addWidget(b)
        lay.addLayout(buttons)
        self.search_status = QLabel("Search engine integration is ready. Install Comet or MSFragger separately and provide an engine parameter template.")
        self.search_status.setObjectName("hint")
        self.search_status.setWordWrap(True)
        lay.addWidget(self.search_status)
        self.digest_preview = QTextBrowser()
        self.digest_preview.setMaximumHeight(105)
        self.digest_preview.setPlaceholderText("Optional in-silico digestion preview of the first FASTA entry.")
        lay.addWidget(self.digest_preview)

        # Result import and PSM validation.
        result_row = QHBoxLayout()
        result_row.addWidget(QLabel("Search result file"))
        self.search_result_path = QLineEdit()
        result_row.addWidget(self.search_result_path, 1)
        result_browse = QPushButton("Browse...")
        result_browse.clicked.connect(self._browse_search_result)
        result_row.addWidget(result_browse)
        import_btn = QPushButton("Import PSMs")
        import_btn.clicked.connect(self._import_search_results)
        result_row.addWidget(import_btn)
        lay.addLayout(result_row)
        fdr_row = QHBoxLayout()
        fdr_row.addWidget(QLabel("Score column"))
        self.psm_score = QComboBox()
        self.psm_score.setMinimumWidth(180)
        fdr_row.addWidget(self.psm_score)
        self.psm_higher = QCheckBox("Higher score is better")
        self.psm_higher.setChecked(True)
        fdr_row.addWidget(self.psm_higher)
        fdr_row.addWidget(QLabel("Decoy prefix"))
        self.psm_prefix = QLineEdit("DECOY_")
        self.psm_prefix.setMaximumWidth(100)
        fdr_row.addWidget(self.psm_prefix)
        fdr_row.addWidget(QLabel("q-value cutoff"))
        self.psm_cutoff = QDoubleSpinBox()
        self.psm_cutoff.setRange(0.0001, 1.0)
        self.psm_cutoff.setDecimals(4)
        self.psm_cutoff.setSingleStep(0.01)
        self.psm_cutoff.setValue(0.01)
        fdr_row.addWidget(self.psm_cutoff)
        fdr_btn = QPushButton("Calculate PSM q-values")
        fdr_btn.clicked.connect(self._calculate_psm_fdr)
        fdr_row.addWidget(fdr_btn)
        lay.addLayout(fdr_row)
        self.psm_summary = QLabel("No PSM results imported.")
        self.psm_summary.setObjectName("hint")
        self.psm_summary.setWordWrap(True)
        lay.addWidget(self.psm_summary)
        self.psm_table = QTableWidget(0, 8)
        self.psm_table.setHorizontalHeaderLabels(
            ["Spectrum", "Peptide", "Modified peptide", "Protein IDs", "Score", "Decoy?", "q-value", "Source"])
        self.psm_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.psm_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.psm_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.psm_table, 1)
        bottom = QHBoxLayout()
        export = QPushButton("Export PSM table CSV...")
        export.clicked.connect(self._export_search_psms)
        bottom.addWidget(export)
        proteins = QPushButton("Summarise target protein evidence")
        proteins.clicked.connect(self._summarise_search_proteins)
        bottom.addWidget(proteins)
        bottom.addStretch(1)
        lay.addLayout(bottom)
        return w

    def _browse_search_exe(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Comet executable", "", "Executable (*.exe);;All files (*)")
        if path: self.search_exe.setText(path)

    def _browse_jar(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select MSFragger JAR", "", "JAR (*.jar)")
        if path: self.fragger_jar.setText(path)

    def _browse_search_fasta(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select target protein FASTA", "", "FASTA (*.fa *.fasta *.faa)")
        if path: self.search_fasta.setText(path)

    def _browse_spectra(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Select MS/MS spectra", "", "Spectra (*.mzML *.mzXML *.mgf *.ms2);;All files (*)")
        if paths: self.search_spectra.setText(";".join(paths))

    def _browse_template(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select engine parameter template", "", "Parameter files (*.params *.txt);;All files (*)")
        if path: self.search_template.setText(path)

    def _browse_search_output(self):
        path = QFileDialog.getExistingDirectory(self, "Select search output directory")
        if path: self.search_output.setText(path)

    def _browse_search_result(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select search result", "", "Search results (*.pep.xml *.pepxml *.xml *.tsv *.txt);;All files (*)")
        if path: self.search_result_path.setText(path)

    def _search_inputs(self):
        fasta = self.search_fasta.text().strip()
        spectra = [x.strip() for x in self.search_spectra.text().split(";") if x.strip()]
        template = self.search_template.text().strip()
        output = self.search_output.text().strip()
        if not fasta or not os.path.isfile(fasta): raise ValueError("Select an existing target FASTA file.")
        if not spectra or any(not os.path.isfile(x) for x in spectra): raise ValueError("Select existing spectra files.")
        if not template or not os.path.isfile(template): raise ValueError("Select the engine's parameter template.")
        if not output: raise ValueError("Select an output directory.")
        return fasta, spectra, template, output

    def _preview_digest(self):
        try:
            fasta = self.search_fasta.text().strip()
            if not fasta or not os.path.isfile(fasta):
                raise ValueError("Select a target FASTA file first.")
            records = search.parse_fasta(fasta)
            enzyme = self.search_enzyme.currentText()
            if enzyme == "other":
                raise ValueError("Select a supported enzyme for the local digest preview.")
            peptides = search.in_silico_digest(
                records[0][1], enzyme, self.digest_missed.value())
            preview = peptides[:80]
            lines = [f"<b>{records[0][0]}</b> · {len(peptides)} theoretical peptides "
                     f"(first {len(preview)} shown; {enzyme}, up to {self.digest_missed.value()} missed cleavages)"]
            lines.append("<br>".join(
                f"{x['start']}-{x['end']} &nbsp; {x['peptide']} &nbsp; "
                f"(missed: {x['missed_cleavages']})" for x in preview))
            self.digest_preview.setHtml("<p>" + "</p><p>".join(lines) + "</p>")
        except Exception as exc:
            QMessageBox.warning(self, "In-silico digestion preview", explain_error(exc))

    def _create_search_database(self):
        try:
            fasta = self.search_fasta.text().strip()
            if not fasta or not os.path.isfile(fasta): raise ValueError("Select an existing target FASTA file.")
            output = self.search_output.text().strip() or os.path.dirname(fasta)
            enzyme = self.search_enzyme.currentText()
            if enzyme == "other":
                raise ValueError("For a custom enzyme, use the search engine's own decoy-generation workflow.")
            name = os.path.splitext(os.path.basename(fasta))[0] + "_target_decoy.fasta"
            path = os.path.join(output, name)
            result = search.create_target_decoy_fasta(
                fasta, path, self.search_decoy_prefix.text().strip(), enzyme)
            self.search_db_path = path
            self.search_status.setText(
                f"Created combined target-decoy database: {result['target_records']} targets + "
                f"{result['decoy_records']} decoys. SHA256: {result['sha256'][:16]}…"
            )
        except Exception as exc:
            QMessageBox.warning(self, "Target-decoy database", explain_error(exc))

    def _prepare_search_params(self):
        try:
            fasta, spectra, template, output = self._search_inputs()
            self._create_search_database()
            if not self.search_db_path or not os.path.isfile(self.search_db_path):
                return
            engine = self.search_engine.currentText()
            param_out = os.path.join(output, "comet.params" if engine == "Comet" else "fragger.params")
            if engine == "Comet":
                self.search_params_path = search.build_comet_params(
                    template, param_out, self.search_db_path, self.search_threads.value(),
                    self.search_decoy_prefix.text().strip())
            else:
                self.search_params_path = search.build_msfragger_params(
                    template, param_out, self.search_db_path, self.search_threads.value(),
                    self.search_decoy_prefix.text().strip() or "DECOY_")
            self.search_status.setText(f"Prepared {engine} parameter file: {self.search_params_path}")
        except Exception as exc:
            QMessageBox.warning(self, "Prepare search parameters", explain_error(exc))

    def _run_search_engine(self):
        try:
            fasta, spectra, template, output = self._search_inputs()
            self._prepare_search_params()
            if not self.search_params_path or not os.path.isfile(self.search_params_path):
                return
            engine = self.search_engine.currentText()
            self.search_status.setText(f"Running {engine}. Large datasets may take a long time...")
            self.shell.set_busy(True, f"Running {engine} search...")
            if engine == "Comet":
                exe = self.search_exe.text().strip() or "comet"
                result = search.run_comet(exe, spectra, self.search_params_path, output)
            else:
                result = search.run_msfragger(
                    self.java_exe.text().strip() or "java", self.fragger_jar.text().strip(),
                    spectra, self.search_params_path, output, self.search_heap.value())
            self.shell.set_busy(False, "Search completed.")
            self.search_status.setText(
                f"{engine} completed. Outputs: {output}. Import the pepXML or TSV result below.")
            if self.shell.project:
                self.shell.project.log_analysis(
                    "Peptide Identification", f"{engine} database search",
                    params={"spectra": spectra, "database": self.search_db_path,
                            "threads": self.search_threads.value()},
                    result={"engine": engine, "output_dir": output},
                    provenance=f"External engine invocation: {result.get('command', result.get('commands'))}")
                self.shell.refresh_history()
        except Exception as exc:
            self.shell.set_busy(False)
            QMessageBox.warning(self, "Search engine", explain_error(exc))

    def _import_search_results(self):
        try:
            path = self.search_result_path.text().strip()
            if not path or not os.path.isfile(path): raise ValueError("Select an existing pepXML or TSV/TXT result.")
            self.search_psms = search.import_psm_results(path, self.search_engine.currentText())
            numeric = [c for c in self.search_psms.columns
                       if c.startswith("score_") or c.lower() in {"xcorr", "hyperscore", "expect", "e-value"}]
            self.psm_score.clear()
            self.psm_score.addItems(numeric)
            if "score_xcorr" in numeric: self.psm_score.setCurrentText("score_xcorr")
            elif "score_hyperscore" in numeric: self.psm_score.setCurrentText("score_hyperscore")
            elif "score_expect" in numeric:
                self.psm_score.setCurrentText("score_expect")
                self.psm_higher.setChecked(False)
            self._render_psms()
            self.psm_summary.setText(
                f"Imported {len(self.search_psms)} PSM rows from {os.path.basename(path)}. "
                "Select a score and calculate target-decoy q-values.")
        except Exception as exc:
            QMessageBox.warning(self, "Import PSM results", explain_error(exc))

    def _render_psms(self):
        if self.search_psms is None: return
        df = self.search_psms.head(1000)
        self.psm_table.setRowCount(len(df))
        score_col = self.psm_score.currentText()
        for i, (_, row) in enumerate(df.iterrows()):
            vals = [row.get("spectrum", row.get("scan", "")), row.get("peptide", ""),
                    row.get("modified_peptide", ""), row.get("protein_ids", ""),
                    row.get(score_col, "") if score_col else "",
                    row.get("is_decoy", ""), row.get("q_value", ""), row.get("source_file", "")]
            for j, value in enumerate(vals):
                self.psm_table.setItem(i, j, QTableWidgetItem(str(value)))

    def _calculate_psm_fdr(self):
        try:
            if self.search_psms is None: raise ValueError("Import PSM results first.")
            score = self.psm_score.currentText()
            if not score: raise ValueError("No numeric score column is available.")
            self.search_psms = search.add_target_decoy_qvalues(
                self.search_psms, score, self.psm_higher.isChecked(),
                self.psm_prefix.text().strip() or "DECOY_")
            cutoff = self.psm_cutoff.value()
            accepted = int((self.search_psms["q_value"] <= cutoff).sum())
            decoys = int(self.search_psms["is_decoy"].sum())
            self.psm_summary.setText(
                f"PSM-level target-decoy q-values calculated. {accepted} PSMs at q ≤ {cutoff:.4f}; "
                f"{decoys} decoy PSMs in imported results. This is not protein-level FDR."
            )
            self._render_psms()
            if self.shell.project:
                self.shell.project.log_analysis(
                    "Peptide Identification", "PSM target-decoy FDR",
                    params={"score": score, "higher_better": self.psm_higher.isChecked(),
                            "decoy_prefix": self.psm_prefix.text(), "q_cutoff": cutoff},
                    result={"psms": len(self.search_psms), "accepted_psms": accepted,
                            "decoy_psms": decoys},
                    provenance="BIOINTELLIGENCE PSM-level cumulative target-decoy q-value estimator")
                self.shell.refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "PSM q-values", explain_error(exc))

    def _export_search_psms(self):
        if self.search_psms is None:
            QMessageBox.information(self, "Export PSMs", "Import PSM results first.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export PSM results", "psm_results.csv", "CSV (*.csv)")
        if path:
            search.export_psms(self.search_psms, path)
            if self.shell.project:
                self.shell.project.add_file(path, "psm_results")
                self.shell.refresh_history()

    def _summarise_search_proteins(self):
        try:
            if self.search_psms is None or "q_value" not in self.search_psms.columns:
                raise ValueError("Import PSMs and calculate q-values first.")
            summary = search.protein_evidence_summary(self.search_psms, self.psm_cutoff.value())
            path, _ = QFileDialog.getSaveFileName(self, "Save protein evidence summary",
                                                   "protein_evidence_summary.csv", "CSV (*.csv)")
            if path:
                summary.to_csv(path, index=False)
                QMessageBox.information(
                    self, "Protein evidence summary",
                    f"Exported {len(summary)} target protein evidence rows. This descriptive roll-up does not assign protein-level FDR.")
        except Exception as exc:
            QMessageBox.warning(self, "Protein evidence summary", explain_error(exc))

    def _ptm_localization_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel(
            "Localize modification sites using externally calculated PTMProphet probabilities. "
            "BIOINTELLIGENCE imports and maps localization evidence; it does not derive site probabilities from raw spectra."
        )
        intro.setObjectName("hint")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.ptm_pepxml = QLineEdit()
        row = QHBoxLayout()
        row.addWidget(self.ptm_pepxml, 1)
        b = QPushButton("Browse pepXML...")
        b.clicked.connect(self._browse_ptm_pepxml)
        row.addWidget(b)
        form.addRow("Peptide identification pepXML", row)
        self.ptm_philosopher = QLineEdit("philosopher")
        row = QHBoxLayout()
        row.addWidget(self.ptm_philosopher, 1)
        b = QPushButton("Browse...")
        b.clicked.connect(self._browse_philosopher)
        row.addWidget(b)
        form.addRow("Philosopher executable", row)
        self.ptm_mods = QListWidget()
        self.ptm_mods.setSelectionMode(QAbstractItemView.MultiSelection)
        for name in ptm.COMMON_MODIFICATIONS:
            item = QListWidgetItem(name)
            self.ptm_mods.addItem(item)
            if name in {"Phosphorylation", "Oxidation"}:
                item.setSelected(True)
        self.ptm_mods.setMaximumHeight(105)
        form.addRow("Modifications to localize", self.ptm_mods)
        self.ptm_minprob = QDoubleSpinBox()
        self.ptm_minprob.setRange(0.0, 1.0)
        self.ptm_minprob.setDecimals(3)
        self.ptm_minprob.setSingleStep(0.05)
        self.ptm_minprob.setValue(0.05)
        form.addRow("PTMProphet minimum probability", self.ptm_minprob)
        self.ptm_em = QComboBox()
        self.ptm_em.addItems(["0", "1", "2", "3"])
        self.ptm_em.setCurrentText("2")
        form.addRow("PTMProphet EM mode", self.ptm_em)
        self.ptm_frag_tol = QDoubleSpinBox()
        self.ptm_frag_tol.setRange(0.1, 1000.0)
        self.ptm_frag_tol.setDecimals(2)
        self.ptm_frag_tol.setValue(15.0)
        form.addRow("Fragment tolerance (ppm)", self.ptm_frag_tol)
        self.ptm_result_threshold = QDoubleSpinBox()
        self.ptm_result_threshold.setRange(0.0, 1.0)
        self.ptm_result_threshold.setDecimals(3)
        self.ptm_result_threshold.setValue(0.75)
        form.addRow("Display localization probability ≥", self.ptm_result_threshold)
        self.ptm_fasta = QLineEdit()
        row = QHBoxLayout()
        row.addWidget(self.ptm_fasta, 1)
        b = QPushButton("Browse protein FASTA...")
        b.clicked.connect(self._browse_ptm_fasta)
        row.addWidget(b)
        form.addRow("Optional protein FASTA for site mapping", row)
        lay.addLayout(form)
        buttons = QHBoxLayout()
        b = QPushButton("Run PTMProphet localization")
        b.setObjectName("primary")
        b.clicked.connect(self._run_ptmprophet)
        buttons.addWidget(b)
        b = QPushButton("Import localized pepXML")
        b.clicked.connect(self._import_localized_ptms)
        buttons.addWidget(b)
        b = QPushButton("Map peptide sites to proteins")
        b.clicked.connect(self._map_localized_ptms)
        buttons.addWidget(b)
        lay.addLayout(buttons)
        self.ptm_localization_status = QLabel("Select a pepXML file. PTMProphet requires the original mzML/mzXML spectra referenced by the identification results.")
        self.ptm_localization_status.setObjectName("hint")
        self.ptm_localization_status.setWordWrap(True)
        lay.addWidget(self.ptm_localization_status)
        self.ptm_site_table = QTableWidget(0, 8)
        self.ptm_site_table.setHorizontalHeaderLabels(
            ["Spectrum", "Peptide", "Residue", "Peptide position", "Modification", "Probability", "Confidence", "Protein"])
        self.ptm_site_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.ptm_site_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.ptm_site_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.ptm_site_table, 1)
        bottom = QHBoxLayout()
        b = QPushButton("Aggregate site evidence")
        b.clicked.connect(self._aggregate_ptm_sites)
        bottom.addWidget(b)
        b = QPushButton("Export localization CSV...")
        b.clicked.connect(self._export_localized_ptms)
        bottom.addWidget(b)
        bottom.addStretch(1)
        lay.addLayout(bottom)
        self.ptm_site_summary = QTextBrowser()
        self.ptm_site_summary.setMaximumHeight(130)
        lay.addWidget(self.ptm_site_summary)
        return w

    def _browse_ptm_pepxml(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select pepXML", "", "pepXML (*.pep.xml *.pepxml *.xml)")
        if path: self.ptm_pepxml.setText(path)

    def _browse_philosopher(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Philosopher executable", "", "Executable (*.exe);;All files (*)")
        if path: self.ptm_philosopher.setText(path)

    def _browse_ptm_fasta(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select protein FASTA", "", "FASTA (*.fa *.fasta *.faa)")
        if path: self.ptm_fasta.setText(path)

    def _selected_ptm_mods(self):
        return [x.text() for x in self.ptm_mods.selectedItems()]

    def _run_ptmprophet(self):
        try:
            pepxml = self.ptm_pepxml.text().strip()
            mods = self._selected_ptm_mods()
            output = os.path.dirname(os.path.abspath(pepxml)) if pepxml else ""
            if not pepxml or not os.path.isfile(pepxml):
                raise ValueError("Select an existing pepXML file.")
            if not mods:
                raise ValueError("Select at least one modification.")
            self.shell.set_busy(True, "Running PTMProphet localization...")
            result = ptm.run_philosopher(
                self.ptm_philosopher.text().strip() or "philosopher", pepxml, mods, output,
                self.ptm_minprob.value(), int(self.ptm_em.currentText()), self.ptm_frag_tol.value())
            self.shell.set_busy(False, "PTMProphet completed.")
            self.ptm_localization_status.setText(
                f"Philosopher PTMProphet completed. Output directory: {result['output_dir']}. "
                "Import the resulting localized pepXML to inspect site probabilities.")
            if self.shell.project:
                self.shell.project.log_analysis(
                    "PTM Localization", "Philosopher PTMProphet",
                    params={"input": pepxml, "modifications": mods,
                            "min_probability": self.ptm_minprob.value(),
                            "em": int(self.ptm_em.currentText()),
                            "fragment_tolerance_ppm": self.ptm_frag_tol.value()},
                    result={"output_dir": result["output_dir"]},
                    provenance="External Philosopher PTMProphet command-line execution")
                self.shell.refresh_history()
        except Exception as exc:
            self.shell.set_busy(False)
            QMessageBox.warning(self, "PTMProphet", explain_error(exc))

    def _import_localized_ptms(self):
        try:
            path = self.ptm_pepxml.text().strip()
            if not path or not os.path.isfile(path):
                raise ValueError("Select an existing localized pepXML file.")
            self.localized_ptms = ptm.parse_ptmprophet_pepxml(path, 0.0)
            self.mapped_ptms = None
            self._render_ptm_sites()
            self.ptm_localization_status.setText(
                f"Imported {len(self.localized_ptms)} site-probability observations from {os.path.basename(path)}. "
                "If no observations appear, verify that the file contains PTMProphet localization annotations.")
        except Exception as exc:
            QMessageBox.warning(self, "Import PTM localization", explain_error(exc))

    def _render_ptm_sites(self):
        if self.localized_ptms is None: return
        df = self.mapped_ptms if self.mapped_ptms is not None else self.localized_ptms
        threshold = self.ptm_result_threshold.value()
        df = df[pd.to_numeric(df["localization_probability"], errors="coerce") >= threshold].head(1500)
        self.ptm_site_table.setRowCount(len(df))
        for i, (_, r) in enumerate(df.iterrows()):
            prob = float(r["localization_probability"])
            vals = [r.get("spectrum", ""), r.get("peptide", ""), r.get("residue", ""),
                    r.get("peptide_position", ""), r.get("modification", ""),
                    f"{prob:.3f}", ptm.classify_localization(prob),
                    r.get("protein_id", r.get("protein_ids", ""))]
            for j, val in enumerate(vals):
                self.ptm_site_table.setItem(i, j, QTableWidgetItem(str(val)))

    def _map_localized_ptms(self):
        try:
            if self.localized_ptms is None:
                raise ValueError("Import PTMProphet localized pepXML first.")
            fasta = self.ptm_fasta.text().strip()
            if not fasta or not os.path.isfile(fasta):
                raise ValueError("Select a protein FASTA to map peptide positions to protein coordinates.")
            records = search.parse_fasta(fasta)
            sequences = {header.split()[0]: sequence for header, sequence in records}
            self.mapped_ptms = ptm.map_peptide_sites_to_protein(self.localized_ptms, sequences)
            self._render_ptm_sites()
            self.ptm_localization_status.setText(
                f"Mapped {len(self.mapped_ptms)} peptide-site observations to protein coordinates. "
                "Repeated peptide matches are retained and can represent ambiguous protein mapping.")
        except Exception as exc:
            QMessageBox.warning(self, "Protein site mapping", explain_error(exc))

    def _aggregate_ptm_sites(self):
        try:
            if self.localized_ptms is None:
                raise ValueError("Import PTMProphet localized pepXML first.")
            data = self.mapped_ptms if self.mapped_ptms is not None else self.localized_ptms
            if self.mapped_ptms is not None:
                summary = ptm.aggregate_site_evidence(data, self.ptm_result_threshold.value())
            else:
                summary = ptm.aggregate_site_evidence(
                    data, self.ptm_result_threshold.value(),
                    group_columns=("peptide", "peptide_position", "modification"))
            self.ptm_site_summary.setHtml(
                "<b>Site evidence summary</b><br>" +
                summary.head(100).to_html(index=False, border=0))
        except Exception as exc:
            QMessageBox.warning(self, "PTM site evidence", explain_error(exc))

    def _export_localized_ptms(self):
        data = self.mapped_ptms if self.mapped_ptms is not None else self.localized_ptms
        if data is None:
            QMessageBox.information(self, "Export PTM localization", "Import localized pepXML first.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export PTM localization", "ptm_localization.csv", "CSV (*.csv)")
        if path:
            ptm.export_localization(data, path)
            if self.shell.project:
                self.shell.project.add_file(path, "ptm_localization")
                self.shell.refresh_history()


    def _advanced_ptm_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel(
            "Analyse site-resolved PTM abundance, estimate intensity-ratio occupancy only when matched "
            "modified/unmodified measurements are supplied, test imported kinase-substrate maps, and map "
            "sites to imported protein-domain intervals. Associations are not causal conclusions."
        )
        intro.setObjectName("hint")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        row = QHBoxLayout()
        self.adv_ptm_path = QLineEdit()
        self.adv_ptm_path.setPlaceholderText("Long-format PTM table: protein_id, position, modification, sample, intensity")
        row.addWidget(self.adv_ptm_path, 1)
        b = QPushButton("Load site quantification...")
        b.clicked.connect(self._adv_load_quant)
        row.addWidget(b)
        lay.addLayout(row)

        groups = QHBoxLayout()
        self.adv_group_a = QLineEdit()
        self.adv_group_a.setPlaceholderText("Control_1, Control_2, Control_3")
        self.adv_group_b = QLineEdit()
        self.adv_group_b.setPlaceholderText("Treatment_1, Treatment_2, Treatment_3")
        groups.addWidget(QLabel("Group A"))
        groups.addWidget(self.adv_group_a, 1)
        groups.addWidget(QLabel("Group B"))
        groups.addWidget(self.adv_group_b, 1)
        lay.addLayout(groups)

        row = QHBoxLayout()
        self.adv_minrep = QSpinBox()
        self.adv_minrep.setRange(2, 20)
        self.adv_minrep.setValue(2)
        row.addWidget(QLabel("Minimum replicates"))
        row.addWidget(self.adv_minrep)
        self.adv_log = QCheckBox("Log2-transform raw intensities")
        self.adv_log.setChecked(True)
        row.addWidget(self.adv_log)
        b = QPushButton("Run differential PTM analysis")
        b.setObjectName("primary")
        b.clicked.connect(self._adv_run_diff)
        row.addWidget(b)
        b = QPushButton("Export results...")
        b.clicked.connect(self._adv_export)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        row = QHBoxLayout()
        self.adv_domain_path = QLineEdit()
        self.adv_domain_path.setPlaceholderText("Optional domain CSV: protein_id, start, end, domain")
        row.addWidget(self.adv_domain_path, 1)
        b = QPushButton("Load domain map...")
        b.clicked.connect(self._adv_load_domains)
        row.addWidget(b)
        self.adv_kinase_path = QLineEdit()
        self.adv_kinase_path.setPlaceholderText("Optional kinase map CSV: kinase, substrate_protein_id, substrate_position")
        row.addWidget(self.adv_kinase_path, 1)
        b = QPushButton("Load kinase map...")
        b.clicked.connect(self._adv_load_kinases)
        row.addWidget(b)
        lay.addLayout(row)

        row = QHBoxLayout()
        b = QPushButton("Map sites to domains")
        b.clicked.connect(self._adv_map_domains)
        row.addWidget(b)
        b = QPushButton("Run kinase enrichment (q < 0.05)")
        b.clicked.connect(self._adv_kinase_enrichment)
        row.addWidget(b)
        b = QPushButton("Estimate occupancy from matched table...")
        b.clicked.connect(self._adv_occupancy)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        self.adv_status = QLabel("No advanced PTM dataset loaded.")
        self.adv_status.setObjectName("hint")
        self.adv_status.setWordWrap(True)
        lay.addWidget(self.adv_status)
        self.adv_table = QTableWidget(0, 8)
        self.adv_table.setHorizontalHeaderLabels(
            ["Protein", "Position", "Modification", "n A", "n B", "log2FC A-B", "p-value", "q-value"])
        self.adv_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.adv_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.adv_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.adv_table, 1)
        self.adv_summary = QTextBrowser()
        self.adv_summary.setMaximumHeight(125)
        lay.addWidget(self.adv_summary)
        return w

    def _adv_load_quant(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load long-format PTM quantification", "",
                                               "Tables (*.csv *.tsv *.txt)")
        if not path:
            return
        try:
            self.advanced_ptm_df = ptma.read_site_quantification(path)
            self.advanced_ptm_results = None
            self.adv_ptm_path.setText(path)
            samples = sorted(self.advanced_ptm_df["sample"].unique())
            self.adv_status.setText(
                f"Loaded {len(self.advanced_ptm_df)} observations, "
                f"{self.advanced_ptm_df.site_id.nunique()} unique sites and {len(samples)} samples. "
                f"Samples: {', '.join(samples)}")
        except Exception as exc:
            QMessageBox.warning(self, "PTM quantification import", explain_error(exc))

    def _adv_run_diff(self):
        try:
            if self.advanced_ptm_df is None:
                raise ValueError("Load a site quantification table first.")
            a = [x.strip() for x in self.adv_group_a.text().split(",") if x.strip()]
            b = [x.strip() for x in self.adv_group_b.text().split(",") if x.strip()]
            self.advanced_ptm_results = ptma.differential_ptm_abundance(
                self.advanced_ptm_df, a, b, self.adv_minrep.value(), self.adv_log.isChecked())
            self._adv_render(self.advanced_ptm_results)
            self.adv_status.setText(
                f"Completed differential analysis for {len(self.advanced_ptm_results)} sites. "
                "Welch unpaired tests with Benjamini-Hochberg correction; review design and missingness.")
            if self.shell.project:
                self.shell.project.log_analysis(
                    "Advanced PTM", "Differential site abundance",
                    params={"group_a": a, "group_b": b, "minimum_replicates": self.adv_minrep.value(),
                            "log2_transform": self.adv_log.isChecked()},
                    result={"sites_tested": len(self.advanced_ptm_results)},
                    provenance="User-supplied site-level quantitative table")
                self.shell.refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "Differential PTM analysis", explain_error(exc))

    def _adv_render(self, df):
        self.adv_table.setRowCount(len(df))
        for i, (_, r) in enumerate(df.iterrows()):
            vals = [r.get("protein_id", ""), r.get("position", ""), r.get("modification", ""),
                    r.get("n_group_a", ""), r.get("n_group_b", ""),
                    f"{r.get('log2_fold_change_a_minus_b', float('nan')):.4g}",
                    f"{r.get('p_value', float('nan')):.4g}", f"{r.get('q_value', float('nan')):.4g}"]
            for j, value in enumerate(vals):
                self.adv_table.setItem(i, j, QTableWidgetItem(str(value)))

    def _adv_load_domains(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load domain intervals", "", "Tables (*.csv *.tsv *.txt)")
        if not path:
            return
        try:
            sep = "\\t" if path.lower().endswith((".tsv", ".txt")) else ","
            self.advanced_domain_map = pd.read_csv(path, sep=sep)
            self.adv_domain_path.setText(path)
            self.adv_status.setText(f"Loaded {len(self.advanced_domain_map)} domain intervals.")
        except Exception as exc:
            QMessageBox.warning(self, "Domain map", explain_error(exc))

    def _adv_load_kinases(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load kinase-substrate map", "", "Tables (*.csv *.tsv *.txt)")
        if not path:
            return
        try:
            sep = "\\t" if path.lower().endswith((".tsv", ".txt")) else ","
            self.advanced_kinase_map = pd.read_csv(path, sep=sep)
            self.adv_kinase_path.setText(path)
            self.adv_status.setText(f"Loaded {len(self.advanced_kinase_map)} kinase-substrate associations.")
        except Exception as exc:
            QMessageBox.warning(self, "Kinase map", explain_error(exc))

    def _adv_map_domains(self):
        try:
            if self.advanced_ptm_results is None or self.advanced_domain_map is None:
                raise ValueError("Run differential analysis and load a domain interval table first.")
            mapped = ptma.map_sites_to_domains(self.advanced_ptm_results, self.advanced_domain_map)
            self.advanced_ptm_results = mapped
            self._adv_render(mapped)
            self.adv_summary.setHtml("<b>Domain mapping</b><br>" + mapped.head(100).to_html(index=False, border=0))
            self.adv_status.setText(f"Mapped site results against {len(self.advanced_domain_map)} imported domain intervals.")
        except Exception as exc:
            QMessageBox.warning(self, "Domain mapping", explain_error(exc))

    def _adv_kinase_enrichment(self):
        try:
            if self.advanced_ptm_results is None or self.advanced_ptm_df is None or self.advanced_kinase_map is None:
                raise ValueError("Run differential analysis and load a kinase-substrate map first.")
            sig = self.advanced_ptm_results[self.advanced_ptm_results.q_value < 0.05]
            background = self.advanced_ptm_df[["protein_id", "position"]].drop_duplicates()
            enrichment = ptma.kinase_substrate_enrichment(
                sig[["protein_id", "position"]].drop_duplicates(), background, self.advanced_kinase_map)
            self.adv_summary.setHtml("<b>Kinase-substrate enrichment (imported map)</b><br>" +
                                     enrichment.head(100).to_html(index=False, border=0))
            self.adv_status.setText(
                f"Tested {len(enrichment)} kinase sets using one-sided Fisher exact tests and BH correction. "
                "Interpretation depends on the source, species and coverage of the imported substrate map.")
        except Exception as exc:
            QMessageBox.warning(self, "Kinase enrichment", explain_error(exc))

    def _adv_occupancy(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load matched modified/unmodified measurements", "", "Tables (*.csv *.tsv *.txt)")
        if not path:
            return
        try:
            sep = "\\t" if path.lower().endswith((".tsv", ".txt")) else ","
            raw = pd.read_csv(path, sep=sep)
            result = ptma.estimate_site_occupancy(raw)
            self.adv_summary.setHtml("<b>Intensity-ratio occupancy estimates</b><br>" +
                                     result.head(100).to_html(index=False, border=0))
            self.adv_status.setText(
                f"Calculated {len(result)} matched intensity-ratio estimates. These are not absolute occupancy "
                "measurements without validation of response factors and peptide matching.")
        except Exception as exc:
            QMessageBox.warning(self, "PTM occupancy estimate", explain_error(exc))

    def _adv_export(self):
        if self.advanced_ptm_results is None:
            QMessageBox.information(self, "Export", "Run differential PTM analysis first.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export advanced PTM results",
                                               "advanced_ptm_results.csv", "CSV (*.csv)")
        if path:
            self.advanced_ptm_results.to_csv(path, index=False)
            if self.shell.project:
                self.shell.project.add_file(path, "advanced_ptm_results")
                self.shell.refresh_history()

    def _notes_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        view = QTextBrowser()
        view.setHtml("""
        <h3>Supported in this release</h3>
        <ul>
        <li>Wide quantitative CSV/TSV/TXT matrices with one protein, peptide or site per row and samples in columns.</li>
        <li>MaxQuant-style proteinGroups tables: LFQ intensity columns are preferred; reverse/contaminant/site-only rows are excluded when flags are present.</li>
        <li>Unpaired Welch two-sample tests on log2-transformed abundance, with per-feature valid-replicate counts and Benjamini–Hochberg FDR.</li>
        <li>PTM-site abundance comparisons using site-resolved identifiers. A MaxQuant-style position field is appended to the feature key when available.</li>
        <li>Optional mzML scan-level QC via pyteomics.</li>
        </ul>
        <h3>Important limitations</h3>
        <ul>
        <li>This is a quantitative matrix analysis workflow, not a peptide-spectrum search engine.</li>
        <li>mzML QC does not identify peptide sequences, infer proteins, quantify peptides or perform database searching.</li>
        <li>PTM-site abundance is not automatically PTM occupancy. Occupancy requires suitable modified and unmodified peptide evidence and an explicit quantification model.</li>
        <li>No label-free normalization, batch correction, missing-value imputation, peptide-to-protein roll-up, localization probability inference or MaxQuant/FragPipe search is performed in this release.</li>
        <li>Welch tests assume independent samples. For paired or repeated-measures designs, use an appropriate paired/mixed model outside this initial module.</li>
        <li>Small sample sizes and missing-not-at-random intensity values can distort p-values. Review replicate counts, distributions and experimental design.</li>
        </ul>
        """)
        lay.addWidget(view)
        return w

    def load_table(self, kind):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open quantitative proteomics table", "",
            "Quantitative tables (*.csv *.tsv *.txt);;All files (*)")
        if not path:
            return
        try:
            df, meta = pro.read_quant_table(path)
            if kind == "ptm":
                df, ptm_meta = pro.parse_ptm_site_table(df)
                meta.update(ptm_meta)
            self._set_table(kind, df, meta)
        except Exception as exc:
            QMessageBox.warning(self, "Import quantitative table", explain_error(exc))

    def load_table_path(self, path, kind="protein"):
        """Programmatic entry point used by the dataset ingestion router."""
        df, meta = pro.read_quant_table(str(path))
        if kind == "ptm":
            df, ptm_meta = pro.parse_ptm_site_table(df)
            meta.update(ptm_meta)
        self._set_table(kind, df, meta)
        self.tabs.setCurrentIndex(0 if kind == "protein" else 1)
        return {"rows": int(len(df)), "columns": list(map(str, df.columns)), "kind": kind}

    def load_demo(self, kind):
        if kind == "protein":
            df = pd.DataFrame({
                "Protein IDs": ["P00001", "P00002", "P00003", "P00004"],
                "Gene names": ["GENE_A", "GENE_B", "GENE_C", "GENE_D"],
                "LFQ intensity Control_1": [100000, 50000, 80000, 40000],
                "LFQ intensity Control_2": [110000, 52000, 78000, 42000],
                "LFQ intensity Control_3": [95000, 48000, 82000, 39000],
                "LFQ intensity Treat_1": [260000, 47000, 45000, 90000],
                "LFQ intensity Treat_2": [250000, 51000, 47000, 88000],
                "LFQ intensity Treat_3": [280000, 49000, 43000, 95000],
            })
            meta = {"feature_column": "Protein IDs", "sample_columns": list(df.columns[2:]),
                    "rows_imported": len(df), "path": "Built-in demo"}
        else:
            df = pd.DataFrame({
                "Gene": ["GENE_A", "GENE_A", "GENE_B", "GENE_C"],
                "Positions within proteins": ["S10", "S25", "T42", "Y18"],
                "LFQ intensity Control_1": [10000, 5000, 9000, 7000],
                "LFQ intensity Control_2": [11000, 5200, 9200, 6800],
                "LFQ intensity Control_3": [9500, 4800, 8800, 7200],
                "LFQ intensity Treat_1": [25000, 4500, 4500, 15000],
                "LFQ intensity Treat_2": [26000, 4700, 4800, 14000],
                "LFQ intensity Treat_3": [24000, 4900, 4300, 16000],
            })
            df, ptm_meta = pro.parse_ptm_site_table(df)
            meta = {"feature_column": ptm_meta["feature_column"],
                    "sample_columns": [c for c in df.columns if c.startswith("LFQ intensity ")],
                    "rows_imported": len(df), "path": "Built-in demo"}
        self._set_table(kind, df, meta)

    def _set_table(self, kind, df, meta):
        cfg = self._widgets[kind]
        if kind == "protein":
            self.protein_df, self.protein_meta = df, meta
        else:
            self.ptm_df, self.ptm_meta = df, meta
        cfg["feature"].clear()
        cfg["feature"].addItems(list(df.columns))
        preferred = meta.get("feature_column")
        if preferred in df.columns:
            cfg["feature"].setCurrentText(preferred)
        cfg["samples"].clear()
        for col in meta.get("sample_columns", []):
            item = QListWidgetItem(col)
            item.setSelected(True)
            cfg["samples"].addItem(item)
        cfg["group_a"].setText(", ".join(meta.get("sample_columns", [])[:3]))
        cfg["group_b"].setText(", ".join(meta.get("sample_columns", [])[3:6]))
        cfg["status"].setText(
            f"Loaded {meta.get('rows_imported')} rows from {meta.get('path')}. "
            f"Detected {len(meta.get('sample_columns', []))} quantitative sample columns. "
            "Select the feature ID column and enter the comparison groups."
        )

    def _prepare_matrix(self, kind):
        cfg = self._widgets[kind]
        df = self.protein_df if kind == "protein" else self.ptm_df
        if df is None:
            raise ValueError("Load a quantitative table first.")
        feature_col = cfg["feature"].currentText()
        selected = [x.text() for x in cfg["samples"].selectedItems()]
        if not selected:
            raise ValueError("Select the quantitative sample columns.")
        matrix = pro.build_abundance_matrix(df, feature_col, selected)
        if kind == "protein":
            self.protein_matrix = matrix
        else:
            self.ptm_matrix = matrix
        return matrix

    @staticmethod
    def _parse_group(text):
        return [x.strip() for x in text.split(",") if x.strip()]

    def run_analysis(self, kind):
        cfg = self._widgets[kind]
        try:
            matrix = self._prepare_matrix(kind)
            a, b = self._parse_group(cfg["group_a"].text()), self._parse_group(cfg["group_b"].text())
            results = pro.differential_abundance(
                matrix, a, b, log2_transform=cfg["log"].isChecked(),
                min_replicates=cfg["minrep"].value())
            if kind == "protein":
                self.protein_results = results
            else:
                self.ptm_results = results
            table = cfg["table"]
            table.setRowCount(len(results))
            for i, row in results.iterrows():
                values = [row["feature"], row["n_group_a"], row["n_group_b"],
                          row["mean_group_a_log2"], row["mean_group_b_log2"],
                          row["log2_fold_change"], row["p_value"], row["q_value"]]
                for j, value in enumerate(values):
                    item = QTableWidgetItem(str(value) if isinstance(value, str) else f"{value:.5g}" if isinstance(value, float) else str(value))
                    table.setItem(i, j, item)
            ax = cfg["plot"].fresh()
            if not results.empty:
                top = results.head(20).iloc[::-1]
                ax.barh([str(x) for x in top["feature"]],
                        [float(x) for x in top["log2_fold_change"]])
                ax.set_xlabel("log2 fold change (Group A - Group B)")
                ax.set_title("Top 20 differential abundance features")
                ax.axvline(0, linewidth=0.8)
                ax.grid(axis="x", alpha=0.25)
            else:
                ax.text(0.5, 0.5, "No features passed the replicate filter",
                        ha="center", va="center", transform=ax.transAxes)
                ax.set_axis_off()
            cfg["plot"].draw_idle()
            label = "PTM-site" if kind == "ptm" else "Protein"
            cfg["status"].setText(
                f"{label} analysis complete: {len(matrix)} input features; "
                f"{len(results)} tested features. Welch unpaired test + BH FDR."
            )
            if self.shell.project:
                self.shell.project.log_analysis(
                    "Proteomics", f"{label} differential abundance",
                    params={"group_a": a, "group_b": b, "log2_transform": cfg["log"].isChecked(),
                            "minimum_replicates": cfg["minrep"].value()},
                    result={"features_input": len(matrix), "features_tested": len(results)},
                    provenance="BIOINTELLIGENCE core_proteomics; Welch t-test; Benjamini-Hochberg FDR")
                self.shell.refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "Differential abundance", explain_error(exc))

    def export_results(self, kind):
        results = self.protein_results if kind == "protein" else self.ptm_results
        if results is None:
            QMessageBox.information(self, "Export results", "Run an analysis first.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export differential abundance", "", "CSV (*.csv)")
        if path:
            try:
                pro.export_results_csv(results, path)
                if self.shell.project:
                    self.shell.project.add_file(path, "proteomics_results")
                    self.shell.refresh_history()
                QMessageBox.information(self, "Export results", "Results exported.")
            except OSError as exc:
                QMessageBox.warning(self, "Export results", explain_error(exc))

    def run_mzml_qc(self, path=None):
        if not isinstance(path, str):
            path, _ = QFileDialog.getOpenFileName(self, "Open mzML file", "", "mzML (*.mzML *.mzml)")
        if not path:
            return
        self.tabs.setCurrentIndex(2)
        try:
            result = pro.mzml_qc(path)
            lines = ["<h3>mzML acquisition QC</h3>"]
            for key, value in result.items():
                lines.append(f"<p><b>{key.replace('_', ' ').title()}:</b> {value}</p>")
            self.mzml_out.setHtml("".join(lines))
            if self.shell.project:
                self.shell.project.log_analysis(
                    "Proteomics", "mzML acquisition QC",
                    params={"file": os.path.basename(path)},
                    result={k: v for k, v in result.items() if k != "file"},
                    provenance="pyteomics mzML parser; scan metadata only")
                self.shell.refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "mzML QC", explain_error(exc))
