"""Structure preparation and docking utilities for BIOINTELLIGENCE.

These helpers validate inputs and build reproducible external-tool commands.
They do not prepare chemistry or predict binding without the named external tools.
"""
from __future__ import annotations
import hashlib
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass
class PDBQTReport:
    path: str
    atom_count: int
    atom_types: dict
    has_coordinates: bool
    has_torsion_tree: bool
    warnings: list[str]


def sha256_file(path: str, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk_size), b""):
            h.update(block)
    return h.hexdigest()


def inspect_pdbqt(path: str) -> PDBQTReport:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(path)
    atom_types = {}
    n_atoms = 0
    coords = False
    torsion = False
    warnings = []
    with p.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            rec = line[:6].strip().upper()
            if rec in {"ATOM", "HETATM"}:
                n_atoms += 1
                try:
                    xyz = [float(line[i:i+8]) for i in (30, 38, 46)]
                    coords = coords or all(map(lambda x: abs(x) < 1e6, xyz))
                except (ValueError, IndexError):
                    warnings.append("One or more atom coordinate fields could not be parsed.")
                atom_type = line[77:79].strip() if len(line) >= 79 else ""
                if not atom_type:
                    parts = line.split()
                    atom_type = parts[-1] if parts else "unknown"
                atom_types[atom_type] = atom_types.get(atom_type, 0) + 1
            elif rec in {"BRANCH", "ROOT", "TORSDOF"}:
                torsion = True
    if n_atoms == 0:
        raise ValueError(f"No ATOM/HETATM records found in PDBQT: {path}")
    if not coords:
        warnings.append("No valid atom coordinates were detected.")
    if not torsion:
        warnings.append("No ROOT/BRANCH/TORSDOF records detected; confirm ligand/receptor PDBQT format.")
    return PDBQTReport(str(p.resolve()), n_atoms, atom_types, coords, torsion, warnings)


def validate_box(center, size):
    if len(center) != 3 or len(size) != 3:
        raise ValueError("Docking box center and size must each contain exactly three values.")
    c = tuple(float(x) for x in center)
    s = tuple(float(x) for x in size)
    if not all(map(lambda x: abs(x) < 1e5, c)):
        raise ValueError("Docking box center values must be finite and within ±100000 Å.")
    if not all(map(lambda x: 0 < x <= 126, s)):
        raise ValueError("Each docking box dimension must be >0 and <=126 Å (Vina search-space limit).")
    return c, s


def build_vina_command(executable, receptor, ligand, output, center, size,
                       exhaustiveness=8, num_modes=9, energy_range=3.0,
                       seed=None, cpu=None):
    for label, path in (("receptor", receptor), ("ligand", ligand)):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"{label.capitalize()} file not found: {path}")
    if not str(executable).strip():
        raise ValueError("Vina executable is required.")
    c, s = validate_box(center, size)
    if int(exhaustiveness) < 1 or int(exhaustiveness) > 1024:
        raise ValueError("Exhaustiveness must be between 1 and 1024.")
    if int(num_modes) < 1 or int(num_modes) > 50:
        raise ValueError("Number of modes must be between 1 and 50.")
    if float(energy_range) < 0 or float(energy_range) > 100:
        raise ValueError("Energy range must be between 0 and 100 kcal/mol.")
    args = [str(executable), "--receptor", str(receptor), "--ligand", str(ligand),
            "--center_x", str(c[0]), "--center_y", str(c[1]), "--center_z", str(c[2]),
            "--size_x", str(s[0]), "--size_y", str(s[1]), "--size_z", str(s[2]),
            "--exhaustiveness", str(int(exhaustiveness)), "--num_modes", str(int(num_modes)),
            "--energy_range", str(float(energy_range)), "--out", str(output)]
    if seed is not None:
        if int(seed) < 0: raise ValueError("Seed must be non-negative.")
        args += ["--seed", str(int(seed))]
    if cpu is not None:
        if int(cpu) < 1: raise ValueError("CPU count must be positive.")
        args += ["--cpu", str(int(cpu))]
    return args


def parse_vina_scores(text: str) -> list[dict]:
    """Parse the standard Vina result table (mode, affinity, rmsd lower/upper)."""
    rows = []
    in_table = False
    for line in str(text).splitlines():
        stripped = line.strip()
        if re.match(r"^mode\s*\|?\s*affinity", stripped, re.I):
            in_table = True
            continue
        if not in_table:
            continue
        m = re.match(r"^\s*(\d+)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)", line)
        if m:
            rows.append({"mode": int(m.group(1)), "affinity_kcal_mol": float(m.group(2)),
                         "rmsd_lower_A": float(m.group(3)), "rmsd_upper_A": float(m.group(4))})
        elif rows and not stripped:
            break
    return rows


def tool_version(executable: str) -> str:
    resolved = shutil.which(executable) or (executable if os.path.isfile(executable) else None)
    if not resolved:
        return "not found"
    for flag in ("--version", "-version"):
        try:
            p = subprocess.run([resolved, flag], capture_output=True, text=True, timeout=10)
            out = (p.stdout + "\n" + p.stderr).strip()
            if out:
                return out.splitlines()[0][:300]
        except Exception:
            pass
    return f"found: {resolved}"


def run_vina(args, output_path, timeout=24*3600):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    log_path = str(output_path) + ".log"
    with open(log_path, "w", encoding="utf-8") as fh:
        fh.write("COMMAND:\n" + subprocess.list2cmdline(args) + "\n\n")
        fh.write("STDOUT:\n" + p.stdout + "\nSTDERR:\n" + p.stderr)
    return {"command": subprocess.list2cmdline(args), "stdout": p.stdout,
            "stderr": p.stderr, "returncode": p.returncode,
            "output": str(output_path), "log": log_path,
            "scores": parse_vina_scores(p.stdout)}


# ===========================================================================
# Getting to a docking run, and reading what comes back.
#
# The wrapper above assumes the user already has receptor and ligand in PDBQT
# and already knows where the box goes. Those two assumptions are the whole
# difficulty of docking in practice, so they are handled here:
#
#   * box placement from a co-crystallised ligand, from named residues, or
#     over the whole protein;
#   * conversion to PDBQT through Open Babel, with the receptor cleaned first;
#   * what the poses actually touch, computed from the output file;
#   * what a Vina score does and does not mean, which matters more than any
#     of it, because the number looks like an affinity and is not one.
# ===========================================================================

VINA_REFERENCE = {
    "authors": "Trott O, Olson AJ",
    "title": ("AutoDock Vina: improving the speed and accuracy of docking with a "
              "new scoring function, efficient optimization, and multithreading"),
    "journal": "Journal of Computational Chemistry",
    "year": 2010, "volume": "31", "pages": "455–461",
    "doi": "10.1002/jcc.21334", "pmid": "19499576",
}

VINA_1_2_REFERENCE = {
    "authors": "Eberhardt J, Santos-Martins D, Tillack AF, Forli S",
    "title": "AutoDock Vina 1.2.0: new docking methods, expanded force field, and Python bindings",
    "journal": "Journal of Chemical Information and Modeling",
    "year": 2021, "volume": "61", "pages": "3891–3898",
    "doi": "10.1021/acs.jcim.1c00203",
}

SCORE_LIMITATIONS = (
    "A Vina affinity is a scoring-function value in kcal/mol, not a measured "
    "binding free energy and not a prediction of one. Docking is a procedure "
    "for predicting a non-covalent binding mode from unbound structures; the "
    "score ranks poses, and comparing scores between different ligands is "
    "weaker still than comparing poses of one ligand. A good score is a "
    "hypothesis to test at the bench, never a result. The receptor is rigid "
    "unless side chains were explicitly made flexible, water is not modelled, "
    "and protonation states are assigned by the preparation step rather than "
    "determined. Nothing here establishes that a compound binds.")


# ----------------------------------------------------------------- boxes

def _atom_lines(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line[:6].strip().upper() in {"ATOM", "HETATM"}:
                yield line


def _coords_of(line):
    return (float(line[30:38]), float(line[38:46]), float(line[46:54]))


def _box_from_points(points, padding):
    """Centre and size of the smallest box holding *points*, plus padding."""
    if not points:
        raise ValueError("No atoms were selected, so no box can be placed.")
    lows = [min(p[i] for p in points) for i in range(3)]
    highs = [max(p[i] for p in points) for i in range(3)]
    centre = tuple(round((lows[i] + highs[i]) / 2.0, 3) for i in range(3))
    size = tuple(round(highs[i] - lows[i] + 2 * float(padding), 3) for i in range(3))
    # A degenerate span -- a single atom, or a planar selection -- would give a
    # box with no depth, which Vina rejects.
    size = tuple(max(s, 2 * float(padding), 1.0) for s in size)
    return centre, size


def ligand_residues(structure_path: str, min_atoms: int = 6) -> list[dict]:
    """HETATM residues in a structure, as candidate sites for box placement.

    A co-crystallised ligand marks the pocket better than any guess, so this
    lists what is there to choose from. Water and common crystallisation
    additives are reported but flagged, because they are rarely the site.
    """
    IGNORE = {"HOH", "WAT", "DOD", "SO4", "PO4", "GOL", "EDO", "PEG", "MPD",
              "ACT", "CL", "NA", "K", "MG", "CA", "ZN", "MN", "FE", "NAG",
              "TRS", "IMD", "DMS", "FMT", "EPE"}
    seen: dict[tuple, list] = {}
    for line in _atom_lines(structure_path):
        if line[:6].strip().upper() != "HETATM":
            continue
        name = line[17:20].strip().upper()
        chain = line[21].strip() or "?"
        number = line[22:26].strip()
        seen.setdefault((name, chain, number), []).append(_coords_of(line))
    found = []
    for (name, chain, number), points in seen.items():
        if len(points) < min_atoms:
            continue
        centre, _ = _box_from_points(points, 0)
        found.append({"residue_name": name, "chain": chain, "residue_number": number,
                      "atom_count": len(points), "centre": centre,
                      "likely_solvent_or_additive": name in IGNORE})
    found.sort(key=lambda r: (r["likely_solvent_or_additive"], -r["atom_count"]))
    return found


def box_from_ligand(structure_path: str, residue_name: str, chain: str = "",
                    padding: float = 5.0) -> dict:
    """Place the box on a co-crystallised ligand -- the most defensible choice."""
    wanted = str(residue_name).strip().upper()
    if not wanted:
        raise ValueError("Give the residue name of the bound ligand, such as 'ATP'.")
    points = [_coords_of(line) for line in _atom_lines(structure_path)
              if line[:6].strip().upper() == "HETATM"
              and line[17:20].strip().upper() == wanted
              and (not chain or line[21].strip().upper() == chain.strip().upper())]
    if not points:
        available = sorted({r["residue_name"] for r in ligand_residues(structure_path)})
        raise ValueError(
            f"No HETATM residue named {wanted!r}"
            + (f" in chain {chain}" if chain else "")
            + " was found. Residues present: "
            + (", ".join(available) if available else "none"))
    centre, size = _box_from_points(points, padding)
    validate_box(centre, size)
    return {"centre": centre, "size": size, "atom_count": len(points),
            "placed_on": f"{wanted}{(' chain ' + chain) if chain else ''}",
            "padding_A": float(padding),
            "method": ("Box spanning every atom of the named co-crystallised "
                       "ligand, plus padding on each side."),
            "limitations": (
                "This assumes the pocket you want is the one the crystallised "
                "ligand occupies. A second site, or a cryptic pocket not open "
                "in this structure, will not be found inside this box.")}


def box_from_residues(structure_path: str, residues: list, chain: str = "",
                      padding: float = 5.0) -> dict:
    """Place the box on named residue numbers -- a site known from the literature."""
    wanted = {str(r).strip() for r in residues if str(r).strip()}
    if not wanted:
        raise ValueError("Give at least one residue number.")
    points, matched = [], set()
    for line in _atom_lines(structure_path):
        number = line[22:26].strip()
        if number in wanted and (not chain or line[21].strip().upper() == chain.strip().upper()):
            points.append(_coords_of(line))
            matched.add(number)
    missing = sorted(wanted - matched, key=lambda x: (len(x), x))
    if not points:
        raise ValueError(f"None of residues {sorted(wanted)} were found"
                         + (f" in chain {chain}" if chain else "") + ".")
    centre, size = _box_from_points(points, padding)
    validate_box(centre, size)
    return {"centre": centre, "size": size, "atom_count": len(points),
            "residues_matched": sorted(matched, key=lambda x: (len(x), x)),
            "residues_not_found": missing, "padding_A": float(padding),
            "method": "Box spanning every atom of the named residues, plus padding.",
            "limitations": (
                "The box is only as good as the residue list. Residues listed "
                "but not present in the file are reported rather than ignored, "
                "because a silently dropped residue moves the box."
                + (f" Not found: {', '.join(missing)}." if missing else ""))}


def box_whole_protein(structure_path: str, padding: float = 2.0) -> dict:
    """A box over the entire protein: blind docking, and a last resort."""
    points = [_coords_of(line) for line in _atom_lines(structure_path)
              if line[:6].strip().upper() == "ATOM"]
    if not points:
        raise ValueError(f"No ATOM records found in {structure_path}")
    centre, size = _box_from_points(points, padding)
    oversized = [round(s, 1) for s in size if s > 126]
    warning = ""
    if oversized:
        warning = (f" The protein does not fit Vina's 126 Å search-space limit "
                   f"in {len(oversized)} dimension(s) ({oversized} Å): dock to a "
                   f"defined site, or split the search into overlapping boxes.")
    return {"centre": centre, "size": size, "atom_count": len(points),
            "fits_vina_limit": not oversized, "padding_A": float(padding),
            "method": "Box spanning every protein atom, plus padding.",
            "limitations": (
                "Blind docking over a whole protein searches a far larger "
                "space for the same exhaustiveness, so the result is less "
                "converged and much less reliable than docking to a defined "
                "site. Use it to generate a hypothesis about where a ligand "
                "might sit, then re-dock to that site." + warning)}


# ------------------------------------------------------- preparing files

def prepare_pdbqt(input_path: str, output_path: str, *, is_receptor: bool,
                  ph: float = 7.4, keep_waters: bool = False,
                  obabel: str = "obabel", timeout: int = 600) -> dict:
    """Convert a structure to PDBQT with Open Babel.

    Having to prepare PDBQT elsewhere was the main thing standing between a
    structure and a docking run. Open Babel does the conversion; the receptor
    is stripped of waters first unless they are wanted, because leaving them
    in blocks the site.

    Protonation is assigned at the pH given. That is an assignment, not a
    measurement: a titratable residue in an unusual environment may well be
    wrong, and the result changes the docking.
    """
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Structure not found: {input_path}")
    resolved = shutil.which(obabel) or (obabel if os.path.isfile(obabel) else None)
    if not resolved:
        raise RuntimeError(
            "Open Babel was not found, so the file cannot be converted to PDBQT. "
            "Install it (https://openbabel.org) and make `obabel` available on "
            "the PATH, or prepare the PDBQT with AutoDockTools or Meeko.")

    source = input_path
    removed_waters = 0
    if is_receptor and not keep_waters:
        stripped = str(Path(output_path).with_suffix("")) + "_nowater.pdb"
        with open(input_path, "r", encoding="utf-8", errors="replace") as fh, \
                open(stripped, "w", encoding="utf-8") as out:
            for line in fh:
                if (line[:6].strip().upper() == "HETATM"
                        and line[17:20].strip().upper() in {"HOH", "WAT", "DOD"}):
                    removed_waters += 1
                    continue
                out.write(line)
        source = stripped

    args = [resolved, source, "-O", str(output_path), "-p", str(ph)]
    if is_receptor:
        args += ["-xr"]          # rigid receptor: no torsion tree
    else:
        args += ["--partialcharge", "gasteiger"]
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0 or not os.path.isfile(output_path):
        raise RuntimeError("Open Babel could not convert the file.\n"
                           + (result.stderr or result.stdout).strip()[:500])

    report = inspect_pdbqt(output_path)
    return {"input": input_path, "output": str(output_path),
            "is_receptor": bool(is_receptor), "ph": float(ph),
            "waters_removed": removed_waters,
            "atom_count": report.atom_count, "warnings": list(report.warnings),
            "command": subprocess.list2cmdline(args),
            "sha256": sha256_file(output_path),
            "method": (f"Converted with Open Babel at pH {ph}"
                       + (", waters removed, rigid receptor" if is_receptor
                          else ", Gasteiger partial charges")),
            "limitations": (
                "Open Babel assigns protonation and, for a ligand, partial "
                "charges. Both are assignments at the stated pH, not "
                "measurements, and both change the docking result. A "
                "histidine, or any titratable group in an unusual "
                "environment, may be assigned wrongly. Metals, cofactors and "
                "non-standard residues are not specially handled: check the "
                "output before docking. For published work, prepare the "
                "receptor with AutoDockTools or Meeko instead.")}


# --------------------------------------------------- reading the results

def read_poses(pdbqt_out: str) -> list[dict]:
    """Poses from a Vina output file, with their scores and coordinates."""
    if not os.path.isfile(pdbqt_out):
        raise FileNotFoundError(f"Docking output not found: {pdbqt_out}")
    poses, current = [], None
    with open(pdbqt_out, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("MODEL"):
                current = {"mode": len(poses) + 1, "affinity_kcal_mol": None,
                           "rmsd_lower_A": None, "rmsd_upper_A": None, "atoms": []}
            elif line.startswith("REMARK VINA RESULT") and current is not None:
                parts = line.split()
                numbers = [float(p) for p in parts if re.fullmatch(r"-?\d+(\.\d+)?", p)]
                if len(numbers) >= 3:
                    current["affinity_kcal_mol"] = numbers[0]
                    current["rmsd_lower_A"] = numbers[1]
                    current["rmsd_upper_A"] = numbers[2]
            elif line[:6].strip().upper() in {"ATOM", "HETATM"} and current is not None:
                current["atoms"].append(_coords_of(line))
            elif line.startswith("ENDMDL") and current is not None:
                poses.append(current)
                current = None
    if not poses:
        raise ValueError(f"No MODEL records found in {pdbqt_out}; it may not be "
                         "a Vina output file.")
    return poses


def pose_contacts(receptor_path: str, pose: dict, cutoff: float = 4.0) -> dict:
    """Receptor residues within *cutoff* of a pose.

    A score says how a pose was rated; the contacts say what it is touching,
    which is what tells you whether the pose is chemically sensible and
    whether it sits where the literature says the site is.
    """
    cutoff = float(cutoff)
    if cutoff <= 0 or cutoff > 12:
        raise ValueError("Contact cutoff must be greater than 0 and at most 12 Å.")
    ligand = pose["atoms"] if isinstance(pose, dict) else list(pose)
    if not ligand:
        raise ValueError("The pose has no atoms.")

    squared = cutoff * cutoff
    nearest: dict[tuple, float] = {}
    for line in _atom_lines(receptor_path):
        if line[:6].strip().upper() != "ATOM":
            continue
        x, y, z = _coords_of(line)
        best = min((x - a) ** 2 + (y - b) ** 2 + (z - c) ** 2 for a, b, c in ligand)
        if best <= squared:
            key = (line[21].strip() or "?", line[22:26].strip(), line[17:20].strip())
            distance = round(best ** 0.5, 2)
            if key not in nearest or distance < nearest[key]:
                nearest[key] = distance

    residues = [{"chain": chain, "residue_number": number, "residue_name": name,
                 "closest_distance_A": distance}
                for (chain, number, name), distance in nearest.items()]
    residues.sort(key=lambda r: r["closest_distance_A"])
    return {"cutoff_A": cutoff, "residue_count": len(residues), "residues": residues,
            "method": (f"Receptor residues with any atom within {cutoff} Å of any "
                       "atom of the pose, by straight-line distance."),
            "limitations": (
                "Proximity is not interaction. This counts distance only: it "
                "does not identify hydrogen bonds, salt bridges, pi-stacking "
                "or anything else, and it says nothing about whether the pose "
                "is correct. Hydrogens are included only if the receptor file "
                "has them.")}


def interpret_scores(poses: list) -> dict:
    """Summarise a docking result, and say plainly what it is not.

    The affinity column looks like a measured binding constant and is not one.
    Every caller of this function gets that stated alongside the numbers.
    """
    rows = [p for p in poses if p.get("affinity_kcal_mol") is not None]
    if not rows:
        raise ValueError("None of the poses carry a score.")
    best = min(rows, key=lambda p: p["affinity_kcal_mol"])
    scores = sorted(p["affinity_kcal_mol"] for p in rows)
    spread = round(scores[-1] - scores[0], 3)
    gap = round(scores[1] - scores[0], 3) if len(scores) > 1 else None

    notes = []
    if gap is not None and gap < 0.5:
        notes.append(
            f"The top two poses are within {gap} kcal/mol, which this scoring "
            "function cannot meaningfully separate: treat them as alternatives, "
            "not as a first and second choice.")
    clustered = [p for p in rows
                 if p.get("rmsd_lower_A") is not None and p["rmsd_lower_A"] <= 2.0]
    if len(clustered) >= 3:
        notes.append(
            f"{len(clustered)} poses lie within 2 Å of the best one, so the "
            "search converged on one binding mode.")
    elif len(rows) >= 3:
        notes.append(
            "The poses are spread out rather than clustered, which suggests "
            "the search did not converge; raising exhaustiveness, or docking "
            "to a smaller box, would test that.")

    return {"pose_count": len(rows),
            "best_affinity_kcal_mol": best["affinity_kcal_mol"],
            "best_mode": best["mode"], "score_spread_kcal_mol": spread,
            "gap_to_second_kcal_mol": gap, "notes": notes,
            "method": ("Summary of the Vina scoring-function values reported "
                       "for each output pose."),
            "reference": VINA_REFERENCE,
            "limitations": SCORE_LIMITATIONS}


def rank_ligands(results: dict) -> dict:
    """Order several ligands by their best pose, with the caveat that matters.

    *results* maps a ligand name to its list of poses.
    """
    if not results:
        raise ValueError("No docking results to rank.")
    ranked = []
    for name, poses in results.items():
        scored = [p["affinity_kcal_mol"] for p in poses
                  if p.get("affinity_kcal_mol") is not None]
        if not scored:
            continue
        ranked.append({"ligand": name, "best_affinity_kcal_mol": min(scored),
                       "pose_count": len(scored)})
    if not ranked:
        raise ValueError("None of the ligands produced a scored pose.")
    ranked.sort(key=lambda r: r["best_affinity_kcal_mol"])
    for position, row in enumerate(ranked, 1):
        row["rank"] = position
    return {"ranked": ranked, "ligand_count": len(ranked),
            "method": "Ligands ordered by the best-scoring pose of each.",
            "reference": VINA_REFERENCE,
            "limitations": (
                "Ranking different ligands against each other is the weakest "
                "thing a docking score is used for: the scoring function was "
                "built to pick a pose for one ligand, and it does not account "
                "for the different desolvation, strain and entropy costs of "
                "different molecules. Scores also drift with molecular size, "
                "so larger ligands tend to score better regardless of fit. "
                "Treat this as a shortlist to test, not a prediction of "
                "relative potency. " + SCORE_LIMITATIONS)}
