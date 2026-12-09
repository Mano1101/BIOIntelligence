# BIOINTELLIGENCE 0.17.0 — Genome & RNA-seq Pipeline Integration

## Added
- Genome tool inventory for BWA, minimap2, samtools, bcftools and GATK with version-query attempts.
- Reference FASTA registration manifest with assembly/species fields, file size and SHA-256 checksum.
- Streaming FASTQ structural/base-composition QC (up to the first 100,000 reads per file).
- minimap2 read alignment adapter with selectable short-read/long-read presets.
- samtools coordinate sort and BAM indexing after alignment.
- Safe argument-vector adapters for BWA-MEM (SAM captured from stdout), samtools sort and bcftools mpileup/call.
- nf-core/rnaseq sample-sheet validation and version-pinned Nextflow command builder.
- Optional nf-core/rnaseq execution adapter and external-tool inventory for Nextflow, Docker, STAR, Salmon and Rscript.
- New Genome pipelines tab in Variants and RNA-seq pipelines tab in Transcriptomics.
- Regression tests for FASTQ validation, reference checksums, command construction and sample-sheet validation.

## Important limitations
- Genome reference indexes are not automatically downloaded or built; users must prepare the appropriate index for the selected aligner.
- FASTQ QC is a lightweight structural/base-composition check, not a replacement for FastQC or MultiQC.
- The minimap2 UI workflow currently aligns and sorts/indexes BAM; it does not yet perform read trimming, duplicate marking, recalibration, joint calling or variant filtering.
- BWA-MEM, bcftools and GATK command adapters are available at core level; a complete GUI pipeline and validation against reference truth sets remain future work.
- nf-core/rnaseq is an external workflow. Nextflow, Docker/Singularity/Apptainer/Conda, internet access, references and compute resources are user-managed.
- The existing offline differential-expression calculation remains exploratory and is explicitly not DESeq2/edgeR. The nf-core adapter is the route toward production RNA-seq processing.
- No real external executable was available/used for an end-to-end biological run in this build environment.
- Windows GUI acceptance and real dataset benchmark concordance remain pending.
