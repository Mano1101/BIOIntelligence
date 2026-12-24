# BIOINTELLIGENCE 0.19.0

## Structural biology and molecular docking workflow improvements

- Added `biointel/core_docking.py` for reusable AutoDock Vina input validation, command construction, score-table parsing, tool-version checks, SHA-256 input fingerprints, and execution/log capture.
- Discovery Lab docking now validates receptor and ligand PDBQT atom records and coordinates before execution.
- Added validated search-box bounds, energy-range control, and optional deterministic Vina seed.
- Parses pose affinity estimates and RMSD values from standard Vina console output.
- Records receptor/ligand SHA-256, atom counts, Vina version, search-box geometry, run parameters, output and parsed scores in project analysis history.
- Kept Vina execution off the UI thread.

## Scientific and operational limitations

- Receptor/ligand PDBQT preparation is not performed by this module. Use a documented preparation workflow (for example Meeko/Open Babel/AutoDockTools as appropriate) and inspect protonation, charges, waters, cofactors, metals, alternate conformations and ligand stereochemistry.
- Basic PDBQT checks cannot establish chemical correctness or force-field validity.
- Vina affinity values are scoring-function estimates, not experimental binding free energies, proof of binding, potency, selectivity or biological activity.
- Protein-protein docking, covalent docking, metal coordination special handling, ensemble docking and rescoring are not implemented here.
- External AutoDock Vina must be installed separately. No external Vina executable or real biological docking benchmark was run in this build environment.
