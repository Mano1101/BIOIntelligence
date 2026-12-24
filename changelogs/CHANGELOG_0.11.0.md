# BIOINTELLIGENCE 0.11.0 — Protein Analysis

## Implemented
- Added a dedicated Protein Analysis page without replacing the existing Structure page.
- FASTA and plain protein sequence input, including multi-FASTA batch analysis.
- Sequence validation for unsupported amino-acid symbols and likely nucleotide input.
- Biopython ProtParam calculations: molecular weight, theoretical pI, GRAVY, instability index, aromaticity, aliphatic index, extinction coefficients and estimated charge at pH 7.
- Amino-acid composition chart and sliding-window Kyte-Doolittle hydropathy plot.
- Transparent regex motif scan for a small set of common sequence patterns, with 1-based residue coordinates.
- Batch results table and CSV export, preserving invalid records with an error message.
- Existing Structure page remains the destination for PDB/mmCIF viewing, AlphaFold/ESMFold retrieval or prediction, PAE and pLDDT analysis.

## Scientific scope and limitations
- Values are sequence-derived calculations, not experimental measurements.
- The included motif patterns are sequence-pattern matches only. A match does not prove phosphorylation, glycosylation, prenylation or another post-translational modification.
- Hydropathy is a Kyte-Doolittle sliding-window profile. It is not a validated transmembrane topology prediction.
- This release does not claim signal-peptide, disorder, localization, aggregation, solubility or pathogenicity prediction.
- Ambiguous/non-standard residues are reported and are not silently substituted for ProtParam calculations.

## Validation
- Full automated test suite: 67 tests passed.
- All 39 Python modules compiled successfully.
- PySide6 is not installed in the build environment; Windows desktop GUI acceptance remains pending.
