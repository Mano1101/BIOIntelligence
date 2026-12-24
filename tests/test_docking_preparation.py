"""Getting to a docking run, and reading what comes back.

The docking module was a Vina wrapper that assumed two things the user
usually does not have: receptor and ligand already in PDBQT, and the box
already placed. Those two assumptions are most of the difficulty of docking,
so they are what these tests cover, along with the thing that matters more
than either -- that a Vina affinity is a scoring-function value and not a
measured binding energy, and that every function saying otherwise would be
misleading.
"""
import os
import re
import shutil
import subprocess

import pytest

from biointel import core_docking as dock


# A receptor with two chains, a bound ligand away from the protein centre,
# and some water, so box placement has something to get wrong.
def _atom(serial, name, resname, chain, resnum, x, y, z, record="ATOM", element=None):
    element = element or name[0]
    # Real PDB columns: 13-16 atom name, 17 altLoc, 18-20 resName, 22 chain,
    # 23-26 resSeq, 31-54 coordinates. Getting this wrong by one column is
    # what a parser is read against, so the fixture has to be right.
    return (f"{record:<6s}{serial:5d} {name:<4s} {resname:>3s} {chain}{resnum:4d}    "
            f"{x:8.3f}{y:8.3f}{z:8.3f}  1.00 20.00          {element:>2s}\n")


@pytest.fixture(scope="module")
def receptor(tmp_path_factory):
    path = tmp_path_factory.mktemp("dock") / "receptor.pdb"
    lines, serial = [], 1
    # Chain A: residues 1-20 along x, y = z = 0
    for residue in range(1, 21):
        for name, dy in (("N", 0.0), ("CA", 1.0), ("C", 2.0), ("O", 2.5)):
            lines.append(_atom(serial, name, "ALA", "A", residue,
                               residue * 3.0, dy, 0.0))
            serial += 1
    # Chain B: a second copy, offset in z
    for residue in range(1, 11):
        for name, dy in (("N", 0.0), ("CA", 1.0)):
            lines.append(_atom(serial, name, "GLY", "B", residue,
                               residue * 3.0, dy, 20.0))
            serial += 1
    # A bound ligand sitting next to chain A residues 9-11
    for i, (dx, dy, dz) in enumerate(
            [(0, 0, 0), (1.5, 0, 0), (0, 1.5, 0), (0, 0, 1.5),
             (1.5, 1.5, 0), (1.5, 0, 1.5), (0, 1.5, 1.5), (1.5, 1.5, 1.5)]):
        lines.append(_atom(serial, f"C{i}", "LIG", "A", 301,
                           30.0 + dx, 3.0 + dy, 1.0 + dz, record="HETATM", element="C"))
        serial += 1
    # Water, which must not be taken for a site
    for i in range(5):
        lines.append(_atom(serial, "O", "HOH", "A", 400 + i,
                           5.0 + i, 9.0, 9.0, record="HETATM", element="O"))
        serial += 1
    lines.append("END\n")
    path.write_text("".join(lines), encoding="utf-8")
    return str(path)


# -- finding somewhere to put the box ---------------------------------------

def test_the_bound_ligand_is_found(receptor):
    found = dock.ligand_residues(receptor)
    names = [r["residue_name"] for r in found]
    assert "LIG" in names


def test_water_is_flagged_rather_than_offered_as_a_site(receptor):
    found = {r["residue_name"]: r for r in dock.ligand_residues(receptor)}
    assert found["LIG"]["likely_solvent_or_additive"] is False
    if "HOH" in found:
        assert found["HOH"]["likely_solvent_or_additive"] is True


def test_the_real_ligand_is_listed_before_solvent(receptor):
    found = dock.ligand_residues(receptor)
    assert found[0]["residue_name"] == "LIG"


# -- placing the box --------------------------------------------------------

def test_a_box_on_the_bound_ligand_is_centred_on_it(receptor):
    box = dock.box_from_ligand(receptor, "LIG", padding=5.0)
    assert box["centre"] == pytest.approx((30.75, 3.75, 1.75), abs=0.01)
    # the ligand spans 1.5 Å in each direction, plus 5 Å padding on both sides
    assert box["size"] == pytest.approx((11.5, 11.5, 11.5), abs=0.01)
    assert box["atom_count"] == 8


def test_padding_widens_the_box_on_both_sides(receptor):
    narrow = dock.box_from_ligand(receptor, "LIG", padding=2.0)
    wide = dock.box_from_ligand(receptor, "LIG", padding=8.0)
    for i in range(3):
        assert wide["size"][i] - narrow["size"][i] == pytest.approx(12.0, abs=0.01)
    assert wide["centre"] == narrow["centre"], "padding must not move the centre"


def test_asking_for_a_ligand_that_is_not_there_lists_what_is(receptor):
    with pytest.raises(ValueError, match="LIG"):
        dock.box_from_ligand(receptor, "ATP")


def test_an_empty_ligand_name_is_refused(receptor):
    with pytest.raises(ValueError):
        dock.box_from_ligand(receptor, "   ")


def test_a_box_on_named_residues_spans_them(receptor):
    box = dock.box_from_residues(receptor, [9, 10, 11], chain="A", padding=4.0)
    assert box["residues_matched"] == ["9", "10", "11"]
    assert box["residues_not_found"] == []
    assert box["centre"][0] == pytest.approx(30.0, abs=0.01)


def test_residues_that_are_missing_are_reported_not_ignored(receptor):
    """A silently dropped residue moves the box."""
    box = dock.box_from_residues(receptor, [9, 10, 999], chain="A")
    assert box["residues_not_found"] == ["999"]
    assert "999" in box["limitations"]


def test_residues_in_the_wrong_chain_do_not_match(receptor):
    with pytest.raises(ValueError):
        dock.box_from_residues(receptor, [15, 16, 17], chain="B")


def test_no_residues_at_all_is_refused(receptor):
    with pytest.raises(ValueError):
        dock.box_from_residues(receptor, [])


def test_a_whole_protein_box_covers_both_chains(receptor):
    box = dock.box_whole_protein(receptor)
    assert box["centre"][2] == pytest.approx(10.0, abs=0.5), \
        "chain B, offset in z, was not included"
    assert box["fits_vina_limit"] is True


def test_blind_docking_says_it_is_less_reliable(receptor):
    assert "less reliable" in dock.box_whole_protein(receptor)["limitations"]


def test_a_protein_too_large_for_vina_is_flagged(tmp_path):
    path = tmp_path / "big.pdb"
    path.write_text(_atom(1, "CA", "ALA", "A", 1, 0, 0, 0)
                    + _atom(2, "CA", "ALA", "A", 2, 200, 0, 0) + "END\n", encoding="utf-8")
    box = dock.box_whole_protein(str(path))
    assert box["fits_vina_limit"] is False
    assert "126" in box["limitations"]


@pytest.mark.parametrize("placer,args", [
    (dock.box_from_ligand, ("LIG",)),
    (dock.box_whole_protein, ()),
])
def test_every_box_passes_vinas_own_validation(receptor, placer, args):
    box = placer(receptor, *args)
    dock.validate_box(box["centre"], box["size"])


def test_a_single_atom_does_not_give_a_box_with_no_depth(tmp_path):
    """Vina rejects a zero dimension; a degenerate selection must still work."""
    path = tmp_path / "one.pdb"
    path.write_text(_atom(1, "C1", "LIG", "A", 1, 1, 2, 3, record="HETATM") + "END\n", encoding="utf-8")
    box = dock.box_from_ligand(str(path), "LIG", padding=3.0)
    assert all(s > 0 for s in box["size"])
    dock.validate_box(box["centre"], box["size"])


# -- preparing the files ----------------------------------------------------

HAVE_OBABEL = shutil.which("obabel") is not None


def test_a_missing_structure_is_refused_before_anything_runs(tmp_path):
    with pytest.raises(FileNotFoundError):
        dock.prepare_pdbqt(str(tmp_path / "nope.pdb"), str(tmp_path / "o.pdbqt"),
                           is_receptor=True)


def test_a_missing_open_babel_says_what_to_install(receptor, tmp_path):
    with pytest.raises(RuntimeError, match="Open Babel"):
        dock.prepare_pdbqt(receptor, str(tmp_path / "o.pdbqt"),
                           is_receptor=True, obabel="definitely-not-a-program")


@pytest.mark.skipif(not HAVE_OBABEL, reason="Open Babel is not installed")
def test_a_receptor_converts_and_loses_its_waters(receptor, tmp_path):
    out = tmp_path / "receptor.pdbqt"
    report = dock.prepare_pdbqt(receptor, str(out), is_receptor=True)
    assert os.path.isfile(out)
    assert report["waters_removed"] == 5
    assert report["atom_count"] > 0
    assert len(report["sha256"]) == 64


@pytest.mark.skipif(not HAVE_OBABEL, reason="Open Babel is not installed")
def test_waters_can_be_kept_when_they_are_wanted(receptor, tmp_path):
    report = dock.prepare_pdbqt(receptor, str(tmp_path / "r.pdbqt"),
                                is_receptor=True, keep_waters=True)
    assert report["waters_removed"] == 0


def test_preparation_declares_that_protonation_is_assigned():
    """It changes the docking result, so it cannot be presented as a fact."""
    # Whitespace-normalised: the sentence is wrapped across lines in the source.
    prose = " ".join(dock.prepare_pdbqt.__doc__.split())
    assert "not a measurement" in prose
    assert "changes the docking" in prose


# -- reading the output -----------------------------------------------------

VINA_OUT = """MODEL 1
REMARK VINA RESULT:      -9.1      0.000      0.000
ATOM      1  C   UNL     1      30.100   3.200   1.100  0.00  0.00    +0.000 C
ATOM      2  C   UNL     1      31.300   3.900   1.800  0.00  0.00    +0.000 C
ENDMDL
MODEL 2
REMARK VINA RESULT:      -8.9      1.204      2.011
ATOM      1  C   UNL     1      30.400   3.500   1.400  0.00  0.00    +0.000 C
ENDMDL
MODEL 3
REMARK VINA RESULT:      -7.2      1.880      3.400
ATOM      1  C   UNL     1      12.000  40.000  40.000  0.00  0.00    +0.000 C
ENDMDL
"""


@pytest.fixture
def poses(tmp_path):
    path = tmp_path / "out.pdbqt"
    path.write_text(VINA_OUT, encoding="utf-8")
    return dock.read_poses(str(path))


def test_every_pose_is_read_with_its_score(poses):
    assert [p["mode"] for p in poses] == [1, 2, 3]
    assert [p["affinity_kcal_mol"] for p in poses] == [-9.1, -8.9, -7.2]
    assert poses[0]["rmsd_upper_A"] == 0.0
    assert len(poses[0]["atoms"]) == 2


def test_a_file_that_is_not_vina_output_is_refused(tmp_path):
    path = tmp_path / "nope.pdbqt"
    path.write_text("ATOM      1  C   UNL     1      0.0  0.0  0.0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="MODEL"):
        dock.read_poses(str(path))


def test_a_missing_output_file_is_refused(tmp_path):
    with pytest.raises(FileNotFoundError):
        dock.read_poses(str(tmp_path / "absent.pdbqt"))


# -- what the pose touches --------------------------------------------------

def test_contacts_find_the_residues_the_pose_sits_against(receptor, poses):
    contacts = dock.pose_contacts(receptor, poses[0], cutoff=4.0)
    numbers = {r["residue_number"] for r in contacts["residues"]}
    assert {"10", "11"} & numbers, f"expected residues near x=30; got {sorted(numbers)}"
    assert contacts["residue_count"] == len(contacts["residues"])


def test_a_pose_out_in_solvent_touches_nothing(receptor, poses):
    assert dock.pose_contacts(receptor, poses[2], cutoff=4.0)["residue_count"] == 0


def test_contacts_are_ordered_nearest_first(receptor, poses):
    distances = [r["closest_distance_A"]
                 for r in dock.pose_contacts(receptor, poses[0], cutoff=6.0)["residues"]]
    assert distances == sorted(distances)


def test_a_wider_cutoff_finds_at_least_as_many(receptor, poses):
    near = dock.pose_contacts(receptor, poses[0], cutoff=4.0)["residue_count"]
    far = dock.pose_contacts(receptor, poses[0], cutoff=8.0)["residue_count"]
    assert far >= near


@pytest.mark.parametrize("cutoff", [0, -1, 20])
def test_an_impossible_cutoff_is_refused(receptor, poses, cutoff):
    with pytest.raises(ValueError):
        dock.pose_contacts(receptor, poses[0], cutoff=cutoff)


def test_contacts_do_not_claim_to_be_interactions(receptor, poses):
    limitations = dock.pose_contacts(receptor, poses[0])["limitations"]
    assert "Proximity is not interaction" in limitations
    assert "hydrogen bonds" in limitations


# -- interpreting the score -------------------------------------------------

def test_the_best_pose_is_the_most_negative(poses):
    summary = dock.interpret_scores(poses)
    assert summary["best_affinity_kcal_mol"] == -9.1
    assert summary["best_mode"] == 1
    assert summary["score_spread_kcal_mol"] == pytest.approx(1.9, abs=1e-9)


def test_two_poses_within_noise_are_called_alternatives(poses):
    """-9.1 and -8.9 are 0.2 kcal/mol apart, which this function cannot separate."""
    notes = " ".join(dock.interpret_scores(poses)["notes"])
    assert "cannot meaningfully separate" in notes


def test_a_clear_winner_is_not_hedged(tmp_path):
    clear = VINA_OUT.replace("-8.9", "-5.1").replace("-7.2", "-4.0")
    path = tmp_path / "clear.pdbqt"
    path.write_text(clear, encoding="utf-8")
    notes = " ".join(dock.interpret_scores(dock.read_poses(str(path)))["notes"])
    assert "cannot meaningfully separate" not in notes


def test_the_score_is_never_presented_as_a_binding_energy(poses):
    limitations = dock.interpret_scores(poses)["limitations"]
    assert "not a measured binding free energy" in limitations
    assert "hypothesis to test at the bench" in limitations


def test_the_summary_cites_vina(poses):
    reference = dock.interpret_scores(poses)["reference"]
    assert reference["doi"] == "10.1002/jcc.21334"
    assert reference["year"] == 2010


def test_unscored_poses_are_refused_rather_than_summarised():
    with pytest.raises(ValueError):
        dock.interpret_scores([{"mode": 1, "affinity_kcal_mol": None, "atoms": []}])


# -- ranking several ligands ------------------------------------------------

def test_ligands_are_ordered_by_their_best_pose():
    ranked = dock.rank_ligands({
        "ligand_a": [{"affinity_kcal_mol": -7.0}, {"affinity_kcal_mol": -6.0}],
        "ligand_b": [{"affinity_kcal_mol": -9.5}],
        "ligand_c": [{"affinity_kcal_mol": -8.1}],
    })
    assert [r["ligand"] for r in ranked["ranked"]] == ["ligand_b", "ligand_c", "ligand_a"]
    assert [r["rank"] for r in ranked["ranked"]] == [1, 2, 3]


def test_ranking_states_that_it_is_the_weakest_use_of_a_docking_score():
    ranked = dock.rank_ligands({"a": [{"affinity_kcal_mol": -7.0}]})
    assert "weakest thing a docking score is used for" in ranked["limitations"]
    assert "larger ligands tend to score better" in ranked["limitations"]


def test_a_ligand_with_no_scored_pose_is_dropped_not_ranked_last():
    ranked = dock.rank_ligands({"good": [{"affinity_kcal_mol": -7.0}],
                                "failed": [{"affinity_kcal_mol": None}]})
    assert [r["ligand"] for r in ranked["ranked"]] == ["good"]


def test_nothing_to_rank_is_refused():
    with pytest.raises(ValueError):
        dock.rank_ligands({})
    with pytest.raises(ValueError):
        dock.rank_ligands({"a": [{"affinity_kcal_mol": None}]})


# -- the whole path, end to end ---------------------------------------------

def test_box_to_command_to_poses_to_contacts(receptor, tmp_path):
    """The route a user takes: find the site, place the box, build the run."""
    box = dock.box_from_ligand(receptor, "LIG", padding=5.0)
    out = tmp_path / "out.pdbqt"
    out.write_text(VINA_OUT, encoding="utf-8")
    ligand = tmp_path / "lig.pdbqt"
    ligand.write_text("ROOT\nATOM      1  C   UNL     1      0.0  0.0  0.0\nENDROOT\n", encoding="utf-8")
    command = dock.build_vina_command("vina", receptor, str(ligand), str(out),
                                      box["centre"], box["size"])
    assert "--center_x" in command and str(box["centre"][0]) in command
    poses = dock.read_poses(str(out))
    assert dock.interpret_scores(poses)["best_mode"] == 1
    assert dock.pose_contacts(receptor, poses[0])["residue_count"] > 0
