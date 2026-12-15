# BIOINTELLIGENCE — changelog

This is release 1.0.0: the first release of the application as a finished
whole, rather than a numbered step on the way to one. The development
releases that built it are kept below, newest first, because the reasoning in
them — what was tried, what was wrong, what the limits are — is the record of
how each part came to be trusted. Each one also remains as its own file under
`changelogs/`.

---

## 1.0.0

The application as it now stands, assembled and verified in one piece.

### The build, which could not be completed before

Reported as "lots of errors when I try to build" and an error on the Inno
Setup file. Six separate faults, every one of them in the build rather than
in the application:

* **The test gate could never pass.** `build_windows.bat` ran `pytest -q`
  over all 155 test files in one process. That aborts at interpreter
  shutdown on memory held by the Qt windows — *after* every test has
  passed — so pytest returns non-zero, and the script concluded the suite
  had failed and refused to build. `tools/run_tests.py` now runs six
  processes one after another, which passes clean.
* **One unavailable package stopped everything.** `requirements.txt` listed
  all 34 imports in one file, several of which have no Windows wheel, and
  `pip install -r` fails as a whole. It now holds only the fourteen the
  application imports in order to open — measured by
  `tools/probe_startup_imports.py`, which opens all 34 pages and records
  what was imported. The other seventeen are in `requirements-optional.txt`
  and installed one at a time by a helper that never fails the build.
* **The icon was unreadable to Inno Setup.** All seven entries in
  `biointel.ico` were PNG-compressed. Windows displays that happily, so the
  icon looked correct in Explorer while `SetupIconFile` refused it and the
  installer build stopped. `tools/make_icon.py` writes BMP entries; a test
  fails if PNG ones come back.
* **The installer script used a directive older Inno Setup rejects.**
  `x64compatible` arrived in 6.3; on 6.0–6.2 the compiler stops with
  "directive is invalid" and writes nothing. It is behind a version check
  now. The script also gained the fixed `AppId` it was missing, without
  which an upgrade installs beside the old copy rather than over it.
* **The built application was missing files.** The spec collected data by
  extension — `.ui .qss .json .csv .png .svg` — so `3Dmol-min.js` and
  `viewer.html` were never shipped and the structure viewer came up blank
  in the built application while working perfectly from source. It also
  named data files one at a time, so `biomni_tools.json` was missing the
  day it was added. The spec now walks the package and ships all 251
  non-Python files.
* **Three build chains lived side by side**, and the two at the top level —
  the ones reached first — were the broken ones. There is now one build
  script, one spec and one installer script. The rest are in
  `packaging/retired/` with a note saying what was wrong with each, rather
  than deleted. The GitHub workflow had both of the same faults and now
  runs the same chain, which a test checks.

A full build was then run here and the result started:
`BIOINTELLIGENCE --self-check` inside the frozen application reported 12
categories, 394 methods, 34 pages and its assets present. That is the first
time this project has been verified as a built application rather than from
source, and the build script and the workflow both run that check now.

It was built on **Linux**, because there is no Windows machine here and
PyInstaller does not cross-compile. So: the spec is right, the data is
collected, and a frozen build starts. It does not say the Windows
executable works, and no installer has been compiled — the Inno Setup
faults were found by reading the script against what the compiler accepts.
Each fault has a test in `tests/test_packaging.py`.

### Latest changes in this release

* **A Workflows page, and the engine behind it** (`core_workflow.py`,
  `mod_workflow.py`). It covers the eight methods of catalogue section 11.1,
  which had no page before. Steps are joined into a graph that is checked
  for missing inputs and loops before it runs. Steps that do not depend on
  each other run side by side within the processor and memory budget set on
  the page. A run can be paused, resumed or cancelled between steps, and a
  failed step is retried as often as its setting allows. Every run writes a
  manifest (input files with SHA-256, every setting, every output's SHA-256,
  software versions) and a W3C PROV provenance graph. A re-run reuses each
  step whose settings and inputs are unchanged and warns when an input file
  has changed. A run can be shared as a zip bundle or as an RO-Crate 1.1
  folder. Three templates ship with it, and earlier runs are listed. The
  operations are the application's own calculations from `core_stats`;
  a workflow file can only name them, never run code of its own.
  `tests/test_workflow_engine.py` covers each of the eight methods.
* **The dashboard header no longer follows you into a method.** The full
  114-pixel band with the artwork belongs to the overview; opening a category
  or a method drops it to a 56-pixel bar, so the workspace gets the height
  back.
* **SYSTEM ONLINE moved to the sidebar, as a button.** It sits at the foot of
  the navigation, counts what it can actually check (the catalogue loaded, and
  whether any method's picture is missing), and opens the Build Status page
  when clicked. The notification bell, the gear, the user chip, the Active
  Project box and the "all systems nominal" line are gone — none of them was
  reporting anything.
* **One version number.** The window title and the footer now read
  `biointel/version.py`, so they cannot drift apart again.
* **Biomni's own tool catalogue is in the application.** 224 tools, read from
  the Biomni repository's `tool_description` files, searchable on the BiOmni
  AI page and suggested on each method's Skills tab. None of them runs here:
  Biomni runs on the owner's Phylo account, and the page says so. The
  Apache-2.0 code licence and the non-commercial terms on several of the
  underlying databases are both recorded.
* **Reference data can be collected by stage.** The Packages centre now
  offers the twelve categories as tick-boxes with a depth ladder, and
  downloads the union of what those stages read through the existing
  allowlisted, resumable transfer. Three stages have no reference data mapped
  and say so rather than downloading nothing quietly. The map is a judgement
  written out in `core_stage_resources.py` with a reason per line, not a
  derivation from the catalogue.
* **requirements.txt was badly incomplete** — ten lines against thirty-four
  imports. It is now built from the imports themselves, `environment.yml`
  matches it, and a test keeps both honest.
* **A sweep script opens everything.** `tools/sweep_everything.py` walks all
  12 categories, 65 subcategories, 394 workspaces across 7 tabs and all 34
  working pages. 0 failures.

### What it is

Thirty-four pages across molecular biology, genomes and variants, protein and
structural biology, docking and dynamics, transcriptomics and proteomics,
chemistry, microscopy, flow cytometry, assays, pathways and research
discovery. 117 scientific core modules that import no Qt and are tested
without a display, and 31 page modules that hold the interface.

### What was added on the way to 1.0.0, in short

- **Chemistry-aware molecular interactions.** Donors and acceptors perceived
  rather than guessed, charges set from pKa values at a chosen pH, polar
  hydrogens placed, and every interaction tested against published angle and
  offset criteria that the report cites. Cross-checked against PLIP and
  ProLIF.
- **Ensemble docking intelligence.** Binding modes clustered across receptor
  conformations with symmetry-corrected RMSD, per-residue interaction
  occupancy, and score distributions reported without weighting.
- **Staged-precision docking.** The screen-then-refine funnel, with the cost
  it saved and — on request — the good ligands the cheap stage discarded,
  named.
- **AI protein provenance.** Reads the SynthID Bio watermark, reproducing the
  values Google DeepMind publishes, with the statistics and the limits of
  what a watermark can and cannot show.
- **An interface you can edit.** Four stylesheets and one Qt Designer file per
  page, editable without touching Python.
- **Packages centre.** The reference-data download, in the application
  instead of only in the installer. Preset bundles, the real sizes read from
  the servers before anything is written, a disk-space guard, and progress in
  bytes and seconds rather than a percentage that means nothing. The transfer
  is **resumable**: a dropped connection or a Pause keeps the `.part` file and
  the next attempt sends a Range request for the byte it stopped at, so a
  21 GB bundle does not start over. Verified against a local server that drops
  mid-transfer: the retry asks for the remaining bytes only, the finished
  file matches the source byte for byte, the checksum covers the whole file
  rather than the resumed tail, and a server that ignores Range causes a clean
  restart instead of a corrupt file.
- **BiOmni AI.** Ask your own Biomni agent, on your own Phylo account, from
  inside the application, and log the answer beside your other analyses. Built
  against Phylo's documented API: a project, then a task whose first message is
  the question, then polling, because Phylo say a task can run for hours and
  this does not block on one. The API key is yours, is read from
  `PHYLO_API_KEY` or typed in for the session, and is never written to disk or
  compiled into the build. No project or session identifier ships either.
  Answers are labelled as an external agent's, unvalidated, and are not cached.
- **Cell blueprint (online-first).** A species x cell-type view built from
  live resources rather than from a mirrored database: nothing is copied onto
  the machine but a species registry, the compartment atlas and a 500 MB
  time-limited cache of answers to questions that were actually asked. Pick an
  organism and a Cell Ontology cell type and the cell lays out compartment by
  compartment; open one and its proteins load then. Every value carries a tier
  -- A measured, B curated, C inferred, D unavailable -- decided in one place
  so no caller can mislabel: a human annotation shown for rabbit is an
  inference whatever resource it was read out of. Measured expression exists
  for human and mouse only, and for the other seven built-in organisms the
  expression column stays unavailable rather than being filled in from human;
  the species selector says so before you choose. Expression is streamed and
  reduced rather than loaded, reported as both a mean over every selected cell
  and the fraction of cells expressing, and labelled mRNA rather than protein.
  One gene can be compared across organisms, with ortholog type, identity, and
  the alternatives kept when the call is one-to-many. A per-session manifest
  records every query, resource, release, tier and warning, and exports beside
  the data. Sixteen allowlisted hosts, matched exactly; a lookalike host is
  refused, HTML is never parsed where an API exists, and offline mode serves
  the cache only, dated.
- **Live Cell View.** Inside the Cell Viewer: look a protein up by accession,
  gene symbol, name or a pasted database link, and see every compartment it is
  recorded in lit up at once, each row carrying its GO identifier, its source
  and whether the evidence is experimental or predicted. Sources that disagree
  are shown side by side, never merged; a location this build does not
  recognise is reported, not placed approximately. Beside it, a foreign-particle
  walkthrough: the routes a particle could take into a cell, stage by stage,
  with the proteins at each step, the conditions, the contested parts marked as
  hypotheses, and no claim about what any particular particle would do. A
  pasted link is never fetched as a page: the identifier is read out of it and
  the official API is asked, and only the sixteen allowlisted hosts are ever
  contacted.

### What this release does not claim

Nothing here has been run on Windows, which is the shipping target. No
external engine — Vina, GROMACS, GATK, STAR, samtools, Nextflow, BLAST+ — is
installed in the environment where it was built, so those paths are tested
against recorded responses or not at all. No network connector has made a
live call. Molecular dynamics is readiness-checked, not run. The full list is
in `KNOWN_LIMITATIONS.md`, and the evidence behind every claim that is made is
in `SCIENTIFIC_VALIDATION.md`.

---


## BIOINTELLIGENCE 1.29.0 — Staged-precision docking, and an audit

### The SP-versus-XP question, answered honestly

SP and XP are the two precision modes of **Glide**, commercial software from
Schrödinger. Glide cannot be bundled here, reimplemented from its papers, or
shipped inside this application, so "adding SP and XP docking" is not
something this project can do.

What the published comparison actually says:

- The modes are a funnel, not alternatives. HTVS docks at roughly 2 seconds a
  compound, SP at roughly 10, XP at roughly 2 minutes, with XP using
  anchor-and-grow sampling and a different scoring function.
- XP reports roughly an order of magnitude better enrichment than SP
  (Friesner et al. 2006, doi:10.1021/jm051256o) — a comparison internal to
  Glide.
- On pose accuracy the gap is small. Schrödinger's own 2024 benchmark over 765
  self-docking cases: SP 82.3% within 2 Å at 27 s per ligand; XP 84.1% at
  158 s.

So XP is not simply better. It buys enrichment at several times the cost and
buys very little pose accuracy. The part that transfers to any docking engine
is the practice: screen cheaply, refine the survivors.

### Added — staged-precision docking (`core_dock_staged.py`)

- A **Staged precision** tab on the Molecular Docking page, next to Dock.
  Paste a ligand set as `name = SMILES` lines, set the fraction to carry
  forward, and run.
- The screen uses few conformers, few restarts and a coarse grid; the
  refinement uses many of each and a fine grid, and the kept poses are
  rescored exactly so the reported numbers carry no grid error. Both stages
  use the same scoring function: the second searches harder, it does not score
  differently. The report says so, because that is the part of the Glide
  SP-to-XP step this cannot reproduce.
- Measured on the example pocket with six ligands: refining one ligand cost
  6.3 times screening one, which is close to the ratio Glide's own figures
  give between SP and XP.

### What the report measures, and why

A funnel's dangerous failure is silent. The cheap stage throws away the best
ligand, the expensive stage scores what is left very carefully, and the output
looks exactly as it would have if nothing had been lost. So every run reports:

- how far the refinement moved the order of the ligands the screen let
  through (Spearman's rho), with a note that this says nothing about the
  ligands the screen rejected, because those were never refined;
- what the funnel cost and saved, in seconds per ligand at each stage;
- and, when **"Also dock every ligand at the refinement settings"** is ticked,
  how many of the best ligands the screen discarded — named. That option
  undoes the saving the funnel exists to make, and it is the only way to find
  out what the cheap stage costs on a particular target. Worth doing once when
  setting up a screen.

Without that check the report says the loss is unknown, and that it is not
zero merely because none are listed.

- Ligands that fail are reported with the reason, not dropped from the table.
- Every run is recorded in the project history with its stage settings.
- Results export as CSV.

### Added — architecture and functionality audit

`docs/ARCHITECTURE_AND_FUNCTIONALITY_AUDIT.md`, written against the master
prompt's section 21. It records what exists (32 pages, 117 core modules, 135
test files), what is verified and how, and — at more length — what is not:

- nothing has been run on Windows, which is the shipping target;
- every external program is absent from the development environment, so those
  code paths are tested against recorded responses or not at all;
- every network API is blocked, so no connector has made a live call;
- ensemble docking has never run with real Vina output;
- molecular dynamics is readiness-checked, not run.

It also records that the folder layout in the master prompt
(`services/`, `workers/`, `models/` and the rest) does not exist, explains
that the separation those folders describe already holds in the flat `core_*`
and `mod_*` split, and argues for moving modules incrementally rather than in
one mechanical commit. The genuinely missing pieces — one analysis manifest,
a workflow engine, cancellation, an external-tool registry — are in the plan
rather than in the folder names.

A defect found during the audit: the environment report calls Open Babel
missing when only its command-line tool is absent, while the Python binding it
actually uses is installed.

### Scientific limitations

- A funnel can only refine what the screen let through.
- The stage settings are defaults chosen for a ten-to-one cost ratio, not
  optima measured on any target.
- Both stages share one scoring function, so a ligand that function scores
  badly is not rescued by searching harder.
- It remains docking: a score is not a binding affinity, and nothing here says
  whether binding inhibits, activates or does nothing.

---

## BIOINTELLIGENCE 1.28.0 — An interface you can edit

The appearance of the application lived in Python: stylesheets as strings in
`widgets.py`, every page built in code. Changing a colour meant editing source
and rebuilding. This release moves both into files that can be edited
directly, so the look of the program is yours to change without going through
the source.

Nothing here can stop the application starting. A stylesheet that will not
parse, or a page file that is not valid XML, leaves the shipped version on
screen and the Build Status page says what happened.

### Added — editable theme files

- The four stylesheets ship as `biointel/theme/dark.qss`, `light.qss`,
  `command_center.qss` and `ui_polish.qss`. They are ordinary Qt Style Sheets,
  which any text editor and Qt Designer's stylesheet editor will open. Edit
  one, restart, and it is applied.
- The copies in `widgets.py` remain as the fallback, so a deleted or unreadable
  file changes how the program looks and never whether it runs.
- `BIOINTELLIGENCE_THEME_DIR` points the application at a theme folder outside
  the installation, so an edited theme survives an update.
- `python tools/export_theme.py` writes the shipped stylesheets back out,
  which is how to start again after an edit that did not work out.

### Added — a Qt Designer file for every page

- `biointel/ui/` holds one `.ui` file per navigation page, generated from the
  real built pages rather than kept by hand, so what is in the file is what is
  on screen. All 32 pages are there.
- Open one in Qt Designer, change it, save it, restart. What travels back:
  wording, tab titles, tooltips, fonts, per-widget stylesheets, minimum and
  maximum sizes, whether a control is shown or enabled, and layout spacing and
  margins — including the nested layouts that most rows are built from.
- What does not travel back is structure: adding, deleting or moving controls,
  and signal connections. The Python code owns the controls and what they do,
  so a control deleted in the designer would still exist in the running page
  and a new one dragged in would have nothing wired to it. This is stated in a
  comment at the top of every exported file.
- `python tools/export_ui.py` writes the pages out again, for one page or all
  of them, and `BIOINTELLIGENCE_UI_DIR` points at a folder outside the
  installation. Deleting a file goes back to the shipped layout for that page.

### How an edit finds its widget, and why that took care

- Widgets are keyed by **where they sit**:
  `ProteinPanel.ScrollSplitter1.QScrollArea1.ScrollTabWidget1...primary1`. The
  first attempt numbered widgets sequentially across the page, and that was
  unsafe: a widget appearing anywhere — a plot building its own children the
  first time it draws — shifted every number after it, and an edit meant for
  one label landed silently on another. A path keeps each branch independent,
  and a key that no longer matches is reported rather than quietly applied to
  the wrong control.
- Object names are deliberately not used as keys. `primary`, `hint` and `h1`
  are style classes worn by many widgets at once, which is ordinary Qt
  practice; keying on one of those would let a change to one button land on
  another. Nothing on the page is renamed, so the stylesheets still select
  what they always did.
- Qt's own internals are left out — scroll bars, table headers, tab bars,
  combo-box popups, matplotlib canvases and web views. They are not controls
  anyone would edit, and because a table's header only exists once the table
  has been shown, including them made every exported file list names that were
  not there when it was read back.
- A name in a file that matches nothing is listed on the Build Status page,
  not passed over. An edit that did nothing should say so rather than look
  like the application ignored it.

### Added — reporting

- The Build Status page ends with a line saying which stylesheets were read
  from file, how many page files were found and applied, how many properties
  they changed, and anything that matched nothing.
- `python tools/doctor.py` reports the same folders.
- `docs/EDITING_THE_INTERFACE.md` is the guide: what each file does, the
  object names worth knowing, and what can and cannot be changed this way.

### Added — the original SynthID Bio script as a cross-check

1.27.1's watermark reader is a reimplementation, checked against the three
values Google DeepMind publishes. It can now also be checked against the
original end to end: point `cross_check_with_official_script` at a checkout of
the SynthID Bio repository and it runs `compute_g_values.py` on your own
sequences and compares the means. That script needs its own environment —
PyTorch, JAX and the bundled synthid-text package — and when it is not there
the report says so. None of it is needed to read a watermark here.

### Changed

- The version is read from `biointel/version.py` in one place.

### Scientific limitations

Unchanged by this release: it changes how the application looks, not what it
computes. The limits stated in `CHANGELOG_1.27.0.md` and
`CHANGELOG_1.27.1.md` still hold.

---

## BIOINTELLIGENCE 1.27.1 — Design provenance, and the edition installers

A point release on top of 1.27.0. It adds one capability, and it puts the
three edition installers into the source tree where they can actually be
built from it.

### Added — SynthID Bio watermark detection (`core_sequence_watermark.py`)

Google DeepMind's SynthID Bio marks AI-designed protein sequences while the
model is decoding them. The mark is read back by recomputing the hash bits —
the g-values — over the finished sequence and asking whether they come out at
chance. This release reads that mark.

- A **Design provenance** tab on the Protein Analysis page: paste sequences or
  open a FASTA, give the watermark keys and the n-gram length, and every
  sequence is scored. Results export as CSV.
- The hash, the g-values and the mean score are reimplemented in NumPy from
  the Apache-2.0 sources, so the application does not have to carry PyTorch
  and JAX to read a hash. The reimplementation reproduces the three mean
  g-values published in that repository's own test — 0.7286, 0.7714 and
  0.5512 — exactly, and the test suite checks it against those numbers rather
  than against ours. A hash one detail different returns a plausible number
  for every input and never says it is wrong, so this was the condition for
  shipping it at all.
- Each sequence gets a z-score and a one-sided p-value against the null that
  every g-value is a fair coin, and a whole file gets Benjamini-Hochberg
  correction across its sequences.
- Repeated n-gram contexts are counted and reported. The generator does not
  re-mark a context it has already used, so n-grams sharing a context are not
  independent evidence; where they are more than a fifth of the n-grams the
  verdict says the p-value overstates the case. The multichain sequence in the
  reference data is one chain written twice, and is reported accordingly.
- A result is called evidence only when the mean also sits at least 0.02 above
  chance. With tens of thousands of g-values a long unwatermarked sequence can
  land at 0.503 and clear p < 0.05 on length alone; the shift a real watermark
  leaves is an order of magnitude larger.

### What it does not do

- It answers "does this sequence carry **this** watermark, with **these**
  keys". Scored with the wrong keys or the wrong n-gram length, a watermarked
  sequence looks exactly like an unwatermarked one.
- A score at chance is an absence of evidence, not evidence of absence. It
  does not show a sequence is natural, or that no model designed it.
- It does not generate watermarks. That needs a watermarked ProteinMPNN;
  watermarking structures needs the fine-tuned AlphaFold 3 whose weights come
  under their own Terms of Use. Neither ships here.
- It identifies no model, and it is not a biosecurity screen.

### Added — the edition installers, in the source tree

`installer/BIOINTELLIGENCE.nsi` and `build_editions.bat` now ship with the
source. The three editions — Essential, Research, Complete — are one
application: the edition is a build flag that decides which data profile the
installer offers to download afterwards, so there is one source tree and three
installers, not three builds of the program. `build_editions.bat` stages the
source and runs `makensis` three times.

### Added — licence notices

`THIRD_PARTY_NOTICES.md` records the third-party work this project carries or
reimplements, and under what terms.

### Fixed

- `;` comment lines in a FASTA are no longer read as sequence. They would have
  inserted residues the generator never wrote and shifted every n-gram after
  them.

---

## BIOINTELLIGENCE 1.27.0 — Advanced Molecular Interaction & Ensemble Intelligence

The two items this release was asked for: interaction labels that rest on
chemistry rather than distance, and an ensemble report that says what survives
across receptor conformations. No new module pages were added. The work went
into the Molecular Docking page the application already had, so docking,
structure and the ensemble path now feed one analysis.

### Added — advanced interaction chemistry (`core_interaction_chemistry.py`)

- Donor and acceptor perception instead of "it is a nitrogen or an oxygen":
  ligand features come from RDKit's chemical-feature definitions, protein
  groups from standard-residue templates that know proline has no amide
  proton and that a carboxylate oxygen cannot donate.
- Polar hydrogens are placed by Open Babel at a stated pH, so hydrogen bonds
  are tested with the real `D-H...A` angle and `H...A` distance. Where no
  hydrogens can be produced, the report says the test fell back to heavy-atom
  geometry rather than presenting the weaker test as the stronger one.
- Charges are set from model-compound pKa values at a pH the user chooses.
  A side chain whose pKa is within one unit of that pH is reported as a
  mixture, not as a state. Histidine's tautomer is reported as unresolved,
  because the coordinates do not contain it.
- Donor, acceptor and charge assignments are made consistent with each other:
  a protonated amidinium nitrogen is a donor and is no longer also offered as
  an acceptor, which previously let one atom appear as a cation in a salt
  bridge and an acceptor in a hydrogen bond in the same report.
- Aromatic ring geometry: ring planes are fitted by SVD and pi-stacking is
  classified parallel or T-shaped from the interplanar angle, with the
  centroid offset tested so two rings that are near but not facing are not
  counted.
- Salt bridges are measured between charged-group centroids with the charge
  taken from the pH, not between any nitrogen and any oxygen.
- Also detected, each with its own geometric criterion: cation-pi, halogen
  bonds (both angles tested), metal coordination, hydrophobic contacts and
  water bridges.
- Redundant contacts are refined away: a stacked ring also satisfies the
  hydrophobic criterion a dozen times over, and counting those swamped every
  figure built on the counts.
- Every criterion in the report carries the published work it comes from:
  McDonald & Thornton 1994 (hydrogen bonds), Barlow & Thornton 1983 and
  Salentin et al. 2015 (salt bridges, stacking, hydrophobic, metal, water),
  Gallivan & Dougherty 1999 (cation-pi), Auffinger et al. 2004 (halogen
  bonds), Grimsley, Scholtz & Pace 2009 (pKa values).
- Independent cross-checks against PLIP and ProLIF when they are installed,
  run in a separate process. Results are compared at residue level and the
  comparison names what each tool found that the other did not, without
  calling either side correct. When a profiler is not installed the report
  says so rather than reporting nothing found.

### Added — ensemble docking intelligence (`core_ensemble_intelligence.py`)

- Pose clustering across conformations by average-linkage hierarchical
  clustering on RMSD. Average linkage rather than single linkage, which
  chains: a string of poses each just under the cutoff from the next would
  otherwise merge into one "binding mode" spanning far more than the cutoff.
- Symmetry-corrected RMSD through RDKit, so a ring rotated onto itself is the
  same pose. Without it a phenyl flip reads as 1.8 A and splits a cluster.
- Binding-pose consistency: how many receptor conformations reproduce each
  mode, and whether the best-scoring mode is also the most reproduced. When
  those two disagree the report says so instead of choosing.
- Per-residue interaction occupancy across poses and across conformations,
  broken down by interaction type, with the residues contacted in every
  conformation listed separately.
- Score distributions per conformation: best, median, mean, interquartile
  range, spread across conformations. No Boltzmann weighting. Docking scores
  are not free energies and weighting them would produce arithmetic that
  reads as thermodynamics.
- Conformational preference reported only to a stated resolution: two
  conformations whose best scores differ by less than 1 kcal/mol are reported
  as not distinguished rather than as first and second.
- Poses are put into one coordinate frame before clustering. The same ligand
  position in two receptor files that were never superposed is two different
  places, and clustering them would report binding modes that are an artefact
  of the file frames.

### Changed

- `core_ensemble_docking.interaction_fingerprint` now types its labels with
  the chemistry above. Rows that pass are marked confirmed and carry the
  distance and angle that passed; rows that only pass the distance test stay
  marked as candidates. The Ensemble analysis table shows "Confirmed" or
  "Candidate" accordingly. On the fixture used in the tests the distance pass
  proposes two hydrophobic contacts where the chemistry confirms one.
- PDBQT poses are converted with their AutoDock atom types read properly. An
  `OA` is an oxygen; read as a plain PDB it was an unknown element and every
  oxygen acceptor in the ligand went missing.
- The Ensemble analysis report now carries an `ensemble_intelligence` section
  with the clustering, consistency, occupancy and score work above.
- The Conformation ensemble tab takes an optional ligand SMILES and a pH. A
  PDBQT does not carry bond orders, and without them aromatic rings and
  ionisable groups are inferred from atom distances and can be wrong.
- The result renderer accepts a list of sources, so modules resting on
  several published criteria can cite each one.

### Added — user interface

- A new "Interaction chemistry" tab on the Molecular Docking page, next to
  Dock. It profiles either the pose selected on the Dock tab or a pose file
  on disk, shows each interaction with the geometry that earned it, runs the
  independent cross-check, and saves the receptor and pose as one complex.

### Fixed

- The application did not start: `QDesktopServices` was imported from
  `PySide6.QtWidgets` as well as from `PySide6.QtGui` in `mod_docking.py`,
  which raised `ImportError` before any window was built.
- RDKit is now imported before Open Babel wherever both are used. In the
  other order the process dies with a segmentation fault, which cannot be
  caught and would have taken the application down with no message.
- PLIP and ProLIF run out of process. Loading PLIP after certain other
  libraries aborts the interpreter rather than raising.
- A PDB block passed as text is no longer handed to the filesystem as a
  filename, which raised `OSError: File name too long`.
- The interaction CSV writes the union of the columns present rather than the
  first row's, so rows carrying confirmed geometry no longer break the writer.
- Build files restored to the tree: `tools/doctor.py`, the PyInstaller spec
  and the three build batch files, which were missing from the 1.26.0 source.

### Scientific limitations

- An interaction list describes one geometry. It is not a measurement of
  affinity, and it does not say whether binding inhibits, activates or does
  nothing: that is not in a geometry or in a score, and is not derivable from
  them.
- pKa values are model-compound values, not computed for the structure in
  hand, so a buried or electrostatically coupled residue may be in the other
  state.
- Side-chain and ligand torsions are taken as given, so no interaction that
  would need a small rearrangement appears.
- Occupancy is a property of the pose set, not of the protein. Docking more
  poses into one conformation gives that conformation's residues more
  occupancy. It is not a binding probability and not a fraction of time in
  solution.
- Reproduction of a mode across conformations means the search found the same
  geometry again, not that the mode is correct. A systematic bias in the
  scoring function reproduces just as reliably as a real preference, and
  conformations from one prediction or one trajectory are not independent.
- Where this module and PLIP or ProLIF disagree, that is a question rather
  than a verdict: the implementations protonate differently and draw their
  cutoffs in slightly different places.

---

## BIOINTELLIGENCE 1.26.0 — Ensemble Structure & Functional Analysis

### Added
- Aligned multi-conformation protein overlay PDB generation using Kabsch superposition of common C-alpha atoms.
- 3D ensemble viewer HTML built on the same 3Dmol.js renderer used by the Structure viewer.
- Vina multi-pose splitting and ligand pose comparison after transforming poses into a common receptor frame.
- Residue-level distance interaction fingerprints with hydrogen-bond, salt-bridge, aromatic-contact and hydrophobic-contact geometry candidates.
- Residue-by-conformation interaction fingerprint CSV and HTML heatmap.
- Active-site and allosteric-site contact classification from user-supplied residue annotations.
- Binding-to-function report with multiple alternative functional hypotheses and explicit evidence requirements.
- Optional MDTraj analysis of imported MD trajectories: RMSD, RMSF and radius of gyration.
- OpenMM availability check; no simulation is claimed when OpenMM is absent.

### Scientific limitations
- Vina scores are ranking scores, not measured binding free energies.
- Geometry-based interaction labels are candidates, not chemically validated interaction assignments.
- Active/allosteric labels depend on user-provided residue annotations.
- Docking cannot establish inhibition, activation, stabilization, destabilization or absence of effect.
- MDTraj analysis evaluates supplied trajectories; it does not create them.
- 3D overlay requires PDB/ENT receptors with at least three common C-alpha atoms. PDBQT-only receptor ensembles remain dockable but cannot be structurally superposed by this overlay path.

---

## BIOINTELLIGENCE 1.25.0 — Conformation Ensemble Docking

- Added a Conformation ensemble tab to Molecular Docking.
- Supports batch receptor structures in PDB/ENT/PDBQT formats and a shared prepared ligand PDBQT.
- Runs independent AutoDock Vina jobs per receptor conformation.
- Produces per-model pose files, logs, ranked CSV summary and failure reporting.
- Adds user-supplied site-context metadata and explicit functional interpretation limitations.
- Preserves existing Structure/AlphaFold and Molecular Docking workflows.

---

## BIOINTELLIGENCE 1.24.0 — UI layout and readability pass

### What changed
- Added a shared responsive UI polish layer for all working modules.
- Wrapped complete module pages in a scrollable viewport so long forms and panels are not vertically compressed into the available window height.
- Enabled tab-bar scroll controls and disabled tab expansion so long tab names remain accessible on narrower screens.
- Enabled wrapping for long explanatory labels and normalized overly tight layout spacing and margins.
- Improved control minimum heights, group-box padding, table readability, header spacing and splitter handles.
- Preserved existing module logic, analysis workflows, controls, navigation and data processing code.

### Notes
- This is a layout/readability pass, not a redesign of individual scientific workflows.
- Horizontal scrolling remains available when a module contains controls that cannot safely shrink without changing their meaning.
- GUI runtime verification requires the project's PySide6 environment. Compilation and source-level checks are run for this release.

---

## BIOINTELLIGENCE 1.23.0 — Analysis Execution Integration

### RNA-seq
- Added import of nf-core/featureCounts-style raw integer gene-count matrices into the existing differential-expression workspace.
- Rejects non-integer normalized abundance tables rather than silently treating TPM/FPKM as raw counts.
- Existing Nextflow/nf-core execution is retained. Users must assign sample groups and choose the appropriate DE engine/design after importing counts.

### Single-cell
- Added optional backed H5AD workflow with streaming per-gene variance calculation and HVG selection.
- Loads only the selected HVG matrix for normalization, scaling, PCA, UMAP and Leiden clustering.
- Optional cluster annotation CSV maps cluster IDs to user-supplied cell-type labels. No automatic biological cell identity claims are made.

### Imaging
- Added TIFF/OME channel inventory using axes and OME channel names when supplied by the image metadata.
- Added per-image instance-count and object-area summaries from Cellpose/StarDist-style integer label masks.
- Channel identities are not inferred from display colour; pixel area is not converted to physical units without calibration.

### Requirements and limitations
- Nextflow, container runtime, nf-core/rnaseq and references remain external prerequisites.
- Backed single-cell embedding requires compatible `anndata`, `scanpy`, `scipy`, `leidenalg` and UMAP dependencies. The selected HVG matrix is materialized in memory, so choose HVG count and machine resources appropriately.
- Cellpose/StarDist segmentation remains dependent on their separately installed models and runtimes. The new quantifier summarizes existing label masks; it does not establish segmentation accuracy.

---

## BIOINTELLIGENCE 1.22.0 — Dataset-to-Analysis Workflow

### Added
- Automatic FASTQ folder discovery and paired-end/single-end nf-core/rnaseq sample-sheet construction using common Illumina filename conventions.
- Sample-sheet export with validation of sample IDs, FASTQ paths and strandedness options.
- Backed/chunked H5AD per-cell QC to avoid loading the complete expression matrix into RAM. QC exports preserve cell-level `obs` annotations.
- Batch microscopy image inventory with dimensions, TIFF axes/OME metadata, file size, modification time, SHA256 and optional user-supplied sample/slide metadata.
- Transcriptomics and Imaging UI actions for these workflows.

### Scientific and operational limits
- FASTQ discovery is filename-based. Review the generated sheet, sample names, read pairing and strandedness before running a pipeline. Multi-lane merging and automatic library-strandedness inference are not performed.
- Backed H5AD QC performs chunked descriptive QC only. It does not run full-scale normalization, HVG selection, dimensionality reduction, clustering, integration, annotation or differential expression. Large sparse matrices are not densified as a whole.
- Batch image inventory creates a provenance/metadata manifest. It does not automatically segment or quantify all images; pixel analysis remains a separate reviewed step.
- GUI launch and external Nextflow execution depend on the user's local Python/Qt and pipeline environment.

---

## BIOINTELLIGENCE 1.21.0 — Automatic Module Ingestion

- Added format detection and conservative validation for FASTQ, H5AD, microscopy TIFF/OME-TIFF, tabular count/quantification files, mzML/mzXML, MGF/MS2 and pepXML.
- Added a central ingestion router that passes validated imported files to Transcriptomics, Imaging or Proteomics loaders where the existing module supports direct loading.
- H5AD loads into the existing exploratory single-cell workspace when `anndata` is installed and the matrix is within a guarded in-memory limit. Otherwise the file remains imported and the UI explains the missing dependency/scale limitation.
- FASTQ files are routed to the RNA-seq pipeline workspace; running a complete pipeline still requires a sample sheet, reference genome and configured Nextflow/nf-core environment.
- Dataset import now offers format validation and automatic module handoff after download.
- Validation is not a substitute for biological QC. Count matrices must be confirmed as raw counts, group design must be reviewed, and image calibration/segmentation settings remain user-controlled.

---

## BIOINTELLIGENCE 1.20.0 — Dataset Intelligence & Evidence Integration

### Added
- Dataset File Browser for concrete repository file manifests.
- NCBI GEO supplementary/series-matrix directory discovery.
- SRA/ENA FASTQ file discovery through ENA filereport metadata.
- BioStudies file-link extraction when direct URLs are supplied by study metadata.
- Safe, streamed file import with repository-host allowlisting, redirect validation, size limits, partial-file cleanup and SHA-256 calculation; advertised MD5/SHA-256 is checked when available.
- Dataset metadata comparison across source, modality and organism, including no-hit and unavailable-source reporting.
- Provenance-first evidence synthesis with structured-claim conflict screening where the source metadata actually contains claims.
- Research Hub controls to browse files, import a selected file, compare results and synthesize evidence.

### Scientific guardrails
- Metadata records are not biological findings or raw data.
- Missing repository hits are not evidence of biological absence.
- Metadata-level comparison is not statistical meta-analysis.
- Confidence remains unscored unless structured claims support transparent heuristic review; heuristic weights are not probabilities.
- CELLxGENE collection records and IDR image records currently link to their source pages rather than inventing direct H5AD/OME-TIFF download URLs.

### Validation
- Python compilation passed.
- Targeted backend and existing integration tests: 87 passed.
- GUI runtime and live repository API reachability were not tested in this environment.

---

## BIOINTELLIGENCE 1.19.0 — Cross-dataset integration

### Added
- Cross-dataset Explorer tab in Research Intelligence Hub.
- Parallel metadata discovery across GEO, SRA, BioStudies/BioImage Archive, CELLxGENE and IDR.
- Reuses existing Ensembl, UniProt, Reactome, STRING, Open Targets, ChEMBL, NCBI Gene and Europe PMC connectors.
- Source-aware results table with accession, evidence type, metadata details, external record opening and suggested in-app module routing.
- Per-source status, portal-only repository entry points, one-day SQLite cache and offline cache retrieval.
- Tests and connector documentation.

### Scientific limitations
- Metadata discovery is distinct from raw data download.
- Allen Cell, RxRx, JUMP, HPA, HuBMAP, PRIDE and MetaboLights are surfaced as portal entry points in this iteration, not represented as fully integrated live search APIs.
- IDR live search currently targets gene-annotated images.
- CELLxGENE searches public collection metadata; it does not download H5AD datasets.

---
