# BIOINTELLIGENCE 1.19.0 — Cross-dataset integration

## Added
- Cross-dataset Explorer tab in Research Intelligence Hub.
- Parallel metadata discovery across GEO, SRA, BioStudies/BioImage Archive, CELLxGENE and IDR.
- Reuses existing Ensembl, UniProt, Reactome, STRING, Open Targets, ChEMBL, NCBI Gene and Europe PMC connectors.
- Source-aware results table with accession, evidence type, metadata details, external record opening and suggested in-app module routing.
- Per-source status, portal-only repository entry points, one-day SQLite cache and offline cache retrieval.
- Tests and connector documentation.

## Scientific limitations
- Metadata discovery is distinct from raw data download.
- Allen Cell, RxRx, JUMP, HPA, HuBMAP, PRIDE and MetaboLights are surfaced as portal entry points in this iteration, not represented as fully integrated live search APIs.
- IDR live search currently targets gene-annotated images.
- CELLxGENE searches public collection metadata; it does not download H5AD datasets.
