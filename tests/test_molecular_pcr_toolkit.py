import math
import pytest

from biointel import core_molecular_workbench as m


def test_primer_properties_and_reverse_complement():
    assert m.reverse_complement("ATGC") == "GCAT"
    result=m.primer_properties("ATGCATGC")
    assert result["length_nt"] == 8
    assert result["gc_percent"] == 50.0


def test_primer_design_returns_expected_orientation_and_amplicon():
    import random
    rng=random.Random(42)
    template="".join(rng.choice("ACGT") for _ in range(500))
    result=m.design_primer_pairs(template, min_product=80, max_product=120,
                                 min_primer=18, max_primer=20, max_pairs=5)
    assert result["candidate_count"] > 0
    pair=result["primer_pairs"][0]
    start=pair["amplicon_start_1based"]-1
    end=pair["amplicon_end_1based"]
    assert template[start:start+len(pair["forward"])] == pair["forward"]
    assert m.reverse_complement(template[end-len(pair["reverse"]):end]) == pair["reverse"]
    assert end-start == pair["amplicon_size_bp"]


def test_primer_pair_complementarity_screen():
    result=m.sequence_complementarity("AAAAACCCCC", "GGGGGTTTTT")
    assert result["longest_contiguous_complementary_run"]["length"] == 10


def test_qpcr_ct_requires_standard_curve_and_calculates():
    result=m.qpcr_ct_from_standard_curve(1000,-3.32,40)
    assert result["predicted_ct"] == pytest.approx(30.04, abs=0.1)
    assert 90 < result["calculated_efficiency_percent"] < 110


def test_digital_pcr_poisson():
    result=m.digital_pcr_poisson(10000,5000,1.0,10)
    assert result["mean_target_copies_per_partition"] == pytest.approx(math.log(2))
    assert result["estimated_copies_per_ul_input"] == pytest.approx(math.log(2)*1000*10)


def test_pcr_mix_and_dilution():
    mix=m.pcr_reaction_mix(20,[{"name":"MgCl2","stock_concentration":10,
                                "final_concentration":1.5,"unit":"mM"}])
    assert mix["components"][0]["volume_ul"] == 3
    assert mix["water_volume_ul"] == 17
    dilution=m.calculate_dilution(100,10,50)
    assert dilution["stock_volume_ul"] == 5
    assert dilution["diluent_volume_ul"] == 45


def test_ncbi_links_and_catalogue():
    assert m.ncbi_blast_url("ATGC").startswith("https://blast.ncbi.nlm.nih.gov/Blast.cgi?")
    assert "primer-blast" in m.ncbi_primer_blast_url("ATGC","GCAT")
    catalogue=m.molecular_biology_tool_catalogue()
    assert "digital PCR (dPCR)" in catalogue["PCR_types"]
    assert "RT-qPCR" in catalogue["RNA_and_expression"]
