"""Home page: the module catalogue, with a detail panel for the selected module.

The cards carry a small picture drawn from the kind of data each module works
with, so the catalogue shows what a page produces rather than an icon.
"""
from __future__ import annotations

import os
import shutil

from PySide6.QtCore import Qt, Signal
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QMenu, QMessageBox,
                               QPushButton, QScrollArea, QSizePolicy, QTabWidget,
                               QTableWidget, QVBoxLayout, QWidget)

from .widgets import nav_icon, resource_path
from .ui_tabs import ScrollTabWidget
from .ui_flow import FlowLayout


# Picture slots -------------------------------------------------------------
# Each module card shows assets/thumbs/<slot>.<ext>. Drop your own photograph or
# render in with one of these names and it is used instead of the drawing that
# ships with the app; delete it and the drawing comes back. Any aspect ratio
# works - the picture is centre-cropped to the card shape.
PICTURE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
CARD_W, CARD_H = 150, 104
DETAIL_W, DETAIL_H = 296, 190


def thumbs_dir() -> str:
    """Where the drawings that ship with the app live."""
    return os.path.dirname(resource_path("assets", "thumbs", "x.png"))


def custom_dir() -> str:
    """Where your own pictures go. Anything here wins over the shipped drawing."""
    return os.path.join(thumbs_dir(), "custom")


def picture_path(slot: str) -> str:
    """Your own picture for this slot if there is one, else the shipped drawing."""
    for ext in PICTURE_EXTS:
        cand = os.path.join(custom_dir(), slot + ext)
        if os.path.isfile(cand):
            return cand
    return os.path.join(thumbs_dir(), slot + ".png")


def custom_picture(slot: str):
    """The user's own picture for this slot, or None."""
    for ext in PICTURE_EXTS:
        cand = os.path.join(custom_dir(), slot + ext)
        if os.path.isfile(cand):
            return cand
    return None


def load_picture(slot: str, w: int, h: int) -> QPixmap:
    """Centre-cropped, smoothly scaled picture for a slot. Empty pixmap if missing."""
    pm = QPixmap(picture_path(slot))
    if pm.isNull():
        return pm
    scaled = pm.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x = max(0, (scaled.width() - w) // 2)
    y = max(0, (scaled.height() - h) // 2)
    return scaled.copy(x, y, w, h)


# name, page attribute on shell module, thumbnail, one-line blurb, methods
MODULES = [
    ("Molecular Analysis", [
        ("Sequence Analysis", "PAGE_SEQUENCE", "sequence",
         "DNA, RNA and protein sequences: composition, reading frames, cloning sites "
         "and protein properties. Everything here runs offline.",
         ["GC content, skew and sliding-window plots",
          "ORF finding on both strands, 45 codon tables",
          "Six-frame translation",
          "Restriction mapping from the REBASE enzyme set",
          "Protein MW, pI, GRAVY, instability, hydropathy",
          "Primer length, GC, nearest-neighbour Tm, 3' clamp"]),
        ("Alignment & Phylogeny", "PAGE_ALIGNMENT", "sequence",
         "Search a sequence against NCBI, align a small set of your own sequences, and "
         "infer an exploratory neighbour-joining tree. BLAST needs the internet; the rest "
         "runs offline.",
         ["BLAST search (blastn, blastp) against NCBI databases",
          "Centre-star multiple alignment with per-column conservation",
          "Neighbour-joining tree from uncorrected p-distances",
          "Newick output, unrooted and stated as such"]),
        ("Variants & Domains", "PAGE_VARIANTS", "variants",
         "What a DNA variant does to the protein, and where the protein's domains are. "
         "Needs internet.",
         ["Ensembl VEP consequence and impact",
          "SIFT and PolyPhen scores per transcript",
          "gnomAD allele frequencies where reported",
          "InterPro domain architecture drawn to scale",
          "Hands a position to Structure Lab"]),
        ("Genome Variants", "PAGE_GENOME", "variants",
         "Call SNVs and simple indels from a sorted BAM against its reference, write a "
         "VCF, and screen read depth for copy-number candidates. Runs offline on every "
         "platform: BAM is read directly, so pysam is optional.",
         ["Pileup variant calling with depth, base- and mapping-quality filters",
          "VCF output with a proper header",
          "Fixed-window read-depth copy-number screening",
          "Candidate segments reported as regions to check, not findings"]),
        ("Chemistry", "PAGE_CHEMISTRY", "chemistry",
         "Small-molecule descriptors and drug-likeness from RDKit. Offline.",
         ["Formula, MW, exact mass, logP, TPSA, QED",
          "Lipinski, Veber, Ghose and Rule-of-3",
          "Structural alerts and absorption heuristics",
          "Tanimoto similarity against a compound list",
          "2D drawing and 3D conformer export"]),
    ]),
    ("Structure & Dynamics", [
        ("Protein Structure", "PAGE_STRUCTURE", "structure",
         "Predict a structure, fetch a ready-made model, or open your own file, then "
         "read its per-residue confidence.",
         ["ESMFold prediction from sequence",
          "AlphaFold DB retrieval with PAE",
          "Any PDB or mmCIF file",
          "3D viewer: 7 styles, 6 colour schemes",
          "pLDDT plot and low-confidence region list"]),
        ("Structure Lab", "PAGE_STRUCTTOOLS", "structlab",
         "Compare structures, find pockets, measure what is exposed and look at the "
         "environment of a residue you plan to mutate. Offline.",
         ["Superposition with per-residue RMSD",
          "LIGSITE-style pocket detection with lining residues",
          "Shrake-Rupley SASA and relative accessibility",
          "Secondary structure from geometry (P-SEA)",
          "Contacts and interfaces between chains"]),
        ("Molecular Dynamics", "PAGE_DYNAMICS", "dynamics",
         "Clean a structure, minimise its energy and run short dynamics with OpenMM. "
         "Needs OpenMM and PDBFixer from conda.",
         ["PDBFixer preparation, hydrogens at a chosen pH",
          "Four force fields, implicit solvent",
          "Energy minimisation (1–3 minutes for a small protein)",
          "Langevin dynamics with RMSD, RMSF and Rg",
          "Honest speed estimate before you start"]),
    ]),
    ("Omics Analysis", [
        ("Transcriptomics", "PAGE_TRANSCRIPTOMICS", "transcriptomics",
         "Your own qPCR and RNA-seq numbers, analysed with the statistics stated on "
         "the page. Offline.",
         ["qPCR ΔΔCt (Livak) and Pfaffl, stats run on ΔCt",
          "Primer efficiency from a dilution series",
          "RNA-seq differential expression with BH FDR",
          "Volcano plot, heatmap and sample PCA",
          "Significant genes hand off to Pathways"]),
        ("Lab Assays", "PAGE_ASSAYS", "assays",
         "Standard curves and densitometry for everyday bench work. Offline.",
         ["4PL (ELISA), linear, quadratic and semi-log fits",
          "Unknown interpolation with mean, SD and CV",
          "Blank subtraction and dilution factors",
          "Explicit extrapolation warnings",
          "Western densitometry normalised to loading"]),
        ("Flow Cytometry", "PAGE_FLOW", "flow",
         "Read FCS files, compensate, gate and count populations. Offline.",
         ["Real FCS files through FlowKit",
          "asinh, logicle, log and linear transforms",
          "Rectangle, polygon and threshold gates with a hierarchy",
          "Spillover compensation from a matrix",
          "Counts, % of parent, % of total, median and rCV"]),
    ]),
    ("Imaging & Experimental", [
        ("Microscopy & Imaging", "PAGE_IMAGING", "imaging",
         "Segment and count cells, measure their shape and intensity, and test "
         "colocalisation. Offline.",
         ["Otsu, Li, triangle, manual and local thresholds",
          "Watershed splitting of touching objects",
          "Area, perimeter, circularity, Feret, intensity in µm",
          "Pearson and Manders M1/M2 with Costes thresholds",
          "Per-object table exports to CSV"]),
        ("Multi-omics", "PAGE_OMICS", "omics",
         "Join two or more layers measured on the same samples. Offline.",
         ["Align layers on shared samples",
          "Joint PCA with per-layer scaling",
          "Cross-layer and matched-feature correlation",
          "Sample clustering",
          "Biomarker candidate ranking with FDR"]),
        ("Gene Expression", "PAGE_EXPRESSION", "expression",
         "Where is a gene expressed? Public reference data, with the source and date "
         "recorded. Needs internet.",
         ["GTEx median expression across ~54 tissues",
          "Human Protein Atlas specificity class",
          "Cell lines, blood cells and single-cell types",
          "Subcellular location and disease involvement",
          "Provenance logged with every lookup"]),
    ]),
    ("Simulation & Discovery", [
        ("Pathway Analysis", "PAGE_PATHWAYS", "pathways",
         "Protein interaction networks and functional enrichment. Needs internet.",
         ["STRING networks with confidence filtering",
          "Hub ranking and modularity clustering",
          "GO, KEGG, Reactome and WikiPathways enrichment",
          "FDR control across all categories",
          "Click a term to see which of your genes are in it"]),
        ("Dynamic Simulation", "PAGE_SIMULATION", "simulation",
         "Kinetic and logical models of a small network. Offline.",
         ["ODE models solved with LSODA",
          "Expressions parsed with a restricted AST, never bare eval",
          "Dose-response and parameter sensitivity sweeps",
          "Boolean networks with attractor detection",
          "SBML import through libSBML"]),
        ("Cell Stimulation", "PAGE_CELLSTIM", "cellstim",
         "Reference cell models and stimuli, turned into a treatment plan. Offline.",
         ["15 cell models with genotypes and cautions",
          "18 stimuli with working concentrations and timing",
          "The controls each stimulus needs",
          "12 pathway readout sets",
          "Treatment plan and plate layout"]),
    ]),
    ("Discovery & Design", [
        ("Discovery Lab", "PAGE_DISCOVERY", "discovery",
         "External engines, run honestly: docking, proteomics results, single-cell "
         "workflows and evidence ranking. Mixed; some parts are optional.",
         ["AutoDock Vina runner for prepared PDBQT files",
          "FragPipe / DIA-NN / MaxQuant table import",
          "mzML MS1 TIC and base-peak QC (pyteomics)",
          "Scanpy QC, normalisation, PCA and UMAP",
          "Ranking of measured perturbation signatures"]),
        ("Literature", "PAGE_LITERATURE", "discovery",
         "Search PubMed for a topic and keep what you find with the project. Needs the "
         "internet; an assistant summary needs an API key you supply.",
         ["PubMed search with title, journal, year and PMID",
          "Results saved into the project history",
          "Optional assistant summary, refused rather than guessed without a key"]),
        ("Experimental Design", "PAGE_DESIGN", "design",
         "How many animals or wells, and which test. Offline.",
         ["Sample size and power for t-tests and one-way ANOVA",
          "Effect size from Cohen's d, pilot data or % change",
          "Power curves and attrition allowance",
          "Shapiro-Wilk and Levene with automatic test selection",
          "A methods sentence for an ethics application"]),
    ]),
]

N_MODULES = sum(len(items) for _, items in MODULES)

GROUP_ICON = {
    "Molecular Analysis": "analysis",
    "Structure & Dynamics": "structure",
    "Omics Analysis": "omics",
    "Imaging & Experimental": "experimental",
    "Simulation & Discovery": "simulation",
    "Discovery & Design": "discovery",
}


class ModuleCard(QFrame):
    """One clickable module tile: picture on top, name underneath."""

    clicked = Signal(object)
    opened = Signal(object)
    picture_changed = Signal()

    def __init__(self, entry):
        super().__init__()
        self.entry = entry
        self.setObjectName("card")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedWidth(CARD_W + 16)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(7)
        self.pic = QLabel()
        self.pic.setFixedSize(CARD_W, CARD_H)
        self.pic.setAlignment(Qt.AlignCenter)
        self.pic.setObjectName("cardPic")
        lay.addWidget(self.pic, 0, Qt.AlignHCenter)
        name = QLabel(entry[0])
        name.setWordWrap(True)
        name.setAlignment(Qt.AlignCenter)
        name.setObjectName("cardTitle")
        name.setMinimumHeight(30)
        lay.addWidget(name)
        self.reload_picture()
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.setToolTip("Click for details · double-click to open · "
                        "right-click to use your own picture")

    def reload_picture(self):
        pm = load_picture(self.entry[2], CARD_W, CARD_H)
        if not pm.isNull():
            self.pic.setPixmap(pm)

    # -- replacing the picture --------------------------------------------
    def _menu(self, pos):
        menu = QMenu(self)
        menu.addAction("Use my own picture\u2026", self.choose_picture)
        if self._user_file():
            menu.addAction("Remove my picture (back to the drawing)", self.reset_picture)
        menu.addAction(f"Open the pictures folder  ({self.entry[2]}\u2026)",
                       self.open_folder)
        menu.exec(self.mapToGlobal(pos))

    def _user_file(self):
        return custom_picture(self.entry[2])

    def choose_picture(self):
        src, _ = QFileDialog.getOpenFileName(
            self, f"Picture for {self.entry[0]}", "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not src:
            return
        ext = os.path.splitext(src)[1].lower()
        if ext not in PICTURE_EXTS:
            ext = ".png"
        try:
            os.makedirs(custom_dir(), exist_ok=True)
            for e in PICTURE_EXTS:                  # one picture per slot
                old = os.path.join(custom_dir(), self.entry[2] + e)
                if os.path.isfile(old):
                    os.remove(old)
            shutil.copy2(src, os.path.join(custom_dir(), self.entry[2] + ext))
        except OSError as e:
            QMessageBox.warning(self, "Picture",
                                f"Could not copy the picture in:\n{e}\n\n"
                                f"You can also put it in this folder yourself, named "
                                f"{self.entry[2]}{ext}:\n{custom_dir()}")
            return
        self.reload_picture()
        self.picture_changed.emit()

    def reset_picture(self):
        for e in PICTURE_EXTS:
            f = os.path.join(custom_dir(), self.entry[2] + e)
            if os.path.isfile(f):
                try:
                    os.remove(f)
                except OSError:
                    pass
        self.reload_picture()
        self.picture_changed.emit()

    def open_folder(self):
        os.makedirs(custom_dir(), exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(custom_dir()))

    # -- selection ---------------------------------------------------------
    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.clicked.emit(self.entry)
        super().mousePressEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        self.opened.emit(self.entry)
        super().mouseDoubleClickEvent(ev)

    def set_selected(self, on: bool):
        self.setProperty("sel", "1" if on else "0")
        self.style().unpolish(self)
        self.style().polish(self)


class HomePage(QWidget):
    """The welcome page: module catalogue, detail panel and project history."""

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.cards = []
        self.current = None
        self._build()

    # ---------------------------------------------------------------- build
    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(20, 16, 16, 18)
        lay.setSpacing(14)

        lay.addLayout(self._hero())
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        for i, (group, items) in enumerate(MODULES):
            grid.addWidget(self._group(group, items), i // 2, i % 2)
        lay.addLayout(grid)
        lay.addWidget(self._project_block())
        lay.addStretch(1)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        outer.addWidget(self._detail_panel())

        self.select(MODULES[0][1][0])

    def _hero(self):
        row = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(2)
        t = QLabel("Welcome to <b>BIOINTELLIGENCE</b>")
        t.setObjectName("hero")
        t.setWordWrap(True)
        left.addWidget(t)
        s = QLabel("A unified platform for molecular, cellular and experimental research.")
        s.setObjectName("hint")
        s.setWordWrap(True)
        left.addWidget(s)
        row.addLayout(left, 1)

        chip = QFrame()
        chip.setObjectName("chip")
        cl = QHBoxLayout(chip)
        cl.setContentsMargins(20, 11, 20, 11)
        cl.setSpacing(14)
        flask = QLabel()
        flask.setPixmap(nav_icon("experimental", "#2b6c97", 30).pixmap(30, 30))
        cl.addWidget(flask)
        n = QLabel(f"<span style='font-size:19pt;font-weight:700'>{N_MODULES}</span>"
                   "<br><span style='font-size:8pt'>Research modules</span>")
        cl.addWidget(n)
        line = QFrame(); line.setFrameShape(QFrame.VLine); line.setObjectName("sep")
        cl.addWidget(line)
        atom = QLabel()
        atom.setPixmap(nav_icon("atom", "#2b6c97", 26).pixmap(26, 26))
        cl.addWidget(atom)
        motto = QLabel("Explore  \u00b7  Analyse  \u00b7  Discover")
        motto.setWordWrap(True)
        cl.addWidget(motto)
        row.addWidget(chip, 0, Qt.AlignRight)
        return row

    def _group(self, title, items):
        box = QFrame()
        box.setObjectName("group")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(8)
        h = QLabel(title)
        h.setObjectName("groupTitle")
        lay.addWidget(h)
        # The cards wrap onto a second line when the window is narrow, so a
        # group never runs off the right edge on a laptop screen.
        row = QHBoxLayout()
        row.setSpacing(10)
        cards = FlowLayout(h_spacing=10, v_spacing=10)
        cards.setObjectName("qt_cardFlow")    # invisible to the .ui file keys
        row.addLayout(cards)
        for entry in items:
            card = ModuleCard(entry)
            card.clicked.connect(self.select)
            card.opened.connect(self.open_entry)
            card.picture_changed.connect(lambda: self.select(self.current))
            self.cards.append(card)
            cards.addWidget(card)
        lay.addLayout(row)
        return box

    def _detail_panel(self):
        panel = QFrame()
        panel.setObjectName("detail")
        panel.setFixedWidth(330)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        strip = QFrame()
        strip.setObjectName("detailStrip")
        sl = QHBoxLayout(strip)
        sl.setContentsMargins(12, 10, 12, 10)
        sl.setSpacing(10)
        self.d_icon = QLabel()
        sl.addWidget(self.d_icon)
        self.d_title = QLabel()
        self.d_title.setObjectName("detailTitle")
        self.d_title.setWordWrap(True)
        sl.addWidget(self.d_title, 1)
        info = QPushButton()
        info.setObjectName("infoBtn")
        info.setIcon(nav_icon("help", "#ffffff", 16))
        info.setFixedSize(26, 26)
        info.setToolTip("Open Build Status to see exactly what this module does and does not do")
        info.clicked.connect(self._open_status)
        sl.addWidget(info)
        lay.addWidget(strip)

        self.d_blurb = QLabel()
        self.d_blurb.setWordWrap(True)
        self.d_blurb.setObjectName("hint")
        lay.addWidget(self.d_blurb)

        m = QLabel("What it does")
        m.setObjectName("detailSection")
        lay.addWidget(m)
        self.d_methods = QLabel()
        self.d_methods.setWordWrap(True)
        self.d_methods.setTextFormat(Qt.RichText)
        lay.addWidget(self.d_methods)

        e = QLabel("Typical output")
        e.setObjectName("detailSection")
        lay.addWidget(e)
        self.d_pic = QLabel()
        self.d_pic.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.d_pic)
        note = QLabel("Illustration of the kind of figure this module draws — "
                      "your own data will look different.")
        note.setWordWrap(True)
        note.setObjectName("hint")
        lay.addWidget(note)

        lay.addStretch(1)
        self.d_open = QPushButton("Open module")
        self.d_open.setObjectName("primary")
        self.d_open.setMinimumHeight(38)
        self.d_open.clicked.connect(lambda: self.open_entry(self.current))
        lay.addWidget(self.d_open)
        return panel

    def _project_block(self):
        box = QFrame()
        box.setObjectName("group")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(8)

        head = QHBoxLayout()
        t = QLabel("This project")
        t.setObjectName("groupTitle")
        head.addWidget(t)
        head.addStretch(1)
        self.status_label = QLabel()
        self.status_label.setObjectName("hint")
        head.addWidget(self.status_label)
        btn = QPushButton("What is built and what is not  \u2192")
        btn.clicked.connect(self._open_status)
        head.addWidget(btn)
        lay.addLayout(head)

        self.proj_counts = QLabel("No project open")
        self.proj_counts.setWordWrap(True)
        lay.addWidget(self.proj_counts)

        self.tabs = ScrollTabWidget()
        self.seq_table = QTableWidget(0, 5)
        self.seq_table.setHorizontalHeaderLabels(["Name", "Type", "Length", "Source", "Added"])
        self.seq_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.seq_table.cellDoubleClicked.connect(self._open_sequence)
        self.hist_table = QTableWidget(0, 5)
        self.hist_table.setHorizontalHeaderLabels(
            ["When", "Module", "What", "Subject", "Provenance"])
        self.hist_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.file_table = QTableWidget(0, 3)
        self.file_table.setHorizontalHeaderLabels(["File", "Kind", "Created"])
        self.file_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for w, label in ((self.seq_table, "Sequences"), (self.hist_table, "Analyses"),
                         (self.file_table, "Files")):
            w.setEditTriggers(QAbstractItemView.NoEditTriggers)
            w.setSelectionBehavior(QAbstractItemView.SelectRows)
            w.verticalHeader().hide()
            w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            w.setMinimumHeight(160)
            self.tabs.addTab(w, label)
        lay.addWidget(self.tabs)
        hint = QLabel("Double-click a saved sequence to load it into Sequence Analysis.")
        hint.setObjectName("hint")
        lay.addWidget(hint)
        return box

    def focus_project(self, tab: int = 0):
        """Scroll to the project block and show one of its tabs."""
        self.tabs.setCurrentIndex(tab)
        area = self.findChild(QScrollArea)
        if area:
            area.ensureWidgetVisible(self.tabs, 0, 60)

    def _open_status(self):
        from . import shell as shell_mod
        if self.shell:
            self.shell.go(shell_mod.PAGE_STATUS)

    def _open_sequence(self, row, col):
        if self.shell:
            self.shell._open_saved_sequence(row, col)

    # ------------------------------------------------------------- behaviour
    def select(self, entry):
        self.current = entry
        name, page, thumb, blurb, methods = entry
        self.d_title.setText(name)
        self.d_icon.setPixmap(nav_icon(GROUP_ICON.get(self._group_of(entry), "analysis"),
                                       "#ffffff", 22).pixmap(22, 22))
        self.d_blurb.setText(blurb)
        self.d_methods.setText(
            "".join("<table cellpadding='0' cellspacing='0'><tr>"
                    "<td valign='top'><span style='color:#16a34a;font-weight:bold'>"
                    "&#10003;</span></td>"
                    f"<td>&nbsp;{m}</td></tr></table>"
                    for m in methods))
        pm = load_picture(thumb, DETAIL_W, DETAIL_H)
        if not pm.isNull():
            self.d_pic.setPixmap(pm)
        self.d_open.setText(f"Open {name}")
        for c in self.cards:
            c.set_selected(c.entry is entry)

    def _group_of(self, entry):
        for group, items in MODULES:
            if entry in items:
                return group
        return ""

    def open_entry(self, entry):
        if not entry or not self.shell:
            return
        from . import shell as shell_mod
        self.shell.go(getattr(shell_mod, entry[1]))
