"""Build the image sourcing worklist: what pictures BIOINTELLIGENCE needs.

The point of this file is to turn 362 interface items into the smallest honest
number of photographs somebody has to go and find. Most items share a subject --
seventeen single-cell methods all want a picture of a microfluidics chip -- so
the worklist is organised by subject, with the items each subject covers listed
beside it.

Nothing here asserts that a photograph exists or what its licence is. It says
what the picture has to show and where to look. The licence is read on the
source page at the time the picture is taken, and recorded in the sheet.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from biointel import ui_image_terms as T   # noqa: E402

#: Terms that are the same picture. Keeps anybody from being sent to find two
#: photographs of one thing.
MERGE = {
    "chromatin nucleosome": "chromatin nucleosome structure",
    "protein tertiary structure ribbon": "protein tertiary structure model",
    "protein folding structure model": "protein tertiary structure model",
    "scientific journals shelf": "scientific journals library",
    "scientific library journals": "scientific journals library",
    "scientific data archive": "data archive server",
    "flow cytometer instrument": "flow cytometer laboratory",
    "CRISPR Cas9": "CRISPR Cas9 gene editing",
    "cloud computing data centre": "data centre server room",
    "molecular dynamics simulation supercomputer": "molecular dynamics simulation",
    "bacterial culture plate colonies": "bacterial colonies agar plate",
    "scientific poster figure": "scientific poster presentation",
    "computer workstation laboratory": "laboratory computer workstation",
    "computational biology workstation": "laboratory computer workstation",
    "laboratory notebook record": "laboratory notebook writing",
    "statistics notebook calculation": "laboratory notebook statistics",
    "phylogenetic tree diagram": "phylogenetic tree",
    "computer security padlock": "computer security server",
    "computer server rack research": "server rack network",
    "network server connection": "server rack network",
    "server hard disk array": "database server storage",
    "DNA sequencing laboratory": "DNA sequencer Illumina instrument",
    "next generation sequencing flow cell": "DNA sequencer Illumina instrument",
    "RNA sequencing laboratory": "DNA sequencer Illumina instrument",
    "software testing screen": "software interface screen",
    "fluorescence microscope laboratory": "confocal laser scanning microscope",
    "confocal microscope three dimensional": "confocal laser scanning microscope",
    "protein purification chromatography column":
        "high performance liquid chromatography instrument",
    "liquid chromatography mass spectrometry instrument":
        "high performance liquid chromatography instrument",
    "cell membrane receptor": "cell membrane lipid bilayer",
    "PCR thermal cycler laboratory": "real-time PCR thermal cycler",
    "histology slide scanner": "histology stained tissue section",
    "tissue section micrograph": "histology stained tissue section",
    "ELISA microplate reader": "microplate ELISA assay",
    "pharmacology laboratory pipette assay": "microplate ELISA assay",
}

#: What each picture has to show, and what to type into a search.
#: (file stem, what the photograph must show, search terms, where to look)
BRIEF: dict[str, tuple[str, str, str, str]] = {
    "molecular biology laboratory bench": (
        "lab-bench", "A working molecular biology bench: pipettes, racks, tubes, a "
        "centrifuge. People optional, faces not needed.",
        "molecular biology laboratory bench | research laboratory workbench",
        "Wikimedia Commons; NIH Image Gallery (public domain)"),
    "laboratory computer workstation": (
        "workstation", "A desktop computer on a lab bench showing data or a "
        "analysis screen. Not a stock office desk.",
        "bioinformatics workstation | laboratory computer analysis",
        "Wikimedia Commons; EMBL-EBI media"),
    "scientific journals library": (
        "journals", "Bound scientific journals on shelves, or an open journal "
        "page. Must read as scientific literature, not a general library.",
        "scientific journals shelf | academic journal volumes",
        "Wikimedia Commons"),
    "database server storage": (
        "storage", "A disk array or storage rack. Hardware, not a cloud icon.",
        "disk array storage server | hard drive array rack",
        "Wikimedia Commons"),
    "DNA double helix model": (
        "dna-helix", "A physical or rendered DNA double helix. Prefer a real "
        "ball-and-stick model photographed on a bench.",
        "DNA double helix model | DNA molecular model",
        "Wikimedia Commons; NIH Image Gallery"),
    "laboratory training students": (
        "training", "People being taught at a lab bench or a whiteboard. Backs "
        "of heads are fine; avoid identifiable faces.",
        "laboratory training students | science teaching laboratory",
        "Wikimedia Commons; NIH"),
    "DNA sequence chromatogram": (
        "chromatogram", "A real Sanger sequencing trace: four coloured peaks "
        "along a baseline, with base calls.",
        "Sanger sequencing chromatogram | DNA sequencing trace electropherogram",
        "Wikimedia Commons"),
    "sequence alignment screen": (
        "alignment", "A multiple sequence alignment on screen, coloured by "
        "residue, with conservation visible.",
        "multiple sequence alignment | Clustal alignment screenshot",
        "Wikimedia Commons; EBI training material"),
    "phylogenetic tree": (
        "phylo-tree", "A phylogenetic tree with labelled tips and branch "
        "lengths. A real published tree, not a clip-art diagram.",
        "phylogenetic tree | cladogram molecular phylogeny",
        "Wikimedia Commons"),
    "protein domain structure": (
        "domains", "A domain architecture diagram, or a structure coloured by "
        "domain.",
        "protein domain architecture | Pfam domain diagram",
        "Wikimedia Commons; InterPro (CC0)"),
    "DNA sequencer Illumina instrument": (
        "sequencer", "A benchtop next-generation sequencer, or a loaded flow "
        "cell. The instrument itself, not a marketing render.",
        "DNA sequencer instrument | next generation sequencing flow cell",
        "Wikimedia Commons"),
    "chromatin nucleosome structure": (
        "chromatin", "A nucleosome structure, or chromatin fibre. DNA wrapped "
        "around a histone core must be readable.",
        "nucleosome structure | chromatin fibre histone",
        "Wikimedia Commons; RCSB PDB (CC0)"),
    "CRISPR Cas9 gene editing": (
        "crispr", "Cas9 bound to guide RNA and DNA, as a structure or a clear "
        "mechanism figure.",
        "CRISPR Cas9 structure | Cas9 guide RNA complex",
        "Wikimedia Commons; RCSB PDB (CC0)"),
    "bacterial colonies agar plate": (
        "agar-plate", "Discrete bacterial colonies on an agar plate, "
        "photographed from above.",
        "bacterial colonies agar plate | petri dish colonies",
        "Wikimedia Commons; CDC PHIL (public domain)"),
    "population genetics human diversity": (
        "popgen", "A population structure plot (PCA or admixture bars), or a "
        "haplotype map. Data, not a crowd photo.",
        "population structure PCA genetics | admixture plot population",
        "Wikimedia Commons"),
    "SDS-PAGE protein gel": (
        "sds-page", "A stained SDS-PAGE gel: lanes, a ladder, discrete bands.",
        "SDS-PAGE gel protein | Coomassie stained polyacrylamide gel",
        "Wikimedia Commons"),
    "antibody structure immunoglobulin": (
        "antibody", "An IgG structure or a clear antibody schematic with the "
        "Y shape, heavy and light chains visible.",
        "immunoglobulin G structure | antibody IgG molecular model",
        "Wikimedia Commons; RCSB PDB (CC0)"),
    "protein tertiary structure model": (
        "protein-fold", "A protein cartoon/ribbon rendering: helices and "
        "sheets clearly distinguishable.",
        "protein tertiary structure ribbon | protein cartoon representation",
        "Wikimedia Commons; RCSB PDB (CC0); AlphaFold DB (CC BY 4.0)"),
    "lymphocyte immune cell micrograph": (
        "lymphocyte", "A stained blood smear or a micrograph of lymphocytes/"
        "macrophages. A real micrograph.",
        "lymphocyte micrograph | blood smear white blood cells",
        "Wikimedia Commons; NIAID Flickr (CC BY 2.0)"),
    "protein crystal X-ray diffraction": (
        "crystal", "Protein crystals under a microscope, or a diffraction "
        "pattern.",
        "protein crystals microscope | X-ray diffraction pattern protein",
        "Wikimedia Commons"),
    "enzyme active site ligand": (
        "active-site", "A ligand bound in a binding pocket, surface or "
        "stick representation, interactions visible.",
        "enzyme active site ligand bound | protein ligand binding pocket",
        "Wikimedia Commons; RCSB PDB (CC0)"),
    "molecular dynamics simulation": (
        "md-sim", "A solvated simulation box, or an MD trajectory snapshot "
        "with water and ions.",
        "molecular dynamics simulation box water | solvated protein simulation",
        "Wikimedia Commons"),
    "chemistry laboratory glassware": (
        "glassware", "Chemistry glassware in use: flasks, condenser, stirrer. "
        "A real bench, not a stock arrangement.",
        "chemistry laboratory glassware | organic synthesis apparatus",
        "Wikimedia Commons"),
    "pharmaceutical tablets laboratory": (
        "pharma", "Tablets/capsules, or a pharmacology bench. Avoid branded "
        "packaging.",
        "pharmaceutical tablets laboratory | drug formulation research",
        "Wikimedia Commons"),
    "cell membrane lipid bilayer": (
        "membrane", "A lipid bilayer with an embedded membrane protein, as a "
        "structure or a clear figure.",
        "lipid bilayer membrane protein | cell membrane structure model",
        "Wikimedia Commons; RCSB PDB (CC0)"),
    "single cell microfluidics chip": (
        "microfluidics", "A microfluidic chip with channels and droplets, or a "
        "single-cell partitioning device.",
        "microfluidic chip droplet | single cell microfluidics device",
        "Wikimedia Commons"),
    "mass spectrometer laboratory": (
        "mass-spec", "A mass spectrometer in a laboratory. The instrument, "
        "not a spectrum.",
        "mass spectrometer laboratory instrument | Orbitrap mass spectrometer",
        "Wikimedia Commons"),
    "high performance liquid chromatography instrument": (
        "hplc", "An HPLC/FPLC stack with columns and pumps.",
        "HPLC instrument laboratory | liquid chromatography system",
        "Wikimedia Commons"),
    "metabolic pathway chart": (
        "pathway", "A metabolic pathway map with metabolites and enzymes. "
        "Must be legible at thumbnail size.",
        "metabolic pathway map | glycolysis pathway diagram",
        "Wikimedia Commons; Reactome (CC0 data); WikiPathways (CC0)"),
    "fluorescence micrograph cells": (
        "fluor-cells", "A fluorescence micrograph of cultured cells: stained "
        "nuclei plus one or two other channels.",
        "fluorescence microscopy cells nuclei | immunofluorescence cultured cells",
        "Wikimedia Commons; NIH Image Gallery; Cell Image Library"),
    "neuron micrograph stained": (
        "neuron", "A stained neuron with visible dendrites — Golgi, or "
        "fluorescent labelling.",
        "neuron Golgi stain micrograph | labelled neuron dendrites microscopy",
        "Wikimedia Commons; NIH"),
    "histology stained tissue section": (
        "histology", "An H&E or IHC tissue section at a magnification where "
        "cells and structure are both visible.",
        "H&E stained tissue section | immunohistochemistry tissue micrograph",
        "Wikimedia Commons; NIH"),
    "confocal laser scanning microscope": (
        "confocal", "A confocal or research fluorescence microscope, whole "
        "instrument with its optics visible.",
        "confocal laser scanning microscope | research fluorescence microscope",
        "Wikimedia Commons"),
    "live cell imaging incubator microscope": (
        "live-imaging", "A microscope with a stage-top incubator or an "
        "environmental chamber.",
        "live cell imaging incubator microscope | stage top incubator microscopy",
        "Wikimedia Commons"),
    "flow cytometer laboratory": (
        "cytometer", "A flow cytometer or cell sorter, the instrument with its "
        "fluidics or sample loader visible.",
        "flow cytometer instrument | fluorescence activated cell sorter",
        "Wikimedia Commons"),
    "microplate ELISA assay": (
        "microplate", "A 96-well plate with a colour gradient across wells, or "
        "a plate reader with a plate loaded.",
        "ELISA 96 well plate colour | microplate reader laboratory",
        "Wikimedia Commons"),
    "laboratory notebook statistics": (
        "stats", "Statistical output or plots on paper or screen: a fit with "
        "residuals, a boxplot, a model summary.",
        "statistical analysis plot | regression residual plot",
        "Wikimedia Commons"),
    "laboratory experiment planning": (
        "planning", "An experimental design laid out: a plate map, a "
        "randomisation sheet, a protocol being planned.",
        "experimental design plate map | randomisation scheme experiment",
        "Wikimedia Commons"),
    "laboratory notebook writing": (
        "notebook", "A laboratory notebook being written in, with real "
        "handwritten entries.",
        "laboratory notebook handwritten | lab book research notes",
        "Wikimedia Commons"),
    "laboratory automation robot": (
        "automation", "A liquid-handling robot or an automated plate handler "
        "in a lab.",
        "liquid handling robot laboratory | laboratory automation platform",
        "Wikimedia Commons"),
    "mathematical equations blackboard": (
        "equations", "Differential equations written on a blackboard or "
        "whiteboard. Real equations, legible.",
        "differential equations blackboard | mathematical model whiteboard",
        "Wikimedia Commons"),
    "cell culture flask": (
        "culture-flask", "Culture flasks or plates with medium, in a hood or "
        "on a bench.",
        "cell culture flask medium | tissue culture laboratory flasks",
        "Wikimedia Commons"),
    "eukaryotic cell organelles": (
        "cell-diagram", "A eukaryotic cell with labelled organelles, or an "
        "electron micrograph where organelles are identifiable.",
        "eukaryotic cell organelles diagram | cell transmission electron micrograph",
        "Wikimedia Commons"),
    "bioreactor fermenter": (
        "bioreactor", "A stirred-tank bioreactor or fermenter with its control "
        "unit.",
        "bioreactor fermenter laboratory | stirred tank bioreactor",
        "Wikimedia Commons"),
    "natural product chemistry": (
        "natural-product", "A natural-product extraction or a plant/microbial "
        "source alongside glassware.",
        "natural product extraction laboratory | phytochemistry extraction",
        "Wikimedia Commons"),
    "artificial intelligence computing": (
        "ai-compute", "A compute node or a training run on screen. Avoid "
        "glowing-brain stock art.",
        "machine learning training server | neural network computing hardware",
        "Wikimedia Commons"),
    "GPU computing cluster": (
        "gpu-cluster", "GPU cards in a server, or a compute cluster rack.",
        "GPU server rack | computing cluster graphics cards",
        "Wikimedia Commons"),
    "server rack network": (
        "network", "Network switches and patch cabling in a rack.",
        "network switch rack cabling | data centre networking equipment",
        "Wikimedia Commons"),
    "data archive server": (
        "archive", "A storage/archive system, or a data repository interface "
        "on screen.",
        "data archive storage system | scientific data repository",
        "Wikimedia Commons"),
    "data centre server room": (
        "datacentre", "A data centre aisle with server racks.",
        "data centre server room | server racks aisle",
        "Wikimedia Commons"),
    "laboratory workflow pipeline": (
        "workflow", "A workflow/pipeline diagram, or a screen showing a "
        "running pipeline with steps.",
        "bioinformatics pipeline diagram | workflow DAG visualisation",
        "Wikimedia Commons"),
    "scientific poster presentation": (
        "poster", "A scientific poster or a figure panel. Text need not be "
        "readable; it must read as a research figure.",
        "scientific conference poster | research figure panel",
        "Wikimedia Commons"),
    "computer security server": (
        "security", "A hardware security module, a key/token, or an audit log "
        "on screen.",
        "hardware security module | security token encryption device",
        "Wikimedia Commons"),
    "software interface screen": (
        "software", "A scientific application interface on screen — plots, "
        "tables, controls.",
        "scientific software interface screenshot | data analysis application screen",
        "Wikimedia Commons; project screenshots of your own app"),
    "protein purification laboratory": (
        "purification", "A protein purification setup: FPLC, fraction "
        "collector, or columns on a bench.",
        "protein purification FPLC | chromatography fraction collector",
        "Wikimedia Commons"),
    "real-time PCR thermal cycler": (
        "qpcr", "A real-time PCR instrument with its block or plate visible.",
        "real time PCR thermal cycler | qPCR instrument laboratory",
        "Wikimedia Commons"),
    "droplet digital PCR instrument": (
        "ddpcr", "A droplet digital PCR instrument or a droplet generator.",
        "droplet digital PCR instrument | ddPCR droplet generator",
        "Wikimedia Commons"),
    "agarose gel electrophoresis": (
        "agarose-gel", "An agarose gel under UV/blue light with DNA bands and "
        "a ladder.",
        "agarose gel electrophoresis DNA | DNA gel bands ladder UV",
        "Wikimedia Commons"),
    "western blot membrane": (
        "western", "A developed western blot membrane with bands and a marker "
        "lane.",
        "western blot membrane bands | immunoblot developed film",
        "Wikimedia Commons"),
    "Oxford Nanopore MinION sequencer": (
        "nanopore", "A portable nanopore sequencer, device in hand or on a "
        "bench with a flow cell.",
        "nanopore sequencer MinION | portable DNA sequencer device",
        "Wikimedia Commons"),
    "RNA molecule structure": (
        "rna", "An RNA secondary or tertiary structure: stems, loops, or a "
        "folded ribozyme.",
        "RNA secondary structure | transfer RNA tertiary structure model",
        "Wikimedia Commons; RCSB PDB (CC0)"),
}

#: Folder each picture goes in, by what it is.
FOLDER = {
    "instrument": "instruments", "specimen": "specimens",
    "molecule": "molecules", "figure": "figures", "place": "places",
}


#: Matched on whole words. "scientific journals library" contains the letters
#: r-n-a inside "journals", and a substring test filed it under molecules --
#: the same trap that once made every TrEMBL entry look curated.
GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("specimens", ("micrograph", "cells", "neuron", "histolog", "lymphocyte",
                   "colonies", "tissue", "crystal", "blot", "gel")),
    ("molecules", ("structure", "helix", "ligand", "bilayer", "chromatin",
                   "crispr", "rna", "antibody", "simulation", "nucleosome")),
    ("figures", ("chart", "tree", "alignment", "chromatogram", "poster",
                 "workflow", "statistics", "equations", "domain", "popgen",
                 "diversity", "software", "journals", "notebook", "planning")),
    ("computing", ("server", "centre", "cluster", "archive", "storage",
                   "network", "security", "computing")),
)


def folder_for(term: str) -> str:
    words = set(re.findall(r"[a-z]+", term.lower()))
    for folder, keys in GROUPS:
        if words & set(keys):
            return folder
    return "instruments"


def canonical(term: str) -> str:
    return MERGE.get(term, term)


def build() -> dict:
    data = json.loads((ROOT / "biointel" / "data" / "methods_master.json")
                      .read_text(encoding="utf-8"))
    rows: list[dict] = []
    for category in data["categories"]:
        rows.append({"kind": "Category", "id": "", "category": category["name"],
                     "sub": "", "name": category["name"],
                     "term": canonical(T.term_for_category(category["name"]))})
        for sub in category["subcategories"]:
            rows.append({"kind": "Subcategory", "id": "",
                         "category": category["name"], "sub": sub["name"],
                         "name": sub["name"],
                         "term": canonical(T.term_for_subcategory(
                             sub["name"], category["name"]))})
    for method in data["methods"]:
        rows.append({"kind": "Method", "id": method["id"],
                     "category": method["category"], "sub": method["sub"],
                     "name": method["name"],
                     "term": canonical(T.term_for_method(method))})

    used = defaultdict(list)
    for row in rows:
        used[row["term"]].append(row)

    pictures = []
    for term in sorted(used):
        stem, shows, search, where = BRIEF.get(
            term, (term.replace(" ", "-").lower()[:28],
                   f"A photograph of: {term}.",
                   term, "Wikimedia Commons"))
        folder = folder_for(term)
        covered = used[term]
        pictures.append({
            "term": term, "folder": folder,
            "filename": f"{folder}/{stem}.jpg",
            "shows": shows, "search": search, "where": where,
            "items": len(covered),
            "cats": sum(1 for r in covered if r["kind"] == "Category"),
            "subs": sum(1 for r in covered if r["kind"] == "Subcategory"),
            "methods": sum(1 for r in covered if r["kind"] == "Method"),
            "examples": "; ".join(r["name"] for r in covered[:4]),
        })
    by_term = {p["term"]: p for p in pictures}
    for row in rows:
        row["filename"] = by_term[row["term"]]["filename"]
    pictures.sort(key=lambda p: (-p["items"], p["filename"]))
    return {"rows": rows, "pictures": pictures}


if __name__ == "__main__":
    report = build()
    print("items:", len(report["rows"]))
    print("pictures needed:", len(report["pictures"]))
    missing = [p for p in report["pictures"] if p["term"] not in BRIEF]
    print("without a written brief:", len(missing))
    for p in missing:
        print("   -", p["term"])
