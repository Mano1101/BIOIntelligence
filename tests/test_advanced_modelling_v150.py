import csv
from pathlib import Path
import pytest
from biointel.core_antibody_model import validate_protein_sequence, analyse_antibody, inspect_structure
from biointel.core_virtual_cell import simulate_virtual_cell, import_timecourse_csv
from biointel.core_virtual_cell_3d import render_virtual_cell_3d

def test_sequence_validation():
    assert validate_protein_sequence('ACDEFG')['length']==6

def test_sequence_invalid():
    with pytest.raises(ValueError): validate_protein_sequence('ACD*X')

def test_antibody_is_honest_about_cdrs():
    r=analyse_antibody('ACDEFGHIK','LMNPQRSTV','WYACDEFG')
    assert r['evidence_status']=='sequences_provided_no_binding_evidence'
    assert any('not CDR calls' in x for x in r['limitations'])

def test_virtual_cell_is_deterministic_and_labelled():
    r=simulate_virtual_cell(10,1,1)
    assert len(r['results'])==11
    assert r['calibration_status']=='uncalibrated_illustrative_model'

def test_virtual_cell_rejects_bad_inputs():
    with pytest.raises(ValueError): simulate_virtual_cell(-1)

def test_csv_import(tmp_path):
    p=tmp_path/'data.csv';p.write_text('time,readout,value,replicate\n0,p65,1,R1\n', encoding="utf-8")
    assert import_timecourse_csv(str(p))['row_count']==1

def test_csv_missing_columns(tmp_path):
    p=tmp_path/'bad.csv';p.write_text('time,value\n0,1\n', encoding="utf-8")
    with pytest.raises(ValueError): import_timecourse_csv(str(p))

def test_structure_inspection(tmp_path):
    p=tmp_path/'x.pdb';p.write_text('ATOM      1  CA  ALA A   1      10.000  11.000  12.000  1.00 20.00           C\n', encoding="utf-8")
    assert inspect_structure(str(p))['atom_records']==1

def test_3d_html_generated(tmp_path):
    p=tmp_path/'cell.html';render_virtual_cell_3d(str(p),'A549')
    assert 'Three.js' in p.read_text(encoding="utf-8")

def test_calibration_with_replicate_holdout():
    from biointel.core_virtual_cell import calibrate_virtual_cell
    sim=simulate_virtual_cell(8,1,1)
    rows=[]
    for rep in ['R1','R2','R3']:
        for point in sim['results'][::2]:
            for key in ['NFkB_cytoplasm','NFkB_nucleus','cytokine_mRNA']:
                rows.append({'time':point['time'],'readout':key,'value':point[key],'replicate':rep,'dose':1})
    out=calibrate_virtual_cell({'observations':rows})
    assert out['calibration_status']=='fitted_with_replicate_holdout'
    assert out['heldout_validation_replicate']=='R3'
