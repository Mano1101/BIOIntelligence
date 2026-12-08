# Dataset-to-analysis execution (1.23.0)

## RNA-seq
1. Build or validate the nf-core sample sheet in Transcriptomics → RNA-seq pipelines.
2. Provide FASTA/GTF and an installed Nextflow profile, then run nf-core/rnaseq.
3. Use **Import pipeline counts for DE** to select a raw gene-count table from the output.
4. In RNA-seq differential expression, assign biological groups and run the selected analysis. Do not use TPM/FPKM as raw DESeq2 counts.

## Single-cell H5AD
1. Open Single-cell & spatial and select **Backed H5AD → UMAP + clusters**.
2. Select the H5AD file and output directory. Optionally supply a CSV with `cluster,cell_type` columns.
3. The workflow streams variance calculations by observation chunks, selects highly variable genes, then runs normalization, PCA, UMAP and Leiden on the selected matrix.
4. Outputs: `cell_embeddings_annotations.csv`, `selected_hvg.csv`, and `hvg_embedding.h5ad`.
5. Cell-type annotations are user-supplied mappings, not automatic marker-based biological identification.

## Batch imaging
1. Use **Detect OME channels** to inventory channel count, axes and OME channel names across a folder.
2. Run Cellpose batch or your StarDist workflow using the separately installed environment.
3. Use **Quantify label masks** on the resulting integer label TIFFs to export per-image object counts and pixel-area summaries.
4. Calibrate pixel size before converting areas to µm². Review segmentation quality and preserve animal/sample-level replication for statistical inference.
