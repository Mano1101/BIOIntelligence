# Dataset-to-Analysis Workflow — 1.22.0

## RNA-seq: build a sample sheet from FASTQ files
1. Open Transcriptomics → RNA-seq pipelines.
2. Select **Build from FASTQ folder** and choose the folder containing FASTQ files.
3. BIOINTELLIGENCE scans recursively for common names such as `sample_R1.fastq.gz`, `sample_R2.fastq.gz`, `sample_S1_L001_R1_001.fastq.gz` and `sample_S1_L001_R2_001.fastq.gz`.
4. Review the discovered rows and warnings, save the CSV, then validate it in the pipeline tab.
5. Confirm sample identity, pairing, single/paired-end design and strandedness. `auto` is the default; it is not an experimental determination of strandedness.
6. Provide the reference FASTA, GTF and configured Nextflow/container environment before running nf-core/rnaseq.

The discovery tool deliberately does not guess ambiguous filenames, merge lanes or infer biological replicates.

## Large single-cell H5AD: backed QC
1. Open Transcriptomics → Single-cell & spatial.
2. Select **Backed H5AD QC** and choose an `.h5ad` file.
3. The workflow opens AnnData in read-only backed mode and processes observations in chunks (default 2,048 cells per chunk).
4. Export per-cell total counts, detected genes, mitochondrial counts/percentage and original `obs` annotations to CSV.

This is a memory-conscious QC pass, not a complete Scanpy/Seurat analysis. Full clustering or differential expression may still require a separate scalable workflow and appropriate compute resources.

## Batch microscopy image inventory
1. Open Imaging and select **Batch image inventory**.
2. Choose the image folder. Optionally choose a metadata CSV containing `relative_path` or `filename` plus columns such as animal ID, group, tissue, slide, stain, channel or batch.
3. Save the manifest CSV.

The manifest preserves relative and absolute paths, file size, modification time, SHA256, image dimensions, TIFF axes and OME presence where available, plus supplied metadata columns. The inventory does not alter pixels or automatically run segmentation.
