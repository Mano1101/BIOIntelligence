# BIOINTELLIGENCE — completion roadmap

Release 1.0.0 is the application assembled and verified as one piece. This
document is what comes after it: what the audit found missing, in the order
that most reduces the chance of a user hitting something broken.

The first stage is not a feature. It is making the evidence real — a Windows
build and run, a test suite that completes, and a sweep for controls nobody
has ever pressed. Until that is done, every other claim in this project
carries an asterisk. `docs/ARCHITECTURE_AND_FUNCTIONALITY_AUDIT.md` holds the
measurements behind it and `KNOWN_LIMITATIONS.md` the full list.


This roadmap defines what “complete” means for the original platform specification. A feature is
not marked complete merely because a tab or button exists. It must have an implemented workflow,
input validation, error handling, reproducible outputs, tests on reference data, and documented
limitations. External engines must be version-detected and their licenses respected.

## Where 1.28.0 left the interface

Done in 1.28.0: the appearance of the application is in files rather than in
Python. Four editable stylesheets under `biointel/theme/`, and one Qt Designer
`.ui` file per page under `biointel/ui/`, generated from the real pages and
applied at startup. Wording, tooltips, fonts, per-widget stylesheets, sizes,
tab titles and layout spacing can all be changed without touching the source;
adding, removing or rewiring controls still cannot, and the Build Status page
reports what each file did. See `docs/EDITING_THE_INTERFACE.md`.

What this does not yet cover, in the order it is worth doing:

1. **Structure from the designer.** Loading a `.ui` file as the page itself,
   with the Python code finding its controls by name afterwards, so controls
   can be added and moved in the designer. It is a per-page re-architecture
   and should be done page by page, starting with the five pages marked for
   visual redesign.
2. **A theme chooser in the application**, so an edited theme can be switched
   to without restarting and without an environment variable.
3. **The visual redesign itself** of Transcriptomics, Proteomics, Imaging,
   Molecular Biology and Research Hub, which is now a question of editing
   files rather than editing source.

## Known limitation: the test suite's memory

Running all 4,200 tests in one process builds and discards hundreds of Qt
windows, and about 210 MB is not released per window. Near the end of a full
run the process can abort inside the C allocator. It is not caused by any one
test -- the test that aborts passes on its own -- and it does not affect the
application, which builds one window per process. Measured with and without
the interface files to confirm those are not the cause: 839/1048/1259 MB over
three windows with them, 836/1044/1253 MB without. Splitting the suite across
processes would settle it.

## Where 1.27.0 left Gate C

Done in 1.27.0, inside the existing Molecular Docking page rather than as new
module pages:

- **Advanced interaction chemistry.** Donor and acceptor perception, polar
  hydrogens placed at a chosen pH, hydrogen-bond angles and distances,
  aromatic ring geometry with parallel and T-shaped stacking, salt bridges
  between charged-group centroids with the charge set from pKa values,
  cation-pi, halogen bonds, metal coordination and water bridges. Every
  criterion carries its source. Cross-checked against PLIP and ProLIF.
- **Ensemble docking intelligence.** Pose clustering across conformations with
  symmetry-corrected RMSD, binding-pose consistency across receptor
  structures, per-residue interaction occupancy by type, and score
  distributions reported without weighting, with conformational preference
  stated only where the margin exceeds the reporting resolution.

Still open in Gate C, in the order recommended:

1. **Unified 3D structure viewer** — one viewer shared by Structure, Docking
   and Dynamics, with residue highlighting driven by the interaction table, so
   clicking a row shows the interaction it describes.
2. **Ligand-bound molecular dynamics** — ligand parameterisation with
   documented provenance, equilibration checks, and trajectory analysis of the
   complex rather than the apo protein.
3. **Advanced interaction fingerprinting** — bit-vector fingerprints over the
   typed interactions now available, for comparing poses and ligands.
4. **Docking validation and evidence** — redocking recovery on known
   complexes, decoy discrimination, and a report that states what was
   validated and on what.

## Release gates

### Gate A — Desktop reliability
- Windows 10/11 launch and installer smoke tests.
- Test every navigation page, import/export path, project save/reopen, theme, and error dialog.
- CI tests on supported Python versions; dependency lock and clean install test.
- Automated backup, database schema migration, crash-safe writes, and provenance export.

### Gate B — Molecular foundations
- Complete sequence/primer validation and accession retrieval.
- Genome workflows through version-pinned BWA/minimap2, samtools, bcftools and GATK adapters.
- Reference genome/index manager with checksums and assembly/build tracking.
- Variant annotation adapters for Ensembl VEP and ClinVar; clinical classification only with a
  documented ACMG evidence workflow and expert review.
- Transcriptomics adapters for nf-core, STAR/Salmon and R/Bioconductor DESeq2/edgeR; retain the
  current exploratory method but never label it DESeq2/edgeR.

### Gate C — Structural and interaction science
- Vina/Meeko receptor and ligand preparation with explicit protonation, charge and atom typing.
- Docking box from selected residues or validated pocket; pose inspection and interaction
  fingerprints; benchmark on known complexes and decoys.
- Protein-protein and antibody-antigen docking through supported external engines (e.g. HADDOCK
  or ClusPro) with license and server/API constraints documented.
- OpenMM/GROMACS workflows with explicit solvent, force-field provenance, ligand parameter
  provenance, equilibration checks, trajectory analysis and reproducibility reports.
- Never interpret docking scores as measured affinity or MD stability as proof of efficacy.

### Gate D — Omics and experimental data
- Single-cell QC, doublet detection, batch correction, clustering, marker analysis, cell annotation
  and trajectory analysis using supported Scanpy workflows and reference datasets.
- Spatial transcriptomics adapters with coordinate and image provenance.
- Proteomics adapters to FragPipe/DIA-NN/MaxQuant result outputs, peptide/protein FDR, PTM site
  localisation and quantitative comparison. Raw spectra search remains an external-engine job.
- Multi-omics sample mapping, missingness audit, batch/confounder handling and validation splits.
- Microscopy validation on user-provided representative tissue images and ground-truth masks;
  flow-cytometry compensation/gating checks against FlowJo/FCS Express reference outputs.

### Gate E — Systems and discovery
- Pathway dynamics and SBML validation against curated models.
- Cell stimulation designer linked to literature-backed dose/time references and experimental
  controls; no unsupported prediction of cell response.
- Virtual-cell models only after selecting a specific supported cell type, perturbation domain,
  training dataset, held-out benchmark and uncertainty calibration. Out-of-domain cases must be
  rejected or labelled unsupported.
- Reverse molecular design and antibody/guide-RNA design require sequence-specificity,
  off-target, developability and wet-lab validation workflows before being described as usable.
- AI research assistant must cite traceable source records and distinguish measured, inferred,
  predicted and hypothetical statements.

## External requirements

Some capabilities cannot responsibly be bundled as a single self-contained desktop program:
large genome references, GPU models, vendor mass-spectrometry formats, licensed databases, and
specialist engines such as GATK, OpenMM, GROMACS, FragPipe, DIA-NN, MaxQuant, Vina, HADDOCK and
ClusPro. BIOINTELLIGENCE should orchestrate these where technically and legally supported, record
versions and commands, and provide validated import/export rather than reimplementing them poorly.

## Current 0.5.0 scope

0.5.0 adds a regression-test baseline for selected offline engines and project persistence. It is
not the final complete platform. The next acceptance target is Gate A, followed by Gate C docking
preparation and Gate B validated RNA-seq/genome pipeline adapters.
