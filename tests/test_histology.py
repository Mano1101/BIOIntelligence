import numpy as np
import pytest

from biointel import core_histology as h


def test_fluorescence_background_correction():
    image = np.full((20, 20), 10.0)
    image[5:15, 5:15] = 30.0
    roi = np.zeros((20, 20), bool); roi[5:15, 5:15] = True
    bg = ~roi
    out = h.fluorescence_roi_metrics(image, roi, bg, pixel_size=0.5, unit="um")
    assert out["mean_intensity_corrected"] == pytest.approx(20)
    assert out["roi_area"] == pytest.approx(25)
    assert out["integrated_density_corrected"] == pytest.approx(2000)


def test_stain_area_dark_positive_manual_threshold():
    image = np.full((10, 10), 200.0)
    image[:5, :5] = 20
    roi = np.ones((10, 10), bool)
    out = h.stain_area_metrics(image, roi, "Manual", 100, positive_bright=False)
    assert out["positive_pixels"] == 25
    assert out["positive_area_percent"] == 25


def test_stain_rejects_empty_roi():
    with pytest.raises(ValueError):
        h.stain_area_metrics(np.ones((5, 5)), np.zeros((5, 5), bool))


def test_sholl_returns_increasing_radii_and_counts():
    trace = np.zeros((101, 101), bool)
    trace[50, 20:81] = True
    out = h.sholl_intersections(trace, (50, 50), [10, 20, 30])
    assert [p["radius_px"] for p in out["points"]] == [10, 20, 30]
    assert all(p["intersections"] >= 1 for p in out["points"])


def test_sholl_validates_center_and_radii():
    with pytest.raises(ValueError):
        h.sholl_intersections(np.ones((10, 10)), (20, 20), [2, 3])
    with pytest.raises(ValueError):
        h.sholl_intersections(np.ones((10, 10)), (5, 5), [3, 2])


def test_animal_aggregation_uses_animal_as_unit():
    rows = [
        {"animal_id": "A1", "section": "S1", "density": 10.0},
        {"animal_id": "A1", "section": "S2", "density": 14.0},
        {"animal_id": "A2", "section": "S1", "density": 20.0},
    ]
    out = h.aggregate_animal_measurements(rows, value_keys=["density"])
    assert len(out) == 2
    assert out[0]["animal_id"] == "A1"
    assert out[0]["density_mean"] == 12
    assert out[0]["n_sections"] == 2


def test_animal_aggregation_requires_ids():
    with pytest.raises(ValueError):
        h.aggregate_animal_measurements([{"density": 1.0}])
