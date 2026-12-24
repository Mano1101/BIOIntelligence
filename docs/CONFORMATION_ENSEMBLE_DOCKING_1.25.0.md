# Conformation Ensemble Docking — BIOINTELLIGENCE 1.25.0

## Purpose
The Molecular Docking module now includes a **Conformation ensemble** tab. It runs the same prepared ligand independently against a folder of protein conformations using AutoDock Vina and a shared search box.

## Input
- A folder containing one or more receptor `.pdb`, `.ent`, or `.pdbqt` files. Each file is treated as one supplied conformation. PDB/ENT files are converted to PDBQT with the existing Open Babel preparation helper.
- One prepared ligand `.pdbqt` file shared across all receptor runs.
- AutoDock Vina executable, common box centre and dimensions, exhaustiveness and poses per model.
- Optional user-supplied binding-site context label. The label is metadata, not an automatically inferred biological annotation.

## Output
`~/BIOINTELLIGENCE Data/ensemble_docking/` contains per-model Vina pose files, Vina logs, prepared receptor PDBQT files where conversion was needed, and `ensemble_docking_summary.csv`. The table ranks each model's poses by Vina score and retains per-conformation identity and RMSD values.

## How to obtain a meaningful ensemble
AlphaFold DB generally provides a predicted structure and confidence/PAE metadata, not a ready-made set of thermodynamic conformers. Candidate ensemble members may come from distinct experimental structures, alternative prediction runs, domain-state structures, or snapshots sampled from a molecular-dynamics trajectory. Align structures and verify consistent chain/residue numbering and pocket coordinates before using one shared box. If structures are not aligned, a common box is not meaningful.

## Interpretation limits
- A Vina score is a scoring-function estimate, not an experimental binding free energy.
- Scores across different receptor conformations can be affected by preparation, protonation, missing atoms, waters/cofactors, structure quality and search convergence.
- This feature does not establish binding, inhibition, activation, increased/decreased activity, or no biological effect.
- Functional hypotheses require additional context: known catalytic/allosteric/interface residues, interaction geometry, conservation, experimental evidence and ideally molecular dynamics/free-energy calculations and biochemical assays.
- The site context field is user-entered and must not be mistaken for an automatic prediction.

## Visualization
Per-model poses are saved as Vina PDBQT files. They can be inspected with the existing Structure/3D visualization workflow or external molecular viewers. The existing Structure module remains unchanged. A later iteration can add synchronized multi-model overlay, residue-contact fingerprints and interactive pose comparison directly in the ensemble tab.
