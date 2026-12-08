import pytest
from biointel import core_neuro_visualization as nv


def dataset():
    animals=[]
    for group, vals in (("Control",[10,12,14]),("Treatment",[20,22,24])):
        for i,v in enumerate(vals,1):
            animals.append({"animal_id":f"{group[0]}{i}","group":group,"brain_region":"Hippocampus",
                            "marker":"GFAP","metric":"mean_intensity","unit":"AU","animal_mean":v})
    return {"animal_level":animals}


def test_available_values():
    d=dataset()
    assert nv.available_values(d,"group")==["Control","Treatment"]


def test_select_animal_values():
    rows=nv.select_animal_values(dataset(),"GFAP","mean_intensity","Hippocampus")
    assert len(rows)==6


def test_summaries_use_animal_values():
    rows=nv.select_animal_values(dataset(),"GFAP","mean_intensity","Hippocampus")
    summaries=nv.summarize_for_plot(rows)
    assert summaries[0]["n_animals"]==3
    assert summaries[0]["mean"]==pytest.approx(12)
    assert summaries[1]["mean"]==pytest.approx(22)


def test_welch_comparison():
    rows=nv.select_animal_values(dataset(),"GFAP","mean_intensity","Hippocampus")
    result=nv.compare_two_groups(rows,"Control","Treatment")
    assert result["n_a"]==3 and result["n_b"]==3
    assert result["mean_difference_a_minus_b"]==pytest.approx(-10)
    assert 0 <= result["p_value"] <= 1


def test_welch_requires_two_animals_each():
    rows=[{"animal_id":"A","group":"A","animal_mean":2},
          {"animal_id":"B","group":"B","animal_mean":3}]
    with pytest.raises(ValueError,match="at least two animals"):
        nv.compare_two_groups(rows,"A","B")


def test_paired_region_comparison_matches_ids():
    rows=[]
    for aid,a,b in [("M1",10,20),("M2",12,22),("M3",14,24)]:
        for region,value in [("Hippocampus",a),("Cortex",b)]:
            rows.append({"animal_id":aid,"brain_region":region,"marker":"GFAP",
                         "metric":"mean_intensity","animal_mean":value})
    result=nv.paired_region_comparison(rows,"GFAP","mean_intensity","Hippocampus","Cortex")
    assert result["n_paired_animals"]==3
    assert result["mean_difference_a_minus_b"]==pytest.approx(-10)


def test_paired_region_requires_matched_animals():
    rows=[{"animal_id":"M1","brain_region":"A","marker":"X","metric":"Y","animal_mean":1},
          {"animal_id":"M2","brain_region":"B","marker":"X","metric":"Y","animal_mean":2}]
    with pytest.raises(ValueError,match="both selected"):
        nv.paired_region_comparison(rows,"X","Y","A","B")
