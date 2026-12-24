"""Which reference data each stage of work needs.

Why this file exists
--------------------
The Packages centre offers whole profiles -- Essential, Research, Complete --
sized in tens of gigabytes. That is the right shape for someone setting a
machine up once, and the wrong shape for someone who is working on one thing
and wants only what that thing reads.

So this maps each of the twelve catalogue categories to the data sources that
category's methods actually read, and the interface downloads the union of
whatever stages are ticked.

How the mapping was made, and what it is not
--------------------------------------------
**It was written by hand, here, and it is a judgement.** It is not derived
from the method records: the catalogue's own ``resource`` field says only
"CPU", "GPU" or "Network/API (needs offline pack)", which says what a method
costs to run, not which file it opens. Nothing in the supplied documents maps
methods to datasets, so inventing such a mapping and presenting it as theirs
would be a fabrication.

Every entry therefore carries the reason it is there, in :data:`REASONS`, and
a stage with nothing mapped says so rather than quietly downloading nothing.
A reason is a claim about what the methods in that category read; where that
claim is wrong the fix is to edit the line, which is why each one is written
out rather than inferred.

What this module does not do
----------------------------
It does not download. It names keys in :mod:`core_data_catalogue`, and the
existing download layer -- allowlisted hosts, HTTPS only, resumable ``.part``
files, disk-space guard -- does the transfer unchanged.
"""
from __future__ import annotations

from . import core_data_catalogue as catalogue

#: Category name -> the catalogue keys that category's methods read.
STAGES: dict[str, tuple[str, ...]] = {
    "01 Research Command Center": (
        "ncbi_gene_info", "pubmed_abstract", "pubmed_baseline",
    ),
    "02 Molecular & Genomic Intelligence": (
        "human_genome", "human_gtf", "model_genomes", "ncbi_gene_info",
        "blast_web", "blast_nt", "blast_nr", "clinvar", "dbsnp",
    ),
    "03 Protein & Antibody Engineering": (
        "swissprot_fasta", "human_proteome", "trembl", "uniprot_entry",
        "esm2_650m", "esm2_3b", "proteinmpnn", "rfdiffusion", "prott5",
    ),
    "04 Structural Biology & Dynamics": (
        "pdb_entry", "pdb_archive", "alphafold_entry", "alphafold_human",
        "alphafold_models", "alphafold_swissprot", "alphafold2_params",
        "esmfold", "openfold", "boltz", "chai",
    ),
    "05 Omics Intelligence": (
        "human_gtf", "geo", "reactome", "go", "wikipathways",
        "string_human", "scgpt", "geneformer",
    ),
    "06 Microscopy & Image Intelligence": (
        "cellpose_models", "stardist_models", "idr_images",
    ),
    "07 Flow Cytometry & Experimental Science": (),
    "08 Simulation & Systems Biology": (
        "bigg_models", "reactome", "kegg", "string_human", "biogrid",
    ),
    "09 AI Research & Discovery": (
        "chembl", "chembl_compound", "chebi", "pubchem", "esm2_650m",
        "esm2_15b", "scgpt", "geneformer",
    ),
    "10 Data Integration Hub": (
        "ncbi_gene_info", "go", "reactome", "kegg", "geo", "pubchem",
    ),
    "11 Workflow & Reproducibility Center": (),
    "12 System & Tool Management": (),
}

#: Why each stage has the keys it has -- or why it has none.
REASONS: dict[str, str] = {
    "01 Research Command Center":
        "The dashboard and the literature surfaces resolve gene symbols and "
        "show abstracts; nothing here analyses sequence or structure.",
    "02 Molecular & Genomic Intelligence":
        "Sequence work reads the reference base by base and searches whole "
        "databases, and variant pages look identifiers up in ClinVar and "
        "dbSNP.",
    "03 Protein & Antibody Engineering":
        "Sequence-level protein work reads the reviewed proteome; design and "
        "embedding methods load language-model and design weights.",
    "04 Structural Biology & Dynamics":
        "Structures come from the PDB and from predicted-structure archives; "
        "the folding and docking methods load their own model parameters.",
    "05 Omics Intelligence":
        "Expression work needs the annotation to count against, the public "
        "series to compare with, and the pathway sets to test for "
        "enrichment.",
    "06 Microscopy & Image Intelligence":
        "Segmentation runs on the Cellpose and StarDist weights; the public "
        "image repositories are the source of example and reference images.",
    "07 Flow Cytometry & Experimental Science":
        "No reference dataset is mapped: these methods read the user's own "
        "FCS files and plate data, and the application ships no gating or "
        "compensation reference to download.",
    "08 Simulation & Systems Biology":
        "Flux and network simulation run on genome-scale models and on the "
        "pathway and interaction networks they are built from.",
    "09 AI Research & Discovery":
        "Compound and target work reads the chemistry databases; the "
        "discovery methods load the large sequence and single-cell models.",
    "10 Data Integration Hub":
        "Integration maps identifiers between the sources it joins, so it "
        "needs the identifier and ontology tables rather than any one "
        "primary dataset.",
    "11 Workflow & Reproducibility Center":
        "No reference dataset is mapped: this records what was run and with "
        "what, and reads the project's own files.",
    "12 System & Tool Management":
        "No reference dataset is mapped: these pages manage the installation "
        "itself -- tools, packages, paths and logs.",
}


class StageError(Exception):
    """A stage or a key that is not in the catalogue."""


def stages() -> tuple[str, ...]:
    return tuple(STAGES)


def check() -> list[str]:
    """Every problem with the mapping, as sentences. Empty means sound.

    Run by the tests and by the Build Status page: a key that has been
    renamed in the data catalogue would otherwise turn into a stage that
    silently downloads one file fewer.
    """
    problems = []
    for stage, keys in STAGES.items():
        if stage not in REASONS:
            problems.append(f"{stage}: no reason recorded for its mapping.")
        for key in keys:
            if key not in catalogue.CATALOGUE:
                problems.append(
                    f"{stage}: {key!r} is not in the data catalogue.")
        if len(set(keys)) != len(keys):
            problems.append(f"{stage}: the same key is listed twice.")
    return problems


def sources_for(stage: str) -> list[catalogue.Source]:
    if stage not in STAGES:
        raise StageError(f"{stage!r} is not one of the twelve stages")
    return [catalogue.CATALOGUE[k] for k in STAGES[stage]
            if k in catalogue.CATALOGUE]


def reason_for(stage: str) -> str:
    if stage not in STAGES:
        raise StageError(f"{stage!r} is not one of the twelve stages")
    return REASONS.get(stage, "")


def plan(chosen: list[str], depth: str = "research") -> dict:
    """What ticking these stages comes to.

    ``depth`` is the same ladder the Packages centre already uses --
    essential, research, complete -- and it cuts the list down rather than
    adding to it. Without it a structural-biology stage comes to about 1.4
    terabytes, because the whole PDB archive is one of the things those
    methods can read, and a stage picker whose smallest answer is a
    terabyte is no better than the profile it replaces.

    ``downloadable`` is what a transfer would actually fetch; ``live`` and
    ``on_demand`` are counted separately because they are not files that sit
    on disk, and rolling them into one total would overstate what the user
    is being asked to download.
    """
    for stage in chosen:
        if stage not in STAGES:
            raise StageError(f"{stage!r} is not one of the twelve stages")
    if depth not in catalogue.PROFILE_ORDER:
        raise StageError(f"{depth!r} is not one of "
                         f"{', '.join(catalogue.PROFILE_ORDER)}")
    allowed = set(catalogue.PROFILE_ORDER[
        :catalogue.PROFILE_ORDER.index(depth) + 1])
    seen: dict[str, catalogue.Source] = {}
    for stage in chosen:
        for source in sources_for(stage):
            if source.profile in allowed:
                seen.setdefault(source.key, source)

    downloadable, live, on_demand = [], [], []
    for source in seen.values():
        if source.tier == "online":
            live.append(source)
        elif source.tier == "cache":
            on_demand.append(source)
        else:
            downloadable.append(source)

    known = [s.size_gb for s in downloadable if s.size_gb]
    unknown = [s for s in downloadable if not s.size_gb]
    empty = [s for s in chosen if not STAGES[s]]
    cut = [catalogue.CATALOGUE[k].key
           for stage in chosen for k in STAGES[stage]
           if k in catalogue.CATALOGUE
           and catalogue.CATALOGUE[k].profile not in allowed]
    return {
        "stages": list(chosen),
        "depth": depth,
        "stages_with_nothing_mapped": empty,
        "downloadable": sorted(downloadable, key=lambda s: -(s.size_gb or 0)),
        "live_query": sorted(live, key=lambda s: s.key),
        "on_demand": sorted(on_demand, key=lambda s: s.key),
        "size_gb_known": round(sum(known), 2),
        "sources_with_unknown_size": [s.key for s in unknown],
        "licences": sorted({s.licence for s in downloadable if s.licence}),
        "left_out_at_this_depth": sorted(set(cut)),
    }


def describe(plan_dict: dict) -> str:
    """The plan in sentences, for the panel and for the log."""
    if not plan_dict["stages"]:
        return "No stage chosen, so there is nothing to collect."
    lines = []
    count = len(plan_dict["downloadable"])
    size = plan_dict["size_gb_known"]
    unknown = plan_dict["sources_with_unknown_size"]
    if count:
        text = f"{count} file set{'s' if count != 1 else ''} to download"
        text += f", about {size:g} GB" if size else ""
        if unknown:
            text += (f"; {len(unknown)} of them "
                     f"{'has' if len(unknown) == 1 else 'have'} no published "
                     f"size, so the server is asked before the transfer "
                     f"starts")
        lines.append(text + ".")
    else:
        lines.append("Nothing to download for these stages.")
    if plan_dict["live_query"]:
        lines.append(f"{len(plan_dict['live_query'])} source(s) are queried "
                     f"live and never stored.")
    if plan_dict["on_demand"]:
        lines.append(f"{len(plan_dict['on_demand'])} source(s) are fetched "
                     f"per entry as you use them, and cached.")
    cut = plan_dict.get("left_out_at_this_depth") or []
    if cut:
        lines.append(f"{len(cut)} larger source(s) are left out at the "
                     f"{plan_dict['depth']} depth; raise the depth to "
                     f"include them.")
    for stage in plan_dict["stages_with_nothing_mapped"]:
        lines.append(f"{stage}: {reason_for(stage)}")
    return " ".join(lines)
