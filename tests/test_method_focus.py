"""Narrowing a page down to the one tool a method means."""
import json
from pathlib import Path

import pytest

from biointel import core_method_focus as focus

LAB_ASSAYS = ["Standard curve (ELISA / Bradford / BCA)",
              "Western blot densitometry", "qPCR ΔΔCt",
              "Enzyme kinetics", "Dose-response"]


def test_a_method_that_names_a_tool_gets_that_tool():
    tab, how = focus.focus_for({"id": "a", "name": "Enzyme kinetics"},
                               LAB_ASSAYS)
    assert tab == "Enzyme kinetics"
    assert how == "matched"


def test_the_case_that_was_reported():
    """Choosing ELISA used to show qPCR beside it."""
    tab, _how = focus.focus_for(
        {"id": "b", "name": "ELISA standard curve"}, LAB_ASSAYS)
    assert tab == "Standard curve (ELISA / Bradford / BCA)"
    assert "qPCR" not in tab


def test_a_method_it_cannot_place_shows_the_whole_page():
    """Picking the nearest tab would send someone to the wrong tool.

    Worse than the problem it is trying to fix, because the user cannot
    see that a choice was made for them.
    """
    tab, how = focus.focus_for({"id": "c", "name": "Antibody titre"},
                               LAB_ASSAYS)
    assert tab is None
    assert how == "unknown"


def test_a_recorded_pairing_beats_the_wording():
    focus.TAB_FOR_METHOD["test-recorded"] = "Dose-response"
    try:
        tab, how = focus.focus_for(
            {"id": "test-recorded", "name": "Enzyme kinetics"}, LAB_ASSAYS)
        assert tab == "Dose-response"
        assert how == "recorded"
    finally:
        del focus.TAB_FOR_METHOD["test-recorded"]


def test_a_recorded_tab_that_no_longer_exists_is_not_silently_replaced():
    focus.TAB_FOR_METHOD["test-gone"] = "A tab that was removed"
    try:
        tab, how = focus.focus_for(
            {"id": "test-gone", "name": "Enzyme kinetics"}, LAB_ASSAYS)
        assert tab is None, "it substituted a different tool"
        assert how == "unknown"
    finally:
        del focus.TAB_FOR_METHOD["test-gone"]


def test_a_page_with_one_tab_needs_no_narrowing():
    tab, how = focus.focus_for({"id": "d", "name": "Anything"}, ["Only tool"])
    assert tab == "Only tool"


def test_a_page_with_no_tabs_is_unknown_not_a_crash():
    assert focus.focus_for({"id": "e", "name": "Anything"}, []) == (None, "unknown")


def test_qt_doubles_an_ampersand_and_both_spellings_match():
    """Qt writes "Domains && PTMs" for a tab displayed as "Domains & PTMs"."""
    focus.TAB_FOR_METHOD["test-amp"] = "Domains & PTMs"
    try:
        tab, how = focus.focus_for({"id": "test-amp", "name": "x"},
                                   ["Properties", "Domains && PTMs"])
        assert tab == "Domains && PTMs"
        assert how == "recorded"
    finally:
        del focus.TAB_FOR_METHOD["test-amp"]


def test_a_reference_tab_does_not_attract_everything():
    """Nearly every page ends in "How to read these".

    Without the generic-word list it matched any method whose description
    mentioned reading a result, which is most of them.
    """
    tabs = ["BLAST search", "Multiple alignment", "How to read these"]
    tab, _how = focus.focus_for(
        {"id": "f", "name": "Sequence similarity search",
         "principle": "Read the results and interpret the numbers."}, tabs)
    assert tab != "How to read these"


def test_the_explanation_says_which_of_the_three_happened():
    assert "matched to this method" in focus.explain("matched", "X", 5)
    assert "not recorded" in focus.explain("unknown", None, 5)
    assert "is the tool this method uses" in focus.explain("recorded", "X", 5)


def test_coverage_counts_every_method_once():
    data = json.loads(
        Path("biointel/data/catalogue/catalogue.json").read_text(encoding="utf-8"))
    methods = [m for c in data["categories"] for s in c["subs"]
               for m in s["methods"]]
    report = focus.coverage(methods, {"Lab Assays": LAB_ASSAYS})
    counted = (report["no_page"] + report["page_has_no_tabs"]
               + report["recorded"] + report["matched"] + report["unknown"])
    assert counted == len(methods)


def test_the_work_outstanding_is_reported_rather_than_hidden():
    """A map that guessed the rest would look complete and be wrong."""
    report = focus.coverage(
        [{"id": "x", "name": "Antibody titre", "page": "Lab Assays"}],
        {"Lab Assays": LAB_ASSAYS})
    assert report["decisions_outstanding"] == 1
