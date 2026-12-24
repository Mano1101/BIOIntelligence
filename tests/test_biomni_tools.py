"""The Biomni tool catalogue: what it holds, and what it must never claim."""
import json

import pytest

from biointel import core_biomni_tools as bt


def test_catalogue_is_installed():
    assert bt.summary()["installed"] is True
    assert bt.summary()["count"] > 100


def test_every_tool_came_from_the_repository_file():
    raw = json.loads(bt.DATA.read_text(encoding="utf-8"))
    names = {t["name"] for t in raw["tools"]}
    assert {t.name for t in bt.tools()} == names
    assert raw["read_from"] == "biomni/tool/tool_description/*.py"


def test_nothing_in_the_catalogue_claims_to_run_here():
    assert all(t.runnable is False for t in bt.tools())
    assert all("Ask Biomni" in t.status for t in bt.tools())
    assert bt.summary()["runnable_here"] == 0


def test_every_tool_has_a_description_and_a_module():
    for tool in bt.tools():
        assert tool.description.strip(), tool.name
        assert tool.module.strip(), tool.name


def test_tool_names_are_unique():
    names = [t.name for t in bt.tools()]
    assert len(set(names)) == len(names)


def test_the_licence_is_recorded_on_both_sides():
    facts = bt.summary()
    assert facts["code_licence"] == "Apache-2.0"
    # The data each tool reaches for is not Apache-2.0, and saying only the
    # code licence would be the more flattering half of the truth.
    assert "non-commercial" in facts["data_licence_note"]


@pytest.mark.parametrize("method,expected", [
    ({"name": "Molecular docking"}, "docking_autodock_vina"),
    ({"name": "BLAST (BLASTN/P/X, TBLASTN/X)"}, "blast_sequence"),
    ({"name": "PubMed / Europe PMC search"}, "query_pubmed"),
    ({"name": "Enzyme kinetics"}, "analyze_enzyme_kinetics_assay"),
])
def test_an_obvious_method_finds_its_obvious_tool(method, expected):
    method.setdefault("sub", "")
    assert expected in [t.name for t in bt.for_method(method)]


@pytest.mark.parametrize("name", [
    "Favourites / recent modules / quick access",
    "Institutional compute",
    "Human review workflow",
])
def test_an_interface_chore_matches_nothing(name):
    # These share only generic English with the catalogue. A match here is
    # a coincidence of wording shown as a suggestion, which is worse than
    # showing nothing.
    assert bt.for_method({"name": name, "sub": ""}) == []


def test_a_method_with_no_words_matches_nothing():
    assert bt.for_method({"name": "", "sub": ""}) == []


def test_search_finds_by_wording_and_says_nothing_when_it_cannot():
    assert [t.name for t in bt.search("crispr")]
    assert bt.search("qqqzzzvvv") == []


def test_coverage_counts_add_up():
    methods = [{"name": "Molecular docking", "sub": ""},
               {"name": "Institutional compute", "sub": ""}]
    report = bt.coverage(methods)
    assert report["methods"] == 2
    assert report["with_tool"] + report["without_tool"] == 2
