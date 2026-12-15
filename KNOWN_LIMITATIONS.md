# Known limitations

Everything this release does not do, or does not know that it does. Read this
before relying on any number the application produces.

The list is long on purpose. A short limitations page in a scientific
application usually means nobody looked.

---

## 1. Where this was built and verified

**Nothing in this release has been run on Windows.** The shipping target is
Windows 11. Everything was built and tested on Linux with an offscreen Qt
platform. The installer, the PyInstaller build, high-DPI scaling, paths with
spaces and drive letters, and the QtWebEngine 3D viewers are all unexercised
on the platform users will run.

This is the single largest gap. Every other statement in this project carries
an asterisk until it is closed.

## 2. External programs

None of these is installed in the environment where the application was
built and tested, so the code that calls them is tested against recorded
responses or not at all:

AutoDock Vina · GROMACS · GATK · STAR · salmon · samtools · bcftools ·
BWA · minimap2 · Nextflow · BLAST+ · the Open Babel command-line tool

The Open Babel **Python binding** is installed and is used, for placing polar
hydrogens. The environment report currently calls Open Babel missing when
only its command-line tool is absent; that wording is wrong and is on the
list to fix.

Docking does not need Vina — the engine is built in and verified. The rest of
the list genuinely gates the features that name it.

## 3. Network services

Every bioinformatics API is blocked from the build environment: NCBI,
Ensembl, UniProt, STRING, Reactome, KEGG, ChEMBL, Europe PMC, the PDB, IDR,
AlphaFold DB. **No connector in this application has ever made a live call in
testing.** They are tested against recorded responses only.

## 4. What docking can and cannot say

- A docking score is an empirical ranking number. It is **not** a binding
  free energy and **not** a measured affinity.
- Docking produces a geometry and a score. Whether binding inhibits,
  activates, or does nothing at all is in neither of them and cannot be
  derived from them. Every report in the application says this.
- Ensemble docking has **never been run with real AutoDock Vina output**. The
  wiring is tested with pose files written in Vina's format by the test
  itself, which the test says in its own docstring.
- A funnel refines only what the screen let through. A good ligand ranked
  badly by the cheap stage is lost before the accurate stage sees it, and
  nothing in the output would show it unless the full check is run.
- The staged-docking stage settings are defaults chosen for a ten-to-one cost
  ratio. They are not optima measured on any target.

## 5. What interaction chemistry cannot say

- An interaction list describes one pose of one structure. It is not a
  measurement of affinity.
- pKa values are model-compound values, not computed for the structure in
  hand. A buried or electrostatically coupled residue may be in the other
  protonation state.
- Histidine tautomers are not resolved by the coordinates, and the report
  says so rather than choosing one.
- Side-chain and ligand torsions are taken as given, so no interaction that
  would need a small rearrangement will appear.
- Alternate conformers other than the first are skipped.
- Where this application and PLIP or ProLIF disagree, that is a question, not
  a verdict. The implementations protonate differently and draw their cutoffs
  in slightly different places.

## 6. What the watermark reader cannot say

- It answers whether a sequence carries **that** watermark with **those**
  keys. Scored with the wrong keys or the wrong n-gram length, a watermarked
  sequence looks exactly like an unwatermarked one.
- A score at chance is an absence of evidence, not evidence of absence. It
  does **not** show a sequence is natural, or that no model designed it.
- It does not generate watermarks. That needs a watermarked ProteinMPNN;
  watermarking structures needs the fine-tuned AlphaFold 3 whose weights come
  under their own terms. Neither ships here.
- It identifies no model, and it is not a biosecurity screen.
- The p-value treats g-values as independent. Overlapping n-grams and
  repeated contexts are not fully independent, so a borderline p-value is
  softer than it looks; the report counts repeated contexts and says so when
  they are more than a fifth.

## 7. Molecular dynamics

OpenMM is installed. **No production simulation has been run**, and no
trajectory this project produced has been analysed. The MD paths are
readiness-checked. Where the application reports MD readiness it says that is
what it is.

## 8. Omics, imaging and flow

- Single-cell and microscopy workflows named in the master prompt are not
  built. scanpy is installed; Cellpose and StarDist are not.
- The exploratory differential-expression method in the application is the
  project's own and is never labelled DESeq2 or edgeR. Those remain external
  tools.
- Spatial transcriptomics is not implemented.

## 9. Variants and clinical interpretation

The application does not provide clinical diagnosis, treatment advice, or
patient-specific medical decisions, and must not be used for them. Variant
annotation, population frequency, pathogenicity prediction and clinical
significance are kept visibly separate, and none of them is a diagnosis.

## 10. Reproducibility

Analyses run on the module pages are recorded in the project database with
their parameters, a summary of the result and a provenance sentence. Those
records do not carry input and output file hashes or an environment
snapshot, so such an analysis can be described but not replayed exactly.

The Workflows page does keep a full manifest (input and output SHA-256,
every setting, software versions) and can replay a run. Its limits:

* It runs its own set of eleven operations (reading, filtering, merging and
  writing tables, normalisation, a quick differential-expression test, PCA,
  group comparisons and summaries). It does not yet drive the other pages'
  tools, so DESeq2, docking or imaging cannot be a workflow step.
* Pause and cancel act between steps. A step that has started finishes
  first, because a Python thread cannot be stopped safely in the middle.
* The memory a step needs is estimated from the size of its inputs, not
  measured. A step larger than the whole budget still runs, on its own.
* Reused results are kept in a cache folder on this computer; clearing it
  only means the next run calculates everything again.

Cancellation on the module pages exists on some long jobs rather than all,
and there is no central external-tool registry.

## 11. The test suite

A full single-process run of all 4,315 tests aborts inside the C allocator
near the end: roughly 210 MB is not released per Qt window and hundreds of
windows are built in one process. Every test passes. Measured with and
without the editable interface files to confirm those are not the cause. The
application builds one window per process and is unaffected. The suite needs
splitting across processes.

## 12. The editable interface

- Page files carry wording, tooltips, fonts, per-widget stylesheets, sizes,
  tab titles and layout spacing. They **cannot** add, remove or move a
  control, or change what a control does.
- Stylesheets are read once at startup; an edit shows after a restart.
- Qt ignores a stylesheet rule it cannot parse rather than reporting it, so a
  typo in a selector silently does nothing.
- The stylesheets are concatenated in a fixed order and a later rule of equal
  specificity wins. In the light theme `command_center.qss` is applied after
  `light.qss`, so editing the primary button in `light.qss` alone appears to
  do nothing.

## 13. Architecture

The folder layout in the master prompt — `services/`, `workers/`, `models/`,
`validators/`, `exporters/`, `provenance/`, `workflows/` — does not exist. The
separation it describes does, and is tested. See `ARCHITECTURE.md` for why
restructuring 117 modules in one commit was judged the wrong trade, and
`DEVELOPMENT_ROADMAP.md` for what is actually missing.

## 14. Licences and third-party restrictions

- **Glide (SP, XP)** is commercial Schrödinger software. It is not included,
  not reimplemented, and cannot be. What this application provides is the
  screen-then-refine practice on its own engine.
- **AlphaFold 3 weights** come under their own Terms of Use and are not
  redistributed.
- **ProteinMPNN** is not shipped.
- See `THIRD_PARTY_NOTICES.md` and `LICENSES.md`.

## 15. AI-assisted output

Any AI-generated explanation in this application is interpretation, not
evidence. It does not overwrite a computed result, and a conclusion that
rests on it is marked as needing human review.

## 16. Live Cell View

**No live call has been made.** Every bioinformatics API is blocked from the
environment this was built in, so the UniProt path is tested against recorded
responses only. The parsing, the allowlist, the evidence classification, the
compartment mapping and the offline cache are all exercised by tests; the
behaviour of the real endpoint under rate limits, redirects, partial responses
or a schema change is not.

**It reports, it does not predict.** Locations come from what a database
records. If no database records a location, none is produced — this build runs
no localisation predictor, and no similarity search from a pasted sequence.

**Coverage of the compartment vocabulary is finite.** 40 compartments with GO
Cellular Component identifiers, matched against a synonym table. A location
string outside that table is reported as unmatched rather than placed
approximately, which means the count of locations shown can be lower than the
count the source holds. The status line always says how many were unmatched.

**Only UniProt is actually fetched.** The Human Protein Atlas, STRING,
Reactome, Open Targets, ChEMBL and Europe PMC appear as outward links. The
multi-source protein card and the interaction-network panel described in the
specification are not built, so "sources that disagree are shown side by side"
is implemented and tested but has, in this build, only one fetching source to
disagree with itself across isoforms and annotations.

**The particle walkthrough is not a model.** It has no parameters fitted to
anything and makes no quantitative claim. Size thresholds in it are
conventions from the literature, not boundaries a cell enforces; endosomal
escape is marked as a contested hypothesis because the field has not settled
it. It must not be used to argue that a particle is safe, toxic, or will
deliver anything.

**Not an enrichment analysis.** The CSV overlay counts placements per
compartment. A protein recorded in four compartments contributes four counts,
there is no background model, and no p-value is produced or implied.

**The cache has no invalidation beyond age.** Entries older than 30 days are
refetched when online; nothing watches for an upstream revision. An offline
answer is labelled with the date it was cached and should be treated as of
that date.

## 17. Cell blueprint (online-first)

**No live call has ever succeeded from the build environment.** Every host in
the connector registry is blocked there. The allowlist, the retry and backoff
arithmetic, the error classification, the rate limiter, the parsers, the cache
and the tier labelling are all exercised by tests against recorded responses
and simulated failures; the behaviour of the real endpoints is not. Run "Check
the data sources" first on a connected machine — that report is the first
evidence any of it works.

**The OLS4 endpoint shape is unverified.** EBI rate-limited the check while
this was being written. The parsing follows OLS4's documented JSON-HAL shape,
and an answer it cannot read is reported as a changed API rather than as an
absent cell type, but the cell-type tree should not be trusted until the health
check reports the service answering.

**Seven of nine built-in organisms have no measured expression.** The Census is
human and mouse; HPA is human. For rat, rabbit, guinea pig, pig, dog, macaque
and zebrafish the expression column is unavailable by design. Ortholog transfer
is offered instead, labelled Tier C, and is weak evidence — more so the further
apart the organisms.

**GO annotation is not cell-type specific.** A compartment's protein list is
annotation for the *organism*. Nothing in this build filters a compartment's
membership by cell type, because no resource here holds that.

**Protein lists are pages, not compartments.** Large compartments hold tens of
thousands of annotations; 100 load at a time and the footer gives the true
total. Only the visible page's proteins are queried for expression.

**Expression is mRNA.** Not protein abundance, not activity. Aggregated across
datasets whose authors each used their own definition of the cell type. No
statistical test, no background model, no p-value, and no comparison between
cell types or organisms is implied — absolute numbers are not comparable
across organisms, which come from different datasets, protocols and depths.

**Proteome accessions and taxon IDs are not verified in this build.** No
proteome accession is hard-coded; they are resolved at runtime. Taxon IDs and
Ensembl names are this build's knowledge and are marked unverified until
`verify()` confirms them against Ensembl.

**cellxgene-census is a large dependency** — roughly 190 MB with TileDB-SOMA
and PyArrow — and it has not been installed or run on Windows. Without it the
blueprint still works; only the measured column is unavailable, and it says
which package is missing.

**The cache has no invalidation beyond age and size.** 30 days, 500 MB, oldest
first. Nothing watches for an upstream revision, so an entry is only as current
as its retrieval date, which is shown.

**It is not a simulation.** Nothing models a cell, nothing predicts behaviour,
and no claim is made about the effect of any drug or particle.

## 18. Packages centre and BiOmni AI

**The resume path is tested; the real download is not.** A local server that
drops mid-transfer proves the Range request, the byte-for-byte result and the
whole-file checksum. No bundle has been fetched from a real mirror from this
environment, because the data hosts are blocked here, so sustained
multi-gigabyte transfers, mirrors that silently truncate, and servers that
advertise `Accept-Ranges` and then ignore a Range are untested against the
real thing.

**Resume has a floor.** A partial file under 4 MB
(`core_data_download.RESUME_THRESHOLD`) is refetched rather than resumed,
because a Range round trip costs more than the bytes. A connection that dies
in the first few megabytes of every attempt will make no progress; nothing in
this build detects that and says so.

**The disk guard checks free space, not what else will use it.** It refuses a
plan that does not fit and skips a file that would not fit, but another
program filling the disk during a long download is not accounted for.

**BiOmni has never been called.** Phylo's API is in early access and needs a
paid plan with a prepaid balance; no key exists in this environment and the
host is blocked from it. The request sequence follows Phylo's published
documentation and the parsing is tested against recorded shapes, including
shapes it cannot read, but no live call has been made. The first run with a
real key is the first real test.

**Phylo's citations field is not documented.** Their quickstart does not
describe one, so this build does not pretend to extract citations: whatever
the agent includes arrives inside the answer text.

**An agent's answer is not a result.** It comes from an external AI on the
user's own account. Nothing here checks whether it is correct, whether its
citations exist, or whether its reasoning holds, and the panel says so every
time it shows one. Phylo state that task sessions may be used to train their
models, so unpublished or confidential data should not be sent.
