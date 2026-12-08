# BIOINTELLIGENCE 1.21.0 — Automatic Module Ingestion

- Added format detection and conservative validation for FASTQ, H5AD, microscopy TIFF/OME-TIFF, tabular count/quantification files, mzML/mzXML, MGF/MS2 and pepXML.
- Added a central ingestion router that passes validated imported files to Transcriptomics, Imaging or Proteomics loaders where the existing module supports direct loading.
- H5AD loads into the existing exploratory single-cell workspace when `anndata` is installed and the matrix is within a guarded in-memory limit. Otherwise the file remains imported and the UI explains the missing dependency/scale limitation.
- FASTQ files are routed to the RNA-seq pipeline workspace; running a complete pipeline still requires a sample sheet, reference genome and configured Nextflow/nf-core environment.
- Dataset import now offers format validation and automatic module handoff after download.
- Validation is not a substitute for biological QC. Count matrices must be confirmed as raw counts, group design must be reviewed, and image calibration/segmentation settings remain user-controlled.
