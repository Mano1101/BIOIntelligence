import csv
import math
import numpy as np
import pytest

from biointel import core_neuro_results as nr


def write_csv(path, rows, fields=None):
    fields = fields or list(rows[0])
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)


def row(animal, group, section, value, **extra):
    d = {"animal_id": animal, "group": group, "brain_region": "Hippocampus",
         "section_id": section, "marker": "cFos", "metric": "positive_area_percent",
         "value": value, "unit": "%"}
    d.update(extra); return d


def test_load_and_aggregate_sections_within_animal(tmp_path):
    p=tmp_path/"m.csv"
    write_csv(p,[row("A1","Control","S1",10),row("A1","Control","S2",20),
                 row("A2","Control","S1",30),row("B1","Treat","S1",50),
                 row("B2","Treat","S1",70)])
    ds=nr.load_measurements(str(p))
    out=nr.aggregate_to_animals(ds)
    assert out["n_animals"] == 4
    control=next(x for x in out["group_summary"] if x["group"]=="Control")
    assert control["n_animals"] == 2
    assert control["mean"] == pytest.approx(22.5)
    a1=next(x for x in out["animal_level"] if x["animal_id"]=="A1")
    assert a1["animal_mean"] == pytest.approx(15)
    assert a1["n_image_section_measurements"] == 2


def test_inconsistent_group_for_animal_rejected(tmp_path):
    p=tmp_path/"bad.csv"
    write_csv(p,[row("A1","Control","S1",10),row("A1","Treat","S2",20)])
    with pytest.raises(ValueError, match="inconsistent group"):
        nr.load_measurements(str(p))


def test_missing_columns_rejected(tmp_path):
    p=tmp_path/"bad.csv"; write_csv(p,[{"animal_id":"A1","value":1}])
    with pytest.raises(ValueError, match="Missing required"):
        nr.load_measurements(str(p))


def test_nonfinite_value_rejected(tmp_path):
    p=tmp_path/"bad.csv"; write_csv(p,[row("A1","Control","S1","nan")])
    with pytest.raises(ValueError, match="finite"):
        nr.load_measurements(str(p))


def test_mask_metrics_positive_area_and_background():
    signal=np.array([[10.,10.,2.],[20.,20.,2.]])
    roi=np.array([[1,1,0],[1,1,0]],dtype=bool)
    pos=np.array([[1,0,0],[1,0,0]],dtype=bool)
    bg=np.array([[0,0,1],[0,0,1]],dtype=bool)
    result=nr.quantify_marker_masks(signal,roi,pos,bg,pixel_size=0.5,pixel_unit="um")
    assert result["roi_area"] == pytest.approx(1.0)
    assert result["positive_area_percent"] == pytest.approx(50)
    assert result["mean_intensity"] == pytest.approx(15)
    assert result["background_corrected_mean"] == pytest.approx(13)


def test_mask_mismatch_rejected():
    with pytest.raises(ValueError, match="matching 2D"):
        nr.quantify_marker_masks(np.ones((3,3)),np.ones((2,2)))


def test_background_overlap_rejected():
    mask=np.ones((2,2),bool)
    with pytest.raises(ValueError, match="must not overlap"):
        nr.quantify_marker_masks(np.ones((2,2)),mask,background_mask=mask)


def test_export_rows(tmp_path):
    p=tmp_path/"out.csv"
    nr.export_rows(str(p),[{"animal_id":"A1","animal_mean":4.2}])
    with open(p,encoding="utf-8-sig") as f:
        assert list(csv.DictReader(f))[0]["animal_mean"]=="4.2"
