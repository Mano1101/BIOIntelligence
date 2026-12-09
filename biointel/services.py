"""BIOINTELLIGENCE — external scientific database services.

Every function records which database and version answered, and the retrieval
date, so results stay traceable (spec section 21/24).

Databases used
  UniProt REST          https://rest.uniprot.org
  Human Protein Atlas   https://www.proteinatlas.org/api/search_download.php
  GTEx Portal API v2    https://gtexportal.org/api/v2
  AlphaFold DB          https://alphafold.ebi.ac.uk/api
  ESMFold (ESM Atlas)   https://api.esmatlas.com
  NCBI E-utilities      https://eutils.ncbi.nlm.nih.gov
"""
from __future__ import annotations

import datetime as dt
import re

import requests

UA = {"User-Agent": "BIOINTELLIGENCE/0.1 (desktop research platform)"}

UNIPROT_SEARCH = "https://rest.uniprot.org/uniprotkb/search"
UNIPROT_FASTA = "https://rest.uniprot.org/uniprotkb/{acc}.fasta"
HPA_API = "https://www.proteinatlas.org/api/search_download.php"
GTEX = "https://gtexportal.org/api/v2"
AFDB_API = "https://alphafold.ebi.ac.uk/api/prediction/{acc}"
ESMFOLD_URL = "https://api.esmatlas.com/foldSequence/v1/pdb/"
NCBI_EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
NCBI_ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"

COLABFOLD_URL = "https://colab.research.google.com/github/sokrypton/ColabFold/blob/main/AlphaFold2.ipynb"
AF_SERVER_URL = "https://alphafoldserver.com/"
ESMFOLD_MAX_LEN = 400

ACC_RE = re.compile(r"^([OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9]([A-Z][A-Z0-9]{2}[0-9]){1,2})$")

# HPA column specifiers (see proteinatlas.org/about/help/dataaccess)
HPA_COLUMNS = "g,gs,eg,gd,up,pc,upbp,di,rnats,rnatsm,rnaclsm,rnabcsm,rnascsm,scl"


class ServiceError(Exception):
    """A database could not answer. The message is shown to the user as-is."""


def _today() -> str:
    return dt.date.today().isoformat()


def _get(url, timeout=60, **kw):
    try:
        r = requests.get(url, headers=UA, timeout=timeout, **kw)
    except requests.RequestException as e:
        raise ServiceError(
            "Could not connect. Check your internet connection and try again.\n"
            f"({e.__class__.__name__})") from e
    return r


# =================================================================== UniProt
def search_uniprot(query: str, organism: str = "", limit: int = 25) -> list[dict]:
    q = (query or "").strip()
    if not q:
        return []
    full = f"accession:{q.upper()}" if ACC_RE.match(q.upper()) else f"({q})"
    o = (organism or "").strip()
    if o:
        full += f" AND (organism_id:{o})" if o.isdigit() else f' AND (organism_name:"{o}")'
    params = {"query": full, "format": "json", "size": str(limit),
              "fields": "accession,id,protein_name,gene_primary,organism_name,length,reviewed"}
    r = _get(UNIPROT_SEARCH, params=params)
    if r.status_code != 200:
        raise ServiceError(f"UniProt search failed (HTTP {r.status_code}).")
    out = []
    for e in r.json().get("results", []):
        pd = e.get("proteinDescription", {})
        rec = pd.get("recommendedName") or (pd.get("submissionNames") or [{}])[0]
        genes = e.get("genes") or [{}]
        out.append({
            "accession": e.get("primaryAccession", ""),
            "entry": e.get("uniProtkbId", ""),
            "protein": (rec or {}).get("fullName", {}).get("value", ""),
            "gene": (genes[0].get("geneName") or {}).get("value", ""),
            "organism": e.get("organism", {}).get("scientificName", ""),
            "length": e.get("sequence", {}).get("length", ""),
            "reviewed": "TrEMBL" if "unreviewed" in e.get("entryType", "").lower() else "Swiss-Prot",
        })
    return out


def fetch_uniprot_fasta(accession: str) -> tuple[str, str]:
    """Return (header, sequence) for a UniProt accession."""
    r = _get(UNIPROT_FASTA.format(acc=accession.strip().upper()))
    if r.status_code != 200:
        raise ServiceError(f"Could not download {accession} from UniProt (HTTP {r.status_code}).")
    lines = r.text.strip().splitlines()
    if not lines:
        raise ServiceError(f"UniProt returned nothing for {accession}.")
    return lines[0].lstrip(">"), "".join(lines[1:])


# ====================================================== Human Protein Atlas
def hpa_lookup(gene: str) -> list[dict]:
    """Gene annotation + tissue/cell-line specificity from the Human Protein Atlas.

    Note: the '... specific nTPM' fields list only the tissues where the gene is
    ENRICHED. A gene with 'Low tissue specificity' returns null there — that means
    broadly expressed, not 'not expressed'. Use GTEx for a full tissue profile.
    """
    g = (gene or "").strip()
    if not g:
        raise ServiceError("Please enter a gene name or Ensembl ID.")
    params = {"search": g, "format": "json", "columns": HPA_COLUMNS, "compress": "no"}
    r = _get(HPA_API, params=params, timeout=90)
    if r.status_code != 200:
        raise ServiceError(f"Human Protein Atlas returned HTTP {r.status_code}.")
    try:
        data = r.json()
    except ValueError:
        raise ServiceError("Human Protein Atlas returned an unreadable response. Try again later.")
    if not isinstance(data, list):
        data = [data]
    out = []
    for rec in data:
        out.append({
            "gene": rec.get("Gene", ""),
            "synonyms": _as_list(rec.get("Gene synonym")),
            "ensembl": rec.get("Ensembl", ""),
            "description": rec.get("Gene description", ""),
            "uniprot": _as_list(rec.get("Uniprot")),
            "protein_class": _as_list(rec.get("Protein class")),
            "biological_process": _as_list(rec.get("Biological process")),
            "disease": _as_list(rec.get("Disease involvement")),
            "tissue_specificity": rec.get("RNA tissue specificity", "") or "",
            "tissue_ntpm": _as_num_dict(rec.get("RNA tissue specific nTPM")),
            "cellline_ntpm": _as_num_dict(rec.get("RNA cell line specific nTPM")),
            "blood_ntpm": _as_num_dict(rec.get("RNA blood cell specific nTPM")),
            "singlecell_ntpm": _as_num_dict(rec.get("RNA single cell type specific nTPM")),
            "subcellular": _as_list(rec.get("Subcellular location")),
            "_source": "Human Protein Atlas (proteinatlas.org)",
            "_retrieved": _today(),
        })
    return out


def _as_list(v) -> list[str]:
    if v is None or v == "":
        return []
    if isinstance(v, list):
        return [str(x) for x in v if str(x).strip()]
    return [s.strip() for s in str(v).split(",") if s.strip()]


def _as_num_dict(v) -> dict[str, float]:
    """HPA returns these as {name: "12.3"} (strings) or null."""
    if not isinstance(v, dict):
        return {}
    out = {}
    for k, val in v.items():
        try:
            out[str(k)] = float(val)
        except (TypeError, ValueError):
            continue
    return out


# =============================================================== GTEx v2
# gtex_v10 currently returns empty results for medianGeneExpression, so v8 is
# the default: it is stable and returns correct per-tissue medians.
GTEX_DATASET = "gtex_v8"


def gtex_resolve_gene(gene: str) -> list[dict]:
    """Gene symbol or Ensembl ID -> versioned GENCODE IDs."""
    g = (gene or "").strip()
    if not g:
        raise ServiceError("Please enter a gene symbol.")
    r = _get(f"{GTEX}/reference/gene", params={"geneId": g, "itemsPerPage": 50})
    if r.status_code != 200:
        raise ServiceError(f"GTEx gene lookup failed (HTTP {r.status_code}).")
    data = r.json().get("data", [])
    return [{
        "gencodeId": d.get("gencodeId", ""),
        "geneSymbol": d.get("geneSymbol", ""),
        "chromosome": d.get("chromosome", ""),
        "description": d.get("description", "") or d.get("geneType", ""),
    } for d in data if d.get("gencodeId")]


def gtex_median_expression(gencode_id: str, dataset: str = GTEX_DATASET) -> dict:
    """Median expression (TPM) of one gene across GTEx tissues."""
    gid = (gencode_id or "").strip()
    if not gid:
        raise ServiceError("No GENCODE ID given.")
    params = {"gencodeId": gid, "datasetId": dataset, "itemsPerPage": 1000}
    r = _get(f"{GTEX}/expression/medianGeneExpression", params=params, timeout=90)
    if r.status_code != 200:
        raise ServiceError(f"GTEx expression lookup failed (HTTP {r.status_code}).")
    data = r.json().get("data", [])
    if not data:
        raise ServiceError(
            f"GTEx has no median expression for {gid} in {dataset}.\n"
            "Check the gene symbol, or try the Human Protein Atlas tab.")
    rows = []
    for d in data:
        try:
            val = float(d.get("median", 0) or 0)
        except (TypeError, ValueError):
            continue
        rows.append({"tissue": str(d.get("tissueSiteDetailId", "")).replace("_", " "),
                     "value": val, "unit": d.get("unit", "TPM")})
    rows.sort(key=lambda r: r["value"], reverse=True)
    return {
        "gencodeId": gid,
        "symbol": data[0].get("geneSymbol", ""),
        "unit": data[0].get("unit", "TPM"),
        "rows": rows,
        "_source": f"GTEx Portal API v2 ({dataset})",
        "_retrieved": _today(),
    }


# ========================================================= NCBI (sequences)
def ncbi_fetch(accession: str, db: str = "nuccore", email: str = "") -> tuple[str, str]:
    """Fetch a FASTA record from NCBI. Returns (header, sequence)."""
    acc = (accession or "").strip()
    if not acc:
        raise ServiceError("Please enter an NCBI accession (e.g. NM_000546).")
    params = {"db": db, "id": acc, "rettype": "fasta", "retmode": "text"}
    if email:
        params["email"] = email
    r = _get(NCBI_EFETCH, params=params, timeout=90)
    if r.status_code != 200 or not r.text.startswith(">"):
        raise ServiceError(f"NCBI did not return a FASTA record for '{acc}'. Check the accession.")
    lines = r.text.strip().splitlines()
    return lines[0].lstrip(">"), "".join(l.strip() for l in lines[1:])


# ========================================================= structure (reused)
def predict_esmfold(seq: str, name: str = "query"):
    from . import core_struct as core
    seq = core.clean_sequence(seq)
    problems = core.validate_protein(seq)
    if problems:
        raise ServiceError("\n".join(problems))
    if len(seq) > ESMFOLD_MAX_LEN:
        raise ServiceError(
            f"The free ESMFold server accepts up to {ESMFOLD_MAX_LEN} residues (yours: {len(seq)}).\n"
            "Use 'Run AlphaFold2 in ColabFold' for longer proteins, then open the result here.")
    try:
        r = requests.post(ESMFOLD_URL, data=seq, timeout=300,
                          headers={**UA, "Content-Type": "application/x-www-form-urlencoded"})
    except requests.RequestException as e:
        raise ServiceError("Could not reach the ESMFold server. Check your internet, or try again "
                           f"later.\n({e.__class__.__name__})") from e
    if r.status_code != 200 or "ATOM" not in r.text:
        raise ServiceError(f"ESMFold server returned an error (HTTP {r.status_code}). The public "
                           "server is sometimes busy; try again shortly, or use ColabFold.")
    st = core.parse_pdb(r.text, title=name)
    st.source = "ESMFold"
    st.meta = {"Name": name, "Length": len(seq),
               "Method": "ESMFold (single sequence, no MSA)", "Retrieved": _today()}
    return st


def fetch_afdb(accession: str):
    from . import core_struct as core
    acc = (accession or "").strip().upper()
    if not acc:
        raise ServiceError("Please enter a UniProt accession, e.g. P04637")
    r = _get(AFDB_API.format(acc=acc))
    if r.status_code == 404:
        raise ServiceError(f"No AlphaFold DB model for '{acc}'. Check the UniProt accession, "
                           "or predict it from the sequence instead.")
    if r.status_code != 200:
        raise ServiceError(f"AlphaFold DB returned HTTP {r.status_code}.")
    entries = r.json()
    if not entries:
        raise ServiceError(f"No AlphaFold DB model for '{acc}'.")
    e = entries[0]
    text = None
    if e.get("pdbUrl"):
        pr = _get(e["pdbUrl"], timeout=120)
        if pr.status_code == 200 and "ATOM" in pr.text:
            text = pr.text
    if text is None and e.get("cifUrl"):
        cr = _get(e["cifUrl"], timeout=120)
        if cr.status_code == 200:
            text = core.cif_to_pdb(cr.text)
    if text is None:
        raise ServiceError("Could not download the structure file from AlphaFold DB.")
    st = core.parse_pdb(text, title=e.get("entryId", acc))
    st.source = "AlphaFold DB"
    st.meta = {
        "Entry": e.get("entryId", ""), "UniProt": e.get("uniprotAccession", acc),
        "Protein": e.get("uniprotDescription", ""), "Gene": e.get("gene", ""),
        "Organism": e.get("organismScientificName", ""),
        "Model created": e.get("modelCreatedDate", ""),
        "Model version": str(e.get("latestVersion", "")),
        "Global pLDDT": e.get("globalMetricValue", ""),
        "Retrieved": _today(),
        "Source": "AlphaFold DB (EMBL-EBI / Google DeepMind), CC-BY 4.0",
    }
    if e.get("paeDocUrl"):
        try:
            jr = _get(e["paeDocUrl"], timeout=120)
            if jr.status_code == 200:
                st.pae = core.parse_pae(jr.json())
        except Exception:
            st.pae = None
    return st


# ================================================================== STRING db
# API documented at https://string-db.org/help/api/
STRING = "https://string-db.org/api"
CALLER = "BIOINTELLIGENCE_desktop"

COMMON_SPECIES = [
    ("Homo sapiens (human)", 9606),
    ("Mus musculus (mouse)", 10090),
    ("Rattus norvegicus (rat)", 10116),
    ("Danio rerio (zebrafish)", 7955),
    ("Drosophila melanogaster (fly)", 7227),
    ("Caenorhabditis elegans (worm)", 6239),
    ("Saccharomyces cerevisiae (yeast)", 4932),
    ("Arabidopsis thaliana", 3702),
    ("Escherichia coli K-12", 511145),
]


def _string_ids(genes: list[str]) -> str:
    return "%0d".join(g.strip() for g in genes if g and g.strip())


def string_map_ids(genes: list[str], species: int = 9606) -> list[dict]:
    """Map gene symbols to STRING identifiers; also tells you what was not found."""
    if not genes:
        raise ServiceError("No genes given.")
    r = _get(f"{STRING}/tsv/get_string_ids",
             params={"identifiers": "\r".join(genes), "species": species,
                     "echo_query": 1, "caller_identity": CALLER}, timeout=90)
    if r.status_code != 200:
        raise ServiceError(f"STRING identifier mapping failed (HTTP {r.status_code}).")
    lines = [l for l in r.text.strip().splitlines() if l.strip()]
    if len(lines) < 2:
        return []
    head = lines[0].split("\t")
    out = []
    for line in lines[1:]:
        parts = line.split("\t")
        d = dict(zip(head, parts))
        out.append({"query": d.get("queryItem", ""), "stringId": d.get("stringId", ""),
                    "preferredName": d.get("preferredName", ""),
                    "annotation": d.get("annotation", "")})
    return out


def string_network(genes: list[str], species: int = 9606,
                   required_score: int = 400, add_nodes: int = 0) -> list[dict]:
    """Protein-protein interaction edges from STRING.

    required_score is STRING's combined confidence x1000: 150 low, 400 medium,
    700 high, 900 highest.
    """
    if len(genes) < 2:
        raise ServiceError("Give at least 2 genes to build a network.")
    params = {"identifiers": "\r".join(genes), "species": species,
              "required_score": required_score, "caller_identity": CALLER}
    if add_nodes:
        params["add_nodes"] = add_nodes
    r = _get(f"{STRING}/tsv/network", params=params, timeout=120)
    if r.status_code != 200:
        raise ServiceError(f"STRING network request failed (HTTP {r.status_code}).")
    lines = [l for l in r.text.strip().splitlines() if l.strip()]
    if len(lines) < 2:
        return []
    head = lines[0].split("\t")
    edges = []
    for line in lines[1:]:
        d = dict(zip(head, line.split("\t")))
        try:
            score = float(d.get("score", 0))
        except ValueError:
            continue
        edges.append({"a": d.get("preferredName_A", ""), "b": d.get("preferredName_B", ""),
                      "score": score,
                      "experimental": _f(d.get("escore")), "database": _f(d.get("dscore")),
                      "coexpression": _f(d.get("ascore")), "textmining": _f(d.get("tscore"))})
    return edges


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def string_enrichment(genes: list[str], species: int = 9606) -> list[dict]:
    """Functional enrichment from STRING: GO, KEGG, Reactome, WikiPathways and more.

    STRING uses the whole genome as background unless one is supplied, and reports
    a Benjamini-Hochberg FDR.
    """
    if len(genes) < 2:
        raise ServiceError("Give at least 2 genes for enrichment.")
    r = _get(f"{STRING}/json/enrichment",
             params={"identifiers": "\r".join(genes), "species": species,
                     "caller_identity": CALLER}, timeout=180)
    if r.status_code != 200:
        raise ServiceError(f"STRING enrichment failed (HTTP {r.status_code}).")
    try:
        data = r.json()
    except ValueError:
        raise ServiceError("STRING returned an unreadable enrichment response.")
    out = []
    for d in data:
        genes_in = d.get("preferredNames") or d.get("inputGenes") or []
        if isinstance(genes_in, str):
            genes_in = [g for g in genes_in.split(",") if g]
        out.append({
            "category": d.get("category", ""),
            "term": d.get("term", ""),
            "description": d.get("description", ""),
            "n_genes": int(d.get("number_of_genes", 0) or 0),
            "n_background": int(d.get("number_of_genes_in_background", 0) or 0),
            "p": float(d.get("p_value", 1.0) or 1.0),
            "fdr": float(d.get("fdr", 1.0) or 1.0),
            "genes": list(genes_in),
        })
    out.sort(key=lambda d: d["fdr"])
    return out


STRING_CATEGORY_NAMES = {
    "Process": "GO Biological Process", "Function": "GO Molecular Function",
    "Component": "GO Cellular Component", "KEGG": "KEGG Pathways",
    "RCTM": "Reactome Pathways", "WikiPathways": "WikiPathways",
    "Pfam": "Pfam Domains", "InterPro": "InterPro Domains", "SMART": "SMART Domains",
    "Keyword": "UniProt Keywords", "NetworkNeighborAL": "Local network cluster",
    "DISEASES": "Disease associations", "COMPARTMENTS": "Subcellular localisation",
    "TISSUES": "Tissue expression", "HPO": "Human Phenotype Ontology",
    "MPO": "Mammalian Phenotype Ontology",
}


# ============================================== Ensembl VEP + InterPro (M01/M03)
ENSEMBL = "https://rest.ensembl.org"
INTERPRO = "https://www.ebi.ac.uk/interpro/api"

VEP_SPECIES = [
    ("Human (GRCh38)", "homo_sapiens"), ("Mouse", "mus_musculus"),
    ("Rat", "rattus_norvegicus"), ("Zebrafish", "danio_rerio"),
    ("Fruit fly", "drosophila_melanogaster"), ("C. elegans", "caenorhabditis_elegans"),
]

# SO term -> (plain description, rough impact) as Ensembl ranks them
CONSEQUENCE_IMPACT = {
    "transcript_ablation": ("Whole transcript deleted", "HIGH"),
    "splice_acceptor_variant": ("Breaks the 3' splice site", "HIGH"),
    "splice_donor_variant": ("Breaks the 5' splice site", "HIGH"),
    "stop_gained": ("Introduces a premature stop codon", "HIGH"),
    "frameshift_variant": ("Shifts the reading frame", "HIGH"),
    "stop_lost": ("Removes the stop codon", "HIGH"),
    "start_lost": ("Removes the start codon", "HIGH"),
    "transcript_amplification": ("Transcript amplified", "HIGH"),
    "inframe_insertion": ("Inserts residues without shifting the frame", "MODERATE"),
    "inframe_deletion": ("Deletes residues without shifting the frame", "MODERATE"),
    "missense_variant": ("Changes one amino acid", "MODERATE"),
    "protein_altering_variant": ("Alters the protein", "MODERATE"),
    "splice_region_variant": ("Near a splice site", "LOW"),
    "synonymous_variant": ("Codon changes, amino acid does not", "LOW"),
    "stop_retained_variant": ("Stop codon retained", "LOW"),
    "coding_sequence_variant": ("In the coding sequence", "MODIFIER"),
    "5_prime_UTR_variant": ("In the 5' untranslated region", "MODIFIER"),
    "3_prime_UTR_variant": ("In the 3' untranslated region", "MODIFIER"),
    "intron_variant": ("Inside an intron", "MODIFIER"),
    "upstream_gene_variant": ("Upstream of the gene", "MODIFIER"),
    "downstream_gene_variant": ("Downstream of the gene", "MODIFIER"),
    "intergenic_variant": ("Between genes", "MODIFIER"),
    "regulatory_region_variant": ("In a regulatory region", "MODIFIER"),
    "non_coding_transcript_exon_variant": ("Exon of a non-coding transcript", "MODIFIER"),
}


def vep_annotate(variants: list[str], species: str = "homo_sapiens") -> list[dict]:
    """Annotate variants with Ensembl VEP.

    Accepts HGVS notation ('ENST00000269305.9:c.215C>G', '17:g.7676154G>C') or
    rsIDs ('rs113488022'). Returns one record per input, each holding every
    affected transcript.
    """
    ids = [v.strip() for v in variants if v and v.strip()]
    if not ids:
        raise ServiceError("No variants given.")
    if len(ids) > 200:
        raise ServiceError("Ensembl accepts up to 200 variants per request.")
    rs = [v for v in ids if v.lower().startswith("rs")]
    hgvs = [v for v in ids if not v.lower().startswith("rs")]
    out = []
    for endpoint, payload, key in ((f"{ENSEMBL}/vep/{species}/id", rs, "ids"),
                                   (f"{ENSEMBL}/vep/{species}/hgvs", hgvs, "hgvs_notations")):
        if not payload:
            continue
        try:
            r = requests.post(endpoint, headers={**UA, "Content-Type": "application/json",
                                                 "Accept": "application/json"},
                              json={key: payload}, timeout=180)
        except requests.RequestException as e:
            raise ServiceError(f"Could not reach Ensembl ({e.__class__.__name__}). "
                               "Check your internet connection.") from e
        if r.status_code == 400:
            raise ServiceError("Ensembl rejected one of the variants. Check the notation — "
                               "HGVS needs a transcript or chromosome prefix, e.g. "
                               "'ENST00000269305.9:c.215C>G' or '17:g.7676154G>C'.")
        if r.status_code != 200:
            raise ServiceError(f"Ensembl VEP returned HTTP {r.status_code}.")
        for rec in r.json():
            out.append(_parse_vep(rec))
    return out




def vep_annotate_vcf(variants: list[dict], species: str = "homo_sapiens") -> list[dict]:
    """Annotate parsed VCF alleles through Ensembl VEP's region endpoint.

    Each dict requires chrom, pos, ref and alt. VCF coordinates are 1-based.
    Multi-allelic records should be split before calling this function.
    """
    if not variants:
        raise ServiceError("No VCF variants supplied for annotation.")
    if len(variants) > 200:
        raise ServiceError("Ensembl VEP accepts at most 200 variants per request.")
    payload = []
    for v in variants:
        chrom = str(v["chrom"]).removeprefix("chr")
        pos = int(v["pos"])
        ref, alt = str(v["ref"]), str(v["alt"])
        if not chrom or pos < 1 or not ref or not alt or alt.startswith("<") or alt == "*":
            raise ServiceError(f"Unsupported VCF allele for VEP: {chrom}:{pos} {ref}>{alt}. "
                               "Symbolic SVs and spanning-deletion alleles need a dedicated SV workflow.")
        end = pos + len(ref) - 1
        payload.append(f"{chrom} {pos} {end} {ref}/{alt} 1")
    endpoint = f"{ENSEMBL}/vep/{species}/region"
    try:
        r = requests.post(endpoint, headers={**UA, "Content-Type": "application/json",
                                              "Accept": "application/json"},
                          json={"variants": payload}, timeout=180)
    except requests.RequestException as e:
        raise ServiceError(f"Could not reach Ensembl VEP ({e.__class__.__name__}). "
                           "Check your internet connection.") from e
    if r.status_code == 400:
        raise ServiceError("Ensembl VEP rejected the VCF alleles. Check chromosome names, "
                           "reference build and REF/ALT representation (Ensembl uses GRCh38 "
                           "for human coordinates).")
    if r.status_code != 200:
        raise ServiceError(f"Ensembl VEP region endpoint returned HTTP {r.status_code}.")
    out = []
    for rec in r.json():
        parsed = _parse_vep(rec)
        parsed["_source"] = "Ensembl VEP REST API (region)"
        out.append(parsed)
    return out


def vep_annotate_vcf_batches(variants: list[dict], species: str = "homo_sapiens",
                            batch_size: int = 200) -> list[dict]:
    """Annotate a VCF-derived variant list in API-sized batches."""
    if batch_size < 1 or batch_size > 200:
        raise ValueError("VEP batch_size must be between 1 and 200.")
    results = []
    for start in range(0, len(variants), batch_size):
        results.extend(vep_annotate_vcf(variants[start:start + batch_size], species))
    return results


def _parse_vep(rec: dict) -> dict:
    tcs = []
    for t in rec.get("transcript_consequences", []) or []:
        cons = t.get("consequence_terms", []) or []
        tcs.append({
            "gene": t.get("gene_symbol", "") or t.get("gene_id", ""),
            "transcript": t.get("transcript_id", ""),
            "biotype": t.get("biotype", ""),
            "canonical": bool(t.get("canonical")),
            "consequences": cons,
            "impact": t.get("impact", ""),
            "hgvsc": t.get("hgvsc", ""),
            "hgvsp": t.get("hgvsp", ""),
            "protein_position": t.get("protein_start", ""),
            "amino_acids": t.get("amino_acids", ""),
            "codons": t.get("codons", ""),
            "sift": t.get("sift_prediction", ""),
            "sift_score": t.get("sift_score", None),
            "polyphen": t.get("polyphen_prediction", ""),
            "polyphen_score": t.get("polyphen_score", None),
        })
    tcs.sort(key=lambda d: (not d["canonical"],
                            ["HIGH", "MODERATE", "LOW", "MODIFIER"].index(d["impact"])
                            if d["impact"] in ("HIGH", "MODERATE", "LOW", "MODIFIER") else 9))
    freqs = {}
    for co in rec.get("colocated_variants", []) or []:
        for k, v in (co.get("frequencies") or {}).items():
            for pop, val in v.items():
                freqs[pop] = val
    return {
        "input": rec.get("input", rec.get("id", "")),
        "id": rec.get("id", ""),
        "location": f"{rec.get('seq_region_name', '')}:{rec.get('start', '')}"
                    f"{'-' + str(rec.get('end')) if rec.get('end') != rec.get('start') else ''}",
        "allele": rec.get("allele_string", ""),
        "most_severe": rec.get("most_severe_consequence", ""),
        "transcripts": tcs,
        "frequencies": freqs,
        "_source": "Ensembl VEP REST API",
        "_retrieved": _today(),
    }


def interpro_domains(accession: str) -> dict:
    """Domains, families and sites for a UniProt accession, from InterPro."""
    acc = (accession or "").strip().upper()
    if not acc:
        raise ServiceError("Enter a UniProt accession, e.g. P04637.")
    url = f"{INTERPRO}/entry/all/protein/uniprot/{acc}/"
    r = _get(url, params={"page_size": 200}, timeout=120)
    if r.status_code == 204:
        return {"accession": acc, "length": 0, "entries": [],
                "_source": "InterPro (EBI)", "_retrieved": _today()}
    if r.status_code != 200:
        raise ServiceError(f"InterPro returned HTTP {r.status_code} for '{acc}'.")
    data = r.json()
    entries, length = [], 0
    for item in data.get("results", []):
        meta = item.get("metadata", {})
        for prot in item.get("proteins", []):
            length = max(length, int(prot.get("protein_length", 0) or 0))
            for loc in prot.get("entry_protein_locations", []) or []:
                frags = loc.get("fragments", []) or []
                if not frags:
                    continue
                entries.append({
                    "accession": meta.get("accession", ""),
                    "name": meta.get("name", ""),
                    "type": (meta.get("type", "") or "").replace("_", " "),
                    "source": meta.get("source_database", ""),
                    "start": int(frags[0].get("start", 0)),
                    "end": int(frags[-1].get("end", 0)),
                    "fragments": [(int(f.get("start", 0)), int(f.get("end", 0))) for f in frags],
                })
    entries.sort(key=lambda d: (d["start"], -(d["end"] - d["start"])))
    return {"accession": acc, "length": length, "entries": entries,
            "_source": "InterPro (EBI)", "_retrieved": _today()}
