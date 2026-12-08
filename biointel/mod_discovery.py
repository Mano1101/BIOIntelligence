"""MODULE 16 — Discovery Lab: proteomics imports, single-cell and perturbation evidence.

This panel deliberately distinguishes executable external engines from local analysis.
It never reports docking/perturbation predictions as experimentally proven effects.
"""
from __future__ import annotations
import os, shutil
from pathlib import Path
import numpy as np
import pandas as pd
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QTabWidget,
    QFileDialog,QLineEdit,QDoubleSpinBox,QSpinBox,QTextBrowser,QTableWidget,QTableWidgetItem,
    QHeaderView,QComboBox,QMessageBox,QGroupBox,QFormLayout)
from .widgets import JobMixin, moved_notice, explain_error, missing_modules, optional_dependency_message
from .ui_tabs import ScrollTabWidget


def _table(df, widget):
    widget.clear(); widget.setColumnCount(len(df.columns)); widget.setRowCount(min(len(df),5000))
    widget.setHorizontalHeaderLabels([str(c) for c in df.columns])
    for r, row in enumerate(df.head(5000).itertuples(index=False, name=None)):
        for c, v in enumerate(row): widget.setItem(r,c,QTableWidgetItem(str(v)))
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)



def _mzml_job(path):
    """Summarise MS1 scans from an mzML file. Returns a DataFrame."""
    from pyteomics import mzml
    rows=[]
    with mzml.MzML(path) as reader:
        for i,s in enumerate(reader):
            if s.get("ms level")!=1: continue
            ints=np.asarray(s.get("intensity array",[]),dtype=float)
            mz=np.asarray(s.get("m/z array",[]),dtype=float)
            rows.append({"spectrum":i,
                         "scan_time_min":float(s.get("scanList",{}).get("scan",[{}])[0].get("scan start time",0)),
                         "TIC":float(ints.sum()),
                         "base_peak_intensity":float(ints.max()) if len(ints) else 0,
                         "base_peak_mz":float(mz[int(np.argmax(ints))]) if len(ints) else np.nan,
                         "peaks":len(ints)})
    return pd.DataFrame(rows)


def _scanpy_job(path):
    """Scanpy QC + normalisation + HVG + PCA + UMAP. Returns (obs frame, n_obs, n_vars, csv path)."""
    import scanpy as sc
    if path.lower().endswith(".h5ad"):
        ad = sc.read_h5ad(path)
    else:
        ad = sc.read_10x_mtx(str(Path(path).parent), var_names="gene_symbols", cache=False)
    sc.pp.filter_cells(ad,min_genes=200); sc.pp.filter_genes(ad,min_cells=3)
    ad.var["mt"]=ad.var_names.str.upper().str.startswith(("MT-","MT."))
    sc.pp.calculate_qc_metrics(ad,qc_vars=["mt"],percent_top=None,log1p=False,inplace=True)
    sc.pp.normalize_total(ad,target_sum=1e4); sc.pp.log1p(ad)
    sc.pp.highly_variable_genes(ad,n_top_genes=min(2000,ad.n_vars))
    ad=ad[:,ad.var.highly_variable].copy()
    sc.pp.scale(ad,max_value=10); sc.tl.pca(ad); sc.pp.neighbors(ad); sc.tl.umap(ad)
    obs=ad.obs.copy(); obs["UMAP1"]=ad.obsm["X_umap"][:,0]; obs["UMAP2"]=ad.obsm["X_umap"][:,1]
    csv=str(Path(path).with_suffix(".biointel_singlecell_qc_umap.csv"))
    obs.to_csv(csv)
    return obs.reset_index(), int(ad.n_obs), int(ad.n_vars), csv


class DiscoveryPanel(QWidget, JobMixin):
    TITLE = "Discovery Lab"
    def __init__(self, shell):
        super().__init__(); self.shell=shell; self.proteomics_df=None; self.perturb_df=None
        self.single_df=None; self._build()

    def _build(self):
        root=QVBoxLayout(self); root.setContentsMargins(14,12,14,12)
        h=QLabel("Discovery Lab"); h.setObjectName("h1"); root.addWidget(h)
        sub=QLabel("Docking orchestration, proteomics result interpretation, single-cell workflows and evidence-based perturbation design. External engines are clearly identified.")
        sub.setObjectName("hint"); sub.setWordWrap(True); root.addWidget(sub)
        self.tabs=ScrollTabWidget()
        # Docking had its own form here that did nothing unless AutoDock Vina
        # happened to be installed. It is now a page of its own, with a search
        # that runs without Vina and the Vina runner kept alongside it.
        self.tabs.addTab(moved_notice(
            self.shell, "Molecular Docking", "Molecular docking",
            why=("That page docks without needing any external program, and "
                 "carries the Vina runner that used to be here."),
            button_text="Open Molecular Docking"), "Molecular docking")
        self.tabs.addTab(self._proteomics(),"Proteomics / PTMs")
        self.tabs.addTab(self._singlecell(),"Single-cell")
        self.tabs.addTab(self._perturb(),"Virtual cell && reverse design")
        self.tabs.addTab(self._pipelines(),"External pipelines")
        root.addWidget(self.tabs,1)

    def _proteomics(self):
        w=QWidget(); root=QVBoxLayout(w)
        row=QHBoxLayout(); b=QPushButton("Import search result table…"); b.clicked.connect(self.import_proteomics); row.addWidget(b)
        self.btn_mzml=QPushButton("Import mzML (TIC only)…"); self.btn_mzml.clicked.connect(self.import_mzml)
        row.addWidget(self.btn_mzml); row.addStretch(1); root.addLayout(row)
        self.prot_note=QTextBrowser(); self.prot_note.setMaximumHeight(105); self.prot_note.setHtml("<p>Import FragPipe/MSFragger, DIA-NN or MaxQuant protein-group / peptide tables for filtering and comparison. mzML import extracts chromatographic signal summaries only. Peptide identification requires a dedicated search engine and FASTA database.</p>"); root.addWidget(self.prot_note)
        self.prot_table=QTableWidget(); root.addWidget(self.prot_table,1); return w

    def import_proteomics(self):
        p=QFileDialog.getOpenFileName(self,"Open proteomics table","","Tables (*.tsv *.txt *.csv)")[0]
        if not p:return
        try:
            df=pd.read_csv(p,sep="\t" if p.lower().endswith((".tsv",".txt")) else ",")
            self.proteomics_df=df
            # Detect common q-value/FDR columns without silently changing source values.
            qcols=[c for c in df.columns if any(k in str(c).lower() for k in ["q-value","qvalue","global.q","protein.q","pep"])]
            self.prot_note.setPlainText(f"Imported {len(df):,} rows × {len(df.columns)} columns. Candidate confidence columns: {qcols or 'not detected'}. Original table retained; no peptide identification was performed by BIOINTELLIGENCE.")
            _table(df,self.prot_table)
        except Exception as e: QMessageBox.warning(self,"Proteomics",explain_error(e))

    def import_mzml(self):
        p=QFileDialog.getOpenFileName(self,"Open mzML","","mzML (*.mzML *.mzml)")[0]
        if not p:return
        # pyteomics alone is not enough: it imports without psims and then
        # refuses to parse mzML with a PyteomicsError, which reached the user
        # as a raw traceback rather than as something to act on.
        gap = optional_dependency_message("Reading mzML files", "pyteomics", "psims")
        if gap:
            QMessageBox.warning(self, "mzML", gap); return
        self._mzml_path=p
        # Reading an mzML file can take a long time; keep it off the UI thread.
        self.run_job(_mzml_job, (p,), self._mzml_done, "Reading mzML...", (self.btn_mzml,))

    def _mzml_done(self, df):
        self.proteomics_df=df; _table(df,self.prot_table)
        self.prot_note.setPlainText(
            f"Extracted {len(df)} MS1 scan summaries from {Path(self._mzml_path).name}. "
            "This is TIC/base-peak QC only, not peptide/protein identification or quantification.")

    def _singlecell(self):
        w=QWidget(); root=QVBoxLayout(w); row=QHBoxLayout()
        b=QPushButton("Open 10x Matrix / h5ad…"); b.clicked.connect(self.singlecell_load); row.addWidget(b)
        self.btn_sc=QPushButton("Run QC + PCA/UMAP (Scanpy)"); self.btn_sc.setObjectName("primary")
        self.btn_sc.clicked.connect(self.singlecell_run); row.addWidget(self.btn_sc); row.addStretch(1); root.addLayout(row)
        self.sc_note=QTextBrowser(); self.sc_note.setMaximumHeight(120); self.sc_note.setHtml("<p>Optional Scanpy workflow. Accepts .h5ad or a 10x mtx directory containing matrix.mtx, barcodes.tsv and features/genes.tsv. Requires scanpy/anndata. QC and embeddings are exploratory; annotate clusters and validate markers independently.</p>"); root.addWidget(self.sc_note)
        self.sc_table=QTableWidget(); root.addWidget(self.sc_table,1); return w

    def singlecell_load(self):
        p=QFileDialog.getOpenFileName(self,"Open single-cell data","","AnnData (*.h5ad);;10x matrix (matrix.mtx)")[0]
        if not p:return
        self.sc_path=p; self.sc_note.setPlainText(f"Selected: {p}. Click Run QC + PCA/UMAP.")

    def singlecell_run(self):
        p=getattr(self,"sc_path",None)
        if not p: QMessageBox.information(self,"Single-cell","Choose a .h5ad file or matrix.mtx first."); return
        import importlib.util
        if missing_modules("scanpy"):
            QMessageBox.warning(self,"Single-cell",
                "Install optional dependencies in your environment: "
                "conda install -c conda-forge scanpy python-igraph leidenalg"); return
        # PCA/UMAP on a real dataset takes minutes; keep it off the UI thread.
        self.run_job(_scanpy_job, (p,), self._singlecell_done,
                     "Running Scanpy workflow...", (self.btn_sc,))

    def _singlecell_done(self, res):
        obs, n_obs, n_vars, csv = res
        _table(obs, self.sc_table)
        self.sc_note.setPlainText(
            f"Completed exploratory QC + normalisation + HVG + PCA + UMAP. Cells: {n_obs}; "
            f"genes after filtering: {n_vars}. Output CSV saved beside input ({Path(csv).name}). "
            "No clustering or cell-type labels inferred.")
        if self.shell:
            self.shell.saved(csv, "Single-cell QC + UMAP table")

    def _perturb(self):
        w=QWidget(); root=QVBoxLayout(w)
        row=QHBoxLayout(); b=QPushButton("Load perturbation signature CSV…"); b.clicked.connect(self.load_perturb); row.addWidget(b); row.addStretch(1); root.addLayout(row)
        form=QGroupBox("Evidence-based perturbation query"); f=QFormLayout(form)
        self.target=QLineEdit("TP53"); f.addRow("Desired response gene",self.target)
        self.direction=QComboBox(); self.direction.addItems(["Increase","Decrease"]); f.addRow("Desired direction",self.direction)
        self.perturb_result=QTextBrowser(); self.perturb_result.setMinimumHeight(180)
        b=QPushButton("Rank observed interventions"); b.setObjectName("primary"); b.clicked.connect(self.rank_perturb); f.addRow(b)
        root.addWidget(form); root.addWidget(self.perturb_result,1)
        self.perturb_note=QLabel("CSV schema: perturbation, response_gene, log2fc. Optional columns: p_value, q_value, cell_model, timepoint. This uses uploaded measured perturbation signatures only; it does not simulate an entire cell.")
        self.perturb_note.setWordWrap(True); self.perturb_note.setObjectName("hint"); root.addWidget(self.perturb_note)
        return w

    def load_perturb(self):
        p=QFileDialog.getOpenFileName(self,"Load perturbation signatures","","CSV (*.csv)")[0]
        if not p:return
        try:
            df=pd.read_csv(p); required={"perturbation","response_gene","log2fc"}
            if not required.issubset({str(c).lower() for c in df.columns}): raise ValueError("Required columns: perturbation, response_gene, log2fc")
            df.columns=[str(c).lower() for c in df.columns]; df["log2fc"]=pd.to_numeric(df["log2fc"],errors="coerce"); df=df.dropna(subset=["log2fc"])
            self.perturb_df=df; self.perturb_note.setText(f"Loaded {len(df)} measured signature rows from {Path(p).name}. Rankings will be based only on this dataset.")
        except Exception as e: QMessageBox.warning(self,"Perturbation data",explain_error(e))

    def rank_perturb(self):
        if self.perturb_df is None: QMessageBox.information(self,"Perturbation","Load a measured perturbation signature CSV first."); return
        df=self.perturb_df; gene=self.target.text().strip().upper(); d=df[df.response_gene.astype(str).str.upper()==gene].copy()
        if d.empty:self.perturb_result.setPlainText(f"No measured perturbation signatures for {gene}. No prediction made.");return
        want=1 if self.direction.currentText()=="Increase" else -1
        d["direction_match"]=(np.sign(d.log2fc)==want)
        if "q_value" in d: d["evidence_weight"]=-np.log10(pd.to_numeric(d.q_value,errors="coerce").clip(lower=1e-300))
        elif "p_value" in d: d["evidence_weight"]=-np.log10(pd.to_numeric(d.p_value,errors="coerce").clip(lower=1e-300))
        else:d["evidence_weight"]=1.0
        d=d.groupby("perturbation",as_index=False).agg(mean_log2fc=("log2fc","mean"),n_observations=("log2fc","size"),direction_match=("direction_match","mean"),evidence_weight=("evidence_weight","mean"))
        d["rank_score"]=d.direction_match*d.evidence_weight*np.log1p(d.n_observations)
        d=d.sort_values("rank_score",ascending=False)
        self.perturb_result.setPlainText("Observed interventions associated with desired response (not causal proof):\n\n"+d.to_string(index=False)+"\n\nInterpretation: rankings summarise uploaded measured signatures. Check cell model, dose, timepoint, replicate count and FDR before selecting an experiment. No whole-cell prediction is made.")

    def _pipelines(self):
        w=QWidget(); root=QVBoxLayout(w)
        self.tools_table=QTableWidget(0,3); self.tools_table.setHorizontalHeaderLabels(["Tool","Purpose","Detected executable"]); self.tools_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); root.addWidget(self.tools_table)
        tools=[("bwa","Short-read alignment"),("samtools","BAM/CRAM processing"),("gatk","Variant calling"),("STAR","RNA-seq alignment"),("salmon","Transcript quantification"),("nextflow","Workflow orchestration"),("snakemake","Workflow orchestration"),("msconvert","Vendor raw to mzML"),("FragPipe","Proteomics search workflow"),("vina","Molecular docking")]
        self.tools_table.setRowCount(len(tools))
        for i,(name,purpose) in enumerate(tools):
            found=shutil.which(name) or shutil.which(name+".exe") or "Not found"
            for j,val in enumerate((name,purpose,found)):self.tools_table.setItem(i,j,QTableWidgetItem(val))
        note=QTextBrowser(); note.setMaximumHeight(150); note.setHtml("<p>These tools are external research engines, not reimplemented by BIOINTELLIGENCE. Install them separately, check their licenses and versions, and validate the pipeline with reference datasets before research use. This page currently detects availability; it does not launch a full WGS/RNA-seq/proteomics workflow.</p>")
        root.addWidget(note); return w

    def _pick(self, edit, filt):
        p=QFileDialog.getOpenFileName(self,"Select file","",filt)[0]
        if p:edit.setText(p)
