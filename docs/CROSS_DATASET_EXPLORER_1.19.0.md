# Cross-dataset Explorer — BIOINTELLIGENCE 1.19.0

## Purpose

The Cross-dataset Explorer searches independent biological repositories in one query and retains the source accession, source URL, record type, modality, organism context, evidence type, metadata and suggested destination module.

## Live metadata connectors

- NCBI GEO: Entrez `gds` eSearch + eSummary. GEO metadata is returned; raw/processed files require a separate download workflow.
- NCBI SRA: Entrez `sra` eSearch + eSummary. Run/study metadata only.
- BioStudies / BioImage Archive: BioStudies API `/api/v1/search`.
- CELLxGENE: public CELLxGENE Discover Curation API collections endpoint; client-side matching over collection metadata.
- IDR: documented OMERO search engine key/value API, currently gene-annotation search (`Gene Symbol`).
- Reuses the existing Ensembl, UniProt, Reactome, STRING, Open Targets, ChEMBL, NCBI Gene and Europe PMC connectors.

## Portal-only sources

Allen Cell Explorer, RxRx, JUMP Cell Painting, Human Protein Atlas, HuBMAP, PRIDE and MetaboLights are exposed as official repository entry points. They are not reported as live matching records because their download/search mechanisms differ or require dataset-specific workflows.

## Result navigation

- Single click: inspect complete returned metadata and provenance.
- Double click / Open source record: open the accession-specific source page in the browser.
- Open in BIOINTELLIGENCE module: route to the module appropriate for the data modality.
- Download: metadata search does not imply data download. A separate file-list, licence, size and download workflow must be completed before transfer.

## Efficiency

- Independent APIs run concurrently with bounded worker count.
- Each source fails independently; status is visible per source.
- Results are cached in SQLite for one day; offline mode can reuse cached results.
- Duplicate records are removed by source database + accession.
- Result counts and portal-only entry points are distinguished.
- Limits are bounded per source.

## Scientific guardrails

Metadata is not experimental evidence. A result's presence does not establish that it contains a requested assay, cell type, treatment or readout. Source evidence and licensing must be inspected before use. Cross-dataset agreement does not prove causality.
