import json
from pathlib import Path
from biointel.core_advanced_suite import orchestrate_query, LocalKnowledgeGraph, build_experiment_blueprint
from biointel.core_universal_intelligence import search_workspace
from biointel.core_antibody_model import analyse_antibody
from biointel.core_virtual_cell import simulate_virtual_cell
from biointel.core_virtual_cell_3d import render_virtual_cell_3d


def test_multi_engine_orchestration_routes_domains():
    r=orchestrate_query('antibody docking with RAW 264.7 cell stimulation and microscopy')
    engines={x['engine'] for x in r['recommended_engines']}
    assert {'antibody','structure','cell','imaging'} <= engines


def test_universal_search_recognises_cell_and_technique():
    r=search_workspace('RAW 264.7 + Golgi-Cox')
    kinds={x['type'] for x in r['entities']}
    assert 'cell_line' in kinds and 'technique' in kinds


def test_local_graph_keeps_provenance(tmp_path):
    g=LocalKnowledgeGraph(tmp_path/'kg.sqlite')
    g.add_entity('GENE:A','gene','A')
    g.add_entity('PROTEIN:B','protein','B')
    g.add_edge('GENE:A','PROTEIN:B','encodes','curated',source_name='test-source',reference='REF:1')
    n=g.neighborhood('GENE:A')
    assert n['edges'][0]['evidence_class']=='curated'
    assert n['edges'][0]['reference']=='REF:1'


def test_experiment_blueprint_marks_as_template():
    r=build_experiment_blueprint('RAW 264.7','LPS','pilot-derived','4 h',['IL6'],replicates=3)
    assert r['status']=='design_template_not_experimental_protocol'


def test_antibody_validation_does_not_claim_binding():
    r=analyse_antibody('EVQLVESGGGLVQPGGSLRLSCAASGFTFSSYAMSWVRQAPGKGLEWV')
    assert r['evidence_status']=='sequence_only'
    assert any('cannot establish' in x for x in r['limitations'])


def test_virtual_cell_output_is_explicitly_uncalibrated():
    r=simulate_virtual_cell(duration=10,dt=1,stimulus=1)
    assert r['calibration_status']=='uncalibrated_illustrative_model'
    assert len(r['results'])==11


def test_3d_cell_scene_is_generated(tmp_path):
    p=render_virtual_cell_3d(str(tmp_path/'cell.html'),'RAW 264.7')
    assert Path(p).is_file()
    assert 'RAW 264.7' in Path(p).read_text(encoding="utf-8")
