import hashlib, json
from pathlib import Path
import pytest
from biointel.core_digital_twin import DigitalTwin, MolecularObservation
from biointel.core_cell_communication import score_cell_communication
from biointel.core_spatial_biology import spatial_neighborhoods
from biointel.core_gene_editing import enumerate_spcas9_sites
from biointel.core_metabolic import run_fba
from biointel.core_data_packs import DataPackManager
from biointel.core_advanced_suite import orchestrate_query

def test_digital_twin_keeps_measured_and_hypothesis_separate():
    twin=DigitalTwin("RAW 264.7","Mus musculus","LPS")
    twin.add_observation(MolecularObservation("IL6","gene_expression",2.3,"fold_change","qPCR",replicate_id="bio1"))
    twin.add_scenario("siRNA IL6","siRNA","IL6","decrease")
    snap=twin.snapshot()
    assert snap["quality_summary"]["measured_count"] == 1
    assert snap["scenarios"][0]["evidence_class"] == "user_hypothesis"
    assert snap["status"] == "data_composed_model_not_validated"

def test_digital_twin_rejects_nan():
    t=DigitalTwin("cell")
    with pytest.raises(ValueError): t.add_observation({"entity_id":"x","entity_type":"gene","value":float('nan'),"unit":"x","assay":"x"})

def test_cell_communication_expression_screen():
    r=score_cell_communication({"A":{"L":3},"B":{"R":2}},[{"ligand":"L","receptor":"R"}],"A","B")
    assert r["candidates"][0]["screening_score"] == 2
    assert "not_functional_validation" in r["status"]

def test_spatial_neighbourhood():
    r=spatial_neighborhoods([{"cell_id":"a","x":0,"y":0},{"cell_id":"b","x":3,"y":4}],5)
    assert r["cells"][0]["neighbor_count"] == 1

def test_spatial_rejects_bad_radius():
    with pytest.raises(ValueError): spatial_neighborhoods([],0)

def test_spcas9_finds_ngg_site():
    r=enumerate_spcas9_sites("A"*4+"ACGTACGTACGTACGTACGTAGG"+"A"*4)
    assert any(x["pam"] == "AGG" for x in r["candidate_sites"])

def test_fba_toy_model():
    r=run_fba({"A":{"R1":-1,"R2":1}}, {"R1":[0,10],"R2":[0,10]}, {"R2":1})
    assert r["status"] == "optimal" and r["objective_value"] == pytest.approx(10)

def test_data_pack_budget_and_checksum(tmp_path):
    source=tmp_path/"source.bin"; source.write_bytes(b"biointel-test")
    pack={"id":"tiny-pack","version":"1","url":source.as_uri(),"size_bytes":source.stat().st_size,"sha256":hashlib.sha256(source.read_bytes()).hexdigest(),"license":"CC0"}
    mgr=DataPackManager(tmp_path/"cache",0.001)
    result=mgr.install(pack)
    assert result["status"] == "downloaded_and_verified"
    assert Path(result["path"]).read_bytes() == source.read_bytes()

def test_data_pack_rejects_checksum(tmp_path):
    source=tmp_path/"s"; source.write_bytes(b"x")
    pack={"id":"bad","version":"1","url":source.as_uri(),"size_bytes":1,"sha256":"0"*64,"license":"unknown"}
    with pytest.raises(ValueError): DataPackManager(tmp_path/"cache",0.001).install(pack)

def test_orchestrator_routes_new_domains():
    r=orchestrate_query("digital twin cell and CRISPR guide design with spatial transcriptomics")
    engines={x["engine"] for x in r["recommended_engines"]}
    assert {"digital_twin","gene_editing","spatial"}.issubset(engines)
