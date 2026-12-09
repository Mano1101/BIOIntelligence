"""Example data for every page, and the data installer the setup program calls."""
import json
import os

import pytest

from biointel import core_examples as examples
from biointel import core_data_catalogue as catalogue
from biointel import install_data


# ----------------------------------------------------------- example data
def test_every_working_page_has_an_example():
    """A page with inputs and no example is a page the user cannot test."""
    from biointel import shell
    # The pages without inputs: the overview, the browser, the home page,
    # the build status and the help text.
    without_inputs = {"Overview", "Modules", "Home", "Build Status", "Help"}
    expected = [name for name in shell.NAV_ITEMS if name not in without_inputs]
    assert len(examples.pages()) >= len(expected), (
        f"{len(expected)} working pages but only {len(examples.pages())} "
        "have an example registered")


def test_an_unknown_page_is_reported_rather_than_guessed():
    class Nothing:
        pass
    found = examples.describe(Nothing())
    assert found["available"] is False
    outcome = examples.apply(Nothing())
    assert outcome["applied"] is False
    assert "No example is registered" in outcome["note"]


def test_every_example_says_it_is_synthetic():
    assert "synthetic" in examples.BANNER.lower()
    assert "not a finding" in examples.BANNER.lower()
    for name in examples.pages():
        assert examples.EXAMPLES[name]["what"], f"{name} has no description"


def test_the_generated_files_are_written_once_and_reused():
    first = examples.counts_csv()
    second = examples.counts_csv()
    assert first == second
    assert os.path.isfile(first)
    with open(first, encoding="utf-8") as handle:
        header = handle.readline().strip().split(",")
    assert header[0] == "gene"
    assert len([c for c in header if c.startswith("control")]) == 3
    assert len([c for c in header if c.startswith("treated")]) == 3


def test_the_example_count_matrix_has_a_real_difference_in_it():
    """An example with no signal would make every page look broken."""
    import csv
    with open(examples.counts_csv(), encoding="utf-8") as handle:
        rows = {row["gene"]: row for row in csv.DictReader(handle)}
    for gene, expect_up in (("TP53", True), ("CDKN1A", True), ("MDM2", False)):
        row = rows[gene]
        control = sum(float(row[f"control_{i}"]) for i in (1, 2, 3)) / 3
        treated = sum(float(row[f"treated_{i}"]) for i in (1, 2, 3)) / 3
        assert (treated > control * 1.5) is expect_up, gene


def test_the_example_standard_curve_is_a_straight_line():
    import csv
    with open(examples.assay_csv(), encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    xs = [float(r["concentration"]) for r in rows]
    ys = [float(r["absorbance"]) for r in rows]
    # fit and check it is linear to within a thousandth of an absorbance unit
    n = len(xs)
    mean_x, mean_y = sum(xs) / n, sum(ys) / n
    slope = (sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
             / sum((x - mean_x) ** 2 for x in xs))
    intercept = mean_y - slope * mean_x
    for x, y in zip(xs, ys):
        assert abs(slope * x + intercept - y) < 1e-3


def test_the_example_standard_curve_for_qpcr_has_the_ideal_slope():
    import csv
    with open(examples.standard_curve_csv(), encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    import math
    xs = [math.log10(float(r["quantity"])) for r in rows]
    ys = [float(r["ct"]) for r in rows]
    n = len(xs)
    mean_x, mean_y = sum(xs) / n, sum(ys) / n
    slope = (sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
             / sum((x - mean_x) ** 2 for x in xs))
    assert slope == pytest.approx(-3.32, abs=0.01)   # 100% efficiency


def test_the_example_gel_has_a_ladder_and_sized_bands():
    from biointel import core_gel as gel
    truth = [10000, 5000, 3000, 2000, 1000, 500]
    found = gel.read_gel(examples.gel_image(), 1, truth)
    assert found["lane_detection"]["lane_count"] == 5
    assert found["sizing"]["r_squared"] > 0.99
    lanes = {lane["lane"]: lane for lane in found["sizing"]["lanes"]}
    assert len(lanes[1]["bands"]) == 6, "the ladder lane should have six bands"
    # the example gel was drawn from known sizes, so the sizes read back off
    # it must match: within 5% is the test that the example is usable
    for band, expected in zip(lanes[1]["bands"], truth):
        assert abs(band["estimated_bp"] - expected) / expected < 0.05
    # lane 2 was drawn with two bands at 4000 and 1500
    second = sorted(b["estimated_bp"] for b in lanes[2]["bands"])
    assert len(second) == 2
    assert abs(second[1] - 4000) / 4000 < 0.05
    assert abs(second[0] - 1500) / 1500 < 0.05


def test_the_example_crispr_reference_contains_the_guide_and_one_off_target():
    from biointel import core_crispr_offtarget as offtarget
    with open(examples.crispr_reference(), encoding="utf-8") as handle:
        text = "".join(line.strip() for line in handle
                       if not line.startswith(">"))
    assert examples.GUIDE in text
    found = offtarget.scan_offtargets(examples.GUIDE, text, max_mismatches=3)
    hits = found["hits"] if isinstance(found, dict) else found
    assert len(hits) >= 2, "the example should have a perfect hit and one near one"


def test_the_example_model_parses_and_runs():
    from biointel import core_sim
    with open(examples.ode_model_txt(), encoding="utf-8") as handle:
        model = core_sim.parse_model_text(handle.read())
    model.compile()
    assert set(model.species) == {"active", "brake"}
    result = core_sim.simulate_ode(model, t_end=60.0, n_points=200)
    assert result.success
    assert float(result.series("active").max()) > 0.1


def test_the_example_pocket_fits_the_example_ligand():
    from biointel import core_dock_engine as engine
    receptor = engine.read_receptor(examples.pocket_pdb())
    assert len(receptor) > 10
    outcome = engine.dock(receptor, examples.SMILES, (0, 0, 0), (20, 20, 20),
                          conformers=6, restarts=6)
    assert outcome["poses"]
    assert outcome["poses"][0]["score_kcal_per_mol"] < 0


def test_the_synthetic_pocket_says_it_is_not_a_protein():
    with open(examples.pocket_pdb(), encoding="utf-8") as handle:
        header = handle.read(400)
    assert "SYNTHETIC" in header
    assert "NO BIOLOGICAL MEANING" in header


def test_the_synthetic_helix_says_it_is_not_a_real_structure():
    with open(examples.helix_pdb(), encoding="utf-8") as handle:
        header = handle.read(300)
    assert "SYNTHETIC" in header
    assert "NOT AN EXPERIMENTAL OR PREDICTED STRUCTURE" in header


# -------------------------------------------------------- the data installer
def test_the_installer_cli_reports_a_plan_without_downloading(tmp_path, capsys):
    code = install_data.main(["--profile", "essential",
                              "--folder", str(tmp_path), "--plan-only"])
    assert code == 0
    printed = capsys.readouterr().out
    assert "Profile: essential" in printed
    assert "file(s) to fetch" in printed


def test_the_installer_cli_refuses_an_unknown_profile(tmp_path):
    with pytest.raises(SystemExit):
        install_data.main(["--profile", "everything",
                           "--folder", str(tmp_path), "--plan-only"])


def test_the_chosen_folder_is_recorded_and_read_back(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    written = install_data.remember(str(tmp_path / "data"), "research",
                                    "Research")
    assert os.path.isfile(written)
    saved = install_data.remembered()
    assert saved["profile"] == "research"
    assert saved["edition"] == "Research"
    assert saved["folder"] == os.path.abspath(str(tmp_path / "data"))


def test_recording_again_keeps_what_was_there_before(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    install_data.remember(str(tmp_path / "a"), "essential", "Essential")
    install_data.remember(str(tmp_path / "b"), "research")
    saved = install_data.remembered()
    assert saved["profile"] == "research"
    assert saved["edition"] == "Essential"      # not wiped by the second write


def test_a_missing_record_is_an_empty_answer_not_a_crash(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "nothing here"))
    assert install_data.remembered() == {}


def test_the_three_editions_map_onto_the_three_profiles():
    """The installer passes these strings straight through."""
    for profile in ("essential", "research", "complete"):
        assert profile in catalogue.PROFILES
    assert catalogue.PROFILE_ORDER == ["essential", "research", "complete"]


def test_each_profile_is_bigger_than_the_one_before():
    sizes = [catalogue.profile_summary(p)["size_total_gb"]
             for p in catalogue.PROFILE_ORDER]
    assert sizes == sorted(sizes)
    assert sizes[0] < sizes[-1]


def test_sizes_are_reported_as_human_readable():
    assert install_data._human(0) == "0.0 B"
    assert install_data._human(1536) == "1.5 KB"
    assert install_data._human(None) == "unknown size"
    assert install_data._human("not a number") == "unknown size"
