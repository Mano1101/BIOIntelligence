"""MODULE 01d — Calling SNVs and simple indels from an aligned BAM."""
from __future__ import annotations

import importlib.util
import os
import platform

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_cnv, core_varcall
from .widgets import JobMixin
from .ui_tabs import ScrollTabWidget, ScrollSplitter


def have_pysam() -> bool:
    try:
        return importlib.util.find_spec("pysam") is not None
    except Exception:
        return False


class GenomePanel(QWidget, JobMixin):
    TITLE = "Genome Variants"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.result = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Genome Variants")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Call single-nucleotide variants and simple indels from one aligned, "
                     "sorted BAM against its reference and write a VCF, or screen the same "
                     "BAM for read-depth copy-number candidates. Runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        if not have_pysam():
            note = QLabel(self._backend_text())
            note.setWordWrap(True)
            note.setTextInteractionFlags(Qt.TextSelectableByMouse)
            note.setStyleSheet("background:#123a2a; color:#9ae6c0; border:1px solid #1d6b4c;"
                               "border-radius:6px; padding:9px;")
            root.addWidget(note)

        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._call_tab(), "Call variants")
        self.tabs.addTab(self._cnv_tab(), "Copy-number screen")
        self.tabs.addTab(self._notes_tab(), "How to read these")
        root.addWidget(self.tabs, 1)

    @staticmethod
    def _backend_text() -> str:
        """What is doing the reading, now that pysam is not required.

        This used to say the module could not run at all. It can: BAM is a
        published format and BIOINTELLIGENCE reads it directly, so the only
        thing pysam changes is speed.
        """
        return (
            "BAM reading is built in \u2014 nothing to install. "
            "Everything on this page works as it is. "
            "BAM is BGZF-compressed blocks of fixed-layout records, "
            "which Python reads with zlib and struct \u2014 no htslib and no "
            "C compiler needed, which is why this runs on Windows, where "
            "pysam has no build. pysam is not required and is not asked for; "
            "if it happens to be installed the reader uses it, and the "
            "results are the same either way.\n\n"
            "Speed is close to the same either way. On a 200,000-read "
            "benchmark the two readers finished within 5% of each other, "
            "because the pileup is the same code for both and it, not the "
            "record decoding, is the bottleneck. This caller does roughly "
            "12,000 reads a second whichever reader is installed: a region, "
            "an amplicon panel or a small exome is comfortable; a 30x whole "
            "genome is not practical here. Every result says which reader "
            "produced it.")

    # ------------------------------------------------------------- calling
    def _call_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        split = ScrollSplitter(Qt.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 8, 8, 0)

        for label, attr, filt in (("Aligned BAM (sorted, indexed)", "bam",
                                   "BAM (*.bam)"),
                                  ("Reference FASTA (with .fai)", "ref",
                                   "FASTA (*.fa *.fasta *.fna)")):
            ll.addWidget(QLabel(f"<b>{label}</b>"))
            row = QHBoxLayout()
            edit = QLineEdit()
            setattr(self, attr, edit)
            row.addWidget(edit, 1)
            btn = QPushButton("Browse…")
            btn.clicked.connect(lambda _=False, e=edit, f=filt: self._pick(e, f))
            row.addWidget(btn)
            ll.addLayout(row)

        # One caption and field per line, captions in one column: the way
        # the other parameter panels here (Docking, Molecular Biology) and
        # desktop callers' settings dialogs read. Six fields in two wrapping
        # rows came out ragged, and on Windows the last row ran into the
        # button below it.
        ll.addWidget(QLabel("<b>Calling thresholds</b>"))
        grid = QFormLayout()
        self.min_depth = QSpinBox(); self.min_depth.setRange(1, 10000); self.min_depth.setValue(10)
        self.min_alt = QSpinBox(); self.min_alt.setRange(1, 10000); self.min_alt.setValue(3)
        self.min_af = QDoubleSpinBox(); self.min_af.setRange(0.01, 1.0)
        self.min_af.setSingleStep(0.05); self.min_af.setValue(0.20)
        for lbl, wid in (("Min depth", self.min_depth), ("Min alt reads", self.min_alt),
                         ("Min allele fraction", self.min_af)):
            grid.addRow(QLabel(lbl), wid)
        ll.addLayout(grid)

        grid2 = QFormLayout()
        self.min_bq = QSpinBox(); self.min_bq.setRange(0, 93); self.min_bq.setValue(20)
        self.min_mq = QSpinBox(); self.min_mq.setRange(0, 255); self.min_mq.setValue(20)
        self.sample = QLineEdit("sample")
        for lbl, wid in (("Min base quality", self.min_bq), ("Min mapping quality", self.min_mq),
                         ("Sample name", self.sample)):
            grid2.addRow(QLabel(lbl), wid)
        ll.addLayout(grid2)

        self.btn_call = QPushButton("Call variants and write VCF")
        self.btn_call.setObjectName("primary")
        self.btn_call.clicked.connect(self.run_call)
        ll.addWidget(self.btn_call)
        ll.addStretch(1)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 8, 0, 0)
        self.summary = QLabel("No calling run yet.")
        self.summary.setObjectName("hint")
        self.summary.setWordWrap(True)
        rl.addWidget(self.summary)
        self.var_table = QTableWidget(0, 8)
        self.var_table.setHorizontalHeaderLabels(
            ["Contig", "Position", "Ref", "Alt", "Depth", "Alt reads", "Allele fraction", "GT"])
        self.var_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.var_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.var_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.var_table.verticalHeader().hide()
        rl.addWidget(self.var_table, 1)
        split.addWidget(right)
        split.setSizes([480, 880])
        lay.addWidget(split)
        return w

    def _pick(self, edit, filt):
        path, _ = QFileDialog.getOpenFileName(self, "Choose file", "", filt)
        if path:
            edit.setText(path)

    def run_call(self):
        bam, ref = self.bam.text().strip(), self.ref.text().strip()
        if not os.path.isfile(bam) or not os.path.isfile(ref):
            QMessageBox.warning(self, "Genome Variants",
                                "Choose an existing BAM and reference FASTA.")
            return
        out = self.shell.ask_save("variants.vcf", "VCF (*.vcf)") if self.shell else ""
        if not out:
            return
        self.run_job(core_varcall.call_variants_from_bam,
                     (bam, ref, out, self.min_depth.value(), self.min_alt.value(),
                      self.min_af.value(), self.min_bq.value(), self.min_mq.value(),
                      self.sample.text()),
                     self._called, "Scanning the pileup...", (self.btn_call,))

    def _called(self, res):
        self.result = res
        f = res["filters"]
        self.summary.setText(
            f"<b>{res['variants_called']} variants</b> from {res['sites_scanned']:,} sites "
            f"scanned; {res['low_depth_sites_skipped']:,} sites skipped below depth "
            f"{f['minimum_depth']}.<br>VCF written to {res['output_vcf']}<br>"
            f"<span style='font-size:11px'>{res['limitations']}</span>")
        rows = res["variants"][:5000]
        self.var_table.setRowCount(len(rows))
        for r, v in enumerate(rows):
            for c, text in enumerate([v["contig"], str(v["position_1based"]), v["reference"],
                                      v["alternate"], str(v["depth"]), str(v["alternate_count"]),
                                      f"{v['allele_fraction']:.3f}", v["genotype"]]):
                self.var_table.setItem(r, c, QTableWidgetItem(text))
        if self.shell:
            self.shell.saved(res["output_vcf"], "VCF variant calls")
            if self.shell.project:
                self.shell.project.log_analysis(
                    "Genome Variants", f"{res['variants_called']} variants called",
                    subject=os.path.basename(res["bam"]),
                    params=res["filters"],
                    result={"variants_called": res["variants_called"],
                            "sites_scanned": res["sites_scanned"],
                            "method": res["method"], "limitations": res["limitations"]},
                    provenance="pileup caller in this app, run locally")
                self.shell.refresh_history()

    # --------------------------------------------------------------- notes

    # ------------------------------------------------------- copy number
    def _cnv_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("<b>Aligned BAM (sorted, indexed)</b>"))
        row = QHBoxLayout()
        self.cnv_bam = QLineEdit()
        row.addWidget(self.cnv_bam, 1)
        b = QPushButton("Browse…")
        b.clicked.connect(lambda: self._pick(self.cnv_bam, "BAM (*.bam)"))
        row.addWidget(b)
        b2 = QPushButton("Same as calling tab")
        b2.clicked.connect(lambda: self.cnv_bam.setText(self.bam.text()))
        row.addWidget(b2)
        lay.addLayout(row)

        grid = QHBoxLayout()
        self.cnv_window = QSpinBox(); self.cnv_window.setRange(100, 10_000_000)
        self.cnv_window.setSingleStep(1000); self.cnv_window.setValue(50_000)
        self.cnv_mq = QSpinBox(); self.cnv_mq.setRange(0, 255); self.cnv_mq.setValue(20)
        self.cnv_depth = QDoubleSpinBox(); self.cnv_depth.setRange(0.1, 10_000.0)
        self.cnv_depth.setValue(5.0)
        self.cnv_log2 = QDoubleSpinBox(); self.cnv_log2.setRange(0.05, 5.0)
        self.cnv_log2.setSingleStep(0.05); self.cnv_log2.setValue(0.35)
        self.cnv_bins = QSpinBox(); self.cnv_bins.setRange(1, 1000); self.cnv_bins.setValue(2)
        for lbl, wid in (("Window (bp)", self.cnv_window), ("Min MAPQ", self.cnv_mq),
                         ("Min mean depth", self.cnv_depth),
                         ("|log2| threshold", self.cnv_log2),
                         ("Min bins per segment", self.cnv_bins)):
            grid.addWidget(QLabel(lbl)); grid.addWidget(wid)
        grid.addStretch(1)
        lay.addLayout(grid)

        self.btn_cnv = QPushButton("Screen for copy-number candidates")
        self.btn_cnv.setObjectName("primary")
        self.btn_cnv.clicked.connect(self.run_cnv)
        lay.addWidget(self.btn_cnv)

        self.cnv_note = QLabel("A screening heuristic. It reports regions whose mean depth "
                               "departs from the sample median — it does not estimate copy "
                               "number, and a hit is a region to check, not a finding.")
        self.cnv_note.setObjectName("hint")
        self.cnv_note.setWordWrap(True)
        lay.addWidget(self.cnv_note)

        self.cnv_table = QTableWidget(0, 6)
        self.cnv_table.setHorizontalHeaderLabels(
            ["Contig", "Start (1-based)", "End", "Bins", "Mean log2 ratio", "Direction"])
        self.cnv_table.verticalHeader().hide()
        self.cnv_table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.cnv_table, 1)
        self.cnv_limits = QLabel("")
        self.cnv_limits.setObjectName("hint")
        self.cnv_limits.setWordWrap(True)
        lay.addWidget(self.cnv_limits)
        return w

    def run_cnv(self):
        if not self.cnv_bam.text().strip():
            QMessageBox.information(self, "Copy-number screen", "Choose a BAM file first.")
            return
        self.run_job(core_cnv.screen_copy_number_from_bam,
                     (self.cnv_bam.text().strip(), self.cnv_window.value(),
                      self.cnv_mq.value(), self.cnv_depth.value(),
                      self.cnv_log2.value(), self.cnv_bins.value()),
                     self._cnv_done, "Scanning depth...", (self.btn_cnv,))

    def _cnv_done(self, res):
        segs = res["segments"]
        self.cnv_note.setText(
            f"<b>{len(segs)} candidate region(s)</b> from {res['usable_windows']} usable "
            f"windows of {res['windows_scanned']} scanned; baseline median depth "
            f"{res['baseline_median_depth']}×. Screening only — confirm anything here with "
            "an established CNV workflow and matched controls.")
        self.cnv_table.setRowCount(len(segs))
        for r, seg in enumerate(segs):
            cells = [seg["contig"], f'{seg["start_0based"] + 1:,}', f'{seg["end_0based"]:,}',
                     str(seg["bins"]), f'{seg["mean_log2_ratio"]:+.3f}', seg["direction"]]
            for c, text in enumerate(cells):
                self.cnv_table.setItem(r, c, QTableWidgetItem(text))
        self.cnv_limits.setText(f"<b>Method.</b> {res['method']}. "
                                f"<b>Limitations.</b> {res['limitations']}")
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Genome Variants", f"Copy-number screen of {os.path.basename(res['bam'])}",
                subject=os.path.basename(res["bam"]), params=res["filters"],
                result={"segments": len(segs), "method": res["method"],
                        "limitations": res["limitations"]},
                provenance=f"local fixed-window read-depth screen "
                           f"({res.get('backend', 'BAM reader')})")
            self.shell.refresh_history()

    def _notes_tab(self):
        w = QTextBrowser()
        w.setHtml("""
<h3>What this does</h3>
<p>It walks the pileup at every covered position in your BAM, compares the observed
bases against the reference, and writes out the positions where a non-reference allele
clears the thresholds you set. Reads below the mapping-quality cut and bases below the
base-quality cut are discarded first.</p>

<h3>What it is not</h3>
<p><b>This is a transparent threshold caller, not a production variant caller.</b> It has
no local realignment around indels, no base-quality recalibration, no haplotype assembly,
no population prior, no strand-bias or position-bias filter, and no joint calling across
samples. GATK HaplotypeCaller, bcftools call, DeepVariant and FreeBayes all do things this
does not, and on real data they will disagree with it — particularly in repeats, near
indels, and at low allele fractions.</p>
<p>Use this to look at a small region, to sanity-check coverage and an allele fraction you
already expect, or to teach what a pileup call actually is. Do not use it to produce a
variant list for a paper or a clinical report.</p>

<h3>The thresholds</h3>
<p><b>Min depth</b> — positions with fewer reads are skipped entirely and counted as
skipped, not called as reference. Absence of a call here does not mean absence of a
variant.<br>
<b>Min alt reads</b> and <b>min allele fraction</b> — both must be met. For a germline
heterozygote expect a fraction near 0.5; somatic or mosaic variants sit lower and need
a caller built for them.<br>
<b>Genotype</b> is assigned from the allele fraction alone. It is a label, not a
likelihood.</p>

<h3>Requirements</h3>
<p>The BAM must be coordinate-sorted. The caller streams through it once and holds
only a window of positions, so an unsorted BAM gives incomplete depth &mdash; it says
so in the results rather than quietly under-counting. No <code>.bai</code> index is
needed, because every record is visited anyway, and no <code>.fai</code> is needed
either: the reference is indexed on first use and the index cached beside it.</p>
<p>Contig names and lengths must match between the BAM header and the FASTA. If a
contig is a different length in the two, the run stops: calling against the wrong
build produces variants that look plausible and are not real.</p>

<h3>Which reader</h3>
<p>Where <b>pysam</b> is installed it reads the records, because htslib is faster.
Where it is not &mdash; on Windows, where pysam has no build &mdash; BIOINTELLIGENCE
reads the BAM itself: BGZF blocks decompressed with zlib, fixed-layout records
unpacked with struct, both straight from the SAM/BAM specification. The pileup and
the calling are the same code either way, and the test suite asserts the two readers
produce the same VCF byte for byte. Each VCF records which reader built it in a
<code>##readerBackend</code> line.</p>
<p>On speed, the measurement is worth knowing: on a 200,000-read benchmark the two
readers finished within 5% of each other (15.9s against 16.7s). Decoding records is
not the bottleneck &mdash; the pileup is, and that is the same code either way. The
real limit is about 12,000 reads a second in both configurations, so a region, an
amplicon panel or a small exome is comfortable and a 30x whole genome is not
practical here regardless of which reader you have.</p>
""")
        return w
