"""The docking engine: does the score add up, and does the search find a pose?

The scoring function is reproduced from a publication, so the tests that
matter are the ones that would catch getting it wrong: the grid must agree
with the direct pairwise sum, and a ligand hidden inside a pocket built
around it must come back as the top-ranked pose.
"""
import math

import numpy as np
import pytest

from biointel import core_dock_engine as engine

ASPIRIN = "CC(=O)OC1=CC=CC=C1C(=O)O"


def _pocket_around(coords, rng, spacing=4.2, keep_out=3.6):
    """A shell of carbons around a set of points, with the points removed."""
    placed = []
    for atom in coords:
        for _ in range(14):
            direction = rng.normal(size=3)
            direction /= np.linalg.norm(direction)
            candidate = atom + direction * spacing
            if np.linalg.norm(candidate - coords, axis=1).min() <= keep_out:
                continue
            if placed and min(float(np.linalg.norm(candidate - other))
                              for other in placed) <= 3.0:
                continue
            placed.append(candidate)
    lines = ["REMARK SYNTHETIC POCKET"]
    for serial, position in enumerate(placed, start=1):
        lines.append(
            f"ATOM  {serial:5d}  CB  ALA A{serial:4d}    "
            f"{position[0]:8.3f}{position[1]:8.3f}{position[2]:8.3f}"
            f"  1.00 20.00           C")
    return "\n".join(lines + ["TER", "END"]) + "\n"


@pytest.fixture(scope="module")
def pocket_and_ligand():
    rng = np.random.default_rng(1)
    ligand, shapes, rotatable, name = engine.ligand_conformers(ASPIRIN,
                                                               conformers=8)
    truth = shapes[0] - shapes[0].mean(axis=0)
    receptor = engine.read_receptor(_pocket_around(truth, rng))
    return receptor, ligand, shapes, truth


def test_the_five_terms_behave_as_the_published_function_says():
    # At contact (surface distance zero) gauss1 is at its maximum of 1 and
    # repulsion is nothing; inside contact repulsion grows as the square.
    at_contact = engine._terms(np.array([0.0]))
    assert at_contact["gauss1"][0] == pytest.approx(1.0)
    assert at_contact["repulsion"][0] == 0.0
    inside = engine._terms(np.array([-0.5]))
    assert inside["repulsion"][0] == pytest.approx(0.25)
    # gauss2 peaks 3 A beyond contact, not at contact
    assert engine._terms(np.array([3.0]))["gauss2"][0] == pytest.approx(1.0)
    # hydrophobic: 1 below 0.5 A, 0 above 1.5 A, linear between
    assert engine._terms(np.array([0.4]))["hydrophobic"][0] == pytest.approx(1.0)
    assert engine._terms(np.array([1.6]))["hydrophobic"][0] == 0.0
    assert engine._terms(np.array([1.0]))["hydrophobic"][0] == pytest.approx(0.5)
    # hydrogen bond: 1 at -0.7 A and closer, 0 at contact and beyond
    assert engine._terms(np.array([-0.7]))["hbond"][0] == pytest.approx(1.0)
    assert engine._terms(np.array([-1.5]))["hbond"][0] == pytest.approx(1.0)
    assert engine._terms(np.array([0.0]))["hbond"][0] == 0.0


def test_the_torsion_factor_divides_by_more_for_a_floppier_ligand():
    assert engine.torsion_factor(0) == pytest.approx(1.0)
    assert engine.torsion_factor(5) == pytest.approx(1.0 + 5 * 0.0585)
    assert engine.torsion_factor(-3) == pytest.approx(1.0)


def test_the_grid_agrees_with_the_direct_pairwise_sum(pocket_and_ligand):
    receptor, ligand, _, truth = pocket_and_ligand
    grids = engine.Grids(receptor, (0, 0, 0), (20, 20, 20), spacing=0.25)
    grids.prepare(ligand)
    rng = np.random.default_rng(7)
    for _ in range(12):
        parameters = np.concatenate([rng.uniform(-3, 3, 3),
                                     rng.normal(0, 1, 3)])
        coords = engine.place(truth, parameters, (0, 0, 0))
        direct = engine.pair_score(receptor, coords, ligand)
        assert grids.score(coords, ligand) == pytest.approx(direct, abs=0.25)


def test_the_grid_error_falls_as_the_grid_gets_finer(pocket_and_ligand):
    """If the gap were a bug it would not shrink with the spacing."""
    receptor, ligand, _, truth = pocket_and_ligand
    rng = np.random.default_rng(9)
    poses = [np.concatenate([rng.uniform(-2, 2, 3), rng.normal(0, 1, 3)])
             for _ in range(8)]
    worst = {}
    for spacing in (0.6, 0.3):
        grids = engine.Grids(receptor, (0, 0, 0), (18, 18, 18), spacing=spacing)
        grids.prepare(ligand)
        worst[spacing] = max(
            abs(engine.pair_score(receptor,
                                  engine.place(truth, p, (0, 0, 0)), ligand)
                - grids.score(engine.place(truth, p, (0, 0, 0)), ligand))
            for p in poses)
    assert worst[0.3] < worst[0.6] / 2.0


def test_a_ligand_hidden_in_its_own_pocket_is_found_again(pocket_and_ligand):
    receptor, _, _, truth = pocket_and_ligand
    outcome = engine.dock(receptor, ASPIRIN, (0, 0, 0), (20, 20, 20),
                          conformers=8, restarts=10)
    assert outcome["poses"], "the search returned nothing"
    best = outcome["poses"][0]
    assert engine._rmsd(best["coords"], truth) < 2.0
    # ranked by score, best first, and the reported score is the exact one
    scores = [p["score_kcal_per_mol"] for p in outcome["poses"]]
    assert scores == sorted(scores)
    assert best["score_kcal_per_mol"] < 0


def test_the_reported_score_is_the_exact_sum_not_the_grid_value(pocket_and_ligand):
    receptor, _, _, _ = pocket_and_ligand
    outcome = engine.dock(receptor, ASPIRIN, (0, 0, 0), (20, 20, 20),
                          conformers=4, restarts=4)
    ligand = outcome["atoms"]["ligand"]
    factor = engine.torsion_factor(outcome["rotatable_bonds"])
    for pose in outcome["poses"]:
        exact = engine.pair_score(receptor, pose["coords"], ligand) / factor
        assert pose["score_kcal_per_mol"] == pytest.approx(exact, abs=1e-3)


def test_every_result_carries_its_method_and_its_limits(pocket_and_ligand):
    receptor, _, _, _ = pocket_and_ligand
    outcome = engine.dock(receptor, ASPIRIN, (0, 0, 0), (18, 18, 18),
                          conformers=2, restarts=2)
    assert "Vina" in outcome["method"]
    limits = " ".join(outcome["limitations"]).lower()
    assert "not a binding free energy" in limits
    assert "benchmarked" in limits
    assert "rigid" in limits


def test_a_pose_in_its_own_pocket_survives_being_pushed(pocket_and_ligand):
    receptor, ligand, _, _ = pocket_and_ligand
    outcome = engine.dock(receptor, ASPIRIN, (0, 0, 0), (20, 20, 20),
                          conformers=6, restarts=8)
    report = engine.simulate_pose(outcome["poses"][0], receptor,
                                  outcome["atoms"]["ligand"],
                                  outcome["grids"], perturbations=15)
    assert report["fraction_returned"] > 0.5
    assert report["returned_within_1A"] <= report["perturbations"]
    assert "not molecular dynamics" in " ".join(report["limitations"]).lower()


def test_the_monte_carlo_run_reports_what_it_actually_did(pocket_and_ligand):
    receptor, _, _, _ = pocket_and_ligand
    outcome = engine.dock(receptor, ASPIRIN, (0, 0, 0), (20, 20, 20),
                          conformers=4, restarts=6)
    seen = []
    report = engine.mc_simulation(
        outcome["poses"][0], outcome["atoms"]["ligand"], outcome["grids"],
        steps=2000, record_every=25, on_frame=lambda info: seen.append(info))
    assert report["steps_run"] == 2000
    assert report["frames_recorded"] == 80 == len(seen)
    assert 0.0 <= report["acceptance_rate"] <= 1.0
    assert len(report["trace"]["step"]) == report["frames_recorded"]
    # reported rounded to 5 decimals, so compare at that precision
    assert report["kT_kcal_per_mol"] == pytest.approx(0.0019872041 * 300, abs=1e-5)
    assert "steps are not time" in " ".join(report["limitations"]).lower()


def test_a_monte_carlo_run_can_be_stopped(pocket_and_ligand):
    receptor, _, _, _ = pocket_and_ligand
    outcome = engine.dock(receptor, ASPIRIN, (0, 0, 0), (18, 18, 18),
                          conformers=2, restarts=2)
    report = engine.mc_simulation(
        outcome["poses"][0], outcome["atoms"]["ligand"], outcome["grids"],
        steps=100000, record_every=10,
        should_stop=lambda: True)
    assert report["steps_run"] <= 2


def test_a_search_can_be_stopped(pocket_and_ligand):
    receptor, _, _, _ = pocket_and_ligand
    outcome = engine.dock(receptor, ASPIRIN, (0, 0, 0), (18, 18, 18),
                          conformers=4, restarts=4, should_stop=lambda: True)
    assert outcome["stopped"] is True
    assert outcome["poses"] == []


def test_a_pose_written_as_pdb_can_be_read_back(pocket_and_ligand):
    receptor, _, _, _ = pocket_and_ligand
    outcome = engine.dock(receptor, ASPIRIN, (0, 0, 0), (18, 18, 18),
                          conformers=3, restarts=4)
    pose = outcome["poses"][0]
    text = engine.pose_pdb(pose, outcome["atoms"]["ligand"])
    assert "NOT A BINDING FREE ENERGY" in text
    read_back = engine.read_receptor(text, keep_hetatm=True)
    assert len(read_back) == len(pose["coords"])
    assert np.allclose(read_back.coords, pose["coords"], atol=1e-3)


def test_receptor_reading_leaves_out_hydrogens_and_waters():
    text = "\n".join([
        "ATOM      1  N   ALA A   1       0.000   0.000   0.000  1.00 20.00           N",
        "ATOM      2  CA  ALA A   1       1.500   0.000   0.000  1.00 20.00           C",
        "ATOM      3  C   ALA A   1       2.000   1.000   0.000  1.00 20.00           C",
        "ATOM      4  O   ALA A   1       3.000   1.000   0.000  1.00 20.00           O",
        "ATOM      5  H   ALA A   1       0.500   0.500   0.000  1.00 20.00           H",
        "HETATM    6  O   HOH A   2       9.000   9.000   9.000  1.00 20.00           O",
        "END"])
    atoms = engine.read_receptor(text)
    assert len(atoms) == 4                       # no hydrogen, no water
    assert atoms.donor[0] and not atoms.acceptor[0]        # backbone N donates
    assert atoms.acceptor[3] and not atoms.donor[3]        # carbonyl O accepts
    assert atoms.hydrophobic[1]                            # CA is hydrophobic
    assert not atoms.hydrophobic[2]                        # carbonyl C is not
    with_water = engine.read_receptor(text, keep_waters=True)
    assert len(with_water) == 5


def test_a_receptor_with_no_atoms_is_refused():
    with pytest.raises(ValueError, match="No heavy atoms"):
        engine.read_receptor("REMARK nothing here\nEND\n")


def test_nonsense_in_place_of_a_ligand_is_refused():
    with pytest.raises(ValueError):
        engine.ligand_conformers("this is not a molecule", conformers=2)


def test_leaving_the_box_is_penalised(pocket_and_ligand):
    receptor, ligand, _, truth = pocket_and_ligand
    grids = engine.Grids(receptor, (0, 0, 0), (16, 16, 16), spacing=0.5)
    grids.prepare(ligand)
    inside = grids.score(engine.place(truth, np.zeros(6), (0, 0, 0)), ligand)
    far = grids.score(engine.place(truth, np.array([80.0, 0, 0, 0, 0, 0]),
                                   (0, 0, 0)), ligand)
    assert far > inside
    assert far == pytest.approx(25.0 * len(ligand))


def test_a_result_carries_the_paper_its_score_comes_from(pocket_and_ligand):
    """A number from a published function must say which publication."""
    receptor, _, _, _ = pocket_and_ligand
    outcome = engine.dock(receptor, ASPIRIN, (0, 0, 0), (18, 18, 18),
                          conformers=2, restarts=2)
    citation = outcome["reference"]
    assert citation["doi"] == "10.1002/jcc.21334"
    assert citation["year"] == 2010
    assert "Trott" in citation["authors"]
    # and it is the one the rest of the application already records, not a
    # second copy typed out here
    from biointel import core_docking
    assert citation == core_docking.VINA_REFERENCE
