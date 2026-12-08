"""Chemistry-aware protein-ligand interaction detection.

The older contact code in this project reported residues by heavy-atom
proximity and said so plainly: a 4 A contact is not a hydrogen bond, and a
pair of nearby nitrogens is not a salt bridge. This module does the chemistry
that proximity leaves out -- which atoms can donate and which can accept,
what is charged at a given pH, where the aromatic planes point -- and then
applies published geometric criteria to each candidate.

What it does not do is predict affinity or biological outcome. An interaction
list is a description of one geometry. Nothing here says the ligand inhibits,
activates, or does anything at all.

Geometric criteria and their sources
------------------------------------
Hydrogen bond      D...A <= 3.5 A; with hydrogens, H...A <= 2.5 A and
                   D-H...A >= 130 deg.
                   McDonald & Thornton (1994) J Mol Biol 238:777,
                   doi:10.1006/jmbi.1994.1334
Salt bridge        charged-group centroid separation <= 5.5 A, opposite charge.
                   Barlow & Thornton (1983) J Mol Biol 168:867,
                   doi:10.1016/S0022-2836(83)80079-5 (4 A side-chain criterion),
                   relaxed to the centroid distance used by PLIP:
                   Salentin et al. (2015) Nucleic Acids Res 43:W443,
                   doi:10.1093/nar/gkv315
pi-stacking        ring centroid separation <= 5.5 A, centroid offset <= 2.0 A,
                   interplanar angle <= 30 deg (parallel) or >= 50 deg (T-shaped).
                   Salentin et al. (2015), as above
Cation-pi          cation to ring centroid <= 6.0 A, offset <= 2.0 A.
                   Gallivan & Dougherty (1999) PNAS 96:9459,
                   doi:10.1073/pnas.96.17.9459
Hydrophobic        apolar carbon pair <= 4.0 A. Salentin et al. (2015)
Halogen bond       X...A <= 4.0 A, C-X...A 165 +/- 30 deg, X...A-Y 120 +/- 30 deg.
                   Auffinger et al. (2004) PNAS 101:16789,
                   doi:10.1073/pnas.0407607101
Metal coordination metal to N/O/S <= 3.0 A. Salentin et al. (2015)
Water bridge       both O...heavy distances 2.5-4.1 A, donor angle >= 100 deg.
                   Salentin et al. (2015)

Side-chain pKa values used for the protonation state are the model-compound
values summarised by Grimsley, Scholtz & Pace (2009) Protein Sci 18:247,
doi:10.1002/pro.19. They are not computed for this structure: see the
limitations block on every report.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# ---------------------------------------------------------------- criteria

HBOND_DA_MAX = 3.5
HBOND_HA_MAX = 2.5
HBOND_DHA_MIN = 130.0
HBOND_AADA_MIN = 90.0
SALT_BRIDGE_MAX = 5.5
STACK_CENTROID_MAX = 5.5
STACK_OFFSET_MAX = 2.0
STACK_PARALLEL_MAX = 30.0
STACK_T_MIN = 50.0
CATION_PI_MAX = 6.0
CATION_PI_OFFSET_MAX = 2.0
HYDROPHOBIC_MAX = 4.0
HALOGEN_MAX = 4.0
HALOGEN_DONOR_ANGLE = (135.0, 195.0)
HALOGEN_ACCEPTOR_ANGLE = (90.0, 150.0)
METAL_MAX = 3.0
WATER_BRIDGE_RANGE = (2.5, 4.1)
WATER_BRIDGE_ANGLE_MIN = 100.0
PH_DEFAULT = 7.4

#: Model-compound side-chain pKa values, Grimsley/Scholtz/Pace 2009.
SIDE_CHAIN_PKA = {
    "ASP": 3.9, "GLU": 4.3, "HIS": 6.5, "CYS": 8.6,
    "TYR": 9.8, "LYS": 10.4, "ARG": 12.3,
}
TERMINUS_PKA = {"N_TERM": 8.0, "C_TERM": 3.7}

HALOGENS = {"F", "CL", "BR", "I"}
METALS = {"ZN", "MG", "MN", "FE", "CA", "NA", "K", "CO", "NI", "CU", "CD", "HG"}
WATERS = {"HOH", "WAT", "DOD", "H2O"}

# ------------------------------------------------- protein residue chemistry

#: atom name -> ("donor" | "acceptor" | "both"), per standard residue.
POLAR_SIDE_CHAIN = {
    "SER": {"OG": "both"},
    "THR": {"OG1": "both"},
    "TYR": {"OH": "both"},
    "CYS": {"SG": "both"},
    "MET": {"SD": "acceptor"},
    "ASN": {"OD1": "acceptor", "ND2": "donor"},
    "GLN": {"OE1": "acceptor", "NE2": "donor"},
    "ASP": {"OD1": "acceptor", "OD2": "acceptor"},
    "GLU": {"OE1": "acceptor", "OE2": "acceptor"},
    "LYS": {"NZ": "donor"},
    "ARG": {"NE": "donor", "NH1": "donor", "NH2": "donor"},
    "TRP": {"NE1": "donor"},
    # Neutral histidine carries one proton on ND1 or NE2 and the tautomer is
    # not in the coordinates, so both ring nitrogens are reported as able to
    # do either job, and the report says the tautomer is unresolved.
    "HIS": {"ND1": "both", "NE2": "both"},
}

#: the heavy atom each polar atom hangs off, for the no-hydrogen angle test.
ANTECEDENT = {
    "N": "CA", "O": "C", "OXT": "C",
    "OG": "CB", "OG1": "CB", "OH": "CZ", "SG": "CB", "SD": "CG",
    "OD1": "CG", "OD2": "CG", "ND2": "CG",
    "OE1": "CD", "OE2": "CD", "NE2": "CD", "NZ": "CE",
    "NE": "CD", "NH1": "CZ", "NH2": "CZ", "NE1": "CD1", "ND1": "CG",
}

#: aromatic rings, by the atoms that form the plane.
AROMATIC_RINGS = {
    "PHE": [("CG", "CD1", "CD2", "CE1", "CE2", "CZ")],
    "TYR": [("CG", "CD1", "CD2", "CE1", "CE2", "CZ")],
    "HIS": [("CG", "ND1", "CD2", "CE1", "NE2")],
    "TRP": [("CD2", "CE2", "CE3", "CZ2", "CZ3", "CH2"),
            ("CG", "CD1", "NE1", "CE2", "CD2")],
}

#: charged groups: residue -> (sign, atoms whose centroid carries the charge)
CHARGED_GROUPS = {
    "ASP": (-1, ("OD1", "OD2")),
    "GLU": (-1, ("OE1", "OE2")),
    "LYS": (+1, ("NZ",)),
    "ARG": (+1, ("NE", "NH1", "NH2")),
    "HIS": (+1, ("ND1", "CE1", "NE2")),
}

#: carbons that are not hydrophobic because they carry a polar substituent.
POLAR_CARBONS = {
    "CZ:TYR", "CG:ASP", "CD:GLU", "CG:ASN", "CD:GLN", "CZ:ARG",
    "CE:LYS", "CB:SER", "CB:CYS", "CB:THR", "CG:HIS", "CE1:HIS",
    "CD2:HIS", "CD1:TRP", "CE2:TRP", "CA:ANY",
}


def _apolar_carbon(residue: str, atom: str) -> bool:
    if not atom.startswith("C"):
        return False
    if atom in {"C", "CA"}:
        return False
    return f"{atom}:{residue}" not in POLAR_CARBONS


def fraction_protonated(pka: float, ph: float) -> float:
    """Henderson-Hasselbalch: the fraction of the group still carrying its proton."""
    return 1.0 / (1.0 + 10.0 ** (ph - pka))


def charge_at_ph(residue: str, ph: float) -> tuple[float, bool]:
    """Net formal charge of a side chain at `ph`, and whether it is ambiguous.

    Ambiguous means the pH sits within one unit of the pKa, so the group is a
    mixture rather than one state, and any single label for it is a choice.
    """
    pka = SIDE_CHAIN_PKA.get(residue)
    if pka is None:
        return 0.0, False
    protonated = fraction_protonated(pka, ph)
    ambiguous = abs(ph - pka) <= 1.0
    if residue in {"ASP", "GLU", "CYS", "TYR"}:
        return -(1.0 - protonated), ambiguous
    return protonated, ambiguous

# ------------------------------------------------------------- geometry

def _angle(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """Angle a-b-c in degrees, with b at the vertex."""
    u, v = a - b, c - b
    nu, nv = np.linalg.norm(u), np.linalg.norm(v)
    if nu < 1e-9 or nv < 1e-9:
        return float("nan")
    cos = float(np.clip(np.dot(u, v) / (nu * nv), -1.0, 1.0))
    return math.degrees(math.acos(cos))


def _plane_normal(coords: np.ndarray) -> np.ndarray:
    """Unit normal of the best-fit plane through `coords` (smallest SVD axis)."""
    centred = coords - coords.mean(axis=0)
    normal = np.linalg.svd(centred, full_matrices=False)[2][-1]
    return normal / np.linalg.norm(normal)


def _interplanar_angle(n1: np.ndarray, n2: np.ndarray) -> float:
    """Angle between two planes, folded into 0-90 deg (normals have no sign)."""
    cos = abs(float(np.clip(np.dot(n1, n2), -1.0, 1.0)))
    return math.degrees(math.acos(cos))


def _offset(point: np.ndarray, centroid: np.ndarray, normal: np.ndarray) -> float:
    """Distance from `point` to the ring axis: how far off-centre it sits."""
    d = point - centroid
    along = float(np.dot(d, normal))
    return float(math.sqrt(max(0.0, float(np.dot(d, d)) - along * along)))


# ------------------------------------------------------------- structures

def _looks_like_path(value) -> bool:
    """True when `value` could be a filesystem path rather than file content.

    A PDB block handed in as a string is longer than any path the operating
    system will accept, and asking the filesystem about it raises rather than
    returning False, so the length and newline checks come first.
    """
    text = str(value)
    if "\n" in text or len(text) > 1000:
        return False
    try:
        return Path(text).exists()
    except OSError:
        return False


@dataclass
class Atom:
    serial: int
    name: str
    element: str
    residue: str
    chain: str
    resnum: int
    icode: str
    coord: np.ndarray
    hetatm: bool
    occupancy: float = 1.0
    altloc: str = ""

    @property
    def key(self) -> str:
        return f"{self.residue}{self.resnum}{self.icode.strip()}{self.chain}".strip()


def _element_of(name: str, column: str) -> str:
    if column.strip():
        return column.strip().upper()
    stripped = name.strip()
    # PDB column 13 is the remoteness indicator for named atoms, so a
    # two-character element such as CL sits in 13-14 only for hetero atoms.
    if stripped[:2].upper() in HALOGENS | METALS:
        return stripped[:2].upper()
    return stripped[0].upper() if stripped else ""


def read_pdb_atoms(source: str | Path, keep_altloc: str = "A") -> list[Atom]:
    """Parse ATOM/HETATM records. Accepts a path or the text of a PDB file."""
    text = source
    if _looks_like_path(source):
        text = Path(str(source)).read_text(encoding="utf-8", errors="replace")
    atoms: list[Atom] = []
    for line in str(text).splitlines():
        if line.startswith("ENDMDL"):
            break               # first coordinate model only
        if not line.startswith(("ATOM", "HETATM")):
            continue
        altloc = line[16:17].strip()
        if altloc and keep_altloc and altloc.upper() != keep_altloc.upper():
            continue
        try:
            coord = np.array([float(line[30:38]), float(line[38:46]),
                              float(line[46:54])], dtype=float)
        except ValueError:
            continue
        name = line[12:16].strip()
        try:
            occupancy = float(line[54:60])
        except ValueError:
            occupancy = 1.0
        try:
            resnum = int(line[22:26])
        except ValueError:
            continue
        atoms.append(Atom(
            serial=len(atoms) + 1, name=name,
            element=_element_of(line[12:16], line[76:78]),
            residue=line[17:20].strip().upper(), chain=line[21:22].strip() or "A",
            resnum=resnum, icode=line[26:27], coord=coord,
            hetatm=line.startswith("HETATM"), occupancy=occupancy, altloc=altloc))
    return atoms


def complex_pdb(protein: str | Path, ligand: str | Path,
                residue_name: str = "LIG", chain: str = "L") -> str:
    """Write the receptor and the pose into one PDB, for viewers and for PLIP.

    PLIP and most viewers want a single file with the ligand as HETATM
    records. The ligand is renamed into one residue of its own so a profiler
    can find it without being told where to look.
    """
    protein_text = (Path(str(protein)).read_text(encoding="utf-8", errors="replace")
                    if _looks_like_path(protein) else str(protein))
    ligand_atoms = read_pdb_atoms(ligand)
    if not ligand_atoms:
        raise ValueError("The ligand has no atoms to write.")
    lines = [line for line in protein_text.splitlines()
             if line.startswith(("ATOM", "HETATM"))]
    serial = len(lines)
    for atom in ligand_atoms:
        serial += 1
        name = atom.name[:4] or atom.element
        lines.append(
            f"HETATM{serial:5d} {name:<4s} {residue_name:>3s} {chain}   1    "
            f"{atom.coord[0]:8.3f}{atom.coord[1]:8.3f}{atom.coord[2]:8.3f}"
            f"  1.00  0.00          {atom.element:>2s}")
    return "\n".join(lines) + "\nTER\nEND\n"


def _ensure_chemistry_import_order() -> None:
    """Import RDKit before Open Babel, because the reverse order crashes.

    Both libraries link their own copy of the InChI and Boost code. If
    Open Babel is loaded first and RDKit's chemistry extension is loaded
    after it, the process dies with a segmentation fault -- not an
    exception, so nothing downstream can catch or report it. Touching
    RDKit first is enough to settle the order, whichever entry point of
    this module runs first.
    """
    try:
        import rdkit.Chem  # noqa: F401  (imported for its load order only)
    except Exception:
        pass


def add_polar_hydrogens(pdb_text: str, ph: float = PH_DEFAULT) -> tuple[list[np.ndarray], str]:
    """Place polar hydrogens with Open Babel, if it is installed.

    Returns the hydrogen coordinates and the name of the engine that made
    them, or an empty list and "none" when Open Babel is not available. The
    caller reports which of the two happened, because the hydrogen-bond
    criterion that can be applied depends on it.
    """
    _ensure_chemistry_import_order()
    try:
        from openbabel import openbabel as ob
    except Exception:
        return [], "none"
    conv = ob.OBConversion()
    conv.SetInFormat("pdb")
    mol = ob.OBMol()
    if not conv.ReadString(mol, pdb_text):
        return [], "none"
    heavy_before = mol.NumAtoms()
    mol.SetAutomaticFormalCharge(True)
    try:
        mol.CorrectForPH(float(ph))
    except Exception:
        pass
    mol.AddPolarHydrogens()
    hydrogens = []
    for index in range(1, mol.NumAtoms() + 1):
        atom = mol.GetAtom(index)
        if atom.GetAtomicNum() == 1 and index > heavy_before:
            hydrogens.append(np.array([atom.GetX(), atom.GetY(), atom.GetZ()]))
    return hydrogens, f"Open Babel {ob.OBReleaseVersion()}"

# ------------------------------------------------------------- sites

@dataclass
class Site:
    """One chemical group that can take part in an interaction."""
    role: str                    # donor, acceptor, cation, anion, aromatic,
                                 # hydrophobe, halogen, metal, water
    point: np.ndarray            # the coordinate geometry is measured from
    label: str
    atoms: list[str] = field(default_factory=list)
    normal: np.ndarray | None = None     # aromatic rings only
    antecedent: np.ndarray | None = None # for the no-hydrogen angle test
    hydrogens: list[np.ndarray] = field(default_factory=list)
    charge: float = 0.0
    note: str = ""


@dataclass
class SiteSet:
    sites: list[Site]
    source: str
    hydrogen_engine: str = "none"
    notes: list[str] = field(default_factory=list)

    def of(self, role: str) -> list[Site]:
        return [s for s in self.sites if s.role == role]


def _attach_hydrogens(sites: list[Site], hydrogens: list[np.ndarray],
                      cutoff: float = 1.3) -> None:
    """Give each donor the hydrogens that sit within a covalent X-H distance."""
    if not hydrogens:
        return
    h = np.asarray(hydrogens, dtype=float)
    for site in sites:
        if site.role not in {"donor", "water"}:
            continue
        distances = np.linalg.norm(h - site.point, axis=1)
        site.hydrogens = [h[i] for i in np.flatnonzero(distances <= cutoff)]


def protein_sites(source: str | Path, ph: float = PH_DEFAULT,
                  add_hydrogens: bool = True,
                  include_waters: bool = False) -> SiteSet:
    """Build the interacting groups of a protein, with charges set at `ph`."""
    atoms = read_pdb_atoms(source)
    if not atoms:
        raise ValueError("No ATOM or HETATM records were found in the structure.")
    text = source
    if _looks_like_path(source):
        text = Path(str(source)).read_text(encoding="utf-8", errors="replace")
    hydrogens: list[np.ndarray] = []
    engine = "none"
    explicit = [a for a in atoms if a.element == "H"]
    if explicit:
        hydrogens = [a.coord for a in explicit]
        engine = "hydrogens already present in the file"
    elif add_hydrogens:
        hydrogens, engine = add_polar_hydrogens(str(text), ph)

    by_residue: dict[tuple, list[Atom]] = {}
    for atom in atoms:
        if atom.element == "H":
            continue
        by_residue.setdefault((atom.chain, atom.resnum, atom.icode,
                               atom.residue), []).append(atom)

    sites: list[Site] = []
    notes: list[str] = []
    ambiguous: list[str] = []
    for (chain, resnum, icode, residue), group in by_residue.items():
        named = {a.name: a for a in group}
        label = f"{residue}{resnum}{icode.strip()}:{chain}"
        is_water = residue in WATERS

        if is_water:
            if include_waters:
                for name in ("O", "OW"):
                    if name in named:
                        sites.append(Site("water", named[name].coord, label,
                                          [name], note="bridging water"))
            continue

        element_metal = [a for a in group if a.element in METALS and a.hetatm]
        for atom in element_metal:
            sites.append(Site("metal", atom.coord, label, [atom.name],
                              charge=2.0, note=f"{atom.element} centre"))
        if element_metal and len(group) == len(element_metal):
            continue

        standard = residue in POLAR_SIDE_CHAIN or residue in {
            "ALA", "GLY", "VAL", "LEU", "ILE", "PRO", "PHE", "TRP", "MET"}

        def _site(role: str, name: str, note: str = "") -> None:
            atom = named.get(name)
            if atom is None:
                return
            antecedent = named.get(ANTECEDENT.get(name, ""))
            sites.append(Site(role, atom.coord, label, [name],
                              antecedent=antecedent.coord if antecedent else None,
                              note=note))

        # Backbone. Proline's nitrogen has no proton to give.
        if residue != "PRO":
            _site("donor", "N", "backbone amide")
        _site("acceptor", "O", "backbone carbonyl")
        _site("acceptor", "OXT", "C-terminal carboxylate")

        for name, role in POLAR_SIDE_CHAIN.get(residue, {}).items():
            note = "side chain"
            if residue == "HIS":
                note = "ring nitrogen; tautomer not resolved by the coordinates"
            if role in {"donor", "both"}:
                _site("donor", name, note)
            if role in {"acceptor", "both"}:
                _site("acceptor", name, note)

        charge, is_ambiguous = charge_at_ph(residue, ph)
        if residue in CHARGED_GROUPS and abs(charge) >= 0.5:
            sign, group_atoms = CHARGED_GROUPS[residue]
            present = [named[n].coord for n in group_atoms if n in named]
            if present:
                role = "cation" if sign > 0 else "anion"
                sites.append(Site(role, np.mean(present, axis=0), label,
                                  list(group_atoms), charge=charge,
                                  note=(f"{'protonated' if sign > 0 else 'deprotonated'}"
                                        f" at pH {ph:g} (pKa {SIDE_CHAIN_PKA[residue]:g},"
                                        f" model compound)")))
            if is_ambiguous:
                ambiguous.append(label)
        elif residue in CHARGED_GROUPS and is_ambiguous:
            ambiguous.append(label)

        if standard or residue in AROMATIC_RINGS:
            for ring in AROMATIC_RINGS.get(residue, []):
                present = [named[n].coord for n in ring if n in named]
                if len(present) >= 5:
                    coords = np.asarray(present)
                    sites.append(Site("aromatic", coords.mean(axis=0), label,
                                      list(ring), normal=_plane_normal(coords),
                                      note="side-chain ring"))

        for atom in group:
            if atom.hetatm and residue not in POLAR_SIDE_CHAIN:
                continue
            if _apolar_carbon(residue, atom.name):
                sites.append(Site("hydrophobe", atom.coord, label, [atom.name]))

    _attach_hydrogens(sites, hydrogens)
    if ambiguous:
        notes.append(
            "Charge state is a mixture rather than one state for "
            + ", ".join(sorted(set(ambiguous))[:12])
            + (" and others" if len(set(ambiguous)) > 12 else "")
            + f": the side-chain pKa is within one unit of pH {ph:g}.")
    if engine == "none":
        notes.append(
            "No hydrogens were available, so hydrogen bonds were judged on "
            "heavy-atom geometry only.")
    return SiteSet(sites, source=str(source)[:200], hydrogen_engine=engine,
                   notes=notes)

# ----------------------------------------------------------- ligand sites

#: Rule-based ionisation at physiological pH. These are the groups whose
#: state is not in serious doubt near pH 7.4; anything subtler is left neutral
#: and the report says so rather than guessing.
IONISATION_RULES = (
    ("[CX3](=O)[OX1H0-,OX2H1]", -1, "carboxylic acid, deprotonated"),
    ("[$([SX4](=O)(=O)[OX2H1,OX1-]),$([SX3](=O)[OX2H1,OX1-])]", -1,
     "sulfonic or sulfinic acid, deprotonated"),
    ("[PX4](=O)([OX2H1,OX1-])[OX2H1,OX1-]", -1, "phosphate, deprotonated"),
    ("c1nnn[nH,n-]1", -1, "tetrazole, deprotonated"),
    ("[NX3;H2,H1,H0;!$(N[#6]=[O,N,S]);!$(N=*);!$(Nc)]", +1,
     "aliphatic amine, protonated"),
    ("[NX3][CX3](=[NX2,NX3+])[NX3]", +1, "guanidine, protonated"),
    ("[NX3][CX3]=[NX2,NX3+]", +1, "amidine, protonated"),
)


def _rdkit_mol(pose: str | Path, smiles: str | None = None):
    _ensure_chemistry_import_order()
    from rdkit import Chem
    from rdkit.Chem import AllChem

    path = Path(str(pose)) if _looks_like_path(pose) else None
    mol = None
    if path is not None and path.exists():
        suffix = path.suffix.lower()
        if suffix in {".sdf", ".mol"}:
            supplier = Chem.SDMolSupplier(str(path), removeHs=False, sanitize=True)
            mol = next((m for m in supplier if m is not None), None)
        elif suffix in {".mol2"}:
            mol = Chem.MolFromMol2File(str(path), removeHs=False)
        else:
            mol = Chem.MolFromPDBFile(str(path), removeHs=False,
                                      proximityBonding=True, sanitize=False)
        text = path.read_text(encoding="utf-8", errors="replace")
    else:
        text = str(pose)
        mol = Chem.MolFromPDBBlock(text, removeHs=False, proximityBonding=True,
                                   sanitize=False)
    if mol is None:
        raise ValueError("The ligand pose could not be read as a molecule.")
    bond_orders = "from the file"
    if smiles:
        template = Chem.MolFromSmiles(smiles)
        if template is None:
            raise ValueError("The ligand SMILES could not be parsed.")
        try:
            mol = AllChem.AssignBondOrdersFromTemplate(template, mol)
            bond_orders = "assigned from the supplied SMILES"
        except Exception as error:
            raise ValueError(
                "The pose and the SMILES do not describe the same molecule, so "
                f"bond orders could not be assigned: {error}") from error
    try:
        Chem.SanitizeMol(mol)
    except Exception:
        Chem.SanitizeMol(mol, Chem.SanitizeFlags.SANITIZE_ALL
                         ^ Chem.SanitizeFlags.SANITIZE_PROPERTIES)
    return mol, bond_orders, text


def ligand_sites(pose: str | Path, smiles: str | None = None,
                 ph: float = PH_DEFAULT) -> SiteSet:
    """Build the interacting groups of a ligand using RDKit perception.

    Donors, acceptors, aromatic rings and hydrophobes come from RDKit's own
    chemical-feature definitions (BaseFeatures.fdef, the Gobbi/Poppinger
    definitions shipped with RDKit); charges come from the rules above.
    """
    from rdkit import Chem, RDConfig
    from rdkit.Chem import ChemicalFeatures

    mol, bond_orders, text = _rdkit_mol(pose, smiles)
    conformer = mol.GetConformer()
    positions = np.asarray(conformer.GetPositions(), dtype=float)
    name_of = {}
    for atom in mol.GetAtoms():
        info = atom.GetPDBResidueInfo()
        name_of[atom.GetIdx()] = (info.GetName().strip() if info
                                  else f"{atom.GetSymbol()}{atom.GetIdx() + 1}")

    factory = ChemicalFeatures.BuildFeatureFactory(
        os.path.join(RDConfig.RDDataDir, "BaseFeatures.fdef"))
    features = factory.GetFeaturesForMol(mol)
    label = "ligand"
    sites: list[Site] = []
    notes: list[str] = []

    role_of = {"Donor": "donor", "Acceptor": "acceptor",
               "PosIonizable": "cation", "NegIonizable": "anion",
               "Aromatic": "aromatic"}
    for feature in features:
        role = role_of.get(feature.GetFamily())
        if role is None:
            continue
        indices = list(feature.GetAtomIds())
        point = np.asarray(feature.GetPos(), dtype=float)
        names = [name_of[i] for i in indices]
        normal = None
        if role == "aromatic" and len(indices) >= 5:
            normal = _plane_normal(positions[indices])
        antecedent = None
        if role in {"donor", "acceptor"} and len(indices) == 1:
            neighbours = [n.GetIdx() for n in mol.GetAtomWithIdx(indices[0]).GetNeighbors()
                          if n.GetAtomicNum() > 1]
            if neighbours:
                antecedent = positions[neighbours[0]]
        site = Site(role, point, label, names, normal=normal,
                    antecedent=antecedent,
                    note=f"RDKit {feature.GetFamily()} feature")
        if role in {"cation", "anion"}:
            site.charge = 1.0 if role == "cation" else -1.0
            site.note = "RDKit ionisable feature; charge from the pH rules"
        sites.append(site)

    # Hydrophobic atoms are taken as carbons whose neighbours are only
    # carbon or hydrogen, which is how PLIP defines them (Salentin et al.
    # 2015). RDKit's pharmacophore Hydrophobe features are not used for
    # this: they lump a ring into one centroid and drop a methyl hanging
    # off an aromatic ring altogether, so contacts to that methyl would
    # silently never be reported.
    for atom in mol.GetAtoms():
        if atom.GetSymbol().upper() != "C":
            continue
        if any(n.GetSymbol().upper() not in {"C", "H"} for n in atom.GetNeighbors()):
            continue
        sites.append(Site("hydrophobe", positions[atom.GetIdx()], label,
                          [name_of[atom.GetIdx()]],
                          note="carbon bound only to carbon or hydrogen"))

    charged_atoms: dict[int, tuple[int, str]] = {}
    for smarts, sign, why in IONISATION_RULES:
        pattern = Chem.MolFromSmarts(smarts)
        if pattern is None:
            continue
        for match in mol.GetSubstructMatches(pattern):
            for index in match:
                charged_atoms.setdefault(index, (sign, why))
    for atom in mol.GetAtoms():
        formal = atom.GetFormalCharge()
        if formal:
            charged_atoms[atom.GetIdx()] = (
                1 if formal > 0 else -1, "formal charge set in the input file")
    groups: dict[tuple, list[int]] = {}
    for index, (sign, why) in charged_atoms.items():
        groups.setdefault((sign, why), []).append(index)
    sites = [s for s in sites if s.role not in {"cation", "anion"}]
    for (sign, why), indices in groups.items():
        sites.append(Site("cation" if sign > 0 else "anion",
                          positions[indices].mean(axis=0), label,
                          [name_of[i] for i in indices], charge=float(sign),
                          note=f"{why} at pH {ph:g}"))

    # Keep the donor/acceptor lists consistent with the charge that was just
    # assigned. An amidinium nitrogen carries a proton, so it donates and does
    # not accept; a deprotonated carboxylate oxygen accepts and has no proton
    # to give. RDKit's feature definitions describe the neutral molecule and
    # mark both roles, so without this step one nitrogen could be reported as
    # a cation in a salt bridge and as an acceptor in a hydrogen bond in the
    # same breath.
    cationic_atoms = {name_of[i] for i, (sign, _) in charged_atoms.items() if sign > 0}
    anionic_atoms = {name_of[i] for i, (sign, _) in charged_atoms.items() if sign < 0}
    sites = [s for s in sites
             if not (s.role == "acceptor" and set(s.atoms) & cationic_atoms)
             and not (s.role == "donor" and set(s.atoms) & anionic_atoms)]

    for atom in mol.GetAtoms():
        symbol = atom.GetSymbol().upper()
        index = atom.GetIdx()
        if symbol in HALOGENS and symbol != "F":
            carbons = [n.GetIdx() for n in atom.GetNeighbors()
                       if n.GetSymbol().upper() == "C"]
            if carbons:
                sites.append(Site("halogen", positions[index], label,
                                  [name_of[index]],
                                  antecedent=positions[carbons[0]],
                                  note=f"{symbol} on carbon"))
        elif symbol in METALS:
            sites.append(Site("metal", positions[index], label,
                              [name_of[index]], charge=2.0))

    explicit = [positions[a.GetIdx()] for a in mol.GetAtoms()
                if a.GetAtomicNum() == 1]
    engine = "hydrogens present in the ligand file" if explicit else "none"
    if not explicit:
        hydrogens, engine = add_polar_hydrogens(text, ph)
        if engine == "none":
            notes.append("The ligand carries no hydrogens, so its hydrogen "
                         "bonds were judged on heavy-atom geometry only.")
        explicit = hydrogens
    _attach_hydrogens(sites, explicit)

    if not smiles and not str(pose).lower().endswith((".sdf", ".mol", ".mol2")):
        notes.append(
            "Bond orders were inferred from atom proximity because no SMILES "
            "and no bond-order file were supplied, so aromatic rings and "
            "ionisable groups may be mis-assigned. Supply the ligand SMILES "
            "to remove this uncertainty.")
    notes.append(f"Ligand bond orders: {bond_orders}.")
    return SiteSet(sites, source=str(pose)[:200], hydrogen_engine=engine,
                   notes=notes)

# --------------------------------------------------------- interactions

def _hydrogen_bond(donor: Site, acceptor: Site) -> dict | None:
    distance = float(np.linalg.norm(donor.point - acceptor.point))
    if distance > HBOND_DA_MAX:
        return None
    record = {"type": "hydrogen_bond", "donor": donor.label,
              "donor_atoms": donor.atoms, "acceptor": acceptor.label,
              "acceptor_atoms": acceptor.atoms,
              "donor_acceptor_distance_A": round(distance, 2)}
    if donor.hydrogens:
        best = None
        for hydrogen in donor.hydrogens:
            h_a = float(np.linalg.norm(hydrogen - acceptor.point))
            dha = _angle(donor.point, hydrogen, acceptor.point)
            if h_a <= HBOND_HA_MAX and dha >= HBOND_DHA_MIN:
                if best is None or h_a < best[0]:
                    best = (h_a, dha)
        if best is None:
            return None
        record.update({"hydrogen_acceptor_distance_A": round(best[0], 2),
                       "donor_hydrogen_acceptor_angle_deg": round(best[1], 1),
                       "geometry": "donor, hydrogen and acceptor"})
        return record
    if donor.antecedent is not None:
        angle = _angle(donor.antecedent, donor.point, acceptor.point)
        if not math.isnan(angle) and angle < HBOND_AADA_MIN:
            return None
        record["antecedent_donor_acceptor_angle_deg"] = round(angle, 1)
    record["geometry"] = ("heavy atoms only; no hydrogen was available, so the "
                          "donor-hydrogen-acceptor angle was not tested")
    return record


def _salt_bridge(positive: Site, negative: Site) -> dict | None:
    distance = float(np.linalg.norm(positive.point - negative.point))
    if distance > SALT_BRIDGE_MAX:
        return None
    return {"type": "salt_bridge", "positive": positive.label,
            "positive_atoms": positive.atoms, "negative": negative.label,
            "negative_atoms": negative.atoms,
            "centroid_distance_A": round(distance, 2),
            "positive_charge": round(positive.charge, 2),
            "negative_charge": round(negative.charge, 2),
            "geometry": "distance between the centroids of the two charged groups"}


def _stacking(ring_a: Site, ring_b: Site) -> dict | None:
    if ring_a.normal is None or ring_b.normal is None:
        return None
    distance = float(np.linalg.norm(ring_a.point - ring_b.point))
    if distance > STACK_CENTROID_MAX:
        return None
    angle = _interplanar_angle(ring_a.normal, ring_b.normal)
    offset = min(_offset(ring_b.point, ring_a.point, ring_a.normal),
                 _offset(ring_a.point, ring_b.point, ring_b.normal))
    if offset > STACK_OFFSET_MAX:
        return None
    if angle <= STACK_PARALLEL_MAX:
        geometry = "parallel (face to face)"
    elif angle >= STACK_T_MIN:
        geometry = "T-shaped (edge to face)"
    else:
        return None
    return {"type": "pi_stacking", "ring_a": ring_a.label,
            "ring_a_atoms": ring_a.atoms, "ring_b": ring_b.label,
            "ring_b_atoms": ring_b.atoms,
            "centroid_distance_A": round(distance, 2),
            "interplanar_angle_deg": round(angle, 1),
            "centroid_offset_A": round(offset, 2), "geometry": geometry}


def _cation_pi(cation: Site, ring: Site) -> dict | None:
    if ring.normal is None:
        return None
    distance = float(np.linalg.norm(cation.point - ring.point))
    if distance > CATION_PI_MAX:
        return None
    offset = _offset(cation.point, ring.point, ring.normal)
    if offset > CATION_PI_OFFSET_MAX:
        return None
    return {"type": "cation_pi", "cation": cation.label,
            "cation_atoms": cation.atoms, "ring": ring.label,
            "ring_atoms": ring.atoms,
            "centroid_distance_A": round(distance, 2),
            "centroid_offset_A": round(offset, 2),
            "geometry": "cation above the ring plane, within the ring axis"}


def _halogen_bond(halogen: Site, acceptor: Site) -> dict | None:
    distance = float(np.linalg.norm(halogen.point - acceptor.point))
    if distance > HALOGEN_MAX:
        return None
    record = {"type": "halogen_bond", "halogen": halogen.label,
              "halogen_atoms": halogen.atoms, "acceptor": acceptor.label,
              "acceptor_atoms": acceptor.atoms,
              "distance_A": round(distance, 2)}
    if halogen.antecedent is not None:
        donor_angle = _angle(halogen.antecedent, halogen.point, acceptor.point)
        low, high = HALOGEN_DONOR_ANGLE
        if not (low <= donor_angle <= high):
            return None
        record["carbon_halogen_acceptor_angle_deg"] = round(donor_angle, 1)
    if acceptor.antecedent is not None:
        acceptor_angle = _angle(halogen.point, acceptor.point, acceptor.antecedent)
        low, high = HALOGEN_ACCEPTOR_ANGLE
        if not (low <= acceptor_angle <= high):
            return None
        record["halogen_acceptor_antecedent_angle_deg"] = round(acceptor_angle, 1)
    record["geometry"] = "sigma-hole direction tested against both angles"
    return record


def _metal_coordination(metal: Site, partner: Site) -> dict | None:
    distance = float(np.linalg.norm(metal.point - partner.point))
    if distance > METAL_MAX:
        return None
    return {"type": "metal_coordination", "metal": metal.label,
            "metal_atoms": metal.atoms, "partner": partner.label,
            "partner_atoms": partner.atoms,
            "distance_A": round(distance, 2),
            "geometry": "distance only; coordination number and geometry are "
                        "not assessed"}


def _hydrophobic(a: Site, b: Site) -> dict | None:
    distance = float(np.linalg.norm(a.point - b.point))
    if distance > HYDROPHOBIC_MAX:
        return None
    return {"type": "hydrophobic", "residue": a.label, "residue_atoms": a.atoms,
            "ligand_atoms": b.atoms, "distance_A": round(distance, 2),
            "geometry": "apolar carbon pair"}


def _water_bridges(protein: SiteSet, ligand: SiteSet) -> list[dict]:
    low, high = WATER_BRIDGE_RANGE
    bridges = []
    for water in protein.of("water"):
        protein_side = [s for s in protein.sites
                        if s.role in {"donor", "acceptor"}
                        and low <= float(np.linalg.norm(s.point - water.point)) <= high]
        ligand_side = [s for s in ligand.sites
                       if s.role in {"donor", "acceptor"}
                       and low <= float(np.linalg.norm(s.point - water.point)) <= high]
        for p in protein_side:
            for l in ligand_side:
                angle = _angle(p.point, water.point, l.point)
                if math.isnan(angle) or angle < WATER_BRIDGE_ANGLE_MIN:
                    continue
                bridges.append({
                    "type": "water_bridge", "water": water.label,
                    "residue": p.label, "residue_atoms": p.atoms,
                    "residue_role": p.role, "ligand_atoms": l.atoms,
                    "ligand_role": l.role,
                    "residue_water_distance_A": round(
                        float(np.linalg.norm(p.point - water.point)), 2),
                    "ligand_water_distance_A": round(
                        float(np.linalg.norm(l.point - water.point)), 2),
                    "angle_at_water_deg": round(angle, 1),
                    "geometry": "both legs within range and the angle at the "
                                "water wide enough to bridge"})
    return bridges

def interactions(protein: str | Path | SiteSet, ligand: str | Path | SiteSet,
                 ligand_smiles: str | None = None, ph: float = PH_DEFAULT,
                 include_waters: bool = False) -> dict:
    """Detect typed, chemistry-aware interactions between a protein and a pose.

    `protein` and `ligand` may be paths, file text, or site sets already built
    by `protein_sites` and `ligand_sites`. Reusing a prebuilt protein site set
    across many poses is what makes ensemble work affordable: the perception
    is done once.
    """
    if not isinstance(protein, SiteSet):
        protein = protein_sites(protein, ph=ph, include_waters=include_waters)
    if not isinstance(ligand, SiteSet):
        ligand = ligand_sites(ligand, smiles=ligand_smiles, ph=ph)

    found: list[dict] = []
    for donor in protein.of("donor"):
        for acceptor in ligand.of("acceptor"):
            record = _hydrogen_bond(donor, acceptor)
            if record:
                record["donor_side"] = "protein"
                found.append(record)
    for donor in ligand.of("donor"):
        for acceptor in protein.of("acceptor"):
            record = _hydrogen_bond(donor, acceptor)
            if record:
                record["donor_side"] = "ligand"
                found.append(record)
    for cation in protein.of("cation"):
        for anion in ligand.of("anion"):
            record = _salt_bridge(cation, anion)
            if record:
                record["cation_side"] = "protein"
                found.append(record)
    for cation in ligand.of("cation"):
        for anion in protein.of("anion"):
            record = _salt_bridge(cation, anion)
            if record:
                record["cation_side"] = "ligand"
                found.append(record)
    for ring_a in protein.of("aromatic"):
        for ring_b in ligand.of("aromatic"):
            record = _stacking(ring_a, ring_b)
            if record:
                found.append(record)
    for cation in protein.of("cation"):
        for ring in ligand.of("aromatic"):
            record = _cation_pi(cation, ring)
            if record:
                record["cation_side"] = "protein"
                found.append(record)
    for cation in ligand.of("cation"):
        for ring in protein.of("aromatic"):
            record = _cation_pi(cation, ring)
            if record:
                record["cation_side"] = "ligand"
                found.append(record)
    for halogen in ligand.of("halogen"):
        for acceptor in protein.of("acceptor"):
            record = _halogen_bond(halogen, acceptor)
            if record:
                found.append(record)
    for metal in protein.of("metal"):
        for partner in ligand.of("acceptor") + ligand.of("anion"):
            record = _metal_coordination(metal, partner)
            if record:
                found.append(record)
    for metal in ligand.of("metal"):
        for partner in protein.of("acceptor") + protein.of("anion"):
            record = _metal_coordination(metal, partner)
            if record:
                found.append(record)
    for residue_atom in protein.of("hydrophobe"):
        for ligand_atom in ligand.of("hydrophobe"):
            record = _hydrophobic(residue_atom, ligand_atom)
            if record:
                found.append(record)
    if include_waters:
        found.extend(_water_bridges(protein, ligand))

    found = _best_per_pair(found)
    found = _refine(found)
    counts: dict[str, int] = {}
    for record in found:
        counts[record["type"]] = counts.get(record["type"], 0) + 1
    residues = sorted({_residue_of(record) for record in found} - {""})

    engines = ["RDKit"]
    try:
        import rdkit
        engines = [f"RDKit {rdkit.__version__}"]
    except Exception:
        pass
    return {
        "interactions": found,
        "counts": counts,
        "interaction_count": len(found),
        "residues_involved": residues,
        "residue_count": len(residues),
        "ph": ph,
        "hydrogens": {"protein": protein.hydrogen_engine,
                      "ligand": ligand.hydrogen_engine},
        "criteria": criteria_table(),
        "notes": protein.notes + ligand.notes,
        "method": (
            "Interacting groups are perceived chemically rather than by "
            "distance alone: ligand donors, acceptors, aromatic rings and "
            f"hydrophobes from {engines[0]} chemical-feature definitions, "
            "protein groups from standard-residue templates, charges from "
            f"model-compound pKa values at pH {ph:g}, polar hydrogens placed "
            f"by {protein.hydrogen_engine}. Each candidate pair is then tested "
            "against the published geometric criteria listed under 'criteria', "
            "including hydrogen-bond angles, ring interplanar angles and "
            "centroid offsets."),
        "limitations": (
            "One pose, one coordinate model, no energetics: this is a "
            "description of a geometry, not a measurement of affinity, and "
            "nothing here says whether binding inhibits, activates or does "
            "nothing. pKa values are model-compound values, not computed for "
            "this structure, so a buried or coupled residue may be in the "
            "other state; histidine tautomers are not resolved by the "
            "coordinates. Side-chain and ligand torsions are taken as given, "
            "so no interaction that needs a small rearrangement will appear. "
            "Alternate conformers other than the first are skipped. Water "
            "bridges are only considered when waters are kept, and ordered "
            "water is itself a modelling choice."),
        "reference": reference(),
    }


def _residue_of(record: dict) -> str:
    for key in ("residue", "donor", "acceptor", "positive", "negative",
                "ring_a", "ring_b", "cation", "ring", "metal", "partner",
                "halogen"):
        value = record.get(key)
        if isinstance(value, str) and value != "ligand":
            return value
    return ""


def _best_per_pair(records: list[dict]) -> list[dict]:
    """Keep one record per residue, interaction type and atom pair.

    Feature perception can propose the same hydrogen bond from both sides, and
    a lumped hydrophobe can repeat an atom pair. Counting those twice would
    inflate every occupancy figure downstream.
    """
    best: dict[tuple, dict] = {}
    for record in records:
        key = (record["type"], _residue_of(record),
               tuple(sorted(str(a) for a in record.get("residue_atoms",
                     record.get("donor_atoms", record.get("positive_atoms",
                     record.get("ring_a_atoms", record.get("metal_atoms",
                     record.get("acceptor_atoms", ())))))))),
               tuple(sorted(str(a) for a in record.get("ligand_atoms",
                     record.get("acceptor_atoms", record.get("negative_atoms",
                     record.get("ring_b_atoms", record.get("partner_atoms",
                     record.get("halogen_atoms", ())))))))))
        distance_keys = ("donor_acceptor_distance_A", "centroid_distance_A",
                         "distance_A", "residue_water_distance_A")
        distance = next((record[k] for k in distance_keys if k in record), 99.0)
        previous = best.get(key)
        if previous is None:
            best[key] = record
            continue
        previous_distance = next((previous[k] for k in distance_keys
                                  if k in previous), 99.0)
        if distance < previous_distance:
            best[key] = record
    ordered = sorted(best.values(), key=lambda r: (r["type"], _residue_of(r)))
    return ordered


def _refine(records: list[dict]) -> list[dict]:
    """Drop hydrophobic contacts that another interaction already accounts for.

    A stacked aromatic ring sits within 4 A of the partner ring's carbons, so
    every ring carbon pair also satisfies the hydrophobic criterion. Reported
    raw, one stacking appears as a dozen contacts and anything built on the
    counts -- occupancy, fingerprints, comparisons between poses -- is
    dominated by that arithmetic artefact. PLIP refines its contact list the
    same way (Salentin et al. 2015): a hydrophobic contact is kept only once
    per residue and ligand atom, and not at all where a stacking or a
    cation-pi interaction with the same residue already covers it.
    """
    stacked = {_residue_of(r) for r in records
               if r["type"] in {"pi_stacking", "cation_pi"}}
    kept: list[dict] = []
    closest: dict[tuple, dict] = {}
    for record in records:
        if record["type"] != "hydrophobic":
            kept.append(record)
            continue
        residue = _residue_of(record)
        if residue in stacked:
            continue
        key = (residue, tuple(record.get("ligand_atoms", ())))
        previous = closest.get(key)
        if previous is None or record["distance_A"] < previous["distance_A"]:
            closest[key] = record
    kept.extend(closest.values())
    return sorted(kept, key=lambda r: (r["type"], _residue_of(r)))


def criteria_table() -> list[dict]:
    """The geometric criteria applied, each with the work it comes from."""
    return [
        {"interaction": "hydrogen_bond",
         "criteria": (f"donor-acceptor <= {HBOND_DA_MAX} A; with hydrogens, "
                      f"H-acceptor <= {HBOND_HA_MAX} A and donor-H-acceptor "
                      f">= {HBOND_DHA_MIN} deg; without hydrogens, "
                      f"antecedent-donor-acceptor >= {HBOND_AADA_MIN} deg"),
         "source": "McDonald & Thornton 1994, doi:10.1006/jmbi.1994.1334"},
        {"interaction": "salt_bridge",
         "criteria": f"charged-group centroids <= {SALT_BRIDGE_MAX} A, opposite sign",
         "source": ("Barlow & Thornton 1983, doi:10.1016/S0022-2836(83)80079-5; "
                    "centroid distance as in Salentin et al. 2015, "
                    "doi:10.1093/nar/gkv315")},
        {"interaction": "pi_stacking",
         "criteria": (f"centroids <= {STACK_CENTROID_MAX} A, offset <= "
                      f"{STACK_OFFSET_MAX} A, interplanar angle <= "
                      f"{STACK_PARALLEL_MAX} deg (parallel) or >= {STACK_T_MIN} deg "
                      "(T-shaped)"),
         "source": "Salentin et al. 2015, doi:10.1093/nar/gkv315"},
        {"interaction": "cation_pi",
         "criteria": (f"cation to ring centroid <= {CATION_PI_MAX} A, offset <= "
                      f"{CATION_PI_OFFSET_MAX} A"),
         "source": "Gallivan & Dougherty 1999, doi:10.1073/pnas.96.17.9459"},
        {"interaction": "hydrophobic",
         "criteria": f"apolar carbon pair <= {HYDROPHOBIC_MAX} A",
         "source": "Salentin et al. 2015, doi:10.1093/nar/gkv315"},
        {"interaction": "halogen_bond",
         "criteria": (f"halogen-acceptor <= {HALOGEN_MAX} A, C-X-acceptor "
                      f"{HALOGEN_DONOR_ANGLE[0]}-{HALOGEN_DONOR_ANGLE[1]} deg, "
                      f"X-acceptor-antecedent {HALOGEN_ACCEPTOR_ANGLE[0]}-"
                      f"{HALOGEN_ACCEPTOR_ANGLE[1]} deg"),
         "source": "Auffinger et al. 2004, doi:10.1073/pnas.0407607101"},
        {"interaction": "metal_coordination",
         "criteria": f"metal to N, O or S <= {METAL_MAX} A",
         "source": "Salentin et al. 2015, doi:10.1093/nar/gkv315"},
        {"interaction": "water_bridge",
         "criteria": (f"both legs {WATER_BRIDGE_RANGE[0]}-{WATER_BRIDGE_RANGE[1]} A, "
                      f"angle at the water >= {WATER_BRIDGE_ANGLE_MIN} deg"),
         "source": "Salentin et al. 2015, doi:10.1093/nar/gkv315"},
    ]


def reference() -> list[dict]:
    """Every source this module's numbers rest on."""
    return [
        {"what": "hydrogen-bond geometry",
         "citation": "McDonald IK, Thornton JM. Satisfying hydrogen bonding "
                     "potential in proteins. J Mol Biol. 1994;238(5):777-793.",
         "doi": "10.1006/jmbi.1994.1334"},
        {"what": "salt-bridge definition",
         "citation": "Barlow DJ, Thornton JM. Ion-pairs in proteins. "
                     "J Mol Biol. 1983;168(4):867-885.",
         "doi": "10.1016/S0022-2836(83)80079-5"},
        {"what": "stacking, hydrophobic, metal and water-bridge criteria",
         "citation": "Salentin S, Schreiber S, Haupt VJ, Adasme MF, Schroeder M. "
                     "PLIP: fully automated protein-ligand interaction profiler. "
                     "Nucleic Acids Res. 2015;43(W1):W443-W447.",
         "doi": "10.1093/nar/gkv315"},
        {"what": "cation-pi geometry",
         "citation": "Gallivan JP, Dougherty DA. Cation-pi interactions in "
                     "structural biology. PNAS. 1999;96(17):9459-9464.",
         "doi": "10.1073/pnas.96.17.9459"},
        {"what": "halogen-bond geometry",
         "citation": "Auffinger P, Hays FA, Westhof E, Ho PS. Halogen bonds in "
                     "biological molecules. PNAS. 2004;101(48):16789-16794.",
         "doi": "10.1073/pnas.0407607101"},
        {"what": "side-chain pKa values",
         "citation": "Grimsley GR, Scholtz JM, Pace CN. A summary of the measured "
                     "pK values of the ionizable groups in folded proteins. "
                     "Protein Sci. 2009;18(1):247-251.",
         "doi": "10.1002/pro.19"},
        {"what": "ligand feature perception",
         "citation": "RDKit: Open-source cheminformatics. BaseFeatures.fdef "
                     "chemical-feature definitions (Gobbi & Poppinger pharmacophore "
                     "features).",
         "doi": ""},
    ]

# ------------------------------------------------- independent cross-checks

#: how this module's types line up with the names PLIP uses.
PLIP_TYPES = {
    "hbonds_pdon": "hydrogen_bond", "hbonds_ldon": "hydrogen_bond",
    "saltbridge_lneg": "salt_bridge", "saltbridge_pneg": "salt_bridge",
    "pistacking": "pi_stacking", "pication_laro": "cation_pi",
    "pication_paro": "cation_pi", "hydrophobic_contacts": "hydrophobic",
    "halogen_bonds": "halogen_bond", "metal_complexes": "metal_coordination",
    "water_bridges": "water_bridge",
}


def _run_isolated(script: str, payload: dict, timeout: float = 300.0) -> dict:
    """Run a cross-check in a separate process and bring back its answer.

    PLIP loads Open Babel's Python layer, which can abort the process outright
    rather than raising, depending on what else has already been imported.
    An abort cannot be caught, so in-process it would take the whole
    application down with no message. Out of process the worst case is a
    non-zero exit code this function can report.
    """
    import json
    import subprocess
    import sys

    try:
        finished = subprocess.run(
            [sys.executable, "-c", script, json.dumps(payload)],
            capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"available": True, "ran": False,
                "reason": f"the cross-check did not finish within {timeout:g} seconds."}
    except Exception as error:
        return {"available": False,
                "reason": f"the cross-check could not be started ({error})."}
    output = (finished.stdout or "").strip().splitlines()
    for line in reversed(output):
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                continue
    detail = (finished.stderr or "").strip().splitlines()
    tail = detail[-1] if detail else f"exit code {finished.returncode}"
    if finished.returncode < 0 or "ModuleNotFoundError" not in " ".join(detail):
        return {"available": True, "ran": False,
                "reason": f"the cross-check stopped before reporting: {tail}"}
    return {"available": False, "reason": f"it is not installed ({tail})."}


_PLIP_SCRIPT = """
import json, sys
payload = json.loads(sys.argv[1])
try:
    from plip.structure.preparation import PDBComplex
except Exception as error:
    print(json.dumps({"available": False,
                      "reason": "PLIP is not installed in this environment "
                                "(%s)." % error}))
    raise SystemExit(0)
try:
    from importlib.metadata import version
    plip_version = version("plip")
except Exception:
    plip_version = "unknown"
mapping = payload["types"]
try:
    structure = PDBComplex()
    structure.load_pdb(payload["complex"])
    structure.analyze()
except Exception as error:
    print(json.dumps({"available": True, "ran": False,
                      "reason": "PLIP could not profile this complex: %s" % error}))
    raise SystemExit(0)
counts, residues, ligands = {}, set(), []
for key, site in structure.interaction_sets.items():
    ligands.append(key)
    for attribute, mapped in mapping.items():
        for item in getattr(site, attribute, []) or []:
            counts[mapped] = counts.get(mapped, 0) + 1
            number = getattr(item, "resnr", None)
            if number is not None:
                residues.add("%s%s:%s" % (getattr(item, "restype", ""), number,
                                          getattr(item, "reschain", "")))
print(json.dumps({"available": True, "ran": True, "version": plip_version,
                  "counts": counts, "residues": sorted(residues),
                  "ligands_profiled": sorted(ligands)}))
"""

_PROLIF_SCRIPT = """
import json, sys, warnings
warnings.filterwarnings("ignore")
payload = json.loads(sys.argv[1])
try:
    import prolif as plf
    from rdkit import Chem
    from rdkit.Chem import AllChem
except Exception as error:
    print(json.dumps({"available": False,
                      "reason": "ProLIF is not installed in this environment "
                                "(%s)." % error}))
    raise SystemExit(0)
try:
    protein_mol = Chem.MolFromPDBFile(payload["protein"], removeHs=False,
                                      sanitize=False)
    if protein_mol is None:
        raise ValueError("the protein file could not be read by RDKit")
    ligand_mol = Chem.MolFromPDBFile(payload["ligand"], removeHs=False,
                                     proximityBonding=True, sanitize=False)
    if ligand_mol is None:
        raise ValueError("the ligand pose could not be read by RDKit")
    if payload.get("smiles"):
        template = Chem.MolFromSmiles(payload["smiles"])
        ligand_mol = AllChem.AssignBondOrdersFromTemplate(template, ligand_mol)
    Chem.SanitizeMol(ligand_mol)
    fingerprint = plf.Fingerprint()
    fingerprint.run_from_iterable([plf.Molecule.from_rdkit(ligand_mol)],
                                  plf.Molecule.from_rdkit(protein_mol),
                                  progress=False)
    frame = fingerprint.to_dataframe()
except Exception as error:
    print(json.dumps({"available": True, "ran": False,
                      "reason": "ProLIF could not profile this pose: %s" % error}))
    raise SystemExit(0)
counts, residues = {}, set()
for column in frame.columns:
    if not bool(frame[column].iloc[0]):
        continue
    residues.add(str(column[1]))
    name = str(column[2])
    counts[name] = counts.get(name, 0) + 1
print(json.dumps({"available": True, "ran": True,
                  "version": getattr(plf, "__version__", "unknown"),
                  "counts": counts, "residues": sorted(residues)}))
"""


def cross_check_with_plip(complex_pdb: str | Path, timeout: float = 300.0) -> dict:
    """Profile the same complex with PLIP, when PLIP is installed.

    This is a check on this module, not a source for its numbers. The point of
    running a second, independently written implementation over the same
    coordinates is that agreement is evidence the geometry is right and
    disagreement is a question worth answering. When PLIP is not installed the
    report says so instead of quietly reporting nothing.
    """
    path = Path(str(complex_pdb))
    if not path.exists():
        return {"available": False,
                "reason": "PLIP needs a complex on disk and the path does not exist."}
    result = _run_isolated(_PLIP_SCRIPT,
                           {"complex": str(path), "types": PLIP_TYPES}, timeout)
    if result.get("ran"):
        result["method"] = ("PLIP's own perception and criteria, run over the "
                            "same complex file in a separate process, with no "
                            "input from this module.")
        result["limitations"] = ("PLIP protonates with Open Babel and makes its "
                                 "own choices about ligand typing, so the two "
                                 "implementations can legitimately differ on "
                                 "edge cases without either being wrong.")
    return result


def cross_check_with_prolif(protein_pdb: str | Path, ligand_pose: str | Path,
                            ligand_smiles: str | None = None,
                            timeout: float = 300.0) -> dict:
    """Profile the same pose with ProLIF, when ProLIF is installed."""
    protein, ligand = Path(str(protein_pdb)), Path(str(ligand_pose))
    if not protein.exists() or not ligand.exists():
        return {"available": False,
                "reason": "ProLIF needs the protein and the pose on disk and "
                          "one of the paths does not exist."}
    result = _run_isolated(_PROLIF_SCRIPT,
                           {"protein": str(protein), "ligand": str(ligand),
                            "smiles": ligand_smiles or ""}, timeout)
    if result.get("ran"):
        result["method"] = ("ProLIF's own interaction fingerprint over the same "
                            "coordinates, run in a separate process, with no "
                            "input from this module.")
        result["limitations"] = ("ProLIF names and defines its interaction types "
                                 "its own way, so the counts are comparable in "
                                 "kind rather than one for one.")
    return result


def agreement(mine: dict, theirs: dict) -> dict:
    """Compare this module's residue list with a cross-check's, honestly.

    Reports the overlap and both differences without calling either side
    correct, because on an edge case neither need be.
    """
    if not theirs.get("ran"):
        return {"compared": False,
                "reason": theirs.get("reason", "the cross-check did not run")}
    mine_residues = {_strip_icode(r) for r in mine.get("residues_involved", [])}
    their_residues = {_strip_icode(r) for r in theirs.get("residues", [])}
    shared = sorted(mine_residues & their_residues)
    union = mine_residues | their_residues
    return {
        "compared": True,
        "tool": theirs.get("version", "unknown"),
        "residues_in_both": shared,
        "only_here": sorted(mine_residues - their_residues),
        "only_in_the_other_tool": sorted(their_residues - mine_residues),
        "jaccard": round(len(shared) / len(union), 3) if union else None,
        "method": "Residue-level comparison. Interaction type names differ "
                  "between implementations, so the residues each tool reports "
                  "as involved are what can be compared directly.",
        "limitations": "Disagreement on a residue is a question, not a verdict: "
                       "the two tools protonate differently and draw their "
                       "cutoffs in slightly different places.",
    }


def _strip_icode(label: str) -> str:
    """Normalise RES123:A and RES123A:A to the same comparable key."""
    label = label.strip()
    if ":" in label:
        name, chain = label.rsplit(":", 1)
    else:
        name, chain = label, ""
    digits = "".join(c for c in name if c.isdigit())
    letters = "".join(c for c in name if c.isalpha())[:3]
    return f"{letters.upper()}{digits}:{chain.upper()}"
