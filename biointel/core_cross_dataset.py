"""Cross-dataset discovery and result routing for BIOINTELLIGENCE.

Live metadata discovery is separated from bulk downloads. Every result keeps
its source accession, source URL, evidence class, data modality and suggested
in-app destination. APIs fail independently; one unavailable repository does
not cancel the other searches.
"""
from __future__ import annotations

from .core_resources import plain_failure
import hashlib
import json
import sqlite3
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ENGINE_VERSION = "1.0.0"
UA = "BIOINTELLIGENCE/1.20.0 (cross-dataset research discovery)"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

# Only APIs with documented public metadata access are queried live here.
# Other repositories remain discoverable through their official portal links.
SOURCE_CATALOG = {
    "NCBI Gene": {"kind":"gene_annotation", "modality":"genomics", "url":"https://www.ncbi.nlm.nih.gov/gene/", "route":"Sequence Analysis"},
    "NCBI GEO": {"kind":"dataset", "modality":"expression", "url":"https://www.ncbi.nlm.nih.gov/geo/", "route":"Transcriptomics"},
    "NCBI SRA": {"kind":"dataset", "modality":"sequencing", "url":"https://www.ncbi.nlm.nih.gov/sra", "route":"Transcriptomics"},
    "Europe PMC": {"kind":"publication", "modality":"literature", "url":"https://europepmc.org/", "route":"Literature"},
    "CELLxGENE": {"kind":"dataset", "modality":"single_cell", "url":"https://cellxgene.cziscience.com/", "route":"Multi-omics"},
    "BioStudies / BioImage Archive": {"kind":"dataset", "modality":"imaging", "url":"https://www.ebi.ac.uk/biostudies/BioImages", "route":"Imaging"},
    "IDR": {"kind":"dataset", "modality":"imaging", "url":"https://idr.openmicroscopy.org/", "route":"Imaging"},
    "Ensembl": {"kind":"annotation", "modality":"genomics", "url":"https://www.ensembl.org/", "route":"Sequence Analysis"},
    "UniProt": {"kind":"annotation", "modality":"proteomics", "url":"https://www.uniprot.org/", "route":"Protein Analysis"},
    "Reactome": {"kind":"pathway", "modality":"pathways", "url":"https://reactome.org/", "route":"Pathways"},
    "STRING": {"kind":"network", "modality":"interactions", "url":"https://string-db.org/", "route":"Pathways"},
    "Open Targets": {"kind":"disease_association", "modality":"disease", "url":"https://platform.opentargets.org/", "route":"Discovery Lab"},
    "ChEMBL": {"kind":"compound", "modality":"chemistry", "url":"https://www.ebi.ac.uk/chembl/", "route":"Chemistry"},
}

PORTAL_SOURCES = {
    "Allen Cell Explorer": {"url":"https://www.allencell.org/data-downloading.html","kind":"imaging","route":"Imaging","note":"Portal and Quilt-based downloads; search portal for cell image and feature collections."},
    "RxRx": {"url":"https://www.rxrx.ai/datasets","kind":"perturbation_imaging","route":"Imaging","note":"Dataset catalogue and download instructions; large image collections."},
    "JUMP Cell Painting": {"url":"https://broadinstitute.github.io/cellpainting-gallery/complete_datasets.html","kind":"perturbation_imaging","route":"Imaging","note":"Dataset manifests and cloud-hosted files; choose a study before bulk transfer."},
    "Human Protein Atlas": {"url":"https://www.proteinatlas.org/about/download","kind":"protein_localisation","route":"Protein Analysis","note":"Downloadable expression and subcellular localisation data."},
    "HuBMAP": {"url":"https://portal.hubmapconsortium.org/","kind":"spatial_tissue","route":"Imaging","note":"Portal search and controlled/public data access vary by dataset."},
    "BioImage Archive": {"url":"https://www.ebi.ac.uk/bioimage-archive/","kind":"imaging","route":"Imaging","note":"Study and image metadata; individual files have accession-based links."},
    "GEO": {"url":"https://www.ncbi.nlm.nih.gov/geo/","kind":"expression","route":"Transcriptomics","note":"E-utilities searches metadata; raw and processed files are fetched separately."},
    "PRIDE": {"url":"https://www.ebi.ac.uk/pride/","kind":"proteomics","route":"Proteomics","note":"Proteomics project metadata and file access."},
    "MetaboLights": {"url":"https://www.ebi.ac.uk/metabolights/","kind":"metabolomics","route":"Multi-omics","note":"Metabolomics study metadata and downloadable study files."},
}

def _get_json(url: str, timeout: int = 22) -> Any:
    from .core_resources import pace_host
    pace_host(url)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept":"application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read(16 * 1024 * 1024).decode("utf-8", "replace"))

def _record(source: str, accession: str, title: str, url: str, *,
            summary: str = "", record_type: str = "dataset",
            modality: str = "", organism: str = "", data: dict | None = None,
            download_url: str = "", evidence: str = "database_metadata",
            route: str = "Research Intelligence Hub") -> dict:
    meta = SOURCE_CATALOG.get(source, {})
    return {
        "source_database": source, "source_record_id": str(accession or "not_returned"),
        "title": str(title or accession or source), "summary": str(summary or ""),
        "url": url or meta.get("url", ""), "download_url": download_url or "",
        "record_type": record_type or meta.get("kind","record"),
        "modality": modality or meta.get("modality",""),
        "organism": organism or "", "evidence_type": evidence,
        "module_route": route or meta.get("route","Research Hub"),
        "data": data or {}, "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }

def _ncbi_search(db: str, term: str, limit: int = 12) -> list[str]:
    url = EUTILS + "/esearch.fcgi?" + urllib.parse.urlencode({
        "db":db, "term":term, "retmax":max(1,min(int(limit),50)), "retmode":"json"})
    payload = _get_json(url)
    return (payload.get("esearchresult") or {}).get("idlist", [])

def _ncbi_summary(db: str, ids: list[str]) -> dict:
    if not ids: return {}
    url = EUTILS + "/esummary.fcgi?" + urllib.parse.urlencode({"db":db,"id":",".join(ids),"retmode":"json"})
    return (_get_json(url).get("result") or {})

def search_geo(query: str, organism: str | None = None, limit: int = 12) -> list[dict]:
    term = f'({query}[All Fields])'
    if organism: term += f' AND "{organism}"[Organism]'
    ids = _ncbi_search("gds", term, limit)
    sm = _ncbi_summary("gds", ids)
    out=[]
    for uid in ids:
        d=sm.get(uid,{})
        acc=d.get("accession") or uid
        out.append(_record("NCBI GEO",acc,d.get("title") or acc,
            f"https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={urllib.parse.quote(acc)}",
            summary=d.get("summary",""),record_type="expression_dataset",
            modality="expression",organism=str(d.get("taxon") or organism or ""),
            data={k:d.get(k) for k in ("title","summary","gdsType","taxon","pubmedids","n_samples","gpl","entryType") if d.get(k) is not None},
            evidence="dataset_metadata",route="Transcriptomics"))
    return out

def search_sra(query: str, organism: str | None = None, limit: int = 10) -> list[dict]:
    term=f'({query}[All Fields])'
    if organism: term += f' AND "{organism}"[Organism]'
    ids=_ncbi_search("sra",term,limit); sm=_ncbi_summary("sra",ids); out=[]
    for uid in ids:
        d=sm.get(uid,{})
        acc=d.get("accession") or d.get("run_accession") or uid
        title=d.get("title") or d.get("study") or acc
        out.append(_record("NCBI SRA",acc,title,
            f"https://www.ncbi.nlm.nih.gov/sra/{urllib.parse.quote(acc)}",
            summary=d.get("study") or d.get("sample") or "",
            record_type="sequencing_run_or_study",modality="sequencing",
            organism=str(d.get("organism") or organism or ""),
            data={k:d.get(k) for k in ("accession","title","organism","platform","librarystrategy","librarysource","spots","bases","bioproject","biosample") if d.get(k) is not None},
            evidence="archive_metadata",route="Transcriptomics"))
    return out

def search_biostudies(query: str, limit: int = 12) -> list[dict]:
    url="https://www.ebi.ac.uk/biostudies/api/v1/search?"+urllib.parse.urlencode({"query":query,"page":1,"pageSize":max(1,min(limit,50))})
    payload=_get_json(url)
    rows=payload.get("hits") or payload.get("studies") or payload.get("results") or []
    out=[]
    for d in rows:
        acc=d.get("accession") or d.get("accno") or d.get("id")
        if not acc: continue
        title=d.get("title") or d.get("name") or acc
        out.append(_record("BioStudies / BioImage Archive",acc,title,
            f"https://www.ebi.ac.uk/biostudies/studies/{urllib.parse.quote(str(acc))}",
            summary=d.get("description") or d.get("abstract") or "",
            record_type="bioimage_or_biological_study",modality="imaging_or_omics",
            data={k:d.get(k) for k in ("accession","title","type","releaseDate","author","links","files") if d.get(k) is not None},
            evidence="study_metadata",route="Imaging"))
    return out

def search_cellxgene(query: str, limit: int = 12) -> list[dict]:
    # Public CELLxGENE Discover curation API. Collections are metadata catalogues;
    # datasets are not downloaded by this metadata search.
    payload=_get_json("https://api.cellxgene.cziscience.com/curation/v1/collections",timeout=45)
    rows=payload if isinstance(payload,list) else payload.get("collections",[])
    q=query.casefold()
    scored=[]
    for c in rows:
        text=" ".join(str(c.get(k,"")) for k in ("name","description","doi","contact_name")).casefold()
        if q in text or all(tok in text for tok in q.split() if len(tok)>2):
            scored.append(c)
    out=[]
    for c in scored[:max(1,min(limit,50))]:
        cid=c.get("collection_id") or c.get("id")
        if not cid: continue
        title=c.get("name") or cid
        out.append(_record("CELLxGENE",cid,title,
            f"https://cellxgene.cziscience.com/collections/{cid}",
            summary=c.get("description") or "",
            record_type="single_cell_collection",modality="single_cell",
            organism=", ".join(c.get("organism",[]) if isinstance(c.get("organism"),list) else [str(c.get("organism") or "")]),
            data={k:c.get(k) for k in ("collection_id","name","description","doi","created_at","published_at","datasets") if c.get(k) is not None},
            evidence="collection_metadata",route="Multi-omics"))
    return out

def search_idr(query: str, limit: int = 12) -> list[dict]:
    # IDR's documented key/value search is used for gene-annotated microscopy.
    url="https://idr.openmicroscopy.org/searchengine/api/v1/resources/image/search/?"+urllib.parse.urlencode({"key":"Gene Symbol","value":query})
    payload=_get_json(url)
    container=payload.get("results",{})
    rows=container.get("results",[]) if isinstance(container,dict) else []
    out=[]
    for d in rows[:max(1,min(limit,50))]:
        iid=d.get("id")
        if iid is None: continue
        out.append(_record("IDR",iid,f"IDR image {iid}",
            f"https://idr.openmicroscopy.org/webclient/img_detail/{iid}/",
            summary="Image record returned by IDR gene-annotation search.",
            record_type="microscopy_image",modality="microscopy",
            data={"image_id":iid,"key_values":d.get("key_values",[]),
                  "thumbnail_url":f"https://idr.openmicroscopy.org/webclient/render_thumbnail/{iid}/"},
            evidence="image_metadata",route="Imaging"))
    return out

def _search_portals(query: str) -> list[dict]:
    q=query.casefold()
    out=[]
    for name,meta in PORTAL_SOURCES.items():
        # Always expose portal options in the dedicated dataset category, but
        # make clear these are discovery links, not live matched records.
        out.append(_record(name,"portal",f"{name} repository search",
            meta["url"],summary=meta["note"],record_type="repository_portal",
            modality=meta["kind"],evidence="repository_entry_point",
            route=meta.get("route","Research Hub")))
    return out

def search_cross_datasets(query: str, organism: str | None = None,
                          categories: list[str] | None = None,
                          limit_per_source: int = 12, online: bool = True,
                          cache_path: str | Path = "biointel_cross_dataset.sqlite",
                          include_portals: bool = True) -> dict:
    q=(query or "").strip()
    if not q: raise ValueError("Enter a gene, cell type, tissue, disease, stimulus, assay, compound or dataset keyword.")
    limit=max(1,min(int(limit_per_source),50))
    selected=set(categories or ["datasets","single_cell","imaging","literature","genomics","proteins","pathways","networks","chemistry","disease"])
    jobs={}
    if "datasets" in selected:
        jobs["NCBI GEO"]=lambda:search_geo(q,organism,limit)
        jobs["NCBI SRA"]=lambda:search_sra(q,organism,limit)
        jobs["BioStudies / BioImage Archive"]=lambda:search_biostudies(q,limit)
    if "single_cell" in selected: jobs["CELLxGENE"]=lambda:search_cellxgene(q,limit)
    if "imaging" in selected: jobs["IDR"]=lambda:search_idr(q,limit)
    # Reuse the tested, existing source adapters rather than duplicating them.
    if selected & {"genomics","proteins","pathways","networks","chemistry","disease","literature"}:
        from .core_universal_research import (CONNECTORS, ResearchCache,
                                              _takes_organism)
        mapping={
            "genomics":["NCBI Gene","Ensembl"],
            "proteins":["UniProt"],
            "pathways":["Reactome"],
            "networks":["STRING"],
            "chemistry":["ChEMBL"],
            "disease":["Open Targets"],
            "literature":["Europe PMC"],
        }
        for category,names in mapping.items():
            if category not in selected: continue
            for name in names:
                fn=CONNECTORS[name]
                # STRING and Open Targets take the organism too; a fixed list
                # of names had left them out, so both failed every search.
                if _takes_organism(fn):
                    jobs[name]=lambda fn=fn:fn(q,organism)
                else:
                    jobs[name]=lambda fn=fn:fn(q)
    from .core_universal_research import ResearchCache
    cache=ResearchCache(cache_path)
    records=[]; statuses={}; pending={}
    cache_query=f"{q}|organism={organism or 'unspecified'}|limit={limit}"
    for name,fn in jobs.items():
        cached=cache.get(name,cache_query,max_age_days=1 if online else 36500)
        if cached is not None:
            records.extend(cached)
            statuses[name]={"status":"cached" if online else "offline_cache",
                            "record_count":len(cached)}
        elif online:
            pending[name]=fn
        else:
            statuses[name]={"status":"not_cached","record_count":0,
                            "detail":"No matching local cached response. Enable live search to retrieve it."}
    if online and pending:
        with ThreadPoolExecutor(max_workers=min(8,len(pending))) as pool:
            futures={pool.submit(fn):name for name,fn in pending.items()}
            for future in as_completed(futures):
                name=futures[future]
                try:
                    rows=future.result() or []
                    cache.put(name,cache_query,rows)
                    records.extend(rows)
                    statuses[name]={"status":"success" if rows else "no_results","record_count":len(rows)}
                except Exception as exc:
                    statuses[name]={"status":"unavailable","record_count":0,
                                    "detail":plain_failure(name,exc),
                                    "technical":f"{type(exc).__name__}: {exc}"}
    if include_portals:
        records.extend(_search_portals(q))
    # Normalise legacy connector rows into the same navigation/result contract.
    for r in records:
        meta=SOURCE_CATALOG.get(r.get("source_database"),{})
        r.setdefault("record_type",meta.get("kind","database_record"))
        r.setdefault("modality",meta.get("modality",""))
        r.setdefault("module_route",meta.get("route","Research Hub"))
        r.setdefault("summary","")
        r.setdefault("data",{})
        r.setdefault("url",meta.get("url",""))
        r.setdefault("evidence_type","database_metadata")
    # Stable de-duplication by database + accession, not title similarity.
    unique={}
    for r in records:
        key=(r.get("source_database"),r.get("source_record_id"))
        unique.setdefault(key,r)
    records=list(unique.values())
    records.sort(key=lambda r:(r.get("record_type")=="repository_portal",
                               r.get("source_database",""),r.get("title","").casefold()))
    by_source={}
    for r in records: by_source[r["source_database"]]=by_source.get(r["source_database"],0)+1
    return {
        "engine_version":ENGINE_VERSION,"query":q,"organism":organism or "not specified",
        "mode":"live_metadata_search" if online else "offline_not_supported",
        "summary":{"total_records":len(records),"live_records":sum(1 for r in records if r["record_type"]!="repository_portal"),
                   "portal_links":sum(1 for r in records if r["record_type"]=="repository_portal"),
                   "sources_with_results":sorted(by_source),"counts_by_source":by_source},
        "source_status":statuses,"records":records,
        "result_navigation":{"double_click":"Open the source record in the browser.",
          "open_module":"Route the selected record to its suggested BIOINTELLIGENCE module.",
          "download":"Use the source page or a dataset-specific download workflow; metadata search does not imply that raw data are locally downloaded."},
        "scientific_guardrails":[
          "Metadata hits are discovery candidates, not evidence that a dataset contains a requested assay or result.",
          "Repository portals without a documented search API are shown as entry points, not fabricated live matches.",
          "A metadata record is not a raw data download. Download size, licence and file list must be checked before transfer.",
          "Cross-dataset agreement does not establish causality or experimental validation."
        ]
    }

def source_health_report() -> dict:
    return {"live_api_sources":sorted(SOURCE_CATALOG),
            "portal_only_sources":{k:v for k,v in PORTAL_SOURCES.items()},
            "notes":["API reachability is tested when a search is run, not assumed from this catalogue.",
                     "CELLxGENE collection metadata is searched client-side after retrieving its public collection index.",
                     "IDR connector currently searches images annotated by Gene Symbol; non-gene free-text searches use the official portal."]}
