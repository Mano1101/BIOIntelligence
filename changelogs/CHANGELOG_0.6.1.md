# BIOINTELLIGENCE 0.6.1 — QA foundation patch

## Added
- `tools/doctor.py`: local environment diagnostic for core/optional Python packages
  and external scientific executables (Vina, GROMACS, BWA, GATK, samtools, STAR,
  Salmon, Nextflow, Snakemake, Open Babel and MSConvert).
- Optional JSON diagnostic report for reproducible environment checks.
- Regression tests for the diagnostic report schema and detection catalogue.

## Changed
- Application version updated to 0.6.1.

## Important
This is a quality-assurance and environment-diagnostics patch, not a claim that all
17 research modules are complete. The v0.6.0 Build Status remains the source of truth
for partial workflows. Scientific engines still require their own implementation,
reference datasets, benchmark tests and independent validation.
