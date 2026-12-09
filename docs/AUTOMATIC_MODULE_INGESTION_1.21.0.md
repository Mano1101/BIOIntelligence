# Automatic Module Ingestion

## Workflow

Research Hub → select a repository file → download to project data folder → validate format → route to module → inspect module-specific controls → run analysis explicitly.

## Supported routes

| Format | Module | Current handoff |
|---|---|---|
| CSV/TSV/TXT count-like table | Transcriptomics | Loads the count table and populates sample/group controls; user must confirm raw counts and design. |
| FASTQ / FASTQ.GZ | Transcriptomics | Opens RNA-seq pipeline tab. A single read file does not create a sample sheet or launch a pipeline. |
| H5AD | Transcriptomics | Loads into exploratory single-cell workspace when `anndata` is installed and matrix size is ≤5 million entries. Otherwise reports the dependency/scale limitation. |
| TIFF / OME-TIFF / PNG / JPEG | Imaging | Calls the existing image loader. User still chooses channels, scale, segmentation and QC settings. |
| Protein/PTM quantification table | Proteomics | Header heuristic routes to protein quantification; user confirms feature/sample columns and design. |
| mzML | Proteomics | Calls the existing mzML acquisition QC parser. |
| mzXML / MGF / MS2 / pepXML | Proteomics | Opens the relevant spectra/search workspace for review; automatic search is not launched. |

## Safety and scientific limits

- Extension detection is followed by structural/parser checks where possible.
- CSV header routing is a heuristic, not a scientific classification. Review before analysis.
- H5AD dense loading is guarded to avoid unbounded RAM allocation.
- FASTQ validation checks the first record only; it is not a complete read integrity scan.
- Importing a file never automatically runs differential expression, segmentation, peptide identification or any other scientific analysis.
- Repository metadata and download provenance remain distinct from measured biological evidence.
