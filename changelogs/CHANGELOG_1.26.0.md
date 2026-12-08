# BIOINTELLIGENCE 1.26.0 — Ensemble Structure & Functional Analysis

## Added
- Aligned multi-conformation protein overlay PDB generation using Kabsch superposition of common C-alpha atoms.
- 3D ensemble viewer HTML built on the same 3Dmol.js renderer used by the Structure viewer.
- Vina multi-pose splitting and ligand pose comparison after transforming poses into a common receptor frame.
- Residue-level distance interaction fingerprints with hydrogen-bond, salt-bridge, aromatic-contact and hydrophobic-contact geometry candidates.
- Residue-by-conformation interaction fingerprint CSV and HTML heatmap.
- Active-site and allosteric-site contact classification from user-supplied residue annotations.
- Binding-to-function report with multiple alternative functional hypotheses and explicit evidence requirements.
- Optional MDTraj analysis of imported MD trajectories: RMSD, RMSF and radius of gyration.
- OpenMM availability check; no simulation is claimed when OpenMM is absent.

## Scientific limitations
- Vina scores are ranking scores, not measured binding free energies.
- Geometry-based interaction labels are candidates, not chemically validated interaction assignments.
- Active/allosteric labels depend on user-provided residue annotations.
- Docking cannot establish inhibition, activation, stabilization, destabilization or absence of effect.
- MDTraj analysis evaluates supplied trajectories; it does not create them.
- 3D overlay requires PDB/ENT receptors with at least three common C-alpha atoms. PDBQT-only receptor ensembles remain dockable but cannot be structurally superposed by this overlay path.
