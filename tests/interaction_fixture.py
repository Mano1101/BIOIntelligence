"""Build a protein-ligand complex whose interactions are known by construction.

Residue coordinates are real (taken from the 1UBQ crystal structure, so bond
lengths and angles are physical); each residue is then moved as a rigid body
to a chosen place relative to the ligand. That makes the expected interaction
list known in advance, which is what a detector test needs. It is a geometric
fixture, not a result: nothing here says anything about any real complex.
"""
from __future__ import annotations
from pathlib import Path

import numpy as np
from rdkit import Chem
from rdkit.Chem import AllChem

UBQ = str(Path(__file__).resolve().parent / "data" / "1UBQ.pdb")


def residue_atoms(path, resname, resnum):
    out = []
    for line in open(path):
        if line.startswith("ATOM") and line[17:20].strip() == resname \
                and int(line[22:26]) == resnum and line[76:78].strip() != "H":
            out.append((line[12:16].strip(),
                        np.array([float(line[30:38]), float(line[38:46]),
                                  float(line[46:54])])))
    return out


def _rotation_to(a, b):
    """Rotation taking unit vector a onto unit vector b."""
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b)
    v = np.cross(a, b); c = float(np.dot(a, b))
    if np.linalg.norm(v) < 1e-8:
        return np.eye(3) if c > 0 else -np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k * (1.0 / (1.0 + c))


def place(atoms, anchor_names, target_point, align=None):
    """Move a residue so its anchor centroid lands on target_point.

    align, when given, is (local_vector_names, world_direction): the residue is
    first rotated so the vector between those two anchor atoms points along
    world_direction.
    """
    coords = {n: c.copy() for n, c in atoms}
    anchor = np.mean([coords[n] for n in anchor_names], axis=0)
    centred = {n: c - anchor for n, c in coords.items()}
    if align is not None:
        (from_name, to_name), direction = align
        local = centred[to_name] - centred[from_name]
        rotation = _rotation_to(local, np.asarray(direction, dtype=float))
        centred = {n: rotation @ c for n, c in centred.items()}
    return [(n, c + np.asarray(target_point, dtype=float)) for n, c in centred.items()]


def ring_frame(coords):
    arr = np.asarray(coords)
    centroid = arr.mean(axis=0)
    normal = np.linalg.svd(arr - centroid, full_matrices=False)[2][-1]
    return centroid, normal / np.linalg.norm(normal)


def build():
    ligand = Chem.AddHs(Chem.MolFromSmiles("NC(=N)c1ccccc1C"))
    AllChem.EmbedMolecule(ligand, randomSeed=20261125)
    AllChem.MMFFOptimizeMolecule(ligand)
    pos = ligand.GetConformer().GetPositions()

    ring = [a.GetIdx() for a in ligand.GetAtoms()
            if a.GetIsAromatic() and a.GetSymbol() == "C"]
    centroid, normal = ring_frame(pos[ring])
    amidine_c = next(a.GetIdx() for a in ligand.GetAtoms()
                     if a.GetSymbol() == "C" and not a.GetIsAromatic()
                     and sum(1 for n in a.GetNeighbors() if n.GetSymbol() == "N") == 2)
    amidine_ns = [n.GetIdx() for n in ligand.GetAtomWithIdx(amidine_c).GetNeighbors()
                  if n.GetSymbol() == "N"]
    amidine_centre = pos[[amidine_c] + amidine_ns].mean(axis=0)
    methyl = next(a.GetIdx() for a in ligand.GetAtoms()
                  if a.GetSymbol() == "C" and not a.GetIsAromatic()
                  and sum(1 for n in a.GetNeighbors() if n.GetSymbol() == "H") == 3)

    # away from the ring, along the ring plane, so placed residues do not clash
    out = amidine_centre - centroid
    out = out / np.linalg.norm(out)

    phe = residue_atoms(UBQ, "PHE", 45)
    asp = residue_atoms(UBQ, "ASP", 21)
    ser = residue_atoms(UBQ, "SER", 65)
    leu = residue_atoms(UBQ, "LEU", 50)

    placed = []
    # PHE ring parallel-stacked 3.7 A above the ligand ring, face to face.
    ring_names = ("CG", "CD1", "CD2", "CE1", "CE2", "CZ")
    phe_coords = {n: c for n, c in phe}
    phe_centroid, phe_normal = ring_frame([phe_coords[n] for n in ring_names])
    centred = [(n, c - phe_centroid) for n, c in phe]
    rotation = _rotation_to(phe_normal, normal)
    centred = [(n, rotation @ c) for n, c in centred]
    placed.append(("PHE", 45, "A", [(n, c + centroid + normal * 3.7) for n, c in centred]))

    # ASP carboxylate 3.8 A from the amidinium centre: a salt bridge.
    placed.append(("ASP", 21, "A",
                   place(asp, ("OD1", "OD2"), amidine_centre + out * 3.8,
                         align=(("CG", "CB"), out))))
    # SER hydroxyl 2.9 A from one amidinium nitrogen. At pH 7.4 that nitrogen
    # carries a proton, so the expected bond is ligand donor to SER acceptor.
    nitrogen = pos[amidine_ns[0]]
    direction = nitrogen - centroid; direction /= np.linalg.norm(direction)
    placed.append(("SER", 65, "A",
                   place(ser, ("OG",), nitrogen + direction * 2.9,
                         align=(("CB", "OG"), -direction))))
    # LEU side chain 3.8 A from the ligand methyl: a hydrophobic contact.
    methyl_out = pos[methyl] - centroid; methyl_out /= np.linalg.norm(methyl_out)
    placed.append(("LEU", 50, "A",
                   place(leu, ("CD1",), pos[methyl] + methyl_out * 3.8,
                         align=(("CB", "CD1"), -methyl_out))))

    lines, serial = [], 0
    for resname, resnum, chain, atoms in placed:
        for name, coord in atoms:
            serial += 1
            element = name[0]
            lines.append(
                f"ATOM  {serial:5d} {name:<4s} {resname:>3s} {chain}{resnum:4d}    "
                f"{coord[0]:8.3f}{coord[1]:8.3f}{coord[2]:8.3f}  1.00  0.00"
                f"          {element:>2s}")
    protein_pdb = "\n".join(lines) + "\nTER\nEND\n"

    lig_lines = []
    for atom in ligand.GetAtoms():
        if atom.GetAtomicNum() == 1:
            continue
        serial += 1
        coord = pos[atom.GetIdx()]
        name = f"{atom.GetSymbol()}{atom.GetIdx() + 1}"
        lig_lines.append(
            f"HETATM{serial:5d} {name:<4s} LIG L   1    "
            f"{coord[0]:8.3f}{coord[1]:8.3f}{coord[2]:8.3f}  1.00  0.00"
            f"          {atom.GetSymbol():>2s}")
    ligand_pdb = "\n".join(lig_lines) + "\nEND\n"
    return protein_pdb, ligand_pdb, "NC(=N)c1ccccc1C"


def write(folder):
    """Write the fixture into `folder` and return the three paths and the SMILES."""
    folder = Path(folder)
    protein_pdb, ligand_pdb, smiles = build()
    protein = folder / "fixture_protein.pdb"
    ligand = folder / "fixture_ligand.pdb"
    complex_file = folder / "fixture_complex.pdb"
    protein.write_text(protein_pdb, encoding="utf-8")
    ligand.write_text(ligand_pdb, encoding="utf-8")
    complex_file.write_text(
        protein_pdb.replace("TER\nEND\n", "TER\n") + ligand_pdb, encoding="utf-8")
    return {"protein": str(protein), "ligand": str(ligand),
            "complex": str(complex_file), "smiles": smiles}


#: What the construction above puts in place, and at what separation. A
#: detector that does not find these is wrong; one that finds more than these
#: is reporting something the geometry does not contain.
EXPECTED = {
    "pi_stacking": {"residue": "PHE45:A", "centroid_distance_A": 3.7,
                    "interplanar_angle_deg": 0.0},
    "salt_bridge": {"residue": "ASP21:A", "centroid_distance_A": 3.8},
    "hydrogen_bond": {"residue": "SER65:A", "donor_acceptor_distance_A": 2.9},
    "hydrophobic": {"residue": "LEU50:A", "distance_A": 3.8},
}
