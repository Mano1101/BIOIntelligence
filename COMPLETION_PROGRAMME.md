# BIOINTELLIGENCE completion programme

This document defines what "complete" means before a module may be marked Working.

## Release gate for every module
1. Real algorithm or a clearly identified validated external engine; no demo output presented as analysis.
2. Input validation, units, metadata, edge-case handling and actionable error messages.
3. Deterministic unit tests plus reference-data integration tests.
4. Independent benchmark against a recognised tool or published reference dataset.
5. Exportable results with parameters, software/database versions, retrieval date and input hashes.
6. Windows runtime test on a clean supported environment; optional dependencies must fail gracefully.
7. User documentation describing assumptions, limitations and interpretation.
8. No status upgrade until all applicable gates pass.

## Workstreams and acceptance criteria

### A. Release engineering and data integrity
- Windows clean-install test, signed/unsigned installer checks, upgrade/uninstall checks.
- Dependency lock/constraints and reproducible build.
- Project migration, backup/restore, crash-safe writes and provenance.
- Automated GUI smoke tests for every navigation page and critical workflow.

### B. Genome and sequence
- FASTA/FASTQ validation, paired-end QC, reference indexing, alignment and variant calling.
- Integrate BWA-MEM2/minimap2, samtools/bcftools and GATK as explicit external engines.
- Reference genome management, VCF annotation, ClinVar/gnomAD provenance.
- Acceptance: validated benchmark dataset with sensitivity/precision and concordance report.

### C. Transcriptomics
- Bulk RNA-seq QC, STAR or Salmon quantification, DESeq2/edgeR via R/Bioconductor or nf-core.
- Single-cell Scanpy workflow with QC, normalisation, HVG, PCA, neighbours, UMAP, clustering,
  marker tests and batch-effect diagnostics.
- Acceptance: published benchmark dataset and comparison to reference outputs.

### D. Protein and structure
- Protein annotation/domain/topology with versioned InterPro and validated specialised predictors.
- PDB/mmCIF chain handling, biological assemblies, missing residues, ligand and cofactor support.
- Structure prediction and confidence interpretation kept distinct from experimental evidence.
- Acceptance: reference structures and alignment/metric comparisons.

### E. Docking and molecular dynamics
- Receptor/ligand preparation, protonation, charge assignment, rotatable bonds, box generation,
  Vina execution, pose parsing, interaction fingerprints and rescoring.
- Benchmark against known ligand complexes; docking score never described as proof of binding.
- MD: explicit/implicit solvent options, force-field compatibility, ligand parameterisation,
  equilibration, production, trajectory analysis and reproducible configuration.
- Acceptance: published benchmark complexes and stability/trajectory validation.

### F. Proteomics and PTMs
- Raw vendor conversion delegated to validated converter; search via FragPipe/MSFragger,
  DIA-NN or MaxQuant; import identification and quantification results.
- PTM localisation, FDR, missing-value policy and batch correction.
- Acceptance: reference PRIDE dataset and comparison with published analysis.

### G. Experimental analysis
- Microscopy: Cellpose/StarDist optional deep segmentation, z-stack/time-series support,
  calibration, segmentation QC and ground-truth metrics.
- Flow: single-stain compensation, FCS metadata, interactive gating, FlowSOM/UMAP optional,
  batch strategy and gate reproducibility.
- Assays: 4PL/5PL model diagnostics, dilution validation, uncertainty and out-of-range warnings.
- Acceptance: annotated reference images/FCS/assay datasets with expected outputs.

### H. Systems biology and discovery
- Pathway maps and cross-talk with versioned resources; ODE/Boolean/SBML validation.
- Cell stimulation remains a treatment-plan designer unless validated perturbation models exist.
- Virtual-cell and reverse-design outputs must be framed as research predictions with uncertainty,
  trained-data scope and out-of-distribution warnings; no guaranteed biological outcomes.
- AI assistant citations must resolve to source records and must never invent references.
- Acceptance: perturbation benchmark, prospective validation plan and traceable evidence.

## Build order
1. Stabilise release engineering and Windows runtime.
2. Complete genome and transcriptomics pipelines.
3. Complete structure, docking and molecular dynamics.
4. Complete proteomics, microscopy and flow workflows.
5. Complete systems integration and discovery features.
6. Run full cross-module acceptance testing and release audit.

A module is complete only after its acceptance criteria are met. If a capability depends on an
external scientific executable, that dependency and its supported version must be explicit.


### Module 02 — Variants & Domains acceptance gates
- VCF 4.x parsing for plain/gzip files, multi-allelic ALT splitting, INFO/FORMAT and sample genotype handling.
- PASS/QUAL/AF/consequence filtering and REF-allele validation against a matching reference FASTA.
- Ensembl VEP region annotation with transcript-level consequences, canonical transcript, HGVS and available predictors.
- InterPro protein-domain retrieval and residue-coordinate overlap mapping.
- CSV and annotated VCF export with source, retrieval date and analysis provenance.
- Acceptance: reference VCF fixtures, REF-match/mismatch fixtures, VEP/InterPro service checks,
  benchmark concordance against a documented VEP release, and Windows GUI acceptance.
- Not in scope unless separately implemented: symbolic SV/CNV interpretation, ACMG clinical
  classification, and pathogenicity assertions.


### Module 03 — Chemistry acceptance gates
- Single-structure SMILES/InChI/MOL-block parsing, sanitisation, canonical identity and 2D depiction.
- RDKit descriptor panel and documented Lipinski/Veber/Ghose/Rule-of-3 heuristics.
- Morgan radius-2 fingerprint similarity and ranked Tanimoto comparisons.
- SMARTS substructure search, optional stereochemical matching and matched atom indices.
- Batch CSV/TSV/TXT/SDF/MOL import, per-compound descriptor calculation and invalid-row reporting.
- SDF export with optional ETKDG conformer generation and MMFF/UFF minimisation.
- Acceptance: reference compounds, invalid-structure cases, stereochemistry cases, SDF round-trip,
  large vendor-library performance and Windows GUI acceptance.
- Not in scope: trained ADMET/toxicity prediction, docking affinity, target engagement or biological activity claims.
