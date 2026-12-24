# BIOINTELLIGENCE 0.8.0 — Sequence Analysis implementation

## Implemented
- IUPAC motif search with forward/reverse-strand coordinate reporting.
- Needleman–Wunsch-style global and Smith–Waterman-style local pairwise alignment
  through Biopython PairwiseAligner.
- In-silico primer pair candidate generation with product-size, GC%, nearest-neighbour
  Tm and Tm-difference constraints.
- Sequence Analysis UI tabs and CSV/TXT export actions for the new workflows.
- Analysis-history logging with method parameters and provenance.
- Nested ORF start sites are now retained during ORF scanning.

## Validation
- 39 automated tests pass in the current build environment.
- 44 Python files compile successfully.
- GUI runtime could not be launched in this environment because PySide6 is not
  installed here. Windows UI acceptance testing remains required.
- Primer candidates are not off-target specificity validated. Primer-BLAST and
  wet-lab validation remain necessary.
- Motif search supports IUPAC nucleotide symbols, not protein motif models.
- Pairwise alignment uses the stated scoring scheme; it is not BLAST.

## Scope
Only Module 01 (Sequence Analysis) is advanced in this release. The remaining
modules are not relabelled complete.
