# Dataset Intelligence & Evidence Integration (1.20.0)

## Workflow
1. Run a query in Research Intelligence Hub → Cross-dataset explorer.
2. Select a real dataset record (portal-only entries cannot be browsed as a matched dataset).
3. Choose **Browse dataset files**. The lower table shows only concrete file URLs returned by a repository endpoint or directory listing.
4. Select a file and choose **Import selected file to project folder**. Downloads stream to a `.part` file, are size-limited, and are renamed only after completion and checksum verification where a checksum is advertised.
5. After import, BIOINTELLIGENCE offers to open the record's suggested analysis module. The file path and SHA-256 are shown in the result detail for traceability.
6. **Compare datasets** compares repository metadata coverage. It does not compare expression matrices or phenotypes until those files are imported and harmonised.
7. **Synthesize evidence** assembles source provenance, missing metadata, structured claims and any detectable signed conflicts. A metadata-only search deliberately receives no numeric confidence score.

## Current file discovery coverage
- **NCBI GEO:** attempts to list series and supplementary files from the GEO FTP directory for GSE/GSM/GPL accessions. Files are discoverable only when the public directory listing exposes them.
- **NCBI SRA:** asks ENA filereport for FASTQ URLs, sizes and MD5 values. A project/sample/experiment accession may not resolve to run files; use a run accession when available.
- **BioStudies / BioImage Archive:** extracts direct file URLs and size/checksum metadata when the study API returns them.
- **CELLxGENE:** collection-level result only. The collection page is opened because the current search connector does not expose a stable direct H5AD URL.
- **IDR:** image metadata is shown, but raw OME-TIFF download is not inferred from an OMERO image ID. Use the IDR image page/export workflow.
- Other connectors: direct file links are shown only if present in the record metadata.

## Import safety
- HTTPS only; repository host allowlist; redirects are checked.
- Default maximum file size is 20 GiB per file.
- Downloads are streamed in 1 MiB chunks and written to `.part` until complete.
- SHA-256 is always calculated. MD5/SHA-256 is verified if advertised in the manifest.
- The user chooses the destination folder. The app does not silently download an entire study or a large archive.

## Interpretation
- `dataset_metadata`, `archive_metadata`, `image_metadata` and similar labels describe repository records, not experimental findings.
- `sources_without_hits` contains only queried sources that explicitly returned no records; unavailable APIs are listed separately.
- No-hit results do not prove biological absence.
- Cross-source confidence is `not_scored` for metadata-only results. Structured claim weights, when available, are heuristic review aids, not calibrated probabilities.
- Statistical comparisons require compatible organism, cell/tissue type, assay, conditions, time points, units, controls and biological replicates. This release does not claim to perform that harmonisation automatically.
