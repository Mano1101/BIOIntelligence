"""The checks that decide whether an image measurement means anything."""
import numpy as np
import pytest

from biointel import core_image_quality as iq


def test_a_clipped_image_refuses_intensity_rather_than_approximating_it():
    image = np.zeros((100, 100), dtype=np.uint16)
    image[:5, :] = 65535                       # 5% of pixels clipped
    report = iq.saturation_report(image, "DAPI")
    assert report["verdict"] == "refuse"
    assert report["intensity_usable"] is False
    assert "unknown" in report["message"]


def test_a_little_clipping_warns_and_still_allows_shape():
    image = np.zeros((1000, 100), dtype=np.uint16)
    image[0, :] = 65535
    image[1, :50] = 65535                      # 0.15% -- between the two cuts
    report = iq.saturation_report(image)
    assert report["verdict"] == "warn"
    assert report["intensity_usable"] is True
    assert "lower bound" in report["message"]


def test_a_clean_image_passes():
    rng = np.random.default_rng(0)
    image = (rng.random((100, 100)) * 30000).astype(np.uint16)
    assert iq.saturation_report(image)["verdict"] == "ok"


def test_the_range_comes_from_the_dtype_not_from_the_data():
    image = np.zeros((10, 10), dtype=np.uint8)
    assert iq.dynamic_range(image)["high"] == 255


def test_a_float_image_scaled_to_one_is_understood():
    image = np.linspace(0, 1, 100).reshape(10, 10)
    assert iq.dynamic_range(image)["high"] == 1.0


def test_a_mostly_empty_image_is_called_out_separately():
    image = np.zeros((100, 100), dtype=np.uint16)
    report = iq.saturation_report(image)
    assert "at the floor" in report["message"]


def test_an_empty_image_is_refused():
    with pytest.raises(ValueError):
        iq.saturation_report(np.zeros((0, 0)))


# ------------------------------------------------------- fixed threshold
def _frames(offsets):
    rng = np.random.default_rng(3)
    out = []
    for offset in offsets:
        frame = rng.random((120, 120)) * 0.2
        frame[30:60, 30:60] += 0.6 + offset
        out.append(np.clip(frame, 0, 1))
    return out


def test_one_threshold_is_chosen_for_a_set():
    report = iq.fixed_threshold_for_batch(_frames([0, 0.02, -0.02]),
                                          names=["a", "b", "c"])
    assert len(report["per_image"]) == 3
    assert report["safe_to_fix"] is True
    assert 0 < report["fixed_threshold"] < 1


def test_images_that_disagree_are_not_papered_over():
    """A set where one image was acquired at a different exposure."""
    bright, dim = _frames([0, 0])
    report = iq.fixed_threshold_for_batch([bright, dim * 0.3])
    assert report["safe_to_fix"] is False
    assert "not acquired the same way" in report["advice"]


def test_a_single_image_is_refused_because_there_is_nothing_to_compare():
    with pytest.raises(ValueError) as err:
        iq.fixed_threshold_for_batch(_frames([0]))
    assert "at least two" in str(err.value)


def test_names_must_match_the_images():
    with pytest.raises(ValueError):
        iq.fixed_threshold_for_batch(_frames([0, 0.1]), names=["only one"])


def test_the_fixed_threshold_says_a_local_method_cannot_be_fixed():
    report = iq.fixed_threshold_for_batch(_frames([0, 0.05]))
    assert any("local threshold" in l for l in report["limitations"])


# ------------------------------------------------------ objects vs cells
def _two_nuclei_in_one_cell():
    nuclei = np.zeros((40, 40), int)
    nuclei[5:10, 5:10] = 1
    nuclei[12:17, 5:10] = 2
    nuclei[25:30, 25:30] = 3
    cells = np.zeros((40, 40), int)
    cells[2:20, 2:20] = 1
    cells[22:35, 22:35] = 2
    return nuclei, cells


def test_a_binucleate_cell_is_counted_once():
    nuclei, cells = _two_nuclei_in_one_cell()
    report = iq.objects_to_cells(nuclei, cells)
    assert report["objects_counted"] == 3
    assert report["cells_counted"] == 2
    assert report["multinucleate_cells"] == {1: 2}
    assert report["difference"] == 1


def test_debris_outside_every_cell_is_reported_not_counted():
    nuclei, cells = _two_nuclei_in_one_cell()
    nuclei[37:39, 37:39] = 4                  # outside both cells
    report = iq.objects_to_cells(nuclei, cells)
    assert 4 in report["unassigned_objects"]
    assert report["cells_counted"] == 2


def test_a_cell_with_no_nucleus_is_reported():
    nuclei, cells = _two_nuclei_in_one_cell()
    cells[36:39, 2:6] = 3
    report = iq.objects_to_cells(nuclei, cells)
    assert 3 in report["cells_without_a_nucleus"]


def test_without_a_boundary_channel_it_says_what_it_cannot_tell_you():
    nuclei, _ = _two_nuclei_in_one_cell()
    report = iq.objects_to_cells(nuclei)
    assert report["cells_counted"] is None
    assert "not of cells" in report["what_this_number_is"]
    assert "second channel" in report["to_count_cells"]


def test_mismatched_label_images_are_refused():
    nuclei, cells = _two_nuclei_in_one_cell()
    with pytest.raises(ValueError) as err:
        iq.objects_to_cells(nuclei, cells[:20, :20])
    assert "same image" in str(err.value)


def test_a_split_nucleus_is_named_as_indistinguishable():
    nuclei, cells = _two_nuclei_in_one_cell()
    report = iq.objects_to_cells(nuclei, cells)
    assert any("watershed" in l for l in report["limitations"])
