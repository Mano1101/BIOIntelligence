# BIOINTELLIGENCE 0.4.0 changelog

## Added
- Discovery Lab page in the desktop navigation and dashboard.
- AutoDock Vina command runner for user-prepared receptor/ligand PDBQT inputs.
- Proteomics search-result table import for common TSV/CSV outputs.
- Optional pyteomics mzML MS1 TIC/base-peak quality-control summary.
- Optional Scanpy workflow for AnnData/10x input: basic QC, normalisation, HVGs, PCA and UMAP.
- Evidence ranking from user-supplied measured perturbation signatures.
- External executable detection for BWA, samtools, GATK, STAR, Salmon, Nextflow, Snakemake,
  msconvert, FragPipe and Vina.
- Build Status entries describing the new capabilities and their limits.

## Scientific limits
- Vina scores are scoring-function estimates, not experimental binding proof.
- PDBQT preparation is not included; docking inputs must be prepared separately.
- mzML support is MS1 signal QC only, not peptide/protein identification.
- Single-cell workflow is exploratory QC/PCA/UMAP; clustering, annotation, doublet detection,
  batch correction and trajectory are not included.
- Perturbation ranking uses uploaded measured signatures only; it is not a virtual whole-cell model,
  causal proof or de novo molecular design.
- External executable detection is not full pipeline orchestration.

## Validation performed in this build environment
- Python compileall across the project: passed.
- Static page/navigation wiring review: completed.
- Windows GUI launch, PyInstaller/ Inno Setup installer build, Vina execution, Scanpy and
  pyteomics workflows: not run in this environment. PySide6 and optional engines are not installed.
