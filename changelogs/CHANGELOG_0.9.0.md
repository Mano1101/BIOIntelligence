# BIOINTELLIGENCE 0.9.0 — Variants & Domains VCF workflow

## Implemented
- New `core_vcf.py`: VCF 4.x plain/gzip parser, multi-allelic ALT splitting,
  INFO/FORMAT parsing, sample genotype/carrier extraction and allele-specific AF.
- Filtering by PASS, QUAL, AF and VEP consequence.
- Streaming FASTA REF validation with contig alias handling.
- Ensembl VEP region REST integration with batches up to 200 alleles.
- Consequence, gene, transcript, HGVSc/HGVSp and available missense predictor display.
- Protein residue to InterPro domain interval overlap.
- VCF workflow UI, reference validation status, CSV export and annotated VCF export.
- Project history/provenance logging for reference checks and VEP annotation.
- Expanded built-in interpretation notes and explicit limitations.

## Automated validation
- Full suite: 51 tests passed.
- Python syntax compilation: to be rerun for release packaging.
- VEP REST call tested with a mocked response; no live external VEP call was made.
- InterPro mapping tested using deterministic fixture data.

## Limitations
- Symbolic SVs, breakends, CNVs and complex structural-variant interpretation are not supported by this small-variant workflow.
- No ACMG/AMP clinical classification or pathogenicity assertion.
- Reference FASTA must match the VCF assembly; human VEP species setup assumes GRCh38 coordinates.
- No left-normalisation is performed; use bcftools norm before clinical/benchmark comparisons.
- Windows GUI launch/installer acceptance and live database service tests remain pending.
