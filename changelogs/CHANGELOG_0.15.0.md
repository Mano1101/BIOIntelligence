# BIOINTELLIGENCE 0.15.0 — Module 08: PTM Localization & Advanced Modification Analysis

## Implemented
- Added a PTM Localization tab inside the existing Proteomics page.
- Philosopher PTMProphet command-line integration for externally computed site-localization probabilities.
- Preset modification masses/residue classes: phosphorylation, oxidation, acetylation, methylation, dimethylation, trimethylation, diGly ubiquitination remnant, deamidation and carbamidomethylation.
- User-selectable PTMProphet EM mode, minimum probability and fragment tolerance.
- Import of PTMProphet-annotated pepXML, including mod_aminoacid_probability records and compatible PTM_PEPTIDE-style probability annotations.
- Peptide-to-protein coordinate mapping using a supplied protein FASTA. Repeated peptide matches are retained rather than silently choosing one.
- Site evidence aggregation across PSM observations, including PSM count and probability summaries.
- Descriptive localization confidence bands and CSV export.
- Project analysis-history logging for external PTMProphet runs.

## Scientific boundaries
- PTMProphet is the localization engine; BIOINTELLIGENCE does not calculate localization probabilities from spectra.
- PTMProphet requires an appropriate identification pepXML and the original spectra files referenced by the pepXML. Search-engine output must have been generated with relevant modifications represented appropriately.
- Display confidence bands (≥0.95, 0.75–0.949, <0.75) are descriptive UI categories, not universal validated FLR thresholds.
- The site evidence aggregation is descriptive. It does not calculate site-level FLR, global FLR, protein-level FDR, PTM occupancy or biological causality.
- Protein mapping is sequence-based and reports all exact matches; isoform choice and protein accession reconciliation remain the user's responsibility.
- AScore/AScorePro, PTM localization from DIA, glycan structural characterization, and direct raw-spectrum localization are not implemented in this release.
- Engine execution against real spectra and GUI acceptance were not possible in the build environment.

## Validation
- Automated tests and Python compilation are run before packaging.
- PySide6 GUI acceptance remains pending where the build runtime does not provide PySide6.
