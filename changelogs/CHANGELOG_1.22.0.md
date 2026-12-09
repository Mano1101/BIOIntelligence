# BIOINTELLIGENCE 1.22.0 — Dataset-to-Analysis Workflow

## Added
- Automatic FASTQ folder discovery and paired-end/single-end nf-core/rnaseq sample-sheet construction using common Illumina filename conventions.
- Sample-sheet export with validation of sample IDs, FASTQ paths and strandedness options.
- Backed/chunked H5AD per-cell QC to avoid loading the complete expression matrix into RAM. QC exports preserve cell-level `obs` annotations.
- Batch microscopy image inventory with dimensions, TIFF axes/OME metadata, file size, modification time, SHA256 and optional user-supplied sample/slide metadata.
- Transcriptomics and Imaging UI actions for these workflows.

## Scientific and operational limits
- FASTQ discovery is filename-based. Review the generated sheet, sample names, read pairing and strandedness before running a pipeline. Multi-lane merging and automatic library-strandedness inference are not performed.
- Backed H5AD QC performs chunked descriptive QC only. It does not run full-scale normalization, HVG selection, dimensionality reduction, clustering, integration, annotation or differential expression. Large sparse matrices are not densified as a whole.
- Batch image inventory creates a provenance/metadata manifest. It does not automatically segment or quantify all images; pixel analysis remains a separate reviewed step.
- GUI launch and external Nextflow execution depend on the user's local Python/Qt and pipeline environment.
