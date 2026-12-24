"""Dataset file discovery, safe import, comparison and evidence synthesis.

Repository metadata is never presented as measured biological evidence. File
URLs are exposed only when a repository supplies a concrete downloadable file.
"""
from __future__ import annotations
import hashlib, json, os, re, time, urllib.parse, urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

UA = "BIOINTELLIGENCE/1.20.0 (dataset workflow)"
ALLOWED_DOWNLOAD_HOSTS = {
    "ftp.ncbi.nlm.nih.gov", "ftp.sra.ebi.ac.uk", "sra-download.ncbi.nlm.nih.gov",
    "www.ebi.ac.uk", "ebi.ac.uk", "idr.openmicroscopy.org",
    "cellxgene.cziscience.com", "datasets.cellxgene.cziscience.com",
    "storage.googleapis.com", "amazonaws.com", "s3.amazonaws.com",
}

class _Links(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]
    def handle_starttag(self, tag, attrs):
        if tag.lower()=="a":
            href=dict(attrs).get("href","")
            if href: self.links.append(href)

def _json(url: str, timeout: int=30):
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as r: return json.loads(r.read(32*1024*1024).decode("utf-8","replace"))

def _html_links(url: str):
    req=urllib.request.Request(url,headers={"User-Agent":UA})
    with urllib.request.urlopen(req,timeout=30) as r: raw=r.read(8*1024*1024).decode("utf-8","replace")
    p=_Links(); p.feed(raw); return [urllib.parse.urljoin(url,x) for x in p.links]

def _file(name,url,source,kind="data_file",size=None,checksum=None,license_info="Not specified"):
    return {"name":str(name),"url":str(url),"source":source,"file_type":Path(str(name)).suffix.lower().lstrip(".") or kind,
            "size_bytes":int(size) if str(size or "").isdigit() else None,"checksum":checksum,
            "license":license_info,"downloadable":bool(url)}

def _geo_files(acc):
    m=re.match(r"^(GSE|GSM|GPL)(\d+)$",str(acc).upper())
    if not m: return []
    prefix,num=m.groups(); group=prefix+num[:-3]+"nnn" if len(num)>3 else prefix+"nnn"
    base=f"https://ftp.ncbi.nlm.nih.gov/geo/series/{group}/{prefix}{num}/"
    found=[]
    for folder in (base,base+"suppl/"):
        try: urls=_html_links(folder)
        except Exception: continue
        for u in urls:
            name=urllib.parse.unquote(urllib.parse.urlparse(u).path.rsplit("/",1)[-1])
            if not name or name in {"../","./"} or u.endswith("/"): continue
            if name.lower().endswith((".txt",".tsv",".csv",".gz",".tar",".tgz",".h5",".h5ad",".soft",".xlsx",".mtx")):
                found.append(_file(name,u,"NCBI GEO"))
    return list({x["url"]:x for x in found}.values())

def _sra_files(acc):
    url="https://www.ebi.ac.uk/ena/portal/api/filereport?"+urllib.parse.urlencode({
        "accession":acc,"result":"read_run","fields":"run_accession,fastq_ftp,fastq_md5,fastq_bytes","format":"json","limit":100})
    rows=_json(url)
    out=[]
    for row in rows if isinstance(rows,list) else []:
        urls=str(row.get("fastq_ftp") or "").split(";")
        md5=str(row.get("fastq_md5") or "").split(";"); sizes=str(row.get("fastq_bytes") or "").split(";")
        for i,raw in enumerate(urls):
            if not raw: continue
            full=raw if raw.startswith("http") else "https://"+raw.lstrip("/")
            name=full.rsplit("/",1)[-1]
            out.append(_file(name,full,"ENA/SRA","fastq",sizes[i] if i<len(sizes) else None,md5[i] if i<len(md5) else None))
    return out

def _walk_files(obj,source):
    out=[]
    def walk(x):
        if isinstance(x,dict):
            name=x.get("fileName") or x.get("filename") or x.get("name") or x.get("path")
            url=x.get("url") or x.get("downloadUrl") or x.get("download_url")
            if name and url and isinstance(url,str) and url.startswith("http"):
                out.append(_file(name,url,source,size=x.get("size") or x.get("fileSize"),checksum=x.get("md5") or x.get("sha256")))
            for v in x.values(): walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(obj)
    return list({x["url"]:x for x in out}.values())

def list_dataset_files(record: dict) -> dict:
    """Return known files for a selected record; never invent a file URL."""
    source=str(record.get("source_database") or "")
    accession=str(record.get("source_record_id") or "")
    files=[]; notes=[]
    if record.get("record_type")=="repository_portal":
        notes.append("This is a repository entry point, not a matched dataset accession.")
    elif source=="NCBI GEO":
        files=_geo_files(accession)
        if not files: notes.append("No directory file listing was retrieved. Open the GEO record to inspect supplementary files and processed/raw data links.")
    elif source=="NCBI SRA":
        files=_sra_files(accession)
        if not files: notes.append("ENA did not return FASTQ file URLs for this accession. Check whether this is a project, sample, experiment or run accession.")
    elif source=="BioStudies / BioImage Archive":
        detail=_json(f"https://www.ebi.ac.uk/biostudies/api/v1/studies/{urllib.parse.quote(accession)}?include=files")
        files=_walk_files(detail,source)
        if not files: notes.append("Study metadata was retrieved, but no direct file URL was exposed by the API response.")
    elif source=="CELLxGENE":
        notes.append("Collection search results do not expose a stable direct H5AD file URL. Open the collection page and select a dataset; import is enabled only when a concrete download URL is available.")
    elif source=="IDR":
        notes.append("IDR image metadata is available, but this connector does not infer a raw OME-TIFF URL from an OMERO image identifier. Use the IDR image page/export workflow.")
    else:
        files=_walk_files(record.get("data",{}),source)
        if not files: notes.append("This source record does not expose direct downloadable files through the current connector.")
    return {"source":source,"accession":accession,"record_title":record.get("title",""),"files":files,
            "file_count":len(files),"notes":notes,"source_url":record.get("url",""),
            "retrieved_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}

def _allowed(url):
    p=urllib.parse.urlparse(url)
    host=(p.hostname or "").lower()
    return p.scheme=="https" and any(host==h or host.endswith("."+h) for h in ALLOWED_DOWNLOAD_HOSTS)

def download_dataset_file(file_record: dict, destination: str | Path, max_bytes: int=20*1024**3) -> dict:
    """Stream one selected public file, verify advertised MD5/SHA256 if supplied."""
    url=str(file_record.get("url") or "")
    if not _allowed(url): raise ValueError("Download blocked: URL host is not in the BIOINTELLIGENCE repository allowlist.")
    name=Path(urllib.parse.unquote(urllib.parse.urlparse(url).path).split("/")[-1]).name
    if not name or name in {".",".."}: raise ValueError("The repository did not provide a valid filename.")
    root=Path(destination).expanduser().resolve(); root.mkdir(parents=True,exist_ok=True)
    target=(root/name).resolve()
    if root not in target.parents: raise ValueError("Unsafe destination filename.")
    req=urllib.request.Request(url,headers={"User-Agent":UA})
    digest=hashlib.sha256(); md5=hashlib.md5(); total=0; tmp=target.with_name(target.name+".part")
    try:
        with urllib.request.urlopen(req,timeout=60) as response, open(tmp,"wb") as out:
            final=response.geturl()
            if not _allowed(final): raise ValueError("Download redirect left the trusted repository host allowlist.")
            length=response.headers.get("Content-Length")
            if length and int(length)>max_bytes: raise ValueError(f"File is larger than the configured {max_bytes} byte import limit.")
            while True:
                chunk=response.read(1024*1024)
                if not chunk: break
                total+=len(chunk)
                if total>max_bytes: raise ValueError("File exceeded the configured import size limit.")
                out.write(chunk); digest.update(chunk); md5.update(chunk)
        expected=str(file_record.get("checksum") or "").lower()
        if expected and len(expected)==32 and md5.hexdigest()!=expected: raise ValueError("MD5 checksum verification failed.")
        if expected and len(expected)==64 and digest.hexdigest()!=expected: raise ValueError("SHA256 checksum verification failed.")
        os.replace(tmp,target)
    except Exception:
        try: tmp.unlink(missing_ok=True)
        except Exception: pass
        raise
    return {"status":"downloaded","path":str(target),"size_bytes":total,"sha256":digest.hexdigest(),
            "md5":md5.hexdigest(),"source_url":url,"source":file_record.get("source"),"file_type":file_record.get("file_type")}

def compare_dataset_records(records: list[dict], query: str="", source_status: dict | None=None) -> dict:
    """Compare source coverage and metadata without fabricating expression values."""
    valid=[r for r in records if r.get("record_type")!="repository_portal"]
    by_source={}; by_modality={}; organisms=set(); accessions=[]
    for r in valid:
        s=r.get("source_database","Unknown"); by_source[s]=by_source.get(s,0)+1
        m=r.get("modality") or "unspecified"; by_modality[m]=by_modality.get(m,0)+1
        if r.get("organism"): organisms.add(str(r["organism"]))
        accessions.append({"source":s,"accession":r.get("source_record_id"),"title":r.get("title"),"modality":m,"organism":r.get("organism"),"url":r.get("url")})
    return {"query":query,"dataset_record_count":len(valid),"source_count":len(by_source),"records_by_source":by_source,
            "records_by_modality":by_modality,"organisms_reported":sorted(organisms),"records":accessions,
            "agreement_assessment":"Not assessed from metadata alone. Comparable expression or phenotype values require importing the underlying data and harmonising assay, units, organism, tissue/cell type, condition and replicate structure.",
            "missing_data":{"sources_without_hits":sorted(k for k,v in (source_status or {}).items() if v.get("status")=="no_results" and not any(r.get("source_database")==k for r in valid)),"sources_unavailable_or_uncached":sorted(k for k,v in (source_status or {}).items() if v.get("status") in {"unavailable","not_cached"}),"metadata_fields_not_consistently_available":["organism","cell type","tissue","assay","condition","time point","sample size","replicates","processed data files"]},
            "limitations":["This is metadata-level comparison, not a statistical cross-study meta-analysis.","Absence of a repository hit is not evidence of biological absence.","Do not combine records across species, tissues, conditions or assays without explicit harmonisation."]}

def synthesize_dataset_evidence(records: list[dict], query: str="", source_status: dict | None=None) -> dict:
    """Build a provenance-first evidence summary; grade claims only when supplied."""
    comp=compare_dataset_records(records,query,source_status)
    claims=[]
    for r in records:
        d=r.get("data") or {}
        relation=d.get("relation") or d.get("effect")
        if relation:
            claims.append({"subject":d.get("subject") or query,"object":d.get("object") or query,
                "relation":relation,"evidence_type":r.get("evidence_type") or "unspecified",
                "source":r.get("source_database"),"source_id":r.get("source_record_id"),"url":r.get("url"),
                "experimental":d.get("experimental"),"pmid":d.get("pmid"),"doi":d.get("doi")})
    graded=None
    if claims:
        try:
            from .core_evidence_assessment import assess_evidence_records
            graded=assess_evidence_records(claims)
        except Exception as exc:
            graded={"status":"not_assessed","reason":str(exc)}
    return {"query":query,"overall_status":"metadata_only" if not claims else "metadata_plus_structured_claims",
        "evidence_summary":{"datasets_found":comp["dataset_record_count"],"independent_sources":comp["source_count"],
            "structured_claims_found":len(claims),"conflict_count":(graded or {}).get("conflict_count",0)},
        "supporting_information":[{"source":r.get("source_database"),"accession":r.get("source_record_id"),
            "title":r.get("title"),"evidence_class":r.get("evidence_type"),"url":r.get("url")} for r in records if r.get("record_type")!="repository_portal"],
        "conflicts":(graded or {}).get("conflicts",[]),"claim_assessment":graded,
        "missing_information":comp["missing_data"],
        "confidence":{"label":"not_scored" if not claims else "heuristic_review_priority_only",
            "score":None,"reason":"Repository metadata does not contain harmonised effect sizes, replicate-level measurements or full methods. No calibrated confidence probability is calculated."},
        "conclusion":"The search identifies candidate datasets and source records. It does not yet support a biological conclusion until the underlying files are imported, quality-controlled and analysed in comparable contexts.",
        "provenance":comp["records"],"limitations":comp["limitations"]+["Evidence synthesis does not read full-text papers or independently validate repository annotations."]}
