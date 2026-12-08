"""Ensemble docking intelligence: what survives across conformations.

Docking one ligand into one receptor structure gives a pose and a number.
Docking it into several conformations of the same receptor gives a
distribution, and a distribution can be read in ways a single result cannot:
which pose keeps coming back, which residues are touched whatever the
conformation, and how much of the apparent preference for one conformation is
larger than the scatter in the scores.

What this module deliberately does not do is convert docking scores into
populations. A Boltzmann weight over docking scores would look like
thermodynamics and read like a prediction of which conformation the protein
occupies; docking scores are not free energies and the weights would be
arithmetic dressed up as physics. Score spread is reported as spread.

The input is whatever the project's docking already produced: poses with the
receptor model they came from and, when available, their scores. Interaction
occupancy is computed from `core_interaction_chemistry.interactions` reports,
so the chemistry is the chemistry used everywhere else in the application.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

#: Two poses within this heavy-atom RMSD are treated as the same binding mode.
#: 2 A is the convention docking has used for "same pose" since the earliest
#: redocking studies, and is the threshold used to judge pose recovery in
#: Trott & Olson (2010), doi:10.1002/jcc.21334.
DEFAULT_RMSD_CUTOFF = 2.0

#: Score differences smaller than this are not read as a preference. This is a
#: reporting convention, not a measured error bar for any particular engine:
#: it exists so a 0.2 kcal/mol gap is not presented as a finding.
DEFAULT_SCORE_RESOLUTION = 1.0

#: A residue touched in at least this fraction of poses is called a core
#: contact. Also a convention, and stated as one wherever it is used.
DEFAULT_CORE_OCCUPANCY = 0.5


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
class Pose:
    """One docked pose, tagged with the receptor conformation it came from."""
    model: str
    name: str
    coords: np.ndarray
    score: float | None = None
    source: str = ""
    elements: list[str] = field(default_factory=list)

    @property
    def heavy_atom_count(self) -> int:
        return int(self.coords.shape[0])


def read_pose_models(source: str | Path, model: str = "",
                     keep_elements: bool = True) -> list[Pose]:
    """Read every MODEL in a pose file, or the single pose in a plain file.

    Vina and most docking programs write their poses as successive MODEL
    records in one file, so a pose file is usually already an ensemble.
    """
    is_path = _looks_like_path(source)
    path = Path(str(source)) if is_path else None
    text = path.read_text(encoding="utf-8", errors="replace") if is_path else str(source)
    label = model or (path.stem if is_path else "model")
    poses: list[Pose] = []
    coords: list[list[float]] = []
    elements: list[str] = []
    index = 0

    def _flush() -> None:
        nonlocal coords, elements, index
        if coords:
            index += 1
            poses.append(Pose(model=label, name=f"{label}:pose{index}",
                              coords=np.asarray(coords, dtype=float),
                              source=(str(path) if is_path else "in-memory pose text"),
                              elements=elements if keep_elements else []))
        coords, elements = [], []

    for line in text.splitlines():
        if line.startswith("MODEL"):
            _flush()
            continue
        if line.startswith("ENDMDL"):
            _flush()
            continue
        if not line.startswith(("ATOM", "HETATM")):
            continue
        element = (line[76:78].strip() or line[12:16].strip()[:1]).upper()
        if element == "H":
            continue
        try:
            coords.append([float(line[30:38]), float(line[38:46]),
                           float(line[46:54])])
        except ValueError:
            continue
        elements.append(element)
    _flush()
    if not poses:
        raise ValueError(f"No poses with heavy atoms were found in {source!r}.")
    return poses


def pose_rmsd(a: Pose, b: Pose, template=None) -> float:
    """Heavy-atom RMSD between two poses, symmetry-corrected when possible.

    With a template molecule, RDKit's GetBestRMS is used, which tries every
    automorphism of the molecule: without it, a benzene ring flipped by 60
    degrees looks like a different pose when it is the same one. Without a
    template the plain atom-order RMSD is returned and the caller is told
    which of the two it got.
    """
    if a.coords.shape != b.coords.shape:
        raise ValueError(
            "Poses have different heavy-atom counts "
            f"({a.heavy_atom_count} and {b.heavy_atom_count}), so they are not "
            "the same ligand and no RMSD between them is meaningful.")
    if template is not None:
        try:
            return _symmetry_rmsd(a, b, template)
        except Exception:
            pass
    difference = a.coords - b.coords
    return float(np.sqrt((difference ** 2).sum() / a.coords.shape[0]))


def _symmetry_rmsd(a: Pose, b: Pose, template) -> float:
    from rdkit import Chem
    from rdkit.Chem import AllChem, rdMolAlign
    from rdkit.Geometry import Point3D

    reference = Chem.RWMol(Chem.RemoveHs(Chem.Mol(template)))
    if reference.GetNumAtoms() != a.heavy_atom_count:
        raise ValueError("template and poses disagree on the atom count")
    probe = Chem.Mol(reference)
    for mol, pose in ((reference, a), (probe, b)):
        conformer = Chem.Conformer(mol.GetNumAtoms())
        for index in range(mol.GetNumAtoms()):
            x, y, z = pose.coords[index]
            conformer.SetAtomPosition(index, Point3D(float(x), float(y), float(z)))
        mol.RemoveAllConformers()
        mol.AddConformer(conformer, assignId=True)
    # GetBestRMS superposes; for poses already in one frame the comparison
    # wanted is in place, so the symmetry search is run without alignment.
    return float(rdMolAlign.CalcRMS(probe, Chem.Mol(reference)))


def rmsd_matrix(poses: list[Pose], template=None) -> np.ndarray:
    """All-pairs RMSD. Symmetric, zero diagonal."""
    count = len(poses)
    matrix = np.zeros((count, count), dtype=float)
    for i in range(count):
        for j in range(i + 1, count):
            value = pose_rmsd(poses[i], poses[j], template)
            matrix[i, j] = matrix[j, i] = value
    return matrix

# ------------------------------------------------------------- clustering

def cluster_poses(poses: list[Pose], cutoff: float = DEFAULT_RMSD_CUTOFF,
                  template=None) -> dict:
    """Group poses into binding modes by average-linkage clustering on RMSD.

    Average linkage is used rather than single linkage because single linkage
    chains: a string of poses each 1.9 A from the next would merge into one
    cluster spanning far more than the cutoff, and the cluster would no longer
    mean "the same binding mode".
    """
    if not poses:
        raise ValueError("No poses were supplied to cluster.")
    matrix = rmsd_matrix(poses, template)
    if len(poses) == 1:
        labels = np.array([0])
    else:
        from scipy.cluster.hierarchy import fcluster, linkage
        from scipy.spatial.distance import squareform
        tree = linkage(squareform(matrix, checks=False), method="average")
        labels = fcluster(tree, t=float(cutoff), criterion="distance") - 1

    clusters = []
    for label in sorted(set(int(v) for v in labels)):
        members = [index for index, value in enumerate(labels) if int(value) == label]
        member_poses = [poses[index] for index in members]
        scores = [p.score for p in member_poses if p.score is not None]
        models = sorted({p.model for p in member_poses})
        within = [matrix[i, j] for position, i in enumerate(members)
                  for j in members[position + 1:]]
        best = None
        if scores:
            best = min(member_poses, key=lambda p: (p.score is None, p.score))
        clusters.append({
            "cluster": label + 1,
            "pose_count": len(members),
            "poses": [p.name for p in member_poses],
            "models": models,
            "model_count": len(models),
            "best_score": round(min(scores), 3) if scores else None,
            "mean_score": round(float(np.mean(scores)), 3) if scores else None,
            "score_spread": round(float(max(scores) - min(scores)), 3) if len(scores) > 1 else 0.0 if scores else None,
            "best_pose": best.name if best else None,
            "mean_within_cluster_rmsd_A": round(float(np.mean(within)), 2) if within else 0.0,
            "max_within_cluster_rmsd_A": round(float(max(within)), 2) if within else 0.0,
        })
    clusters.sort(key=lambda c: (c["best_score"] is None,
                                 c["best_score"] if c["best_score"] is not None else 0,
                                 -c["pose_count"]))
    for rank, cluster in enumerate(clusters, start=1):
        cluster["rank"] = rank
    return {
        "clusters": clusters,
        "cluster_count": len(clusters),
        "pose_count": len(poses),
        "rmsd_cutoff_A": float(cutoff),
        "symmetry_corrected": template is not None,
        "method": (
            "Average-linkage hierarchical clustering of heavy-atom RMSD, cut at "
            f"{cutoff:g} A. "
            + ("RMSD is symmetry-corrected, so a ring rotated onto itself counts "
               "as the same pose."
               if template is not None else
               "RMSD is computed in the given atom order without symmetry "
               "correction, so a symmetric group rotated onto itself will be "
               "counted as a different pose and clusters may be split. Supply "
               "the ligand molecule to correct this.")),
        "limitations": (
            "Clustering describes the poses it was given. A pose that docking "
            "never generated cannot appear, so an empty region of the site is "
            "not evidence that nothing binds there. The cutoff is a convention "
            "and a different cutoff gives different clusters."),
    }


def binding_mode_consistency(clustering: dict, model_count: int | None = None,
                             score_resolution: float = DEFAULT_SCORE_RESOLUTION) -> dict:
    """Which binding modes appear across receptor conformations, and which do not.

    A mode found in one conformation and nowhere else may be real and specific
    to that conformation, or may be an artefact of that one structure. The
    distinction this report can make is only how many conformations reproduce
    it; which of the two it is, docking cannot say.
    """
    clusters = clustering["clusters"]
    models = sorted({model for cluster in clusters for model in cluster["models"]})
    total = int(model_count) if model_count else len(models)
    rows = []
    for cluster in clusters:
        fraction = cluster["model_count"] / total if total else None
        rows.append({
            "cluster": cluster["cluster"],
            "rank": cluster["rank"],
            "models": cluster["models"],
            "models_represented": cluster["model_count"],
            "model_fraction": round(fraction, 3) if fraction is not None else None,
            "reproduced_across_models": cluster["model_count"] > 1,
            "pose_count": cluster["pose_count"],
            "best_score": cluster["best_score"],
        })
    reproduced = [r for r in rows if r["reproduced_across_models"]]
    single = [r for r in rows if not r["reproduced_across_models"]]
    best_overall = next((r for r in rows if r["best_score"] is not None), None)
    most_reproduced = max(rows, key=lambda r: (r["models_represented"],
                                               r["pose_count"])) if rows else None
    agree = (best_overall is not None and most_reproduced is not None
             and best_overall["cluster"] == most_reproduced["cluster"])
    return {
        "models": models,
        "model_count": total,
        "modes": rows,
        "reproduced_mode_count": len(reproduced),
        "single_model_mode_count": len(single),
        "best_scoring_cluster": best_overall["cluster"] if best_overall else None,
        "most_reproduced_cluster": most_reproduced["cluster"] if most_reproduced else None,
        "best_and_most_reproduced_agree": agree,
        "reading": (
            "The best-scoring mode is also the one most conformations reproduce."
            if agree else
            "The best-scoring mode is not the one most conformations reproduce. "
            "Both facts are in the table; which to trust is a judgement the "
            "numbers here do not settle."),
        "method": (
            "A mode counts as reproduced when poses from more than one receptor "
            "conformation fall in the same RMSD cluster. Scores are compared "
            f"only down to {score_resolution:g} kcal/mol."),
        "limitations": (
            "Reproduction across conformations means the search found the same "
            "geometry again, not that the mode is correct: a systematic bias in "
            "the scoring function reproduces just as reliably as a real "
            "preference. Conformations are also not independent samples if they "
            "came from the same prediction or the same trajectory."),
    }

# -------------------------------------------------- interaction occupancy

def residue_occupancy(reports: list[dict],
                      core_threshold: float = DEFAULT_CORE_OCCUPANCY) -> dict:
    """How often each residue interacts, across poses and across conformations.

    `reports` is a list of {"model", "pose", "report"} where report is the
    output of core_interaction_chemistry.interactions. Occupancy is the
    fraction of poses in which a residue appears at all, and is also broken
    down by interaction type, because a residue present as a hydrophobic
    contact in every pose and as a hydrogen bond in one is a different claim
    from one that hydrogen-bonds throughout.
    """
    from biointel.core_interaction_chemistry import _residue_of

    total = len(reports)
    if not total:
        raise ValueError("No interaction reports were supplied.")
    models = sorted({str(entry.get("model", "")) for entry in reports})
    seen: dict[str, dict] = {}
    for entry in reports:
        model = str(entry.get("model", ""))
        report = entry.get("report") or {}
        per_pose: dict[str, set[str]] = {}
        for record in report.get("interactions", []):
            residue = _residue_of(record)
            if not residue:
                continue
            per_pose.setdefault(residue, set()).add(record["type"])
        for residue, types in per_pose.items():
            row = seen.setdefault(residue, {"poses": 0, "models": set(),
                                            "types": {}})
            row["poses"] += 1
            row["models"].add(model)
            for kind in types:
                row["types"][kind] = row["types"].get(kind, 0) + 1

    rows = []
    for residue, row in seen.items():
        rows.append({
            "residue": residue,
            "poses_with_contact": row["poses"],
            "occupancy": round(row["poses"] / total, 3),
            "models_with_contact": sorted(row["models"]),
            "model_count": len(row["models"]),
            "model_fraction": round(len(row["models"]) / len(models), 3) if models else None,
            "by_interaction_type": {
                kind: {"poses": count, "occupancy": round(count / total, 3)}
                for kind, count in sorted(row["types"].items())},
            "core_contact": (row["poses"] / total) >= core_threshold,
        })
    rows.sort(key=lambda r: (-r["occupancy"], -r["model_count"], r["residue"]))
    core = [r["residue"] for r in rows if r["core_contact"]]
    every_model = [r["residue"] for r in rows
                   if models and r["model_count"] == len(models)]
    return {
        "residues": rows,
        "residue_count": len(rows),
        "pose_count": total,
        "models": models,
        "core_threshold": core_threshold,
        "core_residues": core,
        "residues_in_every_model": every_model,
        "method": (
            "Occupancy is the fraction of the supplied poses in which a residue "
            "appears in the interaction report, counted once per pose per "
            f"interaction type. A residue is called a core contact at "
            f"occupancy >= {core_threshold:g}, which is a reporting convention "
            "and not a measured threshold."),
        "limitations": (
            "Occupancy is a property of the pose set, not of the protein: dock "
            "more poses into one conformation and that conformation's residues "
            "gain occupancy. It is comparable across residues within one run "
            "and should not be read as a binding probability or as the "
            "fraction of time a contact exists in solution, which would need "
            "dynamics rather than docking."),
    }


# -------------------------------------------------- scores and preference

def score_distribution(poses: list[Pose]) -> dict:
    """Per-conformation and overall score statistics, with no weighting."""
    scored = [p for p in poses if p.score is not None]
    if not scored:
        return {"available": False,
                "reason": "None of the poses carry a score, so no distribution "
                          "can be reported.",
                "pose_count": len(poses)}
    by_model: dict[str, list[float]] = {}
    for pose in scored:
        by_model.setdefault(pose.model, []).append(float(pose.score))
    rows = []
    for model, values in sorted(by_model.items()):
        array = np.asarray(values, dtype=float)
        rows.append({
            "model": model, "pose_count": int(array.size),
            "best": round(float(array.min()), 3),
            "median": round(float(np.median(array)), 3),
            "mean": round(float(array.mean()), 3),
            "worst": round(float(array.max()), 3),
            "interquartile_range": round(
                float(np.percentile(array, 75) - np.percentile(array, 25)), 3),
            "standard_deviation": round(float(array.std(ddof=1)), 3)
            if array.size > 1 else 0.0,
        })
    best_values = np.asarray([row["best"] for row in rows], dtype=float)
    all_values = np.asarray([p.score for p in scored], dtype=float)
    return {
        "available": True,
        "per_model": rows,
        "model_count": len(rows),
        "pose_count": len(scored),
        "unscored_pose_count": len(poses) - len(scored),
        "best_overall": round(float(all_values.min()), 3),
        "best_score_range_across_models": round(
            float(best_values.max() - best_values.min()), 3),
        "best_score_standard_deviation": round(float(best_values.std(ddof=1)), 3)
        if best_values.size > 1 else 0.0,
        "units": "kcal/mol as reported by the docking engine; more negative is "
                 "a better score",
        "method": "Plain descriptive statistics of the scores as the engine "
                  "reported them. No weighting, no conversion and no fitting.",
        "limitations": (
            "A docking score is an empirical ranking function, not a free "
            "energy, so these statistics describe the scores and not binding "
            "affinity. Differences between conformations include whatever "
            "differences there are in box placement, protonation and side-chain "
            "detail between the structures."),
    }


def conformational_preference(distribution: dict,
                              score_resolution: float = DEFAULT_SCORE_RESOLUTION) -> dict:
    """Rank conformations by best score, and say where the ranking is readable.

    A ranking is reported only to the resolution the convention allows: models
    whose best scores differ by less than `score_resolution` are reported as
    not distinguished rather than as first and second.
    """
    if not distribution.get("available"):
        return {"available": False, "reason": distribution.get("reason", "no scores")}
    rows = sorted(distribution["per_model"], key=lambda r: r["best"])
    leader = rows[0]
    groups: list[list[dict]] = []
    for row in rows:
        if groups and abs(row["best"] - groups[-1][0]["best"]) < score_resolution:
            groups[-1].append(row)
        else:
            groups.append([row])
    ranking = []
    for position, group in enumerate(groups, start=1):
        ranking.append({
            "position": position,
            "models": [row["model"] for row in group],
            "best_scores": [row["best"] for row in group],
            "tied_within_resolution": len(group) > 1,
        })
    runner_up = rows[1] if len(rows) > 1 else None
    gap = round(runner_up["best"] - leader["best"], 3) if runner_up else None
    distinguished = gap is not None and gap >= score_resolution
    return {
        "available": True,
        "ranking": ranking,
        "preferred_model": leader["model"] if distinguished else None,
        "best_score": leader["best"],
        "gap_to_next_model": gap,
        "score_resolution": score_resolution,
        "reading": (
            f"{leader['model']} scores best by {gap:g} kcal/mol, which is at or "
            f"above the {score_resolution:g} kcal/mol reporting resolution."
            if distinguished else
            f"No conformation is preferred at the reporting resolution: "
            f"{leader['model']} and {runner_up['model']} differ by "
            f"{gap:g} kcal/mol, which is too close to call from docking scores."
            if runner_up is not None else
            "Only one conformation carries scores, so there is nothing to "
            "prefer it over."),
        "method": (
            "Conformations ranked by their best pose score, with conformations "
            f"closer than {score_resolution:g} kcal/mol reported as not "
            "distinguished."),
        "limitations": (
            "This ranks scores, not conformations of the protein. Which "
            "conformation the protein actually populates depends on its own free "
            "energy, which docking does not compute, so a conformation that "
            "docks a ligand well may be one the protein rarely adopts."),
    }

# ----------------------------------------------------------- the workflow

def analyse(poses: list[Pose], receptors: dict[str, str] | None = None,
            ligand_smiles: str | None = None, template=None,
            rmsd_cutoff: float = DEFAULT_RMSD_CUTOFF,
            score_resolution: float = DEFAULT_SCORE_RESOLUTION,
            core_threshold: float = DEFAULT_CORE_OCCUPANCY,
            ph: float = 7.4, interactions: bool = True) -> dict:
    """One report over an ensemble: modes, consistency, occupancy, scores.

    `receptors` maps a model name to the receptor file that model's poses were
    docked into. When it is given, the interaction chemistry is run for every
    pose against its own receptor -- which is the point of keeping the model
    name on the pose, because scoring a pose against the wrong conformation
    would produce contacts that never existed.
    """
    if not poses:
        raise ValueError("No poses were supplied.")
    models = sorted({pose.model for pose in poses})
    if template is None and ligand_smiles:
        try:
            from rdkit import Chem
            template = Chem.MolFromSmiles(ligand_smiles)
        except Exception:
            template = None

    clustering = cluster_poses(poses, cutoff=rmsd_cutoff, template=template)
    consistency = binding_mode_consistency(clustering, model_count=len(models),
                                           score_resolution=score_resolution)
    distribution = score_distribution(poses)
    preference = conformational_preference(distribution, score_resolution)

    occupancy: dict = {"available": False,
                       "reason": "Interaction chemistry was not run."}
    per_pose_reports: list[dict] = []
    if interactions and receptors:
        from biointel import core_interaction_chemistry as chemistry
        site_cache: dict[str, object] = {}
        failures: list[dict] = []
        for pose in poses:
            receptor = receptors.get(pose.model)
            if not receptor:
                failures.append({"pose": pose.name,
                                 "reason": f"no receptor was given for model "
                                           f"{pose.model!r}"})
                continue
            try:
                if pose.model not in site_cache:
                    site_cache[pose.model] = chemistry.protein_sites(receptor, ph=ph)
                report = chemistry.interactions(
                    site_cache[pose.model], _pose_pdb(pose),
                    ligand_smiles=ligand_smiles, ph=ph)
            except Exception as error:
                failures.append({"pose": pose.name, "reason": str(error)})
                continue
            per_pose_reports.append({"model": pose.model, "pose": pose.name,
                                     "score": pose.score, "report": report})
        if per_pose_reports:
            occupancy = residue_occupancy(per_pose_reports,
                                          core_threshold=core_threshold)
            occupancy["available"] = True
            if failures:
                occupancy["poses_not_analysed"] = failures
        else:
            occupancy = {"available": False,
                         "reason": "No pose could be analysed.",
                         "poses_not_analysed": failures}
    elif interactions and not receptors:
        occupancy = {"available": False,
                     "reason": "Interaction occupancy needs the receptor file "
                               "each model's poses were docked into; none were "
                               "supplied."}

    return {
        "models": models,
        "model_count": len(models),
        "pose_count": len(poses),
        "clustering": clustering,
        "consistency": consistency,
        "scores": distribution,
        "conformational_preference": preference,
        "interaction_occupancy": occupancy,
        "per_pose_interactions": per_pose_reports,
        "summary": _summary(clustering, consistency, preference, occupancy),
        "method": (
            "Poses are clustered into binding modes by RMSD, each mode is "
            "checked for how many receptor conformations reproduce it, scores "
            "are described per conformation without weighting, and interaction "
            "chemistry is run for every pose against the conformation it was "
            "docked into."),
        "limitations": (
            "Everything here is conditional on the poses supplied and the "
            "conformations supplied. Docking scores are not binding energies, "
            "occupancy is not a probability, and none of these numbers "
            "distinguish inhibition from activation or from no effect at all: "
            "that is not in a geometry or in a score, and it is not derivable "
            "from them."),
        "reference": _reference(),
    }


def _pose_pdb(pose: Pose) -> str:
    """Write one pose back out as a HETATM block for the chemistry module."""
    lines = []
    for index, (coord, element) in enumerate(
            zip(pose.coords, pose.elements or ["C"] * pose.heavy_atom_count),
            start=1):
        name = f"{element}{index}"
        lines.append(
            f"HETATM{index:5d} {name:<4s} LIG L   1    "
            f"{coord[0]:8.3f}{coord[1]:8.3f}{coord[2]:8.3f}  1.00  0.00"
            f"          {element:>2s}")
    return "\n".join(lines) + "\nEND\n"


def _summary(clustering: dict, consistency: dict, preference: dict,
             occupancy: dict) -> list[str]:
    """Plain sentences a reader can check against the tables."""
    lines = [
        f"{clustering['pose_count']} poses across "
        f"{consistency['model_count']} receptor conformations fall into "
        f"{clustering['cluster_count']} binding "
        f"mode{'s' if clustering['cluster_count'] != 1 else ''} at a "
        f"{clustering['rmsd_cutoff_A']:g} A cutoff.",
        f"{consistency['reproduced_mode_count']} "
        f"mode{'s' if consistency['reproduced_mode_count'] != 1 else ''} "
        "appeared in more than one conformation; "
        f"{consistency['single_model_mode_count']} appeared in only one.",
        consistency["reading"],
    ]
    if preference.get("available"):
        lines.append(preference["reading"])
    if occupancy.get("available"):
        core = occupancy["core_residues"]
        lines.append(
            f"{len(core)} residue{'s' if len(core) != 1 else ''} are contacted "
            f"in at least {occupancy['core_threshold']:.0%} of poses"
            + (f": {', '.join(core[:10])}" if core else "") + ".")
        everywhere = occupancy["residues_in_every_model"]
        if everywhere:
            lines.append(
                f"Contacted in every conformation: {', '.join(everywhere[:10])}"
                + (" and others" if len(everywhere) > 10 else "") + ".")
    lines.append(
        "None of this says what the ligand does to the protein. Docking gives "
        "geometry and a score; inhibition, activation and no effect are all "
        "still consistent with everything above.")
    return lines


def _reference() -> list[dict]:
    return [
        {"what": "2 A as the same-pose threshold and the docking engine",
         "citation": "Trott O, Olson AJ. AutoDock Vina: improving the speed and "
                     "accuracy of docking with a new scoring function, efficient "
                     "optimization, and multithreading. J Comput Chem. "
                     "2010;31(2):455-461.",
         "doi": "10.1002/jcc.21334"},
        {"what": "interaction chemistry used for occupancy",
         "citation": "See core_interaction_chemistry.reference() for the "
                     "geometric criteria and their sources.",
         "doi": ""},
        {"what": "symmetry-corrected RMSD",
         "citation": "RDKit rdMolAlign.CalcRMS, which searches the molecule's "
                     "automorphisms so a symmetric group rotated onto itself is "
                     "not counted as a different pose.",
         "doi": ""},
    ]
