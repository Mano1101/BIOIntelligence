# Ensemble Structure & Functional Analysis — BIOINTELLIGENCE 1.26.0

## Workflow
1. In Molecular Docking → Conformation ensemble, select a folder of receptor conformations and scan it.
2. Supply one prepared ligand PDBQT, set the shared docking box, site context and Vina settings.
3. Run ensemble docking.
4. Open Ensemble analysis and optionally annotate known active-site and allosteric residues as residue numbers (`45`) or chain-qualified identifiers (`A:45`).
5. Run full ensemble analysis.

## Outputs
Stored under `~/BIOINTELLIGENCE Data/ensemble_docking/`:
- `aligned_protein_ensemble.pdb`: MODEL records for proteins aligned on common C-alpha atoms.
- `ensemble_alignment_rmsd.csv`: per-model alignment RMSD.
- `split_poses/`: individual Vina poses split from multi-model pose files.
- `aligned_poses/`: ligand poses transformed to the first receptor's coordinate frame.
- `ligand_pose_comparison.csv`: atom-name-matched ligand RMSD comparison.
- `interactions/`: residue-level contact fingerprint CSVs.
- `residue_interaction_heatmap.csv` and `.html`: residue-by-conformation contact map.
- `ensemble_3d_viewer.html`: local 3Dmol.js protein overlay with a selected ligand pose.
- `binding_to_function_report.json`: cautious functional hypotheses and validation requirements.

## Interaction descriptors
The engine reports distance-based contact candidates: hydrogen-bond geometry, salt-bridge geometry, aromatic-contact geometry and hydrophobic carbon contacts. It does not fully resolve donor/acceptor chemistry, protonation, ring-plane geometry, water mediation or desolvation. Inspect the structures before interpreting any interaction.

## Active and allosteric sites
Residue annotations are user-supplied. Use `A:45, A:78` for chain-qualified identifiers or `45, 78` when residue numbers are unambiguous. Unannotated contacts are not evidence that a site is biologically inactive.

## Molecular dynamics
The panel can analyse existing trajectories when MDTraj is installed. It reports aligned RMSD, per-atom RMSF and radius of gyration. It does not run molecular dynamics. OpenMM availability is reported separately; a production MD workflow also requires a validated system, force field, ligand parameters, solvent, ions and simulation protocol.

## 3D viewer
The generated HTML viewer uses 3Dmol.js, the same molecular rendering library as the Structure module. It supports overlay or single-conformation display and ligand pose visibility. An internet connection may be needed to load the 3Dmol.js CDN script.

## Interpretation
A docking score or geometric contact pattern does not prove binding or determine whether activity increases, decreases, is inhibited, is activated, or is unchanged. Treat outcomes as hypotheses requiring independent binding and functional assays, controls and literature-supported functional annotations.


## Existing Dynamics module handoff
The Ensemble analysis tab includes **Send protein to Dynamics**. It loads the first PDB conformation into BIOINTELLIGENCE's existing OpenMM Dynamics module. The current Dynamics module simulates the protein-only structure; ligand parameters are not automatically generated or included. For a ligand-bound complex, analyse a validated complex trajectory with MDTraj after preparing ligand-compatible force-field parameters in an external or separately validated workflow.
