"""Gene-centric biological map assembly with explicit evidence provenance."""
from __future__ import annotations
from .core_resources import plain_failure
import json, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from .core_universal_research import _get_json, _record, ResearchCache, reactome_entries

GENE_ENGINE_VERSION = "0.1.0"
SPECIES = {
    "homo sapiens":"homo_sapiens", "human":"homo_sapiens",
    "mus musculus":"mus_musculus", "mouse":"mus_musculus",
    "rattus norvegicus":"rattus_norvegicus", "rat":"rattus_norvegicus",
    "danio rerio":"danio_rerio", "zebrafish":"danio_rerio",
    "drosophila melanogaster":"drosophila_melanogaster", "fly":"drosophila_melanogaster",
    "saccharomyces cerevisiae":"saccharomyces_cerevisiae", "yeast":"saccharomyces_cerevisiae",
    "bos taurus":"bos_taurus", "cow":"bos_taurus",
    "gallus gallus":"gallus_gallus", "chicken":"gallus_gallus",
}

def _ensembl_gene(symbol, organism):
    species=SPECIES.get((organism or "human").strip().lower())
    if not species:
        raise ValueError("Unsupported/ambiguous organism for Ensembl lookup. Use a supported species name.")
    url=f"https://rest.ensembl.org/lookup/symbol/{species}/{urllib.parse.quote(symbol)}?expand=1"
    req_url=url
    # urllib.request is imported with the module. Importing it here made
    # "urllib" a local name for the whole function, so the quote() above
    # raised UnboundLocalError and the Ensembl lookup never ran.
    req=urllib.request.Request(req_url,headers={"User-Agent":"BIOINTELLIGENCE-GeneIntelligence/0.1","Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=20) as response:
        data=json.loads(response.read(12*1024*1024).decode("utf-8"))
    if not data or not data.get("id"):
        return []
    transcripts=[]
    for t in data.get("Transcript",[]) or []:
        tr={"id":t.get("id"),"biotype":t.get("biotype"),"start":t.get("start"),
            "end":t.get("end"),"strand":t.get("strand"),"is_canonical":t.get("is_canonical"),
            "version":t.get("version"),"exon_count":len(t.get("Exon",[]) or [])}
        translation=t.get("Translation")
        if translation:
            tr["translation"]={k:translation.get(k) for k in ("id","start","end","length","version") if translation.get(k) is not None}
        transcripts.append(tr)
    payload={"ensembl_gene_id":data.get("id"),"display_name":data.get("display_name"),
        "description":data.get("description"),"species":data.get("species"),
        "assembly_name":data.get("assembly_name"),"biotype":data.get("biotype"),
        "chromosome":data.get("seq_region_name"),"start":data.get("start"),"end":data.get("end"),
        "strand":data.get("strand"),"version":data.get("version"),"transcripts":transcripts}
    return [_record("Ensembl",data.get("id"),"gene annotation and transcript model",
        data.get("display_name") or symbol,f"https://www.ensembl.org/id/{data.get('id')}",
        payload,version=data.get("version"),grade="D")]

def _string_network(symbol, organism, limit=20, required_score=400):
    taxid={"human":9606,"homo sapiens":9606,"mouse":10090,"mus musculus":10090,
           "rat":10116,"rattus norvegicus":10116,"yeast":4932,
           "saccharomyces cerevisiae":4932,"zebrafish":7955,"danio rerio":7955,
           "fly":7227,"drosophila melanogaster":7227}.get((organism or "human").lower())
    if taxid is None:
        raise ValueError("STRING connector currently supports human, mouse, rat, yeast, zebrafish and fly.")
    params=urllib.parse.urlencode({"identifiers":symbol,"species":taxid,
        "required_score":int(required_score),"limit":int(limit),"caller_identity":"BIOINTELLIGENCE"})
    data=_get_json("https://string-db.org/api/json/network?"+params)
    records=[]
    for item in data if isinstance(data,list) else []:
        partner=item.get("preferredName_B") or item.get("stringId_B")
        records.append(_record("STRING",item.get("stringId_B"),"predicted/curated functional association",
            partner,f"https://string-db.org/network/{item.get('stringId_B')}",
            {"query_gene":item.get("preferredName_A"),"partner":partner,
             "combined_score":item.get("score"),"evidence_scores":{
                 k:item.get(k) for k in ("nscore","fscore","pscore","ascore","escore","dscore","tscore")}},
            grade="C"))
    return records

def _reactome_gene_pathways(symbol, organism):
    species=organism or "Homo sapiens"
    params=urllib.parse.urlencode({"query":symbol,"species":species,"types":"Pathway","cluster":"true"})
    payload=_get_json("https://reactome.org/ContentService/search/query?"+params)
    items=reactome_entries(payload)
    out=[]
    for item in items[:30]:
        rid=item.get("stId") or item.get("dbId")
        if rid:
            out.append(_record("Reactome",rid,"curated pathway annotation",
                item.get("name") or symbol,f"https://reactome.org/content/detail/{rid}",
                {"species":item.get("species"),"type":item.get("type"),
                 "exactType":item.get("exactType"),"databaseName":item.get("databaseName")},
                grade="D"))
    return out



def _string_expanded_network(symbol, organism, max_degree=1, interaction_limit=20, required_score=400):
    """Bounded breadth-first STRING expansion; edges remain functional associations."""
    import networkx as nx
    max_degree=max(1,min(int(max_degree),3))
    if max_degree == 1:
        legacy = _string_network(symbol, organism, interaction_limit, required_score)
        edges=[]
        for rec in legacy:
            d=rec.get("data",{})
            edges.append({"source":d.get("query_gene") or symbol,
                          "target":d.get("partner") or rec.get("title"),
                          "combined_score":d.get("combined_score"),
                          "evidence_scores":d.get("evidence_scores",{}),
                          "evidence_type":"STRING functional association",
                          "direct_physical_binding_proven":False})
        nodes=[{"id":symbol,"degree_from_query":0,"is_query":True}]
        for edge in edges:
            if edge["target"]:nodes.append({"id":edge["target"],"degree_from_query":1,"is_query":False})
        return {"nodes":nodes,"edges":edges,"requested_max_degree":1,
                "actual_max_degree":1 if edges else 0,
                "limits":{"per_seed_interaction_limit":interaction_limit,"bounded_seed_queries":1}}
    taxid={"human":9606,"homo sapiens":9606,"mouse":10090,"mus musculus":10090,
           "rat":10116,"rattus norvegicus":10116,"yeast":4932,
           "saccharomyces cerevisiae":4932,"zebrafish":7955,"danio rerio":7955,
           "fly":7227,"drosophila melanogaster":7227}.get((organism or "human").lower())
    if taxid is None: raise ValueError("Unsupported STRING organism.")
    graph=nx.Graph()
    graph.add_node(symbol, source="query")
    frontier={symbol}; visited={symbol}; queried=set(); raw_edges={}
    # Hard limits keep depth-3 expansion bounded and prevent unbounded API fan-out.
    max_seed_queries={1:1,2:12,3:30}[max_degree]
    for depth in range(1,max_degree+1):
        next_frontier=set()
        for seed in sorted(frontier):
            if seed in queried: continue
            if len(queried)>=max_seed_queries: break
            queried.add(seed)
            params=urllib.parse.urlencode({"identifiers":seed,"species":taxid,
                "required_score":int(required_score),"limit":int(interaction_limit),
                "caller_identity":"BIOINTELLIGENCE"})
            rows=_get_json("https://string-db.org/api/json/network?"+params)
            for item in rows if isinstance(rows,list) else []:
                a=item.get("preferredName_A") or seed
                b=item.get("preferredName_B") or item.get("stringId_B")
                if not a or not b: continue
                score=float(item.get("score") or 0)
                key=tuple(sorted((a,b)))
                if key not in raw_edges or score>raw_edges[key]["combined_score"]:
                    raw_edges[key]={"source":a,"target":b,"combined_score":score,
                        "evidence_scores":{k:item.get(k) for k in ("nscore","fscore","pscore","ascore","escore","dscore","tscore")}}
                graph.add_edge(a,b,weight=score,degree=depth)
                if b not in visited: next_frontier.add(b)
                visited.add(a); visited.add(b)
        frontier=next_frontier-queried
        if not frontier: break
    nodes=[]
    for node in graph.nodes:
        nodes.append({"id":node,"degree_from_query":nx.shortest_path_length(graph,symbol,node),
                      "is_query":node==symbol})
    edges=[]
    for (a,b),data in raw_edges.items():
        try: degree=nx.shortest_path_length(graph,symbol,a)
        except Exception: degree=None
        edges.append({"source":a,"target":b,"degree_from_query":degree,
                      **data,"evidence_type":"STRING functional association",
                      "direct_physical_binding_proven":False})
    return {"nodes":nodes,"edges":edges,"requested_max_degree":max_degree,
            "actual_max_degree":max((n["degree_from_query"] for n in nodes),default=0),
            "limits":{"per_seed_interaction_limit":interaction_limit,
                      "bounded_seed_queries":max_seed_queries}}

def _clinvar_gene_variants(symbol, organism):
    if (organism or "").lower() not in ("human","homo sapiens"):
        raise ValueError("ClinVar connector currently supports human gene-symbol queries only.")
    # ClinVar holds human variants only; an organism term added nothing and
    # may be why the first live run found no TP53 variants at all.
    term=f'{symbol}[gene]'
    url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"+urllib.parse.urlencode(
        {"db":"clinvar","term":term,"retmax":100,"retmode":"json"})
    payload=_get_json(url)
    result=payload.get("esearchresult",{})
    if result.get("ERROR"):
        raise ValueError(f"ClinVar did not accept the search: {result['ERROR']}")
    ids=result.get("idlist",[])
    if not ids:return []
    summary_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?"+urllib.parse.urlencode(
        {"db":"clinvar","id":",".join(ids),"retmode":"json"})
    summary=_get_json(summary_url).get("result",{})
    records=[]
    for uid in ids:
        d=summary.get(uid,{})
        title=d.get("title") or d.get("variation_set", [{}])[0].get("variation_name") or uid
        records.append(_record("NCBI ClinVar",uid,"clinical variant submission/aggregate",
            title,f"https://www.ncbi.nlm.nih.gov/clinvar/variation/{uid}/",
            {"title":d.get("title"),"clinical_significance":d.get("clinical_significance"),
             "review_status":d.get("review_status"),"genes":d.get("genes"),
             "variation_set":d.get("variation_set"),"accession":d.get("accession"),
             "date_last_updated":d.get("date_last_updated")},grade="D"))
    return records

def _geo_gene_datasets(symbol, organism):
    term=f'"{symbol}"[All Fields]'
    if organism: term+=f' AND "{organism}"[Organism]'
    url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"+urllib.parse.urlencode(
        {"db":"gds","term":term,"retmax":40,"retmode":"json"})
    payload=_get_json(url); ids=payload.get("esearchresult",{}).get("idlist",[])
    if not ids:return []
    sm_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?"+urllib.parse.urlencode(
        {"db":"gds","id":",".join(ids),"retmode":"json"})
    sm=_get_json(sm_url).get("result",{})
    records=[]
    for uid in ids:
        d=sm.get(uid,{})
        acc=d.get("accession") or d.get("gpl") or uid
        records.append(_record("NCBI GEO",acc,"gene-related expression dataset candidate",
            d.get("title") or acc,f"https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={acc}",
            {"title":d.get("title"),"summary":d.get("summary"),"gdsType":d.get("gdsType"),
             "taxon":d.get("taxon"),"pubmedids":d.get("pubmedids"),
             "n_samples":d.get("n_samples"),"gpl":d.get("gpl")},grade="D"))
    return records

def _ensembl_regulatory(gene_id, organism):
    species=SPECIES.get((organism or "human").lower())
    if not species: raise ValueError("Unsupported Ensembl species.")
    url=f"https://rest.ensembl.org/overlap/id/{urllib.parse.quote(gene_id)}?feature=regulatory;content-type=application/json"
    req=urllib.request.Request(url,headers={"User-Agent":"BIOINTELLIGENCE-GeneIntelligence/0.1","Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=20) as response:
        data=json.loads(response.read(8*1024*1024).decode("utf-8"))
    out=[]
    for item in data if isinstance(data,list) else []:
        rid=item.get("id") or f"{item.get('start')}-{item.get('end')}"
        out.append(_record("Ensembl Regulation",rid,"overlapping regulatory feature",
            item.get("feature_type") or item.get("biotype") or rid,
            f"https://www.ensembl.org/{species}/Location/View?r={item.get('seq_region_name')}:{item.get('start')}-{item.get('end')}",
            {k:item.get(k) for k in ("seq_region_name","start","end","strand","feature_type","biotype","description","analysis") if item.get(k) is not None},
            grade="D"))
    return out


def build_gene_intelligence(symbol: str, organism: str = "Homo sapiens",
                             online: bool = True, cache_path: str|Path = "biointel_gene_cache.sqlite",
                             interaction_limit: int = 20, required_score: int = 400,
                             network_degree: int = 1, include_variants: bool = True,
                             include_expression_datasets: bool = True,
                             include_regulatory_features: bool = True) -> dict:
    """Build a source-attributed gene map with bounded network and public dataset searches."""
    gene=(symbol or "").strip()
    if not gene: raise ValueError("Enter a gene symbol or Ensembl identifier.")
    org=(organism or "Homo sapiens").strip()
    cache=ResearchCache(cache_path)
    records=[]; statuses={}
    ensembl=[]
    if online:
        try:
            ensembl=_ensembl_gene(gene,org); records.extend(ensembl)
            statuses["Ensembl"]={"status":"success" if ensembl else "no_results","record_count":len(ensembl)}
        except Exception as exc: statuses["Ensembl"]={"status":"unavailable","detail":plain_failure("Ensembl",exc),"technical":f"{type(exc).__name__}: {exc}"}
    else:
        ensembl=cache.get("Ensembl",org+"|"+gene,max_age_days=36500) or []
        records.extend(ensembl); statuses["Ensembl"]={"status":"offline_cache" if ensembl else "not_cached","record_count":len(ensembl)}
    ensembl_data=next((r.get("data",{}) for r in ensembl),{})
    gene_id=ensembl_data.get("ensembl_gene_id")
    tasks={}
    if online:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        def add(name, fn):
            tasks[name]=fn
        add("STRING",lambda:_string_expanded_network(gene,org,network_degree,interaction_limit,required_score))
        add("Reactome",lambda:_reactome_gene_pathways(gene,org))
        if include_variants:add("ClinVar",lambda:_clinvar_gene_variants(gene,org))
        if include_expression_datasets:add("GEO",lambda:_geo_gene_datasets(gene,org))
        if include_regulatory_features and gene_id:add("Ensembl Regulation",lambda:_ensembl_regulatory(gene_id,org))
        with ThreadPoolExecutor(max_workers=min(5,len(tasks) or 1)) as pool:
            futures={pool.submit(fn):name for name,fn in tasks.items()}
            for future in as_completed(futures):
                name=futures[future]
                try:
                    result=future.result()
                    if name=="STRING":
                        # Store edge records in the same provenance list, with graph separately.
                        for edge in result["edges"]:
                            records.append(_record("STRING",f"{edge['source']}--{edge['target']}",
                                "functional association",
                                edge["target"] if edge.get("source")==gene else f"{edge['source']} ↔ {edge['target']}",
                                f"https://string-db.org",edge,grade="C"))
                        cache.put(name,org+"|"+gene,result)
                        statuses[name]={"status":"success" if result["edges"] else "no_results",
                                        "record_count":len(result["edges"]),"actual_degree":result["actual_max_degree"]}
                    else:
                        records.extend(result); cache.put(name,org+"|"+gene,result)
                        statuses[name]={"status":"success" if result else "no_results","record_count":len(result)}
                except Exception as exc:
                    statuses[name]={"status":"unavailable","detail":plain_failure(name,exc),
                                   "technical":f"{type(exc).__name__}: {exc}"}
    else:
        for name in ["STRING","Reactome","ClinVar","GEO","Ensembl Regulation"]:
            if name in ("ClinVar",) and not include_variants:continue
            if name=="GEO" and not include_expression_datasets:continue
            if name=="Ensembl Regulation" and (not include_regulatory_features or not gene_id):continue
            result=cache.get(name,org+"|"+gene,max_age_days=36500)
            if result is None:statuses[name]={"status":"not_cached","record_count":0}
            else:
                if name=="STRING":
                    for edge in result.get("edges",[]):
                        records.append(_record("STRING",f"{edge['source']}--{edge['target']}","functional association",
                            edge["target"] if edge.get("source")==gene else f"{edge['source']} ↔ {edge['target']}",
                            "https://string-db.org",edge,grade="C"))
                else:records.extend(result)
                statuses[name]={"status":"offline_cache","record_count":len(result.get("edges",[])) if name=="STRING" else len(result)}
    pathways=[r for r in records if r["source_database"]=="Reactome"]
    interactions=[r for r in records if r["source_database"]=="STRING"]
    variants=[r for r in records if r["source_database"]=="NCBI ClinVar"]
    datasets=[r for r in records if r["source_database"]=="NCBI GEO"]
    regulatory=[r for r in records if r["source_database"]=="Ensembl Regulation"]
    # Reconstruct the graph from returned edge records for a stable report payload.
    network={"degree":network_degree,"nodes":[{"id":gene,"is_query":True}],"edges":[]}
    seen={gene}
    for rec in interactions:
        edge=rec["data"]; network["edges"].append(edge)
        for node in (edge.get("source"),edge.get("target")):
            if node and node not in seen:seen.add(node);network["nodes"].append({"id":node,"is_query":False})
    return {
        "engine":"Gene Intelligence Engine","version":GENE_ENGINE_VERSION,
        "query":{"gene_symbol":gene,"organism":org,"organism_resolved":org.lower() in SPECIES},
        "gene_overview":{"ensembl_gene_id":ensembl_data.get("ensembl_gene_id"),
            "description":ensembl_data.get("description"),"biotype":ensembl_data.get("biotype"),
            "genomic_location":{k:ensembl_data.get(k) for k in ("chromosome","start","end","strand","assembly_name") if ensembl_data.get(k) is not None}},
        "transcripts":ensembl_data.get("transcripts",[]),
        "protein_products":[t.get("translation") for t in ensembl_data.get("transcripts",[]) if t.get("translation")],
        "interaction_network":{**network,"records":interactions},"pathways":{"source":"Reactome","records":pathways},
        "regulatory_features":regulatory,"variant_records":variants,
        "expression_dataset_candidates":datasets,
        "records":records,"source_status":statuses,
        "not_yet_integrated":{
            "expression":["GTEx quantitative tissue expression","Human Protein Atlas","direct GEO differential-expression analysis","SRA raw reads","single-cell and spatial expression matrices"],
            "regulation":["TF binding motif/ChIP evidence","enhancer-promoter links","miRNA/lncRNA/circRNA","epigenomic marks","causal direction"],
            "variants":["dbSNP","COSMIC","GWAS","variant pathogenicity prediction and transcript consequence integration"],
            "disease_drugs":["Open Targets","DisGeNET","DrugBank","ClinicalTrials.gov","target engagement evidence"],
            "structure_ptm":["AlphaFold DB","PDB","InterPro","Pfam","PTM sites","protein complexes"],
            "perturbation":["CRISPR screens","Perturb-seq","GEARS","drug perturbation","gene-protein-reaction rules"],
            "dynamics":["ODE","stochastic","dynamic FBA","validated time-course phenotype"]},
        "evidence_policy":{"database_annotations":"D","STRING_functional_associations":"C",
            "experimental_grade_A_or_B":"Not assigned automatically; requires study-level appraisal",
            "conflicts":"Not assessed"},
        "limitations":["This is an expanded but incomplete gene intelligence implementation.",
            "STRING edges are functional associations, not necessarily direct physical binding; degree-2/3 expansion is bounded by query limits.",
            "Reactome search hits are candidates and require gene-membership verification.",
            "GEO records are dataset candidates, not proof of expression in the gene's cell type.",
            "ClinVar records are submissions/aggregates and require transcript, condition and review-status interpretation.",
            "Ensembl regulatory overlaps do not by themselves establish regulatory activity or direction.",
            "No knockout/overexpression/drug phenotype or causal cell response is predicted.",
            "No expression quantification, single-cell/spatial analysis, or time-course simulation is performed."],
        "provenance":{"online":bool(online),"model_version":GENE_ENGINE_VERSION,
            "cache_path":str(cache_path),"sources":["Ensembl REST","STRING API","Reactome Content Service","NCBI ClinVar E-utilities","NCBI GEO E-utilities"]}}
