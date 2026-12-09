"""The chemistry has to be reachable from the window, not only from the API.

These tests build the real docking panel and drive the controls a user would
press, because a module nothing on screen calls is not a feature.
"""
import pytest

import interaction_fixture as fixture

from biointel import core_ensemble_docking as ensemble


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    pytest.importorskip("rdkit")
    return fixture.write(tmp_path_factory.mktemp("tab_fixture"))


@pytest.fixture
def panel(qapp):
    from biointel.mod_docking import DockingPanel
    return DockingPanel()


def test_the_tab_exists_and_is_next_to_docking(panel):
    """It has to sit with the docking tabs, not be buried at the end.

    The exact position is not the point and moved when Staged precision was
    added between them, so this checks what was meant: the chemistry tab is
    among the first few, where someone who has just docked will find it.
    """
    labels = [panel.tabs.tabText(i) for i in range(panel.tabs.count())]
    assert "Interaction chemistry" in labels
    assert labels.index("Interaction chemistry") <= labels.index("Dock") + 2


def test_the_controls_are_wired_to_something(panel):
    for button in (panel.btn_chem_run, panel.btn_chem_check, panel.btn_chem_save):
        # Qt counts connections by the signal's C++ signature.
        assert button.receivers("2clicked()") > 0, button.text()
    # The two that need a result start disabled, so nothing can be pressed
    # before there is anything to act on.
    assert panel.btn_chem_run.isEnabled()
    assert not panel.btn_chem_check.isEnabled()
    assert not panel.btn_chem_save.isEnabled()


def test_the_pose_file_box_follows_the_source_choice(panel):
    panel.chem_source.setCurrentIndex(0)
    assert not panel.chem_pose_path.isEnabled()
    panel.chem_source.setCurrentIndex(1)
    assert panel.chem_pose_path.isEnabled()
    assert panel.chem_pose_browse.isEnabled()


def test_missing_inputs_are_explained_rather_than_crashing(panel):
    panel.rec_path.setText("")
    with pytest.raises(ValueError) as problem:
        panel._chem_inputs()
    assert "receptor" in str(problem.value).lower()


def test_profiling_a_pose_file_fills_the_table(panel, built):
    panel.rec_path.setText(built["protein"])
    panel.chem_source.setCurrentIndex(1)
    panel.chem_pose_path.setText(built["ligand"])
    panel.chem_smiles.setText(built["smiles"])
    receptor, pose, smiles, what = panel._chem_inputs()
    from biointel import core_interaction_chemistry as chem
    report = chem.interactions(receptor, pose, ligand_smiles=smiles)
    panel._interaction_chemistry_done({
        "report": report, "what": what, "receptor": receptor, "pose": pose,
        "smiles": smiles, "complex": chem.complex_pdb(receptor, pose)})
    assert panel.chem_table.rowCount() == report["interaction_count"]
    kinds = {panel.chem_table.item(row, 0).text()
             for row in range(panel.chem_table.rowCount())}
    assert "salt bridge" in kinds and "pi stacking" in kinds
    assert panel.btn_chem_check.isEnabled()
    assert panel.btn_chem_save.isEnabled()


def test_both_sides_of_every_row_name_their_atoms(panel, built):
    from biointel import core_interaction_chemistry as chem
    report = chem.interactions(built["protein"], built["ligand"],
                               ligand_smiles=built["smiles"])
    for record in report["interactions"]:
        protein_atoms, ligand_atoms = panel._chem_atom_columns(record)
        assert protein_atoms, record
        assert ligand_atoms, record


def test_the_ensemble_tab_asks_for_the_bond_orders_it_needs(panel):
    assert panel.ensemble_smiles.placeholderText()
    assert "bond order" in panel.ensemble_smiles.toolTip().lower()
    assert panel.ensemble_ph.value() == pytest.approx(7.4)


def test_the_fingerprint_confirms_what_distance_only_guesses(built, tmp_path):
    """The same pose, typed two ways: the distance pass proposes candidates,
    the chemistry pass keeps only the ones whose geometry holds up."""
    pose = tmp_path / "pose.pdbqt"
    lines = ["MODEL 1"]
    for line in open(built["ligand"], encoding="utf-8").read().splitlines():
        if line.startswith("HETATM"):
            element = line[76:78].strip()
            lines.append(line[:70] + f"    {('NA' if element == 'N' else element):<2s}")
    pose.write_text("\n".join(lines) + "\nENDMDL\n", encoding="utf-8")

    candidates = ensemble.interaction_fingerprint(
        built["protein"], str(pose), str(tmp_path / "a"), chemistry=False)
    assert candidates["interaction_typing"] == "distance candidates only"
    assert candidates["counts"]["hydrophobic_contact_candidates"] == 2

    typed = ensemble.interaction_fingerprint(
        built["protein"], str(pose), str(tmp_path / "b"),
        ligand_smiles=built["smiles"])
    assert typed["interaction_typing"] == "chemistry-aware"
    assert typed["counts"]["hydrophobic_confirmed"] == 1
    assert typed["counts"]["salt_bridge_confirmed"] == 1
    rows = {f"{r['resname']}{r['residue']}": r for r in typed["interactions"]}
    assert rows["SER65"]["hbond_confirmed"] is True
    assert rows["SER65"]["hbond_angle_deg"] > 130
    assert rows["PHE45"]["stacking_offset_A"] == pytest.approx(0.0, abs=0.2)


def test_a_pose_the_chemistry_cannot_type_is_reported_as_untyped(built, tmp_path):
    pose = tmp_path / "pose.pdbqt"
    pose.write_text("MODEL 1\n" + "\n".join(
        line for line in open(built["ligand"], encoding="utf-8").read().splitlines()
        if line.startswith("HETATM")) + "\nENDMDL\n", encoding="utf-8")
    result = ensemble.interaction_fingerprint(
        built["protein"], str(pose), str(tmp_path / "c"),
        ligand_smiles="CCO")          # deliberately the wrong molecule
    assert result["interaction_typing"] == "distance candidates only"
    assert result["chemistry_error"]
    assert "not resolved" in result["method"]
    assert all(row["interaction_typing"] == "distance candidate"
               for row in result["interactions"])


def test_autodock_atom_types_survive_the_conversion(tmp_path):
    """An "OA" in a PDBQT is an oxygen. Read as a plain PDB it is an unknown
    element, and every oxygen acceptor in the ligand disappears."""
    pose = tmp_path / "p.pdbqt"
    pose.write_text(
        "ATOM      1  O1  LIG L   1       1.000   2.000   3.000  1.00  0.00"
        "    -0.300 OA\n", encoding="utf-8")
    block = ensemble.pdbqt_to_pdb_block(str(pose))
    assert block.splitlines()[0].rstrip().endswith(" O")
