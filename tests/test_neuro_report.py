import csv
from html import unescape
import pytest
from biointel import core_neuro_results as nr
from biointel import core_neuro_report as report


def make_result(tmp_path):
    p=tmp_path/"measurements.csv"
    rows=[
      {"animal_id":"M1","group":"Control","brain_region":"Hippocampus","section_id":"S1","marker":"GFAP","metric":"mean_intensity","value":10,"unit":"AU","sex":"M"},
      {"animal_id":"M1","group":"Control","brain_region":"Hippocampus","section_id":"S2","marker":"GFAP","metric":"mean_intensity","value":12,"unit":"AU","sex":"M"},
      {"animal_id":"M2","group":"Control","brain_region":"Hippocampus","section_id":"S1","marker":"GFAP","metric":"mean_intensity","value":14,"unit":"AU","sex":"F"},
      {"animal_id":"T1","group":"Treatment","brain_region":"Hippocampus","section_id":"S1","marker":"GFAP","metric":"mean_intensity","value":20,"unit":"AU","sex":"M"},
      {"animal_id":"T2","group":"Treatment","brain_region":"Hippocampus","section_id":"S1","marker":"GFAP","metric":"mean_intensity","value":22,"unit":"AU","sex":"F"},
    ]
    with open(p,"w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    return nr.aggregate_to_animals(nr.load_measurements(str(p)))


def test_build_report_contains_animal_level_data_and_limits(tmp_path):
    result=make_result(tmp_path)
    r=report.build_report(result,source_file="mydata.csv",title="My study",
        objective="Test objective",methods="Immunofluorescence; 40x",generated_at="2026-01-01T00:00:00+00:00")
    assert "My study" in r["html"]
    assert "mydata.csv" in r["html"]
    assert "M1" in r["html"]
    assert "biological replicate unit: animal" in r["html"].lower()
    assert "does not automatically identify gfap" in r["html"].lower()
    assert "Test objective" in r["markdown"]
    assert r["n_animals"]==4


def test_report_escapes_user_html(tmp_path):
    result=make_result(tmp_path)
    r=report.build_report(result,title="<script>alert(1)</script>",objective="<b>bad</b>")
    assert "<script>" not in r["html"]
    assert "&lt;script&gt;" in r["html"]
    assert "&lt;b&gt;bad&lt;/b&gt;" in r["html"]


def test_report_requires_nonempty_animal_results():
    with pytest.raises(ValueError,match="non-empty"):
        report.build_report({"animal_level":[],"group_summary":[]})


def test_write_html_and_markdown(tmp_path):
    result=make_result(tmp_path)
    r=report.build_report(result)
    hp=tmp_path/"report.html"; mp=tmp_path/"report.md"
    report.write_report(str(hp),r); report.write_report(str(mp),r)
    assert hp.read_text(encoding="utf-8").startswith("<!doctype html>")
    assert mp.read_text(encoding="utf-8").startswith("# Neuroscience experimental results")


def test_write_report_rejects_unknown_extension(tmp_path):
    with pytest.raises(ValueError,match="extension"):
        report.write_report(str(tmp_path/"report.pdf"),{"html":"x","markdown":"x"})
