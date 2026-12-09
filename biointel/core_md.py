"""BIOINTELLIGENCE — molecular dynamics engine (section 5), built on OpenMM.

Scope, stated plainly: on a CPU this does structure preparation, energy
minimisation and short implicit-solvent dynamics. Minimisation of a small
protein takes under a minute and is genuinely useful — it is what you do to a
predicted structure before measuring anything from it. Dynamics runs at roughly
1-3 picoseconds per minute, so a few hundred picoseconds is the practical
ceiling. Real conformational sampling needs nanoseconds to microseconds on a
GPU; this module cannot do that and says so.
"""
from __future__ import annotations

import io
import time
from dataclasses import dataclass, field

import numpy as np

FORCE_FIELDS = {
    "AMBER14 (protein)": ("amber14-all.xml", None),
    "AMBER14 + implicit solvent (OBC2)": ("amber14-all.xml", "implicit/obc2.xml"),
    "AMBER14 + implicit solvent (GBn2)": ("amber14-all.xml", "implicit/gbn2.xml"),
    "CHARMM36 + implicit solvent": ("charmm36.xml", "implicit/obc2.xml"),
}

WATER_MODELS = {"TIP3P": "amber14/tip3pfb.xml", "SPC/E": "amber14/spce.xml"}


@dataclass
class PrepResult:
    pdb_text: str
    n_atoms: int
    n_residues: int
    n_chains: int
    added_hydrogens: int
    replaced_residues: list[str] = field(default_factory=list)
    removed_heterogens: bool = False
    missing_atoms_added: int = 0
    missing_residues: int = 0
    notes: list[str] = field(default_factory=list)


_MISSING_MSG = (
    "This module needs OpenMM and PDBFixer, which are not installed.\n\n"
    "They are not plain pip packages — install them with conda or mamba:\n"
    "    conda install -c conda-forge openmm pdbfixer\n\n"
    "Everything else in BIOINTELLIGENCE works without them; only the\n"
    "Dynamics module needs them."
)


def have_openmm() -> bool:
    """True if OpenMM and PDBFixer can both be imported."""
    import importlib.util
    try:
        return (importlib.util.find_spec("openmm") is not None
                and importlib.util.find_spec("pdbfixer") is not None)
    except Exception:
        return False


def _require_openmm():
    if not have_openmm():
        raise RuntimeError(_MISSING_MSG)


def prepare_structure(pdb_text: str, ph: float = 7.0, keep_water: bool = False,
                      add_missing_residues: bool = False) -> PrepResult:
    """Clean a structure so a force field will accept it.

    Replaces non-standard residues (selenomethionine is the usual culprit),
    optionally strips heterogens, adds missing heavy atoms and hydrogens at the
    requested pH. Missing *residues* are only built in if asked, because
    modelling a long disordered loop invents coordinates that were never
    observed.
    """
    _require_openmm()
    from pdbfixer import PDBFixer
    from openmm.app import PDBFile

    fixer = PDBFixer(pdbfile=io.StringIO(pdb_text))
    notes = []
    before_atoms = fixer.topology.getNumAtoms()

    fixer.findNonstandardResidues()
    replaced = [f"{r.name}{r.id} → {new}" for r, new in fixer.nonstandardResidues]
    if replaced:
        fixer.replaceNonstandardResidues()
        notes.append(f"Replaced {len(replaced)} non-standard residue(s): "
                     + ", ".join(replaced[:6]) + ("…" if len(replaced) > 6 else ""))

    fixer.findMissingResidues()
    n_missing_res = sum(len(v) for v in fixer.missingResidues.values())
    if not add_missing_residues:
        if n_missing_res:
            notes.append(f"{n_missing_res} missing residue(s) left out — they were not "
                         "resolved in the original structure. Tick 'build missing residues' "
                         "to model them in, but those coordinates would be invented.")
        fixer.missingResidues = {}
    elif n_missing_res:
        notes.append(f"Built in {n_missing_res} missing residue(s). These coordinates are "
                     "modelled, not observed — treat those regions with caution.")

    fixer.removeHeterogens(keepWater=keep_water)
    notes.append("Heterogens removed" + (" (water kept)" if keep_water else " (water removed)")
                 + ". Ligands, ions and cofactors are not parameterised by this module.")

    fixer.findMissingAtoms()
    n_missing_atoms = sum(len(v) for v in fixer.missingAtoms.values())
    fixer.addMissingAtoms()
    if n_missing_atoms:
        notes.append(f"Added {n_missing_atoms} missing heavy atom(s) to incomplete side chains.")

    fixer.addMissingHydrogens(ph)
    notes.append(f"Hydrogens added for pH {ph:g}.")

    out = io.StringIO()
    PDBFile.writeFile(fixer.topology, fixer.positions, out, keepIds=True)
    top = fixer.topology
    return PrepResult(
        pdb_text=out.getvalue(), n_atoms=top.getNumAtoms(), n_residues=top.getNumResidues(),
        n_chains=top.getNumChains(), added_hydrogens=max(0, top.getNumAtoms() - before_atoms),
        replaced_residues=replaced, removed_heterogens=True,
        missing_atoms_added=n_missing_atoms, missing_residues=n_missing_res, notes=notes)


@dataclass
class MdResult:
    initial_energy: float = 0.0
    minimised_energy: float = 0.0
    final_energy: float = 0.0
    minimised_pdb: str = ""
    final_pdb: str = ""
    times: list[float] = field(default_factory=list)          # ps
    potential: list[float] = field(default_factory=list)      # kJ/mol
    kinetic: list[float] = field(default_factory=list)
    temperature: list[float] = field(default_factory=list)    # K
    rmsd: list[float] = field(default_factory=list)           # nm, vs minimised
    radius_gyration: list[float] = field(default_factory=list)
    rmsf: list[float] = field(default_factory=list)           # per residue, nm
    residue_ids: list[int] = field(default_factory=list)
    chains: list[str] = field(default_factory=list)
    n_atoms: int = 0
    steps_run: int = 0
    wall_seconds: float = 0.0
    platform: str = ""
    force_field: str = ""
    notes: list[str] = field(default_factory=list)


def estimate_speed(n_atoms: int) -> float:
    """Rough picoseconds per minute on a CPU core.

    Calibrated against measured runs (~0.6-1.6 ps/min for a 1,100-atom protein,
    varying with machine load). Deliberately conservative: it is better to
    over-estimate the wait than to surprise the user.
    """
    return float(max(0.1, 0.7 * (1100.0 / max(200, n_atoms))))


def estimate_minutes(n_atoms: int, md_steps: int, timestep_fs: float = 2.0) -> float:
    """Expected wall-clock minutes for a dynamics run, minimisation included."""
    ps = md_steps * timestep_fs * 0.001
    return float(1.5 + ps / max(1e-6, estimate_speed(n_atoms)))


def run_md(pdb_text: str, force_field: str = "AMBER14 + implicit solvent (OBC2)",
           minimise_steps: int = 1000, md_steps: int = 0, timestep_fs: float = 2.0,
           temperature: float = 300.0, friction: float = 1.0, report_every: int = 250,
           constrain_hydrogens: bool = True, progress=None) -> MdResult:
    """Minimise, then optionally run Langevin dynamics.

    md_steps = 0 means minimisation only, which is the common and fast case.
    `progress` is called with (fraction, message) so the UI can show a bar.
    """
    _require_openmm()
    import openmm
    import openmm.app as app
    import openmm.unit as unit

    t0 = time.time()
    if force_field not in FORCE_FIELDS:
        raise ValueError(f"Unknown force field '{force_field}'")
    ff_files = [f for f in FORCE_FIELDS[force_field] if f]

    pdb = app.PDBFile(io.StringIO(pdb_text))
    try:
        ff = app.ForceField(*ff_files)
    except Exception as e:
        raise ValueError(f"Could not load the force field: {e}")

    if progress:
        progress(0.05, "Building the system...")
    try:
        system = ff.createSystem(
            pdb.topology, nonbondedMethod=app.CutoffNonPeriodic,
            nonbondedCutoff=2.0 * unit.nanometer,
            constraints=app.HBonds if constrain_hydrogens else None)
    except ValueError as e:
        msg = str(e)
        if "No template found" in msg:
            raise ValueError(
                "The force field does not recognise part of this structure:\n\n" + msg.split(".")[0]
                + ".\n\nRun 'Prepare structure' first — it converts non-standard residues and "
                "strips ligands. Ligands and cofactors need their own parameters and are not "
                "supported here.")
        raise

    integrator = openmm.LangevinMiddleIntegrator(
        temperature * unit.kelvin, friction / unit.picosecond,
        timestep_fs * 0.001 * unit.picoseconds)
    platform = _best_platform(openmm)
    sim = app.Simulation(pdb.topology, system, integrator, platform)
    sim.context.setPositions(pdb.positions)

    res = MdResult(n_atoms=pdb.topology.getNumAtoms(), platform=platform.getName(),
                   force_field=force_field)
    res.initial_energy = _energy(sim, unit)
    if progress:
        progress(0.12, f"Minimising ({res.n_atoms} atoms on {res.platform})...")
    sim.minimizeEnergy(maxIterations=max(1, minimise_steps))
    res.minimised_energy = _energy(sim, unit)
    res.minimised_pdb = _write_pdb(sim, app, unit)

    heavy, res.residue_ids, res.chains = _heavy_atom_index(pdb.topology)
    ref = _positions(sim, unit)[heavy]

    if md_steps > 0:
        if progress:
            progress(0.25, f"Equilibrating at {temperature:g} K...")
        sim.context.setVelocitiesToTemperature(temperature * unit.kelvin)
        frames = []
        done = 0
        chunk = max(1, min(report_every, md_steps))
        while done < md_steps:
            n = min(chunk, md_steps - done)
            sim.step(n)
            done += n
            st = sim.context.getState(getEnergy=True, getPositions=True)
            pot = st.getPotentialEnergy().value_in_unit(unit.kilojoule_per_mole)
            kin = st.getKineticEnergy().value_in_unit(unit.kilojoule_per_mole)
            pos = np.asarray(st.getPositions().value_in_unit(unit.nanometer))
            cur = pos[heavy]
            res.times.append(done * timestep_fs * 0.001)
            res.potential.append(float(pot))
            res.kinetic.append(float(kin))
            res.temperature.append(_temperature_from_ke(kin, system, openmm, unit))
            res.rmsd.append(_rmsd(cur, ref))
            res.radius_gyration.append(_rg(cur))
            frames.append(cur)
            if progress:
                progress(0.25 + 0.7 * done / md_steps,
                         f"Dynamics {done}/{md_steps} steps "
                         f"({done * timestep_fs * 0.001:.1f} ps)")
        res.rmsf = _rmsf(frames, res.residue_ids)
        res.steps_run = md_steps
        res.final_energy = res.potential[-1] if res.potential else res.minimised_energy
        res.final_pdb = _write_pdb(sim, app, unit)
    else:
        res.final_energy = res.minimised_energy
        res.final_pdb = res.minimised_pdb

    res.wall_seconds = time.time() - t0
    if md_steps > 0:
        ps = md_steps * timestep_fs * 0.001
        res.notes.append(
            f"{ps:.1f} ps of dynamics in {res.wall_seconds / 60:.1f} minutes on the "
            f"{res.platform} platform. Meaningful conformational sampling needs nanoseconds "
            "to microseconds, which is 1000 to 1,000,000 times longer — this run shows local "
            "relaxation and thermal jiggling, not a conformational change.")
        res.notes.append("Implicit solvent: no explicit water molecules, so hydrogen bonding "
                         "with water, water-mediated contacts and real diffusion are all "
                         "absent.")
    else:
        res.notes.append("Minimisation only: this finds the nearest local energy minimum, "
                         "removing clashes and bad geometry. It does not explore alternative "
                         "conformations.")
    if progress:
        progress(1.0, "Done")
    return res


def _best_platform(openmm):
    for name in ("CUDA", "OpenCL", "CPU", "Reference"):
        try:
            return openmm.Platform.getPlatformByName(name)
        except Exception:
            continue
    return openmm.Platform.getPlatform(0)


def _energy(sim, unit) -> float:
    return float(sim.context.getState(getEnergy=True).getPotentialEnergy()
                 .value_in_unit(unit.kilojoule_per_mole))


def _positions(sim, unit) -> np.ndarray:
    return np.asarray(sim.context.getState(getPositions=True).getPositions()
                      .value_in_unit(unit.nanometer))


def _write_pdb(sim, app, unit) -> str:
    out = io.StringIO()
    st = sim.context.getState(getPositions=True)
    app.PDBFile.writeFile(sim.topology, st.getPositions(), out, keepIds=True)
    return out.getvalue()


def _heavy_atom_index(topology):
    """Indices of backbone CA atoms, with their residue numbers and chains."""
    idx, resids, chains = [], [], []
    for atom in topology.atoms():
        if atom.name == "CA" and atom.element is not None and atom.element.symbol == "C":
            idx.append(atom.index)
            try:
                resids.append(int(atom.residue.id))
            except (TypeError, ValueError):
                resids.append(len(resids) + 1)
            chains.append(atom.residue.chain.id)
    return np.array(idx, int), resids, chains


def _rmsd(a: np.ndarray, b: np.ndarray) -> float:
    """RMSD in nm after optimal superposition (Kabsch)."""
    if a.shape != b.shape or a.size == 0:
        return float("nan")
    ac = a - a.mean(axis=0)
    bc = b - b.mean(axis=0)
    h = ac.T @ bc
    u, _, vt = np.linalg.svd(h)
    d = np.sign(np.linalg.det(vt.T @ u.T))
    r = vt.T @ np.diag([1, 1, d]) @ u.T
    rotated = (r @ ac.T).T
    return float(np.sqrt(((rotated - bc) ** 2).sum(axis=1).mean()))


def _rg(xyz: np.ndarray) -> float:
    c = xyz.mean(axis=0)
    return float(np.sqrt(((xyz - c) ** 2).sum(axis=1).mean()))


def _rmsf(frames: list[np.ndarray], resids: list[int]) -> list[float]:
    """Per-residue fluctuation about the mean position, after superposing frames."""
    if len(frames) < 2:
        return []
    ref = frames[0]
    aligned = []
    for f in frames:
        fc = f - f.mean(axis=0)
        rc = ref - ref.mean(axis=0)
        h = fc.T @ rc
        u, _, vt = np.linalg.svd(h)
        d = np.sign(np.linalg.det(vt.T @ u.T))
        rot = vt.T @ np.diag([1, 1, d]) @ u.T
        aligned.append((rot @ fc.T).T)
    arr = np.stack(aligned)
    mean = arr.mean(axis=0)
    return [float(np.sqrt(((arr[:, i] - mean[i]) ** 2).sum(axis=1).mean()))
            for i in range(arr.shape[1])]


def _temperature_from_ke(kinetic_kj: float, system, openmm, unit) -> float:
    dof = 0
    for i in range(system.getNumParticles()):
        if system.getParticleMass(i) > 0 * unit.dalton:
            dof += 3
    dof -= system.getNumConstraints()
    if dof <= 0:
        return float("nan")
    R = 0.00831446261815324          # kJ/(mol·K)
    return float(2 * kinetic_kj / (dof * R))
