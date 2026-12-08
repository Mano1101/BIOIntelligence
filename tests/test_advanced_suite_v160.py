import json
import pytest
from biointel.core_advanced_suite import (LocalKnowledgeGraph, orchestrate_query,
    build_experiment_blueprint, check_md_readiness)

def test_orchestrator_routes_multiple_domains():
    r=orchestrate_query('antibody docking with cancer cell stimulation')
    keys={x['engine'] for x in r['recommended_engines']}
    assert {'antibody','structure','cell'} <= keys

def test_orchestrator_empty_rejected():
    with pytest.raises(ValueError): orchestrate_query('  ')

def test_graph_add_and_neighborhood(tmp_path):
    g=LocalKnowledgeGraph(tmp_path/'kg.sqlite')
    g.add_entity('TLR4','protein','Toll-like receptor 4','10090','RAW264.7')
    g.add_entity('MYD88','protein','MYD88','10090','RAW264.7')
    g.add_edge('TLR4','MYD88','signalling association','curated','testdb','A1',confidence=.8)
    r=g.neighborhood('TLR4')
    assert len(r['entities'])==2 and len(r['edges'])==1
    assert r['edges'][0]['evidence_class']=='curated'

def test_graph_rejects_unknown_edge_entity(tmp_path):
    g=LocalKnowledgeGraph(tmp_path/'kg.sqlite'); g.add_entity('A','gene','A')
    with pytest.raises(ValueError): g.add_edge('A','B','x','curated')

def test_graph_rejects_bad_evidence(tmp_path):
    g=LocalKnowledgeGraph(tmp_path/'kg.sqlite'); g.add_entity('A','gene','A'); g.add_entity('B','gene','B')
    with pytest.raises(ValueError): g.add_edge('A','B','x','maybe')

def test_graph_rejects_confidence(tmp_path):
    g=LocalKnowledgeGraph(tmp_path/'kg.sqlite'); g.add_entity('A','gene','A'); g.add_entity('B','gene','B')
    with pytest.raises(ValueError): g.add_edge('A','B','x','curated',confidence=2)

def test_experiment_blueprint():
    r=build_experiment_blueprint('RAW 264.7','LPS','100 ng/mL','6 h',['IL6','TNF'],replicates=4,timepoints=['0','1','6'])
    assert r['biological_replicates_planned']==4 and r['status']=='design_template_not_experimental_protocol'

def test_experiment_requires_replicates():
    with pytest.raises(ValueError): build_experiment_blueprint('A','B','x','y',['z'],replicates=1)

def test_experiment_requires_readout():
    with pytest.raises(ValueError): build_experiment_blueprint('A','B','x','y',[])

def test_md_check_reports_tool_state():
    r=check_md_readiness('openmm')
    assert r['engine']=='OpenMM' and 'available' in r
