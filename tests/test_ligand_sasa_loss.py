"""Protein-side surface burial on ligand binding, checked against geometry.

The structure used is 1UBQ with a single-atom hetero residue placed at a chosen
distance from a chosen atom, so the right answer is set by where the ligand is
put rather than by what the code returns. A ligand far away can occlude nothing;
a ligand pressed against the surface must occlude the residues it touches and
only those; and no residue can lose more area than it had.
"""
import pytest

from biointel import core_interactions as ci

PDB = "tests/data/1UBQ.pdb"


def _structure_with_ligand(tmp_path, offset_angstrom: float, element: str = "ZN"):
    """1UBQ plus one metal ion `offset` A outside its most exposed CB atom.

    The ion is placed along the outward direction — from the centre of mass
    through the anchor atom — so that it sits on the surface rather than inside
    the fold. Offsetting along a fixed axis instead would bury it in the core
    for some anchors, where it can occlude nothing because nothing there is
    exposed to begin with.
    """
    import numpy as np
    atoms, coords, anchor = [], [], None
    with open(PDB) as handle:
        for line in handle:
            if line.startswith("ATOM"):
                atoms.append(line.rstrip("\n"))
                xyz = (float(line[30:38]), float(line[38:46]), float(line[46:54]))
                coords.append(xyz)
                if anchor is None and line[12:16].strip() == "CB":
                    anchor = xyz
    assert anchor, "1UBQ must contain a CB atom to anchor the ligand against"
    centre = np.asarray(coords, dtype=float).mean(axis=0)
    outward = np.asarray(anchor, dtype=float) - centre
    outward /= np.linalg.norm(outward)
    x, y, z = np.asarray(anchor, dtype=float) + outward * offset_angstrom
    # PDB column layout: name 13-16, altLoc 17, resName 18-20, chain 22,
    # resSeq 23-26, iCode 27, coordinates from 31. One column out and the
    # chain id is read as a blank.
    het = ("HETATM" + f"{9999:5d}" + " " + f"{element:<4s}" + " "
           + f"{element:>3s}" + " " + "A" + f"{900:4d}" + " " + "   "
           + f"{x:8.3f}{y:8.3f}{z:8.3f}" + "  1.00  0.00" + " " * 10
           + f"{element:>2s}")
    path = tmp_path / f"ubq_lig_{offset_angstrom:g}.pdb"
    path.write_text("\n".join(atoms + [het]) + "\nEND\n", encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def _biopython():
    return pytest.importorskip("Bio.PDB")


def test_the_placed_ligand_is_found_in_the_inventory(_biopython, tmp_path):
    res = ci.list_ligand_residues(_structure_with_ligand(tmp_path, 3.0))
    names = [lig["residue_name"] for lig in res["ligands"]]
    assert "ZN" in names
    zn = next(lig for lig in res["ligands"] if lig["residue_name"] == "ZN")
    assert zn["chain"] == "A" and zn["residue_number"] == 900
    assert zn["heavy_atom_count"] == 1


def test_a_touching_ligand_buries_protein_surface(_biopython, tmp_path):
    res = ci.analyze_ligand_contacts(_structure_with_ligand(tmp_path, 3.0),
                                     "ZN", "A", 900, cutoff_angstrom=5.0)
    assert res["total_protein_sasa_loss_A2"] > 0.0
    assert res["protein_residue_contacts"], "a ligand 3 A from CB must contact something"
    assert any(c["protein_sasa_loss_A2"] > 0 for c in res["protein_residue_contacts"])


def test_a_distant_ligand_buries_nothing(_biopython, tmp_path):
    """Placed 60 A away the ion is outside the protein entirely."""
    res = ci.analyze_ligand_contacts(_structure_with_ligand(tmp_path, 60.0),
                                     "ZN", "A", 900, cutoff_angstrom=5.0)
    assert res["total_protein_sasa_loss_A2"] == pytest.approx(0.0, abs=1e-6)
    assert res["protein_residue_contacts"] == []


def test_a_closer_ligand_buries_more(_biopython, tmp_path):
    near = ci.analyze_ligand_contacts(_structure_with_ligand(tmp_path, 2.5),
                                      "ZN", "A", 900, cutoff_angstrom=6.0)
    far = ci.analyze_ligand_contacts(_structure_with_ligand(tmp_path, 6.0),
                                     "ZN", "A", 900, cutoff_angstrom=6.0)
    assert near["total_protein_sasa_loss_A2"] > far["total_protein_sasa_loss_A2"]


def test_no_residue_loses_more_area_than_it_had(_biopython, tmp_path):
    res = ci.analyze_ligand_contacts(_structure_with_ligand(tmp_path, 2.5),
                                     "ZN", "A", 900, cutoff_angstrom=8.0)
    for contact in res["protein_residue_contacts"]:
        assert contact["protein_sasa_loss_A2"] >= 0.0
        assert contact["protein_sasa_loss_A2"] <= contact["free_protein_sasa_A2"] + 1e-6
        assert contact["bound_protein_sasa_A2"] <= contact["free_protein_sasa_A2"] + 1e-6


def test_burial_only_happens_near_the_ligand(_biopython, tmp_path):
    """A single ion cannot occlude a residue it is nowhere near.

    One ion has a van der Waals radius under 1.5 A, so with a 1.4 A probe
    nothing beyond roughly 5 A of it can lose surface.
    """
    res = ci.analyze_ligand_contacts(_structure_with_ligand(tmp_path, 2.5),
                                     "ZN", "A", 900, cutoff_angstrom=12.0)
    losing = [c for c in res["protein_residue_contacts"] if c["protein_sasa_loss_A2"] > 0.01]
    assert losing, "something must be buried by a ligand 2.5 A from the surface"
    assert max(c["minimum_distance_angstrom"] for c in losing) < 8.0


def test_the_residue_losses_sum_to_the_reported_total(_biopython, tmp_path):
    res = ci.analyze_ligand_contacts(_structure_with_ligand(tmp_path, 2.5),
                                     "ZN", "A", 900, cutoff_angstrom=20.0)
    total = sum(c["protein_sasa_loss_A2"] for c in res["protein_residue_contacts"])
    assert total == pytest.approx(res["total_protein_sasa_loss_A2"], rel=1e-6, abs=1e-6)


def test_the_result_says_the_burial_is_geometric_only(_biopython, tmp_path):
    res = ci.analyze_ligand_contacts(_structure_with_ligand(tmp_path, 3.0),
                                     "ZN", "A", 900)
    assert "Shrake" in res["method"]
    low = res["limitations"].lower()
    assert "ligand-side" in low or "protein side" in low
    assert "energetic" in low or "energetics" in low


def test_an_absent_ligand_is_refused(_biopython, tmp_path):
    path = _structure_with_ligand(tmp_path, 3.0)
    with pytest.raises(ValueError):
        ci.analyze_ligand_contacts(path, "MG", "A", 900)
    with pytest.raises(ValueError):
        ci.analyze_ligand_contacts(path, "ZN", "B", 900)
    with pytest.raises(ValueError):
        ci.analyze_ligand_contacts(path, "ZN", "A", 901)


def test_an_out_of_range_cutoff_is_refused(_biopython, tmp_path):
    path = _structure_with_ligand(tmp_path, 3.0)
    for cutoff in (0.0, 25.0):
        with pytest.raises(ValueError):
            ci.analyze_ligand_contacts(path, "ZN", "A", 900, cutoff_angstrom=cutoff)


def test_a_structure_without_the_ligand_still_lists_nothing_rather_than_failing(_biopython):
    res = ci.list_ligand_residues(PDB)
    assert res["ligands"] == [], "1UBQ as deposited has no qualifying hetero residue"
