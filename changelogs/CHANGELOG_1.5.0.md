# BIOINTELLIGENCE 1.5.0 — Antibody, Virtual Cell and 3D Cell foundations

- Added antibody heavy/light/antigen sequence validation and reproducible sequence reports.
- Added PDB/mmCIF structure-file inspection and an explicit hand-off contract for structure prediction and antibody-antigen docking.
- Added a transparent illustrative NF-kB ODE scenario simulator.
- Added time-course CSV import with required biological replicate IDs and metadata checks.
- Added parameter fitting for the supported illustrative ODE when compatible time-course observations and SciPy are available; includes replicate holdout evaluation and reports calibration/validation scope.
- Added an interactive 3D illustrative cell scene with organelle geometry, rotation, zoom and click-to-inspect labels. Three.js is loaded from a CDN, so initial rendering requires internet access.
- Added CLI commands: `antibody`, `structure-inspect`, `virtual-cell`, and `virtual-cell-3d`.

## Scientific boundaries

This release does not claim validated antibody specificity, antibody-antigen binding, full CDR numbering, docking results, a biologically complete cell atlas, or a universal calibrated virtual cell. Antibody sequence checks are not structure prediction. Structure inspection is not docking. The ODE is a small illustrative NF-kB model; fitting supplied observations is dataset-specific and does not constitute independent external validation. The 3D cell is schematic geometry, not a measured or physically accurate reconstruction. Full molecular docking still requires prepared structures and a compatible external docking engine such as HADDOCK or another supported tool.
