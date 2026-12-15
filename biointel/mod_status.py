"""Honest build status for every section of the BIOINTELLIGENCE specification.

The spec (section 24) requires the platform never to present something it has not
done as done. This page is how that requirement is met: every section is listed
with what actually works, and where something is missing it says what is needed.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QHBoxLayout, QHeaderView, QLabel, QTableWidget,
    QPushButton, QTableWidgetItem, QVBoxLayout, QWidget,
)
from PySide6.QtGui import QColor

DONE = "Working"
PARTIAL = "Partly working"
PLANNED = "Not built yet"
BLOCKED = "Not feasible here"

COLOURS = {DONE: "#34d399", PARTIAL: "#fbbf24", PLANNED: "#8fa8ba", BLOCKED: "#fb7185"}

# (section, title, status, what is actually there / what is missing and why)
SECTIONS = [
    ("1", "Project vision", DONE,
     "The DNA → RNA → protein → structure → pathway chain is navigable for the parts that are "
     "built. Modules hand data to each other (sequence → structure, DE → pathways)."),

    ("2", "Competitor survey", PARTIAL,
     "Done informally and used to pick engines: Biopython for sequence work, RDKit for chemistry, "
     "STRING for networks, GTEx and HPA for expression, ESMFold and AlphaFold DB for structure. "
     "The formal capability matrix for all 50+ named applications has not been written."),

    ("3 / M01", "Genome analysis: sequence", DONE,
     "Sequence Analysis module. Composition, GC and AT skew, sliding-window GC, ORFs on both "
     "strands with 45 codon tables, six-frame translation, restriction mapping from Biopython's "
     "REBASE-derived set, primer checks with nearest-neighbour Tm."),

    ("3 / M01", "Sequence search, alignment and phylogeny", PARTIAL,
     "Alignment & Phylogeny module. BLAST against NCBI's databases (blastn, blastp) with an "
     "e-value cutoff and a hit table; a centre-star multiple alignment with per-column "
     "conservation that runs offline; and a neighbour-joining tree from uncorrected "
     "p-distances, output as Newick. The tree is exploratory and labelled as such in the "
     "module: no substitution model, no rate heterogeneity, no bootstrap support, no outgroup "
     "rooting — the displayed root is arbitrary. For a published tree use RAxML, IQ-TREE or "
     "MEGA; use this to look at a handful of sequences quickly. BLAST needs the internet and "
     "NCBI's own queue, so it can be slow at busy times."),

    ("3 / M01", "Genome analysis: variant calling from an aligned BAM", PARTIAL,
     "Genome Variants module. Pileup calling of SNVs and simple indels from one sorted, indexed "
     "BAM against its reference, with depth, allele-fraction, base-quality and mapping-quality "
     "filters, and a VCF with a proper header. A fixed-window read-depth copy-number screen is "
     "on the second tab. BAM is read through pysam where it is installed and through "
     "BIOINTELLIGENCE's own pure-Python BGZF/BAM reader where it is not, so the module runs on "
     "Windows; the tests assert both readers produce the same VCF. The honest limits: the "
     "pileup runs at about 12,000 reads a second whichever reader is used — the two are "
     "within 5% of each other on a 200,000-read benchmark — so a region or a panel is "
     "comfortable and a 30x genome is not, and read alignment is out of scope. Assembly and WGS/WES pipelines need BWA, GATK and multi-gigabyte references; use "
     "nf-core or Galaxy for those. The copy-number tab is a screen, not a caller: no GC or "
     "mappability correction, no ploidy or purity model, no segmentation."),

    ("3 / M01", "Variant effect annotation", DONE,
     "Variants & Domains module. Ensembl VEP for rsIDs and HGVS across 6 species, every "
     "affected transcript with its consequence and impact rating, SIFT and PolyPhen scores for "
     "missense changes, and population frequencies where Ensembl has them. Clinical "
     "pathogenicity classification is deliberately not attempted: that needs ACMG criteria, "
     "ClinVar and segregation data, and the module says so rather than letting SIFT look like "
     "a diagnosis."),

    ("3 / M02", "Transcriptomics: qPCR", DONE,
     "Transcriptomics module. Livak ΔΔCt and Pfaffl E^-ΔΔCt, statistics run on ΔCt values, "
     "95% confidence intervals, automatic test selection, post-hoc pairwise with FDR, and primer "
     "efficiency from a dilution series. Validated against hand-computed values."),

    ("3 / M02", "Transcriptomics: RNA-seq differential expression", DONE,
     "Two engines side by side. The built-in one does median-of-ratios or CPM normalisation, "
     "per-gene testing, Benjamini-Hochberg FDR, volcano plot, heatmap of most-variable genes "
     "and sample PCA. The PyDESeq2 tab runs the real negative-binomial model with dispersion "
     "shrinkage and Cook's-distance refitting, so low-replicate designs are no longer handled "
     "by the conservative approximation alone. Each result records which engine produced it. "
     "Normalised values are refused: PyDESeq2 needs raw counts, and the module says so rather "
     "than running on the wrong input."),

    ("3 / M02", "Transcriptomics: alignment, single-cell, spatial", BLOCKED,
     "STAR and Salmon need external binaries and large genome indexes. Single-cell work needs "
     "Scanpy and datasets that do not fit a desktop installer comfortably. Use nf-core and Scanpy "
     "directly."),

    ("3 / M03", "Protein sequence analysis", DONE,
     "Sequence Analysis module: MW, theoretical pI, net charge at pH 7, instability index, "
     "aliphatic index, GRAVY, aromaticity, extinction coefficients, secondary-structure fractions, "
     "Kyte-Doolittle hydropathy, charge-vs-pH curve. From Biopython ProtParam, so the numbers "
     "match the standard ExPASy calculations."),

    ("3 / M03", "Protein domains, motifs and topology", PARTIAL,
     "Domains and families now come from the InterPro API, drawn as a scaled domain map "
     "covering Pfam, PROSITE, SMART, PANTHER and CDD. The Kyte-Doolittle membrane screen is in "
     "Sequence Analysis and is labelled a hint, not a prediction. Still missing: SignalP for "
     "signal peptides and DeepTMHMM for real topology, both of which need their own trained "
     "models."),

    ("3 / M03", "Protein expression: ELISA, Bradford, BCA, Western", DONE,
     "Lab Assays module. 4PL, linear, quadratic and semi-log standard curves with R², blank "
     "subtraction, dilution factors, extrapolation warnings, and Western densitometry normalised "
     "to a loading control with statistics. Curve fitting validated by recovering known "
     "parameters from simulated data."),

    ("3 / M04", "Structural biology: prediction and visualisation", DONE,
     "Structure module. ESMFold prediction, AlphaFold DB retrieval with PAE, PDB and mmCIF "
     "loading, 3D viewer with seven styles and six colour schemes, pLDDT analysis, automatic "
     "low-confidence region detection, PAE heatmap."),

    ("3 / M04", "Structural alignment, pockets, accessibility, interfaces", DONE,
     "Structure Lab module. Kabsch superposition with sequence, residue-number or ordinal "
     "matching, per-residue deviation and an all-against-all RMSD matrix; LIGSITE-style "
     "geometric pocket detection with lining residues and buriedness; Shrake-Rupley solvent "
     "accessibility with P-SEA secondary structure; CA contact maps; chain-chain interface "
     "residues; and mutation context (burial, secondary structure, neighbours within 5 A). "
     "Side-chain repacking and ddG prediction are not included, and the module points to FoldX "
     "or Rosetta for those."),

    ("3 / M05", "Proteomics and PTMs", PARTIAL,
     "Discovery Lab imports FragPipe, DIA-NN and MaxQuant-style result tables for review and can "
     "summarise MS1 TIC/base-peak QC from mzML with pyteomics. Raw-spectrum peptide/protein "
     "identification, PTM localisation and quantitative search remain delegated to validated "
     "external engines; BIOINTELLIGENCE does not claim to reproduce those search engines."),

    ("4", "Molecular docking", PARTIAL,
     "Discovery Lab runs a separately installed AutoDock Vina executable with prepared receptor "
     "and ligand PDBQT files, a user-defined search box and pose settings. Receptor/ligand "
     "preparation, automated pocket setup, interaction fingerprints and benchmark validation "
     "remain incomplete. Docking scores are estimates, not proof of binding or activity."),

    ("5", "Molecular dynamics", PARTIAL,
     "Dynamics module, on OpenMM. Working: PDBFixer preparation (non-standard residues "
     "replaced, missing atoms added, hydrogens at a chosen pH), energy minimisation with four "
     "force fields, Langevin dynamics in implicit solvent, and RMSD, RMSF, radius of gyration, "
     "energy and temperature traces. Measured here: minimisation of a 1,100-atom protein takes "
     "1-2 minutes and dynamics runs at about 0.7 ps per minute. Minimisation is genuinely "
     "useful and short relaxation runs work; nanosecond sampling needs a GPU and is out of "
     "reach. No explicit water, no ligand parameters, no free-energy calculations. Note: OpenMM and PDBFixer are conda-only packages and are not bundled in the installed .exe, so this module is available when you run from source after 'conda install -c conda-forge openmm pdbfixer'; elsewhere it shows a notice instead of failing."),

    ("6", "Sequence engineering and molecular design", PARTIAL,
     "The Sequence module covers mutation introduction, codon work and sequence comparison. "
     "Point mutations are applied only after the reference residue you name is found at that "
     "position, so an off-by-one is refused instead of being written into an order form. The "
     "CRISPR guides tab enumerates SpCas9 NGG sites with GC filtering and heuristic flags — "
     "that is a list of sites to screen, not a ranking: there is no genome-wide off-target "
     "search and no activity score, and the tab says so. siRNA design and antibody engineering "
     "are not built; they need genome indexes or specialised scoring models."),

    ("7", "Cell stimulation and receptor modulation designer", PARTIAL,
     "Cell Stimulation module. A curated reference of 15 cell models (genotype, receptors, "
     "uses and the specific trap of each) and 18 stimuli (target, pathway, working "
     "concentration and timing, readouts, controls, practical notes), plus a treatment-plan "
     "builder producing the dose series, time points, control arms, suggested readouts, well "
     "and plate counts, and the design warnings that actually matter. Predicting the response "
     "is absent on purpose: that is section 8's unsolved problem, and inventing numbers would "
     "be worse than leaving it out."),

    ("8", "Virtual cell laboratory", BLOCKED,
     "Predicting the transcriptome after an arbitrary perturbation is an open research problem. "
     "GEARS and scGPT exist but need a GPU, large Perturb-seq training data, and they generalise "
     "poorly to unseen perturbations. The specification itself says not to claim the platform "
     "simulates a real cell accurately. The honest position is that this cannot be delivered as "
     "a working feature — entering the Arc Virtual Cell Challenge is the right way to approach "
     "this problem."),

    ("9", "Cell signalling and pathway analysis", DONE,
     "Pathways module. STRING protein interaction networks with confidence filtering and added "
     "interactors, network layout with hub and cluster detection, and functional enrichment "
     "across GO, KEGG, Reactome, WikiPathways and more with FDR control."),

    ("9", "Dynamic pathway visualisation and cross-talk", PARTIAL,
     "Static networks and clustering work. Animated activation states and curated pathway maps "
     "(the KEGG map images) are not implemented."),

    ("10", "Multi-omics integration", DONE,
     "Multi-omics module. Layers are joined on shared sample names, z-scored per feature and "
     "scaled per layer so a 20,000-gene layer cannot drown a 50-metabolite one. Joint PCA with "
     "loadings labelled by layer, all-pairs cross-omics correlation with FDR, same-name "
     "feature correlation (the gene-versus-protein comparison), hierarchical sample clustering "
     "checked against your group labels, and a group-difference screen across all layers. Not "
     "MOFA or DIABLO: the module says so and points to them for a published integration."),

    ("11", "Advanced mechanism discovery", PARTIAL,
     "The network side exists: give the Pathways module a gene list and it finds the interactions "
     "and enriched processes. Automated causal inference and ranked hypothesis generation as "
     "specified are a research project, not a feature. Causal claims from observational omics "
     "data are unreliable, and a tool that produced them confidently would mislead."),

    ("21", "Experiment AI: design, method discovery and protocol building", PARTIAL,
     "Experiment AI module. A curated library of 12 established methods, each tied to the "
     "paper it comes from and each citation checked against the publication record before it "
     "was written down. Given a partial objective and the reagents on the bench it ranks the "
     "methods that fit, shows every contribution to each score, names the reagents that are "
     "missing with their role, offers only substitutions that are recorded with their "
     "evidence and the change they cause, assembles a protocol, and refuses outright on a "
     "known-dangerous combination rather than warning about it. Three things it deliberately "
     "does not do. It does not understand language: objectives are matched against a fixed "
     "vocabulary and anything outside it returns nothing rather than a guess. It does not "
     "search the literature: the references are the curated ones, and the Literature module "
     "does live PubMed. It does not invent conditions: volumes, speeds and times are not "
     "stated because they belong to the cited paper, and any step not from that source is "
     "labelled as general practice. Scores are heuristic convenience, never probabilities of "
     "success. 12 methods is a small library against the 17 categories the specification "
     "lists, which is the honest limit of a hand-curated approach: adding a method means "
     "reading and citing a paper, not generating one."),

    ("12", "Dynamic biological simulation (ODE, Boolean, SBML)", DONE,
     "Simulation module. ODE models in a plain-text reaction format integrated with LSODA, "
     "BDF, Radau or RK45; dose-response scans and local parameter sensitivity; Boolean "
     "networks with synchronous or asynchronous updating and attractor detection; SBML import "
     "through libsbml (rules and events unsupported, and the importer reports what it "
     "skipped); 7 worked presets. Rate laws run in a restricted namespace with no builtins. "
     "Validated against analytic solutions: exponential decay, mass conservation and the "
     "gene-expression steady state all match to within 1e-5."),

    ("13", "Reverse molecular design", BLOCKED,
     "Going from a desired biological outcome to a candidate molecule is the central unsolved "
     "problem of drug discovery. Generative chemistry models exist and produce molecules, but "
     "their outputs need synthesis and testing. Presenting such output as a designed therapeutic "
     "would be dishonest."),

    ("14", "Drug discovery: properties and triage", PARTIAL,
     "Chemistry module. RDKit descriptors, Lipinski, Veber, Ghose and Rule-of-3, QED, structural "
     "alerts, Tanimoto similarity, 2D drawing and 3D conformer export. Missing: virtual screening "
     "(needs docking), and trained ADMET and toxicity models — the absorption lines shown are "
     "descriptor cut-offs from the literature and say so."),

    ("15", "Microscopy image analysis", PARTIAL,
     "Imaging module. Six global thresholding methods plus local adaptive, background removal, "
     "watershed splitting of touching objects, per-object shape and intensity in real units, "
     "second-channel quantification per object, and colocalisation (Pearson, Spearman, Manders "
     "M1/M2, overlap) with a block-shuffle significance control. Validated: counts 40 of 40 "
     "synthetic nuclei exactly across three random seeds. Missing: deep-learning segmentation "
     "(Cellpose and StarDist need PyTorch), z-stacks, time series and tracking."),

    ("16", "Flow cytometry", PARTIAL,
     "Flow Cytometry module. FCS loading through FlowKit, five display transforms (linear, "
     "log10, asinh, logicle, hyperlog), spillover compensation, rectangle, threshold and "
     "polygon gates with parent-child hierarchies and per-gate scaling, Otsu and valley "
     "auto-thresholds, density, contour, dot and histogram plots, population statistics with "
     "MFI and robust CV, and batch application of one gating strategy across samples. Missing: "
     "drawing gates with the mouse, automated clustering (FlowSOM, UMAP), and computing a "
     "spillover matrix from single-stain controls."),

    ("17", "Experimental design intelligence", DONE,
     "Experimental Design module. Power analysis and sample size for t-tests and one-way ANOVA, "
     "effect size from pilot means or percent change and CV, power curves, attrition allowance, "
     "a ready-written methods sentence for an ethics application, assumption checking "
     "(Shapiro-Wilk, Levene) with automatic test selection, and a design checklist."),

    ("18", "AI research assistant", PARTIAL,
     "The honest half is built. The Literature module searches PubMed and keeps the hits — "
     "title, journal, year, PMID — with the project, so every citation it shows is one that "
     "exists. The interpreting half is still refused: a language model cannot be bundled into a "
     "desktop installer, and the specification demands an assistant that never fabricates "
     "citations or findings, which no current model can guarantee. If you supply your own API "
     "key the module will call out for a summary; with no key, or an unrecognised model name, "
     "it refuses rather than guessing."),

    ("19", "Unified molecular workflow", PARTIAL,
     "The implemented modules connect: sequence → structure, DE results → pathway enrichment, "
     "primer efficiency → ΔΔCt. Every module can be entered directly. The full 13-step workflow "
     "needs the missing modules."),

    ("20", "Visualisation engine", DONE,
     "Every module exports publication-quality plots at 300 dpi in PNG, PDF or SVG. Volcano plots, "
     "heatmaps, PCA, networks, dose-response curves, bar charts with individual points, 3D "
     "structures, PAE heatmaps and radar profiles are all implemented. Missing: genome browser "
     "and MD trajectory views."),

    ("21", "Scientific database integration", PARTIAL,
     "Connected and working: UniProt, NCBI E-utilities, AlphaFold DB, ESM Atlas, GTEx, Human "
     "Protein Atlas, STRING (which brings GO, KEGG and Reactome enrichment). Not connected: "
     "Ensembl, PDB, ChEMBL, PubChem, DrugBank, Open Targets, GEO, PRIDE, DepMap. Every lookup "
     "records the database and retrieval date, as the spec requires."),

    ("22", "Technical architecture", DONE,
     "Python with PySide6, Biopython, NumPy, SciPy, pandas, statsmodels, RDKit, NetworkX, "
     "Matplotlib. SQLite project storage, background threads so long queries never freeze the "
     "window, modular panels that can be added without touching the core. Not included: R "
     "integration, PyTorch, Snakemake/Nextflow, PostgreSQL, cloud execution."),

    ("23", "Project management and data handling", DONE,
     "One .bioproj SQLite file per project with a results folder. Stores sequences, every analysis "
     "with its parameters and provenance, and every exported file. Original inputs are never "
     "modified. The full history exports to CSV."),

    ("24", "Scientific validation and reliability", DONE,
     "This page is part of meeting that requirement. No fabricated data anywhere. Predictions are "
     "labelled as predictions. Every database result carries its source and retrieval date. Where "
     "a method approximates a published one, the module says so on its own notes tab. The "
     "statistics engine was validated against hand-computed values and known textbook results "
     "before release."),

    ("25", "Development roadmap", DONE,
     "Being followed. Phases 1 to 3 are substantially complete, phase 7 partly (experimental "
     "design), and the rest is ordered by what can be built and tested honestly."),

    ("26", "UI/UX design", DONE,
     "Dashboard, left navigation, central workspace, contextual panels, dark and light themes, "
     "progress indicators, background jobs, tooltips, and error messages written in plain "
     "language. Each module follows input → parameters → analysis → visualisation → export."),

    ("27", "Final development instructions", DONE,
     "Followed: modular code, real scientific algorithms, no non-functional buttons, no fabricated "
     "demo results presented as analysis, asynchronous long tasks, and every engine independently "
     "testable. Each module documents its inputs, method, and known limits on its own notes tab."),

    ("28", "Molecular docking orchestration", PARTIAL,
     "Discovery Lab can execute a user-installed AutoDock Vina binary with prepared receptor and "
     "ligand PDBQT files, a user-defined search box, exhaustiveness and pose count. It does not "
     "prepare PDBQT files, detect pockets automatically for docking, or validate binding. Meeko / "
     "RDKit preparation and interaction fingerprinting remain future work. Scores are estimates."),

    ("29", "Proteomics and PTM data interpretation", PARTIAL,
     "Discovery Lab imports FragPipe / DIA-NN / MaxQuant-style result tables for inspection and "
     "can extract MS1 TIC and base-peak QC summaries from mzML when pyteomics is installed. It "
     "does not perform peptide-spectrum matching, protein inference, PTM localisation or "
     "quantification from raw spectra. Use a validated search engine such as FragPipe, DIA-NN "
     "or MaxQuant and import its output."),

    ("30", "Single-cell transcriptomics", PARTIAL,
     "Optional Scanpy workflow accepts AnnData h5ad or 10x mtx input and performs basic cell/gene "
     "filtering, mitochondrial QC, normalisation, highly-variable gene selection, PCA and UMAP. "
     "Clustering, doublet detection, batch correction, cell annotation, trajectory and spatial "
     "transcriptomics are not yet implemented in this panel. Scanpy is optional."),

    ("31", "Virtual cell and reverse molecular design", PARTIAL,
     "Discovery Lab ranks observed perturbations from a user-supplied measured signature table "
     "against a desired gene-expression direction. This is evidence retrieval/ranking, not a "
     "whole-cell simulation or de novo molecular design. It does not infer causal effects from "
     "correlation or guarantee an intervention outcome."),

    ("32", "External workflow orchestration", PARTIAL,
     "Discovery Lab detects common external executables including BWA, samtools, GATK, STAR, "
     "Salmon, Nextflow, Snakemake, msconvert, FragPipe and Vina. It does not yet configure or "
     "execute complete validated WGS/WES, RNA-seq or proteomics workflows. Tool versions, "
     "reference genomes, licences and pipeline parameters must be managed separately."),
]

NEXT_STEPS = [
    ("Docking preparation and interaction analysis",
     "Add validated receptor/ligand PDBQT preparation (Meeko), pocket-to-box handoff, "
     "pose interaction fingerprints and benchmark redocking against known complexes."),
    ("Proteomics search integration",
     "Integrate and validate external FragPipe / DIA-NN / MaxQuant workflows and add "
     "protein/peptide/PTM FDR-aware result parsers; do not replace their search engines."),
    ("Single-cell analysis",
     "Add doublet detection, batch correction, clustering, marker testing, cell annotation "
     "and trajectory workflows using Scanpy with reference datasets."),
    ("Perturbation and reverse design",
     "Connect measured Perturb-seq / CRISPR perturbation references and causal network models; "
     "report evidence, uncertainty and out-of-distribution limits."),
    ("Genome and transcriptome pipelines",
     "Build reproducible Nextflow / Snakemake wrappers for validated BWA/GATK and STAR/Salmon "
     "workflows with reference genome and software version tracking."),
]

class StatusPanel(QWidget):
    TITLE = "Build Status"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Build Status — every section of the specification")
        h.setObjectName("h1")
        lay.addWidget(h)
        counts = {k: sum(1 for s in SECTIONS if s[2] == k) for k in COLOURS}
        sub = QLabel(
            f"{counts[DONE]} working · {counts[PARTIAL]} partly working · "
            f"{counts[PLANNED]} not built yet · {counts[BLOCKED]} not feasible here. "
            "Section 24 of the specification requires that nothing unfinished is presented as "
            "finished. This page is how that is kept honest — click a row to read the detail.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Show"))
        self.filter = QComboBox()
        self.filter.addItems(["Everything", DONE, PARTIAL, PLANNED, BLOCKED])
        self.filter.currentIndexChanged.connect(self._fill)
        bar.addWidget(self.filter)
        legend = QLabel(" ".join(
            f"<span style='color:{c}'>■ {k}</span>" for k, c in COLOURS.items()))
        bar.addWidget(legend)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Section", "Feature", "Status", "What is actually there"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.cellClicked.connect(self._show_detail)
        lay.addWidget(self.table, 3)

        self.detail = QLabel("Click a row for the full explanation.")
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.RichText)
        # Styled by the theme, not hard-coded: this used to paint a dark-theme
        # panel inside the light window, so the text in it was unreadable.
        self.detail.setObjectName("statusDetail")
        self.detail.setMinimumHeight(110)
        lay.addWidget(self.detail, 1)

        nxt = QLabel("<b>Suggested next modules, in order:</b> " + " &nbsp;·&nbsp; ".join(
            f"{t}" for t, _ in NEXT_STEPS))
        nxt.setWordWrap(True)
        nxt.setObjectName("hint")
        lay.addWidget(nxt)

        self.interface = QLabel("")
        self.interface.setWordWrap(True)
        self.interface.setTextFormat(Qt.RichText)
        self.interface.setObjectName("hint")
        lay.addWidget(self.interface)
        # Not here: refresh_interface builds every page to find out what
        # each page's .ui file did, and this panel is itself one of those
        # pages. Done when the page is shown instead, by which time this
        # one exists.
        self.interface.setText("<b>Editable interface</b> \u2014 checking\u2026")
        # Checking every page means building every page, which takes several
        # seconds and froze this page the first time it was opened. So the
        # report covers the pages already opened, and this button does the
        # full check when someone actually wants it.
        check_row = QHBoxLayout()
        self.check_all = QPushButton("Check every page's interface file")
        self.check_all.setToolTip(
            "Builds every page so the report covers all of them. "
            "Takes a few seconds the first time.")
        self.check_all.clicked.connect(self._check_every_page)
        check_row.addWidget(self.check_all)
        check_row.addStretch(1)
        lay.addLayout(check_row)
        self._fill()

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_interface_checked", False):
            self._interface_checked = True
            self.refresh_interface()

    def _check_every_page(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.refresh_interface(every_page=True)
        finally:
            QApplication.restoreOverrideCursor()

    def refresh_interface(self, every_page=False):
        """Say what the editable theme and interface files did to this launch.

        An edit that changed nothing should say so. Without this the user
        edits a file, restarts, sees no difference and has no way to tell
        whether the file was read, whether the name matched anything, or
        whether the application simply ignored it.
        """
        try:
            from . import core_theme_files, ui_blueprint
            theme = core_theme_files.status()
            interface = ui_blueprint.status()
        except Exception as error:
            self.interface.setText(
                f"<b>Interface files:</b> could not be checked ({error}).")
            return
        from_file = [name for name, entry in theme["sheets"].items()
                     if entry["present"]]
        # A page's file is applied when the page is built, so without
        # every_page this covers the pages opened so far, and says so.
        gather = getattr(self.shell, "interface_report_all", None)
        if every_page and callable(gather):
            reports = list(gather())
        else:
            reports = list(getattr(self.shell, "interface_reports", []) or [])
        applied = [r for r in reports if r.get("applied")]
        changes = sum(r.get("changes", 0) for r in applied)
        unmatched = sum(len(r.get("unmatched_names", [])) for r in applied)
        problems = [r for r in reports if r.get("problem")]
        parts = [
            "<b>Editable interface</b> — stylesheets read from file: "
            + (", ".join(sorted(from_file)) if from_file
               else "none, the built-in ones are in use")
            + f" (in {theme['directory']}).",
            f" Page files found: {interface['file_count']}"
            + (f", applied to {len(applied)} page(s) making {changes} changes"
               if applied else "")
            + ("" if every_page else
               " (pages opened so far; the button below checks every page)")
            + (f"; {unmatched} name(s) in those files matched nothing on the "
               "page and were skipped" if unmatched else "")
            + ".",
        ]
        if problems:
            parts.append(" Not applied: " + "; ".join(
                f"{r['page']} ({r['problem']})" for r in problems[:4]) + ".")
        parts.append(" Run <code>python tools/export_ui.py</code> to write the "
                     "pages out again, or delete a file to go back to the "
                     "shipped layout. Changes show after a restart.")
        self.interface.setText("".join(parts))

    def _rows(self):
        f = self.filter.currentText()
        return [s for s in SECTIONS if f == "Everything" or s[2] == f]

    def _fill(self):
        rows = self._rows()
        self.table.setRowCount(len(rows))
        for i, (sec, title, status, detail) in enumerate(rows):
            short = detail if len(detail) <= 150 else detail[:150].rsplit(" ", 1)[0] + "…"
            for c, v in enumerate([sec, title, status, short]):
                it = QTableWidgetItem(v)
                if c == 2:
                    it.setForeground(QColor(COLOURS[status]))
                self.table.setItem(i, c, it)
        self.table.resizeRowsToContents()
        for i in range(self.table.rowCount()):
            self.table.setRowHeight(i, min(self.table.rowHeight(i), 46))

    def _show_detail(self, row, _col):
        rows = self._rows()
        if 0 <= row < len(rows):
            sec, title, status, detail = rows[row]
            self.detail.setText(
                f"<b style='font-size:14px'>Section {sec} — {title}</b><br>"
                f"<b style='color:{COLOURS[status]}'>{status}</b><br><br>{detail}")
