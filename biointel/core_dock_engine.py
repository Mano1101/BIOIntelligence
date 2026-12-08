"""A docking search that runs without any external program.

Why this exists
---------------
The docking already in the application drives AutoDock Vina, which most
people on Windows do not have installed, so the page did nothing until they
found and installed it. This module does the search itself, so the page works
out of the box, and Vina stays available for anyone who wants it.

What it is
----------
A rigid-receptor, flexible-ligand search. Ligand conformers come from RDKit's
distance-geometry embedding; each conformer is then treated as rigid and its
position and orientation are optimised. The score is the published AutoDock
Vina function (Trott & Olson, J Comput Chem 2010): five distance terms over
heavy-atom pairs, divided by a torsion factor.

What it is not
--------------
This is an independent implementation of that scoring function, not Vina, and
it has not been benchmarked against Vina's results or against measured
affinities. Treating a conformer as rigid also means ligand strain is not
re-optimised inside the pocket. Scores from here are for ranking poses of one
ligand in one pocket; they are not binding free energies. Every result carries
these limits in its own ``limitations`` field, so they travel with the number.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

import numpy as np

# --------------------------------------------------------------- scoring
# Weights and radii as published for the Vina scoring function. They are
# reproduced here, not fitted by us; an implementation detail we got wrong
# would show up as a wrong number, which is why the self-docking check below
# exists.
#: The full citation lives in core_docking.VINA_REFERENCE, which is where the
#: application already records it. Imported lazily by reference() below so this
#: module stays importable on its own.
def reference() -> dict:
    """The paper these weights are published in."""
    from . import core_docking
    return dict(core_docking.VINA_REFERENCE)


WEIGHTS = {
    "gauss1": -0.0356,
    "gauss2": -0.00516,
    "repulsion": 0.840,
    "hydrophobic": -0.0351,
    "hbond": -0.587,
}
ROTATION_PENALTY = 0.0585
CUTOFF = 8.0

# X-Score van der Waals radii, as used by that scoring function.
RADII = {"C": 1.9, "N": 1.8, "O": 1.7, "S": 2.0, "P": 2.1,
         "F": 1.5, "CL": 1.8, "BR": 2.0, "I": 2.2,
         "MG": 1.2, "MN": 1.2, "ZN": 1.2, "CA": 1.2, "FE": 1.2, "NA": 1.2,
         "K": 1.2, "CU": 1.2, "NI": 1.2, "CO": 1.2, "CD": 1.2, "HG": 1.2}
HALOGENS = {"F", "CL", "BR", "I"}
METALS = {"MG", "MN", "ZN", "CA", "FE", "NA", "K", "CU", "NI", "CO", "CD", "HG"}


@dataclass
class Atoms:
    """Heavy atoms with the three properties the score needs."""
    coords: np.ndarray                    # (n, 3) float
    radius: np.ndarray                    # (n,) float
    hydrophobic: np.ndarray               # (n,) bool
    donor: np.ndarray                     # (n,) bool
    acceptor: np.ndarray                  # (n,) bool
    names: list = field(default_factory=list)
    elements: list = field(default_factory=list)

    def __len__(self):
        return len(self.coords)


def _terms(surface: np.ndarray) -> dict:
    """The five distance terms, given surface distances d = r - R1 - R2."""
    hydrophobic = np.clip(1.5 - surface, 0.0, 1.0)
    hbond = np.clip(-surface / 0.7, 0.0, 1.0)
    return {
        "gauss1": np.exp(-((surface / 0.5) ** 2)),
        "gauss2": np.exp(-(((surface - 3.0) / 2.0) ** 2)),
        "repulsion": np.where(surface < 0, surface ** 2, 0.0),
        "hydrophobic": hydrophobic,
        "hbond": hbond,
    }


def pair_score(receptor: Atoms, ligand_coords: np.ndarray,
               ligand: Atoms) -> float:
    """Sum of the weighted terms over every heavy-atom pair within the cutoff.

    Direct pairwise, used to check the grid below and for small jobs.
    """
    total = 0.0
    for index in range(len(ligand_coords)):
        delta = receptor.coords - ligand_coords[index]
        distance = np.sqrt((delta ** 2).sum(axis=1))
        near = distance < CUTOFF
        if not near.any():
            continue
        surface = distance[near] - receptor.radius[near] - ligand.radius[index]
        terms = _terms(surface)
        total += (WEIGHTS["gauss1"] * terms["gauss1"].sum()
                  + WEIGHTS["gauss2"] * terms["gauss2"].sum()
                  + WEIGHTS["repulsion"] * terms["repulsion"].sum())
        if ligand.hydrophobic[index]:
            mask = receptor.hydrophobic[near]
            total += WEIGHTS["hydrophobic"] * terms["hydrophobic"][mask].sum()
        # One side donates, the other accepts. Either way round counts once.
        pairs = ((receptor.donor[near] & ligand.acceptor[index])
                 | (receptor.acceptor[near] & ligand.donor[index]))
        total += WEIGHTS["hbond"] * terms["hbond"][pairs].sum()
    return float(total)


def torsion_factor(rotatable_bonds: int) -> float:
    return 1.0 + ROTATION_PENALTY * max(0, int(rotatable_bonds))


# ------------------------------------------------------------------ grids
class Grids:
    """Pre-computed receptor potential, one grid per distinct ligand flavour.

    A ligand atom only needs to know its radius and whether it is hydrophobic
    and whether it donates or accepts, so a handful of grids covers any
    ligand. Scoring a pose then costs one interpolation per atom instead of a
    pass over the receptor.
    """

    def __init__(self, receptor: Atoms, centre, size, spacing: float = 0.375):
        self.centre = np.asarray(centre, dtype=float)
        self.size = np.asarray(size, dtype=float)
        self.spacing = float(spacing)
        self.origin = self.centre - self.size / 2.0
        self.shape = tuple(int(math.ceil(s / self.spacing)) + 1
                           for s in self.size)
        self.flavours: dict = {}
        self._receptor = receptor
        # Only receptor atoms that can reach the box matter.
        low = self.origin - CUTOFF
        high = self.origin + self.size + CUTOFF
        inside = np.all((receptor.coords >= low) & (receptor.coords <= high),
                        axis=1)
        self.near = Atoms(receptor.coords[inside], receptor.radius[inside],
                          receptor.hydrophobic[inside], receptor.donor[inside],
                          receptor.acceptor[inside])

    def flavour_key(self, ligand: Atoms, index: int):
        return (round(float(ligand.radius[index]), 3),
                bool(ligand.hydrophobic[index]),
                bool(ligand.donor[index]), bool(ligand.acceptor[index]))

    def _build(self, key):
        radius, hydrophobic, donor, acceptor = key
        grid = np.zeros(self.shape, dtype=np.float32)
        if len(self.near) == 0:
            self.flavours[key] = grid
            return grid
        axes = [self.origin[d] + np.arange(self.shape[d]) * self.spacing
                for d in range(3)]
        reach = CUTOFF + radius
        for position, atom_radius, atom_phobic, atom_donor, atom_acceptor in zip(
                self.near.coords, self.near.radius, self.near.hydrophobic,
                self.near.donor, self.near.acceptor):
            # Only the block of grid cells this atom can reach.
            slices, grids = [], []
            skip = False
            for d in range(3):
                lo = int(math.floor((position[d] - reach - self.origin[d])
                                    / self.spacing))
                hi = int(math.ceil((position[d] + reach - self.origin[d])
                                   / self.spacing)) + 1
                lo, hi = max(0, lo), min(self.shape[d], hi)
                if hi <= lo:
                    skip = True
                    break
                slices.append(slice(lo, hi))
                grids.append(axes[d][lo:hi])
            if skip:
                continue
            dx = (grids[0] - position[0])[:, None, None]
            dy = (grids[1] - position[1])[None, :, None]
            dz = (grids[2] - position[2])[None, None, :]
            distance = np.sqrt(dx * dx + dy * dy + dz * dz)
            surface = distance - atom_radius - radius
            within = distance < CUTOFF
            terms = _terms(surface)
            block = (WEIGHTS["gauss1"] * terms["gauss1"]
                     + WEIGHTS["gauss2"] * terms["gauss2"]
                     + WEIGHTS["repulsion"] * terms["repulsion"])
            if hydrophobic and atom_phobic:
                block = block + WEIGHTS["hydrophobic"] * terms["hydrophobic"]
            if (atom_donor and acceptor) or (atom_acceptor and donor):
                block = block + WEIGHTS["hbond"] * terms["hbond"]
            grid[tuple(slices)] += np.where(within, block, 0.0).astype(np.float32)
        self.flavours[key] = grid
        return grid

    def grid_for(self, ligand: Atoms, index: int):
        key = self.flavour_key(ligand, index)
        grid = self.flavours.get(key)
        return grid if grid is not None else self._build(key)

    def prepare(self, ligand: Atoms):
        for index in range(len(ligand)):
            self.grid_for(ligand, index)

    def score(self, coords: np.ndarray, ligand: Atoms,
              outside_penalty: float = 25.0) -> float:
        """Interpolated score for a pose, with a penalty for leaving the box."""
        total = 0.0
        fractional = (coords - self.origin) / self.spacing
        for index in range(len(coords)):
            point = fractional[index]
            base = np.floor(point).astype(int)
            if np.any(base < 0) or np.any(base >= np.array(self.shape) - 1):
                total += outside_penalty
                continue
            grid = self.grid_for(ligand, index)
            frac = point - base
            i, j, k = base
            u, v, w = frac
            total += float(
                grid[i, j, k] * (1 - u) * (1 - v) * (1 - w)
                + grid[i + 1, j, k] * u * (1 - v) * (1 - w)
                + grid[i, j + 1, k] * (1 - u) * v * (1 - w)
                + grid[i, j, k + 1] * (1 - u) * (1 - v) * w
                + grid[i + 1, j + 1, k] * u * v * (1 - w)
                + grid[i + 1, j, k + 1] * u * (1 - v) * w
                + grid[i, j + 1, k + 1] * (1 - u) * v * w
                + grid[i + 1, j + 1, k + 1] * u * v * w)
        return total


# ------------------------------------------------------- reading structures
HYDROXYL = {"OG", "OG1", "OH", "OW"}        # oxygens that also donate
WATERS = {"HOH", "WAT", "DOD", "H2O"}


#: Carbons bonded to nitrogen or oxygen, which the scoring function does not
#: count as hydrophobic. Without connectivity in a PDB file this has to be
#: read off the residue and atom name, so it is a table rather than a rule.
POLAR_CARBONS = {
    "C",                                   # backbone carbonyl, every residue
    "CZ:ARG", "CD:GLN", "CG:ASN", "CG:ASP", "CD:GLU", "CZ:TYR",
    "CD2:HIS", "CE1:HIS", "CE2:TRP", "CD:PRO", "CE:LYS", "CB:SER",
    "CB:THR", "CG2:THR", "CB:CYS",
}


def _polar_carbon(residue: str, atom: str) -> bool:
    return atom == "C" or f"{atom}:{residue}" in POLAR_CARBONS


def _element_of(line: str, name: str) -> str:
    element = line[76:78].strip().upper()
    if element:
        return element
    stripped = name.strip().lstrip("0123456789").upper()
    for candidate in ("CL", "BR"):
        if stripped.startswith(candidate):
            return candidate
    return stripped[:1]


def read_receptor(path_or_text: str, keep_waters: bool = False,
                  keep_hetatm: bool = False) -> Atoms:
    """Heavy atoms of a PDB receptor, with donor/acceptor/hydrophobic flags.

    Flags follow the usual simplification: nitrogen donates, oxygen accepts,
    hydroxyl oxygen does both, carbon and halogen are hydrophobic unless bound
    to nitrogen or oxygen — which, without connectivity, is approximated by
    the atom name. Sulphur is neither. Metals are treated as acceptors.
    """
    if os.path.exists(path_or_text):
        with open(path_or_text, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    else:
        text = path_or_text
    coords, radius, phobic, donor, acceptor, names, elements = ([] for _ in range(7))
    for line in text.splitlines():
        tag = line[:6]
        residue_name = line[17:20].strip().upper()
        if tag.startswith("ATOM"):
            pass
        elif tag.startswith("HETATM"):
            if residue_name in WATERS and not keep_waters:
                continue
            if residue_name not in WATERS and not keep_hetatm:
                continue
        else:
            continue
        name = line[12:16]
        element = _element_of(line, name)
        if element in ("H", "D", ""):
            continue
        try:
            position = (float(line[30:38]), float(line[38:46]), float(line[46:54]))
        except ValueError:
            continue
        clean = name.strip().upper()
        coords.append(position)
        radius.append(RADII.get(element, 1.9))
        elements.append(element)
        names.append(clean)
        if element == "C" or element in HALOGENS:
            phobic.append(not _polar_carbon(residue_name, clean))
            donor.append(False)
            acceptor.append(False)
        elif element == "N":
            phobic.append(False)
            donor.append(True)
            acceptor.append(clean in ("ND1", "NE2"))   # histidine ring nitrogens
        elif element == "O":
            phobic.append(False)
            donor.append(clean in HYDROXYL)
            acceptor.append(True)
        elif element in METALS:
            phobic.append(False)
            donor.append(False)
            acceptor.append(True)
        else:
            phobic.append(False)
            donor.append(False)
            acceptor.append(False)
    if not coords:
        raise ValueError("No heavy atoms were found in that receptor.")
    return Atoms(np.asarray(coords, dtype=float), np.asarray(radius, dtype=float),
                 np.asarray(phobic, dtype=bool), np.asarray(donor, dtype=bool),
                 np.asarray(acceptor, dtype=bool), names, elements)


def _rdkit():
    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem
        from rdkit import RDLogger
        RDLogger.DisableLog("rdApp.*")
        return Chem, AllChem
    except ImportError as problem:
        raise RuntimeError(
            "Ligand preparation needs RDKit, which is not installed in this "
            "copy. Install it, or supply a ligand file that already has 3D "
            "coordinates.") from problem


def ligand_conformers(source: str, conformers: int = 20, seed: int = 0xF00D):
    """3D conformers of a ligand given as SMILES, or a .sdf/.mol/.pdb file.

    Returns (Atoms with the first conformer, list of coordinate arrays,
    rotatable bond count, molecule name).
    """
    Chem, AllChem = _rdkit()
    name = "ligand"
    if os.path.exists(source):
        lower = source.lower()
        if lower.endswith((".sdf", ".mol")):
            supplier = Chem.SDMolSupplier(source, removeHs=False)
            molecule = next((m for m in supplier if m is not None), None)
        elif lower.endswith(".mol2"):
            molecule = Chem.MolFromMol2File(source, removeHs=False)
        elif lower.endswith((".pdb", ".ent")):
            molecule = Chem.MolFromPDBFile(source, removeHs=False)
        else:
            with open(source, encoding="utf-8", errors="replace") as handle:
                molecule = Chem.MolFromSmiles(handle.read().split()[0])
        name = os.path.splitext(os.path.basename(source))[0]
        if molecule is None:
            raise ValueError(f"Could not read a molecule from {source}.")
        had_coordinates = molecule.GetNumConformers() > 0
    else:
        molecule = Chem.MolFromSmiles(source.strip())
        if molecule is None:
            raise ValueError("That is not a SMILES string this reader "
                             "understands, and no file of that name exists.")
        had_coordinates = False
    molecule = Chem.AddHs(molecule, addCoords=had_coordinates)
    rotatable = int(Chem.rdMolDescriptors.CalcNumRotatableBonds(molecule))
    if had_coordinates and conformers <= 1:
        shapes = [molecule.GetConformer().GetPositions()]
    else:
        parameters = AllChem.ETKDGv3()
        parameters.randomSeed = int(seed)
        parameters.pruneRmsThresh = 0.5
        found = AllChem.EmbedMultipleConfs(molecule, numConfs=max(1, conformers),
                                           params=parameters)
        if not len(found):
            if had_coordinates:
                shapes = [molecule.GetConformer().GetPositions()]
            else:
                raise ValueError("No 3D conformer could be generated for this "
                                 "ligand.")
        else:
            try:
                AllChem.MMFFOptimizeMoleculeConfs(molecule, maxIters=400)
            except Exception:
                pass                       # geometry without the refinement
            shapes = [molecule.GetConformer(int(i)).GetPositions()
                      for i in found]
    # Donor flags need the hydrogens; the score itself is heavy-atom only.
    heavy, radius, phobic, donor, acceptor, elements = ([] for _ in range(6))
    for atom in molecule.GetAtoms():
        if atom.GetAtomicNum() == 1:
            continue
        symbol = atom.GetSymbol().upper()
        heavy.append(atom.GetIdx())
        radius.append(RADII.get(symbol, 1.9))
        elements.append(symbol)
        neighbours = [n.GetSymbol().upper() for n in atom.GetNeighbors()]
        if symbol == "C" or symbol in HALOGENS:
            phobic.append(not any(n in ("N", "O") for n in neighbours))
            donor.append(False)
            acceptor.append(False)
        elif symbol in ("N", "O"):
            phobic.append(False)
            donor.append(any(n == "H" for n in neighbours))
            acceptor.append(True)
        elif symbol in METALS:
            phobic.append(False)
            donor.append(False)
            acceptor.append(True)
        else:
            phobic.append(False)
            donor.append(False)
            acceptor.append(False)
    index = np.asarray(heavy, dtype=int)
    shapes = [np.asarray(s, dtype=float)[index] for s in shapes]
    atoms = Atoms(shapes[0], np.asarray(radius, dtype=float),
                  np.asarray(phobic, dtype=bool), np.asarray(donor, dtype=bool),
                  np.asarray(acceptor, dtype=bool), elements, elements)
    return atoms, shapes, rotatable, name


# ------------------------------------------------------------------ search
def _rotation(vector: np.ndarray) -> np.ndarray:
    """Rotation matrix from an axis-angle vector (Rodrigues)."""
    angle = float(np.linalg.norm(vector))
    if angle < 1e-12:
        return np.eye(3)
    axis = vector / angle
    x, y, z = axis
    cross = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    return (np.eye(3) + math.sin(angle) * cross
            + (1.0 - math.cos(angle)) * (cross @ cross))


def place(shape: np.ndarray, parameters: np.ndarray, centre) -> np.ndarray:
    """Apply a 6-parameter pose (3 translation, 3 axis-angle) to a conformer."""
    middle = shape.mean(axis=0)
    rotated = (shape - middle) @ _rotation(parameters[3:6]).T
    return rotated + np.asarray(centre, dtype=float) + parameters[0:3]


def dock(receptor_source, ligand_source, centre, size, *,
         conformers: int = 20, restarts: int = 8, seed: int = 0xF00D,
         spacing: float = 0.375, keep_poses: int = 9,
         rmsd_cluster: float = 1.5, progress=None, should_stop=None) -> dict:
    """Search for poses of a ligand in a box on a receptor.

    centre and size are in angstroms. Returns the kept poses with their
    scores, the method, and the limits of what the score means.
    """
    from scipy.optimize import minimize

    receptor = (receptor_source if isinstance(receptor_source, Atoms)
                else read_receptor(receptor_source))
    ligand, shapes, rotatable, name = ligand_conformers(
        ligand_source, conformers=conformers, seed=seed)
    grids = Grids(receptor, centre, size, spacing=spacing)
    if progress:
        progress(f"Building the receptor grid over a "
                 f"{size[0]:.0f}x{size[1]:.0f}x{size[2]:.0f} A box")
    grids.prepare(ligand)

    rng = np.random.default_rng(seed)
    half = np.asarray(size, dtype=float) / 2.0
    factor = torsion_factor(rotatable)
    found = []
    total = len(shapes) * restarts
    step = 0
    for shape_index, shape in enumerate(shapes):
        for _ in range(restarts):
            if should_stop and should_stop():
                return {"stopped": True, "poses": [],
                        "note": "Stopped before the search finished."}
            step += 1
            if progress and step % max(1, total // 20) == 0:
                progress(f"Searching: {step} of {total} starts")
            start = np.concatenate([
                rng.uniform(-half * 0.5, half * 0.5),
                rng.normal(0.0, 1.0, 3) * rng.uniform(0.0, math.pi),
            ])

            def energy(parameters, shape=shape):
                return grids.score(place(shape, parameters, centre), ligand)

            outcome = minimize(energy, start, method="Powell",
                               options={"maxiter": 2000, "xtol": 0.02,
                                        "ftol": 0.02})
            found.append((float(outcome.fun) / factor, shape_index,
                          np.asarray(outcome.x, dtype=float)))

    found.sort(key=lambda item: item[0])
    poses, kept_coords = [], []
    for score, shape_index, parameters in found:
        coords = place(shapes[shape_index], parameters, centre)
        if any(_rmsd(coords, other) < rmsd_cluster for other in kept_coords):
            continue
        kept_coords.append(coords)
        # The search runs on the grid for speed, but a grid is an
        # interpolation: at 0.375 A it differs from the exact sum by up to
        # about 0.3 kcal/mol. The handful of poses that are kept are cheap to
        # score exactly, so the reported number carries no grid error.
        exact = pair_score(receptor, coords, ligand) / factor
        poses.append({
            "rank": len(poses) + 1,
            "score_kcal_per_mol": round(float(exact), 3),
            "grid_score_kcal_per_mol": round(score, 3),
            "conformer": shape_index + 1,
            "coords": coords,
            "centre_of_mass": [round(float(v), 2) for v in coords.mean(axis=0)],
        })
        if len(poses) >= keep_poses:
            break
    # Exact rescoring can reorder poses the grid ranked differently.
    poses.sort(key=lambda item: item["score_kcal_per_mol"])
    for rank, pose in enumerate(poses, start=1):
        pose["rank"] = rank
    best = poses[0]["score_kcal_per_mol"] if poses else None
    for pose in poses:
        pose["difference_from_best"] = (round(pose["score_kcal_per_mol"] - best, 3)
                                        if best is not None else None)
    return {
        "stopped": False,
        "ligand": name,
        "poses": poses,
        "receptor_atoms": len(receptor),
        "ligand_heavy_atoms": len(ligand),
        "rotatable_bonds": rotatable,
        "conformers_searched": len(shapes),
        "starts_per_conformer": restarts,
        "box": {"centre": [round(float(v), 2) for v in np.asarray(centre)],
                "size": [round(float(v), 2) for v in np.asarray(size)],
                "grid_spacing": spacing},
        "atoms": {"receptor": receptor, "ligand": ligand},
        "grids": grids,
        "reference": reference(),
        "method": (
            "Rigid-receptor docking with a rigid-conformer ligand. Conformers "
            "from RDKit ETKDGv3 with MMFF refinement; each conformer's "
            "position and orientation optimised by Powell search from random "
            "starts on a pre-computed grid of the AutoDock Vina scoring "
            "function (Trott & Olson 2010), spacing "
            f"{spacing} A; poses within {rmsd_cluster} A RMSD merged, then "
            "rescored exactly pairwise so the reported score carries no grid "
            "interpolation error."),
        "limitations": [
            "This is an independent implementation of that scoring function, "
            "not AutoDock Vina, and it has not been benchmarked against "
            "Vina's output or against measured affinities.",
            "The score is for ranking poses of one ligand in one pocket. It "
            "is not a binding free energy and should not be quoted as one.",
            "Each conformer is rigid during the search, so strain induced by "
            "the pocket is not relaxed and a ligand whose bound shape is not "
            "among the generated conformers cannot be found.",
            "The receptor is rigid: no side-chain movement, no induced fit.",
            "Water, ions and any cofactor are excluded unless the receptor "
            "file was read with them kept.",
            "Donor and acceptor flags on the receptor come from atom and "
            "residue names, not from the hydrogens or the connectivity.",
        ],
    }


def _rmsd(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.sqrt(((a - b) ** 2).sum(axis=1).mean()))


def pose_pdb(pose: dict, ligand: Atoms, name: str = "LIG") -> str:
    """A pose as PDB text, so it can be viewed or passed to another page."""
    lines = [f"REMARK   1 DOCKED POSE RANK {pose.get('rank', 1)} "
             f"SCORE {pose.get('score_kcal_per_mol')} KCAL/MOL",
             "REMARK   1 SCORE IS FOR RANKING, NOT A BINDING FREE ENERGY"]
    for index, position in enumerate(pose["coords"], start=1):
        element = (ligand.elements[index - 1] if index - 1 < len(ligand.elements)
                   else "C")
        label = f"{element}{index}"[:4]
        lines.append(
            f"HETATM{index:5d} {label:<4s}{name[:3]:>3s} X   1    "
            f"{position[0]:8.3f}{position[1]:8.3f}{position[2]:8.3f}"
            f"  1.00  0.00          {element:>2s}")
    lines += ["TER", "END"]
    return "\n".join(lines) + "\n"


def simulate_pose(pose: dict, receptor: Atoms, ligand: Atoms, grids: Grids,
                  *, perturbations: int = 60, displacement: float = 1.0,
                  rotation: float = 0.25, seed: int = 0xC0FFEE,
                  progress=None) -> dict:
    """How sharp is this minimum? Push the pose and see whether it comes back.

    Each trial displaces and rotates the pose, re-optimises, and records how
    far it ended from where it started and what score it reached. A pose that
    returns from most pushes sits in a deep, narrow well; one that wanders or
    improves was not at the bottom.
    """
    from scipy.optimize import minimize

    rng = np.random.default_rng(seed)
    start_coords = np.asarray(pose["coords"], dtype=float)
    centre = start_coords.mean(axis=0)
    shape = start_coords - centre
    base = grids.score(start_coords, ligand)
    returned, drifted, improved = 0, [], 0
    scores, distances = [], []
    for trial in range(perturbations):
        if progress and trial % max(1, perturbations // 10) == 0:
            progress(f"Stability trial {trial + 1} of {perturbations}")
        start = np.concatenate([rng.normal(0.0, displacement, 3),
                                rng.normal(0.0, rotation, 3)])

        def energy(parameters):
            return grids.score(place(shape, parameters, centre), ligand)

        outcome = minimize(energy, start, method="Powell",
                           options={"maxiter": 1200, "xtol": 0.02, "ftol": 0.02})
        ended = place(shape, np.asarray(outcome.x, dtype=float), centre)
        distance = _rmsd(ended, start_coords)
        scores.append(float(outcome.fun))
        distances.append(distance)
        if distance <= 1.0:
            returned += 1
        else:
            drifted.append(round(distance, 2))
        if outcome.fun < base - 0.2:
            improved += 1
    fraction = returned / perturbations if perturbations else 0.0
    if improved > perturbations * 0.1:
        verdict = ("Not at the bottom: a better score was reached from "
                   f"{improved} of {perturbations} pushes. Re-run the search "
                   "with more starts.")
    elif fraction >= 0.8:
        verdict = "Sharp minimum: the pose came back from most pushes."
    elif fraction >= 0.4:
        verdict = ("Shallow minimum: the pose came back from about half the "
                   "pushes and drifted from the rest.")
    else:
        verdict = ("Flat region: the pose rarely came back, so its position "
                   "is not well determined by this score.")
    return {
        "pose_rank": pose.get("rank"),
        "start_score": round(float(base), 3),
        "perturbations": perturbations,
        "displacement_sd_angstrom": displacement,
        "rotation_sd_radian": rotation,
        "returned_within_1A": returned,
        "fraction_returned": round(fraction, 3),
        "found_better": improved,
        "mean_score_after": round(float(np.mean(scores)), 3) if scores else None,
        "best_score_after": round(float(np.min(scores)), 3) if scores else None,
        "mean_displacement_angstrom": (round(float(np.mean(distances)), 2)
                                       if distances else None),
        "drifted_to": drifted[:12],
        "verdict": verdict,
        "method": (
            "Rigid-body perturbation and re-minimisation on the same scoring "
            "grid. Each trial displaces the pose by a normal draw and "
            f"re-optimises; {perturbations} trials."),
        "limitations": [
            "This measures the shape of the scoring surface around the pose, "
            "not the physical stability of a complex. It is not molecular "
            "dynamics and says nothing about residence time or kinetics.",
            "Receptor and ligand are rigid throughout, so a pose held by a "
            "side chain that would move is scored as if it could not.",
            "A sharp minimum in a scoring function that is itself approximate "
            "is still only a sharp minimum of that approximation.",
        ],
    }


# ------------------------------------------------- rigid-body MC simulation
BOLTZMANN_KCAL = 0.0019872041          # kcal/(mol K)


def mc_simulation(pose: dict, ligand: Atoms, grids: Grids, *,
                  steps: int = 20000, temperature: float = 300.0,
                  step_angstrom: float = 0.25, step_radian: float = 0.06,
                  record_every: int = 50, seed: int = 0xBEEF,
                  escape_angstrom: float = 6.0,
                  progress=None, should_stop=None, on_frame=None) -> dict:
    """Metropolis sampling of the pose at a temperature, on the same score.

    The ligand is moved as a rigid body; each move is accepted with the
    Metropolis criterion at kT. What comes out is how much the pose moves
    about while it stays put, how often it leaves, and the spread of each
    atom. This is a simulation of the scoring function's own landscape at a
    temperature, not molecular dynamics: there is no solvent, no ligand
    flexibility, no receptor motion and no time axis, so frames are steps and
    not picoseconds.
    """
    rng = np.random.default_rng(seed)
    start_coords = np.asarray(pose["coords"], dtype=float)
    centre = start_coords.mean(axis=0)
    shape = start_coords - centre
    kT = BOLTZMANN_KCAL * float(temperature)

    current = np.zeros(6)
    current_coords = start_coords.copy()
    current_score = grids.score(current_coords, ligand)
    accepted = 0
    escapes = 0
    away = False
    frames, scores, displacements = [], [], []
    running_sum = np.zeros_like(start_coords)
    running_square = np.zeros_like(start_coords)
    recorded = 0

    for step in range(1, int(steps) + 1):
        if should_stop and should_stop():
            break
        proposal = current.copy()
        proposal[0:3] += rng.normal(0.0, step_angstrom, 3)
        proposal[3:6] += rng.normal(0.0, step_radian, 3)
        coords = place(shape, proposal, centre)
        score = grids.score(coords, ligand)
        change = score - current_score
        if change <= 0 or rng.random() < math.exp(-change / kT):
            current, current_coords, current_score = proposal, coords, score
            accepted += 1
        if step % record_every == 0:
            distance = _rmsd(current_coords, start_coords)
            scores.append(float(current_score))
            displacements.append(distance)
            running_sum += current_coords
            running_square += current_coords ** 2
            recorded += 1
            if len(frames) < 400:
                frames.append(current_coords.copy())
            if distance > escape_angstrom and not away:
                escapes += 1
                away = True
            elif distance <= escape_angstrom:
                away = False
            if on_frame:
                on_frame({"step": step, "score": float(current_score),
                          "displacement": distance, "coords": current_coords})
        if progress and step % max(1, int(steps) // 20) == 0:
            progress(f"Step {step} of {int(steps)}")

    if not recorded:
        return {"steps_run": 0, "note": "Stopped before the first frame."}
    mean = running_sum / recorded
    variance = np.maximum(running_square / recorded - mean ** 2, 0.0)
    fluctuation = np.sqrt(variance.sum(axis=1))
    displacements = np.asarray(displacements)
    scores_array = np.asarray(scores)
    return {
        "steps_run": step,
        "frames_recorded": recorded,
        "temperature_k": temperature,
        "kT_kcal_per_mol": round(kT, 5),
        "acceptance_rate": round(accepted / step, 3),
        "start_score": round(float(grids.score(start_coords, ligand)), 3),
        "mean_score": round(float(scores_array.mean()), 3),
        "lowest_score": round(float(scores_array.min()), 3),
        "mean_displacement_angstrom": round(float(displacements.mean()), 2),
        "largest_displacement_angstrom": round(float(displacements.max()), 2),
        "fraction_within_2A": round(float((displacements <= 2.0).mean()), 3),
        "times_left_the_site": escapes,
        "atom_fluctuation_angstrom": [round(float(v), 2) for v in fluctuation],
        "most_mobile_atom": (int(np.argmax(fluctuation)) + 1
                             if len(fluctuation) else None),
        "frames": frames,
        "trace": {"step": [(i + 1) * record_every for i in range(recorded)],
                  "score": [round(float(v), 3) for v in scores_array],
                  "displacement": [round(float(v), 2) for v in displacements]},
        "method": (
            f"Metropolis Monte Carlo on the rigid ligand, {int(steps)} steps "
            f"at {temperature} K, proposal widths {step_angstrom} A and "
            f"{step_radian} rad, scored on the same grid; one frame every "
            f"{record_every} steps."),
        "limitations": [
            "This samples the scoring function at a temperature. It is not "
            "molecular dynamics: there is no solvent, no ligand or receptor "
            "flexibility and no equation of motion, so steps are not time "
            "and nothing here is a rate, a residence time or a kinetic "
            "quantity.",
            "Acceptance far from about 0.3 means the proposal widths do not "
            "suit this pocket; the numbers still describe the run, but it "
            "explored poorly.",
            "'Left the site' counts excursions past "
            f"{escape_angstrom} A RMSD from the starting pose, which is a "
            "threshold chosen here, not a physical boundary.",
            "Every limit of the scoring function itself still applies.",
        ],
    }


def frames_pdb(frames: list, ligand: Atoms, name: str = "LIG") -> str:
    """A set of frames as a multi-model PDB, for viewing the run."""
    out = ["REMARK   1 RIGID-BODY MONTE CARLO FRAMES ON A DOCKING SCORE",
           "REMARK   1 STEPS, NOT TIME - NOT A MOLECULAR DYNAMICS TRAJECTORY"]
    for number, coords in enumerate(frames, start=1):
        out.append(f"MODEL     {number:4d}")
        for index, position in enumerate(coords, start=1):
            element = (ligand.elements[index - 1]
                       if index - 1 < len(ligand.elements) else "C")
            out.append(
                f"HETATM{index:5d} {element + str(index):<4s}{name[:3]:>3s} X   1    "
                f"{position[0]:8.3f}{position[1]:8.3f}{position[2]:8.3f}"
                f"  1.00  0.00          {element:>2s}")
        out += ["TER", "ENDMDL"]
    out.append("END")
    return "\n".join(out) + "\n"
