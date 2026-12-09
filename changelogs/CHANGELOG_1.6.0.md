# BIOINTELLIGENCE 1.6.0 — Integrated research orchestration

## Added
- Cross-domain biological query router covering molecular, cell, structure, antibody, pathway, omics, imaging, chemistry, neuroscience, experiment and literature workflows.
- Local SQLite biological knowledge graph with typed entities and provenance-labelled edges.
- Cell-stimulation experiment blueprint generator with replicate and metadata reminders.
- Local CPU/RAM/storage and scientific-tool availability report.
- GROMACS/OpenMM readiness checks and optional GROMACS input-file check.
- Optional AutoDock Vina execution hand-off when the executable and prepared PDBQT/config inputs are present.

## Scientific boundaries
- Query routing is keyword-based orchestration, not autonomous validated biological reasoning.
- Knowledge-graph edges retain evidence classes; no causal claim is inferred automatically.
- Experiment plans are templates, not validated protocols or dose recommendations.
- GROMACS check does not run MD; Vina docking scores are predictions, not measured affinities.
- Existing antibody sequence workflow and illustrative virtual-cell model retain their stated limitations.

## Verification
See `docs/ADVANCED_SUITE_1.6.0.md` and the v1.6.0 test report.

## v1.6.1 — Unified Research Hub integration
- Added a dedicated desktop Research Hub page connecting universal search, local evidence graph, antibody sequence analysis, virtual-cell scenario/calibration workflow, 3D cell scene generation, experiment blueprint, technique catalogue and compute/tool readiness.
- Added navigation entry without removing existing modules.
- Added integration tests for routing, provenance, experiment blueprint, antibody evidence labels, virtual-cell status and 3D HTML generation.
- The hub is an orchestration UI: it does not claim that generic ODE output is cell-specific validation, sequence input proves antibody binding, or schematic 3D geometry is a physical cell reconstruction.


## v1.7.0 — Digital Twin Cell and advanced engines
- Promoted Digital Twin Cell to the first Research Hub workspace, with cell identity, provenance-aware observations, replicate metadata, hypothesis scenarios and JSON export.
- Added expression-based ligand-receptor candidate ranking, spatial centroid neighbourhood analysis, two-strand SpCas9 NGG candidate-site enumeration and optional SciPy flux-balance analysis.
- Expanded universal routing for digital-twin, cell communication, spatial biology, gene editing and metabolism.
- Added a configurable 1–500 GB manifest-driven reference-data cache (30 GB default), streaming download, disk/budget checks and SHA-256 verification. Datasets remain optional and are not embedded in the source ZIP.
- Preserved all previous modules and Research Hub workflows.
- Added dedicated tests and scientific limitations documentation in `docs/ADVANCED_ENGINES_v1.7.0.md`.
