# BIOINTELLIGENCE 0.5.0 changelog

## Validation and reliability foundation

- Added a deterministic `unittest` regression suite for sequence parsing, nucleotide statistics,
  qPCR ΔΔCt, multiple-testing correction, sample-size estimation, restricted ODE expressions,
  ODE simulation, RDKit molecular descriptors, microscopy segmentation/measurements, and
  SQLite project persistence/provenance.
- Verified project round-trip persistence by closing and reopening a `.bioproj` file.
- Added explicit documentation for running tests and for the limits of what those tests prove.
- Updated application and Windows installer version metadata to 0.5.0.

## Validation performed in the build environment

- 13 automated tests passed.
- Python source compilation is checked separately.
- This environment does not include PySide6, FlowKit, Biotite, libSBML, OpenMM/PDBFixer,
  Scanpy, AutoDock Vina, or Windows. Therefore Windows GUI/installer execution and those
  optional scientific integrations remain unverified here.

## Scientific scope

This is a reliability increment, not a claim that all planned research capabilities are
complete. External search engines, GPU-dependent prediction, full genome pipelines, peptide
identification, causal virtual-cell prediction, and reverse molecular design require dedicated
engines, reference datasets, and independent benchmarking before they can be labelled ready.
