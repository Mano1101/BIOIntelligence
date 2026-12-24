"""Candidate molecular mechanism reconstruction from reviewed evidence records.

Only explicit signed directed regulatory assertions are used to construct
mechanistic paths. Unsigned interactions remain contextual and are not treated
as activation/inhibition edges.
"""
from __future__ import annotations
from collections import Counter, defaultdict
import re

SIGNED = {
    "activation": 1, "transcriptional_activation": 1,
    "inhibition": -1, "transcriptional_repression": -1,
}
UNSIGNED_CONTEXT = {
    "physical_interaction", "phosphorylation", "dephosphorylation",
    "reaction_participation", "functional_association", "unknown"
}

def _normal(value):
    return re.sub(r"[^a-z0-9_]+", "_", str(value or "").strip().lower()).strip("_")

def _confidence(record):
    value = record.get("confidence")
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None

def reconstruct_mechanism(records: list[dict], source: str = "", target: str = "",
                           min_confidence: float = 0.0,
                           allowed_support_bands: list[str] | None = None,
                           max_paths: int = 25) -> dict:
    """Build candidate signed paths from evidence records, preserving evidence.

    A path's net sign is the product of edge signs. This is a qualitative
    sign-propagation heuristic, not a dynamic or kinetic simulation.
    """
    if not records:
        raise ValueError("No reviewed evidence records supplied.")
    if not 0 <= float(min_confidence) <= 1:
        raise ValueError("Minimum confidence must be between 0 and 1.")
    if not 1 <= int(max_paths) <= 100:
        raise ValueError("Maximum paths must be between 1 and 100.")
    allowed = set(allowed_support_bands or [])
    directed = []
    contextual = []
    rejected = []
    for index, raw in enumerate(records):
        row = dict(raw)
        relation = _normal(row.get("relation"))
        sign = SIGNED.get(relation)
        direction = _normal(row.get("direction") or "undirected")
        confidence = _confidence(row)
        if confidence is not None and confidence < min_confidence:
            rejected.append({"index": index, "reason": "below_confidence_threshold"})
            continue
        band = row.get("support_band") or ""
        if allowed and band and band not in allowed:
            rejected.append({"index": index, "reason": "support_band_not_selected"})
            continue
        if sign is None or direction != "directed":
            contextual.append(row)
            continue
        a = str(row.get("source") or "").strip()
        b = str(row.get("target") or "").strip()
        if not a or not b:
            rejected.append({"index": index, "reason": "missing_endpoint"})
            continue
        row.update({"sign": sign, "source": a, "target": b,
                    "confidence": confidence, "relation": relation})
        directed.append(row)

    import networkx as nx
    graph = nx.DiGraph()
    # Multi-evidence is retained per directed pair in edge list. The graph
    # topology is used only for path discovery; records are not collapsed.
    pair_records = defaultdict(list)
    for row in contextual:
        a = str(row.get("source") or "").strip()
        b = str(row.get("target") or "").strip()
        if a: graph.add_node(a)
        if b: graph.add_node(b)
    for row in directed:
        key = (row["source"], row["target"])
        pair_records[key].append(row)
        graph.add_edge(*key)

    paths = []
    if source or target:
        if not source or not target:
            raise ValueError("Provide both start and end molecules.")
        if source not in graph or target not in graph:
            raise ValueError("Start or end molecule is absent from signed directed evidence.")
        try:
            for nodes in nx.all_simple_paths(graph, source, target, cutoff=8):
                if len(paths) >= int(max_paths):
                    break
                edge_options = [pair_records[(nodes[i], nodes[i+1])]
                                for i in range(len(nodes)-1)]
                # Enumerate combinations of parallel evidence records, capped.
                combos = [[]]
                for options in edge_options:
                    combos = [prior + [item] for prior in combos for item in options][:100]
                for combo in combos:
                    sign = 1
                    for edge in combo:
                        sign *= edge["sign"]
                    paths.append({
                        "nodes": nodes,
                        "edges": combo,
                        "edge_count": len(combo),
                        "net_sign": sign,
                        "net_effect": "positive propagation" if sign == 1 else "negative propagation",
                        "pmids": sorted({str(e.get("pmid")) for e in combo if e.get("pmid")}),
                        "databases": sorted({str(e.get("source_database")) for e in combo if e.get("source_database")}),
                    })
                    if len(paths) >= int(max_paths):
                        break
                if len(paths) >= int(max_paths):
                    break
        except nx.NetworkXNoPath:
            paths = []

    components = sorted((sorted(c) for c in nx.weakly_connected_components(graph)),
                        key=len, reverse=True) if graph.number_of_nodes() else []
    cycles = []
    if graph.number_of_nodes() <= 500:
        try:
            cycles = [list(c) for c in list(nx.simple_cycles(graph))[:50]]
        except Exception:
            cycles = []
    relation_counts = Counter(x["relation"] for x in directed)
    return {
        "nodes": sorted(graph.nodes()), "directed_regulatory_edges": directed,
        "contextual_unsigned_records": contextual, "rejected_records": rejected,
        "n_nodes": graph.number_of_nodes(), "n_regulatory_records": len(directed),
        "n_contextual_records": len(contextual), "n_components": len(components),
        "components": components[:50], "cycles": cycles, "paths": paths,
        "source": source, "target": target, "relation_counts": dict(relation_counts),
        "min_confidence": float(min_confidence),
        "limitations": [
            "Only explicit signed directed activation/inhibition assertions define candidate paths.",
            "Physical interactions, phosphorylation labels and functional associations are contextual only unless separately curated as signed regulation.",
            "Net path sign is qualitative sign multiplication, not a quantitative prediction.",
            "Path topology does not establish that all edges operate in the same cell, tissue, species or time point.",
            "No kinetic rates, concentrations, delays, feedback strengths or causal proof are inferred.",
            "Multiple evidence records for an edge are retained and may represent heterogeneous contexts."
        ]
    }

def to_mermaid(result: dict, max_edges: int = 80) -> str:
    """Create a Mermaid flowchart source for the reconstructed signed network."""
    if not result.get("directed_regulatory_edges"):
        return "flowchart LR\n  Empty[No signed directed regulatory edges]"
    edges = result["directed_regulatory_edges"][:max_edges]
    names = sorted({e["source"] for e in edges} | {e["target"] for e in edges})
    ids = {name: f"N{i}" for i, name in enumerate(names, 1)}
    lines = ["flowchart LR"]
    for name in names:
        safe = name.replace('"', "'")
        lines.append(f'  {ids[name]}["{safe}"]')
    for edge in edges:
        arrow = "-->|activates|" if edge["sign"] == 1 else "-.->|inhibits|"
        lines.append(f'  {ids[edge["source"]]} {arrow} {ids[edge["target"]]}')
    return "\n".join(lines)

def export_path_rows(result: dict) -> list[dict]:
    """Flatten candidate mechanism paths for CSV export."""
    rows=[]
    for index, path in enumerate(result.get("paths", []), 1):
        rows.append({
            "path_id": index, "nodes": " -> ".join(path["nodes"]),
            "edge_count": path["edge_count"], "net_sign": path["net_sign"],
            "net_effect": path["net_effect"],
            "pmids": ";".join(path["pmids"]),
            "databases": ";".join(path["databases"]),
        })
    return rows
