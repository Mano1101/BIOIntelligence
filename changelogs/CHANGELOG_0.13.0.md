# BIOINTELLIGENCE 0.13.0 — Module 06: Proteomics & Quantitative PTM Analysis

## Implemented
- Added dedicated Proteomics page to the Omics navigation.
- Import wide quantitative CSV/TSV/TXT matrices and detect common MaxQuant proteinGroups columns.
- Prefer MaxQuant LFQ intensity columns when available.
- Exclude Reverse, Potential contaminant and Only identified by site flagged rows when present.
- Collapse duplicate feature identifiers by median.
- Run unpaired Welch differential abundance on raw intensity values after log2 transform, with configurable pseudocount and minimum valid replicates.
- Apply Benjamini-Hochberg FDR correction and report sample counts, group means, log2 fold change, p-value and q-value.
- PTM-site abundance matrix import with position-aware feature identifiers.
- Optional mzML scan-level acquisition QC through pyteomics.
- CSV export, demo data, project history and methods/limitations page.

## Explicit limitations
- No peptide-spectrum matching, peptide identification, protein inference or sequence database search.
- mzML feature is scan metadata QC only.
- No automatic normalization, batch correction, missing-value imputation or peptide-to-protein roll-up.
- PTM-site abundance is not PTM occupancy; occupancy needs appropriate modified/unmodified peptide evidence and a dedicated model.
- Differential analysis uses independent-sample Welch tests; paired/repeated-measures designs are not supported.
- pyteomics is optional and must be installed separately for mzML QC.
- Automated tests use local deterministic matrices; PySide6 GUI acceptance and real vendor-data validation remain pending.

## Validation
- Full automated test suite: 79 tests passed.
- Python compilation: passed.
