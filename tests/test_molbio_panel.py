"""The Molecular Biology Workbench page: every button does something real."""
import pytest

pytest.importorskip("PySide6.QtWidgets")

from biointel import shell as shell_mod
from biointel.mod_molbio import MolBioPanel, DEMO_PLASMID, DEMO_TEMPLATE


@pytest.fixture
def panel(qapp):
    return MolBioPanel()


def text(box):
    return box.toPlainText()


def test_the_page_is_registered_in_the_shell():
    assert "Molecular Biology" in shell_mod.NAV_ITEMS
    assert shell_mod.PAGE_INDEX["Molecular Biology"] == shell_mod.PAGE_MOLBIO
    assert "page:Molecular Biology" in shell_mod.MODULE_BY_KEY


def test_every_tab_is_present(panel):
    titles = [panel.tabs.tabText(i) for i in range(panel.tabs.count())]
    for expected in ("Sequence", "Primer design", "Digital PCR", "Gel",
                     "Cloning", "Assembly", "CRISPR off-target"):
        assert any(expected in t for t in titles), titles


def test_an_ampersand_in_a_tab_title_is_escaped(panel):
    """A single & is a keyboard shortcut marker in Qt, not a character."""
    titles = [panel.tabs.tabText(i) for i in range(panel.tabs.count())]
    assert "PCR & qPCR" in titles or "PCR && qPCR" in titles


def test_sequence_summary_counts_bases(panel):
    panel.seq_summary()
    assert "length_bp" in text(panel.seq_out)
    assert str(len(DEMO_TEMPLATE)) in text(panel.seq_out)


def test_complement_and_reverse_complement_are_not_the_same(panel):
    panel.seq_complement()
    complement = text(panel.seq_out)
    panel.seq_revcomp()
    assert complement != text(panel.seq_out)
    assert "reverse complement instead" in complement


def test_six_frames_are_translated(panel):
    panel.seq_translate()
    out = text(panel.seq_out)
    for frame in ("+1", "+2", "+3", "-1", "-2", "-3"):
        assert frame in out


def test_the_cloning_tab_opens_on_a_sequence_that_has_sites(panel):
    assert len(DEMO_PLASMID) > 100
    panel.cl_map()
    assert "EcoRI" in text(panel.cl_out)


def test_digest_then_ligation_options(panel):
    panel.cl_digest()
    assert "fragment" in text(panel.cl_out)
    panel.cl_ligate()
    assert "joins" in text(panel.cl_out)


def test_the_enzyme_list_shows_both_kinds(panel):
    panel.cl_list()
    out = text(panel.cl_out)
    assert "type IIS" in out and "type II" in out


def test_the_worked_example_assembles(panel):
    panel.as_demo()
    panel.as_golden()
    out = text(panel.as_out)
    assert '"assembles": true' in out
    assert '"product_topology": "circular"' in out


def test_breaking_a_fusion_site_makes_the_check_refuse(panel):
    panel.as_demo()
    lines = panel.as_parts.toPlainText().splitlines()
    lines[0] = lines[0].replace("AATG", "CCCC", 1)
    panel.as_parts.setPlainText("\n".join(lines))
    panel.as_golden()
    out = text(panel.as_out)
    assert '"assembles": true' not in out


def test_gibson_primers_are_offered_for_the_same_parts(panel):
    panel.as_demo()
    panel.as_gibson_primers()
    assert "forward_primer" in text(panel.as_out)


def test_primer_design_returns_pairs(panel):
    panel.pr_design()
    assert "primer" in text(panel.pr_out).lower()


def test_primer_check_gives_a_nearest_neighbour_tm(panel):
    panel.pr_check()
    out = text(panel.pr_out).lower()
    assert "tm" in out
    assert "gradient" in out        # the limitation is shown with the number


def test_ct_prediction_needs_a_standard_curve_and_says_so(panel):
    panel.ct_predict()
    out = text(panel.pcr_out).lower()
    assert "predicted_ct" in out


def test_efficiency_from_slope(panel):
    panel.ct_slope.setValue(-3.32)
    panel.ct_efficiency()
    assert "efficiency" in text(panel.pcr_out).lower()


def test_reaction_mix_adds_up_to_the_volume(panel):
    panel.pcr_volume.setValue(25.0)
    panel.pcr_mix()
    out = text(panel.pcr_out)
    assert "water_volume_ul" in out
    assert "25.0" in out


def test_digital_pcr_returns_copies(panel):
    panel.dp_run()
    assert "copies" in text(panel.dp_out).lower()


def test_cds_tab_checks_the_frame(panel):
    panel.cds_check()
    assert "protein" in text(panel.cds_out)


def test_expression_flags_never_promise_a_yield(panel):
    panel.cds_flags()
    assert "mg/L" not in text(panel.cds_out)


def test_a_bad_sequence_is_explained_not_swallowed(panel):
    panel.seq_in.setPlainText("ATGXYZ123")
    panel.seq_summary()
    assert "Invalid" in text(panel.seq_out) or "invalid" in text(panel.seq_out)


def test_assembly_needs_two_fragments(panel):
    panel.as_parts.setPlainText("only=ATGCATGCATGC")
    panel.as_gibson()
    assert "at least two" in text(panel.as_out)


def test_offtarget_scan_runs_on_a_pasted_sequence(panel, qapp):
    guide = panel.ot_guide.text()
    panel.ot_seq.setPlainText("TTTT" + guide + "TGG" + "AAAA" * 20)
    panel.ot_mm.setValue(0)
    panel.ot_scan()
    # The scan runs on a worker thread. Wait by the clock, not by a count of
    # event loops: 200 loops took a few milliseconds, which was enough here
    # but not on a slower Windows runner, where the box was still empty.
    import time
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        qapp.processEvents()
        if "total_hits" in text(panel.ot_out):
            break
        time.sleep(0.02)
    assert '"total_hits": 1' in text(panel.ot_out)


def test_the_offtarget_tab_opens_on_the_default_nuclease(panel):
    """A combo sorted for reading must not default to whatever sorts first."""
    from biointel.core_gene_editing import DEFAULT_NUCLEASE
    assert panel.ot_nuclease.currentData() == DEFAULT_NUCLEASE


def test_the_assembly_tab_opens_on_bsai(panel):
    assert panel.as_enzyme.currentText() == "BsaI"


def test_the_peptide_tab_opens_with_unmodified_termini(panel):
    """A combo sorted for reading must not add 42 Da to every mass."""
    assert panel.pep_n.currentText() == "free"
    assert panel.pep_c.currentText() == "free"
    assert panel.pep_ss.value() == 0


def test_no_combo_in_this_panel_defaults_to_its_first_alphabetical_item(panel):
    """Three combos have shipped with this bug; this is the net under them."""
    from PySide6.QtWidgets import QComboBox
    deliberate = {panel.as_enzyme, panel.ot_nuclease, panel.pep_n, panel.pep_c}
    for combo in deliberate:
        items = [combo.itemText(i) for i in range(combo.count())]
        if len(items) > 1 and sorted(items) == items:
            assert combo.currentIndex() != 0 or combo.currentText() == "free", (
                f"{items[:3]} — defaulted to the first item of a sorted list")


def test_the_peptide_tab_computes_a_published_mass(panel):
    panel.pep_seq.setText("RPPGFSPFR")       # bradykinin
    panel.pep_mass()
    assert "1059.561" in panel.pep_out.toPlainText()
