"""The proposed interface, built as real widgets so it can be exported as a
Qt Designer file and looked at as a picture.

Nothing here is wired to the science. It is the shell: the compact header, the
icon rail, and the category -> technique list -> work area flow that replaces
the long tab rows. Run it to write both the .ui file and the screenshots.

    python tools/new_ui_prototype.py

The structure it lays out is the one agreed in docs/CATEGORISATION_AUDIT.md,
with Molecular Biology Design kept separate from Bench & Assays.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QScrollArea,
                               QSizePolicy, QStackedWidget, QVBoxLayout,
                               QWidget)

# ---------------------------------------------------------------------------
# type
# ---------------------------------------------------------------------------
#: Professional and standard: what Windows 11 ships, with fallbacks that exist
#: on every machine. No downloaded font, so nothing renders differently on a
#: reviewer's computer than it does here.
FAMILY = "Segoe UI Variable Text, Segoe UI, Inter, Roboto, DejaVu Sans, sans-serif"
MONO = "Cascadia Mono, Consolas, DejaVu Sans Mono, monospace"

#: One scale, used everywhere. Sizes that drift page to page are the main
#: reason an interface reads as unfinished.
SIZE = {"display": 24, "title": 17, "section": 13, "body": 12,
        "label": 11, "caption": 10}

#: Glass works by letting a backdrop through, so the backdrop has to exist.
#: Text stays near-solid: translucent type on a translucent panel is the way
#: glass interfaces become unreadable, and this one has p-values on it.
INK = "#0b1626"
MUTED = "#46586f"
LINE = "rgba(255,255,255,0.55)"
ACCENT = "#0b63ce"
RAIL = "#0c2340"

#: One colour behind the glass. A multi-colour field looked lively and made
#: every card sit on a different tint, so nothing read as one surface. White
#: with the faintest cool cast gives the panels something to lift off without
#: competing with them.
PAGE = "#f7f9fc"
PAGE_EDGE = "#eef2f8"


# ---------------------------------------------------------------------------
# the agreed structure
# ---------------------------------------------------------------------------
CATEGORIES = [
    ("seq", "Sequence", "Sequence & Genome", [
        ("Sequence Analysis", "Composition, ORFs, translation, restriction map"),
        ("Alignment & Phylogeny", "BLAST, multiple alignment, trees"),
        ("Variants", "Calling, VEP effect prediction, copy number"),
        ("Genome Pipelines", "nf-core workflows and their reports"),
    ]),
    ("molbio", "Mol Biol", "Molecular Biology Design", [
        ("Primer & PCR Design", "Primers, qPCR, digital PCR, efficiency"),
        ("Cloning & Assembly", "Restriction cloning, Gibson, Golden Gate"),
        ("CRISPR", "Guide design and off-target screening"),
        ("Peptides", "Synthesis properties and purification"),
        ("Strain Engineering", "Edits, markers and selection"),
        ("Antibody Lab", "Numbering, CDRs, developability"),
    ]),
    ("protein", "Protein", "Protein & Structure", [
        ("Protein Analysis", "Properties, hydropathy, domains, PTMs"),
        ("Structure", "Confidence, PAE, residues"),
        ("Structure Lab", "Superposition, pockets, contacts, interfaces"),
        ("Dynamics", "Molecular dynamics and its readouts"),
    ]),
    ("chem", "Chemistry", "Chemistry & Drug Discovery", [
        ("Compound Properties", "Descriptors, drug-likeness, profiles"),
        ("Screening & Similarity", "Batch screening, substructure search"),
        ("Molecular Docking", "Docking, staged precision, ensembles"),
        ("Interaction Chemistry", "Hydrogen bonds, stacking, salt bridges"),
    ]),
    ("omics", "Omics", "Omics", [
        ("Transcriptomics", "qPCR, differential expression, pipelines"),
        ("Single-cell & Spatial", "Clustering, markers, spatial maps"),
        ("Proteomics", "Abundance, PTM sites, peptide identification"),
        ("Multi-omics", "Joint PCA, correlation, clustering"),
        ("Expression Atlases", "GTEx tissues, HPA specificity"),
        ("Pathways & Enrichment", "Reactome, over-representation"),
    ]),
    ("cell", "Cell", "Cell Biology & Imaging", [
        ("Cell Viewer", "Compartments, protein locations, blueprints"),
        ("Cell Models & Stimulation", "Treatment plans and responses"),
        ("Microscopy", "Segmentation, objects, colocalisation"),
        ("3D & Neuroscience", "Z-stacks, neurons, atlas registration"),
    ]),
    ("bench", "Bench", "Bench & Assays", [
        ("Standard Curves", "ELISA, Bradford, BCA"),
        ("Western Densitometry", "Band quantification and normalisation"),
        ("Enzyme Kinetics", "Michaelis-Menten and inhibition"),
        ("Dose-Response", "EC50, IC50 and their confidence"),
        ("Flow Cytometry", "Gating, populations, compensation"),
        ("Gel & Electrophoresis", "Ladder calling and sizing"),
    ]),
    ("model", "Model", "Modelling & Simulation", [
        ("ODE Models", "Rate equations and time courses"),
        ("Boolean Networks", "Logic models and attractors"),
        ("Perturbation", "Knockouts and sensitivity"),
        ("Virtual Cell", "Digital twin and reverse design"),
    ]),
    ("design", "Design", "Design, Stats & Knowledge", [
        ("Experimental Design", "Sample size, power, randomisation"),
        ("Statistics", "Which test, replicates, corrections"),
        ("Literature", "PubMed and Europe PMC"),
        ("Knowledge & Search", "Cross-dataset search, knowledge graph"),
        ("Experiment AI", "Method discovery and protocol drafting"),
        ("BiOmni AI", "Your own Biomni agent"),
    ]),
]

WORKSPACE = [("home", "Home"), ("packages", "Packages"),
             ("status", "Status"), ("help", "Help")]


# ---------------------------------------------------------------------------
# small painted pieces
# ---------------------------------------------------------------------------
def glyph(painter: QPainter, key: str, box: QRectF, colour: QColor,
          weight: float = 1.8):
    """A flat line mark per category. Drawn, not downloaded.

    Deliberately simple: at 22px a detailed picture is mud, and these have to
    read at a glance in a rail that is only as wide as a thumb.
    """
    painter.save()
    pen = QPen(colour, weight)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    x, y, w, h = box.x(), box.y(), box.width(), box.height()

    if key == "seq":                      # a double helix, two sine strands
        for shift in (0.0, 0.5):
            path = QPainterPath()
            for step in range(25):
                t = step / 24.0
                import math
                px = x + w * t
                py = y + h / 2 + (h / 2.6) * math.sin((t + shift) * 2 * math.pi)
                path.lineTo(px, py) if step else path.moveTo(px, py)
            painter.drawPath(path)
    elif key == "molbio":                 # a plasmid with a cut
        painter.drawEllipse(box.adjusted(w * .12, h * .12, -w * .12, -h * .12))
        painter.drawLine(x + w * .5, y, x + w * .5, y + h * .22)
    elif key == "protein":                # a ribbon fold
        path = QPainterPath()
        path.moveTo(x + w * .1, y + h * .75)
        path.cubicTo(x + w * .1, y + h * .1, x + w * .55, y + h * .9,
                     x + w * .9, y + h * .25)
        painter.drawPath(path)
        painter.drawEllipse(QRectF(x + w * .82, y + h * .17, w * .16, h * .16))
    elif key == "chem":                   # a benzene-ish hexagon
        import math
        path = QPainterPath()
        for i in range(6):
            a = math.pi / 6 + i * math.pi / 3
            px = x + w / 2 + (w * .38) * math.cos(a)
            py = y + h / 2 + (h * .38) * math.sin(a)
            path.lineTo(px, py) if i else path.moveTo(px, py)
        path.closeSubpath()
        painter.drawPath(path)
    elif key == "omics":                  # a heatmap grid
        for row in range(3):
            for col in range(3):
                cell = QRectF(x + w * (.12 + col * .27),
                              y + h * (.12 + row * .27), w * .22, h * .22)
                if (row + col) % 2 == 0:
                    painter.fillRect(cell, colour)
                else:
                    painter.drawRect(cell)
    elif key == "cell":                   # a cell with a nucleus
        painter.drawEllipse(box.adjusted(w * .08, h * .08, -w * .08, -h * .08))
        painter.drawEllipse(QRectF(x + w * .36, y + h * .34, w * .3, h * .3))
    elif key == "bench":                  # a flask
        path = QPainterPath()
        path.moveTo(x + w * .38, y + h * .12)
        path.lineTo(x + w * .38, y + h * .42)
        path.lineTo(x + w * .16, y + h * .86)
        path.lineTo(x + w * .84, y + h * .86)
        path.lineTo(x + w * .62, y + h * .42)
        path.lineTo(x + w * .62, y + h * .12)
        painter.drawPath(path)
        painter.drawLine(x + w * .33, y + h * .12, x + w * .67, y + h * .12)
    elif key == "model":                  # a curve on axes
        painter.drawLine(x + w * .14, y + h * .86, x + w * .88, y + h * .86)
        painter.drawLine(x + w * .14, y + h * .14, x + w * .14, y + h * .86)
        path = QPainterPath()
        path.moveTo(x + w * .18, y + h * .78)
        path.cubicTo(x + w * .45, y + h * .78, x + w * .5, y + h * .2,
                     x + w * .86, y + h * .22)
        painter.drawPath(path)
    elif key == "design":                 # a checklist
        for row in range(3):
            ty = y + h * (.22 + row * .26)
            painter.drawLine(x + w * .42, ty, x + w * .86, ty)
            painter.drawRect(QRectF(x + w * .14, ty - h * .09,
                                    w * .17, h * .18))
    painter.restore()


def paint_backdrop(painter: QPainter, rect: QRectF):
    """One pale surface, very slightly deeper at the edges.

    Glass needs something behind it or it reads as grey card stock. On a
    single colour that something is depth rather than hue: the page darkens a
    little towards the corners, so a panel's shadow and its lit top edge both
    have somewhere to land.
    """
    base = QLinearGradient(rect.topLeft(), rect.bottomRight())
    base.setColorAt(0.0, QColor("#ffffff"))
    base.setColorAt(0.45, QColor(PAGE))
    base.setColorAt(1.0, QColor(PAGE_EDGE))
    painter.fillRect(rect, base)


def frost(painter: QPainter, box: QRectF, radius: float = 12.0,
          alpha: int = 165, border: int = 150, shadow: bool = True):
    """One frosted panel: a translucent fill, a light top edge, a soft shadow.

    The three together are what makes glass read as a sheet above the page
    rather than a washed-out rectangle. The fill stays above alpha 150 so dark
    text on it keeps its contrast -- below that the numbers start to swim.
    """
    if shadow:
        for spread, strength in ((9, 12), (5, 16), (2, 22)):
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(20, 40, 80, strength))
            painter.drawRoundedRect(
                box.adjusted(-spread * .4, spread * .25,
                             spread * .4, spread * .9),
                radius + spread * .3, radius + spread * .3)

    fill = QLinearGradient(box.topLeft(), box.bottomLeft())
    fill.setColorAt(0.0, QColor(255, 255, 255, min(255, alpha + 55)))
    fill.setColorAt(1.0, QColor(246, 249, 253, alpha))
    painter.setPen(Qt.NoPen)
    painter.setBrush(fill)
    painter.drawRoundedRect(box, radius, radius)

    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, border), 1.2))
    painter.drawRoundedRect(box.adjusted(.6, .6, -.6, -.6), radius, radius)
    painter.setPen(QPen(QColor(120, 150, 190, 75), 1.0))
    painter.drawRoundedRect(box.adjusted(.2, .2, -.2, -.2), radius, radius)


class RailButton(QWidget):
    """One category in the icon rail: a mark, a short word, nothing else."""

    clicked = Signal(str)

    def __init__(self, key, short, full, parent=None):
        super().__init__(parent)
        self.key, self.short, self.full = key, short, full
        self.selected = False
        self.hover = False
        self.setFixedHeight(58)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(full)

    def set_selected(self, on):
        self.selected = on
        self.update()

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(6, 3, -6, -3)
        if self.selected:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 36))
            p.drawRoundedRect(r, 10, 10)
            # The active mark is a bar, not only a colour: a highlight that is
            # colour alone disappears for a colour-blind reader.
            p.setBrush(QColor("#4bc3ff"))
            p.drawRoundedRect(QRectF(r.x(), r.y() + 8, 3, r.height() - 16), 2, 2)
        elif self.hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 16))
            p.drawRoundedRect(r, 10, 10)

        ink = QColor("#ffffff") if self.selected else QColor(220, 234, 250, 215)
        glyph(p, self.key, QRectF(r.center().x() - 11, r.y() + 7, 22, 22), ink)
        f = QFont()
        f.setFamilies(FAMILY.split(", "))
        f.setPixelSize(SIZE["caption"])
        f.setWeight(QFont.DemiBold if self.selected else QFont.Normal)
        p.setFont(f)
        p.setPen(ink)
        p.drawText(QRectF(r.x(), r.y() + 33, r.width(), 16),
                   Qt.AlignHCenter | Qt.AlignTop, self.short)


class Rail(QWidget):
    """The whole left rail: 84px, which is the width of the word in it."""

    chosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(84)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 10)
        lay.setSpacing(2)
        self.buttons = {}
        for key, short, full, _ in CATEGORIES:
            button = RailButton(key, short, full)
            button.clicked.connect(self._pick)
            lay.addWidget(button)
            self.buttons[key] = button
        lay.addStretch(1)
        for key, short in WORKSPACE:
            button = RailButton("design" if key == "status" else "bench",
                                short, short)
            button.setFixedHeight(52)
            lay.addWidget(button)
        self.select(CATEGORIES[0][0])

    def _pick(self, key):
        self.select(key)
        self.chosen.emit(key)

    def select(self, key):
        for name, button in self.buttons.items():
            button.set_selected(name == key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        # Dark glass: the backdrop's colour shows through, so the rail belongs
        # to the same surface as the cards instead of looking stuck on.
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, QColor(10, 32, 62, 232))
        g.setColorAt(1, QColor(8, 24, 48, 244))
        p.fillRect(r, g)
        p.setPen(QPen(QColor(255, 255, 255, 28), 1))
        p.drawLine(r.topRight(), r.bottomRight())


class Strip(QWidget):
    """The 44px header on a working page. The banner lives on the dashboard."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(44)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 14, 0)
        lay.setSpacing(10)

        mark = QLabel("BIOINTELLIGENCE")
        mark.setStyleSheet(
            f"color:#ffffff; font-family:{FAMILY}; font-size:{SIZE['title']}px;"
            " font-weight:700; letter-spacing:0.4px; background:transparent;")
        lay.addWidget(mark)

        self.crumb = QLabel("Sequence & Genome")
        self.crumb.setStyleSheet(
            f"color:#9ec6f0; font-family:{FAMILY}; font-size:{SIZE['label']}px;"
            " background:transparent;")
        lay.addWidget(self.crumb)
        lay.addStretch(1)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search any technique")
        self.search.setFixedSize(230, 26)
        self.search.setStyleSheet(
            f"QLineEdit {{ font-family:{FAMILY}; font-size:{SIZE['label']}px;"
            " color:#eaf3ff; background: rgba(255,255,255,0.10);"
            " border:1px solid rgba(255,255,255,0.18); border-radius:13px;"
            " padding:0 10px; }")
        lay.addWidget(self.search)

        example = QPushButton("Load example")
        example.setFixedHeight(26)
        example.setCursor(Qt.PointingHandCursor)
        example.setStyleSheet(
            f"QPushButton {{ font-family:{FAMILY}; font-size:{SIZE['label']}px;"
            " color:#eaf3ff; background: rgba(255,255,255,0.12);"
            " border:1px solid rgba(255,255,255,0.20); border-radius:13px;"
            " padding:0 12px; }"
            "QPushButton:hover { background: rgba(255,255,255,0.20); }")
        lay.addWidget(example)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        g = QLinearGradient(0, 0, r.width(), 0)
        g.setColorAt(0, QColor(10, 35, 66, 236))
        g.setColorAt(1, QColor(14, 53, 102, 228))
        p.fillRect(r, g)
        p.setPen(QPen(QColor(255, 255, 255, 34), 1))
        p.drawLine(r.bottomLeft(), r.bottomRight())


#: The rendered images the application already ships, in
#: biointel/assets/thumbs. Seventeen exist and there are more techniques than
#: that, so several share one: a near-miss photograph of the right subject
#: beats a drawing, and where nothing fits the drawn mark is used instead and
#: listed in MISSING_ART below so the gap is visible rather than disguised.
TECHNIQUE_PHOTO = {
    "Sequence Analysis": "sequence", "Alignment & Phylogeny": "sequence",
    "Variants": "variants", "Genome Pipelines": "omics",
    "Protein Analysis": "structure", "Structure": "structure",
    "Structure Lab": "structlab", "Dynamics": "dynamics",
    "Compound Properties": "chemistry", "Screening & Similarity": "chemistry",
    "Molecular Docking": "structlab", "Interaction Chemistry": "chemistry",
    "Transcriptomics": "transcriptomics",
    "Single-cell & Spatial": "transcriptomics",
    "Proteomics": "omics", "Multi-omics": "omics",
    "Expression Atlases": "expression",
    "Pathways & Enrichment": "pathways",
    "Cell Viewer": "cellstim", "Cell Models & Stimulation": "cellstim",
    "Microscopy": "imaging", "3D & Neuroscience": "imaging",
    "Standard Curves": "assays", "Western Densitometry": "assays",
    "Enzyme Kinetics": "assays", "Dose-Response": "assays",
    "Flow Cytometry": "flow", "Gel & Electrophoresis": "assays",
    "ODE Models": "simulation", "Boolean Networks": "simulation",
    "Perturbation": "simulation", "Virtual Cell": "cellstim",
    "Experimental Design": "design", "Statistics": "design",
    "Literature": "discovery", "Knowledge & Search": "discovery",
    "Experiment AI": "discovery", "BiOmni AI": "discovery",
}

#: No shipped photograph fits these. They fall back to the drawn mark, and
#: they are the list to commission or render art for.
MISSING_ART = ("Primer & PCR Design", "Cloning & Assembly", "CRISPR",
               "Peptides", "Strain Engineering", "Antibody Lab")

#: Where the thumbnails live, and a small cache so a list of forty cards does
#: not read the same file forty times.
THUMB_DIR = (Path(__file__).resolve().parent.parent / "biointel" / "assets"
             / "thumbs")
_PHOTO_CACHE: dict = {}


def photo(name: str):
    """Load a shipped thumbnail, or None when there is no file for it."""
    if name in _PHOTO_CACHE:
        return _PHOTO_CACHE[name]
    path = THUMB_DIR / f"{name}.png"
    image = QPixmap(str(path)) if path.is_file() else None
    if image is not None and image.isNull():
        image = None
    _PHOTO_CACHE[name] = image
    return image


#: A mark per technique, chosen by what the technique actually shows. Used in
#: the rail, and on any card with no photograph.
TECHNIQUE_MARK = {
    "Sequence Analysis": "bars", "Alignment & Phylogeny": "tree",
    "Variants": "dots", "Genome Pipelines": "flow",
    "Primer & PCR Design": "arrows", "Cloning & Assembly": "ring",
    "CRISPR": "scissors", "Peptides": "chain",
    "Strain Engineering": "ring", "Antibody Lab": "yshape",
    "Protein Analysis": "ribbon", "Structure": "ribbon",
    "Structure Lab": "pocket", "Dynamics": "wave",
    "Compound Properties": "hex", "Screening & Similarity": "grid",
    "Molecular Docking": "pocket", "Interaction Chemistry": "dashes",
    "Transcriptomics": "bars", "Single-cell & Spatial": "dots",
    "Proteomics": "peaks", "Multi-omics": "scatter",
    "Expression Atlases": "grid", "Pathways & Enrichment": "flow",
    "Cell Viewer": "cell", "Cell Models & Stimulation": "cell",
    "Microscopy": "lens", "3D & Neuroscience": "tree",
    "Standard Curves": "curve", "Western Densitometry": "bands",
    "Enzyme Kinetics": "curve", "Dose-Response": "sigmoid",
    "Flow Cytometry": "scatter", "Gel & Electrophoresis": "bands",
    "ODE Models": "curve", "Boolean Networks": "flow",
    "Perturbation": "arrows", "Virtual Cell": "cell",
    "Experimental Design": "checklist", "Statistics": "bars",
    "Literature": "page", "Knowledge & Search": "graph",
    "Experiment AI": "spark", "BiOmni AI": "spark",
}


def _rounded(painter, box, radius=8):
    path = QPainterPath()
    path.addRoundedRect(box, radius, radius)
    painter.setClipPath(path)
    return path


def mark(painter: QPainter, key: str, box: QRectF, colour: QColor,
         weight: float = 2.0):
    """A small picture of what the technique actually produces.

    Not an icon. A gel thumbnail shows glowing bands on a dark lane; a
    heatmap thumbnail shows a real colour scale; a dose-response shows points
    with error bars on a curve. Someone scanning the list recognises the
    output before they read the name, which is the whole job of the picture.

    All of it is drawn here rather than shipped as photographs: a real gel or
    micrograph belongs to whoever made it, and a licence per thumbnail is not
    a thing worth maintaining. These are honest stand-ins, not data.
    """
    import math

    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    x, y, w, h = box.x(), box.y(), box.width(), box.height()
    pen = QPen(colour, weight)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)

    def axes(pad=0.14):
        painter.setPen(QPen(QColor(90, 110, 140, 140), 1.2))
        painter.drawLine(x + w * pad, y + h * (1 - pad),
                         x + w * (1 - pad * .6), y + h * (1 - pad))
        painter.drawLine(x + w * pad, y + h * pad * .8,
                         x + w * pad, y + h * (1 - pad))

    if key in ("bars",):                       # a differential-expression bar
        axes()
        heights = (.30, .62, .45, .80, .38)
        tints = ("#2f7ed8", "#2f7ed8", "#d0604a", "#d0604a", "#2f7ed8")
        for i, (frac, tint) in enumerate(zip(heights, tints)):
            bw = w * .11
            bx = x + w * .19 + i * (w * .145)
            top = y + h * .86 - h * frac
            g = QLinearGradient(bx, top, bx, y + h * .86)
            g.setColorAt(0, QColor(tint))
            g.setColorAt(1, QColor(tint).lighter(135))
            painter.fillRect(QRectF(bx, top, bw, h * frac), g)

    elif key == "tree":                        # a phylogeny with real branches
        painter.setPen(QPen(QColor("#2d6a4f"), 1.6))
        painter.drawLine(x + w * .10, y + h * .50, x + w * .26, y + h * .50)
        for top, bottom in ((.18, .82),):
            painter.drawLine(x + w * .26, y + h * top, x + w * .26, y + h * bottom)
        for ty, length in ((.18, .36), (.50, .22), (.82, .44)):
            painter.drawLine(x + w * .26, y + h * ty,
                             x + w * (.26 + length), y + h * ty)
            painter.setBrush(QColor("#52b788"))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QRectF(x + w * (.24 + length), y + h * ty - h * .035,
                                       w * .07, h * .07))
            painter.setPen(QPen(QColor("#2d6a4f"), 1.6))

    elif key == "dots":                        # a UMAP, coloured by cluster
        clusters = (((.30, .34), "#e07a5f"), ((.62, .28), "#3d9970"),
                    ((.46, .68), "#4a7cc7"), ((.74, .62), "#b07aa1"))
        painter.setPen(Qt.NoPen)
        for (cx, cy), tint in clusters:
            for i in range(9):
                a = i * 2.3
                rr = .035 + (i % 3) * .018
                px = cx + math.cos(a) * rr * 1.9
                py = cy + math.sin(a) * rr * 1.9
                painter.setBrush(QColor(tint))
                painter.drawEllipse(QRectF(x + w * px, y + h * py,
                                           w * .045, h * .045))

    elif key == "flow":                        # a pipeline, boxes and arrows
        painter.setPen(QPen(QColor(90, 110, 140, 160), 1.2))
        for i in range(3):
            bx = x + w * (.07 + i * .32)
            box_r = QRectF(bx, y + h * .36, w * .22, h * .26)
            g = QLinearGradient(box_r.topLeft(), box_r.bottomLeft())
            g.setColorAt(0, QColor("#ffffff"))
            g.setColorAt(1, QColor("#dbe7f6"))
            painter.setBrush(g)
            painter.drawRoundedRect(box_r, 3, 3)
            if i < 2:
                painter.drawLine(bx + w * .24, y + h * .49,
                                 bx + w * .30, y + h * .49)

    elif key == "arrows":                      # primers annealing to a strand
        painter.setPen(QPen(QColor("#4a7cc7"), 2.2))
        painter.drawLine(x + w * .08, y + h * .40, x + w * .92, y + h * .40)
        painter.drawLine(x + w * .08, y + h * .64, x + w * .92, y + h * .64)
        painter.setPen(QPen(QColor("#d0604a"), 3.0))
        painter.drawLine(x + w * .14, y + h * .40, x + w * .40, y + h * .40)
        painter.drawLine(x + w * .86, y + h * .64, x + w * .60, y + h * .64)

    elif key in ("ring",):                     # a plasmid map with features
        painter.setPen(QPen(QColor("#355070"), 1.8))
        ring = box.adjusted(w * .16, h * .16, -w * .16, -h * .16)
        painter.drawEllipse(ring)
        for start, span, tint in ((20, 70, "#e07a5f"), (120, 55, "#3d9970"),
                                  (210, 85, "#4a7cc7")):
            painter.setPen(QPen(QColor(tint), 4.0))
            painter.drawArc(ring, start * 16, span * 16)

    elif key == "scissors":                    # a guide cutting a duplex
        painter.setPen(QPen(QColor("#4a7cc7"), 2.0))
        painter.drawLine(x + w * .06, y + h * .38, x + w * .94, y + h * .38)
        painter.drawLine(x + w * .06, y + h * .62, x + w * .94, y + h * .62)
        painter.setPen(QPen(QColor("#d0604a"), 2.2))
        painter.drawLine(x + w * .52, y + h * .20, x + w * .52, y + h * .80)
        painter.setBrush(QColor(208, 96, 74, 60))
        painter.setPen(Qt.NoPen)
        painter.drawRect(QRectF(x + w * .48, y + h * .20, w * .08, h * .60))

    elif key == "chain":                       # a peptide backbone
        painter.setPen(QPen(QColor("#355070"), 1.6))
        painter.setBrush(QColor("#9ad7c7"))
        for i in range(5):
            cx = x + w * (.14 + i * .18)
            cy = y + h * (.50 + (0.10 if i % 2 else -0.10))
            if i:
                painter.drawLine(prev_x, prev_y, cx, cy)
            painter.drawEllipse(QRectF(cx - w * .055, cy - h * .055,
                                       w * .11, h * .11))
            prev_x, prev_y = cx, cy

    elif key == "yshape":                      # an antibody
        painter.setPen(QPen(QColor("#355070"), 2.6))
        painter.drawLine(x + w * .50, y + h * .92, x + w * .50, y + h * .52)
        painter.drawLine(x + w * .50, y + h * .52, x + w * .20, y + h * .14)
        painter.drawLine(x + w * .50, y + h * .52, x + w * .80, y + h * .14)
        painter.setPen(QPen(QColor("#d0604a"), 3.4))
        painter.drawLine(x + w * .26, y + h * .22, x + w * .20, y + h * .14)
        painter.drawLine(x + w * .74, y + h * .22, x + w * .80, y + h * .14)

    elif key in ("ribbon",):                   # a shaded helix ribbon
        for offset, tint in ((0.0, "#4a7cc7"), (0.06, "#7fa8dd")):
            path = QPainterPath()
            path.moveTo(x + w * .08, y + h * (.78 - offset))
            path.cubicTo(x + w * .10, y + h * (.10 - offset),
                         x + w * .58, y + h * (.94 - offset),
                         x + w * .92, y + h * (.26 - offset))
            painter.setPen(QPen(QColor(tint), 5.0 if offset == 0 else 2.0))
            painter.drawPath(path)

    elif key == "pocket":                      # a ligand sitting in a pocket
        path = QPainterPath()
        path.moveTo(x + w * .06, y + h * .26)
        path.cubicTo(x + w * .28, y + h * 1.02, x + w * .72, y + h * 1.02,
                     x + w * .94, y + h * .26)
        painter.setPen(QPen(QColor("#6b8caf"), 2.4))
        painter.setBrush(QColor(122, 162, 206, 55))
        painter.drawPath(path)
        painter.setPen(QPen(QColor("#d0604a"), 1.6))
        painter.setBrush(QColor("#e8a598"))
        for cx, cy in ((.42, .52), (.54, .46), (.50, .62)):
            painter.drawEllipse(QRectF(x + w * cx, y + h * cy,
                                       w * .10, h * .10))

    elif key == "wave":                        # an MD trace with noise
        axes()
        path = QPainterPath()
        for step in range(40):
            tt = step / 39.0
            px = x + w * (.16 + tt * .72)
            jitter = math.sin(tt * 19) * .04 + math.sin(tt * 7) * .05
            py = y + h * (.70 - tt * .26 + jitter)
            path.lineTo(px, py) if step else path.moveTo(px, py)
        painter.setPen(QPen(QColor("#2f7ed8"), 1.6))
        painter.drawPath(path)

    elif key == "hex":                         # a molecule skeleton
        painter.setPen(QPen(QColor("#355070"), 1.8))
        path = QPainterPath()
        for i in range(6):
            a = math.pi / 6 + i * math.pi / 3
            px = x + w * .44 + (w * .26) * math.cos(a)
            py = y + h * .52 + (h * .26) * math.sin(a)
            path.lineTo(px, py) if i else path.moveTo(px, py)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(x + w * .70, y + h * .52, x + w * .88, y + h * .38)
        painter.setBrush(QColor("#d0604a"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QRectF(x + w * .84, y + h * .32, w * .10, h * .10))

    elif key == "grid":                        # a real heatmap colour scale
        rows, cols = 4, 5
        values = [[.9, .2, .5, .8, .1], [.3, .7, .4, .2, .9],
                  [.6, .5, .95, .35, .45], [.15, .85, .25, .65, .55]]
        for r_i in range(rows):
            for c_i in range(cols):
                v = values[r_i][c_i]
                tint = QColor("#2166ac") if v < .5 else QColor("#b2182b")
                tint.setAlphaF(0.30 + abs(v - .5) * 1.4)
                painter.fillRect(
                    QRectF(x + w * (.10 + c_i * .16), y + h * (.14 + r_i * .19),
                           w * .15, h * .18), tint)

    elif key == "dashes":                      # a hydrogen bond, dashed
        painter.setPen(QPen(QColor("#355070"), 1.8))
        painter.setBrush(QColor("#9fc3e8"))
        painter.drawEllipse(QRectF(x + w * .06, y + h * .38, w * .22, h * .22))
        painter.setBrush(QColor("#e8a598"))
        painter.drawEllipse(QRectF(x + w * .72, y + h * .38, w * .22, h * .22))
        dashed = QPen(QColor("#3d9970"), 2.0)
        dashed.setStyle(Qt.DashLine)
        painter.setPen(dashed)
        painter.drawLine(x + w * .30, y + h * .49, x + w * .70, y + h * .49)

    elif key == "peaks":                       # a mass-spectrum trace
        axes()
        painter.setPen(QPen(QColor("#355070"), 1.4))
        for px, ph in ((.22, .22), (.30, .55), (.38, .14), (.46, .78),
                       (.54, .30), (.62, .62), (.70, .18), (.78, .40)):
            painter.drawLine(x + w * px, y + h * .86,
                             x + w * px, y + h * (.86 - ph * .66))

    elif key == "scatter":                     # a flow plot with gated events
        axes()
        painter.setPen(Qt.NoPen)
        for i in range(44):
            a = i * 2.399
            rr = (i / 44.0) ** .5
            cx = .46 + math.cos(a) * rr * .26
            cy = .50 + math.sin(a) * rr * .28
            inside = (cx - .46) ** 2 + (cy - .50) ** 2 < .018
            painter.setBrush(QColor("#d0604a") if inside else QColor("#6b8caf"))
            painter.drawEllipse(QRectF(x + w * cx, y + h * cy,
                                       w * .035, h * .035))

    elif key == "cell":                        # a cell with coloured organelles
        painter.setPen(QPen(QColor("#5a7fa8"), 1.8))
        g = QLinearGradient(box.topLeft(), box.bottomRight())
        g.setColorAt(0, QColor(190, 222, 248, 220))
        g.setColorAt(1, QColor(214, 236, 230, 220))
        painter.setBrush(g)
        painter.drawEllipse(box.adjusted(w * .05, h * .08, -w * .05, -h * .08))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#7b6bb0"))
        painter.drawEllipse(QRectF(x + w * .36, y + h * .34, w * .28, h * .28))
        painter.setBrush(QColor("#d0604a"))
        for cx, cy in ((.20, .46), (.70, .28), (.66, .68)):
            painter.drawEllipse(QRectF(x + w * cx, y + h * cy,
                                       w * .11, h * .07))

    elif key == "lens":                        # fluorescence on a dark field
        field = box.adjusted(w * .06, h * .06, -w * .06, -h * .06)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#0d1b2a"))
        painter.drawRoundedRect(field, 5, 5)
        for cx, cy, rr, tint in ((.30, .34, .12, "#4ade80"),
                                 (.62, .28, .09, "#4ade80"),
                                 (.48, .64, .14, "#38bdf8"),
                                 (.76, .66, .08, "#f472b6")):
            glow = QColor(tint)
            glow.setAlpha(70)
            painter.setBrush(glow)
            painter.drawEllipse(QRectF(x + w * (cx - rr * .9),
                                       y + h * (cy - rr * .9),
                                       w * rr * 2.4, h * rr * 2.4))
            painter.setBrush(QColor(tint))
            painter.drawEllipse(QRectF(x + w * cx, y + h * cy,
                                       w * rr, h * rr))

    elif key in ("curve",):                    # a fit with the points on it
        axes()
        path = QPainterPath()
        path.moveTo(x + w * .18, y + h * .80)
        path.cubicTo(x + w * .42, y + h * .78, x + w * .48, y + h * .26,
                     x + w * .86, y + h * .24)
        painter.setPen(QPen(QColor("#2f7ed8"), 1.8))
        painter.drawPath(path)
        painter.setPen(QPen(QColor("#1b3a5c"), 1.2))
        painter.setBrush(QColor("#1b3a5c"))
        for px, py in ((.24, .78), (.38, .72), (.52, .48), (.66, .31),
                       (.80, .25)):
            painter.drawEllipse(QRectF(x + w * px - w * .022,
                                       y + h * py - h * .022,
                                       w * .045, h * .045))

    elif key == "sigmoid":                     # dose-response with error bars
        axes()
        path = QPainterPath()
        path.moveTo(x + w * .18, y + h * .80)
        path.cubicTo(x + w * .50, y + h * .80, x + w * .50, y + h * .22,
                     x + w * .86, y + h * .22)
        painter.setPen(QPen(QColor("#7b6bb0"), 1.8))
        painter.drawPath(path)
        painter.setPen(QPen(QColor("#3b2f5c"), 1.1))
        for px, py, err in ((.24, .79, .05), (.40, .70, .07), (.52, .50, .08),
                            (.64, .31, .06), (.80, .23, .04)):
            painter.drawLine(x + w * px, y + h * (py - err),
                             x + w * px, y + h * (py + err))
            painter.setBrush(QColor("#3b2f5c"))
            painter.drawEllipse(QRectF(x + w * px - w * .022,
                                       y + h * py - h * .022,
                                       w * .045, h * .045))

    elif key == "bands":                       # a gel lane, glowing bands
        lane = box.adjusted(w * .14, h * .06, -w * .14, -h * .06)
        painter.setPen(Qt.NoPen)
        g = QLinearGradient(lane.topLeft(), lane.bottomLeft())
        g.setColorAt(0, QColor("#141b28"))
        g.setColorAt(1, QColor("#0a0f18"))
        painter.setBrush(g)
        painter.drawRoundedRect(lane, 4, 4)
        for ty, th, bright in ((.16, .055, 235), (.34, .040, 170),
                               (.52, .070, 255), (.72, .035, 140),
                               (.86, .045, 200)):
            halo = QColor(180, 255, 210, int(bright * .22))
            painter.setBrush(halo)
            painter.drawRoundedRect(
                QRectF(lane.x() + lane.width() * .10,
                       lane.y() + lane.height() * (ty - .02),
                       lane.width() * .80, lane.height() * (th + .04)), 3, 3)
            painter.setBrush(QColor(210, 255, 230, bright))
            painter.drawRoundedRect(
                QRectF(lane.x() + lane.width() * .14,
                       lane.y() + lane.height() * ty,
                       lane.width() * .72, lane.height() * th), 2, 2)

    elif key == "checklist":
        painter.setPen(QPen(QColor("#5a7fa8"), 1.5))
        for row in range(3):
            ty = y + h * (.26 + row * .24)
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(x + w * .14, ty - h * .075,
                                           w * .15, h * .15), 2, 2)
            painter.setPen(QPen(QColor("#3d9970"), 2.0))
            painter.drawLine(x + w * .17, ty, x + w * .21, ty + h * .045)
            painter.drawLine(x + w * .21, ty + h * .045, x + w * .27, ty - h * .05)
            painter.setPen(QPen(QColor(90, 110, 140, 140), 1.6))
            painter.drawLine(x + w * .36, ty, x + w * .88, ty)
            painter.setPen(QPen(QColor("#5a7fa8"), 1.5))

    elif key == "page":                        # a paper with an abstract
        sheet = QRectF(x + w * .20, y + h * .08, w * .60, h * .84)
        painter.setPen(QPen(QColor("#9fb4cc"), 1.3))
        painter.setBrush(QColor(255, 255, 255, 230))
        painter.drawRoundedRect(sheet, 3, 3)
        painter.setPen(QPen(QColor("#2f7ed8"), 2.0))
        painter.drawLine(sheet.x() + w * .06, sheet.y() + h * .14,
                         sheet.x() + w * .40, sheet.y() + h * .14)
        painter.setPen(QPen(QColor(120, 140, 165, 150), 1.3))
        for row in range(5):
            ty = sheet.y() + h * (.28 + row * .12)
            painter.drawLine(sheet.x() + w * .06, ty,
                             sheet.x() + w * (.52 if row == 4 else .48), ty)

    elif key == "graph":                       # a knowledge graph
        nodes = ((.50, .16, "#d0604a"), (.18, .46, "#4a7cc7"),
                 (.82, .44, "#3d9970"), (.32, .82, "#7b6bb0"),
                 (.70, .84, "#4a7cc7"))
        painter.setPen(QPen(QColor(120, 145, 175, 160), 1.3))
        for ax, ay, _ in nodes[1:]:
            painter.drawLine(x + w * .50, y + h * .16, x + w * ax, y + h * ay)
        painter.drawLine(x + w * .18, y + h * .46, x + w * .32, y + h * .82)
        painter.setPen(Qt.NoPen)
        for cx, cy, tint in nodes:
            painter.setBrush(QColor(tint))
            painter.drawEllipse(QRectF(x + w * cx - w * .065,
                                       y + h * cy - h * .065,
                                       w * .13, h * .13))

    elif key == "spark":                       # an assistant's reply
        bubble = QRectF(x + w * .08, y + h * .18, w * .66, h * .50)
        painter.setPen(QPen(QColor("#9fb4cc"), 1.3))
        painter.setBrush(QColor(255, 255, 255, 230))
        painter.drawRoundedRect(bubble, 7, 7)
        painter.setPen(QPen(QColor(120, 140, 165, 160), 1.4))
        for row in range(3):
            ty = bubble.y() + h * (.12 + row * .14)
            painter.drawLine(bubble.x() + w * .07, ty,
                             bubble.x() + w * (.50 if row == 2 else .56), ty)
        painter.setPen(QPen(QColor("#f0a500"), 2.0))
        sx, sy = x + w * .78, y + h * .74
        painter.drawLine(sx, sy - h * .12, sx, sy + h * .12)
        painter.drawLine(sx - w * .12, sy, sx + w * .12, sy)
        painter.drawLine(sx - w * .08, sy - h * .08, sx + w * .08, sy + h * .08)
        painter.drawLine(sx + w * .08, sy - h * .08, sx - w * .08, sy + h * .08)

    else:
        glyph(painter, key, box, colour, weight)
    painter.restore()


class TechniqueCard(QFrame):
    """One technique in the list: a picture, its name, and what it does.

    The picture is drawn from the category's own mark rather than fetched, so
    the list works with no network and nothing to download. A photograph would
    look better and would also be one more thing to ship, keep licensed and
    keep current.
    """

    def __init__(self, category, name, description, parent=None):
        super().__init__(parent)
        self.category = category
        self.mark = TECHNIQUE_MARK.get(name, category)
        self.photo = photo(TECHNIQUE_PHOTO[name]) if name in TECHNIQUE_PHOTO \
            else None
        self.setFixedHeight(106)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setStyleSheet("QFrame { background: transparent; border: none; }")
        self.hovered = False

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 16, 8)
        lay.setSpacing(14)

        self.thumb = QWidget()
        self.thumb.setFixedSize(132, 88)
        self.thumb.setAttribute(Qt.WA_TranslucentBackground, True)
        self.thumb.paintEvent = self._paint_thumb
        lay.addWidget(self.thumb)

        text = QVBoxLayout()
        text.setSpacing(3)
        text.setContentsMargins(0, 10, 0, 10)
        title = QLabel(name)
        title.setStyleSheet(
            f"color:{INK}; font-family:{FAMILY}; font-size:{SIZE['section']}px;"
            " font-weight:600; border:none; background:transparent;")
        blurb = QLabel(description)
        blurb.setWordWrap(True)
        blurb.setStyleSheet(
            f"color:{MUTED}; font-family:{FAMILY}; font-size:{SIZE['label']}px;"
            " border:none; background:transparent;")
        text.addWidget(title)
        text.addWidget(blurb)
        text.addStretch(1)
        lay.addLayout(text, 1)

        arrow = QLabel("›")
        arrow.setStyleSheet(
            f"color:{MUTED}; font-size:20px; border:none;"
            " background:transparent;")
        lay.addWidget(arrow)

    def enterEvent(self, _):
        self.hovered = True
        self.update()

    def leaveEvent(self, _):
        self.hovered = False
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(2, 2, -3, -5)
        frost(p, box, radius=13,
              alpha=196 if self.hovered else 170,
              border=190 if self.hovered else 150)
        if self.hovered:
            p.setPen(QPen(QColor(11, 99, 206, 110), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 13, 13)

    def _paint_thumb(self, _):
        p = QPainter(self.thumb)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.thumb.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.setClipPath(path)
        if self.photo is not None:
            # Cover, not stretch: a squashed helix looks worse than a cropped
            # one, and every thumbnail here is 600x416 against a wider tile.
            scaled = self.photo.scaled(
                int(r.width()), int(r.height()),
                Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x_off = (scaled.width() - r.width()) / 2
            y_off = (scaled.height() - r.height()) / 2
            p.drawPixmap(r, scaled, QRectF(x_off, y_off, r.width(), r.height()))
            # A faint wash so a dark photograph does not fight the pale page
            # it sits on, and a lit edge so the tile belongs to the glass.
            wash = QLinearGradient(r.topLeft(), r.bottomLeft())
            wash.setColorAt(0.0, QColor(255, 255, 255, 26))
            wash.setColorAt(1.0, QColor(10, 28, 56, 34))
            p.fillRect(r, wash)
            p.setPen(QPen(QColor(255, 255, 255, 120), 1.0))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), 10, 10)
            return
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, QColor(255, 255, 255, 215))
        g.setColorAt(1, QColor(226, 238, 252, 215))
        p.fillRect(r, g)
        p.setPen(QPen(QColor(255, 255, 255, 170), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), 10, 10)
        p.setPen(Qt.NoPen)
        # The picture fills its tile. At 42px these read as icons; the point
        # of drawing a real gel or a real heatmap is lost if it is a thumbnail
        # of a thumbnail.
        mark(p, self.mark, r.adjusted(9, 7, -9, -7), QColor(ACCENT), 2.0)


class CategoryPage(QWidget):
    """A category: its heading, and the list of what is inside it.

    This is the page that replaces a row of fourteen tabs. A list can hold
    forty entries and still be read; a tab row stops working at about six.
    """

    def __init__(self, key, title, techniques, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 20, 26, 20)
        outer.setSpacing(4)

        self.setAutoFillBackground(False)
        heading = QLabel(title)
        heading.setStyleSheet(
            f"color:{INK}; font-family:{FAMILY}; font-size:{SIZE['display']}px;"
            " font-weight:600;")
        outer.addWidget(heading)

        count = QLabel(f"{len(techniques)} techniques")
        count.setStyleSheet(
            f"color:{MUTED}; font-family:{FAMILY}; font-size:{SIZE['body']}px;")
        outer.addWidget(count)
        outer.addSpacing(14)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setStyleSheet("background:transparent;")
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(12)
        for index, (name, description) in enumerate(techniques):
            grid.addWidget(TechniqueCard(key, name, description),
                           index // 2, index % 2)
        grid.setRowStretch(grid.rowCount(), 1)
        area.setWidget(holder)
        outer.addWidget(area, 1)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        paint_backdrop(painter, QRectF(self.rect()))


class Prototype(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BIOINTELLIGENCE — proposed interface")
        self.resize(1440, 900)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.strip = Strip()
        root.addWidget(self.strip)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.rail = Rail()
        self.rail.chosen.connect(self.show_category)
        body.addWidget(self.rail)

        self.stack = QStackedWidget()
        self.pages = {}
        for key, short, full, techniques in CATEGORIES:
            page = CategoryPage(key, full, techniques)
            self.pages[key] = self.stack.count()
            self.stack.addWidget(page)
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)

    def show_category(self, key):
        if key in self.pages:
            self.stack.setCurrentIndex(self.pages[key])
            for item in CATEGORIES:
                if item[0] == key:
                    self.strip.crumb.setText(item[2])
                    break


def main():
    app = QApplication(sys.argv)
    base = QFont()
    base.setFamilies(FAMILY.split(", "))
    base.setPixelSize(SIZE["body"])
    app.setFont(base)

    window = Prototype()
    window.show()
    app.processEvents()

    if "--shots" in sys.argv:
        out = Path("/tmp/newui")
        out.mkdir(parents=True, exist_ok=True)
        for key, short, full, _ in CATEGORIES:
            window.show_category(key)
            window.rail.select(key)
            for _ in range(4):
                app.processEvents()
            window.grab().save(str(out / f"{key}.png"))
            print("shot:", full)

        # the editable Qt Designer file, through the project's own exporter
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from biointel import ui_blueprint
        text = ui_blueprint.export_page(window, "Proposed interface")
        target = Path(__file__).resolve().parent.parent / "biointel" / "ui"
        target.mkdir(parents=True, exist_ok=True)
        (target / "proposed_interface.ui").write_text(text, encoding="utf-8")
        print("wrote", target / "proposed_interface.ui")
        return 0
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
