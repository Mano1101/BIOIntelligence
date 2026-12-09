"""What to keep on disk, what to fetch when asked, and what to leave alone.

The deciding question for each source is not how big it is. It is how many
round trips one analysis costs. A single gene lookup is one request and
belongs online; a loop over twenty thousand genes is twenty thousand requests
and belongs on disk. That is the rule the `tier` field encodes.

Three tiers:

* ``local``  -- downloaded and kept, because something iterates over all of it
               or because it must work with no internet.
* ``cache``  -- fetched on first use and kept afterwards, so the working set
               becomes local by itself without anyone mirroring a repository.
* ``online`` -- queried every time, because it is too large to copy or changes
               too often for a copy to be true.

Three profiles, each a superset of the one before, so upgrading a disk means
downloading the difference rather than starting again.

Sizes marked unverified are estimates for planning. Before anything is
fetched the manager asks the server for the real size, and that is the number
shown. No download decision rests on a figure this module made up.
"""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone

TIERS = {
    "local": "Downloaded and kept on disk.",
    "cache": "Fetched when first needed, then kept.",
    "online": "Queried live every time; nothing stored.",
    "bulk": "A whole archive, in no profile. Only worth it for a computation "
            "that touches most of it, or for a machine with no internet at "
            "all.",
}

#: Profiles are cumulative: research includes essential, complete includes both.
PROFILES = {
    "essential": {
        "label": "Essential",
        "about": "What the modules iterate over, plus the models. Everything "
                 "that must work with no internet.",
    },
    "research": {
        "label": "Research",
        "about": "Adds model organisms, predicted structures, chemistry and "
                 "metabolic models — the second phase.",
    },
    "complete": {
        "label": "Complete",
        "about": "Adds the bulk archives: the whole PDB, the BLAST "
                 "databases, TrEMBL and the large models. Measured in "
                 "terabytes, and most of it you will never open.",
    },
}
PROFILE_ORDER = ["essential", "research", "complete"]

#: Why the bulk archives are not in any profile.
#:
#: The PDB is 1,437 GB and free, and every entry has its own URL. Mirroring it
#: to open fifty structures is 1,437 GB of disk to save fifty downloads of a
#: few hundred kilobytes each. The same argument retires nt (the public BLAST
#: server is faster than a local one unless you are running thousands of
#: queries), TrEMBL (Swiss-Prot covers reviewed proteins) and the PubMed
#: baseline (Europe PMC answers per paper).
#:
#: The cache tier is the answer, not fetch-and-delete: a structure opened once
#: is usually opened again, and keeping it costs well under a megabyte.
BULK_RATIONALE = (
    "These are complete archives. Each one has a per-entry route that the "
    "cache tier already uses, so the only reasons to take the whole thing are "
    "a computation that reads most of it, or a machine that will never have "
    "internet.")

MANIFEST_NAME = "biointel_data_manifest.json"

#: Without an NCBI API key, E-utilities allows three requests a second.
#: With a free key it is ten. Anything that loops belongs on disk either way.
NCBI_RATE_LIMIT_NO_KEY = 3
NCBI_RATE_LIMIT_WITH_KEY = 10


@dataclass
class Source:
    key: str
    name: str
    category: str
    tier: str
    profile: str
    why: str
    url: str = ""
    filename: str = ""
    size_gb: float = 0.0
    size_verified: bool = False
    licence: str = ""
    note: str = ""

    def as_row(self) -> dict:
        return {
            "key": self.key, "name": self.name, "category": self.category,
            "tier": self.tier, "tier_meaning": TIERS[self.tier],
            "profile": self.profile, "why": self.why,
            "url": self.url, "filename": self.filename,
            "size_gb": self.size_gb if self.size_gb else None,
            "size_is": "verified" if self.size_verified else
                       ("estimate -- the server is asked for the real size "
                        "before downloading" if self.size_gb else "unknown"),
            "licence": self.licence, "note": self.note,
        }


CATALOGUE: dict[str, Source] = {}


def _ADDBULK(**kwargs):
    """A whole archive: catalogued, reachable, and in no profile."""
    kwargs["tier"] = "bulk"
    return _add(**kwargs)


def _add(**kwargs):
    source = Source(**kwargs)
    if source.tier not in TIERS:
        raise ValueError(f"{source.key}: unknown tier {source.tier!r}")
    if source.profile not in PROFILES:
        raise ValueError(f"{source.key}: unknown profile {source.profile!r}")
    CATALOGUE[source.key] = source


# ----------------------------------------------------------------- essential
_add(key="human_genome", name="Human genome GRCh38 (primary assembly)",
     category="Genome", tier="local", profile="essential",
     why="Variant calling reads the reference base at every position, and "
         "primer specificity scans the whole sequence. Both are per-base "
         "loops; an API cannot serve them.",
     url="https://ftp.ensembl.org/pub/current_fasta/homo_sapiens/dna/",
     filename="Homo_sapiens.GRCh38.dna.primary_assembly.fa.gz",
     size_gb=0.9, licence="Ensembl: no restriction (EMBL-EBI terms)")
_add(key="human_gtf", name="Human annotation (GTF)",
     category="Genome", tier="local", profile="essential",
     why="Transcript-aware work needs exon coordinates for every gene at once.",
     url="https://ftp.ensembl.org/pub/current_gtf/homo_sapiens/",
     filename="Homo_sapiens.GRCh38.gtf.gz", size_gb=0.05,
     licence="Ensembl: no restriction")
_add(key="ncbi_gene_info", name="NCBI gene table (symbols and aliases)",
     category="Identifiers", tier="local", profile="essential",
     why="Every typed symbol is resolved against this. Doing it over the API "
         "would spend the whole rate limit on name lookups.",
     url="https://ftp.ncbi.nlm.nih.gov/gene/DATA/GENE_INFO/Mammalia/",
     filename="Homo_sapiens.gene_info.gz", size_gb=0.02,
     licence="public domain (NCBI)")
_add(key="reactome", name="Reactome pathways and hierarchy",
     category="Pathways", tier="local", profile="essential",
     why="Enrichment compares a gene list against every pathway at once.",
     url="https://reactome.org/download/current/",
     filename="NCBI2Reactome_All_Levels.txt", size_gb=0.1,
     licence="CC0")
_add(key="go", name="Gene Ontology (go-basic.obo and annotations)",
     category="Pathways", tier="local", profile="essential",
     why="Ancestor walks need the whole ontology in memory.",
     url="https://current.geneontology.org/", filename="go-basic.obo",
     size_gb=0.15, licence="CC BY 4.0")
_add(key="wikipathways", name="WikiPathways (GMT)",
     category="Pathways", tier="local", profile="essential",
     why="Same reason as Reactome: enrichment reads every set.",
     url="https://data.wikipathways.org/current/gmt/",
     filename="wikipathways-Homo_sapiens.gmt", size_gb=0.01,
     licence="CC0")
_add(key="string_human", name="STRING human interactions",
     category="Interactions", tier="local", profile="essential",
     why="A network is built from the whole edge list, not one edge at a time.",
     url="https://stringdb-downloads.org/download/protein.links.v12.0/",
     filename="9606.protein.links.v12.0.txt.gz", size_gb=0.1,
     licence="CC BY 4.0")
_add(key="swissprot_fasta", name="Swiss-Prot (reviewed proteins, FASTA)",
     category="Proteins", tier="local", profile="essential",
     why="Local BLAST and primer specificity scan the whole file.",
     url="https://ftp.uniprot.org/pub/databases/uniprot/current_release/knowledgebase/complete/",
     filename="uniprot_sprot.fasta.gz", size_gb=0.09,
     licence="CC BY 4.0")
_add(key="human_proteome", name="Human reference proteome (UP000005640)",
     category="Proteins", tier="local", profile="essential",
     why="Protein-level analysis across all human proteins.",
     url="https://ftp.uniprot.org/pub/databases/uniprot/current_release/knowledgebase/reference_proteomes/Eukaryota/",
     filename="UP000005640_9606.fasta.gz", size_gb=0.015,
     licence="CC BY 4.0")
_add(key="cellpose_models", name="Cellpose pretrained weights",
     category="Models", tier="local", profile="essential",
     why="A neural network cannot be streamed per image.",
     url="https://www.cellpose.org/models", filename="cyto3",
     size_gb=0.1, licence="BSD-3-Clause (Cellpose)")
_add(key="stardist_models", name="StarDist pretrained weights",
     category="Models", tier="local", profile="essential",
     why="Same: the weights are loaded once and used on every image.",
     url="https://github.com/stardist/stardist", filename="2D_versatile_fluo",
     size_gb=0.02, licence="BSD-3-Clause")

# ------------------------------------------------------------------ research
_add(key="model_genomes", name="Model organism genomes and annotations",
     category="Genome", tier="local", profile="research",
     why="Strain engineering and cloning need the host's own sequence.",
     url="https://ftp.ensemblgenomes.ebi.ac.uk/pub/current/",
     filename="(E. coli, B. subtilis, yeast, Pichia, C. glutamicum, P. putida)",
     size_gb=2.0, licence="Ensembl Genomes: no restriction")
_add(key="alphafold_human", name="AlphaFold human proteome",
     category="Structures", tier="local", profile="research",
     why="Browsing structures across the proteome; per-entry fetching is fine "
         "until you want to compare many at once.",
     url="https://ftp.ebi.ac.uk/pub/databases/alphafold/latest/",
     filename="UP000005640_9606_HUMAN_v4.tar", size_gb=4.0,
     licence="CC BY 4.0",
     note="Estimated from the published sizes of comparable proteomes "
          "(mouse 3,619 MB for 21,615 structures). The human row was not "
          "readable when this was written, so the manager confirms it.")
_add(key="alphafold_models", name="AlphaFold model organism proteomes",
     category="Structures", tier="local", profile="research",
     why="The hosts used in strain engineering.",
     url="https://ftp.ebi.ac.uk/pub/databases/alphafold/latest/",
     filename="(E. coli 458 MB, yeast 979 MB, mouse 3,619 MB)",
     size_gb=5.1, size_verified=True, licence="CC BY 4.0",
     note="Sizes read from the AlphaFold DB download page.")
_add(key="chembl", name="ChEMBL (SQLite)",
     category="Chemistry", tier="local", profile="research",
     why="Bioactivity queries across the whole database.",
     url="https://ftp.ebi.ac.uk/pub/databases/chembl/ChEMBLdb/latest/",
     filename="chembl_sqlite.tar.gz", size_gb=5.0,
     licence="CC BY-SA 3.0")
_add(key="chebi", name="ChEBI (metabolites)",
     category="Chemistry", tier="local", profile="research",
     why="Metabolite names and structures used throughout the metabolic work.",
     url="https://ftp.ebi.ac.uk/pub/databases/chebi/Flat_file_tab_delimited/",
     filename="compounds.tsv.gz", size_gb=0.2, licence="CC BY 4.0")
_add(key="biogrid", name="BioGRID interactions",
     category="Interactions", tier="local", profile="research",
     why="A second interaction source to cross-check STRING.",
     url="https://downloads.thebiogrid.org/BioGRID",
     filename="BIOGRID-ALL.tab3.zip", size_gb=0.5,
     licence="MIT (BioGRID)")
_add(key="bigg_models", name="BiGG genome-scale metabolic models",
     category="Metabolic", tier="local", profile="research",
     why="Flux balance analysis loads a whole model.",
     url="http://bigg.ucsd.edu/data_access", filename="(SBML per model)",
     size_gb=0.3, licence="see BiGG terms")
_add(key="esm2_650m", name="ESM-2 650M weights",
     category="Models", tier="local", profile="research",
     why="Protein language model embeddings.",
     url="https://huggingface.co/facebook/esm2_t33_650M_UR50D",
     filename="pytorch_model.bin", size_gb=2.5, licence="MIT")

# ------------------------------------------------------------------ complete
_ADDBULK(key="pdb_archive", name="PDB Core Archive (all structures)",
     category="Structures", tier="local", profile="complete",
     why="Only if you analyse structures in bulk. Otherwise per-entry "
         "fetching covers it.",
     url="https://ftp.ebi.ac.uk/pub/databases/pdb/data/structures/divided/mmCIF/",
     filename="(mmCIF tree)", size_gb=1437.0,
     size_verified=True, licence="CC0",
     note="PDBe states the Core Archive snapshot is 1,437 GB.")
_ADDBULK(key="blast_nt", name="BLAST nt database",
     category="Sequence search", tier="local", profile="complete",
     why="Local BLAST against everything. The public server is usually "
         "faster unless you are running thousands of queries.",
     url="https://ftp.ncbi.nlm.nih.gov/blast/db/", filename="nt.*.tar.gz",
     size_gb=62.0, licence="public domain (NCBI)",
     note="About 62 GB compressed and 146 GB once built, per a mirror's "
          "published table. nt grows every week, so the manager confirms.")
_ADDBULK(key="blast_nr", name="BLAST nr database",
     category="Sequence search", tier="local", profile="complete",
     why="Protein equivalent of nt.",
     url="https://ftp.ncbi.nlm.nih.gov/blast/db/", filename="nr.*.tar.gz",
     size_gb=0.0, licence="public domain (NCBI)",
     note="Larger than nt. Not stated here because the figure found was "
          "relative, not absolute.")
_ADDBULK(key="trembl", name="UniProt TrEMBL",
     category="Proteins", tier="local", profile="complete",
     why="Unreviewed proteins. Swiss-Prot covers most real work.",
     url="https://ftp.uniprot.org/pub/databases/uniprot/current_release/knowledgebase/complete/",
     filename="uniprot_trembl.fasta.gz", size_gb=60.0,
     licence="CC BY 4.0")
_add(key="alphafold_swissprot", name="AlphaFold Swiss-Prot predictions",
     category="Structures", tier="local", profile="complete",
     why="550,122 predicted structures.",
     url="https://ftp.ebi.ac.uk/pub/databases/alphafold/latest/",
     filename="swissprot_cif_v4.tar", size_gb=38.207, size_verified=True,
     licence="CC BY 4.0",
     note="38,207 MB as CIF, 27,257 MB as PDB files, per AlphaFold DB.")
_add(key="esm2_3b", name="ESM-2 3B weights",
     category="Models", tier="local", profile="complete",
     why="Bigger embeddings, if a GPU is there to run them.",
     url="https://huggingface.co/facebook/esm2_t36_3B_UR50D",
     filename="pytorch_model.bin", size_gb=11.0, licence="MIT")
_ADDBULK(key="pubmed_baseline", name="PubMed annual baseline (abstracts)",
     category="Literature", tier="local", profile="complete",
     why="A local literature index for retrieval without the API.",
     url="https://ftp.ncbi.nlm.nih.gov/pubmed/baseline/",
     filename="(XML files)", size_gb=30.0,
     licence="public domain (NCBI), see usage terms")

# ------------------------------------------------------------- the AI models
# The earlier version of this catalogue said "large AI models" in the Complete
# profile and then listed four. These are the rest. Sizes are marked verified
# only where they were read from the model's own card; the rest are estimates
# the manager confirms against the server, and several are simply unknown
# rather than guessed.
#
# All of them are weights: there is no API substitute for a file you load once
# and run on every input. What decides whether to take one is not its size but
# whether there is a GPU to run it on.
for _key, _name, _why, _url, _size, _licence, _note in (
    ("esm2_15b", "ESM-2 15B weights",
     "The largest ESM-2. Needs a large-memory GPU; on a laptop it will not run "
     "at all.",
     "https://huggingface.co/facebook/esm2_t48_15B_UR50D", 0.0, "MIT",
     "Size not recorded here. It is the largest of the ESM-2 family by a wide "
     "margin; check the model card before starting the download."),
    ("esmfold", "ESMFold weights",
     "Structure prediction from a single sequence, no MSA. Slower than "
     "AlphaFold DB lookup and only worth it for a sequence with no entry.",
     "https://huggingface.co/facebook/esmfold_v1", 0.0, "MIT",
     "Loads ESM-2 3B alongside its own head, so the real requirement is both."),
    ("alphafold2_params", "AlphaFold 2 parameters",
     "Full AlphaFold needs the parameters plus genetic databases that are "
     "larger than the parameters by two orders of magnitude.",
     "https://storage.googleapis.com/alphafold/", 0.0,
     "CC BY 4.0 (parameters)",
     "The parameters are the small part. The MSA databases (BFD, UniRef90, "
     "MGnify) are the reason a local AlphaFold install runs to terabytes; "
     "they are not listed here because AlphaFold DB already holds the "
     "predictions for 214 million sequences."),
    ("openfold", "OpenFold weights",
     "A trainable reimplementation of AlphaFold 2.",
     "https://github.com/aqlaboratory/openfold", 0.0, "Apache-2.0", ""),
    ("boltz", "Boltz weights",
     "Open structure prediction including complexes.",
     "https://github.com/jwohlwend/boltz", 0.0, "MIT", ""),
    ("chai", "Chai-1 weights",
     "Open structure prediction including complexes.",
     "https://github.com/chaidiscovery/chai-lab", 0.0,
     "see the repository; non-commercial terms have applied to some releases",
     "Check the licence before any commercial use."),
    ("proteinmpnn", "ProteinMPNN weights",
     "Sequence design for a given backbone. Small weights, modest hardware.",
     "https://github.com/dauparas/ProteinMPNN", 0.0, "MIT", ""),
    ("rfdiffusion", "RFdiffusion weights",
     "Backbone generation for de novo design.",
     "https://github.com/RosettaCommons/RFdiffusion", 0.0, "BSD",
     "Designs come out as backbones; ProteinMPNN is what puts a sequence on "
     "them, so the two are taken together or not at all."),
    ("scgpt", "scGPT weights",
     "A single-cell foundation model.",
     "https://github.com/bowang-lab/scGPT", 0.0, "MIT", ""),
    ("geneformer", "Geneformer weights",
     "A single-cell transformer for perturbation and network questions.",
     "https://huggingface.co/ctheodoris/Geneformer", 0.0,
     "Apache-2.0", ""),
    ("prott5", "ProtT5 weights",
     "Protein embeddings, an alternative to ESM-2.",
     "https://huggingface.co/Rostlab/prot_t5_xl_uniref50", 0.0, "MIT", ""),
):
    _ADDBULK(key=_key, name=_name, category="AI models", profile="complete",
             why=_why, url=_url, size_gb=_size, licence=_licence, note=_note)


# -------------------------------------------------------------------- cache
for _key, _name, _why, _url in (
    ("uniprot_entry", "UniProt entries",
     "One accession at a time. The ones you look at become local.",
     "https://rest.uniprot.org/uniprotkb/"),
    ("pdb_entry", "PDB structures",
     "You will open perhaps fifty, not 240,000.",
     "https://files.rcsb.org/download/"),
    ("alphafold_entry", "AlphaFold structures",
     "Per accession, when a structure is actually wanted.",
     "https://alphafold.ebi.ac.uk/api/prediction/"),
    ("pubmed_abstract", "PubMed abstracts",
     "Papers you cite, kept with the project.",
     "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"),
    ("chembl_compound", "ChEMBL compounds",
     "Single compounds, before the whole database is worth 5 GB.",
     "https://www.ebi.ac.uk/chembl/api/data/"),
):
    _add(key=_key, name=_name, category="On demand", tier="cache",
         profile="essential", why=_why, url=_url, licence="see source")

# ------------------------------------------------------------------- online
for _key, _name, _why, _url, _note in (
    ("clinvar", "ClinVar", "Reclassified every week; a copy goes stale.",
     "https://www.ncbi.nlm.nih.gov/clinvar/", ""),
    ("dbsnp", "dbSNP", "Enormous, and you want one variant at a time.",
     "https://www.ncbi.nlm.nih.gov/snp/", ""),
    ("geo", "GEO datasets", "New studies daily.",
     "https://www.ncbi.nlm.nih.gov/geo/", ""),
    ("pubchem", "PubChem", "Terabytes; per-compound lookup is the sane route.",
     "https://pubchem.ncbi.nlm.nih.gov/", ""),
    ("blast_web", "NCBI BLAST (web service)",
     "Runs on NCBI's hardware against databases newer than any local copy.",
     "https://blast.ncbi.nlm.nih.gov/", ""),
    ("kegg", "KEGG", "Bulk distribution needs a licence through Pathway "
     "Solutions, so only the REST interface is used and nothing is stored.",
     "https://www.kegg.jp/", "Licence, not size, decides this one."),
    ("idr_images", "Imaging repositories (IDR, Cell Painting, RxRx)",
     "Hundreds of terabytes. Plan a slice in the Cell Viewer dataset tab.",
     "https://idr.openmicroscopy.org/", ""),
):
    _add(key=_key, name=_name, category="Live query", tier="online",
         profile="essential", why=_why, url=_url, licence="see source",
         note=_note)


# ------------------------------------------------------------------ profiles
def sources_for(profile: str) -> list[Source]:
    """Everything a profile includes, counting the profiles beneath it."""
    if profile not in PROFILES:
        raise ValueError(
            f"{profile!r} is not a profile. Choose from: "
            f"{', '.join(PROFILE_ORDER)}.")
    allowed = set(PROFILE_ORDER[:PROFILE_ORDER.index(profile) + 1])
    return [s for s in CATALOGUE.values()
            if s.profile in allowed and s.tier != "bulk"]


def bulk_archives() -> dict:
    """The complete archives, with what to use instead of each."""
    rows = []
    for source in CATALOGUE.values():
        if source.tier != "bulk":
            continue
        row = source.as_row()
        row["use_instead"] = _INSTEAD.get(
            source.key,
            _MODEL_REQUIREMENT if source.category == "AI models" else "")
        rows.append(row)
    known = sum(s.size_gb for s in CATALOGUE.values()
                if s.tier == "bulk" and s.size_gb)
    return {"archives": rows, "count": len(rows),
            "size_if_you_took_them_all_gb": round(known, 1),
            "why_not_in_a_profile": BULK_RATIONALE,
            "limitations": [
                "One of these has no published size recorded here, so the "
                "total is a floor, not a total.",
                "Taking one is a deliberate choice, not a default. Nothing in "
                "the application needs any of them."]}


_INSTEAD = {
    "pdb_archive": "Per-entry fetch from files.rcsb.org, cached after the "
                   "first time. Fifty structures is a few tens of megabytes.",
    "blast_nt": "The NCBI BLAST web service, which runs on their hardware "
                "against a database newer than any local copy.",
    "blast_nr": "The NCBI BLAST web service, or Swiss-Prot locally for a "
                "reviewed-only search.",
    "trembl": "Swiss-Prot, which is 90 MB and covers reviewed proteins, plus "
              "per-accession UniProt fetches for the rest.",
    "pubmed_baseline": "The Europe PMC and NCBI APIs per paper, with the "
                       "papers you cite kept in the project.",
}

#: Model weights have no API substitute, so the entry says what they need
#: instead of what to use in their place.
_MODEL_REQUIREMENT = (
    "Weights, so there is no online alternative: a model is loaded once and "
    "run on every input. Whether to take it is decided by the hardware, not "
    "by the disk.")


def profile_summary(profile: str) -> dict:
    sources = sources_for(profile)
    to_download = [s for s in sources if s.tier == "local"]
    known = [s for s in to_download if s.size_gb]
    unknown = [s for s in to_download if not s.size_gb]
    verified = sum(s.size_gb for s in known if s.size_verified)
    estimated = sum(s.size_gb for s in known if not s.size_verified)
    return {
        "profile": profile, "label": PROFILES[profile]["label"],
        "about": PROFILES[profile]["about"],
        "downloads": len(to_download),
        "fetched_on_demand": sum(1 for s in sources if s.tier == "cache"),
        "live_only": sum(1 for s in sources if s.tier == "online"),
        "size_verified_gb": round(verified, 2),
        "size_estimated_gb": round(estimated, 2),
        "size_total_gb": round(verified + estimated, 2),
        "sources_with_no_size": [s.name for s in unknown],
        "size_caveat": (
            "Verified figures came from the provider. Estimates are for "
            "planning only; the real size is read from the server before "
            "anything is written."),
    }


# ------------------------------------------------------------------ the disk
def inspect_disk(folder: str) -> dict:
    """Free space where the data would go, and what is already there."""
    target = os.path.abspath(os.path.expanduser(folder))
    # A drive that is not mounted has to be refused rather than measured: on
    # Windows, D:\data on a disk that is not there would otherwise climb to a
    # root that does exist and report the wrong disk's free space.
    drive = os.path.splitdrive(target)[0]
    if drive and not os.path.isdir(drive + os.sep):
        raise ValueError(
            f"{drive} is not mounted, so there is no disk to measure at "
            f"{folder}.")
    parent = target
    while parent and not os.path.isdir(parent):
        new_parent = os.path.dirname(parent)
        if new_parent == parent:
            break
        parent = new_parent
    if not os.path.isdir(parent):
        raise ValueError(f"No disk is mounted at {folder}.")
    usage = shutil.disk_usage(parent)
    installed = read_manifest(target)
    return {
        "folder": target, "exists": os.path.isdir(target),
        # The folder may not exist yet, so the free space is that of the
        # nearest folder above it that does. Naming it keeps the figure
        # honest when the two are far apart.
        "measured_at": parent,
        "measured_at_is_the_folder": os.path.normpath(parent)
                                     == os.path.normpath(target),
        "total_gb": round(usage.total / 1e9, 2),
        "used_gb": round(usage.used / 1e9, 2),
        "free_gb": round(usage.free / 1e9, 2),
        "already_installed": len(installed),
        "installed_gb": round(
            sum(e.get("bytes", 0) for e in installed.values()) / 1e9, 2),
    }


def read_manifest(folder: str) -> dict:
    path = os.path.join(os.path.abspath(os.path.expanduser(folder)),
                        MANIFEST_NAME)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data.get("sources", {}) if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_manifest(folder: str, sources: dict) -> str:
    target = os.path.abspath(os.path.expanduser(folder))
    os.makedirs(target, exist_ok=True)
    path = os.path.join(target, MANIFEST_NAME)
    payload = {"written_utc": datetime.now(timezone.utc).isoformat(),
               "sources": sources}
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    os.replace(tmp, path)
    return path


# --------------------------------------------------------------------- plans
def plan(profile: str, folder: str, replace: bool = False) -> dict:
    """What would be fetched, what is already there, and whether it fits."""
    disk = inspect_disk(folder)
    installed = read_manifest(folder)
    wanted = [s for s in sources_for(profile) if s.tier == "local"]

    download, skip = [], []
    for source in wanted:
        record = installed.get(source.key)
        if record and not replace:
            skip.append({"source": source.name, "key": source.key,
                         "installed_utc": record.get("installed_utc"),
                         "bytes": record.get("bytes"),
                         "reason": "already on this disk"})
        else:
            download.append(source.as_row())

    needed = sum(s.size_gb for s in wanted
                 if not (installed.get(s.key) and not replace))
    headroom = disk["free_gb"] - needed
    fits = headroom > 0
    blocked = []
    if not fits:
        blocked.append(
            f"This profile needs about {needed:.0f} GB and {disk['free_gb']:.0f} "
            f"GB is free at {disk['measured_at']}. Choose a smaller profile, or "
            f"a folder on a disk with room.")
    elif headroom < max(5.0, needed * 0.1):
        blocked.append(
            f"It fits, but only {headroom:.0f} GB would be left. Downloads "
            f"need room to unpack, usually about the same again for an archive.")
    return {
        "profile": profile, "folder": disk["folder"], "disk": disk,
        "to_download": download, "to_skip": skip,
        "download_count": len(download), "skip_count": len(skip),
        "estimated_download_gb": round(needed, 2),
        "free_after_gb": round(headroom, 2),
        "fits": fits, "warnings": blocked,
        "replace_existing": replace,
        "method": "Comparing the profile against the manifest already on this "
                  "disk, then against the free space.",
        "limitations": [
            "Sizes are the catalogue's; the real size is read from the server "
            "before each file is written.",
            "An archive needs room to unpack as well as to download.",
            "Nothing is downloaded by a plan."],
    }


def check_updates(folder: str, head=None) -> dict:
    """Which installed files the server says have changed.

    `head` is a callable taking a URL and returning a dict of response
    headers, so this can be tested and so the network layer stays replaceable.
    """
    installed = read_manifest(folder)
    if not installed:
        return {"folder": folder, "installed": 0, "updates": [],
                "unchanged": [], "unknown": [],
                "note": "Nothing is installed in this folder yet."}
    if head is None:
        from urllib.request import Request, urlopen

        def head(url):
            request = Request(url, method="HEAD")
            with urlopen(request, timeout=30) as response:
                return {k.lower(): v for k, v in response.headers.items()}

    updates, unchanged, unknown = [], [], []
    for key, record in sorted(installed.items()):
        source = CATALOGUE.get(key)
        url = record.get("url") or (source.url if source else "")
        if not url:
            unknown.append({"key": key, "reason": "no URL recorded"})
            continue
        try:
            headers = head(url)
        except Exception as exc:
            unknown.append({"key": key, "reason": f"could not ask: {exc}"})
            continue
        etag = headers.get("etag", "")
        modified = headers.get("last-modified", "")
        length = headers.get("content-length", "")
        changed = []
        if etag and record.get("etag") and etag != record["etag"]:
            changed.append("the file's tag changed")
        if modified and record.get("last_modified") and modified != record["last_modified"]:
            changed.append(f"the server copy is dated {modified}")
        if length and record.get("bytes") and int(length) != int(record["bytes"]):
            changed.append(
                f"the size changed from {int(record['bytes']):,} to "
                f"{int(length):,} bytes")
        entry = {"key": key,
                 "name": source.name if source else key,
                 "installed_utc": record.get("installed_utc"),
                 "server_etag": etag, "server_last_modified": modified,
                 "server_bytes": int(length) if length else None}
        if changed:
            entry["changed"] = changed
            updates.append(entry)
        elif etag or modified or length:
            unchanged.append(entry)
        else:
            unknown.append({"key": key,
                            "reason": "the server sent nothing to compare"})
    return {
        "folder": folder, "installed": len(installed),
        "updates": updates, "unchanged": unchanged, "unknown": unknown,
        "update_count": len(updates),
        "method": "A HEAD request per installed file, comparing the tag, the "
                  "date and the size against what was recorded on install.",
        "limitations": [
            "A server that sends no tag, date or length cannot be checked "
            "this way; those are listed as unknown rather than as unchanged.",
            "A changed size or date means the file differs, not that the new "
            "one is better. Reactome and Ensembl publish on a release cycle; "
            "mid-analysis is the wrong moment to replace a reference.",
            "Replacing a reference changes results. Finish what you are "
            "running first."],
    }


def rate_limit_note(has_api_key: bool) -> dict:
    """What the NCBI limit means for anything that loops."""
    limit = NCBI_RATE_LIMIT_WITH_KEY if has_api_key else NCBI_RATE_LIMIT_NO_KEY
    return {
        "requests_per_second": limit,
        "has_api_key": has_api_key,
        "what_it_means": (
            f"{limit} requests a second. A loop over 20,000 genes would take "
            f"about {20000 / limit / 60:.0f} minutes of waiting alone, which "
            f"is why anything that iterates is in the download list rather "
            f"than the live list."),
        "how_to_raise_it": (
            "" if has_api_key else
            "An NCBI account gives a free API key and raises the limit to "
            "10 a second. It takes a couple of minutes and changes nothing "
            "else."),
    }


# --------------------------------------------------------------- the cache
#: Default ceiling for the on-demand cache. Small, because the things in it
#: are small: a PDB entry is usually well under a megabyte compressed.
CACHE_BUDGET_GB = 2.0
CACHE_FOLDER = "cache"


def cache_status(folder: str, budget_gb: float = CACHE_BUDGET_GB) -> dict:
    """What the fetched-on-demand files add up to, and what would be dropped.

    Deleting a file straight after use is the wrong instinct even though it
    sounds tidy: a structure opened once is usually opened again, and keeping
    it costs a fraction of a megabyte. A ceiling with least-recently-used
    eviction gets the same disk guarantee without the re-downloads.
    """
    root = os.path.join(os.path.abspath(os.path.expanduser(folder)),
                        CACHE_FOLDER)
    files = []
    total = 0
    if os.path.isdir(root):
        for base, _dirs, names in os.walk(root):
            for name in names:
                path = os.path.join(base, name)
                try:
                    stat = os.stat(path)
                except OSError:
                    continue
                files.append({"path": path, "bytes": stat.st_size,
                              "last_used": stat.st_atime})
                total += stat.st_size
    files.sort(key=lambda f: f["last_used"])
    budget = budget_gb * 1e9
    over = total - budget
    would_drop, freed = [], 0
    for entry in files:
        if freed >= over or over <= 0:
            break
        would_drop.append(entry)
        freed += entry["bytes"]
    return {
        "folder": root, "files": len(files),
        "size_gb": round(total / 1e9, 4), "budget_gb": budget_gb,
        "over_budget_gb": round(max(over, 0) / 1e9, 4),
        "within_budget": over <= 0,
        "would_evict": len(would_drop),
        "would_free_gb": round(freed / 1e9, 4),
        "policy": "Least recently used is dropped first, and only when the "
                  "cache is over its ceiling.",
        "limitations": [
            "Eviction uses the file's access time. A filesystem mounted with "
            "noatime does not update it, and then eviction order is "
            "effectively arbitrary.",
            "An evicted file is fetched again next time it is needed, so "
            "eviction costs a download, not data."],
    }


def prune_cache(folder: str, budget_gb: float = CACHE_BUDGET_GB,
                dry_run: bool = True) -> dict:
    """Bring the cache back under its ceiling, oldest use first."""
    status = cache_status(folder, budget_gb)
    if status["within_budget"]:
        return {**status, "removed": 0, "dry_run": dry_run,
                "note": "Already within the ceiling; nothing was removed."}
    root = status["folder"]
    files = []
    for base, _dirs, names in os.walk(root):
        for name in names:
            path = os.path.join(base, name)
            try:
                stat = os.stat(path)
            except OSError:
                continue
            files.append((stat.st_atime, stat.st_size, path))
    files.sort()
    over = status["size_gb"] * 1e9 - budget_gb * 1e9
    removed, freed = [], 0
    for _atime, size, path in files:
        if freed >= over:
            break
        if not dry_run:
            try:
                os.remove(path)
            except OSError:
                continue
        removed.append(path)
        freed += size
    after = status if dry_run else cache_status(folder, budget_gb)
    return {**after,
            "removed": len(removed), "removed_bytes": freed,
            "dry_run": dry_run,
            "note": ("Nothing was deleted; this is what would go."
                     if dry_run else
                     f"{len(removed)} file(s) removed, "
                     f"{freed / 1e6:.1f} MB freed.")}
