"""Comparative ensemble docking across user-supplied protein conformations.

Each receptor is docked independently with AutoDock Vina using a shared ligand
and search box. Scores are kept per conformer; they are not binding free
energies and must not be interpreted as measured affinity or function.
"""
from __future__ import annotations
import csv, json, os, re, shutil
from pathlib import Path
from . import core_docking as vina

STRUCTURE_SUFFIXES = {'.pdb', '.pdbqt', '.ent'}


def discover_receptors(folder: str) -> list[str]:
    root = Path(folder)
    if not root.is_dir():
        raise NotADirectoryError(folder)
    files = sorted(str(p) for p in root.iterdir()
                   if p.is_file() and p.suffix.lower() in STRUCTURE_SUFFIXES)
    if not files:
        raise ValueError('No PDB/PDBQT receptor files found in the selected folder.')
    return files


def _safe_stem(path: str) -> str:
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', Path(path).stem)[:80] or 'model'


def run_ensemble(receptors: list[str], ligand_pdbqt: str, output_dir: str,
                 executable: str = 'vina', centre=(0, 0, 0), size=(22, 22, 22),
                 exhaustiveness: int = 8, num_modes: int = 9,
                 energy_range: float = 3.0, seed: int | None = None,
                 ph: float = 7.4, site_annotation: str = 'Unspecified') -> dict:
    """Run Vina against each receptor; PDB receptors are converted with Babel."""
    if not receptors:
        raise ValueError('Select at least one protein conformation.')
    if not os.path.isfile(ligand_pdbqt):
        raise FileNotFoundError('Ligand PDBQT not found.')
    exe = shutil.which(executable) or (executable if os.path.isfile(executable) else None)
    if not exe:
        raise RuntimeError('AutoDock Vina was not found. Install Vina and select its executable.')
    outdir = Path(output_dir); outdir.mkdir(parents=True, exist_ok=True)
    rows, failures, pose_files = [], [], []
    for idx, receptor in enumerate(receptors, 1):
        if not os.path.isfile(receptor):
            failures.append({'receptor': receptor, 'error': 'File not found'})
            continue
        stem = _safe_stem(receptor)
        recqt = receptor
        try:
            if Path(receptor).suffix.lower() != '.pdbqt':
                recqt = str(outdir / f'{idx:03d}_{stem}_receptor.pdbqt')
                vina.prepare_pdbqt(receptor, recqt, is_receptor=True, ph=ph)
            out = str(outdir / f'{idx:03d}_{stem}_poses.pdbqt')
            args = vina.build_vina_command(exe, recqt, ligand_pdbqt, out,
                    centre, size, exhaustiveness=exhaustiveness,
                    num_modes=num_modes, energy_range=energy_range, seed=seed)
            run = vina.run_vina(args, out)
            if run.get('returncode') != 0:
                raise RuntimeError((run.get('stderr') or run.get('stdout') or 'Vina failed')[-1200:])
            scores = run.get('scores') or []
            if not scores:
                # Parse Vina's output file if stdout formatting differs.
                scores = vina.parse_vina_scores(run.get('stdout', ''))
            if not scores:
                raise RuntimeError('Vina completed but no score rows could be parsed.')
            pose_files.append(out)
            for rank, score in enumerate(scores, 1):
                rows.append({'conformation': Path(receptor).name, 'conformation_path': str(Path(receptor).resolve()),
                    'pose_rank': rank, 'vina_score_kcal_mol': score['affinity_kcal_mol'],
                    'rmsd_lower_A': score.get('rmsd_lower_A'), 'rmsd_upper_A': score.get('rmsd_upper_A'),
                    'site_annotation': site_annotation, 'pose_file': out})
        except Exception as exc:
            failures.append({'receptor': receptor, 'error': str(exc)})
    rows.sort(key=lambda x: x['vina_score_kcal_mol'])
    csv_path = str(outdir / 'ensemble_docking_summary.csv')
    fields = ['conformation','conformation_path','pose_rank','vina_score_kcal_mol','rmsd_lower_A','rmsd_upper_A','site_annotation','pose_file']
    with open(csv_path, 'w', newline='', encoding='utf-8') as fh:
        writer = csv.DictWriter(fh, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    best_by_model = {}
    for row in rows:
        best_by_model.setdefault(row['conformation'], row)
    return {'models_requested': len(receptors), 'models_scored': len(best_by_model),
        'poses_scored': len(rows), 'best_pose': rows[0] if rows else None,
        'best_by_conformation': list(best_by_model.values()), 'all_scores': rows,
        'failures': failures, 'summary_csv': csv_path, 'pose_files': pose_files,
        'site_annotation': site_annotation,
        'interpretation': ('Comparative docking hypothesis only. Scores rank poses under this Vina setup; they are not measured binding free energies. Differences across receptor conformations can reflect structure preparation, protonation, missing waters/cofactors, and scoring noise.'),
        'functional_limitations': ('Docking alone cannot determine inhibition, activation, increased/decreased activity, or absence of biological effect. Functional interpretation requires site/biology context and follow-up such as known active-site mapping, interaction analysis, molecular dynamics, biochemical assays, or literature evidence.')}


# ---------------------------------------------------------------------------
# Ensemble structure comparison, ligand interactions, and functional context.
# These calculations are geometric descriptors, not experimental evidence.
# ---------------------------------------------------------------------------
import math
import numpy as np


def _read_pdb_atoms(path, include_het=False):
    atoms = []
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            rec = line[:6].strip().upper()
            if rec not in ({"ATOM", "HETATM"} if include_het else {"ATOM"}):
                continue
            if len(line) < 54:
                continue
            try:
                atom = {
                    "record": rec, "serial": line[6:11].strip(),
                    "name": line[12:16].strip(), "altloc": line[16:17].strip(),
                    "resname": line[17:20].strip().upper(),
                    "chain": line[21:22].strip() or "_",
                    "resi": line[22:27].strip(),
                    "x": float(line[30:38]), "y": float(line[38:46]),
                    "z": float(line[46:54]),
                    "element": (line[76:78].strip().upper()
                                if len(line) >= 78 else ""),
                    "line": line.rstrip("\n")
                }
            except (ValueError, IndexError):
                continue
            if atom["altloc"] not in ("", "A"):
                continue
            if not atom["element"]:
                atom["element"] = re.sub(r"[^A-Za-z]", "", atom["name"])[:1].upper()
            atoms.append(atom)
    return atoms


def _pdbqt_atoms(path):
    atoms = []
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line[:6].strip().upper() not in {"ATOM", "HETATM"} or len(line) < 54:
                continue
            try:
                name = line[12:16].strip()
                typ = line[77:79].strip().upper() if len(line) >= 79 else ""
                element = re.sub(r"[^A-Z]", "", typ)[:1]
                if not element:
                    element = re.sub(r"[^A-Za-z]", "", name)[:1].upper()
                atoms.append({"name": name, "resname": line[17:20].strip().upper(),
                    "chain": line[21:22].strip() or "_", "resi": line[22:27].strip(),
                    "x": float(line[30:38]), "y": float(line[38:46]),
                    "z": float(line[46:54]), "element": element, "type": typ})
            except (ValueError, IndexError):
                continue
    return atoms


def _dist(a, b):
    return math.sqrt((a["x"]-b["x"])**2 + (a["y"]-b["y"])**2 + (a["z"]-b["z"])**2)


def _kabsch(moving, reference):
    """Return rotation and translations that superpose moving onto reference."""
    a = np.asarray(moving, dtype=float); b = np.asarray(reference, dtype=float)
    if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 3 or len(a) < 3:
        raise ValueError("At least three matched C-alpha atoms are needed for alignment.")
    ac, bc = a.mean(axis=0), b.mean(axis=0)
    u, _, vt = np.linalg.svd((a-ac).T @ (b-bc))
    d = np.linalg.det(u @ vt)
    corr = np.diag([1.0, 1.0, 1.0 if d >= 0 else -1.0])
    rot = u @ corr @ vt
    return rot, ac, bc


def _ca_map(path):
    result = {}
    for a in _read_pdb_atoms(path):
        if a["name"] == "CA":
            result[(a["chain"], a["resi"])] = np.array([a["x"], a["y"], a["z"]])
    return result


def align_ensemble(receptors, output_dir, reference_index=0):
    """Align PDB receptor conformations on common C-alpha atoms and write overlay-ready files."""
    if len(receptors) < 2:
        raise ValueError("Choose at least two PDB/PDBQT conformations for overlay.")
    if not 0 <= int(reference_index) < len(receptors):
        raise ValueError("Reference model index is out of range.")
    if any(Path(p).suffix.lower() == ".pdbqt" for p in receptors):
        raise ValueError("3D ensemble overlay requires PDB receptor files, not PDBQT.")
    maps = [_ca_map(p) for p in receptors]
    ref = maps[int(reference_index)]
    keys = set(ref)
    for mapping in maps:
        keys &= set(mapping)
    if len(keys) < 3:
        raise ValueError("The structures do not share at least three matching C-alpha positions.")
    ordered = sorted(keys)
    ref_xyz = np.array([ref[k] for k in ordered])
    outdir = Path(output_dir); outdir.mkdir(parents=True, exist_ok=True)
    aligned_dir = outdir / "aligned_models"; aligned_dir.mkdir(exist_ok=True)
    outpath = outdir / "aligned_protein_ensemble.pdb"
    rmsds, aligned_paths = [], []
    with outpath.open("w", encoding="utf-8") as out:
        for model_no, path in enumerate(receptors, 1):
            atoms = _read_pdb_atoms(path, include_het=True)
            if model_no-1 == int(reference_index):
                rot = np.eye(3); ac = ref_xyz.mean(axis=0); bc = ac
            else:
                mov = np.array([maps[model_no-1][k] for k in ordered])
                rot, ac, bc = _kabsch(mov, ref_xyz)
            fitted = (np.array([maps[model_no-1][k] for k in ordered])-ac) @ rot + bc
            rmsd = float(np.sqrt(np.mean(np.sum((fitted-ref_xyz)**2, axis=1))))
            rmsds.append({"model": Path(path).name, "aligned_ca_rmsd_A": rmsd,
                          "matched_ca_atoms": len(ordered)})
            aligned_lines = []
            out.write(f"MODEL     {model_no:4d}\n")
            for atom in atoms:
                xyz = (np.array([atom["x"], atom["y"], atom["z"]])-ac) @ rot + bc
                line = atom["line"]
                line = line[:30] + "".join(f"{v:8.3f}" for v in xyz) + line[54:]
                aligned_lines.append(line + "\n")
                out.write(line + "\n")
            out.write("ENDMDL\n")
            aligned_path = aligned_dir / f"{model_no:03d}_{_safe_stem(path)}_aligned.pdb"
            aligned_path.write_text("".join(aligned_lines) + "END\n", encoding="utf-8")
            aligned_paths.append(str(aligned_path))
        out.write("END\n")
    csvpath = outdir / "ensemble_alignment_rmsd.csv"
    with csvpath.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rmsds[0])); w.writeheader(); w.writerows(rmsds)
    return {"multi_model_pdb": str(outpath), "aligned_model_paths": aligned_paths,
            "alignment_csv": str(csvpath),
            "reference_model": Path(receptors[int(reference_index)]).name,
            "matched_ca_atoms": len(ordered), "models": rmsds,
            "method": "Kabsch least-squares superposition using common C-alpha atoms."}


def compare_ligand_poses(pose_files, output_dir):
    """Compare poses by atom-name-matched RMSD; no atom mapping is guessed."""
    parsed = []
    for path in pose_files:
        atoms = _pdbqt_atoms(path)
        by_name = {}
        for atom in atoms:
            if atom["name"]:
                by_name.setdefault(atom["name"], np.array([atom["x"], atom["y"], atom["z"]]))
        parsed.append((path, by_name))
    if len(parsed) < 2:
        raise ValueError("At least two pose files are required for pose comparison.")
    base_path, base = parsed[0]
    rows = []
    for path, atoms in parsed:
        common = sorted(set(base) & set(atoms))
        if len(common) < 3:
            rows.append({"pose": Path(path).name, "reference_pose": Path(base_path).name,
                         "matched_atoms": len(common), "rmsd_A": None,
                         "status": "Insufficient common atom names"})
            continue
        delta = np.array([base[k]-atoms[k] for k in common])
        rmsd = float(np.sqrt(np.mean(np.sum(delta*delta, axis=1))))
        rows.append({"pose": Path(path).name, "reference_pose": Path(base_path).name,
                     "matched_atoms": len(common), "rmsd_A": rmsd, "status": "Compared in supplied coordinates"})
    outdir = Path(output_dir); outdir.mkdir(parents=True, exist_ok=True)
    target = outdir / "ligand_pose_comparison.csv"
    with target.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    return {"rows": rows, "csv": str(target),
            "note": "RMSD is calculated without ligand re-fitting, using identical atom names in the supplied coordinate frames. For different receptor frames, align receptors and transform ligand poses consistently first."}


#: AutoDock atom types and the element each one stands for. A PDBQT carries
#: these in the element columns, so reading one as a plain PDB would make "OA"
#: an unknown element and lose every oxygen acceptor in the ligand.
AUTODOCK_ELEMENTS = {
    "C": "C", "A": "C", "N": "N", "NA": "N", "NS": "N", "NX": "N",
    "O": "O", "OA": "O", "OS": "O", "OX": "O", "S": "S", "SA": "S",
    "H": "H", "HD": "H", "HS": "H", "P": "P", "F": "F", "CL": "CL",
    "BR": "BR", "I": "I", "MG": "MG", "ZN": "ZN", "MN": "MN", "CA": "CA",
    "FE": "FE", "CU": "CU", "NI": "NI", "CO": "CO", "SI": "SI", "B": "B",
}


def pdbqt_to_pdb_block(pose_path, residue_name="LIG", chain="L"):
    """Rewrite a docked pose as a PDB HETATM block with real elements.

    Hydrogens in a PDBQT are the polar ones AutoDock kept, and they are
    carried through, because a hydrogen that is there lets the chemistry
    module test the full hydrogen-bond angle instead of falling back to
    heavy-atom geometry.
    """
    lines = []
    serial = 0
    for raw in Path(pose_path).read_text(encoding="utf-8", errors="replace").splitlines():
        if raw.startswith("ENDMDL"):
            break
        if not raw.startswith(("ATOM", "HETATM")):
            continue
        autodock = raw[77:79].strip().upper() if len(raw) > 77 else ""
        name = raw[12:16].strip()
        element = AUTODOCK_ELEMENTS.get(autodock)
        if element is None:
            guess = name[:2].upper()
            element = guess if guess in AUTODOCK_ELEMENTS else name[:1].upper()
            element = AUTODOCK_ELEMENTS.get(element, element)
        serial += 1
        lines.append(
            f"HETATM{serial:5d} {name[:4]:<4s} {residue_name:>3s} {chain}   1    "
            f"{raw[30:38]}{raw[38:46]}{raw[46:54]}  1.00  0.00"
            f"          {element:>2s}")
    if not lines:
        raise ValueError(f"No atoms were found in {pose_path}.")
    return "\n".join(lines) + "\nEND\n"


def interaction_fingerprint(receptor_path, ligand_pose_path, output_dir,
                            contact_cutoff=4.0, hbond_cutoff=3.5,
                            salt_cutoff=4.0, pi_cutoff=5.0,
                            ligand_smiles=None, ph=7.4, chemistry=True):
    """Residue-level interaction fingerprint for one receptor and one pose.

    The contact list and minimum distances are geometric. The interaction
    labels are not: when `chemistry` is on, every candidate is re-tested by
    core_interaction_chemistry, which perceives donors and acceptors, sets
    charges at `ph`, places polar hydrogens and applies published angle and
    offset criteria. A label then means the geometry passed those criteria,
    and the row carries the distances and angles it passed on.

    When the chemistry cannot run -- RDKit missing, a pose whose bond orders
    cannot be worked out -- the labels fall back to being distance candidates
    and both the row and the report say so, rather than presenting a candidate
    as a confirmed hydrogen bond.
    """
    receptor = _read_pdb_atoms(receptor_path)
    ligand = _pdbqt_atoms(ligand_pose_path)
    if not receptor or not ligand:
        raise ValueError("Could not read protein ATOM records and ligand pose atoms.")
    polar = {"N", "O", "S"}
    positive = {"LYS", "ARG", "HIS"}
    negative = {"ASP", "GLU"}
    aromatic = {"PHE", "TYR", "TRP", "HIS"}
    by_res = {}
    for ra in receptor:
        key = (ra["chain"], ra["resi"], ra["resname"])
        by_res.setdefault(key, []).append(ra)
    rows = []
    for (chain, resi, resname), atoms in by_res.items():
        ds = [(_dist(a, b), a, b) for a in atoms for b in ligand]
        if not ds:
            continue
        mind, pa, la = min(ds, key=lambda x: x[0])
        if mind > contact_cutoff:
            continue
        hbond = any(d <= hbond_cutoff and a["element"] in {"N","O"} and b["element"] in {"N","O"}
                    for d,a,b in ds)
        salt = (resname in positive or resname in negative) and any(
            d <= salt_cutoff and a["element"] in {"N","O"} and b["element"] in {"N","O"}
            for d,a,b in ds)
        aromatic_contact = resname in aromatic and any(
            d <= pi_cutoff and a["element"] in {"C","N"} and b["element"] in {"C","N"}
            for d,a,b in ds)
        hydrophobic = any(d <= contact_cutoff and a["element"] == "C" and b["element"] == "C"
                          for d,a,b in ds)
        rows.append({"chain": chain, "residue": resi, "resname": resname,
            "min_distance_A": round(float(mind), 3), "contact": True,
            "hbond_geometry_candidate": bool(hbond), "salt_bridge_geometry_candidate": bool(salt),
            "aromatic_pi_geometry_candidate": bool(aromatic_contact),
            "hydrophobic_contact_candidate": bool(hydrophobic),
            "protein_atom": pa["name"], "ligand_atom": la["name"]})
    for row in rows:
        row["interaction_typing"] = "distance candidate"
        row["interaction_types"] = []

    chemistry_report = None
    chemistry_error = ""
    if chemistry:
        try:
            from biointel import core_interaction_chemistry as chem
            chemistry_report = chem.interactions(
                receptor_path, pdbqt_to_pdb_block(ligand_pose_path),
                ligand_smiles=ligand_smiles, ph=ph)
            rows = _apply_chemistry(rows, chemistry_report)
        except Exception as error:
            chemistry_error = f"{type(error).__name__}: {error}"

    rows.sort(key=lambda x: x["min_distance_A"])
    outdir = Path(output_dir); outdir.mkdir(parents=True, exist_ok=True)
    target = outdir / (Path(ligand_pose_path).stem + "_interaction_fingerprint.csv")
    # Rows carry whichever geometry the chemistry confirmed for that residue,
    # so the column set is the union of the keys present, not the first row's.
    base_fields = ["chain", "residue", "resname", "min_distance_A", "contact",
                   "hbond_geometry_candidate", "salt_bridge_geometry_candidate",
                   "aromatic_pi_geometry_candidate",
                   "hydrophobic_contact_candidate", "protein_atom",
                   "ligand_atom", "interaction_typing", "interaction_types"]
    fields = list(base_fields)
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with target.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore",
                           restval="")
        w.writeheader()
        for row in rows:
            w.writerow({key: (", ".join(value) if isinstance(value, list) else value)
                        for key, value in row.items()})
    counts = {"contacts": len(rows),
              "hbond_geometry_candidates": sum(r["hbond_geometry_candidate"] for r in rows),
              "salt_bridge_geometry_candidates": sum(r["salt_bridge_geometry_candidate"] for r in rows),
              "aromatic_pi_geometry_candidates": sum(r["aromatic_pi_geometry_candidate"] for r in rows),
              "hydrophobic_contact_candidates": sum(r["hydrophobic_contact_candidate"] for r in rows)}
    if chemistry_report is not None:
        counts.update({f"{name}_confirmed": count for name, count
                       in chemistry_report["counts"].items()})
        method = ("Contacts and minimum distances are geometric. Interaction "
                  "labels come from core_interaction_chemistry: perceived "
                  "donors and acceptors, charges set from model-compound pKa "
                  f"values at pH {ph:g}, polar hydrogens from "
                  f"{chemistry_report['hydrogens']['protein']}, and the "
                  "published angle, offset and distance criteria listed in the "
                  "chemistry report. Rows the chemistry did not confirm are "
                  "marked as distance candidates.")
        limitations = chemistry_report["limitations"]
    else:
        method = ("Distance-based residue fingerprint. H-bond, salt-bridge and "
                  "pi labels are geometric candidates only; donor/acceptor "
                  "typing, protonation, ring geometry and water mediation are "
                  "not resolved."
                  + (f" Chemistry-aware typing was attempted and did not run: "
                     f"{chemistry_error}" if chemistry_error else
                     " Chemistry-aware typing was not requested."))
        limitations = ("A distance candidate is not an interaction: two atoms "
                       "3.2 A apart may have no hydrogen between them and no "
                       "geometry that would allow one.")
    return {"interactions": rows, "csv": str(target), "counts": counts,
            "chemistry": chemistry_report,
            "chemistry_error": chemistry_error,
            "interaction_typing": ("chemistry-aware" if chemistry_report is not None
                                   else "distance candidates only"),
            "method": method, "limitations": limitations}


def _apply_chemistry(rows, report):
    """Fold a chemistry report into the per-residue rows.

    The rows keep their shape so the table, the CSV and the heatmap carry on
    working; what changes is that a label now means a criterion was met, and
    the geometry that met it travels with the row.
    """
    from biointel.core_interaction_chemistry import _residue_of

    by_residue = {}
    for record in report.get("interactions", []):
        residue = _residue_of(record)
        if residue:
            by_residue.setdefault(residue, []).append(record)
    flag_for = {"hydrogen_bond": "hbond", "salt_bridge": "salt_bridge",
                "pi_stacking": "aromatic_pi", "cation_pi": "aromatic_pi",
                "hydrophobic": "hydrophobic_contact",
                "halogen_bond": "halogen_bond",
                "metal_coordination": "metal_coordination",
                "water_bridge": "water_bridge"}
    for row in rows:
        key = f"{row['resname']}{row['residue']}:{row['chain']}"
        records = by_residue.get(key, [])
        confirmed = {record["type"] for record in records}
        row["interaction_types"] = sorted(confirmed)
        row["interaction_typing"] = ("chemistry confirmed" if confirmed
                                     else "contact only")
        for kind, flag in flag_for.items():
            row[f"{flag}_confirmed"] = kind in confirmed
        for record in records:
            if record["type"] == "hydrogen_bond":
                row["hbond_distance_A"] = record.get("donor_acceptor_distance_A")
                row["hbond_angle_deg"] = record.get(
                    "donor_hydrogen_acceptor_angle_deg",
                    record.get("antecedent_donor_acceptor_angle_deg"))
                row["hbond_donor_side"] = record.get("donor_side", "")
            elif record["type"] == "salt_bridge":
                row["salt_bridge_distance_A"] = record.get("centroid_distance_A")
            elif record["type"] == "pi_stacking":
                row["stacking_distance_A"] = record.get("centroid_distance_A")
                row["stacking_angle_deg"] = record.get("interplanar_angle_deg")
                row["stacking_offset_A"] = record.get("centroid_offset_A")
                row["stacking_geometry"] = record.get("geometry", "")
            elif record["type"] == "cation_pi":
                row["cation_pi_distance_A"] = record.get("centroid_distance_A")
    return rows


def compare_site_context(interactions, active_residues=None, allosteric_residues=None):
    """Classify contacts against user-provided residue annotations."""
    def norm(values):
        return {str(v).strip().upper().replace(" ", "") for v in (values or []) if str(v).strip()}
    active, allo = norm(active_residues), norm(allosteric_residues)
    out = []
    for item in interactions:
        key = f'{item.get("chain","_")}:{item.get("residue","")}'.upper()
        bare = str(item.get("residue","")).upper()
        if key in active or bare in active:
            context = "Active-site annotated contact"
        elif key in allo or bare in allo:
            context = "Allosteric-site annotated contact"
        else:
            context = "Unannotated contact"
        out.append({**item, "site_context": context})
    return {"rows": out, "active_site_contacts": sum(x["site_context"].startswith("Active") for x in out),
            "allosteric_site_contacts": sum(x["site_context"].startswith("Allosteric") for x in out),
            "unannotated_contacts": sum(x["site_context"].startswith("Unannotated") for x in out),
            "note": "Site labels are based only on residue numbers supplied by the user. Unannotated does not mean biologically inactive."}


def build_functional_impact_report(docking_rows, interaction_results,
                                   site_context=None, evidence_notes=""):
    """Generate conservative, traceable hypotheses; never infer activity from score alone."""
    rows = docking_rows or []
    scores = [float(r["vina_score_kcal_mol"]) for r in rows if r.get("vina_score_kcal_mol") is not None]
    counts = (interaction_results or {}).get("counts", {})
    active = (site_context or {}).get("active_site_contacts", 0)
    allo = (site_context or {}).get("allosteric_site_contacts", 0)
    hypotheses = []
    if active:
        hypotheses.append({"hypothesis": "Possible active-site occupancy / competitive interference",
            "basis": f"{active} geometrically annotated active-site residue contacts.",
            "confidence": "Binding-site hypothesis only",
            "next_evidence": "Compare with substrate/cofactor pose; enzyme kinetics and substrate competition assays."})
    if allo:
        hypotheses.append({"hypothesis": "Possible allosteric modulation",
            "basis": f"{allo} geometrically annotated allosteric-site residue contacts.",
            "confidence": "Binding-site hypothesis only",
            "next_evidence": "Conformational dynamics, known allosteric network analysis, and activity assays."})
    if not hypotheses:
        hypotheses.append({"hypothesis": "Binding mode not assigned to a known active or allosteric site",
            "basis": "No contacts matched user-supplied functional residue annotations.",
            "confidence": "Unclassified",
            "next_evidence": "Curate experimentally supported functional residues and compare binding-site location."})
    return {"title": "Binding-to-function evidence report",
        "docking_pose_count": len(rows), "best_vina_score_kcal_mol": min(scores) if scores else None,
        "interaction_counts": counts, "hypotheses": hypotheses,
        "possible_activity_outcomes": ["Inhibition", "Activation", "Stabilization",
            "Destabilization", "Altered protein interactions", "No measurable functional effect"],
        "evidence_notes": str(evidence_notes).strip(),
        "interpretation": "These are alternatives to investigate, not predicted outcomes. Docking and geometric contacts do not establish binding, inhibition, activation, increased/decreased activity, or no effect.",
        "required_validation": ["Independent binding assay", "Functional biochemical/cellular assay",
            "Appropriate positive and negative controls", "Molecular dynamics or other conformational evidence where justified",
            "Literature/experimental validation of functional-site annotations"]}


def molecular_dynamics_readiness():
    """Report whether OpenMM is installed; do not substitute docking Monte Carlo for MD."""
    try:
        import openmm
        return {"available": True, "version": getattr(openmm, "__version__", "installed"),
                "status": "OpenMM is available. A prepared system, force field, solvent/ions and validated parameters are still required before MD."}
    except Exception as exc:
        return {"available": False, "version": None,
                "status": "OpenMM is not available in this Python environment. Install it via conda-forge; no MD trajectory was generated.",
                "error": str(exc)[:300]}


def write_ensemble_viewer_html(structure_paths, output_html, pose_path=None):
    """Create a local 3Dmol.js multi-model viewer, reusing the Structure viewer's renderer."""
    import html as html_lib
    models = []
    for path in structure_paths:
        if Path(path).suffix.lower() in {".pdb", ".ent"}:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                models.append({"name": Path(path).name, "data": fh.read()})
    ligand = ""
    if pose_path and os.path.isfile(pose_path):
        with open(pose_path, "r", encoding="utf-8", errors="replace") as fh:
            ligand = fh.read()
    if not models:
        raise ValueError("No PDB structures are available for the 3D overlay.")
    payload = json.dumps({"models": models, "ligand": ligand}).replace("</", "<\\/")
    page = """<!doctype html><html><head><meta charset="utf-8"><title>BIOINTELLIGENCE Ensemble Viewer</title>
<script src="https://3Dmol.org/build/3Dmol-min.js"></script>
<style>html,body{margin:0;width:100%;height:100%;font:14px Arial;background:#f4f8fc;color:#17324d}
#bar{padding:10px;background:#e7f1fa;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
#v{height:calc(100% - 54px);width:100%}button,select{padding:7px;border:1px solid #9bb8d2;border-radius:6px;background:white}
#msg{color:#42627e}</style></head><body><div id="bar"><b>BIOINTELLIGENCE · Conformation ensemble</b>
<select id="mode"><option value="overlay">Overlay all conformations</option><option value="single">Show selected conformation</option></select>
<select id="pick"></select><button onclick="renderModels()">Apply</button><label><input id="lig" type="checkbox" checked> Show ligand pose</label>
<span id="msg"></span></div><div id="v"></div><script>
const DATA=__PAYLOAD__; let viewer=$3Dmol.createViewer(document.getElementById('v'),{backgroundColor:'white'}); 
const pick=document.getElementById('pick'); DATA.models.forEach((m,i)=>{let o=document.createElement('option');o.value=i;o.textContent=m.name;pick.appendChild(o)});
function renderModels(){viewer.clear();let mode=document.getElementById('mode').value, selected=+pick.value, count=0;
DATA.models.forEach((m,i)=>{if(mode==='single'&&i!==selected)return;let model=viewer.addModel(m.data,'pdb');let color=['#2878b5','#e07a35','#239b79','#8e63b5','#c64e73','#82933c'][i%6];
model.setStyle({}, {cartoon:{color:color,opacity:mode==='overlay'?0.52:1}});
count++;});
if(document.getElementById('lig').checked&&DATA.ligand){viewer.addModel(DATA.ligand,'pdbqt');viewer.setStyle({model:count},{stick:{colorscheme:'greenCarbon',radius:0.22},sphere:{colorscheme:'greenCarbon',scale:0.25}});}
viewer.zoomTo();viewer.render();document.getElementById('msg').textContent=count+' conformation(s) loaded. Overlay is a visual comparison, not a dynamic trajectory.';}
document.getElementById('mode').addEventListener('change',renderModels);document.getElementById('lig').addEventListener('change',renderModels);
window.addEventListener('resize',()=>{viewer.resize();viewer.render()});renderModels();
</script></body></html>"""
    page = page.replace("__PAYLOAD__", payload)
    target = Path(output_html); target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page, encoding="utf-8")
    return str(target)


def write_interaction_heatmap(interaction_by_model, output_csv):
    """Write a residue × conformation binary/typed fingerprint matrix as CSV."""
    residues = sorted({f'{r.get("chain","_")}:{r.get("residue","")}:{r.get("resname","")}'
                       for rows in interaction_by_model.values() for r in rows})
    models = list(interaction_by_model)
    with open(output_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["residue", *models])
        for residue in residues:
            vals = []
            for model in models:
                hits = [r for r in interaction_by_model[model]
                        if f'{r.get("chain","_")}:{r.get("residue","")}:{r.get("resname","")}' == residue]
                vals.append("contact" if hits else "")
            w.writerow([residue, *vals])
    return output_csv


def split_vina_pose_models(pose_file, output_dir):
    """Split a Vina multi-MODEL PDBQT output into one PDBQT per pose."""
    outdir = Path(output_dir); outdir.mkdir(parents=True, exist_ok=True)
    blocks, current, in_model = [], [], False
    with open(pose_file, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            rec = line[:6].strip().upper()
            if rec == "MODEL":
                if current: blocks.append(current)
                current = []; in_model = True
            elif rec == "ENDMDL":
                if current: blocks.append(current)
                current = []; in_model = False
            elif rec in {"ATOM", "HETATM"}:
                current.append(line)
    if current: blocks.append(current)
    if not blocks:
        # Some versions omit MODEL records; treat the file as one pose.
        with open(pose_file, "r", encoding="utf-8", errors="replace") as fh:
            block = [line for line in fh if line[:6].strip().upper() in {"ATOM","HETATM"}]
        if block: blocks = [block]
    paths = []
    for i, block in enumerate(blocks, 1):
        target = outdir / f"{Path(pose_file).stem}_pose_{i:02d}.pdbqt"
        target.write_text("".join(block) + "END\n", encoding="utf-8")
        paths.append(str(target))
    return paths


def write_interaction_heatmap_html(interaction_by_model, output_html):
    """Create a readable residue-by-conformation contact heatmap."""
    import html as html_lib
    residues = sorted({f'{r.get("chain","_")}:{r.get("residue","")}:{r.get("resname","")}'
                       for rows in interaction_by_model.values() for r in rows})
    models = list(interaction_by_model)
    cells = []
    for residue in residues:
        row = [f"<th>{html_lib.escape(residue)}</th>"]
        for model in models:
            hit = any(f'{r.get("chain","_")}:{r.get("residue","")}:{r.get("resname","")}' == residue
                      for r in interaction_by_model[model])
            row.append("<td class='hit' title='Contact detected'>●</td>" if hit else "<td></td>")
        cells.append("<tr>" + "".join(row) + "</tr>")
    header = "".join(f"<th>{html_lib.escape(str(m))}</th>" for m in models)
    doc = ("<!doctype html><html><head><meta charset='utf-8'><title>Interaction fingerprint heatmap</title>"
        "<style>body{font:14px Arial;margin:24px;color:#17324d}table{border-collapse:collapse}th,td{border:1px solid #d6e1eb;padding:7px;text-align:center}"
        "th{background:#eaf3fb;position:sticky;top:0}.hit{background:#b9e7dc;color:#08785d;font-weight:bold}td{min-width:32px}"
        "tr:nth-child(even){background:#f7fafc}</style></head><body><h2>Residue × conformation interaction fingerprint</h2>"
        "<p>● indicates a residue-level geometric contact in that conformation.</p><table><tr><th>Residue</th>"
        + header + "</tr>" + "".join(cells) + "</table></body></html>")
    target = Path(output_html); target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding="utf-8")
    return str(target)


def transform_pose_to_reference_frame(pose_path, moving_receptor, reference_receptor, output_path):
    """Transform a pose from its receptor frame into the reference receptor frame."""
    moving, reference = _ca_map(moving_receptor), _ca_map(reference_receptor)
    keys = sorted(set(moving) & set(reference))
    if len(keys) < 3:
        raise ValueError("Fewer than three common C-alpha atoms; cannot transform ligand pose.")
    mov = np.array([moving[k] for k in keys]); ref = np.array([reference[k] for k in keys])
    rot, ac, bc = _kabsch(mov, ref)
    with open(pose_path, "r", encoding="utf-8", errors="replace") as src, \
         open(output_path, "w", encoding="utf-8") as dst:
        for line in src:
            if line[:6].strip().upper() in {"ATOM", "HETATM"} and len(line) >= 54:
                try:
                    xyz = np.array([float(line[30:38]), float(line[38:46]), float(line[46:54])])
                    xyz = (xyz-ac) @ rot + bc
                    line = line[:30] + "".join(f"{v:8.3f}" for v in xyz) + line[54:]
                except ValueError:
                    pass
            dst.write(line)
    return output_path


def analyze_md_trajectory(topology_path, trajectory_path, output_dir,
                          selection="protein"):
    """Analyse an existing MD trajectory with MDTraj; never labels docking Monte Carlo as MD."""
    try:
        import mdtraj as md
    except Exception as exc:
        raise RuntimeError("MD trajectory analysis requires MDTraj. Install with `pip install mdtraj`.") from exc
    traj = md.load(trajectory_path, top=topology_path)
    atom_indices = traj.topology.select(selection)
    if len(atom_indices) < 3:
        raise ValueError(f"MD selection {selection!r} contains fewer than three atoms.")
    sub = traj.atom_slice(atom_indices)
    # MDTraj coordinates are nm; output distances in Å for familiar structural units.
    aligned = sub[:]
    aligned.superpose(aligned, 0)
    rmsd = md.rmsd(aligned, aligned, 0) * 10.0
    rmsf = md.rmsf(aligned, aligned, 0) * 10.0
    rg = md.compute_rg(aligned) * 10.0
    outdir = Path(output_dir); outdir.mkdir(parents=True, exist_ok=True)
    per_frame = outdir / "md_per_frame_metrics.csv"
    with per_frame.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["frame", "time_ps", "RMSD_A", "radius_of_gyration_A"])
        for i in range(aligned.n_frames):
            time_ps = float(aligned.time[i]) if aligned.time is not None else float(i)
            w.writerow([i, time_ps, float(rmsd[i]), float(rg[i])])
    per_atom = outdir / "md_per_atom_rmsf.csv"
    with per_atom.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["atom_index", "atom_name", "residue", "RMSF_A"])
        for local_i, original_i in enumerate(atom_indices):
            atom = traj.topology.atom(int(original_i))
            w.writerow([int(original_i), atom.name, str(atom.residue), float(rmsf[local_i])])
    return {"frames": int(aligned.n_frames), "selected_atoms": int(len(atom_indices)),
        "mean_rmsd_A": float(np.mean(rmsd)), "max_rmsd_A": float(np.max(rmsd)),
        "mean_radius_of_gyration_A": float(np.mean(rg)),
        "mean_rmsf_A": float(np.mean(rmsf)), "per_frame_csv": str(per_frame),
        "per_atom_csv": str(per_atom),
        "method": "Imported MD trajectory analysis with MDTraj; coordinates aligned to frame 0. RMSF is per selected atom.",
        "limitations": "This analyses an existing trajectory; it does not generate an MD simulation or establish ligand binding or functional effect."}
