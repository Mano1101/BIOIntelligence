import json
from biointel.core_cell_intelligence import (
    build_stimulation_graph, render_network_svg, CellKnowledgeStore
)

def test_offline_graph_and_context_labels():
    g=build_stimulation_graph("RAW 264.7","LPS",["TLR4","MYD88","RELA"],organism=10090,fetch_online=False)
    assert g["context"]["cell_line"]=="RAW 264.7"
    assert g["summary"]["node_count"]==5
    assert all(e["causal"] is False for e in g["edges"])
    assert "not a cell-specific" in g["interpretation"]

def test_local_network_roundtrip_and_svg(tmp_path):
    g=build_stimulation_graph("A549","TNF-alpha",["TNFRSF1A","TRAF2"],fetch_online=False)
    store=CellKnowledgeStore(tmp_path/"knowledge.sqlite")
    nid=store.save_network(g)
    assert store.load_network(nid)["context"]["stimulus"]=="TNF-alpha"
    assert store.list_networks()[0]["network_id"]==nid
    out=render_network_svg(g,tmp_path/"network.svg")
    assert "<svg" in open(out,encoding="utf-8").read()

def test_requires_seed_gene():
    try:
        build_stimulation_graph("HeLa","EGF",[],fetch_online=False)
    except ValueError as e:
        assert "at least one" in str(e)
    else:
        assert False
