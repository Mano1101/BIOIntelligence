"""Collecting reference data by stage of work."""
import pytest

from biointel import core_data_catalogue as catalogue
from biointel import core_stage_resources as sr


def test_the_map_agrees_with_the_data_catalogue():
    # A key renamed in the data catalogue would otherwise turn into a stage
    # that silently collects one file fewer.
    assert sr.check() == []


def test_every_catalogue_category_is_a_stage():
    import json
    from pathlib import Path
    data = json.loads(
        (Path("biointel/data/catalogue/catalogue.json")).read_text(encoding="utf-8"))
    names = [c["name"] for c in data["categories"]]
    assert list(sr.stages()) == names


def test_every_stage_states_its_reason_including_the_empty_ones():
    for stage in sr.stages():
        assert sr.reason_for(stage).strip(), stage
    empty = [s for s in sr.stages() if not sr.STAGES[s]]
    assert empty, "the test is meaningless if every stage has data mapped"
    for stage in empty:
        assert "No reference dataset is mapped" in sr.reason_for(stage)


def test_depth_narrows_rather_than_widens():
    stage = ["04 Structural Biology & Dynamics"]
    sizes = [len(sr.plan(stage, depth=d)["downloadable"])
             for d in catalogue.PROFILE_ORDER]
    assert sizes == sorted(sizes)
    assert sizes[0] < sizes[-1]


def test_the_smallest_depth_is_not_a_terabyte():
    # The whole point of the stage picker: a bundle's smallest answer was
    # tens of gigabytes and structural biology's was over a terabyte.
    plan = sr.plan(list(sr.stages()), depth="essential")
    assert plan["size_gb_known"] < 5


def test_live_and_cached_sources_are_counted_apart_from_the_download():
    plan = sr.plan(["02 Molecular & Genomic Intelligence"], depth="essential")
    keys = {s.key for s in plan["downloadable"]}
    assert "clinvar" not in keys      # queried live, never stored
    assert any(s.key == "clinvar" for s in plan["live_query"])


def test_an_empty_stage_says_so_instead_of_downloading_nothing_quietly():
    plan = sr.plan(["07 Flow Cytometry & Experimental Science"])
    assert plan["downloadable"] == []
    assert plan["stages_with_nothing_mapped"] == [
        "07 Flow Cytometry & Experimental Science"]
    assert "No reference dataset is mapped" in sr.describe(plan)


def test_overlapping_stages_are_not_counted_twice():
    a = sr.plan(["05 Omics Intelligence"])
    b = sr.plan(["08 Simulation & Systems Biology"])
    both = sr.plan(["05 Omics Intelligence", "08 Simulation & Systems Biology"])
    keys = {s.key for s in both["downloadable"]}
    assert keys == ({s.key for s in a["downloadable"]}
                    | {s.key for s in b["downloadable"]})
    assert len(both["downloadable"]) == len(keys)


def test_nothing_chosen_collects_nothing():
    plan = sr.plan([])
    assert plan["downloadable"] == []
    assert "nothing to collect" in sr.describe(plan).lower()


@pytest.mark.parametrize("bad", ["Structural Biology", "", "13 Nothing"])
def test_an_unknown_stage_is_refused(bad):
    with pytest.raises(sr.StageError):
        sr.plan([bad])


def test_an_unknown_depth_is_refused():
    with pytest.raises(sr.StageError):
        sr.plan(["05 Omics Intelligence"], depth="everything")


def test_licences_are_reported_for_what_would_be_downloaded():
    plan = sr.plan(["06 Microscopy & Image Intelligence"], depth="research")
    assert plan["licences"]
    assert all(lic for lic in plan["licences"])
