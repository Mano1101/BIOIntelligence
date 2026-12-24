# BIOINTELLIGENCE 0.18.0 — Single-cell & Spatial Transcriptomics

## Added
- Raw gene-by-cell/spot integer count matrix validation.
- Per-cell QC metrics: total counts, detected genes, mitochondrial counts and mitochondrial percentage.
- Configurable cell filtering by detected genes, library size and mitochondrial percentage.
- Library-size normalization to a target total followed by log1p transformation.
- Highly variable gene selection using observed variance ranking.
- PCA embedding and K-means exploratory clustering.
- Cluster-vs-rest Welch tests with Benjamini-Hochberg adjusted p-values for marker candidates.
- Spatial coordinate validation and gene-wise raw count mapping to user-supplied spot coordinates.
- Single-cell & spatial analysis tab in Transcriptomics.
- Project history logging and regression tests.

## Scientific and technical limitations
- This is an exploratory lightweight workflow, not Scanpy/Seurat parity.
- No doublet detection, ambient RNA correction, batch correction/integration, UMAP, Leiden graph clustering, pseudotime, cell annotation, reference mapping or differential abundance.
- Marker tests are descriptive cluster-vs-rest Welch tests with BH correction; they do not model donor/sample pseudoreplication. Do not use them as a final inferential analysis when cells are nested within biological replicates.
- Mitochondrial gene detection uses configurable name-prefix conventions (`MT-`, `mt-`) through the core API; organism-specific prefixes may need adjustment.
- Spatial mode maps raw gene counts to coordinates. It does not perform image registration, spot deconvolution, spatial statistics, neighborhood enrichment or tissue segmentation.
- No Scanpy installation or real single-cell/spatial dataset benchmark was available in the build environment.
- Windows GUI acceptance remains pending.
