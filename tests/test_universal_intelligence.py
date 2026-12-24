import json
from biointel.core_universal_intelligence import classify_query, search_workspace
from biointel.core_technique_intelligence import search_techniques, technique_catalog
from biointel.core_research_workspace import ResearchWorkspace, render_interactive_html, export_graphml

def test_cell_query_routes():
    x=classify_query('RAW 264.7 + LPS')
    assert 'cell_line' in [e['type'] for e in x['entities']]
    assert 'Cell stimulation workspace' in x['suggested_workspaces']

def test_technique_search():
    x=search_techniques('Golgi-Cox')
    assert x and x[0]['name']=='Golgi-Cox staining'
    assert x[0]['validated_protocol'] is False

def test_sequence_routing():
    assert classify_query('ACDEFGHIKLMNPQRSTVWY')['entities'][0]['type']=='protein_sequence'

def test_workspace_roundtrip(tmp_path):
    db=ResearchWorkspace(tmp_path/'x.sqlite'); r=db.save('demo','network',{'nodes':{},'edges':[]})
    assert db.load(r['id'])['verified'] is True

def test_graph_exports(tmp_path):
    g={'nodes':{'a':{'id':'a','label':'A'},'b':{'id':'b','label':'B'}},'edges':[{'source':'a','target':'b','kind':'association'}]}
    h=render_interactive_html(g,tmp_path/'x.html'); gm=export_graphml(g,tmp_path/'x.graphml')
    assert 'pointermove' in open(h).read() and '<edge' in open(gm).read()
