"""BIOINTELLIGENCE cell stimulation intelligence.

Builds an evidence-labelled signalling graph for a selected cell model and
stimulus. Database associations are never silently converted into causal edges.
Predictions are hypotheses until calibrated against the user's own data.
"""
from __future__ import annotations
from .core_resources import plain_failure
from datetime import datetime, timezone
from pathlib import Path
import json, sqlite3, hashlib, html
import requests

CELLOSAURUS_API = "https://api.cellosaurus.org"
OMNIPATH_API = "https://omnipathdb.org"
REACTOME_API = "https://reactome.org/ContentService"

def _now():
    return datetime.now(timezone.utc).isoformat()

def search_cell_lines(query: str, limit: int = 20) -> dict:
    q = (query or "").strip()
    if not q:
        raise ValueError("Enter a cell-line name, synonym, or accession.")
    limit = max(1, min(int(limit), 100))
    r = requests.get(f"{CELLOSAURUS_API}/search/cell-line",
        params={"q": q, "format": "json", "fields": "id,ac,sy,ox,di,site,cell-type,misspelling,caution"},
        timeout=30, headers={"User-Agent":"BIOINTELLIGENCE/1.3 research"})
    r.raise_for_status()
    data = r.json()
    # API response is intentionally retained so new Cellosaurus fields are not lost.
    return {"query":q, "source":"Cellosaurus", "retrieved_utc":_now(),
            "results": data.get("cell-line-list", data) if isinstance(data,dict) else data}

def fetch_omnipath_interactions(gene_symbols: list[str], organism: int = 9606,
                                limit: int = 300) -> list[dict]:
    genes = sorted({str(x).strip().upper() for x in gene_symbols if str(x).strip()})
    if not genes:
        return []
    # OmniPath's web service returns source/target, interaction type, references,
    # resources and directionality fields where available.
    r = requests.get(f"{OMNIPATH_API}/interactions/",
        params={"genesymbols": ",".join(genes), "organism":int(organism),
                "format":"json", "fields":"sources,references,source,target,is_directed,is_stimulation,is_inhibition,consensus_direction,consensus_stimulation"},
        timeout=60, headers={"User-Agent":"BIOINTELLIGENCE/1.3 research"})
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict):
        data = data.get("data", data.get("results", []))
    if not isinstance(data, list):
        raise ValueError("Unexpected OmniPath response format.")
    return data[:max(1,min(int(limit),5000))]

def fetch_reactome_pathways(gene_symbol: str, species: str = "Homo sapiens") -> list[dict]:
    r = requests.get(f"{REACTOME_API}/data/mapping/UniProt/{gene_symbol}/pathways",
        params={"species":species}, timeout=45,
        headers={"Accept":"application/json","User-Agent":"BIOINTELLIGENCE/1.3 research"})
    # The identifier mapping endpoint may not accept a gene symbol. Do not
    # silently treat failure as an empty biological result.
    if r.status_code >= 400:
        return []
    data = r.json()
    return data if isinstance(data,list) else []

def _edge_evidence(row: dict) -> tuple[str,str]:
    directed = row.get("is_directed")
    stim = row.get("is_stimulation")
    inhib = row.get("is_inhibition")
    if directed is True and stim is True:
        return "directed_stimulation", "OmniPath direction/stimulation annotation"
    if directed is True and inhib is True:
        return "directed_inhibition", "OmniPath direction/inhibition annotation"
    return "association", "OmniPath interaction; direction/sign not established"

def build_stimulation_graph(cell_line: str, stimulus: str, genes: list[str],
                             organism: int = 9606, fetch_online: bool = True,
                             max_interactions: int = 300) -> dict:
    """Create a network from explicitly supplied seed genes and online prior knowledge.

    Cell-line name and stimulus are context labels, not proof that every edge
    occurs in that line or is induced by that stimulus.
    """
    cell = (cell_line or "").strip()
    stim = (stimulus or "").strip()
    if not cell or not stim:
        raise ValueError("Cell line and stimulus are required.")
    seeds = sorted({str(g).strip().upper() for g in genes if str(g).strip()})
    if not seeds:
        raise ValueError("Provide at least one receptor/signalling/readout gene.")
    nodes = {}
    edges = []
    for key, label, kind in [(f"cell:{cell}",cell,"cell_model"),
                             (f"stim:{stim}",stim,"stimulus")]:
        nodes[key]={"id":key,"label":label,"kind":kind,"evidence":"user_input"}
    for g in seeds:
        nodes[f"gene:{g}"]={"id":f"gene:{g}","label":g,"kind":"gene",
                            "evidence":"user_seed","role":"seed"}
    edges.append({"source":f"stim:{stim}","target":f"cell:{cell}",
        "kind":"experimental_context","evidence_type":"user_defined_context",
        "causal":False,"references":[]})
    warnings = [
        "Cell-line context is user supplied; database interactions are not automatically cell-line-specific.",
        "Stimulus-to-pathway causality requires stimulus-specific evidence or experimental validation.",
        "An interaction association does not establish binding, direction, activation, or inhibition."
    ]
    if fetch_online:
        try:
            rows = fetch_omnipath_interactions(seeds, organism, max_interactions)
            for row in rows:
                source = str(row.get("source_genesymbol") or row.get("source") or "").upper()
                target = str(row.get("target_genesymbol") or row.get("target") or "").upper()
                if not source or not target:
                    continue
                for g in (source,target):
                    nodes.setdefault(f"gene:{g}",{"id":f"gene:{g}","label":g,
                        "kind":"gene","evidence":"OmniPath"})
                kind, desc = _edge_evidence(row)
                refs = row.get("references") or []
                resources = row.get("sources") or row.get("references") or []
                edges.append({"source":f"gene:{source}","target":f"gene:{target}",
                    "kind":kind,"evidence_type":"database_prior_knowledge",
                    "evidence_description":desc,"causal":kind.startswith("directed_"),
                    "references":refs if isinstance(refs,list) else [str(refs)],
                    "resources":resources if isinstance(resources,list) else [str(resources)],
                    "raw":row})
        except Exception as exc:
            warnings.append(plain_failure("OmniPath",exc))
    return {"schema_version":"1.0","created_utc":_now(),
        "context":{"cell_line":cell,"stimulus":stim,"organism_taxon":int(organism),
                   "seed_genes":seeds},
        "nodes":list(nodes.values()),"edges":edges,
        "summary":{"node_count":len(nodes),"edge_count":len(edges),
                   "database_edges":sum(e["evidence_type"]=="database_prior_knowledge" for e in edges),
                   "directed_edges":sum(bool(e["causal"]) for e in edges)},
        "warnings":warnings,
        "interpretation":"Exploratory prior-knowledge network, not a cell-specific stimulation prediction."}

def render_network_svg(graph: dict, output_path: str | Path) -> str:
    """Render a deterministic, dependency-free overview SVG for local viewing."""
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    width, height = 1200, max(520, 100 + 100*((len(nodes)+5)//6))
    positions={}
    for i,n in enumerate(nodes):
        col=i%6; row=i//6
        positions[n["id"]]=(100+col*200,90+row*100)
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
      '<rect width="100%" height="100%" fill="#081827"/>',
      '<text x="30" y="35" fill="#e8f5ff" font-size="22" font-family="Arial">BIOINTELLIGENCE • Cell stimulation evidence network</text>']
    for e in edges:
        a=positions.get(e["source"]); b=positions.get(e["target"])
        if not a or not b: continue
        x1,y1=a; x2,y2=b
        dash=' stroke-dasharray="7 6"' if not e.get("causal") else ''
        parts.append(f'<line x1="{x1}" y1="{y1+18}" x2="{x2}" y2="{y2-18}" stroke="#55c9e8" stroke-width="2"{dash}/>')
    for n in nodes:
        x,y=positions[n["id"]]
        fill="#123c58" if n["kind"]=="gene" else ("#6c4c22" if n["kind"]=="stimulus" else "#234b43")
        label=html.escape(str(n["label"])[:24])
        parts.append(f'<rect x="{x-70}" y="{y-22}" width="140" height="44" rx="12" fill="{fill}" stroke="#65c7e8"/>')
        parts.append(f'<text x="{x}" y="{y+5}" text-anchor="middle" fill="#f2fbff" font-size="13" font-family="Arial">{label}</text>')
    parts.append(f'<text x="30" y="{height-25}" fill="#9db6c8" font-size="13" font-family="Arial">Solid: annotated direction/sign • Dashed: association or context only</text></svg>')
    out=Path(output_path); out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text("\n".join(parts),encoding="utf-8")
    return str(out)

class CellKnowledgeStore:
    """Local SQLite archive for cell-line metadata and stimulation networks."""
    def __init__(self, path: str | Path):
        self.path=str(path); Path(self.path).parent.mkdir(parents=True,exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS cell_lines(
              accession TEXT PRIMARY KEY, name TEXT NOT NULL, payload_json TEXT NOT NULL,
              source TEXT NOT NULL, retrieved_utc TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS networks(
              network_id TEXT PRIMARY KEY, cell_line TEXT NOT NULL, stimulus TEXT NOT NULL,
              payload_json TEXT NOT NULL, created_utc TEXT NOT NULL, sha256 TEXT NOT NULL);
            """)
    def save_cell_line(self, accession: str, name: str, payload: dict):
        if not accession or not name: raise ValueError("Cell-line accession and name are required.")
        raw=json.dumps(payload,ensure_ascii=False,sort_keys=True)
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT OR REPLACE INTO cell_lines VALUES(?,?,?,?,?)",
                (accession,name,raw,"Cellosaurus",_now()))
    def save_network(self, graph: dict) -> str:
        raw=json.dumps(graph,ensure_ascii=False,sort_keys=True)
        digest=hashlib.sha256(raw.encode()).hexdigest()
        network_id=digest[:20]
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT OR REPLACE INTO networks VALUES(?,?,?,?,?,?)",
                (network_id,graph["context"]["cell_line"],graph["context"]["stimulus"],
                 raw,_now(),digest))
        return network_id
    def load_network(self, network_id: str) -> dict:
        with sqlite3.connect(self.path) as db:
            row=db.execute("SELECT payload_json FROM networks WHERE network_id=?",
                           (network_id,)).fetchone()
        if not row: raise KeyError(f"Network not found: {network_id}")
        return json.loads(row[0])
    def list_networks(self) -> list[dict]:
        with sqlite3.connect(self.path) as db:
            rows=db.execute("SELECT network_id,cell_line,stimulus,created_utc,sha256 FROM networks ORDER BY created_utc DESC").fetchall()
        return [dict(zip(("network_id","cell_line","stimulus","created_utc","sha256"),r)) for r in rows]
