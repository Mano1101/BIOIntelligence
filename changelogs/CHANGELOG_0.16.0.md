# BIOINTELLIGENCE 0.16.0 — Advanced PTM Quantification & Functional Impact

## Added
- Long-format, site-resolved PTM quantification import.
- Differential PTM-site abundance with unpaired Welch tests and Benjamini–Hochberg correction.
- Matched modified/unmodified intensity-ratio occupancy estimates with explicit assumptions.
- Kinase-substrate enrichment against a user-imported curated substrate map using Fisher's exact test and BH correction.
- PTM-site to protein-domain interval mapping from user-imported annotations.
- Advanced PTM Impact tab integrated into the existing Proteomics module.
- Project history logging for differential PTM analysis and export registration.

## Input formats
- Site quantification: `protein_id, position, modification, sample, intensity` (long format).
- Domain intervals: `protein_id, start, end, domain` (1-based inclusive coordinates).
- Kinase map: `kinase, substrate_protein_id, substrate_position`.
- Occupancy estimate: `protein_id, position, modification, sample, modified_intensity, unmodified_intensity`.

## Scientific limitations
- Differential tests are unpaired Welch tests; paired/repeated-measures and batch-aware models are not implemented here.
- PTM-site abundance is not occupancy. The optional ratio estimate requires matched modified and unmodified measurements and assumes comparable response/recovery; it is not an absolute occupancy assay.
- Kinase enrichment is only as reliable as the user-supplied kinase-substrate resource, species, identifier mapping and background universe.
- Domain mapping uses supplied intervals; it does not fetch or infer domains.
- Functional context is evidence integration, not proof of mechanism or causality.
- No automatic normalization, imputation, batch correction, DIA quantification or raw-spectrum quantification is added in this release.
