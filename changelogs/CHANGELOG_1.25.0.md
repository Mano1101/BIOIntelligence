# BIOINTELLIGENCE 1.25.0 — Conformation Ensemble Docking

- Added a Conformation ensemble tab to Molecular Docking.
- Supports batch receptor structures in PDB/ENT/PDBQT formats and a shared prepared ligand PDBQT.
- Runs independent AutoDock Vina jobs per receptor conformation.
- Produces per-model pose files, logs, ranked CSV summary and failure reporting.
- Adds user-supplied site-context metadata and explicit functional interpretation limitations.
- Preserves existing Structure/AlphaFold and Molecular Docking workflows.
