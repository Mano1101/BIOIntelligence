"""MODULE 01c — Sequence similarity: NCBI BLAST and a small multiple alignment."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QSplitter,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_blast, core_msa, core_phylogeny
from .widgets import JobMixin, explain_error
from .ui_tabs import ScrollTabWidget, ScrollSplitter
from .mod_nim_panel import NimPanel


def _today() -> str:
    import datetime as _dt
    return _dt.date.today().isoformat()

MONO = "font-family: Consolas, 'DejaVu Sans Mono', monospace;"


class AlignmentPanel(QWidget, JobMixin):
    TITLE = "Alignment & Phylogeny"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.hits = []
        self.msa = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Alignment & BLAST")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Search a sequence against NCBI's databases, or align a small set of "
                     "your own sequences and see which columns are conserved. BLAST needs "
                     "an internet connection; the alignment runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._blast_tab(), "BLAST search")
        self.tabs.addTab(self._msa_tab(), "Multiple alignment")
        self.tabs.addTab(self._tree_tab(), "Phylogeny (NJ)")
        self.tabs.addTab(self._notes_tab(), "How to read these")
        self.tabs.addTab(NimPanel("msa_search", self.shell), "MSA-Search (NVIDIA)")
        root.addWidget(self.tabs, 1)

    # --------------------------------------------------------------- BLAST
    def _blast_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        split = ScrollSplitter(Qt.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 8, 8, 0)
        ll.addWidget(QLabel("<b>Query sequence</b>"))
        self.q_text = QPlainTextEdit(
            "ATGGAGGAGCCGCAGTCAGATCCTAGCGTCGAGCCCCCTCTGAGTCAGGAAACATTTTCA\n"
            "GACCTATGGAAACTACTTCCTGAAAACAACGTTCTGTCCCCCTTGCCGTCCCAAGCAATG")
        self.q_text.setStyleSheet(MONO)
        ll.addWidget(self.q_text, 1)

        form = QHBoxLayout()
        form.addWidget(QLabel("Program"))
        self.program = QComboBox()
        self.program.addItems(["blastn", "blastp"])
        form.addWidget(self.program)
        form.addWidget(QLabel("Database"))
        self.database = QLineEdit("nt")
        self.database.setMaximumWidth(90)
        form.addWidget(self.database)
        form.addStretch(1)
        ll.addLayout(form)

        form2 = QHBoxLayout()
        form2.addWidget(QLabel("Contact email"))
        self.email = QLineEdit()
        self.email.setPlaceholderText("you@institute.edu — NCBI requires this")
        form2.addWidget(self.email, 1)
        ll.addLayout(form2)

        form3 = QHBoxLayout()
        form3.addWidget(QLabel("Max hits"))
        self.max_hits = QSpinBox()
        self.max_hits.setRange(1, 100)
        self.max_hits.setValue(20)
        form3.addWidget(self.max_hits)
        form3.addWidget(QLabel("E-value ≤"))
        self.evalue = QDoubleSpinBox()
        self.evalue.setDecimals(8)
        self.evalue.setRange(1e-8, 100.0)
        self.evalue.setValue(1e-5)
        form3.addWidget(self.evalue)
        form3.addStretch(1)
        ll.addLayout(form3)

        self.btn_blast = QPushButton("Run BLAST")
        self.btn_blast.setObjectName("primary")
        self.btn_blast.clicked.connect(self.run_blast)
        ll.addWidget(self.btn_blast)
        note = QLabel("NCBI runs this as a shared free service and queues jobs; a search "
                      "usually takes tens of seconds to a few minutes. The window stays usable.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        ll.addWidget(note)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 8, 0, 0)
        self.blast_summary = QLabel("No search run yet.")
        self.blast_summary.setObjectName("hint")
        self.blast_summary.setWordWrap(True)
        rl.addWidget(self.blast_summary)
        self.hit_table = QTableWidget(0, 7)
        self.hit_table.setHorizontalHeaderLabels(
            ["Accession", "Description", "Bit score", "E-value", "Identity %", "Length", "Query range"])
        self.hit_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.hit_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.hit_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.hit_table.verticalHeader().hide()
        rl.addWidget(self.hit_table, 1)
        split.addWidget(right)
        split.setSizes([460, 900])
        lay.addWidget(split)
        return w

    def run_blast(self):
        seq = self.q_text.toPlainText().strip()
        if seq.startswith(">"):
            seq = "".join(l for l in seq.splitlines() if not l.startswith(">"))
        try:
            self.run_job(core_blast.remote_blast,
                         (seq, self.program.currentText(), self.database.text(),
                          self.email.text(), self.max_hits.value(), self.evalue.value()),
                         self._blasted, "Waiting for NCBI BLAST...", (self.btn_blast,))
        except Exception as exc:                      # validation happens in the worker too
            QMessageBox.warning(self, "BLAST", explain_error(exc))

    def _blasted(self, res):
        self.hits = res["hits"]
        self.blast_summary.setText(
            f"<b>{len(self.hits)} hits</b> for a {res['query_length']} residue query against "
            f"<b>{res['database']}</b> with {res['program']}, E ≤ {res['evalue_cutoff']:g}.<br>"
            f"<span style='font-size:11px'>{res['limitations']}</span>")
        self.hit_table.setRowCount(len(self.hits))
        for r, hit in enumerate(self.hits):
            ident = 100.0 * hit["identities"] / max(1, hit["alignment_length"])
            cells = [hit["accession"], hit["title"][:160], f"{hit['bit_score']:.1f}",
                     f"{hit['evalue']:.2e}", f"{ident:.1f}", str(hit["length"]),
                     f"{hit['query_start_1based']}–{hit['query_end_1based']}"]
            for c, text in enumerate(cells):
                it = QTableWidgetItem(text)
                if c == 0:
                    it.setToolTip(hit["subject_url"])
                self.hit_table.setItem(r, c, it)
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Alignment & BLAST", f"BLAST {res['program']} vs {res['database']}",
                subject=f"{res['query_length']} residues",
                params={"program": res["program"], "database": res["database"],
                        "evalue": res["evalue_cutoff"], "max_hits": len(self.hits)},
                result={"hits": self.hits[:50], "method": res["method"],
                        "limitations": res["limitations"]},
                provenance=f"NCBI BLAST {res['program']} against {res['database']}, "
                           f"retrieved {_today()}")
            self.shell.refresh_history()

    # ----------------------------------------------------------------- MSA
    def _msa_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        split = ScrollSplitter(Qt.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 8, 8, 0)
        ll.addWidget(QLabel("<b>FASTA</b> — 2 to 30 unaligned records"))
        self.msa_text = QPlainTextEdit(
            ">seq1\nATGGCTAGCTAGCTAGCATCG\n"
            ">seq2\nATGGCTAGCTTGCTAGCATCG\n"
            ">seq3\nATGGCTAGCTAGCTAGCTTCG\n")
        self.msa_text.setStyleSheet(MONO)
        ll.addWidget(self.msa_text, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("Molecule"))
        self.molecule = QComboBox()
        self.molecule.addItems(["Auto-detect", "DNA", "RNA", "Protein"])
        row.addWidget(self.molecule)
        row.addStretch(1)
        ll.addLayout(row)
        self.btn_msa = QPushButton("Align")
        self.btn_msa.setObjectName("primary")
        self.btn_msa.clicked.connect(self.run_msa)
        ll.addWidget(self.btn_msa)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 8, 0, 0)
        self.msa_summary = QLabel("No alignment yet.")
        self.msa_summary.setObjectName("hint")
        self.msa_summary.setWordWrap(True)
        rl.addWidget(self.msa_summary)
        self.msa_view = QTextBrowser()
        self.msa_view.setStyleSheet(MONO)
        rl.addWidget(self.msa_view, 1)
        split.addWidget(right)
        split.setSizes([430, 930])
        lay.addWidget(split)
        return w

    def run_msa(self):
        self.run_job(core_msa.multiple_sequence_alignment,
                     (self.msa_text.toPlainText(), self.molecule.currentText()),
                     self._aligned, "Aligning...", (self.btn_msa,))

    def _aligned(self, res):
        self.msa = res
        self.msa_summary.setText(
            f"<b>{res['sequence_count']} {res['molecule_type']} sequences</b>, alignment "
            f"{res['alignment_length']} columns long, centred on <b>{res['center_sequence']}</b>. "
            f"{res['fully_conserved_columns']} columns identical in every sequence, "
            f"{res['variable_column_count']} variable.")
        rows = []
        name = None
        for line in res["aligned_fasta"].splitlines():
            if line.startswith(">"):
                name = line[1:]
            elif name is not None:
                rows.append((name, line))
        cons = res["consensus"]
        html = ["<pre style='line-height:1.45'>"]
        width = 60
        for start in range(0, res["alignment_length"], width):
            for nm, seq in rows:
                chunk = seq[start:start + width]
                painted = "".join(
                    ch if (start + i) < len(cons) and ch == cons[start + i]
                    else f"<span style='background:#b45309;color:#fff'>{ch}</span>"
                    for i, ch in enumerate(chunk))
                html.append(f"{nm[:14]:<15}{painted}")
            html.append(f"{'consensus':<15}{cons[start:start + width]}")
            html.append("")
        html.append("</pre>")
        self.msa_view.setHtml("\n".join(html))
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Alignment & BLAST", "Multiple sequence alignment",
                subject=f"{res['sequence_count']} {res['molecule_type']} sequences",
                params={"molecule": res["molecule_type"]}, result=res,
                provenance="Biopython PairwiseAligner centre-star, run locally")
            self.shell.refresh_history()

    # --------------------------------------------------------------- notes

    # ----------------------------------------------------------- phylogeny
    def _tree_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        split = ScrollSplitter(Qt.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 8, 8, 0)
        ll.addWidget(QLabel("<b>FASTA</b> — 2 to 30 unaligned records"))
        self.tree_text = QPlainTextEdit(
            ">seq1\nATGGCTAGCTAGCTAGCATCG\n"
            ">seq2\nATGGCTAGCTTGCTAGCATCG\n"
            ">seq3\nATGGCTAGCTAGCTAGCTTCG\n"
            ">seq4\nATGGCTTGCTAGCTAGCTTCG\n")
        self.tree_text.setStyleSheet(MONO)
        ll.addWidget(self.tree_text, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("Molecule"))
        self.tree_molecule = QComboBox()
        self.tree_molecule.addItems(["Auto-detect", "DNA", "RNA", "Protein"])
        row.addWidget(self.tree_molecule)
        row.addStretch(1)
        ll.addLayout(row)
        b_copy = QPushButton("Use the sequences from the alignment tab")
        b_copy.clicked.connect(
            lambda: self.tree_text.setPlainText(self.msa_text.toPlainText()))
        ll.addWidget(b_copy)
        self.btn_tree = QPushButton("Build tree")
        self.btn_tree.setObjectName("primary")
        self.btn_tree.clicked.connect(self.run_tree)
        ll.addWidget(self.btn_tree)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 8, 0, 0)
        self.tree_summary = QLabel("No tree yet.")
        self.tree_summary.setObjectName("hint")
        self.tree_summary.setWordWrap(True)
        rl.addWidget(self.tree_summary)
        self.tree_view = QTextBrowser()
        self.tree_view.setStyleSheet(MONO)
        rl.addWidget(self.tree_view, 1)
        split.addWidget(right)
        split.setSizes([430, 930])
        lay.addWidget(split)
        return w

    def run_tree(self):
        self.run_job(core_phylogeny.infer_neighbor_joining_tree,
                     (self.tree_text.toPlainText(), self.tree_molecule.currentText()),
                     self._tree_done, "Building tree...", (self.btn_tree,))

    def _tree_done(self, res):
        self.tree = res
        self.tree_summary.setText(
            f"<b>{res['sequence_count']} {res['molecule_type']} sequences</b>, "
            f"alignment {res['alignment_length']} columns. "
            "Unrooted — the root shown in the Newick string is arbitrary and says "
            "nothing about which sequence came first.")
        pairs = sorted(res["pairwise_distances"], key=lambda d: -d["p_distance"])
        rows = "".join(
            f"<tr><td>{d['sequence_a']}</td><td>{d['sequence_b']}</td>"
            f"<td align=right>{d['p_distance']:.4f}</td>"
            f"<td align=right>{d['differences']}/{d['comparable_sites']}</td></tr>"
            for d in pairs)
        self.tree_view.setHtml(
            "<h3>Newick</h3><pre style='white-space:pre-wrap'>"
            + res["newick"] + "</pre>"
            "<h3>Pairwise p-distances</h3>"
            "<table cellpadding=4><tr><th align=left>A</th><th align=left>B</th>"
            "<th>p-distance</th><th>differences</th></tr>" + rows + "</table>"
            f"<p style='color:#64748b;font-size:11px'><b>Method.</b> {res['tree_method']} "
            f"{res['tree_rooting']}</p>"
            f"<p style='color:#64748b;font-size:11px'><b>Limitations.</b> {res['limitations']}</p>")
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Alignment & Phylogeny", f"NJ tree of {res['sequence_count']} sequences",
                subject=res["molecule_type"],
                params={"molecule": self.tree_molecule.currentText()},
                result={"newick": res["newick"], "method": res["tree_method"],
                        "limitations": res["limitations"]},
                provenance="local Biopython neighbour joining on p-distances")
            self.shell.refresh_history()

    def _notes_tab(self):
        w = QTextBrowser()
        w.setOpenExternalLinks(True)
        w.setHtml("""
<h3>BLAST</h3>
<p>This submits your sequence to NCBI's public BLAST service through Biopython and
parses the XML it returns. NCBI asks for a contact email on every request, so the
search will not run without one.</p>
<p><b>A hit is a similarity match, nothing more.</b> It does not establish that two
sequences do the same thing. Read the E-value as "how many hits this good would you
expect by chance in a database this size" — small is better, but a small E-value on a
short or low-complexity query still means little.</p>
<p>NCBI queues this shared service and changes its database contents and defaults over
time, so a search repeated next month can return a different answer. For anything at
scale, or anything you need to be reproducible, run local BLAST+ against a database
version you keep.</p>

<h3>Multiple alignment</h3>
<p>This is a centre-star alignment: the longest sequence becomes the centre, every other
sequence is globally aligned to it with Biopython's PairwiseAligner, and the insertion
columns are then reconciled. It is quick, it is easy to inspect, and it is honest about
being a heuristic.</p>
<p><b>It is not a substitute for MAFFT, MUSCLE or Clustal Omega.</b> There is no
iterative refinement, no guide tree, no substitution matrix for proteins and no sequence
weighting. On a small set of closely related sequences it will agree with those tools;
on a large or diverse set it will not, and you should use a real aligner. The limit here
is 30 sequences of 3,000 residues, which is roughly where the heuristic stops being
defensible.</p>
<p>Columns that differ from the consensus are highlighted. "Conserved" here means
identical in every row of this alignment — it says nothing about conservation across
species you did not include.</p>
""")
        return w
