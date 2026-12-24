import json
import pytest
from biointel import core_molecular_workbench as mw

def test_sequence_validation_translation_and_orf():
    seq="ATGAAATTTTAA"
    assert mw.translate(seq)=="MKF*"
    assert mw.find_orfs(seq,min_aa=2)[0]["protein"]=="MKF"
    with pytest.raises(ValueError): mw.clean_sequence("ATGB")

def test_reverse_complement_gc_and_primer():
    assert mw.reverse_complement("ATGC")=="GCAT"
    assert mw.gc_content("ATGC")==50
    assert mw.primer_properties("ATGC")["wallace_tm_c"]==12

def test_restriction_map_and_digest():
    seq="AAAAGAATTCTTTGAATTC"
    hits=mw.restriction_sites(seq,["EcoRI"])
    assert len(hits)==2
    result=mw.virtual_digest(seq,"EcoRI")
    assert sum(result["fragment_sizes_bp"])==len(seq)

def test_construct_validation_and_edit_frame():
    result=mw.validate_construct("ATGGCC",required_motifs=["ATG"])
    assert result["all_checks_pass"]
    edit=mw.genome_editing_outcome("ATGGCC",2,deletion_bp=1)
    assert edit["reading_frame_shift"]

def test_qpcr_delta_delta_ct():
    rows=[
      {"group":"control","target_ct":20,"reference_ct":10},
      {"group":"treated","target_ct":18,"reference_ct":10}]
    r=mw.qpcr_delta_delta_ct(rows,"ACTB","control")
    assert r["groups"][1]["fold_change_2^-ddCt"]==4

def test_gel_and_experiment_planner():
    assert mw.gel_band_table([{"lane":"1","distance_mm":10}])["band_count"]==1
    assert "positive, negative" in " ".join(mw.plan_molecular_experiment("PCR")["planning_checklist"])

def test_mechanism_path_and_manifest(tmp_path):
    r=mw.mechanism_path([{"source":"A","target":"B"},{"source":"B","target":"C"}],"A","C")
    assert r["paths"][0]["nodes"]==["A","B","C"]
    f=tmp_path/"input.txt"; f.write_text("abc", encoding="utf-8")
    manifest=mw.reproducibility_manifest({"threshold":0.5},[str(f)],{"python":"3.x"})
    assert len(manifest["input_files"][0]["sha256"])==64
