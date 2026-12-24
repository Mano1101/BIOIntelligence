# BIOINTELLIGENCE 0.12.0 — Protein Domains, PTMs & Functional Annotation

## Module 05
- Added on-demand UniProtKB REST annotation retrieval by accession.
- Parsed UniProt feature records into domain/region, PTM/processing and other feature groups.
- Added InterPro protein match retrieval with accession, name, database, type and residue ranges.
- Added provenance-aware annotation JSON export, including retrieval timestamp and source URLs.
- Added UI notes distinguishing curated database annotations from sample-specific experimental PTM evidence.
- Retained Module 04 protein sequence calculations and existing structural biology workflows.

## Scientific and operational limits
- Internet connection required for UniProtKB and InterPro lookups.
- InterPro API retrieval is capped at five pages per accession in this release.
- Database annotations do not establish PTM occupancy, stoichiometry, tissue/cell specificity or presence in the user's sample.
- No de novo domain prediction, PTM-site prediction, mass-spectrometry search or PTM quantification is claimed.
- Remote service availability, rate limits and record coverage may vary.
