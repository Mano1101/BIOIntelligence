# BIOINTELLIGENCE 1.23.0 — Analysis Execution Integration

## RNA-seq
- Added import of nf-core/featureCounts-style raw integer gene-count matrices into the existing differential-expression workspace.
- Rejects non-integer normalized abundance tables rather than silently treating TPM/FPKM as raw counts.
- Existing Nextflow/nf-core execution is retained. Users must assign sample groups and choose the appropriate DE engine/design after importing counts.

## Single-cell
- Added optional backed H5AD workflow with streaming per-gene variance calculation and HVG selection.
- Loads only the selected HVG matrix for normalization, scaling, PCA, UMAP and Leiden clustering.
- Optional cluster annotation CSV maps cluster IDs to user-supplied cell-type labels. No automatic biological cell identity claims are made.

## Imaging
- Added TIFF/OME channel inventory using axes and OME channel names when supplied by the image metadata.
- Added per-image instance-count and object-area summaries from Cellpose/StarDist-style integer label masks.
- Channel identities are not inferred from display colour; pixel area is not converted to physical units without calibration.

## Requirements and limitations
- Nextflow, container runtime, nf-core/rnaseq and references remain external prerequisites.
- Backed single-cell embedding requires compatible `anndata`, `scanpy`, `scipy`, `leidenalg` and UMAP dependencies. The selected HVG matrix is materialized in memory, so choose HVG count and machine resources appropriately.
- Cellpose/StarDist segmentation remains dependent on their separately installed models and runtimes. The new quantifier summarizes existing label masks; it does not establish segmentation accuracy.
