# BIOINTELLIGENCE — architecture and functionality audit

Prepared against the master prompt's section 21, which asks for an audit of
what exists before more is built. Everything below was measured in the source
tree and by running the code, not estimated. Where a number came from a test
run, the run is named.

- **Audited build:** the tree released as 1.0.0 — 1.26.0 as supplied plus the
  1.27.0, 1.27.1, 1.28.0 and 1.29.0 development work, assembled and verified
  as one release.
- **Test suite at the time of writing:** 4,320 tests collected; 4,316 passed and 4 skipped in the release verification run.
- **Platform the audit ran on:** Linux container with an offscreen Qt
  platform. The shipping target is Windows 11, and nothing here was run on
  Windows. That is the single largest gap in the evidence below.

---

## 1. What exists

| Thing | Count |
| --- | --- |
| Navigation pages | 32 |
| Page modules (`biointel/mod_*.py`) | 31 |
| Scientific core modules (`biointel/core_*.py`) | 117 |
| Test files | 136 |
| Tests | 4,320 |
| Documents in `docs/` | 10 |
| Editable stylesheets | 4 |
| Editable page files | 32 |

The architecture already separates what the master prompt asks to be
separated: `core_*` modules hold the science and import no Qt; `mod_*` modules
hold the pages. That rule holds across all 148 of them, and it is why the
scientific code is testable without a display.

## 2. What actually works, and how that is known

Working, with tests that check the result rather than that the code ran:

- **Docking.** A pure-Python implementation of the AutoDock Vina scoring
  function. Verified by self-docking recovery (0.46 Å, rank 1) and by grid
  convergence — interpolation error falls as spacing², which is what
  distinguishes a correct grid from a plausible-looking bug. Vina itself is
  not needed for it and is not installed here.
- **Interaction chemistry (1.27.0).** Verified against a geometry built on
  purpose from real crystal residues: all four constructed interactions
  recovered at their constructed distances and angles, and nothing else
  reported. Three of the four residues independently confirmed by PLIP 3.0.1,
  with the fourth difference explained by a protonation choice.
- **Ensemble intelligence (1.27.0).** Clustering, cross-conformation
  consistency, occupancy and score statistics, each checked against pose sets
  arranged so the answer is known, including the cases the report must refuse
  to call.
- **SynthID Bio watermark reading (1.27.1).** Reproduces the three mean
  g-values Google DeepMind publishes — 0.7286, 0.7714, 0.5512 — exactly.
- **Superposition.** A shape moved 9–12 Å superposes to 0.000 Å and then
  scores within 0.006 kcal/mol of the original.
- **ΔΔCt / qPCR.** Three implementations were checked against each other
  before being consolidated.
- **Editable interface (1.28.0).** An edit in a page file lands on the widget
  it was made for and on no other — tested directly, because the first
  implementation did not have that property.

## 3. What has no test, or a test that only proves the code ran

These are the honest gaps, in the order they matter:

1. **Nothing has been run on Windows.** The installer, the PyInstaller build,
   high-DPI behaviour, file paths with spaces and drive letters, and the
   QtWebEngine viewers are all unexercised on the target platform. Every other
   item in this audit is conditional on that.
2. **Every external program is absent here**, so the code paths that call
   them have only been tested against recorded responses or not at all:
   AutoDock Vina, GROMACS, GATK, STAR, samtools, bcftools, BWA, minimap2,
   salmon, Nextflow, BLAST+ and the Open Babel command-line tool. The Python
   binding for Open Babel is installed and is used for hydrogen placement; the
   command-line tool it reports as missing is a different thing, which the
   environment report should say more clearly.
3. **Every network API is blocked from this environment** — NCBI, Ensembl,
   UniProt, STRING, Reactome, ChEMBL, Europe PMC, PDB, IDR. Connectors are
   tested against recorded responses only. No live call has been made.
4. **Ensemble docking end to end has never run with real Vina output.** The
   wiring is tested with pose files written in Vina's format; the test says so
   in its own docstring.
5. **Molecular dynamics is readiness-checked, not run.** OpenMM is installed;
   no production simulation has been executed and no trajectory has been
   analysed from one this project produced.
6. **Single-cell and microscopy workflows** named in the master prompt are not
   built: scanpy is installed, Cellpose and StarDist are not.

## 4. Where the tree departs from the architecture in the master prompt

The prompt asks for `services/`, `workers/`, `models/`, `validators/`,
`exporters/`, `provenance/` and `workflows/` packages, and for `tests/` split
into `unit/`, `integration/`, `gui/`, `scientific/`, `regression/`,
`security/`, `performance/` and `fixtures/`. **None of those folders exist.**
The work they describe is largely present but spread across flat `core_*`
modules and a flat `tests/` folder.

This is worth being precise about rather than rushing to restructure:

- The separation the prompt is really asking for — GUI apart from science,
  reusable algorithms apart from page code — **already holds**, and is tested.
- Moving 117 core modules into subpackages is a large, risky, purely
  mechanical change that would touch every import and every test while
  changing no behaviour. It should be done incrementally, as modules are
  edited for other reasons, not as one commit.
- What is genuinely missing, as opposed to differently arranged, is: a single
  **analysis manifest** format with input and output hashes and an environment
  snapshot; a **workflow engine**; **cancellation** for long jobs; and a
  **central external-tool registry**. Those are features, not folders, and are
  in the plan below.

Missing root documents the prompt asks for: `CHANGELOG.md` (there are eleven
per-version changelogs but no combined one), `requirements-lock.txt`,
`environment.yml`, `LICENSES.md`, `SECURITY.md`, `CONTRIBUTING.md`,
`ARCHITECTURE.md`, `SCIENTIFIC_VALIDATION.md`, `KNOWN_LIMITATIONS.md`.

## 5. Known defects and risks found during the audit

| Severity | Finding |
| --- | --- |
| High | The test suite aborts in the C allocator near the end of a full run. About 210 MB is not released per Qt window and hundreds are built in one process. Measured with and without the new interface files to confirm those are not the cause (839/1048/1259 MB over three windows with, 836/1044/1253 MB without). The application builds one window per process and is not affected; the suite needs splitting across processes. |
| High | No Windows verification of anything in this release. |
| Medium | `write_ensemble_viewer_html` used `json` without importing it, so the 3D overlay viewer raised `NameError` the first time a user pressed the button. Fixed in 1.28.0, found by a test for undefined names rather than by anyone using the feature — which suggests other buttons on rarely used pages may be in the same state. |
| Medium | Network user agents still announced version 1.18.0 in a 1.26.0 build. Fixed by putting the version in one place. |
| Medium | PLIP aborts the interpreter when imported after certain other libraries, and RDKit segfaults if Open Babel is imported first. Both are now contained, but they show the application is one careless import away from a crash with no error message. |
| Low | The environment report calls Open Babel missing when only its command-line tool is absent. |

## 6. Prioritised plan

Ordered by what most reduces the chance of a user hitting something broken.

**Stage 1 — make the evidence real (highest value, no new features).**

1. Build and run on Windows 11: installer, first launch, one workflow per
   page, high-DPI, a path with spaces. Until this is done, every claim in this
   project carries an asterisk.
2. Split the test suite across processes so a full run completes.
3. Sweep for buttons that have never been pressed — the `NameError` above was
   one. A GUI smoke test that presses every primary action on every page with
   example data would have caught it.

**Stage 2 — reproducibility, which the prompt asks for and which is missing.**

4. One analysis manifest: input and output hashes, parameters, software and
   database versions, environment snapshot, timestamps, warnings, limits.
   Write it from every module through one service.
5. A central external-tool registry: detect, version, health-check, and show
   the status in the GUI, with an actionable install message.
6. Cancellation and progress for every long job.

**Stage 3 — the science the prompt names next.**

7. Staged-precision docking (the SP/XP question — see below).
8. Docking validation: redocking recovery and decoy discrimination on known
   complexes, reported as a benchmark rather than asserted.
9. Unified 3D viewer with residue highlighting driven by the interaction
   table.
10. Ligand-bound molecular dynamics, actually run.

**Stage 4 — the rest of the prompt's module list**, taken in the order the
user needs it rather than the order it is written.

## 7. The SP versus XP question

Both are modes of **Glide**, which is commercial software from Schrödinger. It
cannot be bundled, reimplemented from its papers, or shipped inside
BIOINTELLIGENCE, so "adding SP and XP docking" is not something this project
can honestly do.

What the comparison actually says, from the published numbers:

- The three modes are a funnel, not alternatives. Glide HTVS docks at roughly
  2 seconds a compound, SP at roughly 10 seconds, XP at roughly 2 minutes; XP
  uses anchor-and-grow sampling and a different scoring function.
  (Schrödinger, *Docking and scoring*.)
- XP reports roughly an order-of-magnitude better enrichment than SP
  (Friesner et al. 2006, doi:10.1021/jm051256o) — a comparison internal to
  Glide.
- On pose accuracy the gap is much smaller. Schrödinger's own 2024 benchmark
  over 765 self-docking cases: SP 82.3% within 2 Å at 27 s/ligand, XP 84.1% at
  158 s/ligand.

So: **XP is not simply better.** It buys enrichment, which matters when
ranking a library, at roughly six times the cost, and it buys very little pose
accuracy. The standard practice is to use the cheap mode on everything and the
expensive mode on the survivors.

**What can be added here is that practice, on the engine this application
already has**: a staged protocol that docks everything with fast settings,
keeps the top fraction, re-docks those with exhaustive settings and exact
rescoring, and reports what the second stage changed — how the ranking moved,
and how many of the final top poses the fast stage would have thrown away.
That is the part of SP-versus-XP that transfers, it is testable, and it does
not require anyone to own a Glide licence. It is Stage 3, item 7.

## 8. What this audit does not establish

It does not establish that the application works on Windows, that any external
engine runs, that any network connector reaches its database, or that any
scientific result here has been compared against an experiment. Those are
different kinds of evidence from the ones gathered above, and the plan is
ordered to get the first of them next.

---

## Addendum — where Live Cell View was placed, and why

The specification named the Cell Viewer as one candidate and a page of its own
as another. The audit rule is that a new capability goes where its data and its
drawing already are, and a new page is justified only when nothing existing
owns the subject.

**Chosen: inside `mod_cell_viewer.py`, as two extra tabs.**

What was already there and is now reused rather than rebuilt:

| Existing | Reused for |
|---|---|
| `CellCanvas` — clickable 2D cell, hit-tested smallest-first | Lighting up the compartments a lookup returns |
| The 18-compartment drawing and its 40-site atlas with GO CC identifiers | The vocabulary a UniProt location string is matched against |
| `core_protein._http_json` | The one HTTP client; no second one was written |
| The page's detail pane and export plumbing | Provenance display and CSV/JSON export |

What a separate page would have cost: a second cell drawing or a cross-module
import of the canvas, a second HTTP path, and a user who has to know that
"where does this protein live" is on a different page from the picture of the
cell. Rejected.

Four new core modules were added rather than extending `mod_cell_viewer.py`,
keeping the project's rule that scientific logic imports no Qt:
`core_db_links` (the allowlist), `core_cell_locations` (compartments and
evidence codes), `core_cell_protein` (fetch, cache, parse, place) and
`core_particle_route` (the conceptual walkthrough). All four are tested with no
display. `NAV_ITEMS` is unchanged, and a test asserts no new page was added.

---

## Addendum 2 — the online-first blueprint, as built

The audit in `docs/LIVE_CELL_BLUEPRINT_AUDIT.md` planned eight core modules in
a fixed order. What was built, and what the order bought:

| # | Module | Tests | Why it came when it did |
|---|---|---|---|
| 1 | `core_resources` | 55 | The allowlist, retry, backoff, rate limiter, error classification, health and release probes. Everything else fetches through it, so it could not come second. |
| 2 | `core_cache` | 26 | TTL, size cap, clear, migration from the old cell-view cache. The provenance envelope every answer is stored in. |
| 3 | `core_species` | 28 | Registry with user-addable organisms, runtime proteome resolution, Ensembl verification. |
| 7 | `core_tiers` | 21 | **Built fourth, not last.** The rule "never present Tier C as measured" is enforced by one function; written last, it would have been retrofitted onto callers that had already got it wrong. |
| 4 | `core_cell_ontology` | 23 | OLS-backed Cell Ontology search, terms, hierarchy, Uberon links. |
| 6 | `core_orthologs` | 20 | Compara orthologues with type and both identities kept. |
| 5 | `core_expression_census` | 30 | The only Tier A source. The arithmetic is a pure function so it could be checked against a hand-worked example. |
| 8 | `core_blueprint` | 42 | Assembly and the session manifest. |
| 9 | Cell Viewer tab | 20 | Selectors, on-demand compartment loading, species comparison, cache panel, source health, export. |

265 tests, none of which touch the network: every response is supplied by an
injected fetcher or slice reader. That is what made it possible to test a 429
asking for 600 seconds, a lookalike host, an API that changes shape, and a
cell type the Census has no cells for — none of which a live endpoint would
produce on cue.

### Two defects the tests found while being written

- `_term_from` read the ontology name from `ontologyId` only, which the OLS
  *term* endpoints return. The *search* endpoint returns `ontology_name`, so a
  provisional PCL term came back looking like a settled Cell Ontology term.
- `_embedded` returned `[]` both for "the list is empty" and "there is no list
  here", so an answer the parser could not read was reported as "no cell type
  matches". The two are now distinct, and the second is reported as a changed
  API.

Both were in the class of failure this project cares most about: an absence of
data presented as a finding.

### Placement, again

`NAV_ITEMS` is unchanged. The blueprint is a sixth tab in the Cell Viewer,
beside the drawing and the protein lookup it shares an atlas with. A test
asserts no new page was added.
