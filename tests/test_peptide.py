"""Peptide chemistry: mass arithmetic checked against published peptides."""
import pytest

from biointel import core_peptide as pep


# ------------------------------------------------------------------ masses
def test_bradykinin_matches_its_published_monoisotopic_mass():
    """RPPGFSPFR, free termini: 1059.5614 Da."""
    result = pep.masses("RPPGFSPFR")
    assert abs(result["monoisotopic_mass_da"] - 1059.5614) < 0.002


def test_oxytocin_matches_once_the_disulphide_is_counted():
    """CYIQNCPLG, C-terminal amide, one disulphide: 1006.4367 Da."""
    result = pep.masses("CYIQNCPLG", c_term="amide", disulphides=1)
    assert abs(result["monoisotopic_mass_da"] - 1006.4367) < 0.002


def test_the_disulphide_is_what_makes_the_difference():
    reduced = pep.masses("CYIQNCPLG", c_term="amide")["monoisotopic_mass_da"]
    oxidised = pep.masses("CYIQNCPLG", c_term="amide",
                          disulphides=1)["monoisotopic_mass_da"]
    assert abs((reduced - oxidised) - 2.01565) < 0.001


def test_acetylation_adds_forty_two():
    plain = pep.masses("AAAA")["monoisotopic_mass_da"]
    capped = pep.masses("AAAA", n_term="acetyl")["monoisotopic_mass_da"]
    assert abs((capped - plain) - 42.010565) < 0.001


def test_amidation_subtracts_the_difference_between_oh_and_nh2():
    plain = pep.masses("AAAA")["monoisotopic_mass_da"]
    amide = pep.masses("AAAA", c_term="amide")["monoisotopic_mass_da"]
    assert abs((plain - amide) - 0.984016) < 0.001


def test_average_and_monoisotopic_are_both_given_and_differ():
    result = pep.masses("ACDEFGHIKLMNPQRSTVWY")
    assert result["average_mass_da"] > result["monoisotopic_mass_da"]
    assert "high-resolution" in result["which_to_use"]


def test_charge_states_are_offered_for_a_basic_peptide():
    result = pep.masses("RKRKRK")
    assert len(result["expected_ions"]) >= 3
    singly = result["expected_ions"][0]
    assert abs(singly["m_over_z"]
               - (result["monoisotopic_mass_da"] + 1.007276)) < 0.01


def test_more_disulphides_than_cysteines_is_refused():
    with pytest.raises(ValueError) as err:
        pep.masses("CAAC", disulphides=2)
    assert "cysteines" in str(err.value)


def test_a_non_standard_residue_is_refused_not_guessed():
    with pytest.raises(ValueError) as err:
        pep.masses("ACDXFG")
    assert "X" in str(err.value)


def test_an_n_terminal_modification_cannot_go_on_the_c_terminus():
    with pytest.raises(ValueError):
        pep.masses("AAAA", c_term="acetyl")


def test_the_result_says_a_matching_mass_is_not_a_matching_sequence():
    joined = " ".join(pep.masses("AAAA")["limitations"])
    assert "same composition weigh" in joined


# -------------------------------------------------------------- synthesis
def test_an_aspartimide_pair_is_found_and_the_fix_named():
    report = pep.synthesis_report("AAADGAAA")
    issue = [p for p in report["problems"] if p["issue"] == "aspartimide"][0]
    assert "Dmb" in issue["what_to_do"] or "Hmb" in issue["what_to_do"]


def test_a_beta_sheet_run_is_called_a_difficult_sequence():
    report = pep.synthesis_report("GGGVIYFWLQTGGG")
    issue = [p for p in report["problems"]
             if p["issue"] == "aggregation on the resin"][0]
    assert "difficult sequence" in issue["what_to_do"]


def test_four_cysteines_are_reported_as_three_possible_pairings():
    """Four cysteines pair three ways: (3-1)!! = 3."""
    report = pep.synthesis_report("CAACAACAAC")
    issue = [p for p in report["problems"] if p["issue"] == "disulphides"][0]
    assert "4 cysteines" in issue["detail"]
    assert "3 different ways" in issue["detail"]


def test_six_cysteines_pair_fifteen_ways():
    report = pep.synthesis_report("CACACACACACA")
    issue = [p for p in report["problems"] if p["issue"] == "disulphides"][0]
    assert "15 different ways" in issue["detail"]


def test_an_odd_number_of_cysteines_is_called_out():
    report = pep.synthesis_report("CAACAAC")
    issue = [p for p in report["problems"] if p["issue"] == "disulphides"][0]
    assert "odd number" in issue["detail"]


def test_a_long_peptide_shows_how_length_compounds():
    report = pep.synthesis_report("A" * 60)
    assert report["difficulty"] in ("difficult", "very difficult")
    issue = [p for p in report["problems"] if p["issue"] == "length"][0]
    assert "deletion" in issue["detail"]


def test_a_short_simple_peptide_is_routine():
    assert pep.synthesis_report("AGSAGSAG")["difficulty"] == "routine"


def test_an_n_terminal_glutamine_is_flagged_for_pyroglutamate():
    report = pep.synthesis_report("QAAAAA")
    assert any("pyroglutamate" in n for n in report["notes"])


def test_the_crude_yield_figure_is_labelled_an_illustration():
    report = pep.synthesis_report("A" * 40)
    assert any("illustration" in l for l in report["limitations"])


# -------------------------------------------------------------- stability
def test_asn_gly_is_reported_as_deamidation_with_its_mass_change():
    report = pep.stability_report("AANGAA")
    hit = [l for l in report["liabilities"] if l["liability"] == "deamidation"][0]
    assert hit["motif"] == "NG"
    assert hit["mass_change_da"] == pytest.approx(0.984, abs=0.01)


def test_isomerisation_is_flagged_as_invisible_to_a_mass_spectrum():
    report = pep.stability_report("AADGAA")
    hit = [l for l in report["liabilities"] if l["liability"] == "isomerisation"][0]
    assert hit["mass_change_da"] == 0.0
    assert "will not" in hit["detail"]


def test_methionine_and_tryptophan_oxidation_are_found():
    report = pep.stability_report("AAMAAWAA")
    motifs = {l["motif"] for l in report["liabilities"]
              if l["liability"] == "oxidation"}
    assert {"M", "W"} <= motifs


def test_protease_sites_are_listed_per_enzyme():
    report = pep.stability_report("AAKAARAAFAA")
    enzymes = {p["enzyme"] for p in report["protease_sites"]}
    assert {"trypsin", "chymotrypsin"} == enzymes


def test_capping_is_suggested_when_there_are_protease_sites():
    report = pep.stability_report("AAKAARAA")
    assert any("acetylation" in s for s in report["suggestions"])


def test_no_half_life_is_given():
    report = pep.stability_report("AANGAA")
    assert any("does not determine one" in l for l in report["limitations"])


# ------------------------------------------------------------- solubility
def test_a_basic_peptide_is_pointed_at_acid():
    result = pep.solubility_guidance("KKRRKKRR")
    assert result["net_charge_at_pH7"] > 4
    assert "acetic acid" in result["try_first"]


def test_an_acidic_peptide_is_pointed_at_base():
    result = pep.solubility_guidance("DDEEDDEE")
    assert result["net_charge_at_pH7"] < -4
    assert "ammonium" in result["try_first"]


def test_a_neutral_peptide_is_called_the_hardest_case():
    result = pep.solubility_guidance("AGSAGSAGS")
    assert "hardest case" in result["try_first"]


def test_a_hydrophobic_peptide_warns_about_plastic():
    result = pep.solubility_guidance("VLIFWVLIFW")
    assert any("plastic" in w for w in result["warnings"])


def test_cysteine_gets_a_storage_warning():
    result = pep.solubility_guidance("ACACACAC")
    assert any("oxidises" in w for w in result["warnings"])


def test_the_guidance_says_to_test_an_aliquot_first():
    result = pep.solubility_guidance("AGSAGS")
    assert any("test aliquot" in l for l in result["limitations"])


# ---------------------------------------------------------------- report
def test_the_whole_report_refuses_to_claim_activity():
    report = pep.peptide_report("CYIQNCPLG", c_term="amide", disulphides=1)
    assert set(report) >= {"mass", "solubility", "synthesis", "stability"}
    assert "Activity" in report["not_assessed"]
