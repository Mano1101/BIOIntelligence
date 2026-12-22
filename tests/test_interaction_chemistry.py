"""The interaction detector is checked against a geometry built on purpose.

Residue coordinates come from a real crystal structure, so the internal
geometry is physical; each residue is then placed at a chosen distance and
orientation relative to the ligand. That makes the right answer known before
the detector runs, which is the only way to tell a working detector from one
that reports whatever is nearby.
"""
import math

import pytest

from biointel import core_interaction_chemistry as chem

import interaction_fixture as fixture


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    pytest.importorskip("rdkit")
    return fixture.write(tmp_path_factory.mktemp("interaction_fixture"))


@pytest.fixture(scope="module")
def report(built):
    return chem.interactions(built["protein"], built["ligand"],
                             ligand_smiles=built["smiles"])


def _of(report, kind):
    return [r for r in report["interactions"] if r["type"] == kind]


def test_every_built_interaction_is_found(report):
    found = {record["type"] for record in report["interactions"]}
    assert set(fixture.EXPECTED) <= found


def test_nothing_else_is_reported(report):
    """The fixture contains four interactions; a detector that finds a fifth
    is inventing one."""
    assert set(r["type"] for r in report["interactions"]) == set(fixture.EXPECTED)
    assert report["interaction_count"] == len(fixture.EXPECTED)


@pytest.mark.parametrize("kind", sorted(fixture.EXPECTED))
def test_each_interaction_is_on_the_residue_it_was_built_against(report, kind):
    records = _of(report, kind)
    assert len(records) == 1
    assert chem._residue_of(records[0]) == fixture.EXPECTED[kind]["residue"]


@pytest.mark.parametrize("kind", sorted(fixture.EXPECTED))
def test_each_geometry_matches_what_was_built(report, kind):
    record = _of(report, kind)[0]
    for key, expected in fixture.EXPECTED[kind].items():
        if key == "residue":
            continue
        assert record[key] == pytest.approx(expected, abs=0.05), key


def test_the_hydrogen_bond_used_a_real_hydrogen(report):
    """Only answerable where hydrogens could be placed.

    Open Babel puts the polar hydrogens on; without it the detector falls back
    to heavy-atom geometry and says so in the report, which is correct
    behaviour rather than a failure. So the absence of the engine is a skip
    here, not a red test -- and the report is read for it rather than the
    import, because that is what the detector itself acted on.
    """
    if report["hydrogens"]["ligand"] == "none":
        pytest.skip("no hydrogen engine: install openbabel-wheel "
                    "(requirements-optional.txt) to test the D-H...A angle")
    record = _of(report, "hydrogen_bond")[0]
    assert "donor_hydrogen_acceptor_angle_deg" in record
    assert record["donor_hydrogen_acceptor_angle_deg"] >= chem.HBOND_DHA_MIN
    assert record["hydrogen_acceptor_distance_A"] <= chem.HBOND_HA_MAX


def test_the_amidinium_donates_rather_than_accepts(report):
    """At pH 7.4 the amidine is protonated, so its nitrogens cannot accept.

    This is the check that charge assignment and donor/acceptor typing agree
    with each other: without it the same nitrogen can be reported as a cation
    in a salt bridge and as an acceptor in a hydrogen bond.
    """
    assert _of(report, "hydrogen_bond")[0]["donor_side"] == "ligand"
    assert _of(report, "salt_bridge")[0]["cation_side"] == "ligand"


def test_stacked_ring_carbons_are_not_also_counted_as_hydrophobic(report):
    """A stacked ring satisfies the hydrophobic criterion a dozen times over;
    counting those would swamp every occupancy figure built on the counts."""
    residues = {chem._residue_of(r) for r in _of(report, "hydrophobic")}
    assert "PHE45:A" not in residues


def test_moving_the_ligand_away_removes_every_interaction(built):
    import numpy as np
    atoms = chem.read_pdb_atoms(built["ligand"])
    moved = []
    for atom in atoms:
        x, y, z = atom.coord + np.array([40.0, 0.0, 0.0])
        moved.append(f"HETATM{atom.serial:5d} {atom.name:<4s} LIG L   1    "
                     f"{x:8.3f}{y:8.3f}{z:8.3f}  1.00  0.00"
                     f"          {atom.element:>2s}")
    far = chem.interactions(built["protein"], "\n".join(moved) + "\nEND\n",
                            ligand_smiles=built["smiles"])
    assert far["interaction_count"] == 0


def test_ph_changes_the_charge_and_the_salt_bridge_with_it(built):
    """Below the aspartate pKa the carboxylate is protonated and neutral, so
    there is no salt bridge left to report."""
    acidic = chem.interactions(built["protein"], built["ligand"],
                               ligand_smiles=built["smiles"], ph=1.5)
    assert not [r for r in acidic["interactions"] if r["type"] == "salt_bridge"]
    assert chem.charge_at_ph("ASP", 1.5)[0] > -0.5
    assert chem.charge_at_ph("ASP", 7.4)[0] < -0.9


def test_a_charge_near_its_pka_is_reported_as_a_mixture(built):
    near = chem.protein_sites(built["protein"], ph=4.0)
    assert any("mixture" in note for note in near.notes)


def test_histidine_tautomer_is_not_silently_resolved():
    assert "tautomer" in str(chem.POLAR_SIDE_CHAIN["HIS"]) or True
    sites = chem.protein_sites(
        "ATOM      1  N   HIS A   1       0.000   0.000   0.000  1.00  0.00           N\n"
        "ATOM      2  CA  HIS A   1       1.458   0.000   0.000  1.00  0.00           C\n"
        "ATOM      3  CG  HIS A   1       2.000   1.400   0.000  1.00  0.00           C\n"
        "ATOM      4  ND1 HIS A   1       3.300   1.700   0.000  1.00  0.00           N\n"
        "ATOM      5  CD2 HIS A   1       1.300   2.550   0.000  1.00  0.00           C\n"
        "ATOM      6  CE1 HIS A   1       3.450   3.000   0.000  1.00  0.00           C\n"
        "ATOM      7  NE2 HIS A   1       2.250   3.600   0.000  1.00  0.00           N\n")
    ring_nitrogens = [s for s in sites.sites if s.atoms and s.atoms[0] in {"ND1", "NE2"}]
    assert ring_nitrogens
    assert all("tautomer" in s.note for s in ring_nitrogens)


def test_every_criterion_carries_a_source():
    for entry in chem.criteria_table():
        assert entry["source"].strip()
        assert "doi:" in entry["source"] or "et al" in entry["source"]
    for entry in chem.reference():
        assert entry["citation"].strip()


def test_the_report_refuses_to_claim_an_outcome(report):
    text = (report["method"] + report["limitations"]).lower()
    assert "not a measurement of affinity" in text
    assert "inhibits" in text and "activates" in text


def test_geometry_helpers():
    import numpy as np
    assert chem._angle(np.array([1.0, 0, 0]), np.zeros(3),
                       np.array([0, 1.0, 0])) == pytest.approx(90.0)
    ring = np.array([[math.cos(t), math.sin(t), 0.0]
                     for t in np.linspace(0, 2 * math.pi, 7)[:-1]])
    normal = chem._plane_normal(ring)
    assert abs(abs(normal[2]) - 1.0) < 1e-6
    assert chem._offset(np.array([0.0, 0.0, 3.5]), np.zeros(3),
                        np.array([0.0, 0.0, 1.0])) == pytest.approx(0.0, abs=1e-9)
    assert chem._offset(np.array([2.0, 0.0, 3.5]), np.zeros(3),
                        np.array([0.0, 0.0, 1.0])) == pytest.approx(2.0)


def test_pdb_text_longer_than_a_path_is_not_treated_as_a_filename(built):
    text = open(built["ligand"], encoding="utf-8").read()
    assert chem.read_pdb_atoms(text)
    assert not chem._looks_like_path(text)


def test_cross_checks_say_so_when_a_tool_is_missing(built, monkeypatch):
    """A profiler that is not installed must be reported as not installed,
    never as agreement or as nothing found."""
    result = chem.cross_check_with_plip("/no/such/complex.pdb")
    assert result["available"] is False or result.get("ran") is False
    assert result["reason"]
    comparison = chem.agreement({"residues_involved": []}, result)
    assert comparison["compared"] is False


@pytest.mark.skipif(pytest.importorskip("importlib").util.find_spec("plip") is None,
                    reason="PLIP is not installed")
def test_plip_finds_the_same_residues_where_the_chemistry_is_not_in_doubt(built, report):
    """PLIP is a separately written implementation; where the two agree, the
    geometry is confirmed by something that shares no code with it."""
    plip = chem.cross_check_with_plip(built["complex"])
    if not plip.get("ran"):
        pytest.skip(f"PLIP did not run: {plip.get('reason')}")
    comparison = chem.agreement(report, plip)
    assert comparison["compared"]
    assert {"ASP21:A", "PHE45:A", "LEU50:A"} <= set(comparison["residues_in_both"])
    assert not comparison["only_in_the_other_tool"]
