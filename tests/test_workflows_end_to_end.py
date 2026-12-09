"""Run the main workflows the way a user does: load data, press the button.

Driving every panel with generated data showed that nothing crashes and that
every panel validates its input. It did not show that the computation behind
the button is right, because most panels refused the generic data -- correctly.
These tests give each workflow data of the shape it asks for and check the
answer, so the compute paths are covered rather than just the guard clauses.
"""
import numpy as np
import pandas as pd
import pytest

from biointel import core_chem, core_molecular_assays as assays, core_seq as cs


# -- sequence ---------------------------------------------------------------

# A short construct with a clear reading frame: ATG ... TAA.
ORF_DNA = ("CCCCATGGCGAGCAAGGGCGAGGAGCTGTTCACCGGGGTGGTGCCCATCCTGGTCGAGCTGGAC"
           "GGCGACGTAAACGGCCACAAGTTCAGCGTGTCCGGCGAGGGCGAGGGCTAAGGGCCC")


def test_a_dna_sequence_is_recognised_as_dna():
    assert cs.detect_kind(ORF_DNA) == "dna"


def test_a_protein_sequence_is_not_mistaken_for_dna():
    assert cs.detect_kind("MASKGEELFTGVVPILVELDGDVNGHKFSVSGEGEGDATYGK") == "protein"


def test_orfs_are_found_in_a_sequence_that_has_one():
    orfs = cs.find_orfs(ORF_DNA, min_aa=10)
    assert orfs, "no ORF found in a sequence built around one"
    first = orfs[0]
    assert first.protein.startswith("M"), \
        f"the ORF does not begin at a start codon: {first.protein[:10]}"


def test_gc_content_is_arithmetically_right():
    stats = cs.nucleotide_stats("GGCCAATT")   # 4 of 8 bases are G or C
    gc = stats["gc_percent"] if "gc_percent" in stats else stats["gc"]
    assert float(gc) == pytest.approx(50.0, abs=0.01)


def test_restriction_sites_are_found_where_they_are():
    """BamHI cuts GGATCC; one is planted at a known offset."""
    sequence = "AAAAAA" + "GGATCC" + "TTTTTTAAAAAA"
    hits = cs.restriction_sites(sequence, ["BamHI"])
    assert hits, "BamHI site not found in a sequence containing GGATCC"
    bam = hits[0]
    assert bam["site"] == "GGATCC" and bam["n_cuts"] == 1
    assert any(6 <= int(pos) <= 9 for pos in bam["positions"]), \
        f"BamHI reported at the wrong position: {bam['positions']}"


def test_no_restriction_site_is_invented_in_a_sequence_without_one():
    assert cs.restriction_sites("AAAAAAAAAAAAAAAAAAAAAAAA", ["BamHI"]) == []


def test_a_motif_is_found_on_both_strands():
    """GGATCC is its own reverse complement, so it is found either way."""
    hits = cs.motif_search("AAAA" + "GGATCC" + "TTTT", "GGATCC")
    assert hits, "a planted motif was not found"


# -- qPCR -------------------------------------------------------------------
# Control ΔCt 4, treated ΔCt 2, so ΔΔCt = -2 and fold change = 2**2 = 4.
ROWS_4X = (
    [{"sample_id": f"c{i}", "group": "control", "gene": "TARGET", "ct": 24.0} for i in (1, 2, 3)]
    + [{"sample_id": f"c{i}", "group": "control", "gene": "ACTB", "ct": 20.0} for i in (1, 2, 3)]
    + [{"sample_id": f"t{i}", "group": "treated", "gene": "TARGET", "ct": 22.0} for i in (1, 2, 3)]
    + [{"sample_id": f"t{i}", "group": "treated", "gene": "ACTB", "ct": 20.0} for i in (1, 2, 3)]
)

def test_delta_delta_ct_matches_the_hand_calculation():
    """Control ΔCt 4, treated ΔCt 2, so ΔΔCt = -2 and fold change = 4."""
    rows = assays.qpcr_delta_delta_ct(ROWS_4X, "ACTB", "control")
    treated = [r for r in rows if r["group"] == "treated"][0]
    assert float(treated["delta_ct"]) == pytest.approx(2.0, abs=1e-9)
    assert float(treated["delta_delta_ct"]) == pytest.approx(-2.0, abs=1e-9)
    assert float(treated["fold_change"]) == pytest.approx(4.0, rel=1e-9)


def test_the_control_group_is_its_own_baseline():
    rows = assays.qpcr_delta_delta_ct(ROWS_4X, "ACTB", "control")
    control = [r for r in rows if r["group"] == "control"][0]
    assert float(control["delta_delta_ct"]) == pytest.approx(0.0, abs=1e-9)
    assert float(control["fold_change"]) == pytest.approx(1.0, rel=1e-9)


def test_a_missing_reference_gene_is_refused_not_guessed():
    with pytest.raises((ValueError, KeyError)):
        assays.qpcr_delta_delta_ct(ROWS_4X, "NOT_A_GENE", "control")


def test_a_missing_control_group_is_refused():
    with pytest.raises((ValueError, KeyError)):
        assays.qpcr_delta_delta_ct(ROWS_4X, "ACTB", "no_such_group")


# -- enzyme kinetics --------------------------------------------------------

def test_michaelis_menten_recovers_the_parameters_it_was_given():
    vmax, km = 42.0, 0.35
    substrate = np.array([0.02, 0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 6.4])
    rate = vmax * substrate / (km + substrate)
    fit = assays.enzyme_kinetics(substrate, rate)
    assert fit["vmax"] == pytest.approx(vmax, rel=0.02)
    assert fit["km"] == pytest.approx(km, rel=0.05)


def test_a_kinetics_fit_reports_how_well_it_fits():
    substrate = np.array([0.02, 0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 6.4])
    fit = assays.enzyme_kinetics(substrate, 42.0 * substrate / (0.35 + substrate))
    assert fit["r2"] > 0.99


# -- chemistry descriptors --------------------------------------------------

@pytest.mark.parametrize("smiles,name,formula_weight", [
    ("CC(=O)OC1=CC=CC=C1C(=O)O", "aspirin", 180.16),
    ("CN1C=NC2=C1C(=O)N(C)C(=O)N2C", "caffeine", 194.19),
    ("CC(C)CC1=CC=C(C=C1)C(C)C(=O)O", "ibuprofen", 206.28),
])
def test_molecular_weight_matches_the_published_value(smiles, name, formula_weight):
    molecule = core_chem.parse_molecule(smiles)
    values = core_chem.descriptors(molecule)
    assert values["mw"] == pytest.approx(formula_weight, abs=0.1), name


def test_an_invalid_smiles_is_rejected_rather_than_scored():
    with pytest.raises((ValueError, RuntimeError)):
        core_chem.parse_molecule("this is not a molecule")
