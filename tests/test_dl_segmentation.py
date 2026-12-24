from pathlib import Path
import pytest
from biointel import core_dl_segmentation as d


def test_list_images_and_stable_dedup(tmp_path):
    a = tmp_path / "a.tif"; a.write_bytes(b"a")
    b = tmp_path / "b.png"; b.write_bytes(b"b")
    assert d.list_images([str(a), str(tmp_path)]) == [str(a), str(b)]


def test_list_images_rejects_unsupported(tmp_path):
    p = tmp_path / "x.txt"; p.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError): d.list_images([str(p)])


def test_cellpose_command_is_argument_safe(tmp_path):
    p = tmp_path / "image with spaces.tif"; p.write_bytes(b"x")
    cmd = d.cellpose_command([str(p)], str(tmp_path / "out"), model="cyto3")
    assert cmd[0] == "cellpose" and str(p) in cmd
    assert "--pretrained_model" in cmd


def test_cellpose_requires_image(tmp_path):
    with pytest.raises(ValueError): d.cellpose_command([str(tmp_path)], str(tmp_path / "o"))


def test_stardist_script_has_reviewable_api(tmp_path):
    s = d.stardist_batch_script(str(tmp_path), str(tmp_path / "out"))
    assert "StarDist2D.from_pretrained" in s and "predict_instances" in s


def test_qupath_and_fiji_adapters():
    assert "saveDetectionMeasurements" in d.qupath_measurement_script()
    macro = d.fiji_batch_macro("/tmp/in", "/tmp/out")
    assert "Analyze Particles" in macro and "Otsu" in macro
    with pytest.raises(ValueError): d.fiji_batch_macro("a", "b", threshold="bad")


def test_sha256(tmp_path):
    p = tmp_path / "x.bin"; p.write_bytes(b"abc")
    assert d.sha256_file(str(p)) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
