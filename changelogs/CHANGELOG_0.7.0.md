# BIOINTELLIGENCE 0.7.0 — workflow validation expansion

## Added
- 14 deterministic workflow-level regression tests covering:
  - Standard genetic code translation, ORF coordinates and protein composition.
  - 4PL standard-curve interpolation and Western normalisation.
  - RDKit ethanol descriptors and molecular similarity.
  - ODE first-order decay against its analytic solution.
  - Flow compensation and sample metadata.
  - Microscopy segmentation and object measurement.
  - Multi-omics sample alignment/PCA.
  - PDB alpha-carbon residue parsing.
- Expanded suite: 30 tests total across core engines, project storage, environment
  diagnostics and workflow fixtures.

## Validation
- 30/30 automated tests passed in the current build environment.
- 43 Python source files compile successfully.
- Windows GUI launch, Windows installer, optional dependency workflows and
  external executables were not available for verification in this environment.

## Scientific status
This is a validation-focused development release, not a declaration that all
17 modules are complete. The Build Status page remains authoritative. No partial
workflow is relabelled as complete. See `COMPLETION_PROGRAMME.md` for acceptance
criteria and the remaining workstreams.
