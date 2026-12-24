"""Ensemble reporting is checked against pose sets whose answer is arranged.

Poses are placed so the clustering, the cross-conformation consistency and
the occupancy are all known before the code runs, including the cases the
report is supposed to refuse to call.
"""
import numpy as np
import pytest

from biointel import core_ensemble_intelligence as ei

import interaction_fixture as fixture


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    pytest.importorskip("rdkit")
    return fixture.write(tmp_path_factory.mktemp("ensemble_fixture"))


@pytest.fixture(scope="module")
def base(built):
    return ei.read_pose_models(open(built["ligand"], encoding="utf-8").read(),
                               model="modelA")[0]


def _moved(base, delta, model, name, score=None):
    return ei.Pose(model, name, base.coords + np.asarray(delta, dtype=float),
                   score=score, elements=list(base.elements))


@pytest.fixture
def poses(base):
    return [
        ei.Pose("modelA", "modelA:pose1", base.coords.copy(), score=-8.4,
                elements=list(base.elements)),
        _moved(base, (0.4, 0.1, 0.0), "modelA", "modelA:pose2", -7.9),
        _moved(base, (0.2, 0.0, 0.1), "modelB", "modelB:pose1", -8.1),
        _moved(base, (7.0, 0.0, 0.0), "modelC", "modelC:pose1", -5.2),
    ]


def test_nearby_poses_cluster_and_a_distant_one_does_not(poses):
    result = ei.cluster_poses(poses)
    assert result["cluster_count"] == 2
    first = result["clusters"][0]
    assert first["pose_count"] == 3
    assert first["models"] == ["modelA", "modelB"]
    assert first["max_within_cluster_rmsd_A"] <= result["rmsd_cutoff_A"]
    assert result["clusters"][1]["pose_count"] == 1
    assert result["clusters"][1]["models"] == ["modelC"]


def test_a_mode_seen_in_two_conformations_is_marked_reproduced(poses):
    consistency = ei.binding_mode_consistency(ei.cluster_poses(poses),
                                              model_count=3)
    assert consistency["reproduced_mode_count"] == 1
    assert consistency["single_model_mode_count"] == 1
    reproduced = [m for m in consistency["modes"] if m["reproduced_across_models"]]
    assert reproduced[0]["models_represented"] == 2
    assert reproduced[0]["model_fraction"] == pytest.approx(2 / 3, abs=0.01)


def test_clustering_does_not_chain_through_a_string_of_near_neighbours(base):
    """Six poses, each 1.5 A from the next, span 7.5 A end to end. Single
    linkage would call that one binding mode; average linkage does not."""
    chain = [_moved(base, (1.5 * step, 0.0, 0.0), "modelA", f"p{step}")
             for step in range(6)]
    result = ei.cluster_poses(chain, cutoff=2.0)
    assert result["cluster_count"] > 1


def test_symmetry_correction_recognises_a_flipped_ring():
    rdkit = pytest.importorskip("rdkit")
    from rdkit import Chem
    from rdkit.Chem import AllChem

    mol = Chem.AddHs(Chem.MolFromSmiles("Cc1ccccc1"))
    AllChem.EmbedMolecule(mol, randomSeed=7)
    AllChem.MMFFOptimizeMolecule(mol)
    mol = Chem.RemoveHs(mol)
    positions = mol.GetConformer().GetPositions()
    distances = Chem.GetDistanceMatrix(mol)
    ipso = next(a.GetIdx() for a in mol.GetAtoms() if a.GetIsAromatic()
                and any(n.GetSymbol() == "C" and not n.GetIsAromatic()
                        for n in a.GetNeighbors()))
    para = max((i for i in range(mol.GetNumAtoms())
                if mol.GetAtomWithIdx(i).GetIsAromatic()),
               key=lambda i: distances[ipso][i])
    axis = positions[para] - positions[ipso]
    axis = axis / np.linalg.norm(axis)
    origin = positions[ipso]

    def turn(vector):
        return (-vector + 2.0 * axis * float(np.dot(axis, vector)))

    flipped = np.array([origin + turn(p - origin) for p in positions])
    elements = [a.GetSymbol() for a in mol.GetAtoms()]
    first = ei.Pose("m", "upright", positions.copy(), elements=elements)
    second = ei.Pose("m", "flipped", flipped, elements=elements)
    template = Chem.MolFromSmiles("Cc1ccccc1")
    assert ei.pose_rmsd(first, second) > 1.0
    assert ei.pose_rmsd(first, second, template=template) < 0.2


def test_poses_of_different_molecules_are_refused(base):
    other = ei.Pose("modelA", "short", base.coords[:4].copy(),
                    elements=list(base.elements[:4]))
    with pytest.raises(ValueError) as problem:
        ei.pose_rmsd(base, other)
    assert "same ligand" in str(problem.value)


def test_scores_are_described_and_not_weighted(poses):
    distribution = ei.score_distribution(poses)
    assert distribution["available"]
    assert distribution["best_overall"] == pytest.approx(-8.4)
    assert distribution["model_count"] == 3
    per_model = {row["model"]: row for row in distribution["per_model"]}
    assert per_model["modelA"]["best"] == pytest.approx(-8.4)
    assert per_model["modelA"]["pose_count"] == 2
    text = (distribution["method"] + distribution["limitations"]).lower()
    assert "not a free energy" in text
    assert "weighting" in text or "no weighting" in text


def test_a_close_run_thing_is_not_called_a_preference(poses):
    """modelA beats modelB by 0.3 kcal/mol, which docking cannot resolve."""
    preference = ei.conformational_preference(ei.score_distribution(poses))
    assert preference["preferred_model"] is None
    assert preference["gap_to_next_model"] == pytest.approx(0.3)
    assert "too close to call" in preference["reading"]


def test_a_clear_margin_is_called(base):
    poses = [ei.Pose("modelA", "a", base.coords.copy(), score=-9.8,
                     elements=list(base.elements)),
             _moved(base, (7.0, 0, 0), "modelB", "b", -6.1)]
    preference = ei.conformational_preference(ei.score_distribution(poses))
    assert preference["preferred_model"] == "modelA"
    assert preference["gap_to_next_model"] == pytest.approx(3.7)


def test_unscored_poses_do_not_become_a_distribution(base):
    distribution = ei.score_distribution(
        [ei.Pose("modelA", "a", base.coords.copy(), elements=list(base.elements))])
    assert distribution["available"] is False
    assert "no distribution" in distribution["reason"] or "score" in distribution["reason"]


def test_occupancy_counts_poses_and_conformations(built, poses, tmp_path):
    import shutil
    receptors = {}
    for model in ("modelA", "modelB", "modelC"):
        target = tmp_path / f"{model}.pdb"
        shutil.copy2(built["protein"], target)
        receptors[model] = str(target)
    report = ei.analyse(poses, receptors=receptors,
                        ligand_smiles=built["smiles"])
    occupancy = report["interaction_occupancy"]
    assert occupancy["available"]
    assert occupancy["pose_count"] == 4
    by_residue = {row["residue"]: row for row in occupancy["residues"]}
    # Three of the four poses sit in the built pocket; the fourth is 7 A away.
    assert by_residue["PHE45:A"]["poses_with_contact"] == 3
    assert by_residue["PHE45:A"]["occupancy"] == pytest.approx(0.75)
    assert "pi_stacking" in by_residue["PHE45:A"]["by_interaction_type"]
    assert by_residue["PHE45:A"]["core_contact"] is True


def test_the_whole_report_refuses_to_claim_an_outcome(built, poses, tmp_path):
    import shutil
    target = tmp_path / "modelA.pdb"
    shutil.copy2(built["protein"], target)
    report = ei.analyse(poses, receptors={"modelA": str(target)},
                        ligand_smiles=built["smiles"])
    joined = " ".join(report["summary"]).lower() + report["limitations"].lower()
    assert "inhibition" in joined or "inhibit" in joined
    assert "not a probability" in joined or "occupancy is not a probability" in joined
    assert report["interaction_occupancy"]["poses_not_analysed"]


def test_occupancy_needs_the_receptor_each_pose_was_docked_into(poses):
    report = ei.analyse(poses, receptors=None)
    assert report["interaction_occupancy"]["available"] is False
    assert "receptor" in report["interaction_occupancy"]["reason"]


def test_every_claim_carries_a_source():
    for entry in ei._reference():
        assert entry["citation"].strip()
        assert entry["what"].strip()


def test_pose_files_with_several_models_are_read_as_several_poses(built):
    text = open(built["ligand"], encoding="utf-8").read().replace("END\n", "")
    multi = f"MODEL 1\n{text}ENDMDL\nMODEL 2\n{text}ENDMDL\n"
    poses = ei.read_pose_models(multi, model="vina")
    assert len(poses) == 2
    assert poses[0].name == "vina:pose1"
    assert poses[0].heavy_atom_count == poses[1].heavy_atom_count
