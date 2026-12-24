"""MODULE 02 — Transcriptomics: qPCR relative quantification and RNA-seq DE."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFileDialog, QGridLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QSplitter,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_data as cd
from . import core_stats as cs
from . import core_rnaseq as crna
from . import core_singlecell as csc
from .mod_deseq_tab import DeseqTab
from .widgets import JobMixin, Plot, SERIES, explain_error, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class TranscriptomicsPanel(QWidget, JobMixin):
    TITLE = "Transcriptomics"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.qpcr_df = None
        self.qpcr_result = None
        self.counts_df = None
        self.de = None
        self.sample_cols: list[str] = []
        self.group_labels: list[str] = []
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Transcriptomics")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Your own data: qPCR relative quantification (ΔΔCt) and differential "
                     "expression from an RNA-seq count table. Runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._qpcr_tab(), "qPCR (ΔΔCt)")
        self.tabs.addTab(self._rnaseq_tab(), "RNA-seq differential expression")
        self.tabs.addTab(self._eff_tab(), "Primer efficiency")
        self.deseq_tab = DeseqTab(self)
        self.tabs.addTab(self.deseq_tab, "PyDESeq2 (negative binomial)")
        self.tabs.addTab(self._pipeline_tab(), "RNA-seq pipelines")
        self.tabs.addTab(self._singlecell_tab(), "Single-cell && spatial")
        root.addWidget(self.tabs, 1)



    # ======================================================== single-cell/spatial
    def _singlecell_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        hint = QLabel(
            "Exploratory single-cell workflow: raw gene × cell count matrix → QC → "
            "library-size normalization/log1p → variable genes → PCA → K-means clusters → "
            "cluster-vs-rest marker tests. Spatial mode maps measured counts to supplied spot coordinates."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        row=QHBoxLayout()
        self.sc_path=QLineEdit()
        self.sc_path.setPlaceholderText("Raw count matrix CSV/TSV/Excel (genes in rows, cells in columns)")
        row.addWidget(self.sc_path,1)
        b=QPushButton("Load counts...")
        b.clicked.connect(self._sc_load_counts)
        row.addWidget(b)
        b=QPushButton("Backed H5AD QC...")
        b.setToolTip("Calculate per-cell QC in chunks without loading the full H5AD matrix into RAM")
        b.clicked.connect(self._sc_backed_h5ad_qc)
        row.addWidget(b)
        self.sc_gene_col=QComboBox()
        self.sc_gene_col.setMinimumWidth(120)
        row.addWidget(QLabel("Gene ID"))
        row.addWidget(self.sc_gene_col)
        lay.addLayout(row)

        row=QHBoxLayout()
        self.sc_min_genes=QSpinBox()
        self.sc_min_genes.setRange(0,1000000); self.sc_min_genes.setValue(2)
        self.sc_min_counts=QSpinBox()
        self.sc_min_counts.setRange(0,100000000); self.sc_min_counts.setValue(1)
        self.sc_max_mito=QDoubleSpinBox()
        self.sc_max_mito.setRange(0,100); self.sc_max_mito.setValue(100); self.sc_max_mito.setSuffix("%")
        self.sc_hvg=QSpinBox()
        self.sc_hvg.setRange(2,100000); self.sc_hvg.setValue(100)
        self.sc_clusters=QSpinBox()
        self.sc_clusters.setRange(2,1000); self.sc_clusters.setValue(3)
        for label,widget in (("Min detected genes",self.sc_min_genes),("Min counts",self.sc_min_counts),
                             ("Max mitochondrial %",self.sc_max_mito),("Top variable genes",self.sc_hvg),
                             ("K-means clusters",self.sc_clusters)):
            row.addWidget(QLabel(label)); row.addWidget(widget)
        b=QPushButton("Run single-cell analysis")
        b.setObjectName("primary")
        b.clicked.connect(self._sc_run)
        row.addWidget(b)
        b=QPushButton("Backed H5AD → UMAP + clusters...")
        b.setToolTip("Streaming HVG selection followed by PCA, UMAP and Leiden on the selected genes")
        b.clicked.connect(self._sc_backed_analysis)
        row.addWidget(b)
        lay.addLayout(row)

        self.sc_out=QTextBrowser()
        lay.addWidget(self.sc_out,1)
        row=QHBoxLayout()
        b=QPushButton("Export cell QC (CSV)")
        b.clicked.connect(self._sc_export_qc)
        row.addWidget(b)
        b=QPushButton("Export marker candidates (CSV)")
        b.clicked.connect(self._sc_export_markers)
        row.addWidget(b)
        b=QPushButton("Export spatial mapping (CSV)")
        b.clicked.connect(self._spatial_export)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        lay.addWidget(QLabel("<b>Spatial expression mapping</b>"))
        row=QHBoxLayout()
        self.spatial_coords=QLineEdit()
        self.spatial_coords.setPlaceholderText("Coordinate CSV with spot,x,y columns")
        row.addWidget(self.spatial_coords,1)
        b=QPushButton("Load coordinates...")
        b.clicked.connect(self._spatial_load_coords)
        row.addWidget(b)
        self.spatial_gene=QLineEdit()
        self.spatial_gene.setPlaceholderText("Gene symbol / ID")
        self.spatial_gene.setMaximumWidth(150)
        row.addWidget(self.spatial_gene)
        b=QPushButton("Map gene expression")
        b.clicked.connect(self._spatial_map_gene)
        row.addWidget(b)
        lay.addLayout(row)
        self.spatial_out=QTextBrowser()
        self.spatial_out.setMaximumHeight(190)
        lay.addWidget(self.spatial_out)
        self.sc_status=QLabel("Load a raw count matrix to begin. QC thresholds should be chosen for the tissue and assay.")
        self.sc_status.setObjectName("hint")
        self.sc_status.setWordWrap(True)
        lay.addWidget(self.sc_status)
        return w

    def _sc_load_counts(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path,_=QFileDialog.getOpenFileName(self,"Load single-cell raw count matrix","",
                "Tables (*.csv *.tsv *.txt *.xlsx *.xls);;All files (*)")
        else:
            path = path
        if not path: return
        try:
            df=cd.load_table(path)
            cols=[str(c) for c in df.columns]
            self.sc_gene_col.clear()
            self.sc_gene_col.addItems([c for c in cols if not np.issubdtype(df[c].dtype,np.number)] or cols[:1])
            self.sc_path.setText(path)
            self.sc_df=df
            self.sc_status.setText(f"Loaded table: {len(df)} genes/rows and {len(cols)-1} candidate cell columns.")
        except Exception as exc:
            QMessageBox.warning(self,"Single-cell input",explain_error(exc))

    def _sc_load_anndata(self, adata, source_path=""):
        """Load an AnnData object into the exploratory single-cell workspace."""
        import numpy as np
        import pandas as pd
        matrix = adata.X.toarray() if hasattr(adata.X, "toarray") else np.asarray(adata.X)
        if matrix.ndim != 2 or matrix.shape[0] < 1 or matrix.shape[1] < 1:
            raise ValueError("H5AD expression matrix is empty or not two-dimensional.")
        # Existing exploratory engine expects genes in rows and cells in columns.
        frame = pd.DataFrame(matrix.T, columns=adata.obs_names.astype(str))
        frame.insert(0, "Gene", adata.var_names.astype(str))
        self.sc_df = frame
        self.sc_gene_col.clear()
        self.sc_gene_col.addItem("Gene")
        self.sc_path.setText(str(source_path))
        self.tabs.setCurrentIndex(5)
        self.sc_status.setText(
            f"Loaded H5AD: {adata.n_vars:,} genes × {adata.n_obs:,} cells. "
            "Review QC thresholds before running exploratory analysis.")
        return frame

    def _sc_backed_h5ad_qc(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select large H5AD dataset", "", "AnnData (*.h5ad)")
        if not path:
            return
        try:
            out, _ = QFileDialog.getSaveFileName(self, "Save chunked cell QC", "h5ad_cell_qc.csv", "CSV (*.csv)")
            if not out:
                return
            result = csc.backed_h5ad_qc(path, output_csv=out, chunk_size=2048)
            self.sc_out.setHtml("<h3>Backed H5AD QC completed</h3>" +
                f"<p>Cells: {len(result):,} | Genes: {result.attrs.get('n_vars', 0):,} | Chunk size: {result.attrs.get('chunk_size')}</p>" +
                result.describe().to_html() + "<p>QC was calculated in backed/chunked mode. The complete expression matrix was not loaded into the exploratory clustering workspace.</p>")
            self.sc_status.setText(f"Chunked H5AD QC saved: {out}")
            self.shell.saved(out, "backed H5AD cell QC")
        except Exception as exc:
            QMessageBox.warning(self, "Backed H5AD QC", explain_error(exc))

    def _sc_backed_analysis(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select H5AD dataset", "", "AnnData (*.h5ad)")
        if not path: return
        output = QFileDialog.getExistingDirectory(self, "Select output directory for embedding and clusters")
        if not output: return
        annotation, _ = QFileDialog.getOpenFileName(self, "Optional cluster annotation CSV", "", "CSV (*.csv)")
        try:
            result = csc.backed_h5ad_embedding(path, output, annotation_csv=annotation or None)
            self.sc_out.setHtml("<h3>Backed H5AD analysis completed</h3><pre>" +
                json.dumps(result, indent=2) + "</pre><p>HVG selection was streamed from backed storage. The selected HVG matrix was then used for normalization, PCA, UMAP and Leiden clustering. Cell-type labels are only populated when supplied by your annotation CSV.</p>")
            self.sc_status.setText(f"Backed H5AD embedding and clusters saved in {output}")
            self.shell.saved(result['embedding_csv'], "single-cell embeddings and annotations")
            self.shell.saved(result['h5ad'], "HVG embedding AnnData")
        except Exception as exc:
            QMessageBox.warning(self, "Backed H5AD analysis", explain_error(exc))

    def _sc_run(self):
        if not hasattr(self,"sc_df"):
            QMessageBox.information(self,"Single-cell analysis","Load a raw count matrix first."); return
        try:
            genes,cells,counts=csc.counts_from_frame(self.sc_df,self.sc_gene_col.currentText())
            metrics=csc.qc_metrics(genes,cells,counts)
            filtered,keep=csc.filter_cells(counts,metrics,self.sc_min_genes.value(),
                                           self.sc_max_mito.value(),self.sc_min_counts.value())
            kept_cells=[c for c,k in zip(cells,keep) if k]
            if filtered.shape[1] < 3:
                raise ValueError(f"Only {filtered.shape[1]} cells passed QC. Relax thresholds only if scientifically justified.")
            logx=csc.normalize_log1p(filtered)
            mask,hvg=csc.highly_variable_genes(logx,self.sc_hvg.value())
            selected=logx[mask]
            if selected.shape[0] < 2:
                raise ValueError("At least two variable genes are required.")
            pcs,var=csc.pca_embedding(selected,min(20,selected.shape[0],selected.shape[1]-1))
            k=min(self.sc_clusters.value(),pcs.shape[0])
            labels=csc.cluster_cells(pcs[:,:min(10,pcs.shape[1])],k)
            markers=csc.marker_tests(logx,genes,labels)
            self.sc_result={"genes":genes,"cells":kept_cells,"counts":filtered,
                            "logx":logx,"labels":labels,"metrics":metrics.loc[keep].reset_index(drop=True)}
            self.sc_markers=markers
            qc=metrics.describe().to_html()
            marker_html=markers.groupby("cluster",group_keys=False).head(8).to_html(index=False) if not markers.empty else "No marker tests could be calculated."
            cluster_counts=pd.Series(labels).value_counts().sort_index().to_frame("cells").to_html()
            variance=", ".join(f"{100*v:.1f}%" for v in var[:5])
            self.sc_out.setHtml(
                f"<h3>Single-cell analysis summary</h3><p>Input: {len(genes)} genes × {len(cells)} cells. "
                f"Retained after QC: {len(kept_cells)} cells ({100*len(kept_cells)/len(cells):.1f}%).</p>"
                f"<p>PCA variance explained, first components: {variance}</p>"
                f"<h4>QC metrics</h4>{qc}<h4>Cluster sizes (K-means)</h4>{cluster_counts}"
                f"<h4>Top cluster-vs-rest marker candidates</h4>{marker_html}"
                "<p><b>Interpretation:</b> markers are exploratory Welch-test results with BH correction. "
                "Cell identities are not automatically assigned. This workflow does not perform doublet detection, "
                "batch correction, UMAP, pseudotime or reference-based cell annotation.</p>")
            self.sc_status.setText("Single-cell exploratory analysis completed. Export and inspect QC/markers before biological interpretation.")
            if self.shell.project:
                self.shell.project.log_analysis("Transcriptomics","Single-cell QC/PCA/K-means",
                    params={"min_genes":self.sc_min_genes.value(),"min_counts":self.sc_min_counts.value(),
                            "max_mito_percent":self.sc_max_mito.value(),"hvg":self.sc_hvg.value(),
                            "clusters":k},
                    result={"input_cells":len(cells),"retained_cells":len(kept_cells),"genes":len(genes)},
                    provenance="BIOINTELLIGENCE core_singlecell; log1p library-size normalization, PCA, K-means, Welch tests + BH")
                self.shell.refresh_history()
        except Exception as exc:
            QMessageBox.warning(self,"Single-cell analysis",explain_error(exc))


    def _sc_export_qc(self):
        if not hasattr(self,"sc_result"):
            QMessageBox.information(self,"Export QC","Run single-cell analysis first."); return
        path,_=QFileDialog.getSaveFileName(self,"Export cell QC","single_cell_qc.csv","CSV (*.csv)")
        if path:
            self.sc_result["metrics"].to_csv(path,index=False)
            self.shell.saved(path,"cell QC table")

    def _sc_export_markers(self):
        if not hasattr(self,"sc_markers"):
            QMessageBox.information(self,"Export markers","Run single-cell analysis first."); return
        path,_=QFileDialog.getSaveFileName(self,"Export marker candidates","cluster_markers.csv","CSV (*.csv)")
        if path:
            self.sc_markers.to_csv(path,index=False)
            self.shell.saved(path,"marker candidate table")

    def _spatial_export(self):
        if not hasattr(self,"spatial_result"):
            QMessageBox.information(self,"Export spatial mapping","Map a gene first."); return
        path,_=QFileDialog.getSaveFileName(self,"Export spatial mapping","spatial_expression.csv","CSV (*.csv)")
        if path:
            self.spatial_result.to_csv(path,index=False)
            self.shell.saved(path,"spatial expression table")

    def _spatial_load_coords(self):
        path,_=QFileDialog.getOpenFileName(self,"Load spatial coordinates","",
            "Tables (*.csv *.tsv *.txt *.xlsx *.xls);;All files (*)")
        if path: self.spatial_coords.setText(path)

    def _spatial_map_gene(self):
        if not hasattr(self,"sc_df"):
            QMessageBox.information(self,"Spatial mapping","Load the spot count matrix in the top section first."); return
        try:
            genes,spots,counts=csc.counts_from_frame(self.sc_df,self.sc_gene_col.currentText())
            coords=cd.load_table(self.spatial_coords.text().strip())
            result=csc.spatial_expression_summary(genes,spots,counts,coords,self.spatial_gene.text().strip())
            self.spatial_out.setHtml("<b>Spatial expression values (raw counts)</b><br>"+
                result.to_html(index=False,border=0))
            self.spatial_result=result
            self.sc_status.setText(f"Mapped {self.spatial_gene.text().strip()} to {len(result)} spatial spots.")
        except Exception as exc:
            QMessageBox.warning(self,"Spatial mapping",explain_error(exc))


    # ========================================================== RNA-seq pipelines
    def _pipeline_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        hint = QLabel(
            "External production pipeline adapter for nf-core/rnaseq and Salmon. "
            "This tab validates sample sheets and prepares reproducible commands. "
            "Nextflow, a container/Conda runtime, reference FASTA and GTF must be installed/provided separately."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        row = QHBoxLayout()
        self.pipe_samplesheet = QLineEdit()
        self.pipe_samplesheet.setPlaceholderText("nf-core/rnaseq samplesheet CSV")
        row.addWidget(self.pipe_samplesheet, 1)
        b = QPushButton("Choose sample sheet...")
        b.clicked.connect(self._pipe_choose_sheet)
        row.addWidget(b)
        b = QPushButton("Build from FASTQ folder...")
        b.clicked.connect(self._pipe_build_samplesheet)
        row.addWidget(b)
        b = QPushButton("Validate sample sheet")
        b.clicked.connect(self._pipe_validate_sheet)
        row.addWidget(b)
        lay.addLayout(row)

        row = QHBoxLayout()
        self.pipe_fasta = QLineEdit()
        self.pipe_fasta.setPlaceholderText("Reference FASTA")
        self.pipe_gtf = QLineEdit()
        self.pipe_gtf.setPlaceholderText("Annotation GTF")
        self.pipe_outdir = QLineEdit()
        self.pipe_outdir.setPlaceholderText("Output directory")
        row.addWidget(self.pipe_fasta, 1)
        row.addWidget(self.pipe_gtf, 1)
        row.addWidget(self.pipe_outdir, 1)
        lay.addLayout(row)

        row = QHBoxLayout()
        self.pipe_profile = QComboBox()
        self.pipe_profile.addItems(["docker", "singularity", "apptainer", "conda"])
        self.pipe_version = QLineEdit("3.19.0")
        self.pipe_version.setMaximumWidth(100)
        self.pipe_genome = QLineEdit()
        self.pipe_genome.setPlaceholderText("Optional nf-core genome key")
        row.addWidget(QLabel("Execution profile"))
        row.addWidget(self.pipe_profile)
        row.addWidget(QLabel("Pipeline release"))
        row.addWidget(self.pipe_version)
        row.addWidget(self.pipe_genome, 1)
        b = QPushButton("Check external tools")
        b.clicked.connect(self._pipe_inventory)
        row.addWidget(b)
        lay.addLayout(row)

        row = QHBoxLayout()
        b = QPushButton("Build nf-core/rnaseq command")
        b.clicked.connect(self._pipe_build_command)
        row.addWidget(b)
        b = QPushButton("Run nf-core/rnaseq")
        b.setObjectName("primary")
        b.clicked.connect(self._pipe_run)
        row.addWidget(b)
        b = QPushButton("Import pipeline counts for DE...")
        b.clicked.connect(self._pipe_import_counts)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        self.pipe_out = QTextBrowser()
        lay.addWidget(self.pipe_out, 1)
        self.pipe_status = QLabel("No RNA-seq pipeline sample sheet validated.")
        self.pipe_status.setObjectName("hint")
        self.pipe_status.setWordWrap(True)
        lay.addWidget(self.pipe_status)
        return w

    def _pipe_build_samplesheet(self):
        folder = QFileDialog.getExistingDirectory(self, "Select folder containing FASTQ files", "")
        if not folder:
            return
        try:
            df = crna.discover_fastq_pairs(folder, recursive=True, strandedness="auto")
            warnings = df.attrs.get("warnings", [])
            path, _ = QFileDialog.getSaveFileName(self, "Save nf-core/rnaseq sample sheet",
                                                   "samplesheet.csv", "CSV (*.csv)")
            if not path:
                return
            crna.write_nfcore_samplesheet(df, path, strandedness="auto")
            self.pipe_samplesheet.setText(path)
            self.pipe_out.setHtml("<b>Automatically constructed sample sheet</b><br>" +
                                  df.to_html(index=False, border=0) +
                                  ("<h4>Discovery warnings</h4><pre>" + "\n".join(warnings) + "</pre>" if warnings else ""))
            self.pipe_status.setText(f"Created sample sheet for {len(df)} sample(s). Review pairing and strandedness before running nf-core/rnaseq.")
        except Exception as exc:
            QMessageBox.warning(self, "FASTQ sample-sheet construction", explain_error(exc))

    def _pipe_choose_sheet(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose nf-core sample sheet", "",
                                               "CSV (*.csv)")
        if path:
            self.pipe_samplesheet.setText(path)

    def _pipe_validate_sheet(self):
        try:
            df = crna.validate_nfcore_samplesheet(self.pipe_samplesheet.text().strip(), True)
            self.pipe_out.setHtml("<b>Validated nf-core/rnaseq sample sheet</b><br>" +
                                  df.to_html(index=False, border=0))
            self.pipe_status.setText(
                f"Valid sample sheet: {len(df)} samples. Paired-end samples should have both FASTQ paths.")
            self.pipe_validated = True
        except Exception as exc:
            self.pipe_validated = False
            QMessageBox.warning(self, "RNA-seq sample sheet", explain_error(exc))

    def _pipe_inventory(self):
        try:
            tools = crna.tool_inventory()
            self.pipe_out.setHtml("<b>RNA-seq external tools</b><pre>" +
                                  json.dumps(tools, indent=2) + "</pre>")
            missing = [x["tool"] for x in tools if not x["available"]]
            self.pipe_status.setText("Missing: " + (", ".join(missing) if missing else "All checked tools detected."))
        except Exception as exc:
            QMessageBox.warning(self, "RNA-seq tools", explain_error(exc))

    def _pipe_command(self):
        return crna.build_nfcore_rnaseq_command(
            self.pipe_samplesheet.text().strip(), self.pipe_outdir.text().strip(),
            self.pipe_fasta.text().strip(), self.pipe_gtf.text().strip(),
            self.pipe_genome.text().strip() or None,
            self.pipe_profile.currentText(), self.pipe_version.text().strip())

    def _pipe_build_command(self):
        try:
            if not getattr(self, "pipe_validated", False):
                self._pipe_validate_sheet()
            if not getattr(self, "pipe_validated", False):
                return
            command = self._pipe_command()
            self.pipe_out.setHtml("<b>Prepared command (argument-safe)</b><pre>" +
                                  json.dumps(command, indent=2) + "</pre>")
            self.pipe_status.setText(
                "Command prepared. Check pipeline version, reference build, container availability and resource requirements before execution.")
        except Exception as exc:
            QMessageBox.warning(self, "Build pipeline command", explain_error(exc))

    def _pipe_run(self):
        try:
            if not getattr(self, "pipe_validated", False):
                self._pipe_validate_sheet()
            if not getattr(self, "pipe_validated", False):
                return
            command = self._pipe_command()
            answer = QMessageBox.question(
                self, "Run nf-core/rnaseq",
                "This launches a potentially long-running external workflow and may download containers or reference resources. Continue?")
            if answer != QMessageBox.Yes:
                return
            self.run_job(crna.run_pipeline, (command,),
                         self._pipe_finished, "Running nf-core/rnaseq...")
        except Exception as exc:
            QMessageBox.warning(self, "Run RNA-seq pipeline", explain_error(exc))

    def _pipe_import_counts(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select nf-core gene-count output", self.pipe_outdir.text().strip(),
                                               "Count tables (*.tsv *.txt *.csv);;All files (*)")
        if not path: return
        try:
            frame = crna.import_nfcore_counts(path)
            self.counts_df = frame
            self.sample_cols = [str(c) for c in frame.columns if c != "Gene"]
            self.group_labels = cd.guess_groups(self.sample_cols)
            self.de_gene_col.clear(); self.de_gene_col.addItem("Gene")
            self._fill_sample_table()
            self.tabs.setCurrentIndex(1)
            self.pipe_status.setText(f"Imported {len(frame):,} genes and {len(self.sample_cols)} samples. Assign biological groups in the RNA-seq DE tab before analysis.")
            self.shell.set_status("Pipeline gene counts imported into differential-expression workspace")
        except Exception as exc:
            QMessageBox.warning(self, "Import pipeline counts", explain_error(exc))

    def _pipe_finished(self, result):
        self.pipe_out.setHtml("<b>nf-core/rnaseq execution report</b><pre>" +
                              json.dumps(result, indent=2) + "</pre>")
        self.pipe_status.setText("nf-core/rnaseq completed successfully. Review its MultiQC and pipeline reports.")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Transcriptomics", "nf-core/rnaseq pipeline",
                params={"command": result.get("command", [])},
                result={"returncode": result.get("returncode")},
                provenance="External nf-core/rnaseq / Nextflow; full stdout and stderr shown in panel")
            self.shell.refresh_history()


    # ================================================================== qPCR
    def _qpcr_tab(self):
        w = QWidget()
        split = ScrollSplitter(Qt.Horizontal)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        ll.addWidget(QLabel("Paste or load a table with one row per sample:"))
        self.qpcr_text = QPlainTextEdit()
        self.qpcr_text.setPlainText(cd.DEMO_QPCR)
        self.qpcr_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        ll.addWidget(self.qpcr_text, 1)
        hint = QLabel("Columns needed: a group column, a target-gene Ct column and a "
                      "reference-gene (housekeeping) Ct column. Tab- or comma-separated. "
                      "The example above is loaded so you can press Run straight away.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        ll.addWidget(hint)
        br = QHBoxLayout()
        b1 = QPushButton("Load CSV / Excel...")
        b1.clicked.connect(self.load_qpcr_file)
        b2 = QPushButton("Read columns")
        b2.clicked.connect(self.read_qpcr_columns)
        br.addWidget(b1)
        br.addWidget(b2)
        ll.addLayout(br)

        box = QGroupBox("Columns and settings")
        # One form, not seven separate rows of label + field. Each row used to
        # be its own QHBoxLayout, so every field began at whatever x its own
        # label happened to end at and the seven left edges were ragged.
        # A two-column grid, not seven separate QHBoxLayouts and not a
        # QFormLayout. The seven rows each used to be their own box layout,
        # so every field began at whatever x its own label happened to end
        # at and the left edges were ragged. A QFormLayout aligns them but
        # draws label and field on top of each other when the panel is
        # narrower than the longest label plus the field's 150px minimum,
        # which tests/test_no_widget_overlap catches. A grid gives column 0
        # the width of the widest label and column 1 the rest, so the fields
        # line up and nothing is ever drawn over anything.
        bl = QGridLayout(box)
        bl.setColumnStretch(1, 1)
        _row = [0]

        def add_row(text, field):
            label = QLabel(text)
            label.setWordWrap(True)
            bl.addWidget(label, _row[0], 0, Qt.AlignRight | Qt.AlignVCenter)
            bl.addWidget(field, _row[0], 1)
            _row[0] += 1
        for label, attr in [("Group column", "q_group"), ("Target Ct column", "q_target"),
                            ("Reference Ct column", "q_ref"), ("Control group", "q_control")]:
            combo = QComboBox()
            combo.setMinimumWidth(150)
            setattr(self, attr, combo)
            add_row(label, combo)
        self.q_eff = QDoubleSpinBox()
        self.q_eff.setRange(1.5, 2.5)
        self.q_eff.setSingleStep(0.01)
        self.q_eff.setDecimals(3)
        self.q_eff.setValue(2.0)
        self.q_eff.setToolTip("2.0 = ideal doubling (Livak). Use a measured value for Pfaffl.")
        add_row("Amplification efficiency", self.q_eff)
        self.q_test = QComboBox()
        self.q_test.addItems(cs.TEST_NAMES)
        add_row("Statistical test", self.q_test)
        self.q_name = QLineEdit()
        self.q_name.setPlaceholderText("e.g. IL6")
        add_row("Gene name", self.q_name)
        ll.addWidget(box)
        self.q_run = QPushButton("Run ΔΔCt analysis")
        self.q_run.setObjectName("primary")
        self.q_run.setMinimumHeight(36)
        self.q_run.clicked.connect(self.run_qpcr)
        ll.addWidget(self.q_run)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.q_plot = Plot(height=3.0)
        rl.addWidget(self.q_plot, 1)
        self.q_out = QTextBrowser()
        rl.addWidget(self.q_out, 1)
        rr = QHBoxLayout()
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save_plot(self.q_plot, "qpcr"))
        rr.addWidget(b)
        b = QPushButton("Export results (CSV)")
        b.clicked.connect(self.export_qpcr)
        rr.addWidget(b)
        rr.addStretch(1)
        rl.addLayout(rr)
        split.addWidget(right)
        split.setSizes([480, 780])
        split.setChildrenCollapsible(False)
        lay.addWidget(split)
        return w

    def _qpcr_df(self):
        if self.qpcr_df is not None and not self.qpcr_text.toPlainText().strip():
            return self.qpcr_df
        return cd.parse_pasted(self.qpcr_text.toPlainText())

    def load_qpcr_file(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Load qPCR table", "",
                "Tables (*.csv *.tsv *.txt *.xlsx *.xls);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            df = cd.load_table(path)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read the file:\n{e}")
            return
        self.qpcr_df = df
        self.qpcr_text.setPlainText(df.to_csv(index=False))
        self.read_qpcr_columns()
        self.shell.set_status(f"Loaded {path} — {len(df)} rows")

    def read_qpcr_columns(self):
        try:
            df = self._qpcr_df()
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read the table:\n{e}")
            return
        self.qpcr_df = df
        cols = [str(c) for c in df.columns]
        num = cd.numeric_columns(df)
        txt = cd.text_columns(df) or cols
        for combo, options, prefer in [(self.q_group, txt, ("group", "treatment", "condition")),
                                       (self.q_target, num, ("target", "gene", "ct")),
                                       (self.q_ref, num, ("ref", "house", "gapdh", "actin"))]:
            combo.clear()
            combo.addItems(options)
            for i, c in enumerate(options):
                if any(k in c.lower() for k in prefer):
                    combo.setCurrentIndex(i)
                    break
        self._refresh_control_groups()
        self.q_group.currentIndexChanged.connect(self._refresh_control_groups)
        self.shell.set_status(f"{len(df)} rows, {len(cols)} columns read")

    def _refresh_control_groups(self):
        if self.qpcr_df is None or not self.q_group.currentText():
            return
        try:
            vals = list(dict.fromkeys(self.qpcr_df[self.q_group.currentText()].astype(str)))
        except Exception:
            return
        cur = self.q_control.currentText()
        self.q_control.clear()
        self.q_control.addItems(vals)
        if cur in vals:
            self.q_control.setCurrentText(cur)
        else:
            for i, v in enumerate(vals):
                if any(k in v.lower() for k in ("control", "ctrl", "untreated", "vehicle", "wt")):
                    self.q_control.setCurrentIndex(i)
                    break

    def run_qpcr(self):
        try:
            df = self._qpcr_df()
            self.qpcr_df = df
            if not self.q_group.currentText():
                self.read_qpcr_columns()
            gcol, tcol, rcol = (self.q_group.currentText(), self.q_target.currentText(),
                                self.q_ref.currentText())
            if not (gcol and tcol and rcol):
                raise ValueError("Choose the group, target and reference columns first "
                                 "(press 'Read columns').")
            if tcol == rcol:
                raise ValueError("The target and reference columns must be different.")
            target = cd.groups_from_long(df, gcol, tcol)
            ref = cd.groups_from_long(df, gcol, rcol)
            res = cs.delta_delta_ct(target, ref, self.q_control.currentText(),
                                    self.q_eff.value(), self.q_test.currentText())
            res.gene = self.q_name.text().strip() or tcol
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not run the analysis:\n{e}")
            return
        self.qpcr_result = res
        self._draw_qpcr(res)
        if self.shell.project:
            self.shell.project.log_analysis(
                "Transcriptomics", f"qPCR ΔΔCt: {res.gene}", subject=res.gene,
                params={"efficiency": res.efficiency, "control": res.control,
                        "test": res.stats.get("test", "")},
                result={"fold_change": res.fold},
                provenance="Livak 2^-ddCt on user data; statistics on dCt values (scipy)")
            self.shell.refresh_history()
        self.shell.set_status(f"ΔΔCt done for {res.gene}")

    def _draw_qpcr(self, res: cs.QpcrResult):
        ax = self.q_plot.fresh()
        groups = [res.control] + [g for g in res.groups if g != res.control]
        vals = [res.fold.get(g, np.nan) for g in groups]
        errs = []
        for g in groups:
            lo, hi = res.fold_ci.get(g, (np.nan, np.nan))
            f = res.fold.get(g, np.nan)
            errs.append([max(0, f - lo) if np.isfinite(lo) else 0,
                         max(0, hi - f) if np.isfinite(hi) else 0])
        err = np.array(errs).T if errs else None
        ax.bar(groups, vals, yerr=err, capsize=5,
                      color=[SERIES[i % len(SERIES)] for i in range(len(groups))])
        # scatter the individual replicates, converted to fold scale
        ctrl_mean = float(np.nanmean(res.dct[res.control]))
        for i, g in enumerate(groups):
            pts = [res.efficiency ** (-(d - ctrl_mean)) for d in res.dct.get(g, [])]
            ax.scatter([i] * len(pts), pts, color="#0b2033", zorder=3, s=18,
                       edgecolors="white", linewidths=0.6)
        ax.axhline(1.0, color="#8fa8ba", ls="--", lw=0.8)
        ax.set_ylabel(f"Relative expression ({res.efficiency:g}^-ΔΔCt)")
        ax.set_title(f"{res.gene} — relative to {res.control}")
        ax.grid(axis="y", alpha=0.3)
        st = res.stats
        if st and np.isfinite(st.get("p", np.nan)) and len(groups) == 2:
            top = max(v for v in vals if np.isfinite(v))
            ax.text(0.5, top * 1.12, st["stars"], ha="center", fontsize=11)
            ax.set_ylim(0, top * 1.3)
        self.q_plot.draw_idle()

        h = [_CSS, f"<h2>{res.gene}</h2><table>",
             f"<tr><td><b>Method</b></td><td>Livak {res.efficiency:g}<sup>-ΔΔCt</sup>, "
             f"relative to <b>{res.control}</b></td></tr>"]
        h.append("</table><h3>Per group</h3><table><tr><th>Group</th><th>n</th>"
                 "<th>mean ΔCt</th><th>ΔΔCt</th><th>Fold change</th><th>95% CI</th></tr>")
        for g in groups:
            d = res.dct.get(g, [])
            lo, hi = res.fold_ci.get(g, (np.nan, np.nan))
            ci = f"{lo:.2f} – {hi:.2f}" if np.isfinite(lo) else "—"
            h.append(f"<tr><td>{g}</td><td>{len(d)}</td><td>{np.mean(d):.3f}</td>"
                     f"<td>{res.ddct.get(g, float('nan')):+.3f}</td>"
                     f"<td><b>{res.fold.get(g, float('nan')):.3f}</b></td><td>{ci}</td></tr>")
        h.append("</table>")
        if st:
            h.append(f"<h3>Statistics</h3><p>{st['test']} on ΔCt values: "
                     f"statistic = {st['statistic']:.4g}, <b>p = {st['p']:.4g}</b> "
                     f"({st['stars']})</p>")
            if "cohens_d" in st and np.isfinite(st["cohens_d"]):
                h.append(f"<p>Effect size (Cohen's d on ΔCt): {st['cohens_d']:.3f}</p>")
            if st.get("note"):
                h.append(f"<p class=hint>{st['note']}</p>")
            if st.get("posthoc"):
                h.append("<h3>Pairwise comparisons (Benjamini-Hochberg)</h3><table>"
                         "<tr><th>Comparison</th><th>p</th><th>q</th><th></th></tr>")
                for d in st["posthoc"]:
                    h.append(f"<tr><td>{d['a']} vs {d['b']}</td><td>{d['p']:.4g}</td>"
                             f"<td>{d['q']:.4g}</td><td>{d['stars']}</td></tr>")
                h.append("</table><p class=hint>These are pairwise tests with FDR control, "
                         "not Tukey HSD or Dunn's test.</p>")
        h.append("<p class=hint>Statistics are run on ΔCt values, not on fold changes, because "
                 "fold changes are not normally distributed. The error bars are a 95% confidence "
                 "interval computed on ΔCt and then transformed. "
                 "Check your primer efficiency in the next tab — the Livak method assumes the "
                 "target and reference amplify at the same, near-100% efficiency.</p>")
        self.q_out.setHtml("".join(h))

    def export_qpcr(self):
        res = self.qpcr_result
        if not res:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run the analysis first.")
            return
        path = self.shell.ask_save(f"{safe_name(res.gene)}_ddct.csv", "CSV (*.csv)")
        if not path:
            return
        rows = []
        for g in res.groups:
            lo, hi = res.fold_ci.get(g, (np.nan, np.nan))
            for i, d in enumerate(res.dct.get(g, [])):
                rows.append([res.gene, g, i + 1, f"{d:.4f}", "", "", "", ""])
            rows.append([res.gene, g, "MEAN", f"{np.mean(res.dct.get(g, [np.nan])):.4f}",
                         f"{res.ddct.get(g, np.nan):.4f}", f"{res.fold.get(g, np.nan):.4f}",
                         f"{lo:.4f}" if np.isfinite(lo) else "",
                         f"{hi:.4f}" if np.isfinite(hi) else ""])
        st = res.stats
        if st:
            rows.append([])
            rows.append(["Test", st.get("test", ""), "statistic", f"{st.get('statistic', ''):.6g}",
                         "p", f"{st.get('p', ''):.6g}", "", ""])
        text = cd.rows_to_csv(["Gene", "Group", "Replicate", "dCt", "ddCt", "Fold",
                               "CI_low", "CI_high"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "qPCR results")

    # =============================================================== RNA-seq
    def _rnaseq_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)

        bar = QHBoxLayout()
        b = QPushButton("Load count table (CSV / Excel)...")
        b.clicked.connect(self.load_counts)
        bar.addWidget(b)
        bar.addWidget(QLabel("Gene column"))
        self.de_gene_col = QComboBox()
        self.de_gene_col.setMinimumWidth(130)
        bar.addWidget(self.de_gene_col)
        bar.addWidget(QLabel("Normalise"))
        self.de_norm = QComboBox()
        self.de_norm.addItems(["Median of ratios", "CPM", "None"])
        bar.addWidget(self.de_norm)
        bar.addWidget(QLabel("Test"))
        self.de_test = QComboBox()
        self.de_test.addItems(["Welch's t-test", "Unpaired t-test", "Mann-Whitney U"])
        bar.addWidget(self.de_test)
        bar.addWidget(QLabel("Min total count"))
        self.de_mincount = QSpinBox()
        self.de_mincount.setRange(0, 100000)
        self.de_mincount.setValue(10)
        bar.addWidget(self.de_mincount)
        bar.addStretch(1)
        lay.addWidget(_row(bar))

        bar2 = QHBoxLayout()
        bar2.addWidget(QLabel("Compare"))
        self.de_group_a = QComboBox()
        self.de_group_a.setMinimumWidth(120)
        bar2.addWidget(self.de_group_a)
        bar2.addWidget(QLabel("vs"))
        self.de_group_b = QComboBox()
        self.de_group_b.setMinimumWidth(120)
        bar2.addWidget(self.de_group_b)
        bar2.addWidget(QLabel("  |log2FC| ≥"))
        self.de_fc = QDoubleSpinBox()
        self.de_fc.setRange(0, 10)
        self.de_fc.setSingleStep(0.5)
        self.de_fc.setValue(1.0)
        bar2.addWidget(self.de_fc)
        bar2.addWidget(QLabel("FDR q <"))
        self.de_q = QDoubleSpinBox()
        self.de_q.setRange(0.001, 1.0)
        self.de_q.setSingleStep(0.01)
        self.de_q.setDecimals(3)
        self.de_q.setValue(0.05)
        bar2.addWidget(self.de_q)
        self.de_run = QPushButton("Run differential expression")
        self.de_run.setObjectName("primary")
        self.de_run.clicked.connect(self.run_de)
        bar2.addWidget(self.de_run)
        bar2.addStretch(1)
        lay.addWidget(_row(bar2))

        split = ScrollSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        ll.addWidget(QLabel("<b>Samples and groups</b> — edit a group name to regroup"))
        self.sample_table = QTableWidget(0, 2)
        self.sample_table.setHorizontalHeaderLabels(["Sample", "Group"])
        self.sample_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.sample_table.verticalHeader().hide()
        self.sample_table.itemChanged.connect(self._groups_edited)
        ll.addWidget(self.sample_table, 1)
        split.addWidget(left)

        self.de_tabs = ScrollTabWidget()
        self.volcano = Plot(height=3.4)
        self.de_tabs.addTab(self.volcano, "Volcano")
        self.heatmap = Plot(height=3.4)
        hw = QWidget()
        hl = QVBoxLayout(hw)
        hl.addWidget(self.heatmap, 1)
        hr = QHBoxLayout()
        hr.addWidget(QLabel("Top variable genes"))
        self.heat_n = QSpinBox()
        self.heat_n.setRange(5, 200)
        self.heat_n.setValue(40)
        self.heat_n.valueChanged.connect(self._draw_heatmap)
        hr.addWidget(self.heat_n)
        hr.addStretch(1)
        hl.addLayout(hr)
        self.de_tabs.addTab(hw, "Heatmap")
        self.pca_plot = Plot(height=3.4)
        self.de_tabs.addTab(self.pca_plot, "PCA")
        self.de_table = QTableWidget(0, 7)
        self.de_table.setHorizontalHeaderLabels(
            ["Gene", "Base mean", "Mean A", "Mean B", "log2FC", "p", "q (FDR)"])
        self.de_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.de_table.verticalHeader().hide()
        self.de_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.de_tabs.addTab(self.de_table, "Results table")
        self.de_notes = QTextBrowser()
        self.de_notes.setHtml(_DE_NOTES)
        self.de_tabs.addTab(self.de_notes, "Method and limits")
        split.addWidget(self.de_tabs)
        split.setSizes([300, 960])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)

        br = QHBoxLayout()
        b = QPushButton("Export DE table (CSV)")
        b.clicked.connect(self.export_de)
        br.addWidget(b)
        b = QPushButton("Save current plot")
        b.clicked.connect(self._save_de_plot)
        br.addWidget(b)
        b = QPushButton("Send significant genes to Pathway module →")
        b.clicked.connect(self.send_to_pathway)
        br.addWidget(b)
        br.addStretch(1)
        lay.addLayout(br)
        return w

    def load_counts(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Load count table", "", "Tables (*.csv *.tsv *.txt *.xlsx *.xls);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            df = cd.load_table(path)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read the file:\n{e}")
            return
        self.counts_df = df
        cols = [str(c) for c in df.columns]
        num = cd.numeric_columns(df)
        self.de_gene_col.clear()
        self.de_gene_col.addItems([c for c in cols if c not in num] or cols)
        self.sample_cols = [c for c in num]
        self.group_labels = cd.guess_groups(self.sample_cols)
        self._fill_sample_table()
        self.shell.set_status(f"Loaded {len(df)} genes × {len(self.sample_cols)} samples")

    def _fill_sample_table(self):
        self.sample_table.blockSignals(True)
        self.sample_table.setRowCount(len(self.sample_cols))
        for i, (s, g) in enumerate(zip(self.sample_cols, self.group_labels)):
            it = QTableWidgetItem(s)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.sample_table.setItem(i, 0, it)
            self.sample_table.setItem(i, 1, QTableWidgetItem(g))
        self.sample_table.blockSignals(False)
        self._refresh_de_groups()

    def _groups_edited(self, _item):
        self.group_labels = [self.sample_table.item(i, 1).text() if self.sample_table.item(i, 1)
                             else "" for i in range(self.sample_table.rowCount())]
        self._refresh_de_groups()

    def _refresh_de_groups(self):
        uniq = list(dict.fromkeys(self.group_labels))
        for combo, idx in ((self.de_group_a, 0), (self.de_group_b, 1)):
            cur = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(uniq)
            combo.setCurrentText(cur if cur in uniq else (uniq[idx] if len(uniq) > idx else ""))
            combo.blockSignals(False)

    def run_de(self):
        if self.counts_df is None:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Load a count table first.\n\nRows = genes, columns = samples, "
                                    "with one text column holding the gene names.")
            return
        try:
            genes, mat = cd.to_matrix(self.counts_df, self.de_gene_col.currentText(),
                                      self.sample_cols)
            a, b = self.de_group_a.currentText(), self.de_group_b.currentText()
            if a == b or not a or not b:
                raise ValueError("Choose two different groups to compare.")
            de = cs.differential_expression(mat, genes, self.group_labels, a, b,
                                            self.de_norm.currentText(),
                                            self.de_test.currentText(),
                                            self.de_mincount.value())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not run DE:\n{e}")
            return
        self.de = de
        self.de_matrix = mat
        self.de_genes = genes
        self._draw_volcano()
        self._draw_heatmap()
        self._draw_pca()
        self._fill_de_table()
        n = sum(1 for r in de.table(self.de_fc.value(), self.de_q.value()) if r["significant"])
        if self.shell.project:
            self.shell.project.log_analysis(
                "Transcriptomics", f"DE: {b} vs {a}", subject=f"{b} vs {a}",
                params={"normalisation": de.normalisation, "test": de.test,
                        "log2fc_cut": self.de_fc.value(), "q_cut": self.de_q.value()},
                result={"n_genes": len(de.genes), "n_significant": n},
                provenance=("normalisation + per-gene test + Benjamini-Hochberg (scipy/statsmodels); "
                            "NOT DESeq2/edgeR"))
            self.shell.refresh_history()
        self.shell.set_status(f"{n} significant genes of {len(de.genes)} tested ({b} vs {a})")

    def _draw_volcano(self):
        de = self.de
        if not de:
            return
        ax = self.volcano.fresh()
        fc = de.log2fc
        q = de.qvals
        with np.errstate(divide="ignore", invalid="ignore"):
            y = -np.log10(q)
        y[~np.isfinite(y)] = 0
        fcut, qcut = self.de_fc.value(), self.de_q.value()
        up = (fc >= fcut) & (q < qcut)
        dn = (fc <= -fcut) & (q < qcut)
        ns = ~(up | dn)
        ax.scatter(fc[ns], y[ns], s=7, color="#5b7487", alpha=0.6, label=f"ns ({ns.sum()})")
        ax.scatter(fc[up], y[up], s=11, color="#fb7185", label=f"up ({up.sum()})")
        ax.scatter(fc[dn], y[dn], s=11, color="#38bdf8", label=f"down ({dn.sum()})")
        ax.axhline(-np.log10(qcut), color="#8fa8ba", ls="--", lw=0.8)
        ax.axvline(fcut, color="#8fa8ba", ls="--", lw=0.8)
        ax.axvline(-fcut, color="#8fa8ba", ls="--", lw=0.8)
        # label the strongest hits
        order = np.argsort(np.where(np.isfinite(q), q, np.inf))[:8]
        for i in order:
            if (up[i] or dn[i]):
                ax.annotate(de.genes[i], (fc[i], y[i]), fontsize=6,
                            xytext=(3, 3), textcoords="offset points")
        ax.set_xlabel(f"log2 fold change ({de.group_b} / {de.group_a})")
        ax.set_ylabel("-log10 FDR q")
        ax.set_title(f"Volcano — {de.group_b} vs {de.group_a} "
                     f"(n={de.n_b} vs {de.n_a}, {de.test})")
        ax.legend(fontsize=7, loc="upper left")
        ax.grid(alpha=0.25)
        self.volcano.draw_idle()

    def _draw_heatmap(self):
        if self.de is None or getattr(self, "de_matrix", None) is None:
            return
        idx, names = cs.top_variable_genes(self.de_matrix, self.de_genes, self.heat_n.value())
        z = cs.zscore_rows(self.de_matrix[idx])
        ax = self.heatmap.fresh()
        im = ax.imshow(z, aspect="auto", cmap="RdBu_r", vmin=-2.5, vmax=2.5)
        ax.set_yticks(range(len(names)))
        ax.set_yticklabels(names, fontsize=max(4, min(7, 420 // max(1, len(names)))))
        ax.set_xticks(range(len(self.sample_cols)))
        ax.set_xticklabels([f"{s}\n{g}" for s, g in zip(self.sample_cols, self.group_labels)],
                           rotation=90, fontsize=6)
        ax.set_title(f"Top {len(names)} most variable genes (row z-score of log2)")
        cb = self.heatmap.fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
        cb.set_label("z-score")
        self.heatmap.draw_idle()

    def _draw_pca(self):
        if getattr(self, "de_matrix", None) is None:
            return
        try:
            r = cs.pca(self.de_matrix)
        except Exception as e:
            self.pca_plot.placeholder(f"PCA not possible: {e}")
            return
        ax = self.pca_plot.fresh()
        uniq = list(dict.fromkeys(self.group_labels))
        for i, g in enumerate(uniq):
            sel = [k for k, lab in enumerate(self.group_labels) if lab == g]
            ax.scatter(r["scores"][sel, 0], r["scores"][sel, 1], s=70,
                       color=SERIES[i % len(SERIES)], label=g, edgecolors="white", linewidths=0.7)
        for k, s in enumerate(self.sample_cols):
            ax.annotate(s, (r["scores"][k, 0], r["scores"][k, 1]), fontsize=6,
                        xytext=(5, 4), textcoords="offset points")
        ax.set_xlabel(f"PC1 ({r['explained'][0]:.1f}%)")
        ax.set_ylabel(f"PC2 ({r['explained'][1]:.1f}%)" if len(r["explained"]) > 1 else "PC2")
        ax.set_title(f"PCA of samples ({r['n_genes']} genes, log2)")
        ax.legend(fontsize=7)
        ax.grid(alpha=0.25)
        self.pca_plot.draw_idle()

    def _fill_de_table(self):
        rows = self.de.table(self.de_fc.value(), self.de_q.value())
        self.de_table.setRowCount(len(rows))
        from PySide6.QtGui import QColor
        for i, r in enumerate(rows):
            vals = [r["gene"], f"{r['base_mean']:,.1f}", f"{r['mean_a']:,.1f}",
                    f"{r['mean_b']:,.1f}", f"{r['log2fc']:+.3f}",
                    f"{r['p']:.3g}", f"{r['q']:.3g}"]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if r["significant"]:
                    it.setForeground(QColor("#fb7185" if r["log2fc"] > 0 else "#38bdf8"))
                self.de_table.setItem(i, c, it)
        self.de_table.resizeColumnsToContents()
        self.de_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)

    def export_de(self):
        if not self.de:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run differential expression first.")
            return
        path = self.shell.ask_save(f"DE_{safe_name(self.de.group_b)}_vs_"
                                   f"{safe_name(self.de.group_a)}.csv", "CSV (*.csv)")
        if not path:
            return
        rows = [[r["gene"], f"{r['base_mean']:.4f}", f"{r['mean_a']:.4f}", f"{r['mean_b']:.4f}",
                 f"{r['log2fc']:.5f}", f"{r['fold_change']:.5f}", f"{r['p']:.6g}",
                 f"{r['q']:.6g}", r["direction"], "yes" if r["significant"] else "no"]
                for r in self.de.table(self.de_fc.value(), self.de_q.value())]
        text = cd.rows_to_csv(["Gene", "BaseMean", f"Mean_{self.de.group_a}",
                               f"Mean_{self.de.group_b}", "log2FC", "FoldChange", "p",
                               "q_FDR_BH", "Direction", "Significant"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "DE table")

    def _save_de_plot(self):
        plot = {0: self.volcano, 1: self.heatmap, 2: self.pca_plot}.get(
            self.de_tabs.currentIndex())
        if plot is None:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Open a plot tab first.")
            return
        self._save_plot(plot, ["volcano", "heatmap", "pca"][self.de_tabs.currentIndex()])

    def send_to_pathway(self):
        if not self.de:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run differential expression first.")
            return
        genes = [r["gene"] for r in self.de.table(self.de_fc.value(), self.de_q.value())
                 if r["significant"]]
        if not genes:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "No genes pass the current cut-offs.")
            return
        self.shell.send_genes_to_pathway(genes)

    # ========================================================= primer efficiency
    def _eff_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.addWidget(QLabel("<b>Primer amplification efficiency from a dilution series</b>"))
        hint = QLabel("Enter the relative template amount for each standard (e.g. 1, 0.1, 0.01) "
                      "and the Ct you measured. The ΔΔCt method assumes near-100% efficiency, so "
                      "this is worth checking once per primer pair.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        row = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(QLabel("Template amount (one per line or comma separated)"))
        self.eff_dil = QPlainTextEdit("1, 0.1, 0.01, 0.001, 0.0001")
        self.eff_dil.setMaximumHeight(90)
        left.addWidget(self.eff_dil)
        left.addWidget(QLabel("Ct values, in the same order"))
        self.eff_ct = QPlainTextEdit("18.2, 21.6, 24.9, 28.3, 31.5")
        self.eff_ct.setMaximumHeight(90)
        left.addWidget(self.eff_ct)
        b = QPushButton("Calculate efficiency")
        b.setObjectName("primary")
        b.clicked.connect(self.run_efficiency)
        left.addWidget(b)
        self.eff_out = QTextBrowser()
        left.addWidget(self.eff_out, 1)
        row.addLayout(left, 1)
        self.eff_plot = Plot(height=3.2)
        row.addWidget(self.eff_plot, 2)
        lay.addLayout(row, 1)
        bb = QPushButton("Use this efficiency in the ΔΔCt tab")
        bb.clicked.connect(self.use_efficiency)
        lay.addWidget(bb)
        return w

    def run_efficiency(self):
        dil = cd.parse_numbers(self.eff_dil.toPlainText())
        ct = cd.parse_numbers(self.eff_ct.toPlainText())
        n = min(len(dil), len(ct))
        if n < 3:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Enter at least 3 matching dilution and Ct values.")
            return
        try:
            r = cs.qpcr_efficiency(dil[:n], ct[:n])
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        self.eff_result = r
        ax = self.eff_plot.fresh()
        x = np.log10(np.asarray(dil[:n], float))
        ax.scatter(x, ct[:n], color="#22d3ee", s=42, zorder=3, edgecolors="white", linewidths=0.6)
        xs = np.linspace(x.min(), x.max(), 50)
        ax.plot(xs, r["slope"] * xs + r["intercept"], color="#fb7185", lw=1.3)
        ax.set_xlabel("log10(template amount)")
        ax.set_ylabel("Ct")
        ax.set_title(f"Standard curve — efficiency {r['efficiency_percent']:.1f}%, "
                     f"R² = {r['r2']:.4f}")
        ax.grid(alpha=0.3)
        self.eff_plot.draw_idle()
        verdict_col = "#34d399" if "good" in r["verdict"] else "#fbbf24"
        self.eff_out.setHtml(
            _CSS + "<table>"
            f"<tr><td><b>Slope</b></td><td>{r['slope']:.4f}</td></tr>"
            f"<tr><td><b>Intercept</b></td><td>{r['intercept']:.4f}</td></tr>"
            f"<tr><td><b>R²</b></td><td>{r['r2']:.5f}</td></tr>"
            f"<tr><td><b>Amplification factor E</b></td><td>{r['efficiency']:.4f}</td></tr>"
            f"<tr><td><b>Efficiency</b></td><td><b style='color:{verdict_col}'>"
            f"{r['efficiency_percent']:.1f}%</b> — {r['verdict']}</td></tr></table>"
            "<p class=hint>E = 10<sup>(-1/slope)</sup>. A slope of -3.32 is exactly 100%. "
            "R² should be above 0.99. If efficiency is far from 100%, the plain ΔΔCt method "
            "will bias your fold changes — use the measured E (Pfaffl) instead.</p>")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Transcriptomics", "Primer efficiency", params={"n_points": n},
                result={"efficiency_percent": r["efficiency_percent"], "r2": r["r2"]},
                provenance="standard curve, E = 10^(-1/slope)")
            self.shell.refresh_history()

    def use_efficiency(self):
        r = getattr(self, "eff_result", None)
        if not r:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Calculate an efficiency first.")
            return
        e = max(1.5, min(2.5, r["efficiency"]))
        self.q_eff.setValue(e)
        self.tabs.setCurrentIndex(0)
        self.shell.set_status(f"ΔΔCt tab now uses E = {e:.3f}")

    # ---------------------------------------------------------------- shared
    def _save_plot(self, plot, tag):
        path = self.shell.ask_save(f"{tag}.png", "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")


def _row(layout):
    w = QWidget()
    w.setLayout(layout)
    return w


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:4px 0} "
        "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>")

_DE_NOTES = _CSS + """
<h2>What this DE analysis does</h2>
<ol>
<li><b>Filter</b> — drop genes whose total count across all samples is below the minimum.</li>
<li><b>Normalise</b> — median of ratios (the DESeq2 size-factor method), CPM, or none.</li>
<li><b>Transform</b> — log2(normalised count + 1).</li>
<li><b>Test</b> — per gene, between the two groups you chose.</li>
<li><b>Correct</b> — Benjamini-Hochberg FDR across all tested genes, reported as q.</li>
</ol>

<h2>What it is not</h2>
<p>This is <b>not DESeq2 and not edgeR</b>. Those fit a negative binomial model and shrink the
per-gene dispersion estimate towards a fitted trend, which gives noticeably better power when you
have 3–5 replicates per group. A t-test on log counts is more conservative and less accurate at
low counts.</p>
<p><b>For a paper, run DESeq2 or edgeR in R on the same count table.</b> Use this module to look at
your data quickly, to check the PCA for batch effects or swapped samples, and to rank genes before
a pathway analysis.</p>

<h2>Requirements</h2>
<ul>
<li>Raw counts, not TPM or FPKM. The median-of-ratios normalisation assumes integer counts.</li>
<li>At least 2 samples per group; 3 or more is far better.</li>
<li>Rows = genes, columns = samples, plus one text column with gene names.</li>
</ul>

<h2>Reading the output</h2>
<ul>
<li><b>log2FC</b> is group B relative to group A. +1 means twice as high in B.</li>
<li><b>q</b> is the FDR-adjusted p. q &lt; 0.05 means about 5% of the genes called significant are
expected to be false positives.</li>
<li><b>PCA</b> is the first thing to look at: if replicates of the same group do not cluster, fix
that before trusting any gene-level result.</li>
</ul>
"""
