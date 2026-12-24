"""What to search Wikimedia Commons for, for every item in the interface.

Each of the 12 categories, 52 subcategories and 298 methods needs a term that
names a **photographable thing**: an instrument, a bench, a gel, a plate, a
specimen, a screen. A method's own name is usually a poor query -- "Point
mutation / codon effect" is a concept, not an object -- so the term is written
by hand rather than derived from the name.

Resolution order, most specific first:

1. a method rule, where the method names something with a physical form;
2. the method's subcategory term;
3. the method's category term.

Every item therefore has a term. Whether Commons *has* a photograph for it is
a separate question, answered at runtime by :mod:`biointel.ui_live_images`,
and a term that finds nothing falls back to the schematic.

The rules are ordered and the first match wins, so the specific ones are
written above the general ones. ``RULES`` is checked against the method name
alone; matching the subcategory in as well is what made "BLAST search" draw a
phylogenetic tree in an earlier build.
"""

from __future__ import annotations

import re

#: One photographable subject per category, used when nothing finer matches.
CATEGORY_TERMS: dict[str, str] = {
    "01 Research Command Center": "molecular biology laboratory bench",
    "02 Molecular & Genomic Intelligence": "DNA sequencing laboratory",
    "03 Protein & Antibody Engineering": "protein purification chromatography column",
    "04 Structural Biology & Dynamics": "protein crystal X-ray diffraction",
    "05 Omics Intelligence": "DNA sequencer Illumina instrument",
    "06 Microscopy & Image Intelligence": "fluorescence microscope laboratory",
    "07 Flow Cytometry & Experimental Science": "flow cytometer instrument",
    "08 Simulation & Systems Biology": "computational biology workstation",
    "09 AI Research & Discovery": "computer server rack research",
    "10 Data Integration Hub": "data centre server room",
    "11 Workflow & Reproducibility Center": "laboratory notebook record",
    "12 System & Tool Management": "computer workstation laboratory",
}

#: One photographable subject per subcategory.
SUBCATEGORY_TERMS: dict[str, str] = {
    "1.1 Dashboard & Workspace": "laboratory computer workstation",
    "1.2 Research Intelligence": "scientific library journals",
    "1.3 Data Packs & Reference Databases": "server hard disk array",
    "1.4 Gene Intelligence Engine": "DNA double helix model",
    "1.5 Learning & Project Builder": "laboratory training students",

    "2.1 Sequence Analysis": "DNA sequence chromatogram",
    "2.2 Alignment & Phylogeny": "phylogenetic tree diagram",
    "2.3 Variants & Domains": "protein domain structure",
    "2.4 Genome Variants (NGS)": "next generation sequencing flow cell",
    "2.5 Advanced Genomics & Epigenomics": "chromatin nucleosome",
    "2.6 Molecular Biology & CRISPR": "CRISPR Cas9",
    "2.7 Synthetic Biology & Strain Engineering": "bacterial culture plate colonies",
    "2.8 Population & Pharmaco-genetics": "population genetics human diversity",

    "3.1 Protein Analysis": "SDS-PAGE protein gel",
    "3.2 Antibody Engineering": "antibody structure immunoglobulin",
    "3.3 Protein Design & AI Models": "protein folding structure model",
    "3.4 Immunology Intelligence": "lymphocyte immune cell micrograph",

    "4.1 Structure Viewer & Lab": "protein tertiary structure ribbon",
    "4.2 Molecular Docking": "enzyme active site ligand",
    "4.3 Molecular Dynamics": "molecular dynamics simulation supercomputer",
    "4.4 Chemistry & Cheminformatics": "chemistry laboratory glassware",
    "4.5 ADMET & DMPK Intelligence": "pharmacology laboratory pipette assay",
    "4.6 Molecule-Cell Interaction Simulator": "cell membrane receptor",

    "5.1 Bulk RNA-seq": "RNA sequencing laboratory",
    "5.2 Single-cell & Spatial": "single cell microfluidics chip",
    "5.3 Proteomics": "mass spectrometer laboratory",
    "5.4 Metabolomics & Lipidomics": "liquid chromatography mass spectrometry instrument",
    "5.5 Multi-omics & Pathways": "metabolic pathway chart",

    "6.1 Cell Imaging": "fluorescence micrograph cells",
    "6.2 Neuronal & Histology": "neuron micrograph stained",
    "6.3 3D Scientific Studios": "confocal microscope three dimensional",
    "6.4 Live-cell Dynamics & Signals": "live cell imaging incubator microscope",

    "7.1 Flow Cytometry": "flow cytometer laboratory",
    "7.2 Lab Assays": "microplate ELISA assay",
    "7.3 Experimental Design & Statistics": "laboratory notebook statistics",
    "7.4 Research Notebook (ELN)": "laboratory notebook writing",
    "7.5 Experiment Platform": "laboratory automation robot",

    "8.1 Mathematical Modelling": "mathematical equations blackboard",
    "8.2 Cell Models & Networks": "cell culture flask",
    "8.3 Live Cell View / Blueprint": "eukaryotic cell organelles",
    "8.4 Metabolic Engineering Engine": "bioreactor fermenter",
    "8.5 Biosynthetic Pathway Catalogue": "natural product chemistry",

    "9.1 Experiment AI & Discovery": "artificial intelligence computing",
    "9.2 Literature & Copilot": "scientific journals shelf",
    "9.3 ML & Model Workbench": "GPU computing cluster",
    "9.4 LLM & API Connectors": "network server connection",

    "10.1 Public Repositories": "scientific data archive",
    "10.2 Cloud, Compute & Acquisition": "cloud computing data centre",

    "11.1 Workflows & Provenance": "laboratory workflow pipeline",
    "11.2 Reports & Figures": "scientific poster figure",

    "12.1 Tools, Compute & Security": "computer security server",
    "12.2 UI, Testing & Release": "software testing screen",
    # --- subcategories the 289-topic map adds, where it divides ground the
    # V7 workbook left in one piece (Data Integration Hub, System & Tools).
    "6.3 Interoperability & Repositories": "scientific data archive",
    "10.1 NCBI Resources": "DNA sequence database screen",
    "10.2 EMBL-EBI Resources": "bioinformatics institute building",
    "10.3 Other Scientific Databases": "database server storage",
    "10.4 Cloud Storage": "cloud storage data centre",
    "10.5 Institutional Compute": "supercomputer cluster room",
    "10.6 Data Acquisition Engine": "network data transfer cables",
    "10.7 Universal Import Centre": "file transfer computer screen",
    "12.1 External Tool Registry": "software terminal command line",
    "12.2 Compute Manager & Large Data Engine": "server rack processors",
    "12.3 Security & Settings": "computer security padlock",
    "12.4 UI Design System": "user interface design wireframe",
    "12.6 AI Governance (platform-wide)": "document review signature",
}

#: Ordered keyword rules for individual methods. First match wins, so the
#: specific entries sit above the general ones. Each term names something a
#: camera can point at.
RULES: tuple[tuple[str, str], ...] = (
    # -- named instruments and consumables
    (r"\bqpcr\b|real[- ]time pcr|\bdd?ct\b|melt curve",
     "real-time PCR thermal cycler"),
    (r"\bdigital pcr\b|\bddpcr\b", "droplet digital PCR instrument"),
    (r"\bpcr\b|thermal cycl|primer|amplicon",
     "PCR thermal cycler laboratory"),
    (r"sanger|chromatogram|\.ab1|basecall|trace",
     "Sanger sequencing chromatogram"),
    (r"nanopore|minion|long[- ]read", "Oxford Nanopore MinION sequencer"),
    (r"illumina|flow ?cell|short[- ]read|\bfastq\b|demultiplex",
     "Illumina sequencer flow cell"),
    (r"\belisa\b|microplate|plate reader|absorbance|\bod\b\b",
     "ELISA microplate reader"),
    (r"western blot|immunoblot", "western blot membrane"),
    (r"\bsds[- ]?page\b|protein gel|coomassie", "SDS-PAGE protein gel"),
    (r"agarose|gel electrophoresis|electrophoresis|\bgel\b|ladder",
     "agarose gel electrophoresis"),
    (r"mass spec|\bms/ms\b|\bmaldi\b|orbitrap|\btmt\b|\bitraq\b|spectr",
     "mass spectrometer laboratory"),
    (r"chromatograph|\bhplc\b|\buplc\b|\bfplc\b|size exclusion|affinity column",
     "high performance liquid chromatography instrument"),
    (r"flow cytom|\bfacs\b|gating|compensation|immunophenotyp",
     "flow cytometer instrument"),
    (r"cell sort|sorter", "fluorescence activated cell sorter"),
    (r"centrifug|ultracentrifug", "laboratory centrifuge"),
    (r"incubat|co2 incubator", "cell culture incubator"),
    (r"bioreactor|ferment|chemostat|batch culture", "laboratory bioreactor"),
    (r"pipett|liquid handl|automat", "laboratory liquid handling robot"),
    (r"cryo[- ]?em|electron microsc|\btem\b|\bsem\b",
     "transmission electron microscope"),
    (r"crystallograph|diffraction|x[- ]ray structure|synchrotron",
     "protein crystal X-ray diffraction"),
    (r"\bnmr\b", "nuclear magnetic resonance spectrometer"),
    (r"confocal", "confocal laser scanning microscope"),
    (r"super[- ]?resolution|\bstorm\b|\bpalm\b|\bsted\b",
     "super resolution microscopy"),
    (r"light ?sheet", "light sheet microscope"),
    (r"whole[- ]slide|slide scan|digital pathology",
     "histology slide scanner"),
    (r"microfluidic|droplet|10x genomics|chromium",
     "microfluidic chip laboratory"),

    # -- specimens and biological subjects
    (r"neuron|dendrit|spine|sholl|axon|synap|arbor",
     "neuron micrograph stained"),
    (r"histolog|stain quantif|h&e|haematoxylin|hematoxylin|immunohisto",
     "histology stained tissue section"),
    (r"organoid|spheroid", "organoid culture micrograph"),
    (r"genetic circuit|\bsbol\b|biobrick|synthetic (biology|construct)"
     r"|codon optimis|codon optimiz|assembly design|gibson|golden gate",
     "bacterial culture plate colonies"),
    (r"bacteri|microb|\becoli\b|e\. ?coli|colony|strain|plasmid",
     "bacterial colonies agar plate"),
    (r"yeast|saccharomyces", "yeast cells micrograph"),
    (r"virus|viral|phage", "virus electron micrograph"),
    (r"antibod|immunoglobulin|\bigg\b|epitope|paratope|\bcdr\b|humanis|humaniz",
     "antibody structure immunoglobulin"),
    (r"\bt cell\b|\bb cell\b|lymphocyte|macrophage|immune repertoire|\bhla\b|\bmhc\b",
     "lymphocyte immune cell micrograph"),
    (r"stem cell|ipsc|differentiat", "stem cell culture micrograph"),
    (r"cell cultur|passage|confluen|seeding|viabilit|cytotox",
     "cell culture flask laboratory"),
    (r"chromosom|karyotyp|cytogenet", "human chromosomes karyotype"),
    (r"chromatin|nucleosome|histone|methylat|\batac\b|\bchip[- ]seq\b|epigen",
     "chromatin nucleosome structure"),
    (r"crispr|cas9|guide rna|\bsgrna\b|knock[- ]?out|base edit|prime edit",
     "CRISPR Cas9 gene editing"),
    (r"spatial transcript|spatial omic|spatial cell|\bvisium\b|\bmerfish\b",
     "tissue section micrograph"),
    (r"population (frequency|genetic)|\bgnomad\b|allele frequency"
     r"|ancestry|\bgwas\b|pharmacogen",
     "population genetics human diversity"),
    (r"tissue|organ|anatom|biopsy", "tissue section micrograph"),
    (r"zebrafish|mouse|rodent|rat\b|in vivo|animal",
     "laboratory mouse research"),
    (r"plant|arabidopsis|chloroplast", "plant cells micrograph"),

    # -- molecules and structures
    (r"dock|binding site|pocket|ligand|pharmacophore|virtual screen",
     "enzyme active site ligand"),
    (r"molecular dynamic|\bmd\b simulation|force ?field|solvat|trajector"
     r"|alchemical|free energy|\bfep\b|umbrella sampl",
     "molecular dynamics simulation"),
    (r"protein structure|\bpdb\b|fold|ribbon|tertiary|quaternary|alphafold",
     "protein tertiary structure model"),
    (r"membrane|lipid|bilayer|transporter|channel|receptor",
     "cell membrane lipid bilayer"),
    (r"small molecule|compound|\bchemic\w*|\bsmiles\b|scaffold|\bqsar\b"
     r"|medicinal",
     "chemistry laboratory glassware"),
    (r"drug|pharmaco|\badmet\b|\bdmpk\b|toxicit|clearance|bioavailab",
     "pharmaceutical tablets laboratory"),
    (r"metabol|flux|pathway|\bkegg\b|glycoly|tca cycle",
     "metabolic pathway chart"),
    (r"\brna\b|transcript|splice|mirna|\butr\b|secondary structure",
     "RNA molecule structure"),
    (r"\bdna\b|genome|nucleotide|codon|\borf\b|gc content|restriction",
     "DNA double helix model"),
    (r"protein|peptide|amino acid|proteom|enzyme",
     "protein purification laboratory"),

    # -- analysis, computing, documents
    (r"\bblast\b|homolog|similarity search", "sequence alignment screen"),
    (r"align|\bmsa\b|clustal|\bmuscle\b", "sequence alignment screen"),
    (r"phylogen|tree|evolution|\bmega\b", "phylogenetic tree"),
    (r"machine learn|neural net|deep learn|\bml\b model|train|classifier|embedding",
     "GPU computing cluster"),
    (r"\bllm\b|language model|copilot|\bapi\b|connector|token",
     "server rack network"),
    (r"literature|paper|pubmed|citation|reference manager|review",
     "scientific journals library"),
    (r"statistic|\banova\b|regression|power analys|sample size|\bp[- ]value\b|multiple test",
     "statistics notebook calculation"),
    (r"experiment(al)? design|randomis|randomiz|block design|factorial",
     "laboratory experiment planning"),
    (r"notebook|\beln\b|protocol|sop\b|record keeping",
     "laboratory notebook writing"),
    (r"report|figure|poster|publication|manuscript",
     "scientific poster presentation"),
    (r"workflow|pipeline|provenance|nextflow|snakemake|reproducib|container|docker",
     "laboratory workflow pipeline"),
    (r"repositor|\bgeo\b|\bsra\b|\bena\b|\barrayexpress\b|download|archive|data pack",
     "data archive server"),
    (r"cloud|compute|cluster|\bhpc\b|slurm|scheduler|\bgpu\b",
     "data centre server room"),
    (r"secur|encrypt|permission|licence|license|audit",
     "computer security padlock"),
    (r"\bui\b|interface|theme|widget|test suite|release|installer|packag",
     "software interface screen"),
    (r"dashboard|overview|home|summary|project manage",
     "laboratory computer workstation"),
    (r"database|\bsqlite\b|schema|index|query", "database server storage"),
)

_COMPILED: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.I), term) for pattern, term in RULES
)


#: Terms that name the same picture. Applied by every lookup below, so a
#: caller cannot get "CRISPR Cas9" from one item and "CRISPR Cas9 gene
#: editing" from another and end up sourcing the photograph twice. This
#: used to live only in the worklist tool, which meant the tool merged them
#: and the application did not.
#: The ten subjects below belong to subcategories the 289-topic map adds.
#: No picture was ever sourced for them, so each points at the nearest
#: subject that has one. That is a stand-in, not a match: the Data
#: Integration Hub's "cloud storage" tile shows the same data-centre
#: photograph as its "institutional compute" tile until someone supplies a
#: picture of each. They are listed together here so it is obvious which
#: ten to replace.
SYNONYMS: dict[str, str] = {
    "DNA sequence database screen": "data archive server",
    "bioinformatics institute building": "laboratory computer workstation",
    "cloud storage data centre": "data centre server room",
    "supercomputer cluster room": "data centre server room",
    "server rack processors": "GPU computing cluster",
    "network data transfer cables": "server rack network",
    "software terminal command line": "software interface screen",
    "file transfer computer screen": "software interface screen",
    "user interface design wireframe": "software interface screen",
    "document review signature": "laboratory notebook writing",

    'CRISPR Cas9': 'CRISPR Cas9 gene editing',
    'DNA sequencing laboratory': 'DNA sequencer Illumina instrument',
    'ELISA microplate reader': 'microplate ELISA assay',
    'PCR thermal cycler laboratory': 'real-time PCR thermal cycler',
    'RNA sequencing laboratory': 'DNA sequencer Illumina instrument',
    'bacterial culture plate colonies': 'bacterial colonies agar plate',
    'cell membrane receptor': 'cell membrane lipid bilayer',
    'chromatin nucleosome': 'chromatin nucleosome structure',
    'cloud computing data centre': 'data centre server room',
    'computational biology workstation': 'laboratory computer workstation',
    'computer security padlock': 'computer security server',
    'computer server rack research': 'server rack network',
    'computer workstation laboratory': 'laboratory computer workstation',
    'confocal microscope three dimensional': 'confocal laser scanning microscope',
    'flow cytometer instrument': 'flow cytometer laboratory',
    'fluorescence microscope laboratory': 'confocal laser scanning microscope',
    'histology slide scanner': 'histology stained tissue section',
    'laboratory notebook record': 'laboratory notebook writing',
    'liquid chromatography mass spectrometry instrument': 'high performance liquid chromatography instrument',
    'molecular dynamics simulation supercomputer': 'molecular dynamics simulation',
    'network server connection': 'server rack network',
    'next generation sequencing flow cell': 'DNA sequencer Illumina instrument',
    'pharmacology laboratory pipette assay': 'microplate ELISA assay',
    'phylogenetic tree diagram': 'phylogenetic tree',
    'protein folding structure model': 'protein tertiary structure model',
    'protein purification chromatography column': 'high performance liquid chromatography instrument',
    'protein tertiary structure ribbon': 'protein tertiary structure model',
    'scientific data archive': 'data archive server',
    'scientific journals shelf': 'scientific journals library',
    'scientific library journals': 'scientific journals library',
    'scientific poster figure': 'scientific poster presentation',
    'server hard disk array': 'database server storage',
    'software testing screen': 'software interface screen',
    'statistics notebook calculation': 'laboratory notebook statistics',
    'tissue section micrograph': 'histology stained tissue section',
}


def canonical(term: str) -> str:
    """The one name for a subject, whichever synonym was asked for."""
    return SYNONYMS.get(term, term)

def term_for_category(name: str) -> str:
    """The search term for a category row or rail icon."""
    return canonical(CATEGORY_TERMS.get(name, "science laboratory"))


def term_for_subcategory(name: str, category: str = "") -> str:
    """The search term for a subcategory row."""
    found = SUBCATEGORY_TERMS.get(name)
    if found:
        return canonical(found)
    return term_for_category(category)


def term_for_method(method: dict) -> str:
    """The search term for one method tile.

    Matched against the method's name only. The subcategory is used as a
    fallback, never folded into the match: a method inherits its neighbours'
    subject that way, which is how a BLAST search ends up illustrated by a
    phylogenetic tree.
    """
    name = method.get("name", "") or ""
    for pattern, term in _COMPILED:
        if pattern.search(name):
            return canonical(term)
    return term_for_subcategory(method.get("sub", ""),
                                method.get("category", ""))


def source_for_method(method: dict) -> str:
    """Which level supplied a method's term: rule, subcategory or category.

    Used by :func:`coverage` and by the audit document, so it is always
    possible to say why a tile is showing what it is showing.
    """
    name = method.get("name", "") or ""
    for pattern, _ in _COMPILED:
        if pattern.search(name):
            return "rule"
    if method.get("sub", "") in SUBCATEGORY_TERMS:
        return "subcategory"
    return "category"


def coverage(methods: list[dict]) -> dict:
    """How the 298 methods get their terms, and how many distinct terms.

    This counts term *assignment*, not whether Commons answers. Nothing here
    claims an image exists.
    """
    counts = {"rule": 0, "subcategory": 0, "category": 0}
    terms: dict[str, int] = {}
    for method in methods:
        counts[source_for_method(method)] += 1
        term = term_for_method(method)
        terms[term] = terms.get(term, 0) + 1
    return {
        "methods": len(methods),
        "by_source": counts,
        "distinct_terms": len(terms),
        "most_common": sorted(terms.items(), key=lambda kv: -kv[1])[:10],
    }
