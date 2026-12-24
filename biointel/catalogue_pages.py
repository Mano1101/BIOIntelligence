"""Which catalogue subcategories already have a working page, and which do not.

The catalogue describes 394 methods. The application implements 34 pages. Those
are different numbers for a reason: a catalogue entry is a description of a
technique, and a page is code that runs. This module is the join between them,
and it is deliberately explicit rather than computed, because a wrong guess
here is the application claiming to implement something it does not.

Every entry below names a page in :data:`biointel.shell.NAV_ITEMS`. A
subcategory that is not listed has no implementation, and the interface says
so instead of offering a button that goes nowhere.

What "has a page" does and does not mean
----------------------------------------
It means: opening this method takes you to a page of this application that
does real work on this kind of data. It does **not** mean that every method
filed under that subcategory is implemented on that page. 14 methods sit under
Flow Cytometry and the flow page does not do all 14. So the interface offers
to open the page and says what the page is, and the method's own
Implementation status field — which comes from the owner's own audit column —
is what says whether that particular method is done.
"""

from __future__ import annotations

#: Subcategory name -> the page in NAV_ITEMS that serves it.
PAGE_FOR_SUBCATEGORY: dict[str, str] = {
    # 01 Research Command Center
    # 1.1 Dashboard & Workspace pointed at Home, which was the previous
    # interface's front page and has been retired. See NO_PAGE_REASON.
    "1.2 Research Intelligence": "Research Hub",
    "1.3 Data Packs & Reference Databases": "Packages",
    "1.4 Gene Intelligence Engine": "Sequence Analysis",
    "1.5 Learning & Project Builder": "Help",

    # 02 Molecular & Genomic Intelligence
    "2.1 Sequence Analysis": "Sequence Analysis",
    "2.2 Alignment & Phylogeny": "Alignment & Phylogeny",
    "2.3 Variants & Domains": "Variants & Domains",
    "2.4 Genome Variants (NGS)": "Genome Variants",
    "2.5 Advanced Genomics & Epigenomics": "Genome Variants",
    "2.6 Molecular Biology & CRISPR": "Molecular Biology",
    "2.7 Synthetic Biology & Strain Engineering": "Molecular Biology",
    "2.8 Population & Pharmaco-genetics": "Variants & Domains",

    # 03 Protein & Antibody Engineering
    "3.1 Protein Analysis": "Protein Analysis",
    "3.2 Antibody Engineering": "Protein Analysis",
    "3.3 Protein Design & AI Models": "Protein Analysis",
    "3.4 Immunology Intelligence": "Protein Analysis",

    # 04 Structural Biology & Dynamics
    "4.1 Structure Viewer & Lab": "Structure",
    "4.2 Molecular Docking": "Molecular Docking",
    "4.3 Molecular Dynamics": "Dynamics",
    "4.4 Chemistry & Cheminformatics": "Chemistry",
    "4.5 ADMET & DMPK Intelligence": "Chemistry",
    "4.6 Molecule-Cell Interaction Simulator": "Cell Stimulation",

    # 05 Omics Intelligence
    "5.1 Bulk RNA-seq": "Transcriptomics",
    "5.2 Single-cell & Spatial": "Transcriptomics",
    "5.3 Proteomics": "Proteomics",
    "5.4 Metabolomics & Lipidomics": "Proteomics",
    "5.5 Multi-omics & Pathways": "Multi-omics",

    # 06 Microscopy & Image Intelligence
    "6.1 Cell Imaging": "Imaging",
    "6.2 Neuronal & Histology": "Imaging",
    "6.3 3D Scientific Studios": "Imaging",
    "6.4 Live-cell Dynamics & Signals": "Imaging",

    # 07 Flow Cytometry & Experimental Science
    "7.1 Flow Cytometry": "Flow Cytometry",
    "7.2 Lab Assays": "Lab Assays",
    "7.3 Experimental Design & Statistics": "Experimental Design",
    "7.4 Research Notebook (ELN)": "Experimental Design",
    "7.5 Experiment Platform": "Experiment AI",

    # 08 Simulation & Systems Biology
    "8.1 Mathematical Modelling": "Simulation",
    "8.2 Cell Models & Networks": "Cell Stimulation",
    "8.3 Live Cell View / Blueprint": "Cell Viewer",
    "8.4 Metabolic Engineering Engine": "Pathways",
    "8.5 Biosynthetic Pathway Catalogue": "Pathways",

    # 09 AI Research & Discovery
    "9.1 Experiment AI & Discovery": "Discovery Lab",
    "9.2 Literature & Copilot": "Literature",
    "9.4 LLM & API Connectors": "BiOmni AI",

    # 10 Data Integration Hub
    "10.1 Public Repositories": "Packages",
    "10.2 Cloud, Compute & Acquisition": "Packages",

    # 11 Workflow & Reproducibility Center
    "11.2 Reports & Figures": "Build Status",

    # 12 System & Tool Management
    "12.1 Tools, Compute & Security": "Build Status",
    # The Build Status page is where external tools are probed and their
    # availability reported, which is what this subcategory asks for.
    "12.1 External Tool Registry": "Build Status",
    "12.2 UI, Testing & Release": "Build Status",
}

#: Subcategories with no page, and the honest reason. Written out rather than
#: left implicit, so the interface can say what is missing instead of only
#: that something is.
NO_PAGE_REASON: dict[str, str] = {
    "1.1 Dashboard & Workspace":
        "the Home page was the previous interface's front page and has been "
        "retired; the project's sequences, analyses and files are on Overview, "
        "and no page implements project archive, restore or export bundles",
    "9.3 ML & Model Workbench":
        "no model-training workbench is implemented in this application",
    "6.3 Interoperability & Repositories":
        "no repository interoperability page is implemented yet",
    "10.1 NCBI Resources":
        "NCBI access exists inside individual pages, not as a page of its own",
    "10.2 EMBL-EBI Resources":
        "EMBL-EBI access exists inside individual pages, not as a page of its own",
    "10.3 Other Scientific Databases":
        "no page for these databases is implemented yet",
    "10.4 Cloud Storage":
        "no cloud storage connector is implemented",
    "10.5 Institutional Compute":
        "no remote compute adapter is implemented",
    "10.6 Data Acquisition Engine":
        "the download engine runs inside Packages; it has no page of its own",
    "10.7 Universal Import Centre":
        "no single import centre is implemented; import lives per page",
    "11.1 Workflows & Provenance":
        "no workflow engine is implemented",
    "12.2 Compute Manager & Large Data Engine":
        "no compute manager is implemented",
    "12.3 Security & Settings":
        "settings exist in the shell menu, not as a catalogue page",
    "12.4 UI Design System":
        "the design system is the application's own styling, not a page",
    "12.6 AI Governance (platform-wide)":
        "no governance page is implemented",
}


def page_for(subcategory: str) -> str:
    """The page that serves a subcategory, or an empty string."""
    return PAGE_FOR_SUBCATEGORY.get(subcategory, "")


def reason_for(subcategory: str) -> str:
    """Why a subcategory has no page."""
    return NO_PAGE_REASON.get(
        subcategory,
        "no page in this application is mapped to this subcategory")


def report(subcategories: list[str]) -> dict:
    """How much of the catalogue reaches working code.

    Counted, not asserted: the numbers come from this table against the
    subcategories actually in the catalogue, so a subcategory added to the
    catalogue and forgotten here shows up as unmapped rather than silently
    counting as covered.
    """
    mapped = [s for s in subcategories if s in PAGE_FOR_SUBCATEGORY]
    explained = [s for s in subcategories
                 if s not in PAGE_FOR_SUBCATEGORY and s in NO_PAGE_REASON]
    unexplained = [s for s in subcategories
                   if s not in PAGE_FOR_SUBCATEGORY and s not in NO_PAGE_REASON]
    return {
        "subcategories": len(subcategories),
        "with_a_page": len(mapped),
        "no_page_explained": len(explained),
        "no_page_unexplained": len(unexplained),
        "unexplained": sorted(unexplained),
        "pages_used": len({PAGE_FOR_SUBCATEGORY[s] for s in mapped}),
    }
