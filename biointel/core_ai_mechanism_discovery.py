"""Explainable candidate mechanism ranking from omics overlays and curated evidence.

The "AI-assisted" label refers to transparent evidence synthesis and prioritisation,
not a trained biological foundation model or autonomous causal inference.
"""
from __future__ import annotations
from collections import Counter, defaultdict
import networkx as nx

def _evidence_weight(row):
    value=row.get("review_weight")
    if value not in (None,""):
        try: return max(0.0,min(4.0,float(value)))
        except (TypeError,ValueError): pass
    kind=str(row.get("evidence_type","unspecified")).strip().lower().replace(" ","_")
    weights={
        "direct_biochemical":4.0,"genetic_perturbation":4.0,"structural":3.5,
        "functional_perturbation":3.5,"coimmunoprecipitation":3.0,"co_ip":3.0,
        "pull_down":3.0,"proximity_assay":2.5,"imaging_colocalization":1.5,
        "omics_correlation":1.0,"computational_prediction":0.5,"review":0.5,
        "unspecified":0.75,
    }
    return weights.get(kind,0.5)

def rank_candidate_mechanisms(evidence_records: list[dict], multiomics_network: dict,
                              max_hypotheses: int=50, max_path_edges: int=6) -> dict:
    """Enumerate simple signed paths and rank by evidence/omics coverage heuristics."""
    if not evidence_records: raise ValueError("No molecular evidence records supplied.")
    if not multiomics_network or not isinstance(multiomics_network.get("nodes"),list):
        raise ValueError("Build the multi-omics network overlay first.")
    if not 1 <= int(max_hypotheses) <= 200: raise ValueError("Maximum hypotheses must be 1-200.")
    if not 1 <= int(max_path_edges) <= 10: raise ValueError("Maximum path length must be 1-10 edges.")
    node_map={str(n.get("node","")).casefold():n for n in multiomics_network["nodes"]}
    directed=[]; contextual=[]
    for row in evidence_records:
        if row.get("direction")=="directed" and row.get("sign") in (-1,1):
            directed.append(dict(row))
        else: contextual.append(dict(row))
    graph=nx.DiGraph()
    pair=defaultdict(list)
    for row in directed:
        a=str(row.get("source","")).strip(); b=str(row.get("target","")).strip()
        if not a or not b: continue
        graph.add_edge(a,b); pair[(a,b)].append(row)
    if graph.number_of_nodes()>300:
        raise ValueError("Network has more than 300 nodes. Filter the evidence network before candidate path ranking.")
    paths=[]
    # Simple paths are bounded to avoid combinatorial explosion.
    for source in sorted(graph.nodes()):
        for target in sorted(graph.nodes()):
            if source==target or not nx.has_path(graph,source,target): continue
            try:
                iterator=nx.all_simple_paths(graph,source,target,cutoff=int(max_path_edges))
                for nodes in iterator:
                    if len(paths)>=int(max_hypotheses)*10: break
                    paths.append(nodes)
            except (nx.NetworkXNoPath,nx.NodeNotFound):
                continue
            if len(paths)>=int(max_hypotheses)*10: break
        if len(paths)>=int(max_hypotheses)*10: break
    hypotheses=[]
    for nodes in paths:
        edges=[pair[(nodes[i],nodes[i+1])] for i in range(len(nodes)-1)]
        # For each edge, retain the best-supported record for ranking while
        # keeping all record identifiers in the traceability payload.
        selected=[max(group,key=_evidence_weight) for group in edges]
        sign=1
        for edge in selected: sign*=int(edge["sign"])
        weights=[_evidence_weight(x) for x in selected]
        mean_weight=sum(weights)/len(weights) if weights else 0
        omics_nodes=[node_map.get(str(n).casefold()) for n in nodes]
        covered=[n for n in omics_nodes if n and int(n.get("n_layers",0))>0]
        coverage=(len(covered)/len(nodes)) if nodes else 0
        layers=sorted({layer for n in covered for layer in n.get("layers_present",[])})
        all_records=[r for group in edges for r in group]
        pmids=sorted({str(r.get("pmid")) for r in all_records if r.get("pmid")})
        databases=sorted({str(r.get("source_database")) for r in all_records if r.get("source_database")})
        citations=sum(1 for r in selected if any(r.get(k) for k in ("pmid","doi","source_id")))
        citation_fraction=citations/len(selected) if selected else 0
        # Check whether a given directed pair carries opposing curated signs.
        conflicts=[]
        for i,group in enumerate(edges):
            signs={int(r["sign"]) for r in group if r.get("sign") in (-1,1)}
            if len(signs)>1: conflicts.append(f"{nodes[i]} -> {nodes[i+1]}")
        # Weighted transparent heuristic, 0-100. Components are disclosed.
        evidence_component=(mean_weight/4.0)*45.0
        omics_component=coverage*35.0
        provenance_component=citation_fraction*10.0
        conflict_penalty=min(20.0,5.0*len(conflicts))
        score=max(0.0,min(100.0,evidence_component+omics_component+provenance_component-conflict_penalty))
        hypotheses.append({
            "source":nodes[0],"target":nodes[-1],"nodes":nodes,
            "edge_count":len(selected),"net_sign":sign,
            "net_effect":"positive propagation" if sign==1 else "negative propagation",
            "priority_score":round(score,2),
            "score_components":{
                "evidence_support_0_45":round(evidence_component,2),
                "omics_node_coverage_0_35":round(omics_component,2),
                "citation_completeness_0_10":round(provenance_component,2),
                "conflict_penalty":round(conflict_penalty,2),
            },
            "mean_evidence_weight_0_4":round(mean_weight,3),
            "omics_node_coverage":round(coverage,3),
            "omics_layers_present":layers,
            "covered_nodes":[n["node"] for n in covered],
            "uncovered_nodes":[nodes[i] for i,n in enumerate(omics_nodes) if not n or not n.get("n_layers")],
            "conflicting_edges":conflicts,
            "pmids":pmids,"databases":databases,
            "edge_evidence":[
                {"source":nodes[i],"target":nodes[i+1],
                 "records":[{k:r.get(k) for k in ("relation","sign","evidence_type",
                     "review_weight","support_band","pmid","doi","source_database","source_id",
                     "species","experimental","description")} for r in group]}
                for i,group in enumerate(edges)
            ],
            "hypothesis":"The listed signed regulatory edges form a candidate route from "
                        f"{nodes[0]} to {nodes[-1]}; perturbing an upstream node may alter the "
                        "downstream readout in the indicated qualitative direction.",
            "validation_needed":[
                "Confirm each edge in the relevant species, cell type, tissue and stimulus context.",
                "Test at least one upstream perturbation and downstream readout with biological replicates.",
                "Use an orthogonal assay and consider rescue to strengthen causal interpretation."
            ],
            "status":"candidate_hypothesis_not_validated"
        })
    hypotheses.sort(key=lambda h:(h["priority_score"],h["edge_count"]),reverse=True)
    hypotheses=hypotheses[:int(max_hypotheses)]
    gap_nodes=sorted({n for h in hypotheses for n in h["uncovered_nodes"]})
    return {
        "hypotheses":hypotheses,"n_hypotheses":len(hypotheses),
        "n_signed_directed_records":len(directed),"n_contextual_records":len(contextual),
        "n_omics_covered_network_nodes":multiomics_network.get("n_omics_matched_nodes",0),
        "n_network_nodes":multiomics_network.get("n_nodes",0),
        "omics_coverage_gaps":gap_nodes,
        "ranking_method":"Transparent heuristic: evidence support 45 points + omics node coverage 35 + citation completeness 10 - conflict penalty up to 20. Not a calibrated probability.",
        "limitations":[
            "This is explainable prioritisation, not a trained AI model or autonomous mechanism discovery.",
            "Candidate paths are assembled from supplied signed directed records; no new edges are inferred.",
            "Omics node coverage does not mean the omics change supports the direction of a specific edge.",
            "Evidence weights are heuristic and depend on supplied assay metadata.",
            "Conflicts are flagged only when opposing signs occur for the same directed edge in supplied records.",
            "Paths may combine different species, cell types, tissues, stimuli or timepoints.",
            "No causal inference, effect-size prediction, kinetics or statistical validation is performed."
        ]
    }

def flatten_hypotheses(result: dict) -> list[dict]:
    return [{
        "rank":i+1,"source":h["source"],"target":h["target"],
        "path":" -> ".join(h["nodes"]),"edge_count":h["edge_count"],
        "net_effect":h["net_effect"],"priority_score":h["priority_score"],
        "evidence_support":h["score_components"]["evidence_support_0_45"],
        "omics_coverage":h["omics_node_coverage"],
        "omics_layers":";".join(h["omics_layers_present"]),
        "pmids":";".join(h["pmids"]),
        "conflicting_edges":";".join(h["conflicting_edges"]),
        "status":h["status"]
    } for i,h in enumerate(result.get("hypotheses",[]))]
