"""MODULE 01b / 03b — Variant annotation (Ensembl VEP) and protein domains (InterPro)."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_data as cd
from . import core_vcf as cv
from . import core_genomics as cg
from . import services
from .widgets import JobMixin, Plot, SERIES, explain_error, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter

IMPACT_COLOUR = {"HIGH": "#fb7185", "MODERATE": "#fbbf24",
                 "LOW": "#38bdf8", "MODIFIER": "#8fa8ba"}


class VariantPanel(QWidget, JobMixin):
    TITLE = "Variants"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.results = []
        self.domains = None
        self.vcf_document = None
        self.vcf_variants = []
        self.vcf_filtered = None
        self.reference_report = []
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Variants & Domains")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Annotate DNA variants with Ensembl VEP, and map domains and motifs onto "
                     "a protein with InterPro. Needs an internet connection.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._vep_tab(), "Variant effect (VEP)")
        self.tabs.addTab(self._vcf_tab(), "VCF workflow")
        self.tabs.addTab(self._genome_tab(), "Genome pipelines")
        self.tabs.addTab(self._domain_tab(), "Protein domains (InterPro)")
        self.tabs.addTab(self._notes_tab(), "How to read these")
        root.addWidget(self.tabs, 1)


    # ------------------------------------------------------------- Genome pipelines
    def _genome_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        hint = QLabel(
            "Reference tracking, FASTQ structural QC and external read-alignment adapters. "
            "Install minimap2 and samtools separately. The app records tool versions and reference checksums."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        row = QHBoxLayout()
        self.gen_ref = QLineEdit()
        self.gen_ref.setPlaceholderText("Reference genome FASTA")
        row.addWidget(self.gen_ref, 1)
        b = QPushButton("Choose reference...")
        b.clicked.connect(self._gen_choose_reference)
        row.addWidget(b)
        self.gen_assembly = QLineEdit()
        self.gen_assembly.setPlaceholderText("Assembly/build (e.g. GRCh38)")
        row.addWidget(self.gen_assembly)
        self.gen_species = QLineEdit()
        self.gen_species.setPlaceholderText("Species")
        row.addWidget(self.gen_species)
        b = QPushButton("Register reference")
        b.clicked.connect(self._gen_register_reference)
        row.addWidget(b)
        lay.addLayout(row)

        row = QHBoxLayout()
        self.gen_reads = QPlainTextEdit()
        self.gen_reads.setMaximumHeight(70)
        self.gen_reads.setPlaceholderText("FASTQ read paths, one per line (single-end: 1 file; paired-end: R1 then R2)")
        row.addWidget(self.gen_reads, 1)
        right = QVBoxLayout()
        self.gen_preset = QComboBox()
        self.gen_preset.addItems(["sr", "map-ont", "map-pb", "asm5", "asm10", "asm20"])
        right.addWidget(QLabel("minimap2 preset"))
        right.addWidget(self.gen_preset)
        b = QPushButton("Run FASTQ QC")
        b.clicked.connect(self._gen_fastq_qc)
        right.addWidget(b)
        b = QPushButton("Align + sort + index BAM")
        b.setObjectName("primary")
        b.clicked.connect(self._gen_align)
        right.addWidget(b)
        row.addLayout(right)
        lay.addLayout(row)

        b = QPushButton("Check genome tool installations")
        b.clicked.connect(self._gen_tool_inventory)
        lay.addWidget(b)
        self.gen_out = QTextBrowser()
        self.gen_out.setOpenExternalLinks(False)
        lay.addWidget(self.gen_out, 1)
        self.gen_status = QLabel("No reference registered in this session.")
        self.gen_status.setObjectName("hint")
        self.gen_status.setWordWrap(True)
        lay.addWidget(self.gen_status)
        return w

    def _gen_choose_reference(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select reference FASTA", "",
                                               "FASTA (*.fa *.fasta *.fna *.fa.gz *.fasta.gz)")
        if path:
            self.gen_ref.setText(path)

    def _gen_register_reference(self):
        try:
            manifest = cg.reference_manifest(self.gen_ref.text().strip(),
                                              self.gen_assembly.text(),
                                              self.gen_species.text())
            path, _ = QFileDialog.getSaveFileName(self, "Save reference manifest",
                                                   "reference_manifest.json", "JSON (*.json)")
            if not path:
                return
            cg.save_reference_manifest(manifest, path)
            self.gen_status.setText(
                f"Registered {manifest['filename']} · {manifest['assembly']} · SHA256 {manifest['sha256']}")
            self.gen_out.setHtml("<b>Reference manifest</b><pre>" +
                                 json.dumps(manifest, indent=2) + "</pre>")
        except Exception as exc:
            QMessageBox.warning(self, "Reference registration", explain_error(exc))

    def _gen_tool_inventory(self):
        try:
            rows = cg.tool_inventory()
            self.gen_out.setHtml("<b>External genome tools</b><pre>" +
                                 json.dumps(rows, indent=2) + "</pre>")
            missing = [x["tool"] for x in rows if not x["available"]]
            self.gen_status.setText("Missing tools: " + (", ".join(missing) if missing else "All supported tools detected."))
        except Exception as exc:
            QMessageBox.warning(self, "Tool inventory", explain_error(exc))

    def _gen_fastq_qc(self):
        paths = [x.strip() for x in self.gen_reads.toPlainText().splitlines() if x.strip()]
        if not paths:
            QMessageBox.information(self, "FASTQ QC", "Enter one or more FASTQ paths first.")
            return
        try:
            results = [cg.fastq_qc(x) for x in paths]
            self.gen_out.setHtml("<b>FASTQ structural QC</b><pre>" +
                                 json.dumps(results, indent=2) + "</pre>")
            self.gen_status.setText("FASTQ QC completed. First 100,000 reads per file were examined.")
        except Exception as exc:
            QMessageBox.warning(self, "FASTQ QC", explain_error(exc))

    def _gen_align(self):
        ref = self.gen_ref.text().strip()
        reads = [x.strip() for x in self.gen_reads.toPlainText().splitlines() if x.strip()]
        if not ref or not reads:
            QMessageBox.information(self, "Read alignment", "Select a reference FASTA and enter read files.")
            return
        out, _ = QFileDialog.getSaveFileName(self, "Save aligned BAM", "aligned.bam", "BAM (*.bam)")
        if not out:
            return
        sam = out + ".tmp.sam"
        try:
            cmd = cg.build_minimap2_command(ref, reads, sam, self.gen_preset.currentText())
            self.run_job(_minimap2_sort_index, (cmd, sam, out),
                         lambda result: self._gen_alignment_done(result, sam, out),
                         "Running minimap2, samtools sort and index...")
        except Exception as exc:
            QMessageBox.warning(self, "Read alignment", explain_error(exc))

    def _gen_alignment_done(self, result, sam, bam):
        try:
            Path(sam).unlink(missing_ok=True)
        except Exception:
            pass
        self.gen_out.setHtml("<b>Alignment workflow</b><pre>" + json.dumps(result, indent=2) + "</pre>")
        self.gen_status.setText(f"Alignment complete: {bam}")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Genomics", "minimap2 alignment and samtools BAM processing",
                params={"bam": bam}, result={"indexed": True},
                provenance="External minimap2 and samtools; see captured versions/commands")
            self.shell.refresh_history()


    # ----------------------------------------------------------------- VEP
    def _vep_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        split = ScrollSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 8, 8, 0)
        ll.addWidget(QLabel("<b>Variants</b> — one per line"))
        self.var_text = QPlainTextEdit(
            "rs113488022\n"
            "17:g.7676154G>C\n"
            "ENST00000269305.9:c.215C>G\n"
            "rs121913529")
        self.var_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        ll.addWidget(self.var_text, 1)
        hint = QLabel("Accepts rsIDs (rs113488022), genomic HGVS (17:g.7676154G>C) and "
                      "transcript HGVS (ENST00000269305.9:c.215C>G). Up to 200 at a time.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        ll.addWidget(hint)
        r = QHBoxLayout()
        r.addWidget(QLabel("Species"))
        self.species = QComboBox()
        for name, key in services.VEP_SPECIES:
            self.species.addItem(name, key)
        r.addWidget(self.species, 1)
        ll.addLayout(r)
        r = QHBoxLayout()
        b = QPushButton("Load from file...")
        b.clicked.connect(self.load_variants)
        r.addWidget(b)
        self.btn_vep = QPushButton("Annotate")
        self.btn_vep.setObjectName("primary")
        self.btn_vep.clicked.connect(self.run_vep)
        r.addWidget(self.btn_vep, 1)
        ll.addLayout(r)
        b = QPushButton("Export annotation (CSV)")
        b.clicked.connect(self.export_vep)
        ll.addWidget(b)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 8, 0, 0)
        self.vep_table = QTableWidget(0, 9)
        self.vep_table.setHorizontalHeaderLabels(
            ["Variant", "Gene", "Transcript", "Consequence", "Impact", "HGVSp",
             "AA change", "SIFT", "PolyPhen"])
        self.vep_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.vep_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.vep_table.verticalHeader().hide()
        self.vep_table.cellClicked.connect(self._show_variant)
        rl.addWidget(self.vep_table, 2)
        self.vep_out = QTextBrowser()
        rl.addWidget(self.vep_out, 1)
        split.addWidget(right)
        split.setSizes([360, 940])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        return w

    # ------------------------------------------------------------- VCF workflow
    def _vcf_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        self.vcf_path_label = QLabel("No VCF loaded")
        self.vcf_path_label.setObjectName("hint")
        top.addWidget(self.vcf_path_label, 1)
        b_load = QPushButton("Load VCF / VCF.GZ")
        b_load.clicked.connect(self.load_vcf)
        top.addWidget(b_load)
        b_ref = QPushButton("Validate REF with FASTA")
        b_ref.clicked.connect(self.load_reference_fasta)
        top.addWidget(b_ref)
        lay.addLayout(top)

        filters = QHBoxLayout()
        self.vcf_pass_only = QCheckBox("PASS only")
        filters.addWidget(self.vcf_pass_only)
        filters.addWidget(QLabel("Min QUAL"))
        self.vcf_min_qual = QLineEdit()
        self.vcf_min_qual.setPlaceholderText("e.g. 30")
        self.vcf_min_qual.setMaximumWidth(80)
        # Empty means "no filter", so these stay free text rather than becoming
        # spin boxes; a validator keeps anything non-numeric out instead of
        # letting it through to fail later with "must be numeric".
        self.vcf_min_qual.setValidator(QDoubleValidator(0.0, 1e9, 3, self))
        filters.addWidget(self.vcf_min_qual)
        filters.addWidget(QLabel("Max AF"))
        self.vcf_max_af = QLineEdit()
        self.vcf_max_af.setPlaceholderText("e.g. 0.01")
        self.vcf_max_af.setMaximumWidth(90)
        self.vcf_max_af.setValidator(QDoubleValidator(0.0, 1.0, 6, self))
        filters.addWidget(self.vcf_max_af)
        filters.addWidget(QLabel("Consequence"))
        self.vcf_consequence = QComboBox()
        self.vcf_consequence.addItems([
            "All", "missense_variant", "synonymous_variant", "stop_gained",
            "frameshift_variant", "splice_donor_variant", "splice_acceptor_variant",
            "intron_variant", "5_prime_UTR_variant", "3_prime_UTR_variant",
            "inframe_insertion", "inframe_deletion", "start_lost", "stop_lost"
        ])
        filters.addWidget(self.vcf_consequence)
        b_filter = QPushButton("Apply filters")
        b_filter.clicked.connect(self.apply_vcf_filters)
        filters.addWidget(b_filter)
        self.vcf_count_label = QLabel("0 variants")
        filters.addWidget(self.vcf_count_label)
        filters.addStretch(1)
        lay.addLayout(filters)

        actions = QHBoxLayout()
        self.vcf_annotate_btn = QPushButton("Annotate filtered variants with VEP")
        self.vcf_annotate_btn.setObjectName("primary")
        self.vcf_annotate_btn.clicked.connect(self.annotate_vcf)
        actions.addWidget(self.vcf_annotate_btn)
        self.vcf_export_csv_btn = QPushButton("Export annotated CSV")
        self.vcf_export_csv_btn.clicked.connect(self.export_vcf_csv)
        actions.addWidget(self.vcf_export_csv_btn)
        self.vcf_export_btn = QPushButton("Export annotated VCF")
        self.vcf_export_btn.clicked.connect(self.export_vcf)
        actions.addWidget(self.vcf_export_btn)
        lay.addLayout(actions)

        self.vcf_status = QLabel(
            "Load a VCF file to parse records. Human VEP annotation assumes GRCh38 unless your input is explicitly mapped to another assembly.")
        self.vcf_status.setObjectName("hint")
        self.vcf_status.setWordWrap(True)
        lay.addWidget(self.vcf_status)

        self.vcf_table = QTableWidget(0, 15)
        self.vcf_table.setHorizontalHeaderLabels([
            "CHROM", "POS", "ID", "REF", "ALT", "Type", "QUAL", "FILTER",
            "AF", "REF check", "Gene", "Consequence", "Impact", "HGVSp", "Protein domain"
        ])
        self.vcf_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.vcf_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.vcf_table.verticalHeader().hide()
        self.vcf_table.horizontalHeader().setSectionResizeMode(11, QHeaderView.Stretch)
        lay.addWidget(self.vcf_table, 1)
        self.vcf_detail = QTextBrowser()
        self.vcf_detail.setMaximumHeight(115)
        lay.addWidget(self.vcf_detail)
        return w

    def load_variants(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(self, "Load variants", "",
                                                  "Text or CSV (*.txt *.csv *.tsv);;All files (*)")
        else:
            path = path
        if not path:
            return
        with open(path, encoding="utf-8", errors="replace") as fh:
            self.var_text.setPlainText(fh.read())

    def run_vep(self):
        variants = [l.strip() for l in self.var_text.toPlainText().splitlines() if l.strip()]
        if not variants:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Enter at least one variant.")
            return
        self.run_job(services.vep_annotate, (variants, self.species.currentData()),
                     self._show_vep, f"Annotating {len(variants)} variant(s) with Ensembl...",
                     (self.btn_vep,))

    def _show_vep(self, results):
        self.results = results
        from PySide6.QtGui import QColor
        rows = []
        for rec in results:
            if not rec["transcripts"]:
                rows.append((rec, None))
            for t in rec["transcripts"]:
                rows.append((rec, t))
        self.vep_rows = rows
        self.vep_table.setRowCount(len(rows))
        for i, (rec, t) in enumerate(rows):
            if t is None:
                vals = [rec["input"], "—", "—", rec["most_severe"], "", "", "", "", ""]
                impact = ""
            else:
                vals = [rec["input"], t["gene"],
                        t["transcript"] + (" ★" if t["canonical"] else ""),
                        ", ".join(t["consequences"]), t["impact"],
                        t["hgvsp"].split(":")[-1] if t["hgvsp"] else "",
                        t["amino_acids"], t["sift"], t["polyphen"]]
                impact = t["impact"]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                if c == 4 and impact in IMPACT_COLOUR:
                    it.setForeground(QColor(IMPACT_COLOUR[impact]))
                self.vep_table.setItem(i, c, it)
        self.vep_table.resizeColumnsToContents()
        self.vep_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        n_high = sum(1 for _, t in rows if t and t["impact"] == "HIGH")
        self.vep_out.setHtml(
            _CSS + f"<p><b>{len(results)}</b> variant(s), <b>{len(rows)}</b> transcript "
            f"consequences, <b>{n_high}</b> rated HIGH impact. ★ marks the canonical "
            "transcript. Click a row for detail.</p>"
            f"<p class=hint>Source: {results[0]['_source'] if results else 'Ensembl'} · "
            f"retrieved {results[0]['_retrieved'] if results else ''}</p>")
        if self.shell.project and results:
            self.shell.project.log_analysis(
                "Variants", f"VEP annotation of {len(results)} variant(s)",
                params={"species": self.species.currentText()},
                result={r["input"]: r["most_severe"] for r in results},
                provenance=f"Ensembl VEP REST API, retrieved {results[0]['_retrieved']}")
            self.shell.refresh_history()
        self.shell.set_status(f"{len(results)} variants annotated, {n_high} HIGH impact")

    def _show_variant(self, row, _c):
        if not (0 <= row < len(self.vep_rows)):
            return
        rec, t = self.vep_rows[row]
        h = [_CSS, f"<h2>{rec['input']}</h2><table>",
             f"<tr><td><b>Location</b></td><td>{rec['location']}</td></tr>",
             f"<tr><td><b>Alleles</b></td><td>{rec['allele']}</td></tr>",
             f"<tr><td><b>Most severe consequence</b></td><td>{rec['most_severe']}</td></tr>"]
        if rec["id"]:
            h.append(f"<tr><td><b>Known as</b></td><td>{rec['id']}</td></tr>")
        h.append("</table>")
        if rec["frequencies"]:
            h.append("<h3>Population frequency</h3><table>")
            for pop, val in sorted(rec["frequencies"].items())[:10]:
                h.append(f"<tr><td>{pop}</td><td>{val}</td></tr>")
            h.append("</table><p class=hint>A variant common in the general population is "
                     "unlikely to cause a rare severe disease on its own.</p>")
        if t:
            desc, _ = services.CONSEQUENCE_IMPACT.get(
                t["consequences"][0] if t["consequences"] else "", ("", ""))
            h.append(f"<h3>{t['gene']} · {t['transcript']}</h3><table>")
            for k, v in (("Consequence", ", ".join(t["consequences"])),
                         ("What that means", desc),
                         ("Impact", f"<b style='color:"
                                    f"{IMPACT_COLOUR.get(t['impact'], '#8fa8ba')}'>"
                                    f"{t['impact']}</b>"),
                         ("Biotype", t["biotype"]),
                         ("Coding change", t["hgvsc"]),
                         ("Protein change", t["hgvsp"]),
                         ("Amino acids", t["amino_acids"]),
                         ("Codons", t["codons"]),
                         ("Protein position", t["protein_position"])):
                if v:
                    h.append(f"<tr><td><b>{k}</b></td><td>{v}</td></tr>")
            h.append("</table>")
            if t["sift"] or t["polyphen"]:
                h.append("<h3>Missense predictors</h3><table>")
                if t["sift"]:
                    h.append(f"<tr><td><b>SIFT</b></td><td>{t['sift']}"
                             + (f" (score {t['sift_score']})" if t["sift_score"] is not None
                                else "") + "</td></tr>")
                if t["polyphen"]:
                    h.append(f"<tr><td><b>PolyPhen-2</b></td><td>{t['polyphen']}"
                             + (f" (score {t['polyphen_score']})"
                                if t["polyphen_score"] is not None else "") + "</td></tr>")
                h.append("</table><p class=hint>SIFT and PolyPhen are sequence-conservation "
                         "predictors. They agree with each other often and with reality less "
                         "often — treat 'damaging' as a hypothesis to test, never as evidence "
                         "of pathogenicity. Clinical classification needs ACMG criteria and a "
                         "database such as ClinVar.</p>")
        self.vep_out.setHtml("".join(h))

    def export_vep(self):
        if not self.results:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Annotate some variants first.")
            return
        path = self.shell.ask_save("variant_annotation.csv", "CSV (*.csv)")
        if not path:
            return
        rows = []
        for rec in self.results:
            if not rec["transcripts"]:
                rows.append([rec["input"], rec["location"], rec["allele"], rec["most_severe"],
                             "", "", "", "", "", "", "", "", rec["_retrieved"]])
            for t in rec["transcripts"]:
                rows.append([rec["input"], rec["location"], rec["allele"], rec["most_severe"],
                             t["gene"], t["transcript"], "yes" if t["canonical"] else "",
                             ";".join(t["consequences"]), t["impact"], t["hgvsc"], t["hgvsp"],
                             f"{t['sift']}/{t['polyphen']}", rec["_retrieved"]])
        text = cd.rows_to_csv(
            ["Input", "Location", "Alleles", "Most_severe", "Gene", "Transcript", "Canonical",
             "Consequences", "Impact", "HGVSc", "HGVSp", "SIFT_PolyPhen", "Retrieved"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "variant annotation")

    def load_vcf(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open VCF", "", "VCF files (*.vcf *.vcf.gz);;All files (*)")
        if not path:
            return
        self.run_job(cv.parse_vcf, (path,), self._vcf_loaded,
                     f"Parsing VCF file {path}...", ())

    def _vcf_loaded(self, document):
        self.vcf_document = document
        self.vcf_variants = document.variants
        self.vcf_path_label.setText(document.source_path)
        self.vcf_status.setText(
            f"Parsed {len(document.variants):,} allele-level variant rows from "
            f"{len(document.samples)} sample(s). Multi-allelic records are split by ALT allele.")
        self.apply_vcf_filters()

    def _vcf_filter_values(self):
        min_q = self.vcf_min_qual.text().strip()
        max_af = self.vcf_max_af.text().strip()
        try:
            min_q_value = float(min_q) if min_q else None
            max_af_value = float(max_af) if max_af else None
        except ValueError:
            raise ValueError("Min QUAL and Max AF must be numeric.")
        if max_af_value is not None and not 0 <= max_af_value <= 1:
            raise ValueError("Max AF must be between 0 and 1.")
        return min_q_value, max_af_value

    def apply_vcf_filters(self):
        if not self.vcf_variants:
            self.vcf_table.setRowCount(0)
            return
        try:
            min_q, max_af = self._vcf_filter_values()
            consequence = self.vcf_consequence.currentText()
            rows = cv.filter_variants(
                self.vcf_variants, pass_only=self.vcf_pass_only.isChecked(),
                min_quality=min_q, max_af=max_af,
                consequence="" if consequence == "All" else consequence)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        self.vcf_filtered = rows
        self._render_vcf_table()
        self.vcf_count_label.setText(f"{len(rows):,} / {len(self.vcf_variants):,} variants")

    def _render_vcf_table(self):
        rows = self.vcf_variants if self.vcf_filtered is None else self.vcf_filtered
        self.vcf_table.setRowCount(len(rows))
        for i, v in enumerate(rows):
            a = v.annotation
            terms = ", ".join(a.get("consequences", []))
            domains = sorted({d["domain"] for d in a.get("domain_overlaps", [])})
            vals = [
                v.chrom, str(v.pos), v.identifier, v.ref, v.alt, v.variant_type,
                "" if v.qual is None else f"{v.qual:g}", v.filter,
                str(v.info.get("AF", "")),
                next((r["status"] for r in self.reference_report if r["key"] == v.key), ""),
                ", ".join(sorted({t.get("gene", "") for t in a.get("transcripts", []) if t.get("gene")})),
                terms or a.get("most_severe", ""), a.get("impact", ""),
                ", ".join(sorted({t.get("hgvsp", "") for t in a.get("transcripts", []) if t.get("hgvsp")})),
                "; ".join(domains),
            ]
            for c, value in enumerate(vals):
                item = QTableWidgetItem(str(value))
                if c == 12 and value in IMPACT_COLOUR:
                    from PySide6.QtGui import QColor
                    item.setForeground(QColor(IMPACT_COLOUR[value]))
                self.vcf_table.setItem(i, c, item)
        self.vcf_table.resizeColumnsToContents()
        self.vcf_table.horizontalHeader().setSectionResizeMode(11, QHeaderView.Stretch)
        try:
            self.vcf_table.cellClicked.disconnect(self._show_vcf_variant)
        except (RuntimeError, TypeError):
            pass
        self.vcf_table.cellClicked.connect(self._show_vcf_variant)

    def _show_vcf_variant(self, row, _col):
        rows = self.vcf_filtered or self.vcf_variants
        if not (0 <= row < len(rows)):
            return
        v = rows[row]
        lines = [f"<b>{v.key}</b> · {v.variant_type}",
                 f"QUAL: {v.qual if v.qual is not None else 'missing'} · FILTER: {v.filter}",
                 f"INFO: {v.info}",
                 f"Samples: {v.samples}"]
        if v.annotation:
            lines.append(f"VEP: {v.annotation.get('most_severe', '')} · {v.annotation.get('impact', '')}")
            for t in v.annotation.get("transcripts", [])[:5]:
                lines.append(f"{t.get('gene')} / {t.get('transcript')}: "
                             f"{', '.join(t.get('consequences', []))} · {t.get('hgvsp', '')}")
            for d in v.annotation.get("domain_overlaps", []):
                lines.append(f"Domain overlap: residue {d['position']} in {d['domain']} "
                             f"({d['start']}-{d['end']}, {d['database']})")
        self.vcf_detail.setHtml(_CSS + "<br>".join(lines))

    def load_reference_fasta(self, path=None):
        if not self.vcf_variants:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load a VCF before validating REF alleles.")
            return
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Select reference FASTA", "", "FASTA (*.fa *.fasta *.fna *.fa.gz *.fasta.gz);;All files (*)")
        else:
            path = path
        if not path:
            return
        self.run_job(cv.validate_reference_fasta_path,
                     (self.vcf_variants, path), self._reference_checked,
                     "Checking VCF REF alleles against reference FASTA...", ())

    def _reference_checked(self, report):
        self.reference_report = report
        counts = {}
        for row in report:
            counts[row["status"]] = counts.get(row["status"], 0) + 1
        self.vcf_status.setText(
            "Reference check: " + " · ".join(f"{k}: {v}" for k, v in sorted(counts.items())) +
            ". REF mismatches must be resolved before interpreting annotation.")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Variants / Reference Validation", "VCF REF allele validation",
                params={"source_vcf": self.vcf_document.source_path if self.vcf_document else ""},
                result={"counts": counts},
                provenance="Local FASTA streaming comparison; VCF coordinates 1-based")
            self.shell.refresh_history()

    def annotate_vcf(self):
        if self.reference_report:
            failures = [r for r in self.reference_report
                        if r["status"] in {"REF_MISMATCH", "OUT_OF_BOUNDS", "CONTIG_NOT_FOUND"}]
            if failures:
                QMessageBox.warning(
                    self, "BIOINTELLIGENCE",
                    f"Reference validation found {len(failures)} unresolved REF/contig issue(s). "
                    "Resolve the genome-build or REF allele mismatch before annotation.")
                return
        if self.vcf_filtered is None:
            self.apply_vcf_filters()
        if not self.vcf_filtered:
            QMessageBox.information(self, "BIOINTELLIGENCE", "No filtered variants to annotate.")
            return
        unsupported = [v for v in self.vcf_filtered
                       if v.alt.startswith("<") or v.alt in {"*", "."}]
        if unsupported:
            QMessageBox.warning(
                self, "BIOINTELLIGENCE",
                f"{len(unsupported)} symbolic structural-variant or spanning-deletion allele(s) "
                "were excluded. This VEP region workflow currently handles sequence alleles, "
                "not full SV/CNV interpretation.")
        supported = [v for v in self.vcf_filtered
                     if not (v.alt.startswith("<") or v.alt in {"*", "."})]
        if not supported:
            return
        payload = [{"chrom": v.chrom, "pos": v.pos, "ref": v.ref, "alt": v.alt}
                   for v in supported]
        self._annotating_vcf_variants = supported
        self.run_job(services.vep_annotate_vcf_batches,
                     (payload, self.species.currentData()),
                     self._vcf_annotated,
                     f"Annotating {len(supported):,} VCF allele(s) with Ensembl VEP...",
                     (self.vcf_annotate_btn,))

    def _vcf_annotated(self, results):
        cv.attach_annotations(self._annotating_vcf_variants, results)
        if self.domains:
            cv.annotate_domain_overlap(self._annotating_vcf_variants, self.domains)
        self._render_vcf_table()
        self.vcf_status.setText(
            f"Ensembl VEP returned {len(results):,} annotation record(s) for "
            f"{len(self._annotating_vcf_variants):,} submitted allele(s). "
            "Consequences describe transcript effects, not disease pathogenicity.")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Variants / VCF Annotation", f"VEP annotation of {len(self._annotating_vcf_variants)} VCF alleles",
                params={"species": self.species.currentData()},
                result={"returned_records": len(results),
                        "annotated_alleles": sum(bool(v.annotation) for v in self._annotating_vcf_variants)},
                provenance="Ensembl VEP REST region endpoint")
            self.shell.refresh_history()

    def export_vcf_csv(self):
        if not self.vcf_variants:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load a VCF first.")
            return
        path = self.shell.ask_save("biointelligence_variants.csv", "CSV (*.csv)")
        if not path:
            return
        headers = ["CHROM", "POS", "ID", "REF", "ALT", "TYPE", "QUAL", "FILTER", "AF",
                   "GENE", "TRANSCRIPT", "CONSEQUENCE", "IMPACT", "HGVSc", "HGVSp",
                   "AA_CHANGE", "PROTEIN_DOMAIN", "CARRIER_SAMPLES"]
        text = cd.rows_to_csv(headers, cv.variants_to_rows(self.vcf_variants))
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "VCF annotation CSV")

    def export_vcf(self):
        if not self.vcf_document:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load a VCF first.")
            return
        path = self.shell.ask_save("biointelligence_annotated.vcf", "VCF (*.vcf)")
        if not path:
            return
        cv.write_annotated_vcf(self.vcf_document, path)
        self.shell.saved(path, "annotated VCF")

    # ------------------------------------------------------------- domains
    def _domain_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("UniProt accession"))
        self.acc = QLineEdit("P04637")
        self.acc.setMaximumWidth(150)
        self.acc.returnPressed.connect(self.run_domains)
        r.addWidget(self.acc)
        self.btn_dom = QPushButton("Get domains")
        self.btn_dom.setObjectName("primary")
        self.btn_dom.clicked.connect(self.run_domains)
        r.addWidget(self.btn_dom)
        b = QPushButton("From Structure module")
        b.clicked.connect(self.acc_from_structure)
        r.addWidget(b)
        b = QPushButton("Export CSV")
        b.clicked.connect(self.export_domains)
        r.addWidget(b)
        b = QPushButton("Save diagram")
        b.clicked.connect(lambda: self._save(self.dom_plot, "domains"))
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        self.dom_plot = Plot(height=3.4)
        lay.addWidget(self.dom_plot, 2)
        self.dom_table = QTableWidget(0, 6)
        self.dom_table.setHorizontalHeaderLabels(
            ["Accession", "Name", "Type", "Database", "Start", "End"])
        self.dom_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.dom_table.verticalHeader().hide()
        self.dom_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        lay.addWidget(self.dom_table, 2)
        self.dom_out = QTextBrowser()
        self.dom_out.setMaximumHeight(110)
        lay.addWidget(self.dom_out)
        return w

    def acc_from_structure(self):
        st = getattr(self.shell.struct_panel, "st", None)
        acc = (st.meta.get("UniProt", "") if st else "")
        if acc:
            self.acc.setText(acc)
            self.run_domains()
        else:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Fetch an AlphaFold DB model in the Structure module "
                                    "first — its UniProt accession will be picked up here.")

    def run_domains(self):
        acc = self.acc.text().strip()
        if not acc:
            return
        self.run_job(services.interpro_domains, (acc,), self._show_domains,
                     f"Looking up domains for {acc}...", (self.btn_dom,))

    def _show_domains(self, data):
        self.domains = data
        if self.vcf_variants:
            cv.annotate_domain_overlap(self.vcf_variants, data)
            self._render_vcf_table()
        entries = data["entries"]
        length = data["length"] or (max((e["end"] for e in entries), default=100))
        ax = self.dom_plot.fresh()
        ax.add_patch(__import__("matplotlib").patches.Rectangle(
            (1, -0.22), length, 0.44, facecolor="#1e3a52", edgecolor="#5b7487"))
        types = list(dict.fromkeys(e["type"] for e in entries))
        lanes = {}
        for e in entries:
            lane = 0
            while any(not (e["end"] < o[0] or e["start"] > o[1])
                      for o in lanes.get(lane, [])):
                lane += 1
            lanes.setdefault(lane, []).append((e["start"], e["end"]))
            y = 0.7 + lane * 0.62
            col = SERIES[types.index(e["type"]) % len(SERIES)]
            for fs, fe in e["fragments"]:
                ax.add_patch(__import__("matplotlib").patches.Rectangle(
                    (fs, y - 0.22), max(1, fe - fs), 0.44, facecolor=col,
                    edgecolor="#0b2033", linewidth=0.6))
            label = e["name"][:34] + ("…" if len(e["name"]) > 34 else "")
            ax.text((e["start"] + e["end"]) / 2, y, label, ha="center", va="center",
                    fontsize=6, color="#06202e")
        ax.set_xlim(0, length * 1.02)
        ax.set_ylim(-0.7, 0.7 + max(1, len(lanes)) * 0.62)
        ax.set_yticks([])
        ax.set_xlabel("Residue")
        ax.set_title(f"{data['accession']} — {length} residues, {len(entries)} annotations")
        from matplotlib.patches import Patch
        if types:
            ax.legend(handles=[Patch(color=SERIES[i % len(SERIES)], label=t)
                               for i, t in enumerate(types)], fontsize=6, loc="upper right",
                      ncol=min(3, len(types)))
        ax.grid(axis="x", alpha=0.25)
        self.dom_plot.draw_idle()

        self.dom_table.setRowCount(len(entries))
        for i, e in enumerate(entries):
            for c, v in enumerate([e["accession"], e["name"], e["type"], e["source"],
                                   str(e["start"]), str(e["end"])]):
                self.dom_table.setItem(i, c, QTableWidgetItem(v))
        self.dom_table.resizeColumnsToContents()
        self.dom_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.dom_out.setHtml(
            _CSS + (f"<p><b>{len(entries)}</b> annotations across {len(types)} "
                    f"type(s) over {length} residues.</p>" if entries else
                    "<p style='color:#fbbf24'>InterPro has no entries for this accession.</p>")
            + f"<p class=hint>Source: {data['_source']} · retrieved {data['_retrieved']}. "
              "InterPro combines member databases (Pfam, PROSITE, SMART, PANTHER and others), "
              "so overlapping entries describing the same region are normal — they are "
              "different databases agreeing, not separate domains.</p>")
        if self.shell.project and entries:
            self.shell.project.log_analysis(
                "Variants", f"InterPro domains: {data['accession']}",
                subject=data["accession"],
                result={"n_entries": len(entries),
                        "domains": [f"{e['name']} ({e['start']}-{e['end']})"
                                    for e in entries[:8]]},
                provenance=f"InterPro API, retrieved {data['_retrieved']}")
            self.shell.refresh_history()
        self.shell.set_status(f"{len(entries)} InterPro annotations for {data['accession']}")

    def export_domains(self):
        if not self.domains or not self.domains["entries"]:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Look up a protein first.")
            return
        path = self.shell.ask_save(f"{safe_name(self.domains['accession'])}_domains.csv",
                                   "CSV (*.csv)")
        if not path:
            return
        rows = [[e["accession"], e["name"], e["type"], e["source"], e["start"], e["end"],
                 self.domains["_retrieved"]] for e in self.domains["entries"]]
        text = cd.rows_to_csv(["InterPro_accession", "Name", "Type", "Database",
                               "Start", "End", "Retrieved"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "domain table")

    def _notes_tab(self):
        t = QTextBrowser()
        t.setHtml(_NOTES)
        return t

    def _save(self, plot, tag):
        path = self.shell.ask_save(f"{safe_name(tag)}.png",
                                   "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")



def _minimap2_sort_index(minimap_command, sam_path, bam_path):
    """Worker: align reads, coordinate-sort BAM, then build BAM index."""
    from . import core_genomics as cg
    from pathlib import Path
    import subprocess
    align = cg.run_command(minimap_command)
    sort_cmd = cg.build_samtools_sort_command(sam_path, bam_path)
    sort = cg.run_command(sort_cmd)
    index_cmd = [cg._require("samtools"), "index", bam_path]
    index = cg.run_command(index_cmd)
    return {"alignment": align, "sort": sort, "index": index,
            "bam": str(Path(bam_path).resolve()), "bai": str(Path(bam_path + ".bai").resolve())}


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:6px 0 4px 0} "
        "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>")

_NOTES = _CSS + """
<h1>Reading variant annotation</h1>

<h2>Writing the variant down</h2>
<table>
<tr><td><b>rsID</b></td><td><code>rs113488022</code> — a dbSNP identifier</td></tr>
<tr><td><b>Genomic HGVS</b></td><td><code>17:g.7676154G>C</code> — chromosome, position,
reference, alternate. Needs the right genome build (Ensembl uses GRCh38).</td></tr>
<tr><td><b>Transcript HGVS</b></td><td><code>ENST00000269305.9:c.215C>G</code> — position in
the coding sequence of a specific transcript</td></tr>
</table>
<p>A variant is reported against <b>every</b> transcript of the gene, which is why one input
produces several rows. The row marked ★ is the canonical transcript, and that is usually the
one to quote.</p>

<h2>Impact ratings</h2>
<table>
<tr><td style='color:#fb7185'><b>HIGH</b></td><td>Expected to break the protein: stop gained,
frameshift, splice donor or acceptor lost, start lost.</td></tr>
<tr><td style='color:#fbbf24'><b>MODERATE</b></td><td>Changes the protein without breaking it:
missense, in-frame indel.</td></tr>
<tr><td style='color:#38bdf8'><b>LOW</b></td><td>Unlikely to change the protein: synonymous,
splice region.</td></tr>
<tr><td style='color:#8fa8ba'><b>MODIFIER</b></td><td>Non-coding or regulatory; effect unknown
from sequence alone.</td></tr>
</table>
<p><b>Impact is a category, not a prediction of disease.</b> It describes what the variant does
to the reading frame, not what it does to the organism. Plenty of HIGH-impact variants sit in
genes that tolerate loss, and some synonymous variants matter through splicing or codon usage.</p>

<h2>SIFT and PolyPhen</h2>
<p>Both predict whether a missense change is tolerated, mainly from how conserved the position
is across species. They are useful for ranking a list. They are not diagnostic: published
benchmarks put their accuracy well short of what a clinical call requires, and they frequently
agree with each other while both being wrong, because they use similar evidence.</p>
<p>For a clinical interpretation you need ACMG/AMP criteria, ClinVar, segregation in the family,
and usually a functional assay. This module gives you none of that.</p>

<h2>Population frequency</h2>
<p>When Ensembl returns allele frequencies, read them first. A variant present in 2% of a
population is not causing a rare severe recessive disease by itself.</p>

<h2>InterPro domains</h2>
<p>InterPro merges predictions from Pfam, PROSITE, SMART, PANTHER, CDD and others. Overlapping
bars on the diagram usually mean several databases are describing the same region, not that
there are several domains stacked there.</p>
<p>Domain boundaries are predictions from sequence models. They are approximate, and the edges
in particular can be off by several residues — do not design a truncation construct from these
numbers without checking a structure.</p>
<h2>VCF workflow</h2>
<p>Load VCF 4.x files (plain .vcf or gzip-compressed .vcf.gz). Each alternate allele in a
multi-allelic row is represented as a separate analysis row. QUAL, FILTER, INFO/AF, FORMAT,
sample genotypes and carrier status are retained. PASS, minimum QUAL, maximum AF and consequence
filters are available.</p>
<p>Reference validation compares the VCF REF allele with the supplied FASTA using VCF's 1-based
coordinates. A mismatch or missing contig is a stop condition for the VEP workflow. Use a FASTA
from the same assembly as the VCF. Human coordinates are normally annotated against GRCh38 in
the current Ensembl species configuration.</p>
<p>VEP annotation is performed online through Ensembl's region endpoint. It reports transcript
consequences, canonical transcript status, gene, HGVSc/HGVSp, protein position, SIFT/PolyPhen
when available, and Ensembl population frequencies when returned. VEP consequence/impact is not
a clinical pathogenicity classification.</p>
<p>Symbolic structural variants (for example &lt;DEL&gt;, &lt;DUP&gt;, &lt;INV&gt;), breakends and
spanning-deletion alleles are not fully interpreted by this small-variant workflow. Use a
dedicated SV pipeline and review complex/multiallelic calls carefully. Left-normalisation and
variant representation checks should be performed with a validated tool such as bcftools norm
before downstream comparison.</p>
<p><b>Combining variants and domains:</b> when VEP supplies a protein residue position and
InterPro domain intervals are loaded for the corresponding protein, the module reports whether
that residue overlaps an annotated interval. This is a coordinate overlap only, not proof that
the variant disrupts the domain or changes protein function. Confirm transcript/protein accession
identity before interpreting the overlap.</p>
"""
