"""MODULE 01/03 — DNA, RNA and protein sequence analysis."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QHeaderView,
    QDoubleSpinBox,
    QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QSplitter,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_engineering, core_guides, core_rnafold
from . import core_seq as cs
from . import services
from .widgets import JobMixin, Plot, SERIES, explain_error, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter


def _wrap(seq: str, width: int = 60) -> str:
    """Sequence in fixed-width rows, so two sequences line up for comparison."""
    return "<br>".join(seq[i:i + width] for i in range(0, len(seq), width))


class SequencePanel(QWidget, JobMixin):
    TITLE = "Sequence Analysis"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.records: list[cs.SeqRecord] = []
        self.current: cs.SeqRecord | None = None
        self.orfs: list[cs.ORF] = []
        self._build()

    # ------------------------------------------------------------- layout
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        head = QLabel("Sequence Analysis")
        head.setObjectName("h1")
        root.addWidget(head)
        sub = QLabel("DNA · RNA · protein. Composition, ORFs, translation, restriction sites, "
                     "primer check and protein properties. All of this runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        split = ScrollSplitter(Qt.Horizontal)
        split.addWidget(self._input_side())
        split.addWidget(self._result_side())
        split.setSizes([420, 900])
        split.setChildrenCollapsible(False)
        root.addWidget(split, 1)

    def _input_side(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 8, 0)

        row = QHBoxLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Name (optional)")
        row.addWidget(QLabel("Name"))
        row.addWidget(self.name_edit, 1)
        lay.addLayout(row)

        self.seq_edit = QPlainTextEdit()
        self.seq_edit.setPlaceholderText(
            ">my_gene\nATGGAGGAGCCGCAGTCAGAT...\n\nOr paste a protein sequence, or several "
            "FASTA records at once.")
        self.seq_edit.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        self.seq_edit.textChanged.connect(self._on_text)
        lay.addWidget(self.seq_edit, 1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Type"))
        self.kind_box = QComboBox()
        self.kind_box.addItems(["Auto-detect", "DNA", "RNA", "Protein"])
        self.kind_box.currentIndexChanged.connect(self._on_text)
        row2.addWidget(self.kind_box, 1)
        self.rec_box = QComboBox()
        self.rec_box.currentIndexChanged.connect(self._pick_record)
        row2.addWidget(QLabel("Record"))
        row2.addWidget(self.rec_box, 2)
        lay.addLayout(row2)

        self.info = QLabel("Nothing entered yet.")
        self.info.setWordWrap(True)
        self.info.setObjectName("hint")
        lay.addWidget(self.info)

        self.btn_run = QPushButton("Analyse")
        self.btn_run.setObjectName("primary")
        self.btn_run.setMinimumHeight(38)
        self.btn_run.clicked.connect(self.analyse)
        lay.addWidget(self.btn_run)

        fetch = QGroupBox("Load a sequence")
        fl = QVBoxLayout(fetch)
        r1 = QHBoxLayout()
        self.acc_edit = QLineEdit()
        self.acc_edit.setPlaceholderText("P04637 (UniProt)  or  NM_000546 (NCBI)")
        self.acc_edit.returnPressed.connect(self.fetch_accession)
        r1.addWidget(self.acc_edit, 1)
        self.btn_fetch = QPushButton("Fetch")
        self.btn_fetch.clicked.connect(self.fetch_accession)
        r1.addWidget(self.btn_fetch)
        fl.addLayout(r1)
        r2 = QHBoxLayout()
        b_open = QPushButton("Open FASTA file...")
        b_open.clicked.connect(self.open_file)
        b_save = QPushButton("Save to project")
        b_save.clicked.connect(self.save_to_project)
        r2.addWidget(b_open)
        r2.addWidget(b_save)
        fl.addLayout(r2)
        b_send = QPushButton("Send protein to Structure module →")
        b_send.clicked.connect(self.send_to_structure)
        fl.addWidget(b_send)
        lay.addWidget(fetch)
        return w

    def _result_side(self):
        self.tabs = ScrollTabWidget()

        self.summary = QTextBrowser()
        self.summary.setHtml("<p style='color:#8899aa'>Enter a sequence and press Analyse.</p>")
        self.tabs.addTab(self.summary, "Summary")

        # composition / GC plot
        cw = QWidget()
        cl = QVBoxLayout(cw)
        self.comp_plot = Plot(height=2.8)
        self.window_plot = Plot(height=2.8)
        cl.addWidget(self.comp_plot)
        wr = QHBoxLayout()
        wr.addWidget(QLabel("Window"))
        self.win_spin = QSpinBox()
        self.win_spin.setRange(5, 2000)
        self.win_spin.setValue(50)
        self.win_spin.valueChanged.connect(self._redraw_window)
        wr.addWidget(self.win_spin)
        wr.addStretch(1)
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save_plot(self.window_plot, "window"))
        wr.addWidget(b)
        cl.addLayout(wr)
        cl.addWidget(self.window_plot)
        self.tabs.addTab(cw, "Composition")

        # ORFs
        ow = QWidget()
        ol = QVBoxLayout(ow)
        orow = QHBoxLayout()
        orow.addWidget(QLabel("Min length (aa)"))
        self.orf_min = QSpinBox()
        self.orf_min.setRange(10, 10000)
        self.orf_min.setValue(50)
        orow.addWidget(self.orf_min)
        orow.addWidget(QLabel("Codon table"))
        self.table_box = QComboBox()
        self.table_box.addItems(cs.codon_table_names())
        self.table_box.setCurrentText("Standard")
        orow.addWidget(self.table_box, 1)
        self.atg_only = QCheckBox("ATG start only")
        self.atg_only.setChecked(True)
        orow.addWidget(self.atg_only)
        bo = QPushButton("Find ORFs")
        bo.setObjectName("primary")
        bo.clicked.connect(self.find_orfs)
        orow.addWidget(bo)
        ol.addLayout(orow)
        self.orf_table = QTableWidget(0, 6)
        self.orf_table.setHorizontalHeaderLabels(
            ["Strand", "Frame", "Start", "End", "Length (aa)", "Protein (start)"])
        self.orf_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.orf_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.orf_table.verticalHeader().hide()
        self.orf_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.orf_table.cellDoubleClicked.connect(self._use_orf)
        ol.addWidget(self.orf_table, 1)
        oh = QLabel("Double-click an ORF to load its protein into the input box.")
        oh.setObjectName("hint")
        ol.addWidget(oh)
        self.tabs.addTab(ow, "ORFs")

        # translation
        self.trans_view = QTextBrowser()
        self.trans_view.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        self.tabs.addTab(self.trans_view, "Translation")

        # restriction
        rw = QWidget()
        rl = QVBoxLayout(rw)
        rrow = QHBoxLayout()
        self.uniq_only = QCheckBox("Unique cutters only")
        self.uniq_only.setChecked(True)
        rrow.addWidget(self.uniq_only)
        self.linear_chk = QCheckBox("Linear sequence")
        self.linear_chk.setChecked(True)
        rrow.addWidget(self.linear_chk)
        self.enz_edit = QLineEdit()
        self.enz_edit.setPlaceholderText("Specific enzymes, comma separated (blank = all common)")
        rrow.addWidget(self.enz_edit, 1)
        br = QPushButton("Find sites")
        br.setObjectName("primary")
        br.clicked.connect(self.find_sites)
        rrow.addWidget(br)
        rl.addLayout(rrow)
        self.enz_table = QTableWidget(0, 5)
        self.enz_table.setHorizontalHeaderLabels(["Enzyme", "Site", "Cuts", "Overhang", "Positions"])
        self.enz_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.enz_table.verticalHeader().hide()
        self.enz_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        rl.addWidget(self.enz_table, 1)
        be = QPushButton("Export table (CSV)")
        be.clicked.connect(self.export_sites)
        rl.addWidget(be)
        self.tabs.addTab(rw, "Restriction")

        # protein plots
        pw = QWidget()
        pl = QVBoxLayout(pw)
        self.hydro_plot = Plot(height=2.8)
        self.charge_plot = Plot(height=2.6)
        hr = QHBoxLayout()
        hr.addWidget(QLabel("Hydropathy window"))
        self.hyd_spin = QSpinBox()
        self.hyd_spin.setRange(3, 51)
        self.hyd_spin.setSingleStep(2)
        self.hyd_spin.setValue(9)
        self.hyd_spin.valueChanged.connect(self._redraw_protein_plots)
        hr.addWidget(self.hyd_spin)
        hr.addStretch(1)
        bp = QPushButton("Save plot")
        bp.clicked.connect(lambda: self._save_plot(self.hydro_plot, "hydropathy"))
        hr.addWidget(bp)
        pl.addLayout(hr)
        pl.addWidget(self.hydro_plot)
        pl.addWidget(self.charge_plot)
        self.tabs.addTab(pw, "Protein plots")


        # IUPAC motif search
        mw = QWidget()
        ml = QVBoxLayout(mw)
        mr = QHBoxLayout()
        self.motif_edit = QLineEdit()
        self.motif_edit.setPlaceholderText("IUPAC motif, e.g. NGG or GAATTC")
        mr.addWidget(self.motif_edit, 1)
        self.motif_both = QCheckBox("Both strands")
        self.motif_both.setChecked(True)
        mr.addWidget(self.motif_both)
        self.motif_run = QPushButton("Search motif")
        self.motif_run.setObjectName("primary")
        self.motif_run.clicked.connect(self.run_motif_search)
        mr.addWidget(self.motif_run)
        ml.addLayout(mr)
        self.motif_table = QTableWidget(0, 5)
        self.motif_table.setHorizontalHeaderLabels(["Motif", "Matched", "Start", "End", "Strand"])
        self.motif_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.motif_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        ml.addWidget(self.motif_table, 1)
        self.motif_info = QLabel("Search degenerate DNA/RNA motifs using IUPAC symbols.")
        self.motif_info.setObjectName("hint")
        ml.addWidget(self.motif_info)
        self.motif_export = QPushButton("Export motif hits (CSV)")
        self.motif_export.clicked.connect(self.export_motif_hits)
        ml.addWidget(self.motif_export)
        self.tabs.addTab(mw, "Motif Search")

        # Pairwise alignment
        aw = QWidget()
        al = QVBoxLayout(aw)
        ar = QHBoxLayout()
        ar.addWidget(QLabel("Mode"))
        self.align_mode = QComboBox()
        self.align_mode.addItems(["Global (Needleman–Wunsch)", "Local (Smith–Waterman)"])
        ar.addWidget(self.align_mode)
        self.align_run = QPushButton("Align sequences")
        self.align_run.setObjectName("primary")
        self.align_run.clicked.connect(self.run_pairwise_alignment)
        ar.addWidget(self.align_run)
        al.addLayout(ar)
        al.addWidget(QLabel("Second sequence (FASTA or raw sequence):"))
        self.align_seq_edit = QPlainTextEdit()
        self.align_seq_edit.setMaximumHeight(110)
        self.align_seq_edit.setPlaceholderText(">reference\nPaste a second sequence here")
        al.addWidget(self.align_seq_edit)
        self.align_summary = QTextBrowser()
        self.align_summary.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        self.align_summary.setHtml("<p class='hint'>Enter a sequence above and run alignment.</p>")
        al.addWidget(self.align_summary, 1)
        self.align_export = QPushButton("Export alignment (TXT)")
        self.align_export.clicked.connect(self.export_alignment)
        al.addWidget(self.align_export)
        self.tabs.addTab(aw, "Pairwise Alignment")

        # In-silico primer-pair candidate generation
        self.tabs.addTab(self._bench_tab(), "Primers, PCR && cloning")
        self.tabs.addTab(self._rnafold_tab(), "RNA structure")
        self.tabs.addTab(self._guides_tab(), "CRISPR guides")
        self.tabs.addTab(self._engineering_tab(), "Point mutations")
        return self.tabs

    # -------------------------------------------------------------- input

    # --------------------------------------------------------- RNA structure
    def _rnafold_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Temperature (°C)"))
        self.fold_temp = QDoubleSpinBox()
        self.fold_temp.setRange(-10.0, 100.0)
        self.fold_temp.setSingleStep(1.0)
        self.fold_temp.setValue(37.0)
        r.addWidget(self.fold_temp)
        r.addWidget(QLabel("Pair-probability cutoff"))
        self.fold_cutoff = QDoubleSpinBox()
        self.fold_cutoff.setRange(0.0, 1.0)
        self.fold_cutoff.setSingleStep(0.01)
        self.fold_cutoff.setDecimals(2)
        self.fold_cutoff.setValue(0.05)
        r.addWidget(self.fold_cutoff)
        self.btn_fold = QPushButton("Fold the sequence above")
        self.btn_fold.setObjectName("primary")
        self.btn_fold.clicked.connect(self.run_fold)
        r.addWidget(self.btn_fold)
        r.addStretch(1)
        lay.addLayout(r)

        self.fold_note = QLabel(
            "Folds the sequence in the input box (DNA T is read as U, 4–2,000 nt). "
            "Runs locally through ViennaRNA — nothing is sent anywhere.")
        self.fold_note.setObjectName("hint")
        self.fold_note.setWordWrap(True)
        lay.addWidget(self.fold_note)

        self.fold_view = QTextBrowser()
        self.fold_view.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        lay.addWidget(self.fold_view, 1)
        self.fold_limits = QLabel("")
        self.fold_limits.setObjectName("hint")
        self.fold_limits.setWordWrap(True)
        lay.addWidget(self.fold_limits)
        return w

    def run_fold(self):
        self.run_job(core_rnafold.fold_rna,
                     (self.seq_edit.toPlainText(), self.fold_temp.value(),
                      self.fold_cutoff.value()),
                     self._fold_done, "Folding...", (self.btn_fold,))

    def _fold_done(self, res):
        self.fold = res
        self.fold_note.setText(
            f"<b>{res['length_nt']} nt at {res['temperature_c']:g} °C</b> — "
            f"MFE {res['mfe_energy_kcal_mol']:.2f} kcal/mol, ensemble "
            f"{res['ensemble_free_energy_kcal_mol']:.2f} kcal/mol. The ensemble "
            "value sits at or below the MFE because it sums over every structure, "
            "not just the best one.")

        def ruler(seq: str, structure: str, width: int = 60) -> str:
            rows = []
            for i in range(0, len(seq), width):
                rows.append(f"{i + 1:>6}  {seq[i:i + width]}")
                rows.append(f"        {structure[i:i + width]}")
                rows.append("")
            return "\n".join(rows)

        pairs = res["base_pairs_above_probability_cutoff"][:60]
        rows = "".join(
            f"<tr><td align=right>{p['left_position_1based']}</td>"
            f"<td align=right>{p['right_position_1based']}</td>"
            f"<td align=right>{p['probability']:.3f}</td></tr>" for p in pairs)
        more = ("" if len(res["base_pairs_above_probability_cutoff"]) <= 60 else
                f"<p class=hint>Showing the 60 most probable of "
                f"{len(res['base_pairs_above_probability_cutoff'])} pairs above the cutoff.</p>")
        self.fold_view.setHtml(
            "<h3>Minimum free energy structure</h3><pre>"
            + ruler(res["sequence_rna_5_to_3"], res["mfe_structure_dot_bracket"])
            + "</pre><h3>Centroid structure</h3><pre>"
            + ruler(res["sequence_rna_5_to_3"], res["centroid_structure_dot_bracket"])
            + f"</pre><p>Centroid distance {res['centroid_distance']:.2f}.</p>"
            + f"<h3>Base pairs above p &ge; {res['base_pair_probability_cutoff']:g}</h3>"
            + ("<p>None.</p>" if not pairs else
               "<table cellpadding=4><tr><th>i</th><th>j</th><th>probability</th></tr>"
               + rows + "</table>" + more))
        self.fold_limits.setText(f"<b>Method.</b> {res['method']}. "
                                 f"<b>Limitations.</b> {res['limitations']}")
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Sequence Analysis",
                f"RNA secondary structure, {res['length_nt']} nt at {res['temperature_c']:g} °C",
                subject=f"{res['length_nt']} nt",
                params={"temperature_c": res["temperature_c"],
                        "probability_cutoff": res["base_pair_probability_cutoff"]},
                result={"mfe_kcal_mol": res["mfe_energy_kcal_mol"],
                        "mfe_structure": res["mfe_structure_dot_bracket"],
                        "method": res["method"], "limitations": res["limitations"]},
                provenance=res["provenance"])
            self.shell.refresh_history()

    # ------------------------------------------------------- CRISPR guides
    def _bench_tab(self):
        """Where the bench tools went, and a way to get there with this sequence.

        Primer design and the primer check used to be here as well as in the
        Molecular Biology Workbench. Two copies meant two answers: this page
        scored candidates one way and the workbench another. There is one copy
        now, in the workbench, and these buttons carry the sequence to it so
        nothing has to be pasted twice.
        """
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel(
            "Primer design, primer checking, PCR and qPCR planning, digital PCR, "
            "gel sizing, restriction digestion and assembly all live in one "
            "place: the Molecular Biology Workbench. These buttons open it with "
            "the sequence loaded above.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        for label, tab, why in (
                ("Design primers for this sequence", "Primer design",
                 "Nearest-neighbour Tm, hairpin and dimer screen, product size, "
                 "local specificity against a FASTA, and Primer-BLAST."),
                ("Cut this sequence with enzymes", "Cloning",
                 "Real cut offsets and overhangs, circular templates, and which "
                 "ends can be ligated to which."),
                ("Assemble this into a construct", "Assembly",
                 "Gibson by terminal homology and Golden Gate by fusion site, "
                 "each refusing a design that cannot work."),
                ("Check this as a coding sequence", "CDS",
                 "Reading frame, internal stops, what a variant does to the "
                 "protein, and expression flags."),
                ("Scan a guide against a reference", "CRISPR",
                 "Every site within the mismatch budget, with its seed "
                 "mismatches.")):
            row = QHBoxLayout()
            btn = QPushButton(label)
            btn.clicked.connect(lambda _=False, t=tab: self._to_workbench(t))
            btn.setMinimumWidth(260)
            row.addWidget(btn)
            note = QLabel(why)
            note.setObjectName("hint")
            note.setWordWrap(True)
            row.addWidget(note, 1)
            lay.addLayout(row)
        note = QLabel(
            "qPCR analysis of a plate or a CSV -- delta delta Ct and primer "
            "efficiency -- is in Transcriptomics, next to the expression data "
            "it belongs with.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch(1)
        return w

    def _to_workbench(self, tab: str):
        if self.shell is None or not hasattr(self.shell, "open_molecular_biology"):
            QMessageBox.information(
                self, "Sequence Analysis",
                "The Molecular Biology Workbench is reached from the main "
                "window; this panel is running on its own.")
            return
        self.shell.open_molecular_biology(self.seq_edit.toPlainText(), tab)

    def _guides_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(QLabel("Keep spacers with GC% between"))
        self.gc_min = QDoubleSpinBox(); self.gc_min.setRange(0, 100); self.gc_min.setValue(40)
        self.gc_max = QDoubleSpinBox(); self.gc_max.setRange(0, 100); self.gc_max.setValue(70)
        row.addWidget(self.gc_min); row.addWidget(QLabel("and")); row.addWidget(self.gc_max)
        self.guides_pass_only = QCheckBox("Only show spacers that pass")
        self.guides_pass_only.setChecked(True)
        row.addWidget(self.guides_pass_only)
        row.addStretch(1)
        btn = QPushButton("Find SpCas9 guides in the loaded sequence")
        btn.setObjectName("primary")
        btn.clicked.connect(self.find_guides)
        row.addWidget(btn)
        lay.addLayout(row)
        self.guides_note = QLabel("Load a DNA sequence above, then search.")
        self.guides_note.setObjectName("hint")
        self.guides_note.setWordWrap(True)
        lay.addWidget(self.guides_note)
        self.guides_table = QTableWidget(0, 7)
        self.guides_table.setHorizontalHeaderLabels(
            ["Spacer (5'→3')", "PAM", "Strand", "Start", "End", "GC %", "Flags"])
        self.guides_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.guides_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.guides_table.verticalHeader().hide()
        lay.addWidget(self.guides_table, 1)
        return w

    def find_guides(self):
        if not self.current or not self.current.sequence:
            QMessageBox.information(self, "CRISPR guides", "Load a DNA sequence first.")
            return
        try:
            res = core_guides.design_spcas9_guides(
                self.current.sequence, self.gc_min.value(), self.gc_max.value())
        except ValueError as exc:
            QMessageBox.warning(self, "CRISPR guides", explain_error(exc))
            return
        rows = [g for g in res["candidates"]
                if g["passes_gc_filter"] or not self.guides_pass_only.isChecked()]
        passing = sum(1 for g in res["candidates"] if g["passes_gc_filter"])
        self.guides_note.setText(
            f"<b>{res['candidate_count']} NGG sites</b> in {res['input_length']} bp; "
            f"{passing} inside the GC window. "
            "These are sequence matches only — no off-target search, no activity score. "
            "Screen them, do not rank them.")
        self.guides_table.setRowCount(len(rows))
        for r, g in enumerate(rows):
            cells = [g["spacer_5_to_3"], g["pam_5_to_3"], g["strand"],
                     str(g["target_start_1based"]), str(g["target_end_1based"]),
                     f"{g['gc_percent']:.1f}", "; ".join(g["heuristic_warnings"])]
            for c, text in enumerate(cells):
                it = QTableWidgetItem(text)
                if c == 0:
                    it.setFont(QFont("Consolas"))
                if not g["passes_gc_filter"]:
                    it.setForeground(QColor("#fbbf24"))
                self.guides_table.setItem(r, c, it)
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Sequence Analysis", f"SpCas9 guides in {self.current.name}",
                subject=self.current.name,
                params={"gc_min": self.gc_min.value(), "gc_max": self.gc_max.value()},
                result={"candidate_count": res["candidate_count"], "passing": passing,
                        "method": res["method"], "limitations": res["limitations"]},
                provenance="local NGG enumeration")
            self.shell.refresh_history()

    # ------------------------------------------------------ point mutations
    def _engineering_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(QLabel("Substitutions"))
        self.edits = QLineEdit("A1T; C5G")
        self.edits.setPlaceholderText("reference residue, 1-based position, new residue — "
                                      "e.g. A12G; C15T")
        row.addWidget(self.edits, 1)
        self.edit_coding = QCheckBox("Compare translations")
        row.addWidget(self.edit_coding)
        btn = QPushButton("Apply")
        btn.setObjectName("primary")
        btn.clicked.connect(self.apply_edits)
        row.addWidget(btn)
        lay.addLayout(row)
        hint = QLabel("Each edit states the residue you expect to find. If the sequence "
                      "has something else there, the edit is refused rather than applied "
                      "silently — that catches an off-by-one before it reaches an order form.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.edit_out = QTextBrowser()
        self.edit_out.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        lay.addWidget(self.edit_out, 1)
        return w

    def apply_edits(self):
        if not self.current or not self.current.sequence:
            QMessageBox.information(self, "Point mutations", "Load a sequence first.")
            return
        kind = self._kind(self.current.sequence)
        molecule = {"dna": "DNA", "rna": "RNA", "protein": "Protein"}.get(kind, "DNA")
        try:
            res = core_engineering.design_sequence_variants(
                self.current.sequence, molecule, self.edits.text(),
                self.edit_coding.isChecked() and molecule in ("DNA", "RNA"))
        except ValueError as exc:
            self.edit_out.setHtml(f"<p style='color:#fb7185'><b>Refused:</b> {exc}</p>")
            return
        subs = ", ".join(f"{e['reference']}{e['position']}{e['alternate']}"
                         for e in res["substitutions"])
        html = [f"<p><b>{molecule}</b>, {res['length']} residues · applied {subs}</p>",
                "<p><b>Original</b><br>" + _wrap(res["input_sequence"]) + "</p>",
                "<p><b>Designed</b><br>" + _wrap(res["designed_sequence"]) + "</p>"]
        for key in ("original_translation", "designed_translation",
                    "translation_changed", "protein_consequences"):
            if res.get(key) is not None:
                html.append(f"<p><b>{key.replace('_', ' ').capitalize()}</b><br>"
                            f"{res[key]}</p>")
        html.append(f"<p style='color:#8fa8ba;font-size:11px'>{res['limitations']}</p>")
        self.edit_out.setHtml("".join(html))
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Sequence Analysis", f"Point mutations in {self.current.name}",
                subject=subs, params={"molecule": molecule, "edits": self.edits.text()},
                result=res, provenance="applied locally, reference residues checked")
            self.shell.refresh_history()

    def _kind(self, seq: str) -> str:
        choice = self.kind_box.currentText()
        return cs.detect_kind(seq) if choice == "Auto-detect" else choice.lower()

    def _on_text(self):
        recs = cs.parse_fasta(self.seq_edit.toPlainText())
        same = [r.name for r in recs] == [r.name for r in self.records]
        self.records = recs
        if not same:
            self.rec_box.blockSignals(True)
            self.rec_box.clear()
            self.rec_box.addItems([f"{i + 1}. {r.name} ({len(r.sequence)})"
                                   for i, r in enumerate(recs)] or ["—"])
            self.rec_box.blockSignals(False)
        if not recs:
            self.current = None
            self.info.setText("Nothing entered yet.")
            return
        i = min(max(0, self.rec_box.currentIndex()), len(recs) - 1)
        r = recs[i]
        r.kind = self._kind(r.sequence)
        self.current = r
        probs = cs.validate(r.sequence, r.kind)
        txt = f"<b>{r.kind.upper()}</b> · {len(r.sequence)} {'bp' if r.kind != 'protein' else 'aa'}"
        if len(recs) > 1:
            txt += f" · {len(recs)} records loaded"
        if probs:
            txt += "<br><span style='color:#fb7185'>" + "<br>".join(probs) + "</span>"
        self.info.setText(txt)

    def _pick_record(self):
        self._on_text()

    def open_file(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Open sequence", "", "Sequence files (*.fasta *.fa *.fna *.faa *.txt *.seq);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                self.seq_edit.setPlainText(fh.read())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read the file:\n{e}")
            return
        self.name_edit.setText(os.path.splitext(os.path.basename(path))[0])
        self.shell.set_status(f"Loaded {path}")

    def fetch_accession(self):
        acc = self.acc_edit.text().strip()
        if not acc:
            return
        if services.ACC_RE.match(acc.upper()):
            fn, args = services.fetch_uniprot_fasta, (acc,)
        else:
            db = "protein" if acc[:2].upper() in ("NP", "XP", "AP", "YP") else "nuccore"
            fn, args = services.ncbi_fetch, (acc, db)
        self.run_job(fn, args, self._got_fetch, f"Downloading {acc}...", (self.btn_fetch,))

    def _got_fetch(self, res):
        header, seq = res
        self.seq_edit.setPlainText(f">{header}\n{seq}")
        self.name_edit.setText(header.split()[0] if header.split() else "sequence")
        self.shell.set_status(f"Loaded {header[:70]}")

    # ----------------------------------------------------------- analysis
    def analyse(self):
        self._on_text()
        if not self.current or not self.current.sequence:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Please enter a sequence first.")
            return
        r = self.current
        probs = cs.validate(r.sequence, r.kind)
        if probs:
            QMessageBox.warning(self, "BIOINTELLIGENCE", "\n".join(probs))
            return
        name = self.name_edit.text().strip() or r.name
        if r.kind == "protein":
            self._analyse_protein(name, r)
        else:
            self._analyse_nucleotide(name, r)
        self.tabs.setCurrentIndex(0)
        if self.shell.project:
            self.shell.project.log_analysis(
                "Sequence Analysis", f"{r.kind.upper()} analysis of {name}", subject=name,
                params={"kind": r.kind, "length": len(r.sequence)},
                provenance="Biopython ProtParam / SeqUtils, local computation")
            self.shell.refresh_history()

    def _analyse_nucleotide(self, name, r):
        st = cs.nucleotide_stats(r.sequence, r.kind)
        h = [f"<h2>{name}</h2><p class=hint>{r.kind.upper()} · computed locally</p><table>"]
        rows = [("Length", f"{st['length']:,} {'nt'}"),
                ("GC content", f"{st['gc_percent']:.2f} %"),
                ("AT content", f"{st['at_percent']:.2f} %"),
                ("GC skew (G-C)/(G+C)", f"{st['gc_skew']:+.4f}"),
                ("AT skew (A-T)/(A+T)", f"{st['at_skew']:+.4f}"),
                ("Molecular weight (ssDNA/RNA)", f"{st['mw_kda']:,.1f} kDa"),
                ("Ambiguous bases", str(st["ambiguous"]))]
        for k, v in rows:
            h.append(f"<tr><td><b>{k}</b></td><td>{v}</td></tr>")
        h.append("</table><h3>Base composition</h3><table>")
        for b, c in st["counts"].items():
            if c or b != "Other":
                h.append(f"<tr><td>{b}</td><td>{c:,}</td><td>{st['percent'][b]:.2f} %</td></tr>")
        h.append("</table>")
        h.append("<p class=hint>Use the ORFs tab to find coding regions, Translation for the six "
                 "reading frames, and Restriction for cloning sites.</p>")
        self.summary.setHtml(_style(h))

        ax = self.comp_plot.fresh()
        labels = [b for b in st["counts"] if st["counts"][b] or b != "Other"]
        ax.bar(labels, [st["percent"][b] for b in labels], color=SERIES[:len(labels)])
        ax.set_ylabel("% of sequence")
        ax.set_title(f"Base composition — {name}")
        ax.grid(axis="y", alpha=0.3)
        self.comp_plot.draw_idle()
        self._redraw_window()
        self._fill_translation(r)
        self.hydro_plot.placeholder("Hydropathy applies to protein sequences")
        self.charge_plot.placeholder("Charge curve applies to protein sequences")
        self.find_orfs()

    def _analyse_protein(self, name, r):
        p = cs.protein_stats(r.sequence)
        if not p:
            QMessageBox.warning(self, "BIOINTELLIGENCE", "No standard amino acids found.")
            return
        verdict = ("stable" if p["stable"] else "unstable")
        h = [f"<h2>{name}</h2><p class=hint>Protein · values from Biopython ProtParam</p><table>"]
        rows = [
            ("Length", f"{p['length']:,} aa"),
            ("Molecular weight", f"{p['mw_da']:,.1f} Da  ({p['mw_da'] / 1000:.2f} kDa)"),
            ("Theoretical pI", f"{p['pI']:.2f}"),
            ("Net charge at pH 7", f"{p['charge_pH7']:+.2f}"),
            ("Negatively charged (D+E)", str(p["neg_residues"])),
            ("Positively charged (R+K)", str(p["pos_residues"])),
            ("Instability index", f"{p['instability_index']:.2f} → predicted <b>{verdict}</b> "
                                  f"(&lt; 40 = stable)"),
            ("Aliphatic index", f"{p['aliphatic_index']:.2f}"),
            ("GRAVY (Kyte-Doolittle)", f"{p['gravy']:.3f} "
                                       f"({'hydrophobic' if p['gravy'] > 0 else 'hydrophilic'})"),
            ("Aromaticity", f"{p['aromaticity']:.3f}"),
            ("Ext. coefficient (reduced Cys)", f"{p['ext_reduced']:,} M⁻¹cm⁻¹"),
            ("Ext. coefficient (cystines)", f"{p['ext_cystines']:,} M⁻¹cm⁻¹"),
            ("Abs 0.1% (1 g/L), reduced", f"{p['abs_reduced']:.3f}"),
            ("Secondary structure fractions",
             f"helix {p['helix_frac'] * 100:.1f} % · turn {p['turn_frac'] * 100:.1f} % · "
             f"sheet {p['sheet_frac'] * 100:.1f} %"),
        ]
        for k, v in rows:
            h.append(f"<tr><td><b>{k}</b></td><td>{v}</td></tr>")
        h.append("</table>")
        tm = cs.predict_tm_regions(r.sequence)
        if tm:
            spans = ", ".join(f"{a}–{b}" for a, b in tm)
            h.append(f"<h3>Possible transmembrane regions</h3><p>{spans}</p>"
                     "<p class=hint>This is a simple Kyte-Doolittle hydropathy screen, not a "
                     "trained predictor such as DeepTMHMM. Treat it as a hint to check, not an "
                     "annotation.</p>")
        else:
            h.append("<p class=hint>No strongly hydrophobic stretches found by the "
                     "Kyte-Doolittle screen.</p>")
        h.append("<p class=hint>Extinction coefficients assume the protein is measured in water "
                 "at 280 nm. The instability index is a sequence-based prediction (Guruprasad "
                 "et al.), not a measurement.</p>")
        self.summary.setHtml(_style(h))

        ax = self.comp_plot.fresh()
        comp = p["composition"]
        order = sorted(cs.AA20, key=lambda a: comp[a], reverse=True)
        ax.bar(order, [comp[a] for a in order], color="#38bdf8")
        ax.set_ylabel("% of residues")
        ax.set_title(f"Amino acid composition — {name}")
        ax.grid(axis="y", alpha=0.3)
        self.comp_plot.draw_idle()
        self.window_plot.placeholder("GC window applies to nucleotide sequences")
        self._redraw_protein_plots()
        self.trans_view.setHtml("<p style='color:#8899aa'>Translation applies to "
                                "nucleotide sequences.</p>")
        self.orf_table.setRowCount(0)
        self.enz_table.setRowCount(0)

    def _redraw_window(self):
        r = self.current
        if not r or r.kind == "protein":
            return
        xs, ys = cs.gc_window(r.sequence, self.win_spin.value())
        ax = self.window_plot.fresh()
        if xs:
            ax.plot(xs, ys, color="#22d3ee", lw=1.2)
            ax.axhline(sum(ys) / len(ys), color="#fbbf24", ls="--", lw=0.9,
                       label=f"mean {sum(ys) / len(ys):.1f}%")
            ax.legend(loc="upper right", fontsize=7)
        ax.set_xlabel("Position (nt)")
        ax.set_ylabel("GC %")
        ax.set_title(f"GC content, {self.win_spin.value()} nt sliding window")
        ax.grid(alpha=0.3)
        self.window_plot.draw_idle()

    def _redraw_protein_plots(self):
        r = self.current
        if not r or r.kind != "protein":
            return
        xs, ys = cs.hydropathy_window(r.sequence, self.hyd_spin.value())
        ax = self.hydro_plot.fresh()
        if xs:
            ax.plot(xs, ys, color="#22d3ee", lw=1.1)
            ax.axhline(0, color="#7d93a6", lw=0.8)
            ax.axhline(1.6, color="#fb7185", ls="--", lw=0.9, label="1.6 (membrane hint)")
            ax.fill_between(xs, ys, 0, where=[y > 0 for y in ys], color="#22d3ee", alpha=0.18)
            ax.legend(loc="upper right", fontsize=7)
        ax.set_xlabel("Residue")
        ax.set_ylabel("Hydropathy")
        ax.set_title(f"Kyte-Doolittle hydropathy, window {self.hyd_spin.value()}")
        ax.grid(alpha=0.3)
        self.hydro_plot.draw_idle()

        px, py = cs.charge_curve(r.sequence)
        ax2 = self.charge_plot.fresh()
        if px:
            ax2.plot(px, py, color="#818cf8", lw=1.3)
            ax2.axhline(0, color="#7d93a6", lw=0.8)
            pi = cs.protein_stats(r.sequence)["pI"]
            ax2.axvline(pi, color="#fbbf24", ls="--", lw=1.0, label=f"pI {pi:.2f}")
            ax2.legend(loc="upper right", fontsize=7)
        ax2.set_xlabel("pH")
        ax2.set_ylabel("Net charge")
        ax2.set_title("Net charge vs pH")
        ax2.grid(alpha=0.3)
        self.charge_plot.draw_idle()

    def _fill_translation(self, r):
        frames = cs.translate_frames(r.sequence, self.table_box.currentText(), r.kind)
        out = ["<div style='font-family:Consolas,monospace'>"]
        for key in ("+1", "+2", "+3", "-1", "-2", "-3"):
            p = frames.get(key, "")
            stops = p.count("*")
            body = p.replace("*", "<span style='background:#fb7185;color:#111'>*</span>")
            wrapped = "<br>".join(body[i:i + 60] for i in range(0, len(body), 60)) if len(body) < 40000 else body
            out.append(f"<b>Frame {key}</b> &nbsp; {len(p)} aa, {stops} stop codons<br>{wrapped}<br><br>")
        out.append("</div>")
        self.trans_view.setHtml("".join(out))

    def find_orfs(self):
        r = self.current
        if not r or r.kind == "protein":
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "ORF search needs a DNA or RNA sequence.")
            return
        self.orfs = cs.find_orfs(r.sequence, self.orf_min.value(),
                                 self.table_box.currentText(), self.atg_only.isChecked(), r.kind)
        self.orf_table.setRowCount(len(self.orfs))
        for i, o in enumerate(self.orfs):
            vals = [o.strand, str(o.frame), f"{o.start:,}", f"{o.end:,}", f"{o.aa_length:,}",
                    o.protein[:45] + ("..." if len(o.protein) > 45 else "")]
            for c, v in enumerate(vals):
                self.orf_table.setItem(i, c, QTableWidgetItem(v))
        self.orf_table.resizeColumnsToContents()
        self.orf_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self._fill_translation(r)
        self.shell.set_status(f"{len(self.orfs)} ORFs of at least {self.orf_min.value()} aa")

    def _use_orf(self, row, _col):
        if 0 <= row < len(self.orfs):
            o = self.orfs[row]
            base = self.name_edit.text().strip() or (self.current.name if self.current else "orf")
            self.kind_box.setCurrentText("Protein")
            self.name_edit.setText(f"{base}_ORF{row + 1}")
            self.seq_edit.setPlainText(cs.to_fasta(f"{base}_ORF{row + 1}", o.protein))
            self.analyse()

    def find_sites(self):
        r = self.current
        if not r or r.kind == "protein":
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Restriction analysis needs a DNA sequence.")
            return
        names = [n.strip() for n in self.enz_edit.text().split(",") if n.strip()]
        try:
            rows = cs.restriction_sites(r.sequence, names or None,
                                        self.linear_chk.isChecked(), self.uniq_only.isChecked())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE",
                                f"Could not run restriction analysis:\n{e}\n\n"
                                "Check the enzyme names (e.g. EcoRI, BamHI, HindIII).")
            return
        self.enz_rows = rows
        self.enz_table.setRowCount(len(rows))
        for i, d in enumerate(rows):
            pos = ", ".join(str(p) for p in d["positions"][:12])
            if len(d["positions"]) > 12:
                pos += f" ... (+{len(d['positions']) - 12})"
            for c, v in enumerate([d["enzyme"], d["site"], str(d["n_cuts"]), d["overhang"], pos]):
                self.enz_table.setItem(i, c, QTableWidgetItem(v))
        self.enz_table.resizeColumnsToContents()
        self.enz_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.shell.set_status(f"{len(rows)} enzymes listed "
                              f"({'unique cutters only' if self.uniq_only.isChecked() else 'all cutters'})")

    def export_sites(self):
        rows = getattr(self, "enz_rows", [])
        if not rows:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run 'Find sites' first.")
            return
        path = self.shell.ask_save("restriction_sites.csv", "CSV (*.csv)")
        if not path:
            return
        csv_text = cs.table_to_csv(
            ["Enzyme", "Site", "Cuts", "Overhang", "Positions"],
            [[d["enzyme"], d["site"], d["n_cuts"], d["overhang"],
              " ".join(map(str, d["positions"]))] for d in rows])
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(csv_text)
        self.shell.saved(path, "restriction sites")

    def export_motif_hits(self):
        rows = getattr(self, "motif_rows", None)
        if rows is None:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run motif search first.")
            return
        path = self.shell.ask_save("motif_hits.csv", "CSV (*.csv)")
        if not path:
            return
        csv_text = cs.table_to_csv(
            ["Motif", "Matched", "Start", "End", "Strand"],
            [[r["motif"], r["matched"], r["start"], r["end"], r["strand"]] for r in rows])
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(csv_text)
        self.shell.saved(path, "motif hits")

    def export_alignment(self):
        text = self.align_summary.toPlainText().strip()
        if not text or text.startswith("Enter a sequence"):
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run an alignment first.")
            return
        path = self.shell.ask_save("pairwise_alignment.txt", "Text (*.txt)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        self.shell.saved(path, "alignment")

    def run_motif_search(self):
        self._on_text()
        if not self.current or self.current.kind == "protein":
            QMessageBox.information(self, "BIOINTELLIGENCE", "Motif search needs a DNA or RNA sequence.")
            return
        motif = self.motif_edit.text().strip()
        try:
            rows = cs.motif_search(self.current.sequence, motif,
                                   self.current.kind, self.motif_both.isChecked())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Motif search failed:\n{e}")
            return
        self.motif_rows = rows
        self.motif_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            vals = [row["motif"], row["matched"], str(row["start"]), str(row["end"]), row["strand"]]
            for j, value in enumerate(vals):
                self.motif_table.setItem(i, j, QTableWidgetItem(value))
        self.motif_info.setText(f"{len(rows)} motif hit(s). Coordinates are 1-based inclusive.")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Sequence Analysis / Motif Search", f"Motif {motif}",
                subject=self.name_edit.text().strip() or self.current.name,
                params={"motif": motif, "both_strands": self.motif_both.isChecked()},
                result={"hits": rows},
                provenance="Local IUPAC regex search; coordinates 1-based inclusive")
            self.shell.refresh_history()
        self.shell.set_status(f"Motif search: {len(rows)} hit(s)")

    def run_pairwise_alignment(self):
        self._on_text()
        if not self.current:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Enter the first sequence.")
            return
        other_text = self.align_seq_edit.toPlainText().strip()
        records = cs.parse_fasta(other_text)
        if not records:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Enter a second sequence.")
            return
        a = self.current.sequence
        b = records[0].sequence
        mode = "global" if self.align_mode.currentIndex() == 0 else "local"
        try:
            result = cs.pairwise_align(a, b, mode=mode)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Alignment failed:\n{e}")
            return
        width = 80
        blocks = []
        aa, bb = result["sequence_a"], result["sequence_b"]
        for start in range(0, len(aa), width):
            x, y = aa[start:start+width], bb[start:start+width]
            mid = "".join("|" if c == d and c != "-" else " " for c, d in zip(x, y))
            blocks.append(f"A {start+1:>7}  {x}\n                 {mid}\nB {start+1:>7}  {y}")
        self.align_summary.setPlainText(
            f"Algorithm: {result['algorithm']}\nMode: {mode}\nScore: {result['score']:.2f}\n"
            f"Identity: {result['identity_percent']:.2f}%\n"
            f"Aligned residue pairs: {result['residue_pairs']}\n"
            f"Optimal alignments reported: {result['alignments_found']}\n\n" + "\n\n".join(blocks))
        if self.shell.project:
            self.shell.project.log_analysis(
                "Sequence Analysis / Pairwise Alignment", f"{mode.title()} alignment",
                subject=self.name_edit.text().strip() or self.current.name,
                params={"mode": mode, "match": 2.0, "mismatch": -1.0,
                        "open_gap": -5.0, "extend_gap": -0.5},
                result={k: v for k, v in result.items()},
                provenance="Biopython PairwiseAligner")
            self.shell.refresh_history()
        self.shell.set_status(f"{mode.title()} alignment complete · {result['identity_percent']:.2f}% identity")

    def _save_plot(self, plot, tag):
        name = safe_name(self.name_edit.text() or (self.current.name if self.current else "plot"))
        path = self.shell.ask_save(f"{name}_{tag}.png", "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")

    def save_to_project(self):
        self._on_text()
        if not self.current:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Nothing to save.")
            return
        if not self.shell.project:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Create or open a project first (Project tab).")
            return
        r = self.current
        name = self.name_edit.text().strip() or r.name
        self.shell.project.add_sequence(name, r.kind, r.sequence, r.description, "pasted/loaded")
        self.shell.refresh_history()
        self.shell.set_status(f"Saved '{name}' to project {self.shell.project.name}")

    def send_to_structure(self):
        self._on_text()
        if not self.current:
            return
        r = self.current
        if r.kind != "protein":
            if self.orfs:
                seq = self.orfs[0].protein
            else:
                QMessageBox.information(self, "BIOINTELLIGENCE",
                                        "Find an ORF first, or switch the type to Protein.")
                return
        else:
            seq = r.sequence
        self.shell.send_to_structure(self.name_edit.text().strip() or r.name, seq)

    def load_sequence(self, name: str, seq: str, kind: str = ""):
        self.name_edit.setText(name)
        if kind:
            self.kind_box.setCurrentText(kind.capitalize())
        self.seq_edit.setPlainText(cs.to_fasta(name, seq))
        self._on_text()


def _style(parts: list[str]) -> str:
    return ("<style>td{padding:3px 10px;vertical-align:top} h2{margin:4px 0} "
            "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px}"
            "p.hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>" + "".join(parts))
