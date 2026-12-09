# BIOINTELLIGENCE 1.20.0 — Dataset Intelligence & Evidence Integration

## Added
- Dataset File Browser for concrete repository file manifests.
- NCBI GEO supplementary/series-matrix directory discovery.
- SRA/ENA FASTQ file discovery through ENA filereport metadata.
- BioStudies file-link extraction when direct URLs are supplied by study metadata.
- Safe, streamed file import with repository-host allowlisting, redirect validation, size limits, partial-file cleanup and SHA-256 calculation; advertised MD5/SHA-256 is checked when available.
- Dataset metadata comparison across source, modality and organism, including no-hit and unavailable-source reporting.
- Provenance-first evidence synthesis with structured-claim conflict screening where the source metadata actually contains claims.
- Research Hub controls to browse files, import a selected file, compare results and synthesize evidence.

## Scientific guardrails
- Metadata records are not biological findings or raw data.
- Missing repository hits are not evidence of biological absence.
- Metadata-level comparison is not statistical meta-analysis.
- Confidence remains unscored unless structured claims support transparent heuristic review; heuristic weights are not probabilities.
- CELLxGENE collection records and IDR image records currently link to their source pages rather than inventing direct H5AD/OME-TIFF download URLs.

## Validation
- Python compilation passed.
- Targeted backend and existing integration tests: 87 passed.
- GUI runtime and live repository API reachability were not tested in this environment.
