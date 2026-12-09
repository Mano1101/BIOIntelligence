"""BIOINTELLIGENCE — structure analysis tools (section 3 / module 04).

Superposition and RMSD, solvent accessibility, contact maps, secondary
structure, and geometric pocket detection. Built on Biotite plus explicit
maths here, so every number can be traced.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import numpy as np


# ------------------------------------------------------------------ loading
def load_atoms(pdb_text: str):
    """Parse PDB text into a Biotite AtomArray (first model only)."""
    import biotite.structure.io.pdb as pdb
    f = pdb.PDBFile.read(io.StringIO(pdb_text))
    arr = f.get_structure(model=1)
    return arr


def ca_coords(arr, chain: str | None = None):
    """CA coordinates with their residue ids, one per residue."""
    import biotite.structure as struc
    mask = struc.filter_amino_acids(arr) & (arr.atom_name == "CA")
    if chain:
        mask &= (arr.chain_id == chain)
    sub = arr[mask]
    return sub.coord, list(sub.res_id), list(sub.res_name), list(sub.chain_id)


def chains_of(arr) -> list[str]:
    return sorted(set(str(c) for c in arr.chain_id))


# -------------------------------------------------------------- alignment
@dataclass
class Superposition:
    rmsd: float
    n_aligned: int
    per_residue: list[float] = field(default_factory=list)
    res_ids: list[int] = field(default_factory=list)
    moved_pdb: str = ""
    method: str = ""
    note: str = ""


def superimpose(ref_pdb: str, mob_pdb: str, ref_chain: str = "", mob_chain: str = "",
                match: str = "sequence") -> Superposition:
    """Superimpose one structure on another and report RMSD.

    match = 'sequence'  — align the two sequences first, then superimpose the
                          residues that correspond (works for mutants, different
                          species, different constructs)
    match = 'resid'     — pair residues that share a residue number
    match = 'order'     — pair the first N residues of each, in order
    """
    import biotite.structure as struc
    ref = load_atoms(ref_pdb)
    mob = load_atoms(mob_pdb)
    rc, rid, rname, _ = ca_coords(ref, ref_chain or None)
    mc, mid, mname, _ = ca_coords(mob, mob_chain or None)
    if len(rc) < 3 or len(mc) < 3:
        raise ValueError("Need at least 3 CA atoms in each structure.")

    note = ""
    if match == "resid":
        common = [r for r in rid if r in set(mid)]
        if len(common) < 3:
            raise ValueError("Fewer than 3 residues share a residue number. "
                             "Try matching by sequence instead.")
        ri = [rid.index(r) for r in common]
        mi = [mid.index(r) for r in common]
        ids = common
    elif match == "order":
        n = min(len(rc), len(mc))
        ri, mi, ids = list(range(n)), list(range(n)), rid[:n]
        if len(rc) != len(mc):
            note = (f"Structures have {len(rc)} and {len(mc)} residues; the first {n} "
                    "were paired in order, which assumes they correspond.")
    else:
        ri, mi, ids, note = _sequence_pairs(rname, mname, rid)
        if len(ri) < 3:
            raise ValueError("Sequence alignment found fewer than 3 matching residues.")

    a = rc[ri]
    b = mc[mi]
    # Biotite 2.x returns a RigidTransformation; older versions returned a tuple.
    result = struc.superimpose(a, b)
    if isinstance(result, tuple):
        fitted, transform = result
    else:
        transform = result
        fitted = transform.apply(b)
    diff = np.sqrt(((np.asarray(fitted) - a) ** 2).sum(axis=1))
    rmsd = float(np.sqrt((diff ** 2).mean()))
    moved = transform.apply(mob)
    out = io.StringIO()
    import biotite.structure.io.pdb as pdbio
    f = pdbio.PDBFile()
    f.set_structure(moved)
    f.write(out)
    return Superposition(rmsd=rmsd, n_aligned=len(ri), per_residue=[float(d) for d in diff],
                         res_ids=[int(i) for i in ids], moved_pdb=out.getvalue(),
                         method=match, note=note)


_THREE_TO_ONE = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C", "GLN": "Q", "GLU": "E",
    "GLY": "G", "HIS": "H", "ILE": "I", "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F",
    "PRO": "P", "SER": "S", "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V", "MSE": "M",
}


def _sequence_pairs(rname, mname, rid):
    """Global alignment of the two sequences; return paired indices."""
    from Bio import Align
    s1 = "".join(_THREE_TO_ONE.get(n, "X") for n in rname)
    s2 = "".join(_THREE_TO_ONE.get(n, "X") for n in mname)
    aligner = Align.PairwiseAligner()
    aligner.mode = "global"
    aligner.open_gap_score = -11
    aligner.extend_gap_score = -1
    try:
        from Bio.Align import substitution_matrices
        aligner.substitution_matrix = substitution_matrices.load("BLOSUM62")
    except Exception:
        aligner.match_score = 2
        aligner.mismatch_score = -1
    aln = aligner.align(s1, s2)[0]
    ri, mi, ids = [], [], []
    identical = 0
    for (a0, a1), (b0, b1) in zip(aln.aligned[0], aln.aligned[1]):
        for k in range(a1 - a0):
            i, j = a0 + k, b0 + k
            ri.append(i)
            mi.append(j)
            ids.append(rid[i])
            if s1[i] == s2[j]:
                identical += 1
    pid = 100.0 * identical / max(1, len(ri))
    note = (f"Sequence alignment paired {len(ri)} residues "
            f"({pid:.0f}% identical at those positions).")
    return ri, mi, ids, note


def rmsd_matrix(pdbs: dict[str, str], match: str = "sequence") -> tuple[np.ndarray, list[str]]:
    """All-against-all RMSD between several structures."""
    names = list(pdbs)
    n = len(names)
    m = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            try:
                m[i, j] = m[j, i] = superimpose(pdbs[names[i]], pdbs[names[j]],
                                                match=match).rmsd
            except Exception:
                m[i, j] = m[j, i] = np.nan
    return m, names


# ------------------------------------------------------- solvent accessibility
# Tien et al. (2013) theoretical maximum accessible surface area, Å²
MAX_ASA = {
    "A": 129, "R": 274, "N": 195, "D": 193, "C": 167, "Q": 225, "E": 223, "G": 104,
    "H": 224, "I": 197, "L": 201, "K": 236, "M": 224, "F": 240, "P": 159, "S": 155,
    "T": 172, "W": 285, "Y": 263, "V": 174,
}


def solvent_accessibility(pdb_text: str, probe: float = 1.4, points: int = 200) -> list[dict]:
    """Per-residue SASA and relative accessibility (Shrake-Rupley)."""
    import biotite.structure as struc
    arr = load_atoms(pdb_text)
    arr = arr[struc.filter_amino_acids(arr)]
    sasa_atom = struc.sasa(arr, probe_radius=probe, point_number=points)
    res_sasa = struc.apply_residue_wise(arr, np.nan_to_num(sasa_atom), np.sum)
    ids = struc.get_residues(arr)[0]
    names = struc.get_residues(arr)[1]
    out = []
    for rid, rname, s in zip(ids, names, res_sasa):
        one = _THREE_TO_ONE.get(str(rname), "X")
        mx = MAX_ASA.get(one, 200)
        rel = 100.0 * float(s) / mx
        out.append({"res_id": int(rid), "res_name": str(rname), "one": one,
                    "sasa": float(s), "relative": rel,
                    "exposure": ("exposed" if rel >= 50 else
                                 "intermediate" if rel >= 20 else "buried")})
    return out


# --------------------------------------------------------------- contacts
def contact_map(pdb_text: str, cutoff: float = 8.0, chain: str = "") -> dict:
    """CA-CA distance matrix and a contact map at the given cutoff (Å)."""
    arr = load_atoms(pdb_text)
    coords, ids, names, chains = ca_coords(arr, chain or None)
    if len(coords) < 2:
        raise ValueError("Not enough residues for a contact map.")
    d = np.linalg.norm(coords[:, None, :] - coords[None, :, :], axis=-1)
    contacts = (d < cutoff) & (np.abs(np.subtract.outer(np.arange(len(ids)),
                                                        np.arange(len(ids)))) > 2)
    return {"distance": d, "contacts": contacts, "res_ids": [int(i) for i in ids],
            "res_names": [str(n) for n in names], "chains": [str(c) for c in chains],
            "cutoff": cutoff, "n_contacts": int(contacts.sum() // 2)}


def interface_residues(pdb_text: str, chain_a: str, chain_b: str,
                       cutoff: float = 5.0) -> dict:
    """Residues of two chains that come within the cutoff of each other (Å)."""
    import biotite.structure as struc
    arr = load_atoms(pdb_text)
    arr = arr[struc.filter_amino_acids(arr)]
    a = arr[arr.chain_id == chain_a]
    b = arr[arr.chain_id == chain_b]
    if len(a) == 0 or len(b) == 0:
        raise ValueError(f"Chain '{chain_a}' or '{chain_b}' has no amino acids.")
    d = np.linalg.norm(a.coord[:, None, :] - b.coord[None, :, :], axis=-1)
    close = d < cutoff
    ia = sorted({(int(a.res_id[i]), str(a.res_name[i])) for i in np.where(close.any(axis=1))[0]})
    ib = sorted({(int(b.res_id[j]), str(b.res_name[j])) for j in np.where(close.any(axis=0))[0]})
    return {"chain_a": chain_a, "chain_b": chain_b, "cutoff": cutoff,
            "residues_a": ia, "residues_b": ib,
            "n_atom_pairs": int(close.sum()),
            "min_distance": float(d.min())}


def secondary_structure(pdb_text: str) -> list[dict]:
    """Per-residue secondary structure (Biotite's P-SEA implementation)."""
    import biotite.structure as struc
    arr = load_atoms(pdb_text)
    arr = arr[struc.filter_amino_acids(arr)]
    out = []
    for ch in sorted(set(str(c) for c in arr.chain_id)):
        sub = arr[arr.chain_id == ch]
        try:
            sse = struc.annotate_sse(sub)
        except Exception:
            continue
        ids, names = struc.get_residues(sub)
        # Biotite 2.x returns PSeaElement ints (-1 none, 0 coil, 1 helix, 2 strand);
        # older versions returned the letters a/b/c.
        codes = {-1: "none", 0: "coil", 1: "helix", 2: "sheet",
                 "a": "helix", "b": "sheet", "c": "coil"}
        for rid, rname, s in zip(ids, names, sse):
            key = int(s) if not isinstance(s, str) else s
            out.append({"chain": ch, "res_id": int(rid), "res_name": str(rname),
                        "sse": codes.get(key, "coil")})
    return out


# ---------------------------------------------------------------- pockets
@dataclass
class Pocket:
    rank: int
    centre: np.ndarray
    volume: float                 # Å³ (grid estimate)
    n_points: int
    residues: list[tuple]         # (res_id, res_name, chain)
    buriedness: float             # 0-1, how enclosed the pocket is


def find_pockets(pdb_text: str, grid_spacing: float = 1.0, probe: float = 1.6,
                 min_volume: float = 60.0, max_pockets: int = 8,
                 min_psp: int = 5) -> list[Pocket]:
    """Geometric pocket detection on a grid.

    Points that are outside the protein's van der Waals surface but enclosed by
    protein in many directions are pocket points; connected clusters of them are
    pockets, ranked by volume.

    This is a LIGSITE-style buriedness scan, not fpocket or SiteMap. It finds
    concave geometry. It does not score druggability, does not know about
    chemistry, and a large pocket is not necessarily a binding site.
    """
    import biotite.structure as struc
    from scipy import ndimage

    arr = load_atoms(pdb_text)
    arr = arr[struc.filter_amino_acids(arr)]
    if len(arr) < 20:
        raise ValueError("Too few atoms for pocket detection.")
    coords = arr.coord
    radii = np.array([_vdw(str(e)) for e in arr.element])

    pad = 4.0
    lo = coords.min(axis=0) - pad
    hi = coords.max(axis=0) + pad
    dims = np.maximum(8, np.ceil((hi - lo) / grid_spacing).astype(int))
    if dims.prod() > 9_000_000:
        grid_spacing *= (dims.prod() / 9_000_000) ** (1 / 3)
        dims = np.maximum(8, np.ceil((hi - lo) / grid_spacing).astype(int))

    gx, gy, gz = [np.arange(dims[i]) * grid_spacing + lo[i] for i in range(3)]
    occupied = np.zeros(tuple(dims), bool)
    for c, r in zip(coords, radii):
        rr = r + probe
        i0 = np.maximum(0, ((c - rr - lo) / grid_spacing).astype(int))
        i1 = np.minimum(dims, ((c + rr - lo) / grid_spacing).astype(int) + 1)
        if np.any(i1 <= i0):
            continue
        sub = np.ix_(np.arange(i0[0], i1[0]), np.arange(i0[1], i1[1]), np.arange(i0[2], i1[2]))
        X, Y, Z = np.meshgrid(gx[i0[0]:i1[0]], gy[i0[1]:i1[1]], gz[i0[2]:i1[2]], indexing="ij")
        occupied[sub] |= ((X - c[0]) ** 2 + (Y - c[1]) ** 2 + (Z - c[2]) ** 2) <= rr ** 2

    free = ~occupied
    buried = _buriedness(occupied)
    # A pocket point is free space enclosed on both sides in at least `min_psp`
    # of the 7 scan lines. 5 is LIGSITE's value for a clear pocket.
    pocket_mask = free & (buried >= min_psp)
    # remove single stray voxels without destroying small pockets
    pocket_mask = ndimage.binary_closing(pocket_mask, np.ones((2, 2, 2)))
    pocket_mask &= free
    pocket_mask = ndimage.median_filter(pocket_mask.astype(np.uint8), size=2).astype(bool)
    labels, n = ndimage.label(pocket_mask)
    if n == 0:
        return []
    voxel = grid_spacing ** 3
    out = []
    from scipy.spatial import cKDTree
    tree = cKDTree(coords)
    for lab in range(1, n + 1):
        idx = np.argwhere(labels == lab)
        vol = len(idx) * voxel
        if vol < min_volume:
            continue
        pts = lo + idx * grid_spacing
        centre = pts.mean(axis=0)
        near = tree.query_ball_point(pts, r=5.0)
        resi = {}
        for lst in near:
            for ai in lst:
                key = (int(arr.res_id[ai]), str(arr.res_name[ai]), str(arr.chain_id[ai]))
                resi[key] = resi.get(key, 0) + 1
        residues = [k for k, _ in sorted(resi.items(), key=lambda kv: -kv[1])]
        b = float(buried[labels == lab].mean() / 7.0)
        out.append(Pocket(0, centre, vol, len(idx), residues[:40], b))
    out.sort(key=lambda p: p.volume, reverse=True)
    for i, p in enumerate(out[:max_pockets], 1):
        p.rank = i
    return out[:max_pockets]


def _shift_zero(arr: np.ndarray, offset: tuple[int, int, int]) -> np.ndarray:
    """Shift a 3D boolean array, filling vacated space with False (no wrap-around)."""
    out = np.zeros_like(arr)
    src, dst = [], []
    for o, n in zip(offset, arr.shape):
        if o == 0:
            src.append(slice(None))
            dst.append(slice(None))
        elif o > 0:
            if o >= n:
                return out
            src.append(slice(0, n - o))
            dst.append(slice(o, n))
        else:
            if -o >= n:
                return out
            src.append(slice(-o, n))
            dst.append(slice(0, n + o))
    out[tuple(dst)] = arr[tuple(src)]
    return out


# The 7 LIGSITE scan lines: 3 axes and 4 cube diagonals.
SCAN_DIRECTIONS = [(1, 0, 0), (0, 1, 0), (0, 0, 1),
                   (1, 1, 1), (1, 1, -1), (1, -1, 1), (-1, 1, 1)]


def _buriedness(occupied: np.ndarray, max_steps: int = 14) -> np.ndarray:
    """Count protein-solvent-protein events per grid point (LIGSITE-style).

    For each of 7 directions, a point scores 1 if protein lies within
    `max_steps` voxels on BOTH sides along that line. A deep pocket scores high;
    a point out in bulk solvent scores 0. Shifts are zero-filled, so the scan
    never wraps around the edge of the grid.
    """
    count = np.zeros(occupied.shape, np.uint8)
    for d in SCAN_DIRECTIONS:
        ahead = np.zeros(occupied.shape, bool)
        behind = np.zeros(occupied.shape, bool)
        for step in range(1, max_steps + 1):
            ahead |= _shift_zero(occupied, (-d[0] * step, -d[1] * step, -d[2] * step))
            behind |= _shift_zero(occupied, (d[0] * step, d[1] * step, d[2] * step))
        count += (ahead & behind).astype(np.uint8)
    return count


_VDW = {"C": 1.70, "N": 1.55, "O": 1.52, "S": 1.80, "P": 1.80, "H": 1.20,
        "SE": 1.90, "F": 1.47, "CL": 1.75, "BR": 1.85, "I": 1.98}


def _vdw(element: str) -> float:
    return _VDW.get(element.strip().upper(), 1.70)


def mutate_report(pdb_text: str, chain: str, res_id: int) -> dict:
    """Context for a point mutation: where the residue sits and what it touches.

    This reports geometry only. It does not repack side chains and it does not
    predict a stability change — that needs FoldX, Rosetta or a trained model.
    """
    import biotite.structure as struc
    arr = load_atoms(pdb_text)
    prot = arr[struc.filter_amino_acids(arr)]
    sel = prot[(prot.chain_id == chain) & (prot.res_id == res_id)]
    if len(sel) == 0:
        raise ValueError(f"Residue {res_id} not found in chain {chain}.")
    name = str(sel.res_name[0])
    sasa = solvent_accessibility(pdb_text)
    entry = next((s for s in sasa if s["res_id"] == res_id), None)
    others = prot[~((prot.chain_id == chain) & (prot.res_id == res_id))]
    d = np.linalg.norm(others.coord[:, None, :] - sel.coord[None, :, :], axis=-1).min(axis=1)
    near = {}
    for i in np.where(d < 5.0)[0]:
        key = (int(others.res_id[i]), str(others.res_name[i]), str(others.chain_id[i]))
        near[key] = min(near.get(key, 99.0), float(d[i]))
    neighbours = sorted(near.items(), key=lambda kv: kv[1])
    sse = next((s for s in secondary_structure(pdb_text)
                if s["res_id"] == res_id and s["chain"] == chain), None)
    return {"chain": chain, "res_id": res_id, "res_name": name,
            "one_letter": _THREE_TO_ONE.get(name, "X"),
            "sasa": entry["sasa"] if entry else float("nan"),
            "relative_exposure": entry["relative"] if entry else float("nan"),
            "exposure": entry["exposure"] if entry else "unknown",
            "secondary_structure": sse["sse"] if sse else "unknown",
            "neighbours": [{"res_id": k[0], "res_name": k[1], "chain": k[2],
                            "distance": round(v, 2)} for k, v in neighbours[:20]],
            "n_contacts": len(neighbours)}


# ---------------------------------------------------- interface detail analysis
_POSITIVE_ATOMS = {
    "ARG": {"NE", "NH1", "NH2"}, "LYS": {"NZ"},
    "HIS": {"ND1", "NE2"},
}
_NEGATIVE_ATOMS = {
    "ASP": {"OD1", "OD2"}, "GLU": {"OE1", "OE2"},
}


def detailed_interface_contacts(pdb_text: str, chain_a: str, chain_b: str,
                                cutoff: float = 5.0,
                                polar_cutoff: float = 3.5,
                                salt_cutoff: float = 4.0) -> dict:
    """Return atom/residue contact details for two protein chains.

    Polar N/O/S proximities are only candidate polar contacts, not confirmed
    hydrogen bonds: hydrogens, donor/acceptor state and angular geometry are
    not fully evaluated here. Salt-bridge candidates use conventional charged
    side-chain atom names and distance only.
    """
    if chain_a == chain_b:
        raise ValueError("Choose two different chains.")
    if not (0 < cutoff <= 20 and 0 < polar_cutoff <= cutoff and 0 < salt_cutoff <= cutoff):
        raise ValueError("Cutoffs must be positive; polar and salt cutoffs cannot exceed the main cutoff.")
    import biotite.structure as struc
    arr = load_atoms(pdb_text)
    arr = arr[struc.filter_amino_acids(arr)]
    a = arr[arr.chain_id == chain_a]
    b = arr[arr.chain_id == chain_b]
    if len(a) == 0 or len(b) == 0:
        raise ValueError(f"Chain '{chain_a}' or '{chain_b}' has no amino-acid atoms.")

    d = np.linalg.norm(a.coord[:, None, :] - b.coord[None, :, :], axis=-1)
    close = d < cutoff
    if not close.any():
        return {"chain_a": chain_a, "chain_b": chain_b, "cutoff": cutoff,
                "n_atom_pairs": 0, "min_distance": float(d.min()),
                "residue_pairs": [], "polar_candidates": [], "salt_bridge_candidates": [],
                "residues_a": [], "residues_b": []}

    residue_pairs = {}
    polar_pairs = []
    salt_pairs = []
    charged_a = []
    charged_b = []
    for i, j in zip(*np.where(close)):
        ra = (str(a.chain_id[i]), int(a.res_id[i]), str(a.res_name[i]))
        rb = (str(b.chain_id[j]), int(b.res_id[j]), str(b.res_name[j]))
        key = (ra, rb)
        dist = float(d[i, j])
        entry = residue_pairs.setdefault(key, {"chain_a": ra[0], "res_id_a": ra[1],
            "res_name_a": ra[2], "chain_b": rb[0], "res_id_b": rb[1],
            "res_name_b": rb[2], "min_distance_A": dist, "atom_pair_count": 0})
        entry["min_distance_A"] = min(entry["min_distance_A"], dist)
        entry["atom_pair_count"] += 1

        atom_a, atom_b = str(a.atom_name[i]).strip(), str(b.atom_name[j]).strip()
        elem_a = str(a.element[i]).strip().upper()
        elem_b = str(b.element[j]).strip().upper()
        if dist <= polar_cutoff and elem_a in {"N", "O", "S"} and elem_b in {"N", "O", "S"}:
            polar_pairs.append({"residue_a": f"{ra[2]}{ra[1]}",
                "atom_a": atom_a, "residue_b": f"{rb[2]}{rb[1]}",
                "atom_b": atom_b, "distance_A": round(dist, 3),
                "interpretation": "candidate polar contact; H-bond geometry not confirmed"})
        # Positive-to-negative side-chain atom pairs only.
        if dist <= salt_cutoff:
            if atom_a in _POSITIVE_ATOMS.get(ra[2], set()) and atom_b in _NEGATIVE_ATOMS.get(rb[2], set()):
                salt_pairs.append({"positive": f"{ra[2]}{ra[1]}:{atom_a}",
                    "negative": f"{rb[2]}{rb[1]}:{atom_b}", "distance_A": round(dist, 3)})
            elif atom_a in _NEGATIVE_ATOMS.get(ra[2], set()) and atom_b in _POSITIVE_ATOMS.get(rb[2], set()):
                salt_pairs.append({"positive": f"{rb[2]}{rb[1]}:{atom_b}",
                    "negative": f"{ra[2]}{ra[1]}:{atom_a}", "distance_A": round(dist, 3)})

    residue_pairs_list = sorted(residue_pairs.values(), key=lambda x: x["min_distance_A"])
    residues_a = sorted({(x["res_id_a"], x["res_name_a"]) for x in residue_pairs_list})
    residues_b = sorted({(x["res_id_b"], x["res_name_b"]) for x in residue_pairs_list})
    return {"chain_a": chain_a, "chain_b": chain_b, "cutoff": float(cutoff),
            "n_atom_pairs": int(close.sum()), "min_distance": float(d.min()),
            "residue_pairs": residue_pairs_list,
            "polar_candidates": sorted(polar_pairs, key=lambda x: x["distance_A"]),
            "salt_bridge_candidates": sorted(salt_pairs, key=lambda x: x["distance_A"]),
            "residues_a": residues_a, "residues_b": residues_b}


# --------------------------------------- advanced interface / HADDOCK helpers
def interface_buried_surface_area(pdb_text: str, chain_a: str, chain_b: str,
                                  probe: float = 1.4, points: int = 200) -> dict:
    """Calculate per-chain SASA loss on complex formation.

    Uses Biotite Shrake-Rupley SASA with identical probe radius and sampling
    for the complex and isolated chains. Total buried area is ΔSASA_A+ΔSASA_B;
    the conventional interface area is half that value. Per-residue ΔSASA is
    geometric burial, not a binding-energy contribution.
    """
    if chain_a == chain_b:
        raise ValueError("Choose two different chains.")
    if not (0.5 <= probe <= 3.0):
        raise ValueError("Probe radius must be between 0.5 and 3.0 Å.")
    if not (50 <= points <= 2000):
        raise ValueError("SASA point number must be between 50 and 2000.")
    import biotite.structure as struc
    arr = load_atoms(pdb_text)
    arr = arr[struc.filter_amino_acids(arr)]
    a = arr[arr.chain_id == chain_a]
    b = arr[arr.chain_id == chain_b]
    if len(a) == 0 or len(b) == 0:
        raise ValueError(f"Chain '{chain_a}' or '{chain_b}' has no amino-acid atoms.")

    def residue_sasa(atoms, keep_chain=None):
        """Per-residue SASA of `atoms`, optionally reported for one chain only.

        `atoms` sets the environment the SASA is computed in: pass both chains
        to get bound values, one chain to get free values. `keep_chain` only
        selects which rows come back, so the bound and free numbers below are
        measured in different environments but over the same residues.
        """
        atom_sasa = struc.sasa(atoms, probe_radius=probe, point_number=points)
        vals = struc.apply_residue_wise(atoms, np.nan_to_num(atom_sasa), np.sum)
        ids, names = struc.get_residues(atoms)
        chains = struc.apply_residue_wise(atoms, atoms.chain_id, lambda x, axis=None: x[0])
        out = {}
        for rid, name, chain_id, value in zip(ids, names, chains, vals):
            if keep_chain is not None and str(chain_id) != keep_chain:
                continue
            out[(int(rid), str(name))] = float(value)
        return out

    pair = arr[(arr.chain_id == chain_a) | (arr.chain_id == chain_b)]
    complex_a = residue_sasa(pair, keep_chain=chain_a)
    complex_b = residue_sasa(pair, keep_chain=chain_b)
    isolated_a = residue_sasa(a)
    isolated_b = residue_sasa(b)

    def rows(chain, isolated, complex_values):
        out = []
        for key, solo in isolated.items():
            bound = complex_values.get(key, 0.0)
            delta = max(0.0, solo - bound)
            if delta > 0.01:
                out.append({"chain": chain, "res_id": key[0], "res_name": key[1],
                            "isolated_sasa_A2": solo, "complex_sasa_A2": bound,
                            "buried_sasa_A2": delta})
        return sorted(out, key=lambda x: x["buried_sasa_A2"], reverse=True)

    ra = rows(chain_a, isolated_a, complex_a)
    rb = rows(chain_b, isolated_b, complex_b)
    buried_a = float(sum(x["buried_sasa_A2"] for x in ra))
    buried_b = float(sum(x["buried_sasa_A2"] for x in rb))
    total = buried_a + buried_b
    return {"chain_a": chain_a, "chain_b": chain_b, "probe_A": float(probe),
            "points": int(points), "buried_sasa_a_A2": buried_a,
            "buried_sasa_b_A2": buried_b, "total_buried_sasa_A2": total,
            "interface_area_A2": total / 2.0,
            "residues": ra + rb,
            "method": "Biotite Shrake-Rupley SASA; same probe and point count for free and complex chains",
            "interpretation": "Geometric solvent-accessible area loss; not binding free energy."}


def haddock_air_restraint_template(chain_a: str, chain_b: str,
                                   active_a: list[int], active_b: list[int],
                                   passive_a: list[int] | None = None,
                                   passive_b: list[int] | None = None) -> str:
    """Create a review-required HADDOCK CNS AIR selection template.

    Residue selections are written as active/passive lists. The template is
    not a complete HADDOCK project or validated protocol; users must confirm
    segment IDs, residue numbering and syntax against their installed version.
    """
    if not chain_a or not chain_b or chain_a == chain_b:
        raise ValueError("Provide two distinct, non-empty chain/segment IDs.")
    if not active_a or not active_b:
        raise ValueError("At least one active residue is required on each chain.")
    for values in (active_a, active_b, passive_a or [], passive_b or []):
        if any(not isinstance(x, int) or x < 1 for x in values):
            raise ValueError("Residue numbers must be positive integers.")
    def selection(chain, active, passive):
        a = " ".join(str(x) for x in sorted(set(active)))
        p = " ".join(str(x) for x in sorted(set(passive or [])))
        return (f"! Chain/segment {chain}\n"
                f"! Active residues: {a}\n"
                f"! Passive residues: {p if p else '(not supplied)'}\n")
    return ("! BIOINTELLIGENCE HADDOCK AIR restraint preparation template\n"
            "! Review segment IDs, residue numbering and HADDOCK version syntax.\n"
            + selection(chain_a, active_a, passive_a)
            + selection(chain_b, active_b, passive_b)
            + "! Convert the selections to the AIR definitions required by your HADDOCK protocol.\n")
