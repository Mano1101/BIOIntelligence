"""Universal Biological Deep Research Engine.

Live connectors are deliberately modular and return source-attributed records.
Unavailable data are reported as unavailable; missing values are never fabricated.
"""
from __future__ import annotations
from .core_resources import plain_failure
import hashlib, json, re, sqlite3, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ENGINE_VERSION = "0.1.0"
USER_AGENT = "BIOINTELLIGENCE-UniversalResearchEngine/0.1 (scientific research client)"
EVIDENCE_GRADES = {
    "A": "Multiple independent experimental studies",
    "B": "One strong experimental study",
    "C": "Computational prediction",
    "D": "Database annotation only",
    "E": "Literature claim without direct experiment",
    "F": "Conflicting evidence",
    "U": "Unknown or insufficient evidence",
}

def classify_input(query: str) -> dict:
    q = (query or "").strip()
    if not q:
        return {"query": q, "type": "empty", "normalized": ""}
    if re.fullmatch(r"\d{4,10}", q):
        return {"query": q, "type": "numeric_identifier_candidate", "normalized": q}
    if re.fullmatch(r"(?:PMID\s*:\s*)?\d{7,9}", q, re.I):
        return {"query": q, "type": "publication", "normalized": re.sub(r"^PMID\s*:\s*", "", q, flags=re.I)}
    if re.fullmatch(r"10\.\d{4,9}/\S+", q, re.I):
        return {"query": q, "type": "publication_doi", "normalized": q}
    if re.fullmatch(r"GSE\d+", q, re.I):
        return {"query": q, "type": "geo_dataset", "normalized": q.upper()}
    if re.fullmatch(r"PRIDE:\s*PXD\d+", q, re.I):
        return {"query": q, "type": "proteomics_dataset", "normalized": q.upper().replace(" ", "")}
    if re.fullmatch(r"[ACGTUN]{20,}", q, re.I):
        return {"query": q, "type": "nucleic_acid_sequence", "normalized": q.upper()}
    if re.fullmatch(r"[ACDEFGHIKLMNPQRSTVWY]{15,}", q, re.I):
        return {"query": q, "type": "protein_sequence", "normalized": q.upper()}
    if re.fullmatch(r"(?:[A-Z]{1,3}\s*)?\d{1,5}(?:[A-Z*])", q):
        return {"query": q, "type": "variant_candidate", "normalized": q}
    if re.search(r"\b(?:cell line|hela|hek293|cho[- ]?k1|raw\s?264\.7|cellosaurus)\b", q, re.I):
        return {"query": q, "type": "cell_line", "normalized": q}
    if re.search(r"\b(?:pathway|signaling|signalling|glycolysis|apoptosis|mapk|nf.?kb)\b", q, re.I):
        return {"query": q, "type": "pathway_or_mechanism", "normalized": q}
    if re.search(r"\b(?:antibody|nanobody|scfv|aptamer|peptide)\b", q, re.I):
        return {"query": q, "type": "biologic_or_sequence", "normalized": q}
    if re.search(r"\b(?:disease|cancer|diabetes|alzheimer|parkinson)\b", q, re.I):
        return {"query": q, "type": "disease_or_question", "normalized": q}
    if re.search(r"\b(?:drug|aspirin|imatinib|compound|smiles)\b", q, re.I):
        return {"query": q, "type": "chemical_or_drug", "normalized": q}
    # Gene symbols are ambiguous without organism context; keep this as a candidate.
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{1,11}", q):
        return {"query": q, "type": "gene_or_protein_candidate", "normalized": q.upper(),
                "notice": "Symbol/name candidate only; organism and identifier must be resolved."}
    return {"query": q, "type": "free_text_question", "normalized": q}


class ResearchCache:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS api_cache(
                cache_key TEXT PRIMARY KEY, source TEXT NOT NULL, query TEXT NOT NULL,
                fetched_at REAL NOT NULL, payload TEXT NOT NULL)""")
    def get(self, source: str, query: str, max_age_days: int = 30):
        key = hashlib.sha256((source + "\n" + query.lower()).encode()).hexdigest()
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT fetched_at,payload FROM api_cache WHERE cache_key=?", (key,)).fetchone()
        if not row or time.time() - row[0] > max_age_days * 86400:
            return None
        try: return json.loads(row[1])
        except Exception: return None
    def put(self, source: str, query: str, payload: Any):
        key = hashlib.sha256((source + "\n" + query.lower()).encode()).hexdigest()
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT OR REPLACE INTO api_cache VALUES(?,?,?,?,?)",
                       (key, source, query, time.time(), json.dumps(payload, ensure_ascii=False)))

def _get_json(url: str, timeout: int = 18) -> dict:
    from .core_resources import pace_host
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in (1, 2):
        pace_host(url)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                raw = response.read(8 * 1024 * 1024)
                return json.loads(raw.decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as error:
            # One retry when a server asks us to slow down; a second 429
            # goes to the page as "asked for fewer requests".
            if error.code != 429 or attempt == 2:
                raise
            time.sleep(1.5)

def _record(source, record_id, evidence, title, url, data, license_info="Not specified by API response",
            version=None, updated=None, grade="D"):
    return {"source_database": source, "source_record_id": str(record_id or "not_returned"),
            "evidence_type": evidence, "title": title, "url": url, "data": data,
            "database_version": version or "Not returned by API",
            "last_updated": updated or "Not returned by API",
            "license": license_info, "evidence_grade": grade,
            "confidence": None, "conflict_status": "not_assessed"}

def _ncbi_gene(query: str, organism: str | None):
    term = query
    if organism:
        term += f" AND {organism}[Organism]"
    search_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode(
        {"db":"gene","term":term,"retmax":5,"retmode":"json"})
    s = _get_json(search_url)
    ids = s.get("esearchresult", {}).get("idlist", [])
    if not ids: return []
    summary_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?" + urllib.parse.urlencode(
        {"db":"gene","id":",".join(ids),"retmode":"json"})
    sm = _get_json(summary_url).get("result", {})
    out=[]
    for gid in ids:
        d=sm.get(gid,{})
        out.append(_record("NCBI Gene",gid,"curated database record",d.get("name",query),
            f"https://www.ncbi.nlm.nih.gov/gene/{gid}",
            {k:d.get(k) for k in ("name","description","organism","chromosome","maplocation","geneticsource","otheraliases","summary") if d.get(k)},
            grade="D"))
    return out

def _uniprot(query: str, organism: str | None):
    q = f"(gene_exact:{query} OR protein_name:{query})"
    if organism and organism.lower() in {"human","homo sapiens"}: q += " AND organism_id:9606"
    url="https://rest.uniprot.org/uniprotkb/search?" + urllib.parse.urlencode(
        {"query":q,"format":"json","size":5,"fields":"accession,id,protein_name,gene_names,organism_name,length,cc_function,ft_domain,ft_act_site,xref_pdb"})
    # "organism" is not a UniProt return field (organism_name is), and an
    # unknown field makes UniProt answer HTTP 400 to the whole search.
    payload=_get_json(url)
    out=[]
    for d in payload.get("results",[]):
        acc=d.get("primaryAccession")
        out.append(_record("UniProt",acc,"curated protein annotation",acc,
            f"https://www.uniprot.org/uniprotkb/{acc}/entry",
            {"entry_name":d.get("uniProtkbId"),"protein_description":d.get("proteinDescription"),
             "genes":d.get("genes"),"organism":d.get("organism"),"sequence_length":d.get("sequence",{}).get("length"),
             "comments":d.get("comments"),"features":d.get("features"),"uniProtKBCrossReferences":d.get("uniProtKBCrossReferences")},
            grade="D"))
    return out

def _europe_pmc(query: str):
    url="https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
        {"query":query,"format":"json","pageSize":10,"resultType":"core"})
    payload=_get_json(url)
    out=[]
    for d in payload.get("resultList",{}).get("result",[]):
        pmid=d.get("pmid"); doi=d.get("doi")
        rid=pmid or doi or d.get("id")
        link=f"https://europepmc.org/article/MED/{pmid}" if pmid else (f"https://doi.org/{doi}" if doi else "https://europepmc.org")
        out.append(_record("Europe PMC",rid,"literature record",d.get("title","Untitled record"),link,
            {"authors":d.get("authorString"),"journal":d.get("journalTitle"),"year":d.get("pubYear"),
             "doi":doi,"pmid":pmid,"abstract":d.get("abstractText"),"publication_types":d.get("pubType"),
             "is_open_access":d.get("isOpenAccess")},grade="E"))
    return out


# --------------------------------------------------------------------------
# Additional connectors.
#
# Each endpoint below was checked against that service's own documentation
# while it was written, not recalled. None of them could be called from the
# machine this was built on, whose network reaches package registries only,
# so the request shape is documented and the parsing is tested against
# recorded responses -- the first live call happens on the user's machine.
# A connector that fails returns an empty list and the run reports the
# source as unavailable; nothing is filled in from memory.
# --------------------------------------------------------------------------

def _post_json(url: str, body: dict, timeout: int = 18) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read(8 * 1024 * 1024)
        return json.loads(raw.decode("utf-8", errors="replace"))


def _get_text(url: str, timeout: int = 18) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read(8 * 1024 * 1024).decode("utf-8", errors="replace")


_SPECIES = {"human": "homo_sapiens", "homo sapiens": "homo_sapiens",
            "mouse": "mus_musculus", "mus musculus": "mus_musculus",
            "rat": "rattus_norvegicus", "zebrafish": "danio_rerio",
            "fly": "drosophila_melanogaster", "worm": "caenorhabditis_elegans",
            "yeast": "saccharomyces_cerevisiae"}
_TAXON = {"homo_sapiens": 9606, "mus_musculus": 10090,
          "rattus_norvegicus": 10116, "danio_rerio": 7955,
          "drosophila_melanogaster": 7227, "caenorhabditis_elegans": 6239,
          "saccharomyces_cerevisiae": 4932}


def _species_slug(organism):
    return _SPECIES.get(str(organism or "human").strip().lower(), "homo_sapiens")


def parse_ensembl(payload, query):
    """Ensembl REST /lookup/symbol/:species/:symbol returns one object."""
    if not isinstance(payload, dict) or not payload.get("id"):
        return []
    return [_record(
        "Ensembl", payload.get("id"), "reference genome annotation",
        payload.get("display_name") or query,
        f"https://www.ensembl.org/id/{payload.get('id')}",
        {k: payload.get(k) for k in
         ("id", "display_name", "biotype", "description", "seq_region_name",
          "start", "end", "strand", "assembly_name", "species", "version")
         if payload.get(k) is not None},
        grade="D")]


def _ensembl(query: str, organism: str | None):
    species = _species_slug(organism)
    url = (f"https://rest.ensembl.org/lookup/symbol/{species}/"
           f"{urllib.parse.quote(query)}?content-type=application/json")
    return parse_ensembl(_get_json(url), query)


def parse_string(payload, query):
    """STRING /api/json/interaction_partners returns a list of partner rows."""
    out = []
    for row in payload if isinstance(payload, list) else []:
        partner = row.get("preferredName_B") or row.get("stringId_B")
        if not partner:
            continue
        out.append(_record(
            "STRING", f"{row.get('stringId_A')}-{row.get('stringId_B')}",
            "aggregated interaction score",
            f"{row.get('preferredName_A') or query} - {partner}",
            f"https://string-db.org/network/{row.get('stringId_B')}",
            {"partner": partner, "combined_score": row.get("score"),
             "experimental": row.get("escore"), "database": row.get("dscore"),
             "textmining": row.get("tscore"), "coexpression": row.get("ascore"),
             "subject": row.get("preferredName_A") or query,
             "object": partner,
             "relation": "physical_interaction"},
            # A STRING score mixes predicted and experimental channels, so
            # the record is a prediction unless the experimental channel
            # carries it on its own.
            grade="B" if (row.get("escore") or 0) >= 0.7 else "C"))
    return out


def _string(query: str, organism: str | None):
    taxon = _TAXON.get(_species_slug(organism), 9606)
    url = ("https://string-db.org/api/json/interaction_partners?"
           + urllib.parse.urlencode({"identifiers": query, "species": taxon,
                                     "limit": 25,
                                     "caller_identity": "BIOINTELLIGENCE"}))
    return parse_string(_get_json(url), query)


def parse_open_targets(payload, query):
    """Open Targets GraphQL POST /api/v4/graphql, target(ensemblId:)."""
    target = (((payload or {}).get("data") or {}).get("target")) or {}
    if not target.get("id"):
        return []
    rows = (((target.get("associatedDiseases") or {}).get("rows")) or [])
    return [_record(
        "Open Targets", target.get("id"), "aggregated association score",
        target.get("approvedSymbol") or query,
        f"https://platform.opentargets.org/target/{target.get('id')}",
        {"symbol": target.get("approvedSymbol"),
         "biotype": target.get("biotype"),
         "associated_diseases": [
             {"disease": (r.get("disease") or {}).get("name"),
              "disease_id": (r.get("disease") or {}).get("id"),
              "association_score": r.get("score")} for r in rows],
         "disease_count": (target.get("associatedDiseases") or {}).get("count")},
        # An association score is an aggregate over other databases, so it is
        # a database annotation rather than an experiment of its own.
        grade="D")]


_OPEN_TARGETS_QUERY = """query targetInfo($id: String!) {
  target(ensemblId: $id) {
    id
    approvedSymbol
    biotype
    associatedDiseases(page: {index: 0, size: 10}) {
      count
      rows { disease { id name } score }
    }
  }
}"""


def _open_targets(query: str, organism: str | None):
    # The endpoint takes an Ensembl gene id, so a symbol is resolved first.
    identifier = query
    if not re.fullmatch(r"ENS[A-Z]*G\d+", query, re.I):
        found = _ensembl(query, organism)
        if not found:
            return []
        identifier = found[0]["data"].get("id")
        if not identifier:
            return []
    payload = _post_json("https://api.platform.opentargets.org/api/v4/graphql",
                         {"query": _OPEN_TARGETS_QUERY,
                          "variables": {"id": identifier}})
    return parse_open_targets(payload, query)


def reactome_entries(payload) -> list:
    """The hits in a Reactome search answer, flattened.

    With cluster=true Reactome groups hits by type: "results" holds one group
    per type and the hits are under each group's "entries". Reading the
    groups as hits found no stId on any of them, so every search reported
    no pathways, even for TP53.
    """
    groups = payload if isinstance(payload, list) else (payload or {}).get("results", [])
    flat = []
    for group in groups or []:
        if isinstance(group, dict) and isinstance(group.get("entries"), list):
            flat.extend(e for e in group["entries"] if isinstance(e, dict))
        elif isinstance(group, dict):
            flat.append(group)
    return flat


def _reactome(query: str, organism: str | None):
    species = organism or "Homo sapiens"
    url="https://reactome.org/ContentService/search/query?" + urllib.parse.urlencode(
        {"query":query,"species":species,"types":"Pathway","cluster":"true"})
    payload=_get_json(url)
    out=[]
    items=reactome_entries(payload)
    for d in items[:10]:
        rid=d.get("stId") or d.get("dbId")
        if rid:
            out.append(_record("Reactome",rid,"curated pathway annotation",d.get("name",query),
                f"https://reactome.org/content/detail/{rid}",
                {"species":d.get("species"),"type":d.get("type"),"databaseName":d.get("databaseName"),
                 "exactType":d.get("exactType"),"summation":d.get("summation")},grade="D"))
    return out

def _chembl(query: str):
    url="https://www.ebi.ac.uk/chembl/api/data/molecule/search.json?" + urllib.parse.urlencode({"q":query,"limit":5})
    payload=_get_json(url); out=[]
    for d in payload.get("molecules",[]):
        mid=d.get("molecule_chembl_id")
        out.append(_record("ChEMBL",mid,"curated bioactivity/compound database record",
            d.get("pref_name") or mid,f"https://www.ebi.ac.uk/chembl/explore/compound/{mid}",
            {"pref_name":d.get("pref_name"),"molecule_type":d.get("molecule_type"),
             "max_phase":d.get("max_phase"),"therapeutic_flag":d.get("therapeutic_flag"),
             "molecule_properties":d.get("molecule_properties")},grade="D"))
    return out

CONNECTORS = {
    "NCBI Gene": _ncbi_gene,
    "UniProt": _uniprot,
    "Europe PMC": _europe_pmc,
    "Reactome": _reactome,
    "ChEMBL": _chembl,
    "Ensembl": _ensembl,
    "STRING": _string,
    "Open Targets": _open_targets,
}

#: What each connector needs and what it costs, so a run can say why a
#: source was skipped rather than silently leaving it out.
CONNECTOR_NOTES = {
    "NCBI Gene": {"key_required": False,
                  "rate_limit": "3 requests/second without an API key, 10 with one",
                  "licence": "Public domain (US Government work)"},
    "UniProt": {"key_required": False, "rate_limit": "No published hard limit",
                "licence": "CC BY 4.0"},
    "Europe PMC": {"key_required": False,
                   "rate_limit": "No published hard limit; be considerate",
                   "licence": "Varies by record"},
    "Reactome": {"key_required": False, "rate_limit": "No published hard limit",
                 "licence": "CC0"},
    "ChEMBL": {"key_required": False, "rate_limit": "No published hard limit",
               "licence": "CC BY-SA 3.0"},
    "Ensembl": {"key_required": False,
                "rate_limit": "55,000 requests/hour, and 15/second",
                "licence": "No restriction on use (Ensembl terms)"},
    "STRING": {"key_required": False,
               "rate_limit": "One request per second is the documented courtesy",
               "licence": "CC BY 4.0"},
    "Open Targets": {"key_required": False,
                     "rate_limit": "No published hard limit",
                     "licence": "CC0 1.0 for the platform data"},
}

def _takes_organism(fn) -> bool:
    """Whether a connector takes the organism as its second argument."""
    import inspect
    try:
        return len(inspect.signature(fn).parameters) >= 2
    except (TypeError, ValueError):
        return False


def run_research(query: str, organism: str | None = None, online: bool = True,
                 cache_path: str | Path = "biointel_research_cache.sqlite",
                 selected_sources: list[str] | None = None) -> dict:
    """Run available source connectors concurrently and produce a provenance-first report."""
    parsed=classify_input(query)
    if parsed["type"] == "empty":
        raise ValueError("Enter a gene, protein, pathway, disease, drug, dataset ID or research question.")
    sources=selected_sources or list(CONNECTORS)
    cache=ResearchCache(cache_path)
    records=[]; statuses={}
    if online:
        jobs={}
        with ThreadPoolExecutor(max_workers=min(5,len(sources) or 1)) as pool:
            for source in sources:
                fn=CONNECTORS.get(source)
                if not fn:
                    statuses[source]={"status":"not_implemented","detail":"Connector is not implemented in this release."}
                    continue
                cached=cache.get(source,query)
                if cached is not None:
                    records.extend(cached); statuses[source]={"status":"cached","record_count":len(cached)}
                    continue
                # Pass the organism to every connector that takes one. A list
                # of names here left out Ensembl, STRING and Open Targets, so
                # those three were called without it and failed every time
                # with a TypeError, with or without a network.
                args=(query,organism) if _takes_organism(fn) else (query,)
                jobs[pool.submit(fn,*args)]=source
            for future in as_completed(jobs):
                source=jobs[future]
                try:
                    result=future.result(); cache.put(source,query,result); records.extend(result)
                    statuses[source]={"status":"success" if result else "no_results","record_count":len(result)}
                except Exception as exc:
                    statuses[source]={"status":"unavailable","detail":plain_failure(source,exc),
                                     "technical":f"{type(exc).__name__}: {exc}"}
    else:
        for source in sources:
            cached=cache.get(source,query,max_age_days=36500)
            if cached is not None:
                records.extend(cached); statuses[source]={"status":"offline_cache","record_count":len(cached)}
            else:
                statuses[source]={"status":"not_cached","detail":"No matching local cached response."}
    # Keep report honest: connectors return source records, not unified biological truth.
    by_source={}
    for r in records: by_source.setdefault(r["source_database"],0); by_source[r["source_database"]]+=1
    return {
        "engine_version":ENGINE_VERSION,"query":query,"query_interpretation":parsed,
        "organism_context":organism or "Not specified; organism-specific results may be mixed.",
        "mode":"online_with_cache" if online else "offline_cache_only",
        "summary":{"records_returned":len(records),"sources_with_records":sorted(by_source),
                   "source_record_counts":by_source},
        "sections":{"entity_identification":[],"sequence_structure_expression_regulation":[],
                    "pathways_interactions_variants_disease_drugs_datasets":[],
                    "literature_evidence":records},
        "records":records,"source_status":statuses,
        "evidence_grading":EVIDENCE_GRADES,
        "conflicts":{"status":"not_assessed","note":"Cross-source contradiction detection is not yet implemented; records are preserved separately."},
        "knowledge_gaps":["Connector coverage is partial; not all databases in the specification are queried.",
                          "Source APIs may omit license, release version or update timestamps; these fields remain explicitly unspecified.",
                          "No causal conclusions or experimental validation are inferred from database co-occurrence."],
        "ai_synthesis":{"status":"not_run","note":"This engine release collects and structures source records. It does not fabricate a generated scientific synthesis."},
        "exports":["JSON"],
        "disclaimer":"Database annotations and literature records are not equivalent to experimental validation. Review the source record and context before scientific use."
    }
