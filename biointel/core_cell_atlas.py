"""Cell compartments, what is in them, and how to see them.

The existing 3D cell scene draws four spheres, writes an HTML file, opens
an external browser and loads Three.js from a content delivery network --
so it shows nothing offline, in an application whose whole premise is that
it works offline.

This is the data layer for a cell view that does not need any of that. Each
compartment carries what it does, the markers used to label it, the
molecular machinery a reader would expect to find there, and -- the part
that makes it more than a diagram -- the techniques in this build's
catalogue that actually visualise or measure it. Clicking a mitochondrion
and being told "TMRM, Seahorse, TEM" is the difference between a picture
and a research tool.

Geometry is illustrative. The positions below are drawn for legibility, not
from tomography, and `GEOMETRY_NOTE` says so wherever the view is shown.
Relative sizes are not to scale either: a ribosome drawn to scale against a
nucleus would be invisible.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Compartment:
    key: str
    name: str
    function: str
    markers: tuple
    residents: tuple
    seen_by: tuple          # technique names, matched against core_techniques
    note: str
    aliases: tuple = ()

    def as_row(self) -> dict:
        return {"compartment": self.name, "function": self.function,
                "markers": ", ".join(self.markers),
                "seen by": ", ".join(self.seen_by)}


_C = [
 ("plasma_membrane", "Plasma membrane",
  "The selective barrier and the signalling surface: every receptor a stimulus can reach is here or reached through it.",
  ("Na+/K+ ATPase", "pan-cadherin", "WGA lectin", "CellMask"),
  ("receptor tyrosine kinases", "G-protein coupled receptors", "ion channels",
   "integrins", "transporters", "lipid rafts", "glycocalyx"),
  ("Immunofluorescence (IF)", "Confocal microscopy", "Flow cytometry",
   "Surface plasmon resonance", "Atomic force microscopy"),
  "A stimulus that has no receptor here does nothing, whatever the pathway diagram shows. Receptor expression is cell-type specific and is the first thing to check.",
  ("cell membrane", "PM")),
 ("cytoplasm", "Cytoplasm",
  "The aqueous compartment where glycolysis, most signalling cascades and protein synthesis take place.",
  ("GAPDH", "beta-actin", "tubulin"),
  ("kinases and phosphatases", "second messengers", "the proteasome",
   "glycolytic enzymes", "free ribosomes", "chaperones"),
  ("Immunocytochemistry (ICC)", "Western blot", "Fluorescence correlation spectroscopy"),
  "Treated as well-mixed in most models and it is not: local concentration gradients and phase-separated condensates matter for signalling.",
  ("cytosol",)),
 ("nucleus", "Nucleus",
  "Holds the genome and is where transcription and its regulation happen.",
  ("DAPI", "Hoechst", "Lamin B1", "histone H3"),
  ("chromatin", "transcription factors", "RNA polymerase II",
   "the nucleolus", "spliceosome", "nuclear pore complexes"),
  ("Immunofluorescence (IF)", "Confocal microscopy", "ChIP-seq", "ATAC-seq",
   "Fluorescence in situ hybridisation", "Haematoxylin and eosin (H&E)"),
  "Translocation into the nucleus is the step most signalling diagrams draw and most experiments never measure; it needs fractionation or imaging, not a whole-cell blot.",
  ("nuclei",)),
 ("nuclear_envelope", "Nuclear envelope",
  "A double membrane continuous with the ER, perforated by nuclear pore complexes that gate what enters and leaves.",
  ("Lamin A/C", "Lamin B1", "nucleoporin (mAb414)", "emerin"),
  ("nuclear pore complexes", "importins and exportins", "nuclear lamina",
   "LINC complex"),
  ("Transmission electron microscopy (TEM)", "Immunofluorescence (IF)",
   "Super-resolution microscopy"),
  "Breaks down and reforms each mitosis, so envelope-dependent readouts vary with the cell cycle position of the population.",
  ("nuclear membrane",)),
 ("mitochondrion", "Mitochondria",
  "Oxidative phosphorylation, and the decision point for the intrinsic apoptosis pathway.",
  ("TOM20", "COX IV", "MitoTracker", "VDAC1", "HSP60"),
  ("the electron transport chain", "ATP synthase", "cytochrome c",
   "mitochondrial DNA", "BAX and BAK", "the permeability transition pore"),
  ("Mitochondrial membrane potential assay", "Seahorse extracellular flux analysis",
   "Transmission electron microscopy (TEM)", "Confocal microscopy", "ROS assay"),
  "A dynamic network, not discrete beans: fission and fusion change morphology within minutes of a stress, so a static image is a snapshot of a moving system.",
  ("mitochondria",)),
 ("endoplasmic_reticulum", "Endoplasmic reticulum",
  "Rough ER synthesises and folds secreted and membrane proteins; smooth ER handles lipid synthesis, detoxification and calcium storage.",
  ("calnexin", "PDI", "BiP/GRP78", "KDEL", "ER-Tracker"),
  ("ribosomes on the rough face", "chaperones", "the translocon",
   "SERCA calcium pumps", "cytochrome P450 enzymes"),
  ("Transmission electron microscopy (TEM)", "Immunofluorescence (IF)",
   "Confocal microscopy", "Nissl staining"),
  "Nissl substance in a neuron is rough ER, which is why a Nissl stain reports protein-synthetic capacity and why it is lost in chromatolysis.",
  ("ER", "rough ER", "smooth ER")),
 ("golgi", "Golgi apparatus",
  "Sorts, modifies and packages proteins from the ER, and is where most glycosylation is completed.",
  ("GM130", "giantin", "TGN46", "golgin-97"),
  ("glycosyltransferases", "COPI and COPII coats", "cargo receptors",
   "the trans-Golgi network"),
  ("Immunofluorescence (IF)", "Confocal microscopy",
   "Transmission electron microscopy (TEM)"),
  "Fragments on stress and in apoptosis, so Golgi morphology is a sensitive but non-specific stress readout.",
  ("Golgi", "Golgi complex")),
 ("lysosome", "Lysosomes",
  "Acidic degradative compartment and the endpoint of endocytosis and autophagy.",
  ("LAMP1", "LAMP2", "cathepsin D", "LysoTracker"),
  ("acid hydrolases", "the v-ATPase proton pump", "mTORC1 on the surface",
   "autophagosome fusion machinery"),
  ("Confocal microscopy", "Immunofluorescence (IF)", "Autophagy flux assay",
   "Transmission electron microscopy (TEM)"),
  "LysoTracker reports acidity, not lysosome number: a drug that raises lysosomal pH reduces the signal without removing a single lysosome.",
  ("lysosomes",)),
 ("endosome", "Endosomes",
  "The sorting network that takes up material from the surface and decides between recycling and degradation.",
  ("EEA1 for early", "Rab5", "Rab7 for late", "Rab11 for recycling"),
  ("Rab GTPases", "ESCRT machinery", "internalised receptors",
   "intraluminal vesicles"),
  ("Confocal microscopy", "Immunofluorescence (IF)", "Live-cell imaging"),
  "Receptor internalisation is signalling, not termination of it: several receptors signal from the endosome after uptake.",
  ("endosomes", "early endosome", "late endosome")),
 ("peroxisome", "Peroxisomes",
  "Beta-oxidation of very long chain fatty acids and hydrogen peroxide metabolism.",
  ("catalase", "PMP70", "PEX14"),
  ("catalase", "acyl-CoA oxidase", "peroxins", "plasmalogen synthesis enzymes"),
  ("Immunofluorescence (IF)", "Confocal microscopy",
   "Transmission electron microscopy (TEM)"),
  "Small and easily mistaken for lysosomes at light resolution; they need a marker, not morphology.",
  ("peroxisomes",)),
 ("ribosome", "Ribosomes",
  "Translate mRNA into protein, free in the cytosol or bound to the rough ER.",
  ("RPS6", "RPL26", "puromycin incorporation"),
  ("the 40S and 60S subunits", "elongation factors", "nascent chains",
   "polysomes"),
  ("Transmission electron microscopy (TEM)", "Nissl staining",
   "Mass spectrometry proteomics"),
  "Far too small to resolve individually by light microscopy; a 'ribosome stain' is reporting RNA density, as Nissl does.",
  ("ribosomes", "polysome")),
 ("cytoskeleton", "Cytoskeleton",
  "Actin, microtubules and intermediate filaments: shape, transport, division and mechanical sensing.",
  ("phalloidin for F-actin", "alpha-tubulin", "vimentin", "GFAP in astrocytes"),
  ("actin filaments", "microtubules and their motors",
   "intermediate filaments", "Rho GTPases", "focal adhesion complexes"),
  ("Immunofluorescence (IF)", "Confocal microscopy", "Super-resolution microscopy",
   "Atomic force microscopy", "Live-cell imaging"),
  "Phalloidin binds filamentous actin only, so a drop in signal can mean depolymerisation rather than less actin.",
  ("actin", "microtubules", "intermediate filaments")),
 ("vesicle", "Transport vesicles",
  "Carry cargo between compartments and to the surface for secretion.",
  ("clathrin", "caveolin-1", "VAMP2", "synaptophysin at synapses"),
  ("coat proteins", "SNARE complexes", "Rab GTPases", "secretory cargo"),
  ("Live-cell imaging", "Transmission electron microscopy (TEM)",
   "Confocal microscopy", "Forster resonance energy transfer (FRET)"),
  "Fast-moving and short-lived: fixation captures a distribution that may not represent any instant of the living cell.",
  ("vesicles", "secretory vesicles")),
 ("cell_junction", "Cell junctions",
  "Tight junctions seal the paracellular route; adherens junctions and desmosomes hold cells together; gap junctions couple them.",
  ("ZO-1", "occludin", "claudin", "E-cadherin", "connexin-43"),
  ("tight junction strands", "cadherin-catenin complexes",
   "desmosomal cadherins", "connexin hemichannels"),
  ("Immunofluorescence (IF)", "Confocal microscopy",
   "Transmission electron microscopy (TEM)"),
  "Only form in polarised, confluent culture. Barrier experiments on subconfluent cells measure nothing, which is why Caco-2 needs weeks post-confluence.",
  ("tight junction", "junctions")),
 ("ecm", "Extracellular matrix",
  "The structural and signalling environment outside the cell: stiffness, composition and ligands all feed back into the cell.",
  ("collagen I and IV", "fibronectin", "laminin"),
  ("collagens", "fibronectin", "laminin", "proteoglycans",
   "matrix metalloproteinases"),
  ("Masson's trichrome", "Picrosirius red", "Immunohistochemistry (IHC)",
   "Atomic force microscopy", "Scanning electron microscopy (SEM)"),
  "Tissue culture plastic is of the order of a gigapascal and most tissue is kilopascals, so stiffness-sensitive behaviour in 2D culture is not physiological.",
  ("extracellular matrix", "matrix")),
 ("nucleolus", "Nucleolus",
  "Ribosome biogenesis: rDNA transcription and subunit assembly.",
  ("nucleolin", "fibrillarin", "UBF"),
  ("rDNA repeats", "RNA polymerase I", "pre-ribosomal particles"),
  ("Haematoxylin and eosin (H&E)", "Immunofluorescence (IF)",
   "Transmission electron microscopy (TEM)"),
  "Enlarges with growth signalling and disassembles under stress, so nucleolar size is a fast and crude readout of both.",
  ("nucleoli",)),
 ("autophagosome", "Autophagosomes",
  "Double-membrane vesicles that engulf cytoplasmic contents for lysosomal degradation.",
  ("LC3-II", "p62/SQSTM1", "ATG5"),
  ("LC3 lipidation machinery", "cargo receptors", "sequestered organelles"),
  ("Autophagy flux assay", "Confocal microscopy",
   "Transmission electron microscopy (TEM)", "Western blot"),
  "A count of LC3 puncta is ambiguous on its own: they accumulate both when autophagy rises and when degradation is blocked. Flux needs a lysosomal inhibitor arm.",
  ("autophagosome",)),
 ("centrosome", "Centrosome",
  "The main microtubule organising centre; duplicates once per cell cycle and forms the spindle poles.",
  ("gamma-tubulin", "pericentrin", "centrin"),
  ("centrioles", "pericentriolar material", "gamma-tubulin ring complexes"),
  ("Immunofluorescence (IF)", "Super-resolution microscopy",
   "Transmission electron microscopy (TEM)"),
  "Amplification is common in tumour lines, so centrosome number in a cancer line is not a normal baseline.",
  ("centrosomes", "MTOC")),
]

COMPARTMENTS: dict[str, Compartment] = {}
for _k, _n, _f, _m, _r, _s, _note, *_rest in _C:
    _al = _rest[0] if _rest else ()
    COMPARTMENTS[_k] = Compartment(key=_k, name=_n, function=_f, markers=tuple(_m),
                                   residents=tuple(_r), seen_by=tuple(_s),
                                   note=_note, aliases=tuple(_al))


@dataclass(frozen=True)
class Shape:
    """One drawn element. Coordinates are in a 0-1000 by 0-700 scene box.

    `z` and `rz` are used only by the 3D view and default to a flat slice,
    so every 2D shape stays valid without being rewritten. Depth is in the
    same units as x and y, measured from the middle of the scene.
    """
    compartment: str
    kind: str                # ellipse | path | line | blob
    x: float = 0
    y: float = 0
    rx: float = 0
    ry: float = 0
    points: tuple = ()
    rotation: float = 0
    z: float = 0
    rz: float = 0            # 0 means "use the smaller of rx and ry"


@dataclass(frozen=True)
class Morphology:
    key: str
    name: str
    description: str
    shapes: tuple
    absent: tuple = ()       # compartments this cell type does not display
    note: str = ""


def _generic_shapes():
    return (
        Shape("ecm", "ellipse", 500, 350, 480, 330),
        Shape("plasma_membrane", "ellipse", 500, 350, 420, 275),
        Shape("cytoplasm", "ellipse", 500, 350, 405, 262),
        Shape("nucleus", "ellipse", 470, 330, 150, 118),
        Shape("nuclear_envelope", "ellipse", 470, 330, 157, 125),
        Shape("nucleolus", "ellipse", 440, 315, 42, 34),
        Shape("mitochondrion", "ellipse", 760, 250, 58, 27, rotation=-25, z=60),
        Shape("mitochondrion", "ellipse", 250, 510, 56, 26, rotation=18, z=-70),
        Shape("mitochondrion", "ellipse", 730, 470, 54, 25, rotation=40, z=35),
        Shape("endoplasmic_reticulum", "blob", 640, 390, 130, 90, z=-40),
        Shape("golgi", "blob", 330, 195, 105, 52, z=50),
        Shape("lysosome", "ellipse", 195, 330, 34, 34, z=-55),
        Shape("lysosome", "ellipse", 820, 370, 30, 30, z=80),
        Shape("endosome", "ellipse", 690, 165, 32, 32, z=-30),
        Shape("peroxisome", "ellipse", 300, 430, 22, 22, z=65),
        Shape("autophagosome", "ellipse", 600, 545, 34, 34, z=-60),
        Shape("centrosome", "ellipse", 360, 265, 16, 16, z=25),
        Shape("vesicle", "ellipse", 860, 300, 15, 15, z=-45),
        Shape("vesicle", "ellipse", 165, 420, 14, 14, z=70),
        Shape("vesicle", "ellipse", 560, 150, 13, 13, z=-85),
        Shape("ribosome", "ellipse", 880, 420, 9, 9, z=40),
        Shape("ribosome", "ellipse", 905, 400, 9, 9, z=-20),
        Shape("ribosome", "ellipse", 150, 250, 9, 9, z=55),
        Shape("cytoskeleton", "line", points=((150, 480), (850, 230))),
        Shape("cytoskeleton", "line", points=((180, 230), (840, 490))),
        Shape("cytoskeleton", "line", points=((500, 90), (500, 610))),
        Shape("cell_junction", "ellipse", 920, 350, 20, 56),
        Shape("cell_junction", "ellipse", 80, 350, 20, 56),
    )


def _neuron_shapes():
    base = [s for s in _generic_shapes()
            if s.compartment not in ("cell_junction", "ecm")]
    moved = []
    for s in base:
        if s.compartment in ("plasma_membrane", "cytoplasm"):
            moved.append(Shape(s.compartment, "ellipse", 400, 350,
                               s.rx * 0.5, s.ry * 0.75))
        elif s.compartment in ("nucleus", "nuclear_envelope", "nucleolus"):
            moved.append(Shape(s.compartment, "ellipse", 390, 345,
                               s.rx * 0.62, s.ry * 0.62))
        elif s.x > 600:
            moved.append(Shape(s.compartment, s.kind, s.x - 330, s.y,
                               s.rx, s.ry, s.points, s.rotation))
        else:
            moved.append(Shape(s.compartment, s.kind, s.x * 0.78 + 80, s.y,
                               s.rx * 0.8, s.ry * 0.8, s.points, s.rotation))
    moved += [
        Shape("cytoskeleton", "line", points=((600, 350), (980, 300))),
        Shape("cytoskeleton", "line", points=((600, 350), (980, 420))),
        Shape("plasma_membrane", "line", points=((590, 330), (980, 290))),
        Shape("plasma_membrane", "line", points=((590, 370), (980, 440))),
        Shape("plasma_membrane", "line", points=((250, 220), (120, 90))),
        Shape("plasma_membrane", "line", points=((250, 480), (120, 610))),
        Shape("vesicle", "ellipse", 900, 310, 12, 12),
        Shape("vesicle", "ellipse", 930, 405, 12, 12),
    ]
    return tuple(moved)


def _epithelial_shapes():
    base = []
    for s in _generic_shapes():
        if s.compartment == "ecm":
            continue
        if s.compartment in ("plasma_membrane", "cytoplasm"):
            base.append(Shape(s.compartment, "ellipse", 500, 350,
                              s.rx * 0.62, s.ry * 1.05))
        elif s.compartment in ("nucleus", "nuclear_envelope", "nucleolus"):
            base.append(Shape(s.compartment, "ellipse", 490, 470,
                              s.rx * 0.75, s.ry * 0.8))
        else:
            base.append(Shape(s.compartment, s.kind,
                              500 + (s.x - 500) * 0.55, s.y,
                              s.rx * 0.85, s.ry * 0.85, s.points, s.rotation))
    base += [
        Shape("cell_junction", "line", points=((240, 130), (760, 130))),
        Shape("cell_junction", "ellipse", 245, 150, 18, 26),
        Shape("cell_junction", "ellipse", 755, 150, 18, 26),
        Shape("ecm", "line", points=((200, 640), (800, 640))),
    ]
    return tuple(base)


MORPHOLOGIES: dict[str, Morphology] = {
    "generic": Morphology(
        "generic", "Generic mammalian cell",
        "The textbook layout: one nucleus, organelles distributed through the cytoplasm.",
        _generic_shapes(),
        note="No real cell looks like this. It is a legend for the compartments, "
             "drawn so each is visible and labelled."),
    "neuron": Morphology(
        "neuron", "Neuron",
        "Soma with dendrites and a single axon; almost all organelles are in the soma.",
        _neuron_shapes(),
        absent=("cell_junction",),
        note="Mitochondria and ER extend far into processes in a real neuron, "
             "and the axon can be orders of magnitude longer than drawn here."),
    "epithelial": Morphology(
        "epithelial", "Polarised epithelial cell",
        "Columnar and polarised: junctions at the apical surface, nucleus basal, matrix below.",
        _epithelial_shapes(),
        note="Polarity is the point of this cell type and it only appears in "
             "confluent culture on a permeable support, not in a subconfluent dish."),
}

GEOMETRY_NOTE = (
    "Illustrative geometry. Positions are drawn for legibility and are not a "
    "tomographic reconstruction; relative sizes are not to scale, because a "
    "ribosome drawn to scale beside a nucleus would be smaller than one pixel.")

#: Fill, stroke for each compartment, in both themes.
PALETTE = {
    "ecm":                   ("#e9eef2", "#b9c6d0"),
    "plasma_membrane":       ("#cdeef8", "#2596be"),
    "cytoplasm":             ("#f2fbfe", "#bfe3f0"),
    "nucleus":               ("#d9d2f3", "#6c58b6"),
    "nuclear_envelope":      ("none", "#8a77cf"),
    "nucleolus":             ("#b9aae6", "#5a469f"),
    "mitochondrion":         ("#f8d7a8", "#c97f1f"),
    "endoplasmic_reticulum": ("#bfe0f5", "#2f7fb5"),
    "golgi":                 ("#bfe9d6", "#2e9972"),
    "lysosome":              ("#f6c7c7", "#b64a4a"),
    "endosome":              ("#f3d9f0", "#9a52a0"),
    "peroxisome":            ("#d8eec0", "#6a9a35"),
    "ribosome":              ("#8f7f6a", "#5e5346"),
    "cytoskeleton":          ("none", "#8aa0ad"),
    "vesicle":               ("#ffeeba", "#c9a227"),
    "cell_junction":         ("#ffd9c4", "#c86a2e"),
    "autophagosome":         ("#d6d6f5", "#5a5ab4"),
    "centrosome":            ("#cfcfcf", "#6b6b6b"),
}

DARK_PALETTE = {
    "ecm":                   ("#14222e", "#2b3f4f"),
    "plasma_membrane":       ("#10384a", "#3fc1e6"),
    "cytoplasm":             ("#0c2433", "#1c4257"),
    "nucleus":               ("#2b2456", "#9f8ce8"),
    "nuclear_envelope":      ("none", "#b3a3f0"),
    "nucleolus":             ("#3b327a", "#b7a7f5"),
    "mitochondrion":         ("#4a3516", "#f0ae55"),
    "endoplasmic_reticulum": ("#17364b", "#5fb2e0"),
    "golgi":                 ("#133d31", "#4fd4a2"),
    "lysosome":              ("#44201f", "#e9807f"),
    "endosome":              ("#3a1f3c", "#d08ad6"),
    "peroxisome":            ("#2a3a18", "#a7d667"),
    "ribosome":              ("#3a332b", "#b3a18a"),
    "cytoskeleton":          ("none", "#55707f"),
    "vesicle":               ("#44391a", "#f0d264"),
    "cell_junction":         ("#432414", "#f09355"),
    "autophagosome":         ("#2a2a52", "#9a9ae8"),
    "centrosome":            ("#33383b", "#a9b2b8"),
}


def get_compartment(name: str) -> Compartment | None:
    key = str(name or "").strip().lower().replace(" ", "_")
    if key in COMPARTMENTS:
        return COMPARTMENTS[key]
    plain = str(name or "").strip().lower()
    for compartment in COMPARTMENTS.values():
        if plain == compartment.name.lower() or \
                plain in (a.lower() for a in compartment.aliases):
            return compartment
    return None


def get_morphology(name: str) -> Morphology:
    key = str(name or "generic").strip().lower()
    if key not in MORPHOLOGIES:
        raise ValueError(
            f"{name!r} is not a cell morphology here. Available: "
            f"{', '.join(sorted(MORPHOLOGIES))}")
    return MORPHOLOGIES[key]


def compartments_in(morphology: str = "generic") -> list[Compartment]:
    shape_set = get_morphology(morphology)
    keys = []
    for shape in shape_set.shapes:
        if shape.compartment not in keys:
            keys.append(shape.compartment)
    return [COMPARTMENTS[k] for k in keys if k in COMPARTMENTS]


def techniques_for(compartment: str) -> list[dict]:
    """The catalogue entries that actually visualise this compartment.

    Looked up live, so a technique added to the catalogue appears here
    without this file changing. A name that does not resolve is reported
    rather than dropped, because a silent miss would make the list look
    shorter than the data.
    """
    from . import core_techniques

    found = get_compartment(compartment)
    if found is None:
        raise ValueError(f"{compartment!r} is not a compartment in this atlas.")
    rows = []
    for name in found.seen_by:
        technique = core_techniques.get(name)
        if technique is None:
            rows.append({"technique": name, "in_catalogue": False,
                         "measures": "", "limitation": ""})
            continue
        rows.append({"technique": technique.name, "in_catalogue": True,
                     "measures": technique.measures,
                     "limitation": technique.limitation})
    return rows


def to_svg(morphology: str = "generic", dark: bool = False,
           width: int = 1000, height: int = 700, labels: bool = True) -> str:
    """The same scene as a standalone SVG, for export.

    Written here rather than in the panel so the export and the on-screen
    drawing come from one description of the cell; two descriptions drift.
    """
    shape_set = get_morphology(morphology)
    palette = DARK_PALETTE if dark else PALETTE
    background = "#0b1f2e" if dark else "#ffffff"
    text = "#e6f3fa" if dark else "#12232e"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 700" '
             f'width="{width}" height="{height}" role="img" '
             f'aria-label="{shape_set.name}">',
             f'<rect width="1000" height="700" fill="{background}"/>']
    for shape in shape_set.shapes:
        fill, stroke = palette.get(shape.compartment, ("#cccccc", "#666666"))
        if shape.kind == "ellipse":
            transform = (f' transform="rotate({shape.rotation} {shape.x} {shape.y})"'
                         if shape.rotation else "")
            parts.append(
                f'<ellipse cx="{shape.x}" cy="{shape.y}" rx="{shape.rx}" '
                f'ry="{shape.ry}" fill="{fill}" stroke="{stroke}" '
                f'stroke-width="2"{transform}/>')
        elif shape.kind == "line" and shape.points:
            (x1, y1), (x2, y2) = shape.points[0], shape.points[-1]
            parts.append(
                f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                f'stroke="{stroke}" stroke-width="2" opacity="0.7"/>')
        elif shape.kind == "blob":
            parts.append(_blob_svg(shape, fill, stroke))
    if labels:
        # Compartments that enclose the others are labelled at the edge, and
        # the two that are implied by what surrounds them are not labelled at
        # all: their text landed on top of the organelles inside them.
        edge = {"ecm": (500, 24), "plasma_membrane": (500, 62)}
        silent = {"cytoplasm", "nuclear_envelope"}
        placed = []
        for compartment in compartments_in(morphology):
            if compartment.key in silent:
                continue
            if compartment.key in edge:
                x, y = edge[compartment.key]
            else:
                anchor = next((s for s in shape_set.shapes
                               if s.compartment == compartment.key
                               and s.kind != "line"), None)
                if anchor is not None:
                    x, y = anchor.x, anchor.y - anchor.ry - 7
                else:
                    # Drawn only as lines -- the cytoskeleton. Label it at
                    # the midpoint of its first line rather than leaving the
                    # one compartment in the scene without a name.
                    line = next((s for s in shape_set.shapes
                                 if s.compartment == compartment.key
                                 and s.points), None)
                    if line is None:
                        continue
                    (x1, y1), (x2, y2) = line.points[0], line.points[-1]
                    x, y = (x1 + x2) / 2 + 90, (y1 + y2) / 2 - 10
                # Nudge off anything already written at nearly this spot.
                while any(abs(x - px) < 110 and abs(y - py) < 15
                          for px, py in placed):
                    y -= 15
            placed.append((x, y))
            parts.append(
                f'<text x="{x}" y="{y}" '
                f'fill="{text}" font-size="13" font-family="sans-serif" '
                f'text-anchor="middle">{compartment.name}</text>')
    parts.append(f'<text x="14" y="688" fill="{text}" font-size="11" '
                 f'font-family="sans-serif" opacity="0.75">'
                 f'{shape_set.name} &#183; illustrative geometry, not to scale</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def _blob_svg(shape, fill, stroke):
    """A lobed outline for the ER and Golgi, which are not ellipses."""
    x, y, rx, ry = shape.x, shape.y, shape.rx, shape.ry
    lobes = []
    for i in range(4):
        offset = (i - 1.5) * ry * 0.42
        lobes.append(
            f'<ellipse cx="{x}" cy="{y + offset}" rx="{rx * (1 - abs(i - 1.5) * 0.14)}" '
            f'ry="{ry * 0.22}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
    return "".join(lobes)
