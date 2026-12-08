"""Where real cell images come from, and how to get a useful slice of them.

This module is an index and a download planner, not a copy of the data. The
repositories below hold between terabytes and hundreds of terabytes; the point
of planning is to take the few gigabytes that answer a question instead of
mirroring a repository.

Two rules run through it.

First, every figure that can be checked carries where it was checked. A field
marked `verified` was read from the dataset's own paper or documentation on
the date given. A field marked `unverified` is a pointer to look it up, not a
claim. Nothing here is a number this module made up.

Second, an image and a label are different things. A picture of a cell that
has been drawn, recoloured or simulated must never be filed next to a
microscope image as if it were one, so every record carries an evidence class
and the viewer shows it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

#: What a picture or a value in this application actually is.
EVIDENCE_CLASSES = {
    "experimental": "A measurement. A microscope image from a published "
                    "experiment, with its own accession and conditions.",
    "reference": "A normal, untreated example of this cell type, published as "
                 "a reference rather than as the result of an experiment.",
    "predicted": "A computed estimate of what would happen. No one observed "
                 "this.",
    "simulated": "A drawing. Generated geometry for teaching and orientation, "
                 "not an image of any particular cell.",
}

#: Classes that may never be presented as if they were measurements.
NOT_MEASUREMENTS = ("predicted", "simulated")


@dataclass
class Repository:
    key: str
    name: str
    holds: str
    access: str                  # how you actually get the bytes
    url: str
    licence: str
    citation: str = ""
    s3_uri: str = ""
    modalities: tuple = ()
    species: tuple = ()
    size: str = ""
    verified: tuple = ()         # which fields were checked against a source
    verified_on: str = ""
    needs_account: bool = False
    notes: str = ""

    def as_row(self) -> dict:
        row = {
            "key": self.key, "name": self.name, "holds": self.holds,
            "access": self.access, "url": self.url, "licence": self.licence,
            "citation": self.citation, "s3_uri": self.s3_uri,
            "modalities": list(self.modalities), "species": list(self.species),
            "size": self.size or "not recorded here -- check at the source",
            "account_needed": self.needs_account, "notes": self.notes,
        }
        row["verified_fields"] = list(self.verified)
        row["verified_on"] = self.verified_on or "not verified in this build"
        row["unverified_fields"] = [k for k in ("size", "modalities", "species")
                                    if k not in self.verified]
        return row


REPOSITORIES: dict[str, Repository] = {}


def _add(repo: Repository):
    REPOSITORIES[repo.key] = repo


_add(Repository(
    key="rxrx1", name="RxRx1 (Recursion)",
    holds="Fluorescence microscopy of human cells under siRNA perturbation, "
          "imaged with a six-channel Cell Painting variant. Built to study "
          "batch effects, so the same perturbations recur across batches.",
    access="direct download from rxrx.ai",
    url="https://www.rxrx.ai/rxrx1",
    licence="CC BY-NC-SA 4.0 (non-commercial) -- confirm at the source",
    citation="Sypetkowski M et al. RxRx1: a dataset for evaluating "
             "experimental batch correction methods. CVPR Workshops 2023.",
    modalities=("fluorescence 2D", "perturbation metadata"),
    species=("Homo sapiens",),
    size="about 300 GB; 125,510 images, 1,138 genetic perturbations, "
         "51 batches, 4 cell types",
    verified=("size", "species", "cell_types"), verified_on="2026-11-24",
    notes="The four cell types are HUVEC (umbilical vein endothelial), RPE "
          "(retinal pigment epithelium), HepG2 (hepatic) and U2OS "
          "(osteosarcoma-derived epithelial). Perturbations are siRNA "
          "knockdowns, not cytokine or drug stimulation."))

_add(Repository(
    key="cellpainting_gallery", name="Cell Painting Gallery (JUMP and others)",
    holds="Cell Painting image datasets, including JUMP: chemical and genetic "
          "perturbations across many data-generating centres, with the "
          "extracted morphological profiles alongside the images.",
    access="AWS S3, no account needed for public data (aws s3 --no-sign-request)",
    url="https://broadinstitute.github.io/cellpainting-gallery/",
    s3_uri="s3://cellpainting-gallery/",
    licence="CC0 for most datasets -- each dataset states its own",
    citation="Weisbart E et al. Cell Painting Gallery: an open resource for "
             "image-based profiling. Nat Methods 2024; and Chandrasekaran SN "
             "et al. JUMP Cell Painting dataset. bioRxiv 2023.03.23.534023.",
    modalities=("fluorescence 2D", "morphological profiles", "perturbation metadata"),
    species=("Homo sapiens",),
    size="the gallery held 656 TB as of January 2024; the JUMP dataset alone "
         "is 358.4 TB (115.3 TB images, 243 TB numerical)",
    verified=("size", "species", "access"), verified_on="2026-11-24",
    notes="Plan a prefix, never the bucket. The pilot that varies cell type is "
          "cpg0000-jump-pilot; the principal dataset cpg0016 is U2OS only, "
          "with about 116,000 chemical and 22,000 genetic perturbations."))

_add(Repository(
    key="allen_cell", name="Allen Cell Explorer",
    holds="3D microscopy of hiPSC lines with individual structures tagged -- "
          "nucleus, mitochondria, ER, Golgi, actin, membrane -- with "
          "segmentations and per-cell measurements.",
    access="download pages and an AWS-hosted collection",
    url="https://www.allencell.org/data-downloading.html",
    licence="Allen Institute terms of use -- read before redistributing",
    citation="Allen Institute for Cell Science. Allen Cell Explorer.",
    modalities=("fluorescence 3D", "segmentation masks", "per-cell features"),
    species=("Homo sapiens",),
    size="", verified=("modalities",), verified_on="2026-11-24",
    notes="This is the best source for what a normal cell's organelles look "
          "like in three dimensions. It is a reference collection, not a "
          "stimulation experiment: there is no treated-versus-control axis."))

_add(Repository(
    key="idr", name="Image Data Resource (IDR)",
    holds="Published imaging studies, including time-lapse and "
          "treatment series, served with their original metadata.",
    access="public JSON API and OMERO web client; bulk copies via S3 for some studies",
    url="https://idr.openmicroscopy.org/",
    licence="per study; most CC BY",
    citation="Williams E et al. Image Data Resource. Nat Methods 2017;14:775-781.",
    modalities=("fluorescence 2D", "fluorescence 3D", "time-lapse", "study metadata"),
    species=("Homo sapiens", "Mus musculus", "others"),
    size="", verified=("modalities",), verified_on="2026-11-24",
    notes="The place to look for an actual published stimulation experiment "
          "with matched controls, because studies arrive here whole."))

_add(Repository(
    key="hpa", name="Human Protein Atlas",
    holds="Immunofluorescence of cell lines showing subcellular localisation, "
          "plus tissue and cell-line expression references.",
    access="bulk TSV downloads and per-protein image pages",
    url="https://www.proteinatlas.org/about/download",
    licence="CC BY-SA 3.0",
    citation="Uhlen M et al. Tissue-based map of the human proteome. "
             "Science 2015;347:1260419.",
    modalities=("fluorescence 2D", "expression tables"),
    species=("Homo sapiens",),
    size="", verified=("modalities",), verified_on="2026-11-24",
    notes="Localisation reference, not perturbation. Useful for deciding "
          "which compartment a protein should appear in."))

_add(Repository(
    key="hubmap", name="HuBMAP",
    holds="Human tissue imaging and spatial molecular data with organ and "
          "cell-neighbourhood context.",
    access="data portal, with a command-line downloader for selected datasets",
    url="https://portal.hubmapconsortium.org/",
    licence="per dataset; most CC BY",
    citation="HuBMAP Consortium. Nature 2019;574:187-192.",
    modalities=("tissue imaging", "spatial omics"),
    species=("Homo sapiens",),
    size="", verified=("modalities",), verified_on="2026-11-24",
    notes="Tissue context rather than single cultured cells."))

_add(Repository(
    key="scperturb", name="scPerturb",
    holds="Harmonised single-cell perturbation datasets -- what the "
          "transcriptome does after a genetic or chemical perturbation.",
    access="H5AD downloads",
    url="https://projects.sanderlab.org/scperturb/",
    licence="per dataset",
    citation="Peidli S et al. scPerturb: harmonized single-cell perturbation "
             "data. Nat Methods 2024;21:531-540.",
    modalities=("single-cell RNA", "perturbation metadata"),
    species=("Homo sapiens", "Mus musculus"),
    size="", verified=("modalities",), verified_on="2026-11-24",
    notes="Molecular response, no images. This is what tells you whether a "
          "stimulus did anything, when the imaging cannot."))

_add(Repository(
    key="cellxgene", name="CZ CELLxGENE Discover",
    holds="Single-cell expression atlases with harmonised cell-type labels.",
    access="H5AD and RDS downloads, plus a Python API",
    url="https://cellxgene.cziscience.com/",
    licence="CC BY 4.0 for the collection; per dataset otherwise",
    citation="CZI Single-Cell Biology Program. CELLxGENE Discover.",
    modalities=("single-cell RNA", "cell-type labels"),
    species=("Homo sapiens", "Mus musculus"),
    size="", verified=("modalities",), verified_on="2026-11-24",
    notes="The reference for what a cell type is and what it normally "
          "expresses."))

_add(Repository(
    key="bioimage_archive", name="BioImage Archive",
    holds="Published biological imaging data of all kinds, including studies "
          "too small or too odd for a specialised repository.",
    access="FTP and HTTPS per accession",
    url="https://www.ebi.ac.uk/bioimage-archive/",
    licence="per study",
    citation="Hartley M et al. BioImage Archive. J Mol Biol 2022;434:167505.",
    modalities=("mixed imaging",), species=("many",),
    size="", verified=("modalities",), verified_on="2026-11-24",
    notes="Worth searching when a specific paper's images are what you need."))

_add(Repository(
    key="geo", name="NCBI GEO",
    holds="Expression studies, including control-versus-stimulated designs.",
    access="E-utilities and FTP",
    url="https://www.ncbi.nlm.nih.gov/geo/",
    licence="public domain (NCBI)",
    citation="Barrett T et al. NCBI GEO. Nucleic Acids Res 2013;41:D991-995.",
    modalities=("bulk RNA", "single-cell RNA", "study metadata"),
    species=("many",), size="", verified=("modalities",),
    verified_on="2026-11-24",
    notes="Already reachable from the Gene intelligence tab; listed here so "
          "the molecular layer of a cell entry has a source."))


# ---------------------------------------------------------------- cell library
@dataclass
class CellType:
    name: str
    category: str
    species: tuple
    tissue: str
    aliases: tuple = ()
    repositories: tuple = ()     # repositories that document holding this
    note: str = ""

    def as_row(self) -> dict:
        return {"name": self.name, "category": self.category,
                "species": list(self.species), "tissue": self.tissue,
                "aliases": list(self.aliases),
                "repositories": list(self.repositories), "note": self.note}


CELL_LIBRARY: list[CellType] = []


def _cell(name, category, species, tissue, aliases=(), repositories=(), note=""):
    CELL_LIBRARY.append(CellType(name, category, tuple(species), tissue,
                                 tuple(aliases), tuple(repositories), note))


# immune
_cell("Macrophage (RAW 264.7)", "Immune", ["Mus musculus"], "blood/monocyte",
      ("RAW264.7", "RAW"), ("geo", "scperturb", "idr"),
      "The standard LPS-response model. Murine, so human TLR4 differences matter.")
_cell("Macrophage (THP-1 derived)", "Immune", ["Homo sapiens"], "blood/monocyte",
      ("THP1",), ("geo", "cellxgene", "idr"),
      "Needs PMA differentiation before it behaves as a macrophage.")
_cell("Monocyte", "Immune", ["Homo sapiens", "Mus musculus"], "blood",
      (), ("cellxgene", "geo"))
_cell("Dendritic cell", "Immune", ["Homo sapiens", "Mus musculus"], "blood/tissue",
      (), ("cellxgene", "geo"))
_cell("Neutrophil", "Immune", ["Homo sapiens"], "blood", (), ("cellxgene", "geo"))
_cell("CD4 T cell", "Immune", ["Homo sapiens"], "blood", (), ("cellxgene", "scperturb"))
_cell("CD8 T cell", "Immune", ["Homo sapiens"], "blood", (), ("cellxgene", "scperturb"))
_cell("Regulatory T cell", "Immune", ["Homo sapiens"], "blood", ("Treg",), ("cellxgene",))
_cell("B cell", "Immune", ["Homo sapiens"], "blood", (), ("cellxgene", "scperturb"))
_cell("NK cell", "Immune", ["Homo sapiens"], "blood", (), ("cellxgene",))
_cell("Mast cell", "Immune", ["Homo sapiens"], "tissue", (), ("cellxgene",))
# epithelial
_cell("A549", "Epithelial", ["Homo sapiens"], "lung", (),
      ("cellpainting_gallery", "idr", "geo"),
      "Lung adenocarcinoma line used both as epithelium and as a cancer line.")
_cell("HeLa", "Epithelial", ["Homo sapiens"], "cervix", (),
      ("hpa", "idr", "bioimage_archive"))
_cell("Caco-2", "Epithelial", ["Homo sapiens"], "colon", (), ("geo", "idr"))
_cell("RPE", "Epithelial", ["Homo sapiens"], "retina", ("RPE-1", "hTERT-RPE1"),
      ("rxrx1", "hpa"), "One of the four cell types imaged in RxRx1.")
_cell("HepG2", "Epithelial", ["Homo sapiens"], "liver", (),
      ("rxrx1", "hpa", "geo"), "One of the four cell types imaged in RxRx1.")
_cell("Airway epithelial cell", "Epithelial", ["Homo sapiens"], "airway",
      (), ("cellxgene", "hubmap"))
_cell("Hepatocyte", "Epithelial", ["Homo sapiens"], "liver", (),
      ("cellxgene", "hubmap"))
# nervous system
_cell("Cortical neuron", "Nervous system", ["Mus musculus", "Homo sapiens"], "cortex",
      (), ("idr", "cellxgene", "bioimage_archive"))
_cell("Hippocampal neuron", "Nervous system", ["Rattus norvegicus", "Mus musculus"],
      "hippocampus", (), ("idr", "bioimage_archive"))
_cell("SH-SY5Y", "Nervous system", ["Homo sapiens"], "neuroblastoma", (),
      ("geo", "idr"), "Differentiates toward a neuronal phenotype with retinoic acid.")
_cell("iPSC-derived neuron", "Nervous system", ["Homo sapiens"], "iPSC", (),
      ("allen_cell", "cellxgene"))
_cell("Astrocyte", "Nervous system", ["Homo sapiens", "Mus musculus"], "brain",
      (), ("cellxgene", "idr"))
_cell("Microglia", "Nervous system", ["Homo sapiens", "Mus musculus"], "brain",
      (), ("cellxgene", "geo"))
_cell("Oligodendrocyte", "Nervous system", ["Homo sapiens", "Mus musculus"], "brain",
      ("OPC",), ("cellxgene",))
# connective and vascular
_cell("NIH/3T3", "Connective and vascular", ["Mus musculus"], "embryonic fibroblast",
      ("3T3",), ("geo", "idr"))
_cell("Human dermal fibroblast", "Connective and vascular", ["Homo sapiens"], "skin",
      ("HDF",), ("cellxgene", "idr"))
_cell("HUVEC", "Connective and vascular", ["Homo sapiens"], "umbilical vein",
      (), ("rxrx1", "cellxgene", "idr"),
      "One of the four cell types imaged in RxRx1; the standard TNF-alpha "
      "activation model for endothelium.")
_cell("Vascular smooth muscle cell", "Connective and vascular", ["Homo sapiens"],
      "vessel wall", ("VSMC",), ("cellxgene",))
_cell("Pericyte", "Connective and vascular", ["Homo sapiens"], "vessel wall",
      (), ("cellxgene", "hubmap"))
_cell("Chondrocyte", "Connective and vascular", ["Homo sapiens"], "cartilage",
      (), ("cellxgene",))
_cell("Osteoblast", "Connective and vascular", ["Homo sapiens"], "bone",
      (), ("cellxgene",))
# muscle
_cell("Cardiomyocyte", "Muscle", ["Homo sapiens", "Mus musculus"], "heart",
      ("iPSC-CM",), ("allen_cell", "cellxgene", "idr"))
_cell("Skeletal muscle cell", "Muscle", ["Homo sapiens"], "skeletal muscle",
      ("C2C12",), ("cellxgene", "geo"))
_cell("Smooth muscle cell", "Muscle", ["Homo sapiens"], "various", (), ("cellxgene",))
# stem and progenitor
_cell("Human iPSC", "Stem and progenitor", ["Homo sapiens"], "reprogrammed",
      ("hiPSC",), ("allen_cell", "cellxgene"),
      "The Allen Cell collection is built on tagged hiPSC lines, so this is "
      "the best-imaged entry in the library.")
_cell("Embryonic stem cell", "Stem and progenitor", ["Homo sapiens", "Mus musculus"],
      "embryo", ("ESC",), ("cellxgene", "geo"))
_cell("Mesenchymal stem cell", "Stem and progenitor", ["Homo sapiens"], "marrow",
      ("MSC",), ("cellxgene", "geo"))
_cell("Haematopoietic stem cell", "Stem and progenitor", ["Homo sapiens"], "marrow",
      ("HSC",), ("cellxgene",))
# cancer
_cell("U2OS", "Cancer", ["Homo sapiens"], "osteosarcoma", (),
      ("cellpainting_gallery", "rxrx1", "hpa"),
      "The most imaged cell line in public perturbation data: the principal "
      "JUMP dataset is U2OS, and it is one of the four RxRx1 types.")
_cell("MCF-7", "Cancer", ["Homo sapiens"], "breast", (), ("geo", "idr"),
      "Caspase-3 null, so apoptosis readouts behave differently.")
_cell("MDA-MB-231", "Cancer", ["Homo sapiens"], "breast", (), ("geo", "idr"))
_cell("HCT116", "Cancer", ["Homo sapiens"], "colon", (), ("geo", "idr"))
_cell("Jurkat", "Cancer", ["Homo sapiens"], "T-cell leukaemia", (),
      ("geo", "scperturb"))
_cell("K562", "Cancer", ["Homo sapiens"], "myelogenous leukaemia", (),
      ("scperturb", "geo"),
      "The workhorse of CRISPR screens, so the perturbation data are deep.")
# other specialised
_cell("Adipocyte", "Other specialised", ["Homo sapiens"], "adipose", (), ("cellxgene",))
_cell("Red blood cell", "Other specialised", ["Homo sapiens"], "blood", (), ("cellxgene",))
_cell("Platelet", "Other specialised", ["Homo sapiens"], "blood", (), ("cellxgene",))
_cell("Pancreatic beta cell", "Other specialised", ["Homo sapiens"], "pancreas",
      (), ("cellxgene", "hubmap"))


CATEGORIES = sorted({c.category for c in CELL_LIBRARY})

#: The six layers a complete cell entry would have.
LAYERS = {
    "raw_image": "Microscopy as acquired (OME-TIFF, TIFF, PNG).",
    "volume": "3D or z-stack imaging (OME-TIFF, OME-Zarr).",
    "segmentation": "Masks naming nucleus, membrane and organelles.",
    "perturbation": "What was done: stimulus, dose, time, control.",
    "molecular": "What changed: expression, abundance (H5AD, MTX, CSV).",
    "reference": "Protein and pathway references for the mechanism.",
}

_LAYER_SOURCES = {
    "raw_image": ("rxrx1", "cellpainting_gallery", "allen_cell", "idr", "hpa",
                  "bioimage_archive"),
    "volume": ("allen_cell", "idr"),
    "segmentation": ("allen_cell", "cellpainting_gallery"),
    "perturbation": ("rxrx1", "cellpainting_gallery", "idr", "scperturb", "geo"),
    "molecular": ("scperturb", "cellxgene", "geo"),
    "reference": ("hpa",),
}


def find_cell(name: str) -> CellType:
    key = (name or "").strip().lower()
    for cell in CELL_LIBRARY:
        if key == cell.name.lower() or any(key == a.lower() for a in cell.aliases):
            return cell
    matches = [c for c in CELL_LIBRARY if key and key in c.name.lower()]
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ValueError(
            f"{name!r} matches {len(matches)} entries: "
            f"{', '.join(c.name for c in matches[:8])}. Name one.")
    raise ValueError(
        f"{name!r} is not in the cell library. It holds {len(CELL_LIBRARY)} "
        f"entries across {len(CATEGORIES)} categories.")


def coverage(name: str) -> dict:
    """Which of the six layers a repository documents for this cell type.

    This reports what the repositories say they hold, not a file list. A layer
    marked available still has to be searched for at the source -- saying
    otherwise would be inventing an index this module does not have.
    """
    cell = find_cell(name)
    layers = {}
    for layer, sources in _LAYER_SOURCES.items():
        hits = [s for s in sources if s in cell.repositories]
        layers[layer] = {
            "description": LAYERS[layer],
            "repositories": [REPOSITORIES[h].name for h in hits],
            "status": "documented" if hits else "no listed source",
        }
    held = sum(1 for v in layers.values() if v["status"] == "documented")
    return {
        "cell_type": cell.as_row(), "layers": layers,
        "layers_with_a_source": held, "layers_total": len(LAYERS),
        "completeness": f"{held}/{len(LAYERS)} layers have a listed source",
        "method": "Cross-reference of this cell type against what each "
                  "repository documents holding.",
        "limitations": [
            "A listed source means the repository documents this kind of data "
            "for this cell type. It does not mean a matching file exists, and "
            "it is not a file index.",
            "A layer with no listed source may still exist somewhere; this "
            "library is not a survey of all public data.",
            "Treated-versus-control image pairs are rarer than images. Most "
            "repositories here hold perturbation screens (siRNA, CRISPR, "
            "compounds), not cytokine stimulation time courses."],
    }


def plan_download(cells, layers=("raw_image", "perturbation"),
                  budget_gb: float = 20.0) -> dict:
    """What to fetch, from where, and whether it fits the space allowed.

    Nothing is downloaded. The plan is a list of commands to run, because
    these repositories are large enough that an automatic fetch is how a disk
    fills up overnight.
    """
    if budget_gb <= 0:
        raise ValueError("Set a disk budget above zero.")
    wanted = [l for l in layers if l in LAYERS]
    if not wanted:
        raise ValueError(
            f"Choose at least one layer from: {', '.join(sorted(LAYERS))}.")
    steps, missing, repos_used = [], [], set()
    for name in cells:
        cell = find_cell(name)
        for layer in wanted:
            sources = [s for s in _LAYER_SOURCES[layer] if s in cell.repositories]
            if not sources:
                missing.append(f"{cell.name}: no listed source for {layer}")
                continue
            repo = REPOSITORIES[sources[0]]
            repos_used.add(repo.key)
            steps.append({
                "cell_type": cell.name, "layer": layer,
                "repository": repo.name, "access": repo.access,
                "url": repo.url, "licence": repo.licence,
                "command": _command(repo, cell),
                "alternatives": [REPOSITORIES[s].name for s in sources[1:]],
            })
    warnings = []
    for key in sorted(repos_used):
        repo = REPOSITORIES[key]
        if repo.size:
            warnings.append(
                f"{repo.name}: {repo.size}. Fetch a prefix, not the whole "
                f"collection -- a {budget_gb:.0f} GB budget is a small "
                f"fraction of it.")
        if repo.needs_account:
            warnings.append(f"{repo.name} needs an account before downloading.")
    return {
        "cells": [find_cell(c).name for c in cells],
        "layers": wanted, "disk_budget_gb": budget_gb,
        "steps": steps, "step_count": len(steps),
        "repositories": sorted(REPOSITORIES[k].name for k in repos_used),
        "no_listed_source": missing,
        "warnings": warnings,
        "estimated_size_gb": None,
        "method": "Routing each requested layer to a repository that documents "
                  "holding it, then writing the command to fetch it.",
        "limitations": [
            "No size is estimated. A per-cell-type size would need a file "
            "index this module does not have, and a made-up number is worse "
            "than none when the collections run to hundreds of terabytes.",
            "Nothing is downloaded by this plan. Run the commands yourself, "
            "after reading each dataset's licence.",
            "Licences differ and some forbid commercial use. The licence "
            "shown is the one documented for the collection; individual "
            "studies inside it can differ."],
    }


def _command(repo: Repository, cell: CellType) -> str:
    if repo.s3_uri:
        return (f"aws s3 ls --no-sign-request {repo.s3_uri}  "
                f"# then sync one prefix, e.g. cpg0000-jump-pilot/")
    if repo.key == "idr":
        return (f"curl 'https://idr.openmicroscopy.org/searchengine/api/v1/"
                f"resources/image/searchvalues/?value={cell.name.replace(' ', '%20')}'")
    if repo.key == "geo":
        return (f"esearch -db gds -query '{cell.name} AND stimulation' | efetch "
                f"-format docsum")
    return f"open {repo.url}  # follow the download instructions there"


def label(evidence: str, what: str, source: str = "") -> dict:
    """Tag a result with what kind of thing it is. Refuses an unknown class."""
    if evidence not in EVIDENCE_CLASSES:
        raise ValueError(
            f"{evidence!r} is not an evidence class. Use one of: "
            f"{', '.join(sorted(EVIDENCE_CLASSES))}.")
    return {
        "evidence": evidence, "meaning": EVIDENCE_CLASSES[evidence],
        "what": what, "source": source,
        "is_a_measurement": evidence not in NOT_MEASUREMENTS,
        "display_warning": ("" if evidence not in NOT_MEASUREMENTS else
                            f"This is {evidence}. It is not a microscope image "
                            f"and must not be presented as one."),
    }


def summary() -> dict:
    return {
        "repositories": len(REPOSITORIES),
        "cell_types": len(CELL_LIBRARY),
        "categories": CATEGORIES,
        "layers": LAYERS,
        "evidence_classes": EVIDENCE_CLASSES,
        "what_this_is": "An index and a download planner. No image data is "
                        "bundled with the application.",
        "limitations": [
            "This is a curated index, not a crawl. A repository that holds "
            "something not listed here will not be found by it.",
            "Figures are marked verified only where they were read from the "
            "dataset's own paper or documentation on the date shown.",
            "Most public perturbation imaging is siRNA, CRISPR or compound "
            "screening. Cytokine stimulation time courses with matched "
            "controls are far rarer, so an entry may have images and still "
            "have nothing that answers a stimulation question."],
    }
