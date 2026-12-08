import pytest
from biointel.core_network_mechanism import parse_edge_table, analyse_network


def test_parse_csv_with_metadata():
    rows = parse_edge_table("source,target,confidence,direction,evidence\nA,B,0.8,directed,experiment\nB,C,0.7,undirected,database\n")
    assert len(rows) == 2
    assert rows[0]["confidence"] == 0.8
    assert rows[0]["direction"] == "directed"


def test_parse_rejects_missing_required_columns():
    with pytest.raises(ValueError, match="Required columns"):
        parse_edge_table("gene,partner\nA,B\n")


def test_parse_rejects_confidence_out_of_range():
    with pytest.raises(ValueError, match="between 0 and 1"):
        parse_edge_table("source,target,confidence\nA,B,1.5\n")


def test_topology_metrics_and_directed_shortest_path():
    edges = parse_edge_table("source,target,confidence,direction\nA,B,0.9,directed\nB,C,0.8,directed\nA,C,0.2,directed\n")
    result = analyse_network(edges, "A", "C", 0.5)
    assert result["n_nodes"] == 3
    assert result["n_edges"] == 2
    assert result["paths"] == [["A", "B", "C"]]
    assert result["hubs"][0]["degree"] == 2


def test_undirected_edges_can_be_traversed_both_directions():
    edges = parse_edge_table("source,target,direction\nA,B,undirected\n")
    result = analyse_network(edges, "B", "A")
    assert result["paths"] == [["B", "A"]]


def test_source_and_target_must_be_supplied_together():
    edges = parse_edge_table("source,target\nA,B\n")
    with pytest.raises(ValueError, match="both source and target"):
        analyse_network(edges, "A", "")
