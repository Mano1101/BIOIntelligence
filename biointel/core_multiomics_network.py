"""Evidence-preserving overlay of multi-omics results onto molecular networks.

Only imported molecular evidence defines network edges. Omics feature tables annotate
matching nodes; they never create regulatory edges or assign causal direction.
"""
from __future__ import annotations
from collections import Counter, defaultdict
import re

def _key(value):
    return re.sub(r"\s+","",str(value or "").strip()).casefold()

def integrate_multiomics_network(evidence_records: list[dict], multiomics_result: dict,
                                 node_aliases: dict[str,str] | None=None) -> dict:
    if not evidence_records:
        raise ValueError("Load molecular evidence records first.")
    if not multiomics_result or not isinstance(multiomics_result.get("features"),list):
        raise ValueError("Run multi-omics integration first.")
    aliases={_key(k):str(v).strip() for k,v in (node_aliases or {}).items()}
    omics={}
    for item in multiomics_result["features"]:
        identifier=str(item.get("integration_id","")).strip()
        if not identifier: continue
        omics[_key(identifier)]=item
    def resolve(node):
        raw=str(node or "").strip()
        mapped=aliases.get(_key(raw),raw)
        return omics.get(_key(mapped))
    nodes=defaultdict(lambda:{"node":"","layers_present":[],"n_layers":0,
                              "direction_consensus":"no_omics_match",
                              "n_features":0,"n_significant_features":0,
                              "layer_summaries":{}})
    edges=[]
    relation_counts=Counter()
    for raw in evidence_records:
        row=dict(raw)
        source=str(row.get("source","")).strip()
        target=str(row.get("target","")).strip()
        if not source or not target: continue
        source_omics=resolve(source); target_omics=resolve(target)
        for name,match in ((source,source_omics),(target,target_omics)):
            entry=nodes[_key(name)]
            entry["node"]=name
            if match:
                entry.update({
                    "layers_present":list(match.get("layers_present",[])),
                    "n_layers":int(match.get("n_layers",0)),
                    "direction_consensus":match.get("overall_direction_consensus","mixed_or_no_consensus"),
                    "n_features":int(match.get("n_features",0)),
                    "n_significant_features":int(match.get("n_significant_features",0)),
                    "layer_summaries":match.get("layer_summaries",{}),
                })
        row["source_omics_layers"]=list(source_omics.get("layers_present",[])) if source_omics else []
        row["target_omics_layers"]=list(target_omics.get("layers_present",[])) if target_omics else []
        row["source_omics_match"]=bool(source_omics)
        row["target_omics_match"]=bool(target_omics)
        row["omics_coverage"]="both_endpoints" if source_omics and target_omics else (
            "source_only" if source_omics else "target_only" if target_omics else "neither_endpoint")
        row["edge_relation_class"]="signed_regulatory" if (
            row.get("direction")=="directed" and row.get("sign") in (-1,1)) else "contextual_or_unsigned"
        edges.append(row)
        relation_counts[row.get("relation","unknown")]+=1
    node_rows=list(nodes.values())
    matched=[n for n in node_rows if n["n_layers"]]
    candidates=sorted(matched,key=lambda n:(n["n_layers"],n["n_significant_features"],n["n_features"]),reverse=True)
    coverage=Counter(e["omics_coverage"] for e in edges)
    return {
        "nodes":node_rows,"edges":edges,"candidate_multilayer_nodes":candidates,
        "n_nodes":len(node_rows),"n_omics_matched_nodes":len(matched),
        "n_edges":len(edges),"edge_coverage":dict(coverage),
        "relation_counts":dict(relation_counts),
        "interpretation":"Omics evidence is overlaid on imported molecular evidence. Edge assertions remain exactly as supplied.",
        "limitations":[
            "Exact identifier matching is used unless an explicit node-alias map is provided.",
            "A node without a match may use a different identifier namespace; it is not evidence of biological absence.",
            "Omics layers annotate nodes only and do not create, orient or sign network edges.",
            "Effect direction across assays is not a common quantitative scale.",
            "Network topology and omics overlap do not prove causal regulation."
        ]
    }

def flatten_network_overlay(result: dict) -> list[dict]:
    rows=[]
    for edge in result.get("edges",[]):
        rows.append({k:edge.get(k) for k in (
            "source","target","relation","direction","sign","confidence","evidence_type",
            "source_database","source_id","pmid","species","experimental",
            "source_omics_layers","target_omics_layers","source_omics_match",
            "target_omics_match","omics_coverage","edge_relation_class")})
    return rows
