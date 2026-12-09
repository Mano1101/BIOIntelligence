"""Evidence-aware protein interaction network and mechanism topology analysis.

Graph metrics describe supplied network topology. They do not establish causal
signalling, biochemical direction, activation/inhibition or biological effect.
"""
from __future__ import annotations

import csv
import io
from collections import Counter
from typing import Iterable


def parse_edge_table(text: str) -> list[dict]:
    """Parse CSV/TSV edge data with source,target and optional metadata columns."""
    if not text.strip():
        raise ValueError("Edge table is empty.")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("A header row is required.")
    fields = {x.strip().lower(): x for x in reader.fieldnames if x}
    src = fields.get("source") or fields.get("protein_a") or fields.get("node_a")
    dst = fields.get("target") or fields.get("protein_b") or fields.get("node_b")
    if not src or not dst:
        raise ValueError("Required columns: source,target (or protein_a,protein_b).")
    rows = []
    for line, row in enumerate(reader, 2):
        a, b = (row.get(src) or "").strip(), (row.get(dst) or "").strip()
        if not a or not b:
            continue
        def val(key, default=""):
            col = fields.get(key)
            return (row.get(col) or default).strip() if col else default
        raw_conf = val("confidence", "1")
        try:
            conf = float(raw_conf)
        except ValueError:
            raise ValueError(f"Invalid confidence on row {line}: {raw_conf}")
        if not 0 <= conf <= 1:
            raise ValueError(f"Confidence on row {line} must be between 0 and 1.")
        direction = val("direction", "undirected").lower()
        if direction not in {"directed", "undirected"}:
            raise ValueError(f"Direction on row {line} must be directed or undirected.")
        rows.append({"source": a, "target": b, "interaction": val("interaction", "unspecified"),
                     "confidence": conf, "direction": direction,
                     "evidence": val("evidence", "not supplied")})
    if not rows:
        raise ValueError("No valid edges found.")
    return rows


def analyse_network(edges: Iterable[dict], source: str = "", target: str = "",
                   confidence_min: float = 0.0) -> dict:
    """Summarise network topology and enumerate shortest paths if requested."""
    if not 0 <= confidence_min <= 1:
        raise ValueError("Minimum confidence must be between 0 and 1.")
    rows = [dict(e) for e in edges if float(e.get("confidence", 1)) >= confidence_min]
    if not rows:
        raise ValueError("No edges remain at this confidence threshold.")
    # Keep direction semantics. For mixed networks, calculate undirected
    # topology separately from directed path reachability.
    import networkx as nx
    graph = nx.Graph()
    directed = nx.DiGraph()
    for e in rows:
        a, b = str(e["source"]), str(e["target"])
        graph.add_edge(a, b, confidence=float(e.get("confidence", 1)),
                       interaction=e.get("interaction", "unspecified"))
        if e.get("direction", "undirected") == "directed":
            directed.add_edge(a, b, confidence=float(e.get("confidence", 1)))
        else:
            directed.add_edge(a, b, confidence=float(e.get("confidence", 1)))
            directed.add_edge(b, a, confidence=float(e.get("confidence", 1)))
    degree = dict(graph.degree())
    weighted = {n: sum(graph[n][v]["confidence"] for v in graph[n]) for n in graph}
    btw = nx.betweenness_centrality(graph, normalized=True) if graph.number_of_nodes() <= 2000 else {}
    close = nx.closeness_centrality(graph) if graph.number_of_nodes() <= 2000 else {}
    hubs = sorted(graph.nodes, key=lambda n: (degree[n], weighted[n]), reverse=True)
    components = sorted((sorted(c) for c in nx.connected_components(graph)),
                        key=len, reverse=True)
    bridges = [list(e) for e in nx.bridges(graph)]
    articulation = sorted(nx.articulation_points(graph))
    paths = []
    if source or target:
        if not source or not target:
            raise ValueError("Provide both source and target proteins for path analysis.")
        if source not in directed or target not in directed:
            raise ValueError("Source or target is absent after confidence filtering.")
        try:
            for path in nx.all_shortest_paths(directed, source, target):
                paths.append(path)
                if len(paths) >= 25:
                    break
        except nx.NetworkXNoPath:
            paths = []
    return {
        "n_nodes": graph.number_of_nodes(), "n_edges": graph.number_of_edges(),
        "n_components": len(components), "components": components[:25],
        "density": float(nx.density(graph)), "hubs": [
            {"protein": n, "degree": degree[n], "weighted_degree": weighted[n],
             "betweenness": btw.get(n), "closeness": close.get(n)}
            for n in hubs[:30]],
        "bridges": bridges, "articulation_points": articulation,
        "paths": paths, "source": source, "target": target,
        "confidence_min": confidence_min,
        "edge_evidence_counts": dict(Counter(str(e.get("evidence", "not supplied")) for e in rows)),
        "limitations": [
            "Graph metrics are descriptive properties of the supplied network.",
            "A shortest path is not proof of a signalling route or molecular causality.",
            "Direction is only as reliable as the direction labels supplied by the user.",
            "Undirected edges are traversable in either direction for path exploration.",
            "Confidence values are user-supplied and may not be comparable across sources."
        ],
        "filtered_edges": rows,
    }
