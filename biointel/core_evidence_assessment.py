"""Transparent rule-based evidence grading and contradiction screening.

Scores are review-priority heuristics, not probabilities, clinical grades or
formal systematic-review risk-of-bias assessments.
"""
from __future__ import annotations
from collections import defaultdict
import re

EXPERIMENTAL_WEIGHTS = {
    "direct_biochemical": 4.0,
    "structural": 3.5,
    "genetic_perturbation": 4.0,
    "functional_perturbation": 3.5,
    "coimmunoprecipitation": 3.0,
    "pull_down": 3.0,
    "proximity_assay": 2.5,
    "imaging_colocalization": 1.5,
    "omics_correlation": 1.0,
    "computational_prediction": 0.5,
    "review": 0.5,
    "unspecified": 0.75,
}
#: Which way a relation points. Records arrive from different databases and
#: different extractors, so the same claim turns up as a noun ("activation"),
#: a verb ("activates") or a phrase ("positively regulates"). Only the noun
#: forms were listed here, so a record saying "activates" carried no polarity
#: and could not contradict one saying "inhibits": the conflict detector
#: reported nothing while looking straight at a contradiction.
RELATION_POLARITY = {
    # positive
    "activation": 1, "activates": 1, "activate": 1, "activated_by": 1,
    "transcriptional_activation": 1, "upregulation": 1, "upregulates": 1,
    "up_regulates": 1, "induction": 1, "induces": 1, "induce": 1,
    "positive_regulation": 1, "positively_regulates": 1, "promotes": 1,
    "promotion": 1, "stimulates": 1, "stimulation": 1, "enhances": 1,
    "increases": 1, "agonist": 1, "agonism": 1,
    # negative
    "inhibition": -1, "inhibits": -1, "inhibit": -1, "inhibited_by": -1,
    "transcriptional_repression": -1, "repression": -1, "represses": -1,
    "downregulation": -1, "downregulates": -1, "down_regulates": -1,
    "negative_regulation": -1, "negatively_regulates": -1,
    "suppresses": -1, "suppression": -1, "blocks": -1, "decreases": -1,
    "antagonist": -1, "antagonism": -1, "disrupts": -1,
}

#: Field names a record may use for the two things a claim is about. The
#: database a record came from is in "source" in some feeds and the upstream
#: entity in others, so "source" is read as an entity only when no clearer
#: field is present AND it does not name a database this build knows.
SUBJECT_FIELDS = ("subject", "entity_a", "source_entity", "source_node",
                  "regulator", "gene_a", "protein_a", "from")
OBJECT_FIELDS = ("object", "entity_b", "target_entity", "target_node",
                 "target", "gene_b", "protein_b", "to")

#: Database names that turn up in a record's "source" field. A record whose
#: "source" is one of these is telling you where it came from, not what it is
#: about.
_KNOWN_DATABASES = frozenset(x.casefold() for x in (
    "BioGRID", "IntAct", "STRING", "Reactome", "SIGNOR", "OmniPath",
    "KEGG", "UniProt", "NCBI Gene", "NCBI", "Ensembl", "ChEMBL",
    "Europe PMC", "PubMed", "GO", "Gene Ontology", "DisGeNET", "OpenTargets",
    "Open Targets", "HPA", "Human Protein Atlas", "PDB", "AlphaFold",
    "DrugBank", "ClinVar", "COSMIC", "GTEx", "GEO", "ArrayExpress",
    "TRRUST", "RegNetwork", "miRTarBase", "PhosphoSitePlus", "Pathway Commons",
    "WikiPathways", "InterPro", "Pfam", "Rhea", "BRENDA", "MetaCyc",
    "HMDB", "PubChem", "ChEBI", "CellMarker", "PanglaoDB", "CellxGene",
    "literature", "manual", "unknown",
))


def _norm(value):
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_")

def _entity(record, fields):
    for field in fields:
        value = str(record.get(field) or "").strip()
        if value:
            return value
    return ""


def _pair_key(record):
    a = _entity(record, SUBJECT_FIELDS)
    b = _entity(record, OBJECT_FIELDS)
    if not a:
        # "source" means the database in most feeds and the upstream entity
        # in a few. Using it blindly grouped records by database name, so
        # two databases reporting opposite signs for one pair never met.
        candidate = str(record.get("source") or "").strip()
        if candidate and candidate.casefold() not in _KNOWN_DATABASES:
            a = candidate
    if not a or not b:
        return None
    relation = _norm(record.get("relation") or "")
    if relation in {"physical_interaction","ppi","binding"}:
        relation = "physical_interaction"
    # For signed directed relationships retain orientation.
    if relation in RELATION_POLARITY:
        return (a.casefold(), b.casefold(), "signed_regulation", "directed")
    if record.get("direction") == "directed":
        return (a.casefold(), b.casefold(), relation, "directed")
    return (*sorted((a.casefold(), b.casefold())), relation, "undirected")

def grade_evidence_record(record: dict) -> dict:
    """Assign an interpretable evidence-strength band from supplied metadata."""
    kind = _norm(record.get("evidence_type") or "unspecified")
    # Recognise common spelling variants without silently upgrading unknown types.
    aliases = {
        "co_ip": "coimmunoprecipitation", "co_immunoprecipitation": "coimmunoprecipitation",
        "coimmunoprecipitation_assay": "coimmunoprecipitation",
        "pull_down_assay": "pull_down", "crispr_perturbation": "genetic_perturbation",
        "knockout": "genetic_perturbation", "knockdown": "genetic_perturbation",
        "molecular_docking": "computational_prediction", "in_silico": "computational_prediction",
        "rna_seq_correlation": "omics_correlation",
    }
    kind = aliases.get(kind, kind)
    weight = EXPERIMENTAL_WEIGHTS.get(kind, 0.5)
    experimental = _norm(record.get("experimental") or "unknown")
    if experimental in {"false","no","computational","in_silico","predicted"}:
        weight = min(weight, EXPERIMENTAL_WEIGHTS["computational_prediction"])
    elif experimental in {"true","yes","experimental"} and kind in {"unspecified","computational_prediction"}:
        # A generic experimental flag cannot specify the assay quality.
        weight = EXPERIMENTAL_WEIGHTS["unspecified"]
    has_citation = any(str(record.get(k) or "").strip() for k in ("pmid","pmcid","doi","source_id"))
    if not has_citation:
        weight *= 0.75
    if weight >= 3.5:
        band = "stronger experimental support"
    elif weight >= 2.0:
        band = "moderate experimental support"
    elif weight >= 1.0:
        band = "limited / indirect support"
    else:
        band = "computational or weakly specified support"
    return {
        "evidence_type_normalized":kind, "review_weight":round(weight,2),
        "support_band":band, "citation_identifier_present":has_citation,
        "grading_basis":"assay-type heuristic + experimental flag + citation metadata",
        "warning":"Heuristic review aid; not a probability, formal risk-of-bias score, or proof."
    }

def assess_evidence_records(records: list[dict]) -> dict:
    """Grade records and flag conflicting signed claims for the same directed pair."""
    if not records:
        raise ValueError("No evidence records supplied.")
    graded=[]
    groups=defaultdict(list)
    for record in records:
        item=dict(record)
        item.update(grade_evidence_record(record))
        item["polarity"]=RELATION_POLARITY.get(_norm(record.get("relation")), None)
        item["pair_key"]=_pair_key(record)
        graded.append(item)
        if item["pair_key"]:
            groups[item["pair_key"]].append(item)
    conflicts=[]
    for key, group in groups.items():
        signs={x["polarity"] for x in group if x["polarity"] in (-1,1)}
        if len(signs)>1:
            conflicts.append({
                "pair_key":key,
                "records":len(group),
                "positive_records":sum(x["polarity"]==1 for x in group),
                "negative_records":sum(x["polarity"]==-1 for x in group),
                "pmids":sorted({str(x.get("pmid")) for x in group if x.get("pmid")}),
                "status":"conflicting_signed_evidence",
                "warning":"Review species, cell type, stimulus, time, assay and experimental context before interpreting."
            })
    counts={}
    for item in graded:
        counts[item["support_band"]]=counts.get(item["support_band"],0)+1
    return {
        "records":graded, "record_count":len(graded),
        "support_band_counts":counts, "conflicts":conflicts,
        "conflict_count":len(conflicts),
        "limitations":[
            "Evidence weights are transparent heuristics, not calibrated probabilities.",
            "Assay types differ in what they establish; no universal ranking fits every molecular claim.",
            "The engine does not inspect full papers, methods, controls, sample size or statistical validity.",
            "Conflicting claims may reflect context-specific biology rather than irreproducibility.",
            "No claim is automatically accepted, rejected or written into the network."
        ]
    }
