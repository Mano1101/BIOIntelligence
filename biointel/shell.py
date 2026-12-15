"""BIOINTELLIGENCE — application shell: dashboard, navigation, project manager."""
from __future__ import annotations

import os
import sys
import traceback
import webbrowser

from PySide6.QtCore import QPointF, QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (QAction, QColor, QFont, QIcon, QKeySequence,
                           QLinearGradient, QPainter, QPixmap, QRadialGradient)
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QMainWindow, QMenu, QMessageBox, QProgressBar,
    QPushButton, QScrollArea,
    QStackedWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from . import project as proj

# The page classes are NOT imported here.
#
# Importing this module used to import all thirty of them, and with them
# RDKit, scikit-image and the rest -- about five seconds before the first
# window could appear, for pages a session may never open. Each is imported
# by the factory that builds it, in _page_class below, so a page costs its
# import only when someone opens it.
#
# HomePage is the exception: the Home page is built with the window, and
# its tables are read straight off it.
_PAGE_CLASSES = {
    "AlignmentPanel": "mod_alignment",
    "AssayPanel": "mod_assays",
    "CellStimPanel": "mod_cellstim",
    "FlowPanel": "mod_flow",
    "GenomePanel": "mod_genome",
    "ImagingPanel": "mod_imaging",
    "LiteraturePanel": "mod_literature",
    "MdPanel": "mod_md",
    "OmicsPanel": "mod_omics",
    "SimulationPanel": "mod_simulation",
    "StructToolsPanel": "mod_structtools",
    "VariantPanel": "mod_variants",
    "ChemPanel": "mod_chem",
    "ProteinPanel": "mod_protein",
    "DesignPanel": "mod_design",
    "DiscoveryPanel": "mod_discovery",
    "ExperimentPanel": "mod_experiment",
    "ResearchHubPanel": "mod_research_hub",
    "BiOmniPanel": "mod_biomni",
    "PackagesPanel": "mod_packages",
    "CellViewerPanel": "mod_cell_viewer",
    "MolBioPanel": "mod_molbio",
    "DockingPanel": "mod_docking",
    "ExpressionPanel": "mod_expression",
    "PathwayPanel": "mod_pathway",
    "SequencePanel": "mod_sequence",
    "StatusPanel": "mod_status",
    "StructurePanel": "mod_structure",
    "TranscriptomicsPanel": "mod_transcriptomics",
    "ProteomicsPanel": "mod_proteomics",
    "WorkflowPanel": "mod_workflow",
}


def _page_class(name):
    """The class for one page, imported now rather than at start-up."""
    from importlib import import_module
    module = import_module(f".{_PAGE_CLASSES[name]}", __package__)
    return getattr(module, name)

from .mod_home import HomePage
from . import ui_chrome
from .widgets import apply_theme, nav_icon, resource_path, safe_name
from .ui_polish import polish_module, make_module_scroll_area, settle_after_interface

# (label, is_header). Headers are shown but cannot be selected.
# Sidebar: a category per row, with its modules underneath. Collapsed it reads
# as the short list people navigate by; expanded every page is one click away.
NAV_TREE = [
    ("Home", "home", ["Home"]),
    ("Analysis", "analysis", ["Sequence Analysis", "Alignment & Phylogeny",
                              "Variants & Domains", "Genome Variants", "Chemistry",
                              "Protein Analysis", "Molecular Biology"]),
    ("Structure", "structure", ["Structure", "Structure Lab", "Dynamics"]),
    ("Omics", "omics", ["Transcriptomics", "Proteomics", "Lab Assays", "Flow Cytometry"]),
    ("Experimental", "experimental", ["Imaging", "Multi-omics", "Expression"]),
    ("Simulation", "simulation", ["Pathways", "Simulation", "Cell Stimulation"]),
    ("AI", "ai", ["BiOmni AI"]),
    ("Discovery", "discovery", ["Molecular Docking", "Discovery Lab", "Literature",
                                "Experimental Design", "Research Hub", "Cell Viewer"]),
    ("Projects", "projects", ["Workflows"]),
    ("Data", "data", ["Packages"]),
    ("Help", "help", ["Build Status", "Help"]),
]

# Page order. Index here is the index in the QStackedWidget.
NAV_ITEMS = [
    "Overview", "Modules", "Home",
    "Sequence Analysis", "Alignment & Phylogeny", "Variants & Domains",
    "Genome Variants", "Chemistry", "Protein Analysis",
    "Structure", "Structure Lab", "Dynamics",
    "Transcriptomics", "Proteomics", "Lab Assays", "Flow Cytometry",
    "Imaging", "Multi-omics", "Expression",
    "Pathways", "Simulation", "Cell Stimulation",
    "Discovery Lab", "Literature", "Experimental Design",
    "Build Status", "Help", "Experiment AI", "Research Hub", "Cell Viewer",
    "Molecular Biology", "Molecular Docking", "BiOmni AI", "Packages",
    "Workflows",
]
PAGE_INDEX = {name: i for i, name in enumerate(NAV_ITEMS)}

# Kept so existing code and tests can keep speaking in groups.
NAV_LAYOUT = ([(label, True) for label, _, _ in NAV_TREE]
              + [(name, False) for name in NAV_ITEMS])

(PAGE_OVERVIEW, PAGE_GROUP, PAGE_DASHBOARD, PAGE_SEQUENCE, PAGE_ALIGNMENT, PAGE_VARIANTS, PAGE_GENOME,
 PAGE_CHEMISTRY, PAGE_PROTEIN, PAGE_STRUCTURE, PAGE_STRUCTTOOLS, PAGE_DYNAMICS,
 PAGE_TRANSCRIPTOMICS, PAGE_PROTEOMICS, PAGE_ASSAYS, PAGE_FLOW, PAGE_IMAGING,
 PAGE_OMICS, PAGE_EXPRESSION, PAGE_PATHWAYS, PAGE_SIMULATION, PAGE_CELLSTIM,
 PAGE_DISCOVERY, PAGE_LITERATURE, PAGE_DESIGN, PAGE_STATUS,
 PAGE_HELP, PAGE_EXPERIMENT, PAGE_RESEARCH_HUB,
 PAGE_CELL_VIEWER, PAGE_MOLBIO, PAGE_DOCKING,
 PAGE_BIOMNI, PAGE_PACKAGES, PAGE_WORKFLOWS) = range(len(NAV_ITEMS))


# ---------------------------------------------------------------------------
# Overview catalogue: which modules belong to which group, and how each one is
# drawn. "image" names an embedded photograph in ui_chrome; where there is none
# the tile falls back to the named line icon, so a group can hold any number of
# modules without needing new artwork.
# ---------------------------------------------------------------------------
MODULE_GROUPS = [
    {"key": "molecular", "title": "Molecular Analysis", "icon": "dna",
     "blurb": "Read sequences, search and align them, call variants and work on "
              "small molecules.",
     "modules": [
         {"page": "Sequence Analysis", "tile_label": "Sequence\nAnalysis",
          "image": "seq", "icon": "dna",
          "summary": "Composition, ORFs, translation, restriction mapping, primer "
                     "design, CRISPR guide sites, point mutations and RNA secondary "
                     "structure."},
         {"page": "Alignment & Phylogeny", "tile_label": "Alignment &\nPhylogeny",
          "image": "", "icon": "network",
          "summary": "BLAST against NCBI, offline multiple alignment with per-column "
                     "conservation, and an exploratory neighbour-joining tree."},
         {"page": "Variants & Domains", "tile_label": "Variants &\nDomains",
          "image": "var", "icon": "dna_diag",
          "summary": "Ensembl VEP consequences, SIFT and PolyPhen scores, population "
                     "frequencies and domain context."},
         {"page": "Genome Variants", "tile_label": "Genome\nVariants",
          "image": "", "icon": "db",
          "summary": "Call SNVs and indels from a sorted BAM, write a VCF, and screen "
                     "read depth for copy-number candidates. Runs on Windows."},
         {"page": "Molecular Biology", "tile_label": "Molecular\nBiology",
          "image": "", "icon": "dna",
          "summary": "The bench work: primer design with nearest-neighbour Tm, "
                     "PCR and qPCR including where the Ct will land, digital PCR, "
                     "automated gel sizing from a photograph, restriction cloning, "
                     "Gibson and Golden Gate assembly, CDS and variant checking, "
                     "and an exhaustive CRISPR off-target scan."},
         {"page": "Molecular Docking", "tile_label": "Molecular\nDocking",
          "image": "", "icon": "atom",
          "summary": "Dock a ligand into a pocket with a search that runs on this "
                     "computer, then put the pose under pressure: push it to see "
                     "whether it returns, and sample it at a temperature to see how "
                     "far it moves. AutoDock Vina is offered for anyone who has it."},
         {"page": "Cell Viewer", "tile_label": "Cell\nViewer",
          "image": "", "icon": "cell",
          "summary": "Click any compartment of an interactive cell: what it does, the markers "
                     "that label it, what lives in it, and the techniques that show it. Drawn "
                     "offline in the window."},
         {"page": "Research Hub", "tile_label": "Research\nHub",
          "image": "", "icon": "network",
          "summary": "Unified entry point for universal search, evidence graph, antibody sequence "
                     "analysis, virtual-cell workflows, 3D cell scenes, experiment planning and "
                     "technique intelligence."},
         {"page": "Chemistry", "tile_label": "Chemistry",
          "image": "chem", "icon": "atom",
          "summary": "Descriptors, InChIKeys, Lipinski, Veber and Ghose filters, QED "
                     "and similarity searching."},
     ]},
    {"key": "structure", "title": "Structure & Dynamics", "icon": "layers",
     "blurb": "Look at folds, measure interfaces and run short simulations.",
     "modules": [
         {"page": "Protein Analysis", "tile_label": "Protein\nAnalysis",
          "image": "prot", "icon": "layers",
          "summary": "Molecular weight, pI, GRAVY, hydropathy, motif scans, UniProt "
                     "features and InterProScan signature searching."},
         {"page": "Structure", "tile_label": "Structure\nViewer",
          "image": "slab", "icon": "atom",
          "summary": "Fetch and display structures in 3D, with chains, ligands and "
                     "secondary structure."},
         {"page": "Structure Lab", "tile_label": "Structure\nLab",
          "image": "", "icon": "layers",
          "summary": "Superposition, SASA, pockets, interfaces, ligand contacts with "
                     "protein-side burial, and HADDOCK restraint templates."},
         {"page": "Dynamics", "tile_label": "Dynamics",
          "image": "dyn", "icon": "atom",
          "summary": "Short molecular dynamics through OpenMM, with energies and "
                     "trajectory measurements. Needs a conda install."},
     ]},
    {"key": "omics", "title": "Omics Analysis", "icon": "db",
     "blurb": "Counts, abundances and the pathways they point at.",
     "modules": [
         {"page": "Transcriptomics", "tile_label": "Transcriptomics",
          "image": "trans", "icon": "db",
          "summary": "qPCR by Livak and Pfaffl, and RNA-seq differential expression "
                     "both built-in and through PyDESeq2."},
         {"page": "Proteomics", "tile_label": "Proteomics",
          "image": "", "icon": "chip",
          "summary": "Protein-group quantification, differential abundance, PTM site "
                     "tables and mzML acquisition QC."},
         {"page": "Multi-omics", "tile_label": "Multi-omics",
          "image": "multi", "icon": "layers",
          "summary": "Correlate layers, propagate directions through a signed network "
                     "and simulate perturbations."},
         {"page": "Expression", "tile_label": "Expression",
          "image": "expr", "icon": "bars",
          "summary": "Expression across tissues and conditions, normalised and plotted."},
         {"page": "Pathways", "tile_label": "Pathways",
          "image": "path", "icon": "network",
          "summary": "Over-representation against Reactome, evidence networks and "
                     "mechanism assessment."},
     ]},
    {"key": "experimental", "title": "Imaging & Experimental", "icon": "microscope",
     "blurb": "Bench data: plate readers, cytometers and microscopes.",
     "modules": [
         {"page": "Lab Assays", "tile_label": "Lab\nAssays",
          "image": "", "icon": "flask",
          "summary": "Standard curves, Bradford and BCA, four-parameter logistic "
                     "dose-response, enzyme kinetics and blot densitometry."},
         {"page": "Flow Cytometry", "tile_label": "Cytometry",
          "image": "cyto", "icon": "chip",
          "summary": "FCS files, compensation, gating and population statistics."},
         {"page": "Imaging", "tile_label": "Cell\nImaging",
          "image": "img", "icon": "microscope",
          "summary": "Segmentation with touching-object splitting, colocalisation, "
                     "3D stacks, histology and neuron morphology."},
     ]},
    {"key": "discovery", "title": "Simulation & Discovery", "icon": "atom",
     "blurb": "Models, screens and the literature behind them.",
     "modules": [
         {"page": "Experiment AI", "tile_label": "Experiment\nAI",
          "image": "", "icon": "flask",
          "summary": "Turns a partial idea and the reagents on your bench into a "
                     "comparison of established methods, each tied to the paper "
                     "it comes from, with the missing reagents named and a "
                     "protocol assembled from the one you pick."},
         {"page": "Simulation", "tile_label": "Simulations",
          "image": "sim", "icon": "atom",
          "summary": "ODE and Boolean models, SBML import, dose-response scans, "
                     "sensitivity and parameter fitting against time courses."},
         {"page": "Cell Stimulation", "tile_label": "Cell\nModels",
          "image": "cell", "icon": "flask",
          "summary": "Cell-line and stimulus reference, and a treatment-plan builder "
                     "with controls, timings and plate counts."},
         {"page": "Discovery Lab", "tile_label": "Discovery\nLab",
          "image": "", "icon": "network",
          "summary": "Docking runs, mechanism reconstruction and perturbation "
                     "validation."},
         {"page": "Literature", "tile_label": "Literature",
          "image": "", "icon": "info",
          "summary": "PubMed search kept with the project, so every citation shown "
                     "is one that exists."},
         {"page": "BiOmni AI", "tile_label": "BiOmni\nAI",
          "image": "", "icon": "atom",
          "summary": "Ask your own Biomni agent on your Phylo account and log "
                     "the answer beside your other analyses. Needs your own "
                     "API key; the answer is the agent's and is not checked "
                     "here."},
         {"page": "Experimental Design", "tile_label": "Experimental\nDesign",
          "image": "", "icon": "gear",
          "summary": "Power and sample size, effect sizes, assumption checks and a "
                     "methods sentence for an ethics application."},
     ]},
]

# Pages that belong to no group, reached from the compact row in the sidebar.
UTILITY_PAGES = [
    ("page:Home", "folder", "Workspace"),
    ("page:Build Status", "bars", "Build Status"),
    ("page:Help", "info", "Help"),
    # Housekeeping rather than a scientific module: the Overview should not
    # present a downloader as something to analyse data with.
    ("page:Packages", "folder", "Packages"),
    # Runs other modules' analyses in order and records them; it is how
    # work is repeated and shared, not an analysis of its own.
    ("page:Workflows", "network", "Workflows"),
]

GROUP_BY_KEY = {g["key"]: g for g in MODULE_GROUPS}
MODULE_BY_KEY = {f"page:{m['page']}": m for g in MODULE_GROUPS for m in g["modules"]}


APP_NAME = "BIOINTELLIGENCE"
from .version import APP_VERSION   # the single source of the version
TAGLINE = "Molecular Research & Discovery Platform"




class ModuleFrame(QWidget):
    """Wraps one working panel in the Research Command Center surround.

    The panel itself is untouched — it gets a breadcrumb saying where it sits,
    a way back to its group, and the same light field the Overview uses, so
    moving from the Overview into a module does not feel like changing
    applications.
    """

    def __init__(self, shell, page_name: str, group: dict | None, panel: QWidget):
        super().__init__()
        self.shell = shell
        self.setObjectName("moduleSurface")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 12)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        bar.setSpacing(12)
        crumb = QLabel()
        crumb.setObjectName("crumb")
        crumb.setTextFormat(Qt.RichText)
        trail = ['<span style="color:#1f7ae0;">RESEARCH COMMAND CENTER</span>']
        if group is not None:
            trail.append(f'<span style="color:#0a1230;">{group["title"].upper()}</span>')
        trail.append(f'<span style="color:#0a1230;">{page_name.upper()}</span>')
        crumb.setText("&nbsp;&nbsp;/&nbsp;&nbsp;".join(trail))
        back = QPushButton("\u2039  " + (group["title"].replace("&", "&&")
                                          if group is not None else "Overview"))
        back.setObjectName("backChip")
        back.setCursor(Qt.PointingHandCursor)
        if group is not None:
            back.clicked.connect(lambda: shell._group_selected(f"group:{group['key']}"))
        else:
            back.clicked.connect(lambda: shell.go(PAGE_OVERVIEW))
        # Back first, then where you are: the same order as the category
        # pages, so the way back is always in the top left corner.
        bar.addWidget(back)
        bar.addWidget(crumb)
        bar.addStretch(1)
        lay.addLayout(bar)

        card = QFrame()
        card.setObjectName("moduleCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(10, 10, 10, 10)
        polish_module(panel)
        cl.addWidget(make_module_scroll_area(panel, card), 1)
        lay.addWidget(card, 1)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        g = QLinearGradient(QPointF(0, 0), QPointF(r.width(), r.height()))
        g.setColorAt(0.0, QColor("#c6e5fd"))
        g.setColorAt(0.5, QColor("#cde9fe"))
        g.setColorAt(1.0, QColor("#a9e3fe"))
        p.fillRect(r, g)
        for (fx, fy, rad, a) in ((0.12, 0.06, 360, 110), (0.9, 0.94, 360, 100)):
            rg = QRadialGradient(QPointF(r.width() * fx, r.height() * fy), rad)
            rg.setColorAt(0, QColor(255, 255, 255, a))
            rg.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(r, rg)


class GroupPage(QWidget):
    """Lists every module in one group.

    A category card on the Overview shows only the first three tiles, so this is
    where the rest of a group lives. Same tiles, same palette, with each
    module's one-line summary beside it.
    """

    # Three across fills the width at the default window size without
    # squeezing a summary into one word per line.
    COLUMNS = 3

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 16, 10)
        lay.setSpacing(0)

        self.crumb = QLabel()
        self.crumb.setTextFormat(Qt.RichText)
        self.crumb.setFont(ui_chrome.font(13, QFont.DemiBold))
        self.crumb.setStyleSheet("background:transparent; font-size:13px; font-weight:600;")
        lay.addWidget(self.crumb)
        lay.addSpacing(4)
        self.title = ui_chrome.label("", 28, QFont.Bold, "#0a1230")
        lay.addWidget(self.title)
        lay.addSpacing(2)
        self.blurb = ui_chrome.label("", 14, QFont.Normal, "#16213a")
        self.blurb.setWordWrap(True)
        lay.addWidget(self.blurb)
        lay.addSpacing(18)

        self.rows = QWidget()
        self.rows.setAttribute(Qt.WA_TranslucentBackground)
        # A grid, not a column: one module per row left every group page with
        # most of its width empty and pushed a five-module group off-screen.
        self.rows_layout = QGridLayout(self.rows)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setHorizontalSpacing(16)
        self.rows_layout.setVerticalSpacing(16)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea{background:transparent;}"
                             "QScrollArea > QWidget > QWidget{background:transparent;}")
        scroll.setWidget(self.rows)
        lay.addWidget(scroll, 1)
        self._tiles = []

    def show_group(self, group: dict):
        self.crumb.setText(
            '<span style="color:#1f7ae0;">RESEARCH COMMAND CENTER</span>'
            '<span style="color:#0a1230;">&nbsp;&nbsp;/&nbsp;&nbsp;'
            + group["title"].upper() + "</span>")
        self.title.setText(group["title"])
        self.blurb.setText(group["blurb"])

        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._tiles = []

        for position, module in enumerate(group["modules"]):
            card = self._module_card(module)
            self.rows_layout.addWidget(card, position // self.COLUMNS,
                                       position % self.COLUMNS)
        for column in range(self.COLUMNS):
            self.rows_layout.setColumnStretch(column, 1)
        # Keep the last row at its own height rather than letting the grid
        # stretch it down the page.
        self.rows_layout.setRowStretch(self.rows_layout.rowCount(), 1)

    def _module_card(self, module: dict) -> QFrame:
        """One module: its tile, its name and its one-line summary, in a card."""
        key = f"page:{module['page']}"
        card = QFrame()
        card.setObjectName("moduleCard")
        card.setCursor(Qt.PointingHandCursor)
        card.setMinimumHeight(148)
        cl = QHBoxLayout(card)
        cl.setContentsMargins(14, 14, 16, 14)
        cl.setSpacing(14)

        tile = ui_chrome.ModuleTile(module["image"], module["tile_label"],
                                    key, module["icon"])
        tile.clicked.connect(self.shell._page_selected)
        self._tiles.append(tile)
        cl.addWidget(tile, 0, Qt.AlignTop)

        text = QVBoxLayout()
        text.setSpacing(5)
        # '&' in a button label marks a mnemonic, so it has to be doubled
        # or "Variants & Domains" renders as "Variants _Domains".
        open_link = QPushButton(module["page"].replace("&", "&&"))
        open_link.setFlat(True)
        open_link.setCursor(Qt.PointingHandCursor)
        open_link.setStyleSheet(
            "QPushButton{border:none;background:transparent;color:#0a1230;"
            "font-size:16px;font-weight:700;text-align:left;padding:0;}"
            "QPushButton:hover{color:#1176d6;}")
        open_link.clicked.connect(
            lambda _=False, k=key: self.shell._page_selected(k))
        text.addWidget(open_link)
        summary = ui_chrome.label(module["summary"], 13, QFont.Normal, "#16213a")
        summary.setWordWrap(True)
        summary.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        text.addWidget(summary, 1)
        cl.addLayout(text, 1)
        return card

    def paintEvent(self, _):
        """The same light field as the Overview, so the two read as one surface."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        g = QLinearGradient(QPointF(0, 0), QPointF(r.width(), r.height()))
        g.setColorAt(0.0, QColor("#c6e5fd"))
        g.setColorAt(0.5, QColor("#cde9fe"))
        g.setColorAt(1.0, QColor("#a9e3fe"))
        p.fillRect(r, g)
        for (fx, fy, rad, a) in ((0.15, 0.08, 380, 120), (0.55, 0.55, 460, 90),
                                 (0.92, 0.95, 380, 110)):
            rg = QRadialGradient(QPointF(r.width() * fx, r.height() * fy), rad)
            rg.setColorAt(0, QColor(255, 255, 255, a))
            rg.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(r, rg)


class Shell(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION} — {TAGLINE}")
        self.resize(1400, 860)
        self.setMinimumSize(1060, 680)
        self.settings = QSettings(APP_NAME, APP_NAME)
        self.project: proj.Project | None = None
        self.dark = self.settings.value("dark", "0") == "1"

        self._build_menu()
        self._build_ui()

        last = self.settings.value("last_project", "")
        if last and os.path.exists(last):
            self.open_project(last)
        else:
            self.refresh_history()
        self.set_status("Ready. Create a project, or go straight to a module from the left.")

    # ---------------------------------------------------------------- UI
    def _build_menu(self):
        m = self.menuBar().addMenu("&Project")
        m.addAction(QAction("New project...", self, shortcut=QKeySequence.New,
                            triggered=self.new_project))
        m.addAction(QAction("Open project...", self, shortcut=QKeySequence.Open,
                            triggered=self.pick_project))
        m.addAction(QAction("Open results folder", self, triggered=self.open_results_folder))
        m.addSeparator()
        m.addAction(QAction("Export analysis history (CSV)...", self, triggered=self.export_history))
        m.addSeparator()
        m.addAction(QAction("Exit", self, shortcut=QKeySequence.Quit, triggered=self.close))
        v = self.menuBar().addMenu("&View")
        # These three pages used to sit under the group list in the sidebar.
        # That block was removed, so this menu is how they are reached.
        v.addAction(QAction("Workspace", self, triggered=lambda: self.go(PAGE_INDEX["Home"])))
        v.addAction(QAction("Build Status", self, triggered=lambda: self.go(PAGE_STATUS)))
        v.addSeparator()
        self.act_theme = QAction("Light theme", self, checkable=True, checked=not self.dark)
        self.act_theme.triggered.connect(self.toggle_theme)
        v.addAction(self.act_theme)
        h = self.menuBar().addMenu("&Help")
        h.addAction(QAction("How to use", self, shortcut=QKeySequence.HelpContents,
                            triggered=lambda: self.go(PAGE_HELP)))
        h.addAction(QAction("About", self, triggered=self.show_about))

    def _build_ui(self):
        root = QWidget()
        rl = QVBoxLayout(root)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)

        # ---- branded header from the Research Command Center design
        self.header = ui_chrome.Header(f"v{APP_VERSION}")
        self.header.example.clicked.connect(self.load_example)
        rl.addWidget(self.header)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # ---- left navigation
        self.sidebar = ui_chrome.Sidebar(
            [("group:overview", "grid", "Overview")]
            + [(f"group:{g['key']}", g["icon"], g["title"]) for g in MODULE_GROUPS],
            UTILITY_PAGES)
        self.sidebar.group_selected.connect(self._group_selected)
        self.sidebar.page_selected.connect(self._page_selected)
        self.sidebar.project_clicked.connect(self.pick_project)
        body.addWidget(self.sidebar)

        # ---- pages
        self.pages = QStackedWidget()
        self.overview = ui_chrome.Content(
            MODULE_GROUPS,
            stats=[("modules", "dna_diag", str(len(MODULE_BY_KEY)), "Modules", 122),
                   ("analyses", "db", "0", "Analyses", 126),
                   ("sequences", "chip", "0", "Sequences", 136)])
        self.overview.open_module.connect(self._page_selected)
        self.overview.open_group.connect(lambda key: self._group_selected(f"group:{key}"))
        self.group_page = GroupPage(self)
        self.dashboard = HomePage(self)
        # refresh_history() fills these; the Home page owns the widgets.
        self.seq_table = self.dashboard.seq_table
        self.hist_table = self.dashboard.hist_table
        self.file_table = self.dashboard.file_table
        # -- the working pages, built when they are first opened ----------
        #
        # These used to be built here, all thirty-four of them (thirty-five now), before the
        # window appeared. That cost about fifteen seconds, and it was paid
        # again by every test that makes a window. Nobody opens
        # thirty-five pages; most sessions open one or two.
        #
        # So each is a factory now, called the first time its page is
        # asked for. The order matches NAV_ITEMS and the assert below
        # keeps it that way. The attribute names are kept because panels
        # reach each other through them (mod_md reads
        # ``self.shell.struct_panel``); __getattr__ builds the page behind
        # an attribute that has not been made yet.
        self._builders = [
            ("overview", lambda: self.overview),
            ("group_page", lambda: self.group_page),
            ("dashboard", lambda: self.dashboard),
            ("seq_panel", lambda: _page_class("SequencePanel")(self)),
            ("alignment_panel", lambda: _page_class("AlignmentPanel")(self)),
            ("variant_panel", lambda: _page_class("VariantPanel")(self)),
            ("genome_panel", lambda: _page_class("GenomePanel")(self)),
            ("chem_panel", lambda: _page_class("ChemPanel")(self)),
            ("protein_panel", lambda: _page_class("ProteinPanel")(self)),
            ("struct_panel", lambda: _page_class("StructurePanel")(self)),
            ("structtools_panel", lambda: _page_class("StructToolsPanel")(self)),
            ("md_panel", lambda: _page_class("MdPanel")(self)),
            ("trans_panel", lambda: _page_class("TranscriptomicsPanel")(self)),
            ("proteomics_panel", lambda: _page_class("ProteomicsPanel")(self)),
            ("assay_panel", lambda: _page_class("AssayPanel")(self)),
            ("flow_panel", lambda: _page_class("FlowPanel")(self)),
            ("imaging_panel", lambda: _page_class("ImagingPanel")(self)),
            ("omics_panel", lambda: _page_class("OmicsPanel")(self)),
            ("expr_panel", lambda: _page_class("ExpressionPanel")(self)),
            ("pathway_panel", lambda: _page_class("PathwayPanel")(self)),
            ("sim_panel", lambda: _page_class("SimulationPanel")(self)),
            ("cellstim_panel", lambda: _page_class("CellStimPanel")(self)),
            ("discovery_panel", lambda: _page_class("DiscoveryPanel")(self)),
            ("literature_panel", lambda: _page_class("LiteraturePanel")(self)),
            ("design_panel", lambda: _page_class("DesignPanel")(self)),
            ("status_page", lambda: _page_class("StatusPanel")(self)),
            ("help_page", lambda: self._help_page()),
            ("experiment_panel", lambda: _page_class("ExperimentPanel")(self)),
            ("research_hub_panel", lambda: _page_class("ResearchHubPanel")(self)),
            ("cell_viewer_panel", lambda: _page_class("CellViewerPanel")(self)),
            ("molbio_panel", lambda: _page_class("MolBioPanel")(self)),
            ("docking_panel", lambda: _page_class("DockingPanel")(self)),
            ("biomni_panel", lambda: _page_class("BiOmniPanel")(self)),
            ("packages_panel", lambda: _page_class("PackagesPanel")(self)),
            ("workflow_panel", lambda: _page_class("WorkflowPanel")(self)),
        ]
        #: Attribute name -> its page index, for __getattr__.
        self._index_for_attr = {name: index
                                for index, (name, _f) in enumerate(self._builders)}
        #: Pages being built right now. A page can ask for another while it
        #: is being constructed -- Build Status asks for all of them -- and
        #: without this the page that asked would be started again inside
        #: itself.
        self._building = set()
        #: Built pages, by index. None means not opened yet.
        panels = [None] * len(self._builders)
        panels[PAGE_OVERVIEW] = self.overview
        panels[PAGE_GROUP] = self.group_page
        self._panels = panels
        assert len(panels) == len(NAV_ITEMS), (
            f"{len(panels)} panels for {len(NAV_ITEMS)} navigation entries")
        # The Overview and the group browser draw their own surround; every
        # working panel is wrapped in one so it carries a breadcrumb and a way back.
        self.module_frames = {}
        #: What each page's edited interface file did, for the Help page.
        self.interface_reports = []
        # A placeholder per page, swapped for the real one when it is first
        # opened. The stack has to have the right number of widgets from the
        # start because every page is addressed by its index.
        #: The stand-in sitting at each page's place until it is built.
        #: Held by index rather than looked up by position: the catalogue
        #: window moves built pages into its own stack, which shifts every
        #: position after them, and a positional lookup then returns the
        #: wrong widget -- or none.
        self._placeholders = {}
        for index in range(len(self._builders)):
            if index in (PAGE_OVERVIEW, PAGE_GROUP):
                self.pages.addWidget(panels[index])
                continue
            placeholder = QWidget()
            self._placeholders[index] = placeholder
            self.pages.addWidget(placeholder)
        for index in (PAGE_OVERVIEW, PAGE_GROUP):
            self._apply_interface_file(NAV_ITEMS[index], panels[index])
        body.addWidget(self.pages, 1)
        rl.addLayout(body, 1)
        self.setCentralWidget(root)

        self.progress = QProgressBar()
        self.progress.setMaximumWidth(170)
        self.progress.setRange(0, 0)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        # The header, sidebar status line and tip bar carry everything these two
        # showed, and they sit outside the drawn design.
        apply_theme(QApplication.instance(), self.dark)
        # The header's settings button was removed, so the menu bar is shown
        # again: Project, View and Help carry those actions.
        self.statusBar().hide()
        self.go(PAGE_OVERVIEW)
        self.refresh_recent()

    def _settings_menu(self) -> QMenu:
        """Build the settings menu. The caller decides where to show it."""
        menu = QMenu(self)
        menu.addAction("New project\u2026", self.new_project)
        menu.addAction("Open project\u2026", self.pick_project)
        recent = self._recent_list()
        submenu = menu.addMenu("Recent projects")
        submenu.setEnabled(bool(recent))
        for path in recent:
            submenu.addAction(os.path.basename(path),
                              lambda _=False, p=path: self._open_recent(p))
        menu.addSeparator()
        menu.addAction(self.act_theme)
        menu.addSeparator()
        menu.addAction("Open the results folder", self.open_results_folder)
        menu.addAction("Export the analysis history\u2026", self.export_history)
        menu.addSeparator()
        menu.addAction("How to use", lambda: self.go(PAGE_HELP))
        menu.addAction("Build status", lambda: self.go(PAGE_STATUS))
        menu.addAction("About", self.show_about)
        menu.addSeparator()
        menu.addAction("Exit", self.close)
        return menu

    def _recent_list(self):
        """QSettings hands back a bare string for a one-item list, so normalise."""
        v = self.settings.value("recent", [])
        if isinstance(v, str):
            return [v] if v else []
        return [str(x) for x in (v or [])]

    def refresh_recent(self):
        """Recent projects are listed in the header's settings menu."""
        self.recent_projects = self._recent_list()

    def _remember_recent(self, path: str):
        recent = [p for p in self._recent_list() if p != path]
        recent.insert(0, path)
        self.settings.setValue("recent", recent[:6])
        self.refresh_recent()

    def _open_recent(self, path: str):
        if path and os.path.exists(path):
            self.open_project(path, os.path.splitext(os.path.basename(path))[0])
        elif path:
            QMessageBox.information(self, APP_NAME, f"That project file is no longer there:\n{path}")

    def _apply_interface_file(self, name, widget):
        """Apply this page's edited Qt Designer file, if the user made one.

        Kept deliberately quiet and deliberately safe: a page with no file is
        the normal case, and a file that cannot be read leaves the shipped
        page on screen. Every outcome is recorded so the Help page can show
        what was applied and what in a file matched nothing, rather than
        leaving an edit that did nothing looking like the application ignored
        it.
        """
        try:
            from . import ui_blueprint
            report = ui_blueprint.apply_page(widget, title=name)
        except Exception as error:          # never let a theme stop a launch
            report = {"page": name, "applied": False, "changes": 0,
                      "problem": f"{type(error).__name__}: {error}"}
        if report.get("applied") or report.get("problem") not in (
                "", "no interface file for this page"):
            self.interface_reports.append(report)
        return report

    def _help_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(18, 14, 18, 14)
        t = QTextBrowser()
        t.setOpenExternalLinks(True)
        t.setHtml(HELP_HTML)
        lay.addWidget(t)
        return w

    # ------------------------------------------------------------ helpers
    def panel(self, index: int):
        """The page at this index, building it the first time it is asked for.

        Everything that wants a page goes through here, so a page is built
        once and only if it is actually used.
        """
        if not 0 <= index < len(self._builders):
            raise IndexError(f"no page at index {index}")
        existing = self._panels[index]
        if existing is not None:
            return existing
        if index in self._building:
            # Asked for while it is being built. Returning None is right:
            # the caller is inside the thing it is asking for.
            return None
        name, factory = self._builders[index]
        self._building.add(index)
        try:
            widget = factory()
        finally:
            self._building.discard(index)
        self._panels[index] = widget
        setattr(self, name, widget)
        if index in (PAGE_OVERVIEW, PAGE_GROUP):
            return widget
        page_name = NAV_ITEMS[index]
        group = GROUP_BY_KEY.get(self._group_of(page_name))
        frame = ModuleFrame(self, page_name, group, widget)
        self.module_frames[index] = frame
        placeholder = self._placeholders.pop(index, None)
        if placeholder is not None and self.pages.indexOf(placeholder) >= 0:
            self.pages.insertWidget(self.pages.indexOf(placeholder), frame)
            self.pages.removeWidget(placeholder)
            placeholder.deleteLater()
        else:
            self.pages.addWidget(frame)
        self._apply_interface_file(page_name, frame)
        settle_after_interface(frame)
        return widget

    def frame(self, index: int):
        """The page's surround -- breadcrumb, card and all -- built if needed."""
        self.panel(index)
        return self.module_frames.get(index)

    def interface_report_all(self):
        """What every page's edited .ui file did, building the pages to find out.

        A page's file is applied when the page is built, so with the pages
        built on demand ``interface_reports`` holds only the ones opened so
        far. That is fine for a running session and wrong for a report: it
        would tell someone who has edited thirty files that two were
        applied. So this builds the rest first.

        It costs what building every page costs, which is why only the Build
        Status page calls it -- and that page is the one being asked the
        question.
        """
        for index in range(len(self._builders)):
            if index not in self._building:
                self.panel(index)
        return list(self.interface_reports)

    def __getattr__(self, name):
        """Build a page the first time something reaches for it by name.

        Panels refer to one another this way: mod_md reads
        ``self.shell.struct_panel`` to show a structure it prepared. With
        the pages built on demand that attribute may not exist yet, and
        this builds it rather than failing.
        """
        # __getattr__ runs only for attributes that are not set, so there is
        # no recursion risk as long as these two are read from __dict__.
        builders = self.__dict__.get("_index_for_attr")
        if builders and name in builders:
            return self.panel(builders[name])
        raise AttributeError(
            f"{type(self).__name__!r} object has no attribute {name!r}")

    def go(self, index: int):
        """Show a page by its index and keep the sidebar highlight in step."""
        self.panel(index)
        self._page = index
        # By widget, not by position. A page built later sits wherever its
        # placeholder was, and a page the catalogue window has taken is not
        # in this stack at all, so positions and page indices are no longer
        # the same thing.
        wanted = self.module_frames.get(index) or self._panels[index]
        if wanted is not None and self.pages.indexOf(wanted) >= 0:
            self.pages.setCurrentWidget(wanted)
        name = NAV_ITEMS[index]
        key = f"page:{name}"
        module = MODULE_BY_KEY.get(key)
        if index == PAGE_OVERVIEW:
            self.sidebar.select("group:overview")
        elif module is not None:
            self.sidebar.select(f"group:{self._group_of(name)}")
        else:
            self.sidebar.select(key)
        self.set_status(f"{name} open")
        self._refresh_example_button()


    # ------------------------------------------------- example data
    def current_panel(self):
        """The working panel on screen, past the frame that wraps it."""
        panels = self.__dict__.get("_panels") or ()
        page = self.__dict__.get("_page")
        if page is not None and 0 <= page < len(panels):
            return panels[page]           # None when that page is unopened
        return None

    def _refresh_example_button(self):
        """Enable the header button only where this page has an example."""
        button = getattr(self.header, "example", None)
        if button is None:
            return
        from . import core_examples
        panel = self.current_panel()
        found = core_examples.describe(panel) if panel is not None else {}
        if found.get("available"):
            button.setEnabled(True)
            tip = found["what"]
            if found.get("needs"):
                tip += "\n\nNot supplied: " + found["needs"]
            button.setToolTip(tip + "\n\n" + core_examples.BANNER)
        else:
            button.setEnabled(False)
            button.setToolTip("This page has no example data.")

    def load_example(self):
        """Fill the page on screen with its example and say what happened."""
        from . import core_examples
        panel = self.current_panel()
        if panel is None:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            outcome = core_examples.apply(panel)
        except Exception as problem:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "BIOINTELLIGENCE",
                                f"The example could not be loaded:\n{problem}")
            return
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()
        if not outcome.get("applied"):
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    outcome.get("note")
                                    or "Nothing on this page takes example data.")
            return
        # Reported in place rather than in a dialog. A modal after every load
        # means a click to dismiss before the data can even be looked at.
        lines = [outcome["what"]]
        if outcome.get("needs"):
            lines.append("Not supplied: " + outcome["needs"])
        if outcome.get("not_found"):
            # Said out loud rather than swallowed: a field the example meant
            # to fill and could not is a fault worth seeing.
            lines.append("Could not fill: "
                         + ", ".join(str(x) for x in outcome["not_found"]))
        lines.append(core_examples.BANNER)
        self.set_status("Example data loaded — synthetic, for testing")
        self.show_example_note("  ".join(lines))

    def show_example_note(self, text: str):
        """A strip under the header saying what the example is."""
        note = getattr(self, "_example_note", None)
        if note is None:
            note = QLabel(self)
            note.setWordWrap(True)
            note.setObjectName("hint")
            note.setStyleSheet(
                "background: rgba(16,86,160,235); color:#eaf4ff;"
                " border:1px solid rgba(90,170,230,200); border-radius:6px;"
                " padding:8px 12px; font-size:12px;")
            self._example_note = note
            self._example_note_timer = QTimer(self)
            self._example_note_timer.setSingleShot(True)
            self._example_note_timer.timeout.connect(note.hide)
        note.setText(text)
        note.adjustSize()
        width = min(820, max(420, self.width() - 80))
        note.setFixedWidth(width)
        note.adjustSize()
        note.move(max(20, (self.width() - width) // 2), 120)
        note.raise_()
        note.show()
        self._example_note_timer.start(11000)

    @staticmethod
    def _group_of(page_name: str) -> str:
        for group in MODULE_GROUPS:
            if any(m["page"] == page_name for m in group["modules"]):
                return group["key"]
        return ""

    def _group_selected(self, key: str):
        """A sidebar group: the Overview, or the browser listing that group."""
        if key == "group:overview":
            self.go(PAGE_OVERVIEW)
            return
        group = GROUP_BY_KEY.get(key.split(":", 1)[1])
        if group is None:
            return
        self.group_page.show_group(group)
        self.go(PAGE_GROUP)
        self.sidebar.select(key)
        self.set_status(f"{group['title']} \u2014 {len(group['modules'])} modules")

    def _page_selected(self, key: str):
        """A module tile or a utility row: open that page."""
        name = key.split(":", 1)[1] if key.startswith("page:") else key
        index = PAGE_INDEX.get(name)
        if index is None:
            return
        self.go(index)

    def set_status(self, msg: str):
        """The status bar is the only place status is shown.

        The sidebar's status line was removed with the rest of its lower
        block, so there is nothing else to update here.
        """
        self.statusBar().showMessage(msg)

    def set_busy(self, busy: bool, msg: str = ""):
        self.progress.setVisible(busy)
        if hasattr(self, "header"):
            self.header.set_state("WORKING" if busy else "SYSTEM ONLINE")
        if msg:
            self.set_status(msg)
        elif not busy:
            self.set_status("Done.")
        QApplication.processEvents()

    def ask_save(self, default_name: str, filt: str) -> str:
        start = os.path.join(self.project.results_dir if self.project
                             else proj.default_projects_dir(), default_name)
        path, _ = QFileDialog.getSaveFileName(self, "Save", start, filt)
        return path

    def saved(self, path: str, what: str = "file"):
        if self.project:
            self.project.add_file(path, what)
            self.refresh_history()
        self.set_status(f"Saved {what}: {path}")

    def send_to_structure(self, name: str, seq: str):
        self.struct_panel.load_sequence(name, seq)
        self.go(PAGE_STRUCTURE)
        self.set_status(f"'{name}' sent to the Structure module — press Predict structure.")

    def open_molecular_biology(self, sequence: str = "", tab: str = ""):
        """Open the Molecular Biology Workbench, carrying a sequence with it.

        Primer design, restriction mapping and PCR used to exist in two places
        each. They live in the workbench now, and the pages that used to carry
        a second copy send their sequence here instead, so nothing has to be
        pasted twice.
        """
        self.molbio_panel.receive_sequence(sequence, tab)
        self.go(PAGE_MOLBIO)
        where = f" ({tab})" if tab else ""
        self.set_status(f"Sequence sent to the Molecular Biology Workbench{where}.")

    def send_genes_to_pathway(self, genes: list):
        self.pathway_panel.set_genes(genes)
        self.go(PAGE_PATHWAYS)
        self.set_status(f"{len(genes)} genes sent to the Pathways module — "
                        "press Analyse with STRING.")

    def send_gene_to_expression(self, gene: str):
        self.expr_panel.set_gene(gene)
        self.go(PAGE_EXPRESSION)

    def toggle_theme(self):
        self.dark = not self.act_theme.isChecked()
        self.settings.setValue("dark", "1" if self.dark else "0")
        apply_theme(QApplication.instance(), self.dark)
        QMessageBox.information(self, APP_NAME,
                                "Theme changed. Plots already drawn keep the old colours until "
                                "you run them again.")

    # ----------------------------------------------------------- projects
    def new_project(self):
        name, ok = QInputDialog.getText(self, "New project", "Project name:")
        if not ok or not name.strip():
            return
        path = os.path.join(proj.default_projects_dir(), safe_name(name) + ".bioproj")
        if os.path.exists(path):
            QMessageBox.information(self, APP_NAME, "A project with that name already exists; "
                                                    "opening it instead.")
        self.open_project(path, name.strip())

    def pick_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open project", proj.default_projects_dir(),
                                              "BIOINTELLIGENCE project (*.bioproj);;All files (*)")
        if path:
            self.open_project(path)

    def open_project(self, path: str, name: str = ""):
        try:
            if self.project:
                self.project.close()
            self.project = proj.Project(path, name)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Could not open the project:\n{e}")
            self.project = None
            return
        self.settings.setValue("last_project", path)
        self._remember_recent(path)
        # The sidebar's active-project card was removed; the window title is
        # where the open project is named now.
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION} — {self.project.name}")
        self.refresh_history()
        self.set_status(f"Project open: {self.project.name}")

    def open_results_folder(self):
        if not self.project:
            QMessageBox.information(self, APP_NAME, "Open a project first.")
            return
        d = self.project.results_dir
        if sys.platform.startswith("win"):
            os.startfile(d)  # noqa
        else:
            webbrowser.open(QUrl.fromLocalFile(d).toString())

    def refresh_history(self):
        from .mod_status import SECTIONS, DONE, PARTIAL, PLANNED, BLOCKED, COLOURS
        # keep the Overview's analysis count in step with the project
        if self.project is not None:
            self.overview.set_stat("analyses", str(len(self.project.analyses())))
            self.overview.set_stat("sequences", str(len(self.project.sequences())))
        counts = {k: sum(1 for x in SECTIONS if x[2] == k)
                  for k in (DONE, PARTIAL, PLANNED, BLOCKED)}
        self.dashboard.status_label.setText(
            " &nbsp; ".join(f"<span style='color:{COLOURS[k]}'>■</span> {counts[k]} {k}"
                            for k in (DONE, PARTIAL, PLANNED, BLOCKED)))
        if not self.project:
            self.dashboard.proj_counts.setText(
                "No project open. Create one so every analysis, sequence and exported file is "
                "recorded with its database version and date.")
            for t in (self.seq_table, self.hist_table, self.file_table):
                t.setRowCount(0)
            return
        c = self.project.counts()
        self.dashboard.proj_counts.setText(
            f"<b>{self.project.name}</b> &nbsp;·&nbsp; {c['sequences']} sequences &nbsp;·&nbsp; "
            f"{c['analyses']} analyses &nbsp;·&nbsp; {c['files']} saved files"
            f"<br><span style='font-size:11px;color:#7d93a6'>Results folder: "
            f"{self.project.results_dir}</span>")
        rows = self.project.sequences()
        self.seq_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["name"], r["kind"], f"{len(r['sequence']):,}", r["source"] or "",
                    (r["added_at"] or "").replace("T", " ")]
            for cidx, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setData(Qt.UserRole, r["id"])
                self.seq_table.setItem(i, cidx, it)
        rows = self.project.analyses()
        self.hist_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [(r["created_at"] or "").replace("T", " "), r["module"], r["title"],
                    r["subject"] or "", r["provenance"] or ""]
            for cidx, v in enumerate(vals):
                self.hist_table.setItem(i, cidx, QTableWidgetItem(v))
        self.hist_table.resizeColumnsToContents()
        self.hist_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        rows = self.project.files()
        self.file_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for cidx, v in enumerate([r["path"], r["kind"] or "",
                                      (r["created_at"] or "").replace("T", " ")]):
                self.file_table.setItem(i, cidx, QTableWidgetItem(v))

    def _open_saved_sequence(self, row, _col):
        it = self.seq_table.item(row, 0)
        if not it or not self.project:
            return
        rec = self.project.get_sequence(it.data(Qt.UserRole))
        if not rec:
            return
        self.seq_panel.load_sequence(rec["name"], rec["sequence"], rec["kind"])
        self.go(1)

    def export_history(self):
        if not self.project:
            QMessageBox.information(self, APP_NAME, "Open a project first.")
            return
        path = self.ask_save(f"{safe_name(self.project.name)}_history.csv", "CSV (*.csv)")
        if not path:
            return
        from .core_seq import table_to_csv
        rows = [[r["created_at"], r["module"], r["title"], r["subject"], r["provenance"],
                 r["params_json"], r["result_json"]] for r in self.project.analyses()]
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(table_to_csv(["When", "Module", "Title", "Subject", "Provenance",
                                   "Parameters", "Result"], rows))
        self.saved(path, "analysis history")

    def show_about(self):
        QMessageBox.about(self, f"About {APP_NAME}", f"""<h3>{APP_NAME} {APP_VERSION}</h3>
<p>{TAGLINE}</p><p>Created by Manojkumar Munusamy.</p>
<p style='font-size:11px'>Built on: Biopython · PySide6 (Qt, LGPL) · Matplotlib · 3Dmol.js (BSD-3).
<br>Data from: GTEx Portal · Human Protein Atlas · UniProt · NCBI · AlphaFold DB
(EMBL-EBI / Google DeepMind, CC-BY 4.0) · ESM Atlas.<br><br>
Cite the database or model you used when you publish. This is a first release covering the
sequence, expression and structure modules of the platform plan.</p>""")

    def closeEvent(self, ev):
        if self.project:
            self.project.close()
        ev.accept()


HELP_HTML = """
<style>h2{margin:14px 0 6px 0} h3{margin:12px 0 4px 0} li{margin:3px 0}
.hint{color:#8fa8ba;font-size:11px} td{padding:3px 9px;vertical-align:top}</style>
<h1>BIOINTELLIGENCE — how to use</h1>
<p>Research modules and tools, grouped in the sidebar. Open <b>Build Status</b> at any time to see
every section of the specification with what actually works and what does not.</p>

<h2>Start with a project</h2>
<p><b>Project ▸ New project</b>. Everything is then logged: sequences, every analysis with its
parameters, the database and retrieval date behind each lookup, and every file you export.
One <code>.bioproj</code> file in <i>Documents\\BIOINTELLIGENCE Projects</i> with a results
folder beside it. The whole history exports to CSV.</p>

<h2>Molecules</h2>
<ul>
<li><b>Sequence Analysis</b> — paste or fetch DNA, RNA or protein. GC and skew, ORFs on both
strands with 45 codon tables, six-frame translation, restriction mapping, primer Tm, and the
full ProtParam set for proteins. Offline.</li>
<li><b>Variants & Domains</b> — annotate rsIDs or HGVS with Ensembl VEP; map InterPro domains
onto a UniProt protein. Needs internet.</li>
<li><b>Chemistry</b> — RDKit descriptors, Lipinski / Veber / Ghose, QED, structural alerts,
Tanimoto similarity, 2D drawing and 3D export. Offline.</li>
</ul>

<h2>Structure</h2>
<ul>
<li><b>Structure</b> — ESMFold prediction, AlphaFold DB download with PAE, or any PDB/mmCIF,
in a 3D viewer coloured by confidence.</li>
<li><b>Structure Lab</b> — superpose two structures and get RMSD per residue, find pockets,
measure solvent accessibility and secondary structure, build contact maps, find chain
interfaces, and look at the environment of a residue before mutating it. Offline.</li>
<li><b>Dynamics</b> — clean a structure with PDBFixer, minimise its energy, and run short MD.
Minimisation takes a minute or two and is the right thing to do to a predicted model before
measuring anything from it. Read that module's limits tab before interpreting a trajectory.</li>
</ul>

<h2>Your own data</h2>
<ul>
<li><b>Transcriptomics</b> — qPCR ΔΔCt with statistics on ΔCt values, primer efficiency from a
dilution series, and RNA-seq differential expression with volcano, heatmap and PCA.</li>
<li><b>Lab Assays</b> — ELISA 4PL and Bradford/BCA standard curves with unknown interpolation
and extrapolation warnings, plus Western densitometry normalised to a loading control.</li>
<li><b>Flow Cytometry</b> — FCS files, five display transforms, compensation, gating
hierarchies, and population statistics with MFI and robust CV.</li>
<li><b>Imaging</b> — segment and count cells, measure shape and intensity in real units, and
test colocalisation with a shuffle control.</li>
<li><b>Multi-omics</b> — join two or more tables on shared sample names, then joint PCA,
cross-omics correlation, clustering and group differences.</li>
</ul>

<h2>Systems</h2>
<ul>
<li><b>Expression</b> — where a gene is expressed, from GTEx and the Human Protein Atlas.</li>
<li><b>Pathways</b> — STRING interaction networks with hubs and clusters, and GO / KEGG /
Reactome enrichment with FDR control.</li>
<li><b>Simulation</b> — write an ODE kinetic model or a Boolean network, import SBML, and run
dose-response and sensitivity scans. Seven worked presets to start from.</li>
<li><b>Cell Stimulation</b> — a reference for 15 cell models and 18 stimuli, and a treatment
plan with doses, time points, controls, readouts and plate counts.</li>
</ul>

<h2>Discovery Lab</h2>
<ul>
<li><b>Molecular docking</b> — run a separately installed AutoDock Vina with prepared receptor/ligand PDBQT inputs. Scores are computational estimates.</li>
<li><b>Proteomics</b> — inspect search-engine result tables and optionally extract MS1 TIC QC from mzML; peptide identification is performed by external search engines.</li>
<li><b>Single-cell</b> — optional Scanpy basic QC, normalisation, PCA and UMAP.</li>
<li><b>Virtual cell / reverse design</b> — rank measured perturbation signatures supplied by you; this is not a whole-cell simulator.</li>
<li><b>External pipelines</b> — detect installed genomics, transcriptomics and proteomics tools.</li>
</ul>

<h2>Planning</h2>
<ul>
<li><b>Experimental Design</b> — sample size and power before you run the experiment,
assumption checking with automatic test selection, and a methods sentence for an ethics
application.</li>
</ul>

<h2>Modules hand data to each other</h2>
<p>Sequence Analysis → Structure (send a protein or the longest ORF) · Structure → Structure Lab
and Dynamics · Dynamics → Structure (send the minimised model back) · Transcriptomics →
Pathways (send the significant genes) · Cell Stimulation → Experimental Design · Structure →
Variants (picks up the UniProt accession).</p>

<h2>தமிழில் சுருக்கமாக</h2>
<p>முதல்ல <b>Project ▸ New project</b> கொடுங்க. அப்போ எல்லா analysis-உம், எந்த database-ல
இருந்து எப்போ எடுத்தோம்னும் சேர்த்து பதிவாகும்.</p>
<ul>
<li><b>Molecules</b> — sequence analysis, variant annotation, chemistry</li>
<li><b>Structure</b> — AlphaFold/ESMFold, superposition, pocket, energy minimisation</li>
<li><b>Your data</b> — உங்க qPCR, ELISA, Western, flow cytometry, microscopy data analysis</li>
<li><b>Systems</b> — gene expression, pathway network, ODE simulation, experiment planning</li>
</ul>
<p>எந்த module-லயும் கீழ இருக்கற <b>notes / limits</b> tab-ஐ ஒரு தடவை படிங்க. அதுல அந்த
method என்ன சொல்லும், என்ன சொல்லாதுன்னு நேர்மையா எழுதியிருக்கு.</p>
<p><b>Build Status</b> page-ல 39 entry இருக்கு — எது வேலை செய்யுது, எது பாதி, எது ஏன்
முடியாதுன்னு முழு விவரம்.</p>
"""


# The ID Windows uses to group this app's windows and pick their taskbar icon.
# It must match the AppUserModelID written into the Start-menu and desktop
# shortcuts by the installer, otherwise a pinned shortcut and the running
# window become two separate taskbar buttons.
APP_USER_MODEL_ID = "BIOINTELLIGENCE.ResearchOS.Desktop.1"


def claim_windows_taskbar_identity() -> bool:
    """Make Windows show this app's own icon on the taskbar button.

    The app runs under pythonw.exe, and Windows takes a process's taskbar icon
    from its Application User Model ID, which by default is the interpreter's.
    So the taskbar showed the generic Python icon no matter what
    QApplication.setWindowIcon was given. Declaring an ID of our own moves the
    button, its window thumbnail and the jump list onto biointel.ico.

    Returns True when the ID was set. Cosmetic only: a failure here never
    stops the application from starting.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            APP_USER_MODEL_ID)
        return True
    except Exception:
        return False



def install_error_reporter(window=None) -> None:
    """Show unexpected errors instead of letting them disappear.

    Qt does not propagate an exception raised inside a slot: it hands it to
    sys.excepthook and carries on, so a button whose handler raises simply
    does nothing. Under pythonw.exe there is no console either, so nothing is
    printed. That is how a broken Search button looked like a broken search
    service. From here an unexpected error names itself, and the detail is
    there to copy into a bug report.
    """
    previous = sys.excepthook
    shown = {"count": 0}

    def report(kind, value, tb):
        previous(kind, value, tb)
        if issubclass(kind, KeyboardInterrupt):
            return
        shown["count"] += 1
        if shown["count"] > 8:
            return      # a repeating fault must not bury the user in dialogs
        detail = "".join(traceback.format_exception(kind, value, tb))
        box = QMessageBox(QMessageBox.Critical, f"{APP_NAME} — unexpected error",
                          f"{kind.__name__}: {value}", QMessageBox.Ok,
                          window if window is not None and window.isVisible() else None)
        box.setInformativeText(
            "This is a fault in the application, not something you did. "
            "The action did not complete. Details below can be copied into a "
            "bug report.")
        box.setDetailedText(detail)
        box.exec()

    sys.excepthook = report


def main():
    claim_windows_taskbar_identity()
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    settings = QSettings(APP_NAME, APP_NAME)
    apply_theme(app, settings.value("dark", "0") == "1")
    icon = resource_path("assets", "biointel.ico")
    app_icon = QIcon(icon) if os.path.isfile(icon) else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)
    w = Shell()
    install_error_reporter(w)
    if not app_icon.isNull():
        # Set on the window too: the taskbar reads the window's icon, which
        # only falls back to the application icon when the window has none.
        w.setWindowIcon(app_icon)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
