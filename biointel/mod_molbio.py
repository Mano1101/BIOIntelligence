"""Molecular Biology Workbench: the bench work, from a sequence to a gel.

Nine tabs, one job each. Every result carries the method that produced it and
the limits of that method, because a number without either is not usable at a
bench.
"""
from __future__ import annotations

import html
import json
import os
import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QTextBrowser, QGroupBox,
                               QFormLayout, QComboBox, QPlainTextEdit,
                               QDoubleSpinBox, QSpinBox, QFileDialog,
                               QMessageBox, QCheckBox)

from .ui_tabs import ScrollTabWidget
from .widgets import JobMixin, explain_error
from . import core_cloning as cloning
from . import core_crispr_offtarget as offtarget
from . import core_expression_predict as expression
from . import core_gel as gel
from . import core_molecular_advanced as advanced
from . import core_molecular_workbench as bench
from . import core_peptide as peptide
from . import core_blast_urlapi as blast

DEMO_TEMPLATE = (
    "ATGGAGGAGCCGCAGTCAGATCCTAGCGTCGAGCCCCCTCTGAGTCAGGAAACATTTTCAGACCTATGGAAACTA"
    "CTTCCTGAAAACAACGTTCTGTCCCCCTTGCCGTCCCAAGCAATGGATGATTTGATGCTGTCCCCGGACGATATT"
    "GAACAATGGTTCACTGAAGACCCAGGTCCAGATGAAGCTCCCAGAATGCCAGAGGCTGCTCCCCGCGTGGCCCCT")


#: A small made-up construct that carries the common sites, so the cloning tab
#: has something to cut the moment it opens.
DEMO_PLASMID = (
    "GAATTCGCGGCCGCTTCTAGAACTAGTGGATCCCCCGGGCTGCAGGAATTCGATATCAAGCTTATCGATACCGTC"
    "GACCTCGAGGGGGGGCCCGGTACCCAATTCGCCCTATAGTGAGTCGTATTACGCGCGCTCACTGGCCGTCGTTTT"
    "ACAACGTCGTGACTGGGAAAACCCTGGCGTTACCCAACTTAATCGCCTTGCAGCACATCCCCCTTTCGCCAGCTG"
    "GCGTAATAGCGAAGAGGCCCGCACCGATCGCCCTTCCCAACAGTTGCGCAGCCTGAATGGCGAATGGAAGCTTGC"
    "ATGCCTGCAGGTCGACTCTAGAGGATCCCCGGGTACCGAGCTCGAATTCACTGGCCGTCGTTTTACAACGTCGTG")


def _pretty(payload) -> str:
    """Render a result dict as readable HTML, method and limits last."""
    if isinstance(payload, str):
        return f"<pre>{html.escape(payload)}</pre>"
    if not isinstance(payload, dict):
        return f"<pre>{html.escape(json.dumps(payload, indent=2, default=str))}</pre>"
    tail_keys = ("method", "reference", "interpretation", "note",
                 "not_predicted", "limitations", "warnings", "blocked", "notes")
    head = {k: v for k, v in payload.items() if k not in tail_keys}
    parts = [f"<pre>{html.escape(json.dumps(head, indent=2, default=str))}</pre>"]
    for key in ("blocked", "warnings"):
        items = payload.get(key) or []
        if items:
            colour = "#b00020" if key == "blocked" else "#9a6700"
            label = "Blocked" if key == "blocked" else "Warnings"
            parts.append(f"<p style='color:{colour}'><b>{label}</b></p><ul>"
                         + "".join(f"<li>{html.escape(str(i))}</li>" for i in items)
                         + "</ul>")
    for key in ("notes", "interpretation", "method", "reference", "note",
                "not_predicted"):
        value = payload.get(key)
        if not value:
            continue
        if isinstance(value, list):
            parts.append(f"<p><b>{key.replace('_', ' ').capitalize()}</b></p><ul>"
                         + "".join(f"<li>{html.escape(str(i))}</li>" for i in value)
                         + "</ul>")
        else:
            parts.append(f"<p><b>{key.replace('_', ' ').capitalize()}:</b> "
                         f"{html.escape(str(value))}</p>")
    limits = payload.get("limitations") or []
    if limits:
        if isinstance(limits, str):
            limits = [limits]
        parts.append("<p style='color:#667'><b>What this does not tell you</b></p>"
                     "<ul style='color:#667'>"
                     + "".join(f"<li>{html.escape(str(i))}</li>" for i in limits)
                     + "</ul>")
    return "".join(parts)


class MolBioPanel(QWidget, JobMixin):
    TITLE = "Molecular Biology Workbench"

    def __init__(self, shell=None):
        super().__init__()
        self.shell = shell
        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        head = QLabel("Molecular Biology Workbench")
        head.setObjectName("h1")
        root.addWidget(head)
        sub = QLabel(
            "Sequence to primer to PCR to gel, and the cloning in between. "
            "Everything runs on this computer with no internet, apart from the "
            "two BLAST buttons, which open NCBI in your browser.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._tab_sequence(), "Sequence")
        self.tabs.addTab(self._tab_primers(), "Primer design")
        self.tabs.addTab(self._tab_pcr(), "PCR && qPCR")
        self.tabs.addTab(self._tab_dpcr(), "Digital PCR")
        self.tabs.addTab(self._tab_gel(), "Gel")
        self.tabs.addTab(self._tab_cloning(), "Cloning")
        self.tabs.addTab(self._tab_assembly(), "Assembly")
        self.tabs.addTab(self._tab_cds(), "CDS && expression")
        self.tabs.addTab(self._tab_offtarget(), "CRISPR off-target")
        self.tabs.addTab(self._tab_peptide(), "Peptides")
        root.addWidget(self.tabs, 1)

    def receive_sequence(self, sequence: str = "", tab: str = ""):
        """Load a sequence sent from another page and show the right tab."""
        text = "".join(l for l in (sequence or "").splitlines()
                       if not l.startswith(">"))
        if text:
            for box in (self.seq_in, self.pr_template, self.cl_seq, self.cds_seq):
                box.setPlainText(text)
        if tab:
            for i in range(self.tabs.count()):
                if tab.lower() in self.tabs.tabText(i).replace("&&", "&").lower():
                    self.tabs.setCurrentIndex(i)
                    break

    def _tab_peptide(self):
        """What to check before ordering a peptide, and after it arrives."""
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(
            "Mass arithmetic to check a certificate of analysis against, the "
            "liabilities that make a sequence hard to make, and what degrades "
            "once it is in solution."))
        box = QGroupBox("Peptide")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.pep_seq = QLineEdit("CYIQNCPLG")
        self.pep_seq.setPlaceholderText("One-letter sequence, N to C")
        self.pep_n = QComboBox()
        self.pep_c = QComboBox()
        for name, record in sorted(peptide.TERMINAL_MODIFICATIONS.items()):
            if record["where"] in ("N", "both"):
                self.pep_n.addItem(name)
            if record["where"] in ("C", "both"):
                self.pep_c.addItem(name)
        # Sorted for reading, defaulted deliberately: an unmodified peptide
        # is the common case, and a combo that opens on whatever sorts first
        # silently adds 42 Da to every mass. This is the third combo in this
        # application to need saying out loud.
        self.pep_n.setCurrentText("free")
        self.pep_c.setCurrentText("free")
        self.pep_ss = QSpinBox()
        self.pep_ss.setRange(0, 20)
        self.pep_ss.setValue(0)
        self.pep_ph = QDoubleSpinBox()
        self.pep_ph.setRange(0.0, 14.0)
        self.pep_ph.setSingleStep(0.5)
        self.pep_ph.setValue(7.4)
        form.addRow("Sequence", self.pep_seq)
        form.addRow("N terminus", self.pep_n)
        form.addRow("C terminus", self.pep_c)
        form.addRow("Disulphide bonds", self.pep_ss)
        form.addRow("pH for the charge", self.pep_ph)
        lay.addWidget(box)
        lay.addLayout(self._row(
            self._button("Everything", self.pep_all, primary=True),
            self._button("Mass and expected ions", self.pep_mass),
            self._button("Can it be synthesised?", self.pep_synth),
            self._button("What degrades?", self.pep_stability),
            self._button("How do I dissolve it?", self.pep_solubility),
            self._button("Net charge at this pH", self.pep_charge)))
        self.pep_out = self._out()
        lay.addWidget(self.pep_out, 1)
        return w

    def _pep_args(self):
        return (self.pep_seq.text().strip(), self.pep_n.currentText(),
                self.pep_c.currentText())

    def pep_mass(self):
        seq, n, c = self._pep_args()
        self._guard(self.pep_out, peptide.masses, seq, n, c,
                    self.pep_ss.value())

    def pep_synth(self):
        self._guard(self.pep_out, peptide.synthesis_report,
                    self.pep_seq.text().strip())

    def pep_stability(self):
        self._guard(self.pep_out, peptide.stability_report,
                    self.pep_seq.text().strip())

    def pep_solubility(self):
        seq, n, c = self._pep_args()
        self._guard(self.pep_out, peptide.solubility_guidance, seq, n, c)

    def pep_charge(self):
        seq, n, c = self._pep_args()

        def work():
            ph = self.pep_ph.value()
            return {"pH": ph,
                    "net_charge": round(peptide.charge_at(seq, ph, n, c), 2),
                    "isoelectric_point": peptide.isoelectric_point(seq, n, c),
                    "method": "Henderson-Hasselbalch on each ionisable group.",
                    "limitations": [
                        "Standard pKa table. Tables differ, and neighbouring "
                        "residues shift a pKa by more than the difference "
                        "between tables."]}
        self._guard(self.pep_out, work)

    def pep_all(self):
        seq, n, c = self._pep_args()
        self._guard(self.pep_out, peptide.peptide_report, seq, n, c,
                    self.pep_ss.value())

    def _out(self, minimum=240) -> QTextBrowser:
        box = QTextBrowser()
        box.setOpenExternalLinks(True)
        box.setMinimumHeight(minimum)
        return box

    def _seq_box(self, text="") -> QPlainTextEdit:
        box = QPlainTextEdit(text)
        box.setMinimumHeight(90)
        box.setPlaceholderText("Paste DNA here. FASTA headers and spaces are fine.")
        return box

    def _row(self, *buttons) -> QHBoxLayout:
        row = QHBoxLayout()
        for b in buttons:
            row.addWidget(b)
        row.addStretch(1)
        return row

    def _button(self, label, slot, primary=False) -> QPushButton:
        b = QPushButton(label)
        if primary:
            b.setObjectName("primary")
        b.clicked.connect(slot)
        return b

    def _show(self, target: QTextBrowser, payload):
        target.setHtml(_pretty(payload))

    def _guard(self, target, fn, *args, **kwargs):
        """Run a computation and put either its result or its reason on screen."""
        try:
            self._show(target, fn(*args, **kwargs))
        except Exception as exc:                       # shown, never swallowed
            target.setHtml(f"<p style='color:#b00020'>{html.escape(explain_error(exc))}</p>")

    # ------------------------------------------------------------ sequence
    def _tab_sequence(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Paste a sequence and read it back any way you need."))
        self.seq_in = self._seq_box(DEMO_TEMPLATE)
        lay.addWidget(self.seq_in)
        lay.addLayout(self._row(
            self._button("Summary", self.seq_summary, primary=True),
            self._button("Reverse complement", self.seq_revcomp),
            self._button("Complement only", self.seq_complement),
            self._button("Translate (6 frames)", self.seq_translate),
            self._button("Open reading frames", self.seq_orfs)))
        self.seq_out = self._out()
        lay.addWidget(self.seq_out, 1)
        return w

    def _sequence(self) -> str:
        raw = self.seq_in.toPlainText()
        lines = [l for l in raw.splitlines() if not l.startswith(">")]
        return bench.clean_sequence("".join(lines))

    def seq_summary(self):
        def work():
            seq = self._sequence()
            return {"length_bp": len(seq),
                    "gc_percent": round(bench.gc_content(seq), 2),
                    "melting_temperature_wallace_c": bench.wallace_tm(seq),
                    "base_counts": {b: seq.count(b) for b in "ACGT"},
                    "first_60": seq[:60], "last_60": seq[-60:],
                    "method": "Base counting and the Wallace rule.",
                    "limitations": ["The Wallace rule is for short oligos. For a "
                                    "primer use the nearest-neighbour value on "
                                    "the primer tab."]}
        self._guard(self.seq_out, work)

    def seq_revcomp(self):
        self._guard(self.seq_out, lambda: {
            "reverse_complement": bench.reverse_complement(self._sequence()),
            "method": "A to T, G to C, then reversed.",
            "note": "This is the strand a reverse primer anneals to."})

    def seq_complement(self):
        self._guard(self.seq_out, lambda: {
            "complement_3_to_5": self._sequence().translate(
                str.maketrans("ACGT", "TGCA")),
            "note": "Written 3' to 5', base by base under the sequence you gave. "
                    "Oligos are ordered 5' to 3', so for an oligo you almost "
                    "always want the reverse complement instead.",
            "method": "Base-by-base complement with no reversal."})

    def seq_translate(self):
        def work():
            seq = self._sequence()
            rc = bench.reverse_complement(seq)
            return {"frames": {
                        f"+{f + 1}": bench.translate(seq, f) for f in range(3)}
                    | {f"-{f + 1}": bench.translate(rc, f) for f in range(3)},
                    "method": "Standard genetic code, all six frames.",
                    "limitations": ["Introns are not spliced and no start codon "
                                    "is assumed. Use the CDS tab to check one "
                                    "reading frame properly."]}
        self._guard(self.seq_out, work)

    def seq_orfs(self):
        self._guard(self.seq_out, lambda: {
            "orfs": bench.find_orfs(self._sequence(), min_aa=20)[:50],
            "method": "ATG to in-frame stop, both strands, minimum 20 codons.",
            "limitations": ["Longest is not the same as real. A short ORF with a "
                            "ribosome binding site beats a long one without."]})

    # ------------------------------------------------------------- primers
    def _tab_primers(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        box = QGroupBox("Design a pair from a template")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.pr_template = self._seq_box(DEMO_TEMPLATE)
        form.addRow("Template", self.pr_template)
        self.pr_min = QSpinBox(); self.pr_min.setRange(50, 10000); self.pr_min.setValue(80)
        self.pr_max = QSpinBox(); self.pr_max.setRange(60, 20000); self.pr_max.setValue(300)
        form.addRow("Smallest product (bp)", self.pr_min)
        form.addRow("Largest product (bp)", self.pr_max)
        lay.addWidget(box)
        lay.addLayout(self._row(
            self._button("Design primer pairs", self.pr_design, primary=True)))

        box2 = QGroupBox("Check a pair you already have")
        form2 = QFormLayout(box2)
        form2.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.pr_f = QLineEdit("ATGGAGGAGCCGCAGTCAGA")
        self.pr_r = QLineEdit("AGGGGCCACGCGGGGAGCAG")
        self.pr_na = QDoubleSpinBox(); self.pr_na.setRange(1, 1000); self.pr_na.setValue(50)
        self.pr_conc = QDoubleSpinBox(); self.pr_conc.setRange(1, 5000); self.pr_conc.setValue(250)
        form2.addRow("Forward 5'-3'", self.pr_f)
        form2.addRow("Reverse 5'-3'", self.pr_r)
        form2.addRow("Sodium (mM)", self.pr_na)
        form2.addRow("Primer (nM)", self.pr_conc)
        lay.addWidget(box2)
        lay.addLayout(self._row(
            self._button("Melting temperature and dimers", self.pr_check, primary=True),
            self._button("Product from this pair", self.pr_product),
            self._button("Specificity against a FASTA...", self.pr_local_blast),
            self._button("Run BLAST here", self.pr_blast_here, primary=True),
            self._button("Open NCBI Primer-BLAST", self.pr_primer_blast),
            self._button("Open NCBI BLAST in a browser", self.pr_blast)))
        self.pr_out = self._out()
        lay.addWidget(self.pr_out, 1)
        return w

    def _pr_template(self) -> str:
        lines = [l for l in self.pr_template.toPlainText().splitlines()
                 if not l.startswith(">")]
        return bench.clean_sequence("".join(lines))

    def pr_design(self):
        def work():
            result = bench.design_primer_pairs(
                self._pr_template(), min_product=self.pr_min.value(),
                max_product=self.pr_max.value())
            return result
        self._guard(self.pr_out, work)

    def pr_check(self):
        def work():
            f, r = self.pr_f.text().strip(), self.pr_r.text().strip()
            return {
                "forward": advanced.nearest_neighbor_tm(
                    f, sodium_mM=self.pr_na.value(), primer_nM=self.pr_conc.value()),
                "reverse": advanced.nearest_neighbor_tm(
                    r, sodium_mM=self.pr_na.value(), primer_nM=self.pr_conc.value()),
                "interactions": advanced.primer_thermodynamic_interactions(f, r),
                "pair_score": bench.primer_pair_score(f, r),
                "method": "Nearest-neighbour melting temperature, plus a "
                          "complementarity screen for hairpins and dimers.",
                "limitations": [
                    "The annealing temperature that works is usually a few "
                    "degrees below the lower Tm, and is still worth a gradient.",
                    "A dimer that the screen finds may not form at the "
                    "temperature you run; a dimer it misses can still appear."]}
        self._guard(self.pr_out, work)

    def pr_product(self):
        self._guard(self.pr_out, lambda: bench.pcr_product_annotation(
            self._pr_template(), self.pr_f.text().strip(), self.pr_r.text().strip()))

    def pr_local_blast(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Sequence to search", "", "FASTA (*.fa *.fasta *.fna *.txt)")
        if not path:
            return
        self._guard(self.pr_out, advanced.local_primer_specificity,
                    self.pr_f.text().strip(), self.pr_r.text().strip(), path)

    def pr_blast_here(self):
        """Submit to NCBI and bring the hits back into this window."""
        sequence = self._pr_template()
        if not sequence:
            QMessageBox.information(self, self.TITLE,
                                    "Paste a template sequence first.")
            return
        self._blast_stop = False

        def work():
            return blast.run(sequence, program="blastn", database="nt",
                             hitlist_size=25,
                             progress=lambda m: self._show(self.pr_out, {
                                 "status": m,
                                 "note": "NCBI asks that scripts wait at "
                                         "least 15 seconds between checks, so "
                                         "this is not stuck."}),
                             should_stop=lambda: self._blast_stop)

        self.run_job(work, (), lambda r: self._show(self.pr_out, r),
                     "Searching at NCBI...")

    def pr_primer_blast(self):
        try:
            url = blast.primer_blast_url(self.pr_f.text().strip(),
                                         self.pr_r.text().strip())
            webbrowser.open(url)
            self._show(self.pr_out, {
                "opened": url,
                "note": "The primers are filled into the Primer-BLAST form. "
                        "Press Get Primers there to run the specificity "
                        "check. Nothing is uploaded except the two primer "
                        "sequences in the link."})
        except Exception as exc:
            QMessageBox.warning(self, self.TITLE, explain_error(exc))

    def pr_blast(self):
        try:
            url = blast.web_url(self._pr_template()[:1000])
            webbrowser.open(url)
            self._show(self.pr_out, {
                "opened": url,
                "note": "The BLAST search form opens with the first 1,000 "
                        "bases already in the query box; press BLAST there. "
                        "Use 'Run BLAST here' instead to get the hits in this "
                        "window."})
        except Exception as exc:
            QMessageBox.warning(self, self.TITLE, explain_error(exc))

    # ----------------------------------------------------------- PCR, qPCR
    def _tab_pcr(self):
        w = QWidget()
        lay = QVBoxLayout(w)

        box = QGroupBox("Reaction set-up")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.pcr_volume = QDoubleSpinBox(); self.pcr_volume.setRange(1, 1000)
        self.pcr_volume.setValue(25)
        self.pcr_stock = QDoubleSpinBox(); self.pcr_stock.setRange(0.0001, 1e6)
        self.pcr_stock.setValue(100); self.pcr_stock.setDecimals(4)
        self.pcr_final = QDoubleSpinBox(); self.pcr_final.setRange(0.0001, 1e6)
        self.pcr_final.setValue(10); self.pcr_final.setDecimals(4)
        form.addRow("Reaction volume (uL)", self.pcr_volume)
        form.addRow("Stock concentration", self.pcr_stock)
        form.addRow("Wanted concentration", self.pcr_final)
        lay.addWidget(box)
        lay.addLayout(self._row(
            self._button("Dilution", self.pcr_dilution, primary=True),
            self._button("Standard 25 uL mix", self.pcr_mix)))

        box2 = QGroupBox("qPCR: where will my Ct land?")
        form2 = QFormLayout(box2)
        form2.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.ct_conc = QDoubleSpinBox(); self.ct_conc.setRange(1e-9, 1e12)
        self.ct_conc.setDecimals(4); self.ct_conc.setValue(1000)
        self.ct_slope = QDoubleSpinBox(); self.ct_slope.setRange(-10, -0.1)
        self.ct_slope.setDecimals(4); self.ct_slope.setValue(-3.32)
        self.ct_intercept = QDoubleSpinBox(); self.ct_intercept.setRange(-100, 100)
        self.ct_intercept.setDecimals(4); self.ct_intercept.setValue(40)
        form2.addRow("Template amount (copies or ng)", self.ct_conc)
        form2.addRow("Standard-curve slope", self.ct_slope)
        form2.addRow("Standard-curve intercept", self.ct_intercept)
        lay.addWidget(box2)
        lay.addLayout(self._row(
            self._button("Predicted Ct", self.ct_predict, primary=True),
            self._button("Efficiency from this slope", self.ct_efficiency),
            self._button("Fit a standard curve from a CSV...", self.ct_fit),
            self._button("Amplification curve from a CSV...", self.ct_curve)))
        moved = QLabel(
            "Relative expression from a run -- delta delta Ct, reference-gene "
            "normalisation and primer efficiency across a plate -- is in "
            "Transcriptomics, next to the expression data it belongs with. It "
            "is not repeated here.")
        moved.setObjectName("hint")
        moved.setWordWrap(True)
        lay.addWidget(moved)
        self.pcr_out = self._out()
        lay.addWidget(self.pcr_out, 1)
        return w

    def pcr_dilution(self):
        self._guard(self.pcr_out, bench.calculate_dilution,
                    self.pcr_stock.value(), self.pcr_final.value(),
                    self.pcr_volume.value())

    def pcr_mix(self):
        components = [
            {"name": "10x buffer", "stock_concentration": 10.0,
             "final_concentration": 1.0, "unit": "x"},
            {"name": "dNTPs", "stock_concentration": 10.0,
             "final_concentration": 0.2, "unit": "mM"},
            {"name": "forward primer", "stock_concentration": 10.0,
             "final_concentration": 0.5, "unit": "uM"},
            {"name": "reverse primer", "stock_concentration": 10.0,
             "final_concentration": 0.5, "unit": "uM"},
            {"name": "MgCl2", "stock_concentration": 50.0,
             "final_concentration": 1.5, "unit": "mM"},
        ]
        self._guard(self.pcr_out, bench.pcr_reaction_mix,
                    self.pcr_volume.value(), components)

    def ct_predict(self):
        self._guard(self.pcr_out, bench.qpcr_ct_from_standard_curve,
                    self.ct_conc.value(), self.ct_slope.value(),
                    self.ct_intercept.value())

    def ct_efficiency(self):
        self._guard(self.pcr_out, bench.qpcr_efficiency_from_slope,
                    self.ct_slope.value())

    def ct_fit(self):
        path = self._csv("Standard curve CSV with quantity and ct columns")
        if not path:
            return

        def work():
            import csv
            with open(path, newline="", encoding="utf-8-sig") as handle:
                rows = list(csv.DictReader(handle))
            if not rows:
                raise ValueError(f"{os.path.basename(path)} has no rows.")
            cols = {c.lower(): c for c in rows[0]}
            q = cols.get("quantity") or cols.get("copies") or cols.get("ng")
            c = cols.get("ct") or cols.get("cq")
            if not q or not c:
                raise ValueError(
                    f"The file needs a quantity column (quantity, copies or ng) "
                    f"and a Ct column (ct or cq). It has: "
                    f"{', '.join(rows[0])}.")
            return advanced.fit_qpcr_standard_curve(
                [float(r[q]) for r in rows], [float(r[c]) for r in rows])
        self._guard(self.pcr_out, work)

    def ct_curve(self):
        path = self._csv("Amplification CSV with cycle and fluorescence columns")
        if path:
            self._guard(self.pcr_out, advanced.qpcr_fluorescence_from_csv, path)

    def _csv(self, caption) -> str:
        path, _ = QFileDialog.getOpenFileName(self, caption, "", "CSV (*.csv *.txt)")
        return path

    def _ask_text(self, label, default):
        from PySide6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getText(self, self.TITLE, label, text=default)
        if not ok or not text.strip():
            raise ValueError(f"{label} is needed to run this.")
        return text.strip()

    # -------------------------------------------------------- digital PCR
    def _tab_dpcr(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(
            "Digital PCR counts partitions, not cycles. The copy number comes "
            "from the Poisson correction for partitions that held more than one "
            "template."))
        box = QGroupBox("Partition counts")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.dp_total = QSpinBox(); self.dp_total.setRange(1, 10_000_000)
        self.dp_total.setValue(20000)
        self.dp_pos = QSpinBox(); self.dp_pos.setRange(0, 10_000_000)
        self.dp_pos.setValue(3500)
        self.dp_vol = QDoubleSpinBox(); self.dp_vol.setRange(0.0001, 100)
        self.dp_vol.setDecimals(5); self.dp_vol.setValue(0.00085)
        form.addRow("Partitions read", self.dp_total)
        form.addRow("Positive partitions", self.dp_pos)
        form.addRow("Partition volume (uL)", self.dp_vol)
        lay.addWidget(box)
        lay.addLayout(self._row(
            self._button("Copies per microlitre", self.dp_run, primary=True),
            self._button("Partition quality from a CSV...", self.dp_qc)))
        self.dp_out = self._out()
        lay.addWidget(self.dp_out, 1)
        return w

    def dp_run(self):
        self._guard(self.dp_out, bench.digital_pcr_poisson,
                    self.dp_total.value(), self.dp_pos.value(), self.dp_vol.value())

    def dp_qc(self):
        path = self._csv("CSV of partition amplitudes")
        if not path:
            return

        def work():
            import csv
            with open(path, newline="", encoding="utf-8-sig") as handle:
                rows = list(csv.reader(handle))
            values = []
            for row in rows:
                for cell in row:
                    try:
                        values.append(float(cell))
                    except (TypeError, ValueError):
                        continue
            if not values:
                raise ValueError("No numbers were found in that file.")
            threshold = sum(values) / len(values)
            return advanced.digital_pcr_partition_qc(values, threshold)
        self._guard(self.dp_out, work)

    # ---------------------------------------------------------------- gel
    def _tab_gel(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(
            "Load a gel photograph. The lanes and bands are found for you; the "
            "sizes come from the ladder on the same gel."))
        box = QGroupBox("Gel image")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.gel_path = QLineEdit()
        self.gel_path.setPlaceholderText("No image chosen")
        self.gel_ladder_lane = QSpinBox(); self.gel_ladder_lane.setRange(1, 40)
        self.gel_ladder_lane.setValue(1)
        self.gel_sizes = QLineEdit("10000, 5000, 3000, 2000, 1000, 500")
        form.addRow("Image", self.gel_path)
        form.addRow("Ladder is lane", self.gel_ladder_lane)
        form.addRow("Ladder sizes (bp)", self.gel_sizes)
        lay.addWidget(box)
        lay.addLayout(self._row(
            self._button("Choose image...", self.gel_pick),
            self._button("Find lanes and bands", self.gel_detect),
            self._button("Size every band", self.gel_size, primary=True)))
        self.gel_out = self._out()
        lay.addWidget(self.gel_out, 1)
        return w

    def gel_pick(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Gel image", "", "Images (*.png *.jpg *.jpeg *.tif *.tiff)")
        if path:
            self.gel_path.setText(path)

    def gel_detect(self):
        path = self.gel_path.text().strip()
        if not path:
            QMessageBox.information(self, self.TITLE, "Choose a gel image first.")
            return

        def work():
            lanes = gel.detect_lanes(path)
            bands = gel.detect_bands(path, lanes["lanes"])
            return {"lanes": lanes, "bands": bands}
        self._guard(self.gel_out, work)

    def gel_size(self):
        path = self.gel_path.text().strip()
        if not path:
            QMessageBox.information(self, self.TITLE, "Choose a gel image first.")
            return

        def work():
            sizes = [float(x) for x in self.gel_sizes.text().replace(";", ",").split(",")
                     if x.strip()]
            return gel.read_gel(path, self.gel_ladder_lane.value(), sizes)
        self._guard(self.gel_out, work)

    # ------------------------------------------------------------ cloning
    def _tab_cloning(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.cl_seq = self._seq_box(DEMO_PLASMID)
        lay.addWidget(QLabel("Sequence to cut"))
        lay.addWidget(self.cl_seq)
        box = QGroupBox("Enzymes")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.cl_enzymes = QLineEdit("EcoRI, BamHI, HindIII, XhoI, NotI")
        self.cl_circular = QCheckBox("The sequence is circular (a plasmid)")
        form.addRow("Enzymes", self.cl_enzymes)
        form.addRow("", self.cl_circular)
        lay.addWidget(box)
        lay.addLayout(self._row(
            self._button("Where do they cut?", self.cl_map, primary=True),
            self._button("Digest", self.cl_digest),
            self._button("What can be ligated?", self.cl_ligate),
            self._button("List every enzyme", self.cl_list)))
        self.cl_out = self._out()
        lay.addWidget(self.cl_out, 1)
        return w

    def _cl_names(self):
        return [n.strip() for n in self.cl_enzymes.text().replace(";", ",").split(",")
                if n.strip()]

    def _cl_sequence(self):
        lines = [l for l in self.cl_seq.toPlainText().splitlines()
                 if not l.startswith(">")]
        return bench.clean_sequence("".join(lines))

    def cl_map(self):
        self._guard(self.cl_out, lambda: {
            "sites": cloning.site_map(self._cl_sequence(), self._cl_names(),
                                      circular=self.cl_circular.isChecked()),
            "method": "Recognition sites on both strands, with each enzyme's "
                      "published cut description.",
            "limitations": cloning._LIMITS})

    def cl_digest(self):
        def work():
            result = cloning.digest(self._cl_sequence(), self._cl_names(),
                                    circular=self.cl_circular.isChecked())
            result.pop("fragment_objects", None)
            return result
        self._guard(self.cl_out, work)

    def cl_ligate(self):
        def work():
            result = cloning.digest(self._cl_sequence(), self._cl_names(),
                                    circular=self.cl_circular.isChecked())
            return cloning.ligation_options(result["fragment_objects"])
        self._guard(self.cl_out, work)

    def cl_list(self):
        self._guard(self.cl_out, lambda: {
            "enzymes": [{"name": r["name"], "site": r["site"], "kind": r["kind"],
                         "cut": r["note"]}
                        for r in sorted(cloning.ENZYMES.values(),
                                        key=lambda x: (x["kind"], x["name"]))],
            "compatible_end_groups": [sorted(g) for g in cloning.COMPATIBLE_GROUPS],
            "note": "Enzymes in one group leave the same overhang, so their ends "
                    "join even though the sites differ."})

    # ----------------------------------------------------------- assembly
    def _tab_assembly(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(
            "One fragment per line, as name=SEQUENCE. Order matters for Gibson "
            "and does not for Golden Gate."))
        self.as_parts = QPlainTextEdit()
        self.as_parts.setMinimumHeight(120)
        self.as_parts.setPlaceholderText(
            "insert=ATGC...\nvector=GGTC...")
        lay.addWidget(self.as_parts)
        box = QGroupBox("Settings")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.as_circular = QCheckBox("Close the product into a circle")
        self.as_circular.setChecked(True)
        self.as_overlap = QSpinBox(); self.as_overlap.setRange(15, 60)
        self.as_overlap.setValue(20)
        self.as_enzyme = QComboBox()
        for name, rec in sorted(cloning.ENZYMES.items()):
            if rec["kind"] == "type IIS":
                self.as_enzyme.addItem(name)
        # BsaI is the enzyme almost every Golden Gate standard is built on, so
        # it is the one the tab opens on rather than whatever sorts first.
        if self.as_enzyme.findText("BsaI") >= 0:
            self.as_enzyme.setCurrentText("BsaI")
        form.addRow("", self.as_circular)
        form.addRow("Gibson overlap (bp)", self.as_overlap)
        form.addRow("Golden Gate enzyme", self.as_enzyme)
        lay.addWidget(box)
        lay.addLayout(self._row(
            self._button("Gibson assembly", self.as_gibson, primary=True),
            self._button("Design Gibson primers", self.as_gibson_primers),
            self._button("Golden Gate assembly", self.as_golden),
            self._button("Load the worked example", self.as_demo)))
        self.as_out = self._out()
        lay.addWidget(self.as_out, 1)
        return w

    def _as_parts(self):
        parts = []
        for line in self.as_parts.toPlainText().splitlines():
            line = line.strip()
            if not line:
                continue
            if "=" in line:
                name, seq = line.split("=", 1)
            else:
                name, seq = f"fragment{len(parts) + 1}", line
            parts.append({"name": name.strip(), "sequence": seq.strip()})
        if len(parts) < 2:
            raise ValueError(
                "Give at least two fragments, one per line, as name=SEQUENCE.")
        return parts

    def as_gibson(self):
        self._guard(self.as_out, lambda: cloning.gibson_assemble(
            self._as_parts(), circular=self.as_circular.isChecked()))

    def as_gibson_primers(self):
        self._guard(self.as_out, lambda: cloning.design_gibson_primers(
            self._as_parts(), overlap=self.as_overlap.value(),
            circular=self.as_circular.isChecked()))

    def as_golden(self):
        self._guard(self.as_out, lambda: cloning.golden_gate_assemble(
            [dict(p, circular=False) for p in self._as_parts()],
            self.as_enzyme.currentText(), circular=self.as_circular.isChecked()))

    def as_demo(self):
        """A three-part Golden Gate that assembles, so the tab can be tried."""
        import random
        rng = random.Random(11)

        def body(n):
            """A filler sequence with no BsaI site in it.

            A random 500-mer carries GGTCTC or its reverse complement about a
            quarter of the time, and the assembly check would then correctly
            refuse the part. Domesticating the example by construction keeps
            the demo about the method rather than about the filler.
            """
            while True:
                seq = "".join(rng.choice("ACGT") for _ in range(n))
                if "GGTCTC" not in seq and "GAGACC" not in seq:
                    return seq

        def part(inner, left, right):
            return ("TTGGTCTCA" + left + inner + right + "A"
                    + bench.reverse_complement("GGTCTC") + "TT")
        lines = [f"promoter={part(body(120), 'AATG', 'TTCG')}",
                 f"cds={part(body(300), 'TTCG', 'GCTT')}",
                 f"vector={part(body(500), 'GCTT', 'AATG')}"]
        self.as_parts.setPlainText("\n".join(lines))
        if self.as_enzyme.findText("BsaI") >= 0:
            self.as_enzyme.setCurrentText("BsaI")
        self._show(self.as_out, {
            "loaded": "Three BsaI parts with matching four-base fusion sites.",
            "next": "Press Golden Gate assembly. Then change one fusion site and "
                    "press it again to see the check refuse the design."})

    # ------------------------------------------------------ CDS, expression
    def _tab_cds(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Coding sequence, from the A of the first ATG."))
        self.cds_seq = self._seq_box(DEMO_TEMPLATE)
        lay.addWidget(self.cds_seq)
        box = QGroupBox("Variant on this transcript")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.cds_pos = QSpinBox(); self.cds_pos.setRange(1, 10_000_000)
        self.cds_pos.setValue(524)
        self.cds_ref = QLineEdit("G")
        self.cds_alt = QLineEdit("A")
        form.addRow("Position in the CDS", self.cds_pos)
        form.addRow("Reference base(s)", self.cds_ref)
        form.addRow("Alternate base(s)", self.cds_alt)
        lay.addWidget(box)
        lay.addLayout(self._row(
            self._button("Check this CDS", self.cds_check, primary=True),
            self._button("What does the variant do?", self.cds_variant),
            self._button("Expression flags", self.cds_flags)))
        self.cds_out = self._out()
        lay.addWidget(self.cds_out, 1)
        return w

    def _cds(self):
        lines = [l for l in self.cds_seq.toPlainText().splitlines()
                 if not l.startswith(">")]
        return bench.clean_sequence("".join(lines))

    def cds_check(self):
        self._guard(self.cds_out, expression.check_cds, self._cds())

    def cds_variant(self):
        self._guard(self.cds_out, expression.variant_consequence,
                    self._cds(), self.cds_pos.value(),
                    self.cds_ref.text().strip(), self.cds_alt.text().strip())

    def cds_flags(self):
        self._guard(self.cds_out, expression.expression_flags, self._cds())

    # ------------------------------------------------------ CRISPR scanning
    def _tab_offtarget(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(
            "Search a guide against a reference you have on disk. Every site "
            "within the mismatch budget is found; none is sampled away."))
        box = QGroupBox("Guide and reference")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.ot_guide = QLineEdit("GACCTGGAGTTCGACTACAA")
        self.ot_nuclease = QComboBox()
        from .core_gene_editing import list_nucleases, DEFAULT_NUCLEASE
        for row in list_nucleases():
            self.ot_nuclease.addItem(f"{row['nuclease']}  ({row['PAM']})",
                                     row["nuclease"])
        # The list is sorted for reading, not for defaulting. Opening on
        # whichever nuclease happens to sort first would scan with the wrong
        # PAM and quietly report nothing.
        for i in range(self.ot_nuclease.count()):
            if self.ot_nuclease.itemData(i) == DEFAULT_NUCLEASE:
                self.ot_nuclease.setCurrentIndex(i)
                break
        self.ot_mm = QSpinBox()
        self.ot_mm.setRange(0, offtarget.MAX_SUPPORTED_MISMATCHES)
        self.ot_mm.setValue(3)
        self.ot_ref = QLineEdit()
        self.ot_ref.setPlaceholderText("FASTA file, or leave empty to use the "
                                       "sequence box below")
        form.addRow("Guide (no PAM)", self.ot_guide)
        form.addRow("Nuclease", self.ot_nuclease)
        form.addRow("Mismatches allowed", self.ot_mm)
        form.addRow("Reference FASTA", self.ot_ref)
        lay.addWidget(box)
        self.ot_seq = self._seq_box()
        lay.addWidget(self.ot_seq)
        lay.addLayout(self._row(
            self._button("Choose FASTA...", self.ot_pick),
            self._button("Scan", self.ot_scan, primary=True)))
        self.ot_out = self._out()
        lay.addWidget(self.ot_out, 1)
        return w

    def ot_pick(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Reference FASTA", "", "FASTA (*.fa *.fasta *.fna *.txt)")
        if path:
            self.ot_ref.setText(path)

    def ot_scan(self):
        reference = self.ot_ref.text().strip()
        if not reference:
            text = self.ot_seq.toPlainText().strip()
            if not text:
                QMessageBox.information(
                    self, self.TITLE,
                    "Choose a FASTA file, or paste a sequence to search.")
                return
            reference = "".join(l for l in text.splitlines()
                                if not l.startswith(">"))
        guide = self.ot_guide.text().strip()
        nuclease = self.ot_nuclease.currentData()
        budget = self.ot_mm.value()

        def work():
            result = offtarget.scan_offtargets(guide, reference, nuclease,
                                               max_mismatches=budget)
            result["hits"] = result["hits"][:200]
            return result
        self.run_job(work, (), lambda res: self._show(self.ot_out, res),
                     "Scanning for off-targets...")
