# BIOINTELLIGENCE 0.14.0 — Module 07: Peptide Identification & Search Engine Integration

## Implemented
- Added a Peptide Identification tab inside the Proteomics page.
- FASTA validation and deterministic target + reverse-decoy database generation.
- Trypsin, Trypsin/P, Lys-C and Arg-C decoy terminal handling; other enzymes use a generic reverse decoy and should be reviewed against the selected engine's recommended workflow.
- Local in-silico digestion preview for Trypsin, Trypsin/P, Lys-C, Arg-C, Glu-C and Asp-N with missed-cleavage control.
- Parameter-template patching for Comet and MSFragger while preserving the remaining instrument/search settings.
- Comet command-line execution using a prepared comet.params file.
- MSFragger Java/JAR execution with a user-supplied fragger.params template.
- pepXML parser, Comet tabular TXT parser and common MSFragger TSV parser.
- Rank-1 PSM filtering and a transparent cumulative target-decoy PSM q-value estimator; shared target/decoy mappings are excluded from the running counts.
- Descriptive protein evidence roll-up from q-filtered target PSMs.
- CSV export and project analysis-history logging.
- Existing Module 06 protein/PTM quantitative analysis remains available.

## External tools and configuration
- Comet and MSFragger are not bundled; users must install/download them separately and comply with their licenses.
- Java is required for standalone MSFragger.
- A search-engine parameter template is required. Instrument-specific precursor/fragment tolerances, enzyme, missed cleavages and fixed/variable modifications must be checked before searching.
- MSFragger requires a target-decoy FASTA database and its `decoy_prefix` setting must match the database header prefix.
- Comet is configured to search the combined target-decoy FASTA with internal decoy generation disabled.

## Scientific limitations
- BIOINTELLIGENCE orchestrates the external engines; it does not implement spectral scoring or peptide-spectrum matching.
- The built-in q-value calculation is a transparent PSM-level target-decoy estimator, not a replacement for validated Percolator/Philosopher/PeptideProphet workflows.
- Protein evidence summary is descriptive only; no protein-level FDR, picked protein FDR or parsimony-based protein inference is claimed.
- PTM localization probability is not calculated in this release.
- No DIA library generation, de novo sequencing, label-free normalization or PTM occupancy calculation is added here.
- Engine execution was not run against real spectra because external binaries/JARs and instrument datasets are not available in the build environment.

## Validation
- Full automated test suite: 91 tests passed.
- Python compilation: passed.
- PySide6 Windows GUI acceptance remains pending.
