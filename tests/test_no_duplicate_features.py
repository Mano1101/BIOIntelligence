"""One job, one home.

The application had the same job in two places more than once: two primer
designers that scored candidates differently, three restriction-enzyme tables
of different sizes, and qPCR analysis on two pages. Two implementations mean
two answers for the same input, and the user has no way to know which one to
believe. These tests keep them collapsed.
"""
import pytest

pytest.importorskip("PySide6.QtWidgets")

from biointel import core_cloning, core_molecular_workbench as bench, core_seq
from biointel import shell as shell_mod

TEMPLATE = ("ATGGAGGAGCCGCAGTCAGATCCTAGCGTCGAGCCCCCTCTGAGTCAGGAAACATTTTCAGAC"
            "CTATGGAAACTACTTCCTGAAAACAACGTTCTGTCCCCCTTGCCGTCCCAAGCAATGGATGAT"
            "TTGATGCTGTCCCCGGACGATATTGAACAATGGTTCACTGAAGACCCAGGTCCAGATGAAGCT")


def test_there_is_one_primer_designer_and_it_uses_nearest_neighbour_tm():
    result = bench.design_primer_pairs(TEMPLATE, min_product=80, max_product=180)
    assert result["primer_pairs"], "no candidates at all"
    first = result["primer_pairs"][0]
    assert "forward_tm_nearest_neighbour_c" in first
    assert "forward_tm_wallace_c" not in first
    assert "nearest-neighbour" in result["method"].lower()


def test_the_workbench_designer_returns_the_same_candidates_as_sequence_analysis():
    shared = core_seq.design_primer_pairs(TEMPLATE, min_product=80,
                                          max_product=180, primer_min=18,
                                          primer_max=24, max_pairs=25)
    through_bench = bench.design_primer_pairs(TEMPLATE, min_product=80,
                                              max_product=180)
    assert {(p["forward"], p["reverse"]) for p in through_bench["primer_pairs"]} \
        == {(p["forward"], p["reverse"]) for p in shared}


def test_restriction_mapping_comes_from_one_enzyme_table():
    sites = bench.restriction_sites("AAAA" + "GAATTC" + "TTTT", ["EcoRI"])
    assert len(sites) == 1
    assert sites[0]["cut_description"] == core_cloning.ENZYMES["EcoRI"]["note"]
    assert sites[0]["cut_map_only"] is False


def test_the_cloning_engine_is_not_limited_to_its_own_list():
    """Sequence Analysis knows hundreds of enzymes; cloning must not know 40."""
    assert core_cloning.enzyme("AatII")["site"] == "GACGTC"
    assert core_cloning.enzyme("SwaI")["site"] == "ATTTAAAT"


def test_sequence_analysis_no_longer_carries_its_own_primer_tabs(qapp):
    from biointel.mod_sequence import SequencePanel
    panel = SequencePanel(None)
    titles = [panel.tabs.tabText(i).replace("&&", "&")
              for i in range(panel.tabs.count())]
    assert "Primer Design" not in titles
    assert "Primer check" not in titles
    assert any("Primers, PCR & cloning" == t for t in titles)


def test_the_pointer_tab_carries_the_sequence_to_the_one_implementation(qapp):
    win = shell_mod.Shell()
    try:
        win.seq_panel.seq_edit.setPlainText(TEMPLATE)
        win.seq_panel._to_workbench("Primer design")
        assert win.pages.currentIndex() == shell_mod.PAGE_MOLBIO
        assert TEMPLATE in win.molbio_panel.pr_template.toPlainText()
        current = win.molbio_panel.tabs
        assert "Primer" in current.tabText(current.currentIndex())
    finally:
        win.close()


def test_qpcr_relative_expression_lives_only_in_transcriptomics(qapp):
    from biointel.mod_molbio import MolBioPanel
    panel = MolBioPanel()
    assert not hasattr(panel, "ct_ddct")


def test_the_workbench_says_where_the_qpcr_analysis_went(qapp):
    from biointel.mod_molbio import MolBioPanel
    from PySide6.QtWidgets import QLabel
    panel = MolBioPanel()
    text = " ".join(l.text() for l in panel.findChildren(QLabel))
    assert "Transcriptomics" in text
