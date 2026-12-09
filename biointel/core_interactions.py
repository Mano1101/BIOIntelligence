"""Local heavy-atom proximity analysis for protein–ligand structures."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import numpy as np
from Bio.PDB import MMCIFParser, PDBParser
from Bio.PDB.Polypeptide import is_aa
from Bio.PDB.SASA import ShrakeRupley

SASA_POINTS = 240


def _parse_structure(path: str | Path):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Structure file not found: {path}")
    parser = MMCIFParser(QUIET=True) if path.suffix.lower() in {".cif", ".mmcif"} else PDBParser(QUIET=True)
    return path, parser.get_structure(path.stem, str(path))


def _heavy_atoms(residue):
    return [atom for atom in residue.get_atoms()
            if (atom.element or atom.get_name()[0]).strip().upper() not in {"H", "D"}]


def _protein_sasa_loss(model, ligand_chain: str, ligand_residue) -> dict:
    """Protein surface each residue loses when this one ligand is added.

    Computed as the difference between two Shrake-Rupley runs: the protein with
    the ligand present and the same protein with it removed. Only the protein
    side is measured — the area the ligand itself loses is not reported, because
    a one-sided number is easier to read honestly than a combined one.

    Other hetero residues are stripped from both models so that a second ligand,
    an ion or a buffer molecule elsewhere in the file cannot change the result.
    """
    bound = deepcopy(model)
    ligand_id = ligand_residue.id
    ligand_name = ligand_residue.resname.strip().upper()
    for chain in list(bound):
        for residue in list(chain):
            keep = (chain.id == ligand_chain and residue.id == ligand_id
                    and residue.resname.strip().upper() == ligand_name)
            if not is_aa(residue, standard=False) and not keep:
                chain.detach_child(residue.id)
    free = deepcopy(bound)
    free[ligand_chain].detach_child(ligand_id)

    calculator = ShrakeRupley(n_points=SASA_POINTS)
    calculator.compute(bound, level="R")
    calculator.compute(free, level="R")

    def _by_residue(structure_model) -> dict:
        return {(chain.id, residue.id): float(residue.sasa)
                for chain in structure_model for residue in chain
                if is_aa(residue, standard=False)}

    free_sasa = _by_residue(free)
    bound_sasa = _by_residue(bound)
    return {key: {"free": area,
                  "bound": bound_sasa.get(key, area),
                  # clamped at zero: adding an atom cannot expose buried surface,
                  # so a negative value is sampling noise, not a finding.
                  "loss": max(0.0, area - bound_sasa.get(key, area))}
            for key, area in free_sasa.items()}


def list_ligand_residues(structure_path: str | Path) -> dict:
    """List non-water, non-standard-amino-acid hetero residues in model 1."""
    path, structure = _parse_structure(structure_path)
    model = next(iter(structure), None)
    if model is None:
        raise ValueError("Structure contains no coordinate model.")
    ligands = []
    for chain in model:
        for residue in chain:
            if residue.id[0] in {" ", "W"} or is_aa(residue, standard=False):
                continue
            atoms = _heavy_atoms(residue)
            if not atoms:
                continue
            ligands.append({"chain": chain.id, "residue_name": residue.resname.strip(),
                            "residue_number": int(residue.id[1]), "insertion_code": residue.id[2].strip(),
                            "hetero_id": residue.id[0], "heavy_atom_count": len(atoms)})
    return {"structure": path.name, "ligands": ligands,
            "method": "Biopython first-model hetero-residue inventory; hydrogen/deuterium atoms excluded",
            "limitations": "Hetero-residue listing is structural parsing only; it does not establish that a residue is a biologically relevant ligand."}


def analyze_ligand_contacts(structure_path: str | Path, ligand_residue_name: str,
                            ligand_chain: str, ligand_residue_number: int,
                            cutoff_angstrom: float = 4.0, insertion_code: str = "") -> dict:
    """Summarize heavy-atom proximity between one hetero residue and protein residues."""
    if not 0.1 <= cutoff_angstrom <= 20:
        raise ValueError("Contact cutoff must be between 0.1 and 20 Å.")
    path, structure = _parse_structure(structure_path)
    model = next(iter(structure), None)
    if model is None:
        raise ValueError("Structure contains no coordinate model.")
    ligand_residue = None
    for chain in model:
        if chain.id != ligand_chain:
            continue
        for residue in chain:
            if (residue.resname.strip().upper() == ligand_residue_name.strip().upper()
                    and int(residue.id[1]) == int(ligand_residue_number)
                    and residue.id[2].strip() == insertion_code.strip()
                    and residue.id[0] not in {" ", "W"}):
                ligand_residue = residue
                break
    if ligand_residue is None:
        raise ValueError("Selected ligand residue was not found in the specified chain and position.")
    ligand_atoms = _heavy_atoms(ligand_residue)
    if not ligand_atoms:
        raise ValueError("Selected ligand has no heavy atoms.")
    ligand_coords = np.asarray([atom.coord for atom in ligand_atoms], dtype=float)
    contacts = []
    for chain in model:
        for residue in chain:
            if residue is ligand_residue or not is_aa(residue, standard=False):
                continue
            atoms = _heavy_atoms(residue)
            if not atoms:
                continue
            coords = np.asarray([atom.coord for atom in atoms], dtype=float)
            distances = np.linalg.norm(coords[:, None, :] - ligand_coords[None, :, :], axis=2)
            flat_index = int(np.argmin(distances))
            protein_atom_index, ligand_atom_index = np.unravel_index(flat_index, distances.shape)
            minimum = float(distances[protein_atom_index, ligand_atom_index])
            pair_count = int(np.count_nonzero(distances <= cutoff_angstrom))
            if pair_count:
                contacts.append({"chain": chain.id, "residue_name": residue.resname.strip(),
                                 "residue_number": int(residue.id[1]), "insertion_code": residue.id[2].strip(),
                                 "minimum_distance_angstrom": round(minimum, 3),
                                 "heavy_atom_pairs_within_cutoff": pair_count,
                                 "closest_protein_atom": atoms[protein_atom_index].get_name(),
                                 "closest_ligand_atom": ligand_atoms[ligand_atom_index].get_name()})
    sasa = _protein_sasa_loss(model, ligand_chain, ligand_residue)
    for contact in contacts:
        key = (contact["chain"], (" ", contact["residue_number"],
                                  contact["insertion_code"] or " "))
        areas = sasa.get(key)
        contact["free_protein_sasa_A2"] = round(areas["free"], 2) if areas else None
        contact["bound_protein_sasa_A2"] = round(areas["bound"], 2) if areas else None
        contact["protein_sasa_loss_A2"] = round(areas["loss"], 2) if areas else 0.0
    total_loss = round(sum(c["protein_sasa_loss_A2"] for c in contacts), 2)

    contacts.sort(key=lambda item: (item["minimum_distance_angstrom"], item["chain"], item["residue_number"]))
    return {"total_protein_sasa_loss_A2": total_loss,
            "sasa_probe_points": SASA_POINTS,
            "structure": path.name, "model_index": 0,
            "ligand": {"chain": ligand_chain, "residue_name": ligand_residue.resname.strip(),
                       "residue_number": int(ligand_residue.id[1]), "insertion_code": ligand_residue.id[2].strip(),
                       "heavy_atom_count": len(ligand_atoms)},
            "cutoff_angstrom": cutoff_angstrom, "protein_residue_contacts": contacts,
            "contacting_residue_count": len(contacts),
            "method": ("Euclidean heavy-atom pair distances in the first coordinate model, "
                       "contact meaning distance <= the supplied cutoff; protein-side "
                       f"burial from Shrake-Rupley SASA ({SASA_POINTS} sample points) "
                       "computed with and without the ligand, other hetero residues "
                       "removed from both"),
            "limitations": ("Proximity and geometry only: no hydrogen-bond, salt-bridge, "
                            "hydrophobic or metal-coordination typing, no protonation "
                            "states and no energetics. Burial is the protein side only; "
                            "ligand-side burial, buried fraction and binding energy are "
                            "not computed. Surface areas are sampled, so small values "
                            "carry sampling noise. Alternate conformers are not "
                            "occupancy-weighted, and a contact does not establish "
                            "binding or biological relevance.")}
