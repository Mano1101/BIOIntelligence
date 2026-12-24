"""Tests for the bio-agent skills registry.

Two things are being guarded.

The first is over-claiming. The registry lists 1,609 skills describing work
this application does not do. If anything here ever reports one as runnable,
or the interface shows a skill without saying it is reference material, the
catalogue becomes a list of features that do not exist -- which is the first
thing the project's own rules forbid.

The second is the matching. A skill shown on a method's page is a claim that
the two are related. An empty list is the correct answer when nothing matches,
and is tested for as carefully as a hit.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from biointel import core_skills as skills

MASTER = (Path(__file__).resolve().parents[1] / "biointel" / "data" /
          "methods_master.json")


@pytest.fixture(scope="module")
def methods():
    return json.loads(MASTER.read_text(encoding="utf-8"))["methods"]


# -- nothing is claimed as runnable ---------------------------------------

def test_no_skill_is_runnable():
    """The whole collection is documentation. None of it executes here."""
    assert all(not s.runnable for s in skills.skills())
    assert skills.summary()["runnable"] == 0


def test_every_skill_says_it_is_reference_only():
    for skill in skills.skills():
        assert skill.status == "Reference only"
        assert "does not run it" in skill.explain()


def test_a_runnable_skill_would_say_so():
    """The label follows the flag, so wiring one up changes what is shown."""
    wired = skills.Skill(name="x", folder="x", repo="r", category="genomics",
                         description="d", runnable=True)
    assert wired.status == "Runnable here"
    assert "run by this application" in wired.explain()


def test_the_registry_states_the_collection_licence():
    assert skills.summary()["licence"] == "CC0 1.0 Universal"
    assert all(s.licence == "CC0 1.0 Universal" for s in skills.skills())


# -- counts are computed --------------------------------------------------

def test_counts_come_from_the_registry_not_a_constant():
    report = skills.summary()
    found = skills.skills()
    assert report["skills"] == len(found)
    assert report["categories"] == len({s.category for s in found})
    assert report["repositories"] == len({s.repo for s in found})
    assert report["reference_only"] + report["runnable"] == len(found)


def test_the_registry_is_installed_and_not_empty():
    report = skills.summary()
    assert report["installed"] is True
    assert report["skills"] > 1000
    assert report["repositories"] > 10


def test_no_source_file_writes_a_catalogue_count_as_a_literal():
    """V8: catalogue counts are computed at runtime, never hard-coded.

    Parsed rather than grepped. A docstring that says "the 298 methods" is
    prose explaining the code; a line of code that says ``298`` is a count
    that will be wrong the day the catalogue changes. Only the second is a
    problem, and only parsing can tell them apart.
    """
    import ast
    root = Path(__file__).resolve().parents[1] / "biointel"
    counts = {1609, 1677, 298, 362, 1706}
    #: Modules whose integers are coordinates and radii. core_cell_atlas draws
    #: an ellipse of radius 157; that is geometry, not a count of anything.
    geometry = {"core_cell_atlas.py", "ui_method_art.py"}
    offenders = []
    for path in sorted(root.rglob("*.py")):
        if path.name in geometry:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:                     # not ours to police here
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value in counts \
                    and isinstance(node.value, int):
                offenders.append(f"{path.name}:{node.lineno} -> {node.value}")
    assert offenders == [], (
        "these are catalogue counts written into source; compute them from "
        "the registry instead: " + "; ".join(offenders))


# -- reading the registry -------------------------------------------------

def test_a_missing_registry_is_empty_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(skills, "DATA", tmp_path / "absent.json")
    skills.registry.cache_clear(); skills.skills.cache_clear()
    try:
        assert skills.registry()["installed"] is False
        assert skills.skills() == ()
    finally:
        skills.registry.cache_clear(); skills.skills.cache_clear()


def test_a_broken_registry_is_an_error_not_an_empty_one(tmp_path, monkeypatch):
    """Installed-and-broken must not read as nothing-installed."""
    bad = tmp_path / "skills_catalog.json"
    bad.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(skills, "DATA", bad)
    skills.registry.cache_clear(); skills.skills.cache_clear()
    try:
        with pytest.raises(skills.SkillRegistryError) as caught:
            skills.registry()
        assert "not empty" in str(caught.value)
    finally:
        skills.registry.cache_clear(); skills.skills.cache_clear()


# -- search ---------------------------------------------------------------

def test_search_finds_a_skill_by_its_subject():
    found = skills.search("flow cytometry gating")
    assert found
    names = [s.name for s, _ in found]
    assert any("flow-cytometry" in n for n in names)


def test_search_returns_its_scores():
    for _, score in skills.search("alphafold structure prediction"):
        assert 0 < score <= 1.5


def test_search_on_nothing_returns_nothing():
    assert skills.search("") == []
    assert skills.search("the and of") == []


def test_search_can_be_held_to_one_category():
    found = skills.search("expression", category="transcriptomics")
    assert found
    assert all(s.category == "transcriptomics" for s, _ in found)


# -- matching skills to methods -------------------------------------------

def _method(name, sub="", category="07 Flow Cytometry & Experimental Science"):
    return {"name": name, "sub": sub, "category": category}


def test_a_method_finds_the_skills_for_its_own_subject():
    found = skills.for_method(_method("Gating hierarchy", "7.1 Flow Cytometry"))
    assert found
    assert any("flow-cytometry" in s.name for s in found)


def test_a_rare_word_outweighs_common_ones():
    """qPCR matched nothing while three skills matched "analysis"."""
    found = skills.for_method(_method(
        "qPCR analysis (Cq, efficiency, ddCt)", "2.6 Molecular Biology & CRISPR",
        "02 Molecular & Genomic Intelligence"))
    assert any("qpcr" in s.name.lower() for s in found)


def test_a_method_with_no_matching_skill_gets_an_empty_list():
    found = skills.for_method(_method("Zzzqqx Wvvbbn Pplkjh"))
    assert found == []


def test_a_method_with_no_words_gets_an_empty_list():
    assert skills.for_method({"name": "", "sub": "", "category": ""}) == []


def test_the_limit_is_respected():
    found = skills.for_method(
        _method("Gating hierarchy", "7.1 Flow Cytometry"), limit=2)
    assert len(found) <= 2


def test_raising_the_threshold_only_removes_matches():
    args = (_method("Gating hierarchy", "7.1 Flow Cytometry"),)
    loose = {s.name for s in skills.for_method(*args, min_score=0.2)}
    tight = {s.name for s in skills.for_method(*args, min_score=0.9)}
    assert tight <= loose


def test_coverage_counts_both_sides(methods):
    report = skills.coverage(methods)
    assert report["methods"] == len(methods)
    assert (report["methods_with_skills"] + report["methods_without"]
            == report["methods"])
    assert 0 < report["skills_reachable"] <= report["skills_total"]


def test_most_methods_find_something(methods):
    """A guard on the matcher, not a target to tune towards.

    If a change drops this sharply, the matcher broke; if it reaches every
    method, it has most likely started matching on common words again.
    """
    report = skills.coverage(methods)
    share = report["methods_with_skills"] / report["methods"]
    assert 0.6 < share < 0.98


# -- the category labels are a hint, not a filter -------------------------

def test_category_homes_are_not_used_to_exclude():
    """The collection files docking under "clinical" and qPCR primers under
    "visualization"; matching on those labels lost the right skills for 143
    methods. This checks the labels cannot exclude a word match."""
    vina = next((s for s in skills.skills()
                 if s.name == "autodock-vina-docking"), None)
    if vina is None:
        pytest.skip("this collection does not carry autodock-vina-docking")
    assert vina.category == "clinical"          # the label is wrong
    found = skills.for_method(_method(
        "Docking run (Vina-class engine)", "4.2 Molecular Docking",
        "04 Structural Biology & Dynamics"))
    assert any(s.name == "autodock-vina-docking" for s in found)
