import math
from pathlib import Path
import pytest
from biointel import core_molecular_advanced as a


def test_nearest_neighbor_tm_and_dimer():
    tm=a.nearest_neighbor_tm("ATGCGTACGTAGCTAGCTAG")
    assert 30 < tm["tm_nearest_neighbor_c"] < 80
    d=a.primer_thermodynamic_interactions("ATGCGTACGTAGCTAGCTAG","CTAGCTACGTACGCAT")
    assert "forward_reverse_heterodimer" in d


def test_local_reference_specificity(tmp_path):
    f="ACGTCAGTACGATCGTACGA"; r="TTGACCGATGCTAGCTACGT"
    insert="GGG"+f+"A"*80+r.translate(str.maketrans("ACGT","TGCA"))[::-1]+"CCC"
    fa=tmp_path/"ref.fa"; fa.write_text(">chr1\n"+insert+"\n", encoding="utf-8")
    out=a.local_primer_specificity(f,r,fa)
    assert out["hit_count"]==1
    assert out["amplicon_hits"][0]["amplicon_bp"]==len(f)+80+len(r)


def test_gel_calibration_and_band_estimate():
    cal=a.calibrate_gel_ladder([10,20,30,40],[1000,500,250,125])
    est=a.estimate_gel_band_sizes([20],cal)
    assert est[0]["estimated_size_bp"]==pytest.approx(500,rel=.02)


def test_qpcr_raw_fluorescence_ct():
    cycles=list(range(1,21))
    fluorescence=[100]*10+[100+(i-9)**2*5 for i in range(11,21)]
    out=a.qpcr_fluorescence_analysis(cycles,fluorescence,baseline_cycles=8,threshold=100)
    assert out["estimated_ct"] is not None


def test_qpcr_standard_curve():
    out=a.fit_qpcr_standard_curve([10000,1000,100,10],[20,23.3,26.6,29.9])
    assert out["slope"]==pytest.approx(-3.3,abs=.1)
    assert 90<out["efficiency_percent"]<110


def test_digital_partition_qc():
    vals=[0.1]*700+[1.5]*300
    out=a.digital_pcr_partition_qc(vals,.8,.85,10)
    assert out["positive_partitions"]==300
    assert out["copies_per_ul_95ci"][0] < out["copies_per_ul"] < out["copies_per_ul_95ci"][1]


def test_rtqpcr_efficiency_corrected():
    rows=[]
    for sid,grp,t,r in [("c1","control",30,20),("c2","control",31,20),
                        ("t1","treated",28,20),("t2","treated",29,20)]:
        rows.extend([{"sample_id":sid,"group":grp,"gene":"Target","ct":t,"efficiency_percent":100},
                     {"sample_id":sid,"group":grp,"gene":"Ref","ct":r,"efficiency_percent":100}])
    out=a.rtqpcr_analysis(rows,"Ref","control",True)
    assert len(out["results"])==4
    assert out["method"].startswith("Pfaffl")



def test_qpcr_fluorescence_csv(tmp_path):
    path=tmp_path/"curve.csv"
    path.write_text("cycle,fluorescence\n"+"\n".join(f"{i},{100 if i<10 else 100+(i-9)**2*5}" for i in range(1,21)), encoding="utf-8")
    out=a.qpcr_fluorescence_from_csv(path,baseline_cycles=8,threshold=100)
    assert out["estimated_ct"] is not None
