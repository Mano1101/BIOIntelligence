# BIOINTELLIGENCE v1.0.0

## The Research Command Center interface, three ported capabilities, and EXPERIMENT AI

This release puts the v0.48.3 interface design in charge of the application and
adds the one genuinely new feature in this round: EXPERIMENT AI. Tests were
written before each piece of code, which is how the faults below were found.

### The interface is now the design
The uploaded v0.48.3 file was a static mockup: a complete visual design with
nothing behind it. It is now the application's chrome, unchanged in look and
fully wired.

- **Overview** — the greeting, the counters and the five category cards are built
  from a catalogue rather than a fixed list, so a module added to the
  application appears here without this page being edited. Every tile opens the
  real panel. The counters are the module count and two figures read out of the
  open project; none of them is decorative.
- **Group pages** — a category card shows three tiles, so each group has a page
  listing all of its modules with a one-line summary.
- **Module pages** — every working panel now sits in the same light field with a
  breadcrumb and a way back to its group. The controls were restyled to the
  design's palette; before this they read as a second application underneath the
  header.
- Light is now the default theme, because the design is a light field under a
  dark header and sidebar. The dark theme remains on the View menu.
- The menu bar and status bar are hidden: the header carries their actions and
  the sidebar carries the status line. Their keyboard shortcuts still work.

### Ported from the 0.3.x tree
Of the 40 modules in that tree, 37 were already covered here at equal or greater
depth. These three were not:

- **RNA secondary structure** (Sequence Analysis → RNA structure) — minimum free
  energy, partition-function ensemble, centroid structure and base-pair
  probabilities through ViennaRNA, with a 2,000 nt cap because partition-function
  memory grows steeply. Runs entirely locally.
- **InterProScan signature scanning** (Protein Analysis → Signature scan) — for a
  protein with no accession yet. Opt-in: nothing is sent until you confirm, and
  the result says that the sequence and your email went to EMBL-EBI.
- **Protein-side burial at ligand interfaces** (Structure Lab → Ligand contacts) —
  how much surface each contacting residue loses when the ligand is present,
  from two Shrake-Rupley runs.

### Added — EXPERIMENT AI
A workspace that turns a partial idea and the reagents on the bench into a
comparison of established methods. What it does:

- A library of **12 methods**, each tied to its primary publication. **Every
  citation was checked against the publication record** before it was written
  down — Chomczynski & Sacchi 1987, Birnboim & Doly 1979, Bradford 1976,
  Smith 1985, Laemmli 1970, Towbin 1979, Saiki 1988, Gibson 2009,
  Livak & Schmittgen 2001, Sanger 1977, Bangham 1965, Engvall & Perlmann 1971.
- Ranking with **every contribution to every score shown** — reagents on hand,
  equipment, purity, time, cost — and the five selections the specification asks
  for, including the methods that are *not* recommended and why.
- Missing reagents named **with their role**, and substitutions offered **only
  where one is recorded with its evidence and the change it causes**. Chemical
  similarity alone never produces a suggestion.
- A protocol assembled from the chosen method, exportable as markdown or JSON,
  with **every step labelled published or general-practice** so it is visible
  which conditions came from the cited paper.
- A safety review that **refuses rather than warns** on a known-dangerous
  combination. Guanidinium salts with hypochlorite release hydrogen cyanide; no
  protocol is built while both are listed.

What it deliberately does not do, stated in the workspace itself:

- **It does not understand language.** Objectives are matched against a fixed
  vocabulary. Anything outside it returns nothing rather than a guess.
- **It does not search the literature.** The Literature module does live PubMed;
  these references are the curated ones.
- **It does not invent conditions.** Volumes, speeds and times are absent because
  they belong to the cited paper and to your apparatus.
- **Scores are not probabilities.** They weigh convenience, not outcome.
- **It has run no experiments.** Nothing here was tested at a bench by this
  software.

12 methods is small against the 17 categories the specification lists. That is
the honest cost of the approach: adding a method means reading and citing a
paper, not generating one.

### Fixed
- **`interface_buried_surface_area` returned 0.00 Å² for every input** — it
  measured each chain's SASA in isolation for both the bound and free state, so
  every difference was zero, for chains in contact as much as for chains 200 Å
  apart. Now computed with both chains present and split per chain. Verified
  against geometry.
- **InterProScan refused every FASTA input** — whitespace was collapsed before
  the header was split off, merging the `>` line into the sequence. The header
  is now removed first.
- **`-` was read as a GO term** — InterProScan writes `-` for an empty TSV field;
  only `.` was filtered.
- **"Single-cell & spatial" rendered as "Single-cell _spatial"** — a lone `&` in
  a Qt label is a mnemonic marker. Fixed in 14 labels across the application and
  guarded by a test.
- **The alternative method could be for another purpose** — "extract RNA for
  RT-qPCR" matches both vocabularies, and the next-best method overall was being
  offered as an alternative to one it does not replace. An alternative now has
  to share a purpose with the best match.

### Tests — 472 → 627
- `test_rna_folding.py` (25) — thermodynamic invariants rather than recorded
  outputs: the ensemble free energy can never sit above the minimum, heating
  destabilises, G-C beats A-U, a hairpin loop is never shorter than three
  nucleotides, and every pair is complementary.
- `test_interpro.py` (32) — input handling, TSV parsing against a real-format
  fixture, and the polling loop against a stubbed service. No network calls.
- `test_ligand_sasa_loss.py` (11) — a metal ion placed at a chosen distance on
  the outward normal of 1UBQ: far away buries nothing, closer buries more, no
  residue loses more than it had, and burial happens only near the ligand.
- `test_experiment_ai.py` (46) — mostly the guarantees rather than the features:
  every citation complete and non-placeholder, every condition labelled by
  source, scores explained by their parts and never called a probability,
  substitutions evidenced, and the cyanide combination blocked rather than
  warned about.
- `test_overview_catalogue.py` (38) — every catalogue module opens a real page,
  every page is reachable, no tile shares a photograph with its neighbour, and
  no label carries a stray ampersand.
- A GUI pass of 142 checks builds all 28 pages, opens every group and every
  module tile, and drives EXPERIMENT AI through a match, a protocol and a
  refusal.

### Packaging — and a fault only a real build could find
The application was frozen with PyInstaller and started from the frozen build,
not just from source. That is how this came out:

- **The packaged application crashed on startup**, before its window appeared,
  with `FileNotFoundError` on Biopython's substitution-matrix data. Those files
  are read by path when `PairwiseAligner` is first constructed, so no
  import-based test can see the problem — and the suite passes from source
  because the files are on disk there. The spec now collects them with
  `collect_data_files`. The 0.3.x tree had hit this same fault and fixed it; the
  merge lost the fix, and only building caught that.
- `biointel/__main__.py` was missing, so `run_from_source.bat`, which calls
  `python -m biointel`, could not have worked.

After both fixes the frozen build starts and stays up. `test_packaging.py` now
guards the spec: the matrix data has to be collected, pysam and pydeseq2 have to
stay excluded, the installer version has to match the application, and the build
script has to run the suite before PyInstaller rather than after.

`build_windows.bat` runs the test suite first and stops the build if anything
fails. `build_installer.bat` wraps the result with Inno Setup. The installer is
unsigned, so SmartScreen warns on first run.

### Getting the application onto a Windows laptop
Two routes, both documented in `START_HERE.txt`:

- **`MAKE_WINDOWS_APP.bat`** — one double-click. It finds Python and installs it
  through winget if absent, builds a private virtual environment so nothing else
  on the machine is touched, installs the dependencies and the optional extras,
  runs the suite, builds the application, then installs Inno Setup and builds the
  installer. Every exit path pauses so the window does not vanish, and
  everything is logged to `build_log.txt`.
- **GitHub Actions** — nothing installed locally at all. Push the folder to a
  repository, press Run workflow, and download the portable folder and the
  installer from the finished run.

The workflow that was already in the tree built without running the tests and
uploaded an installer it never started — the exact path that shipped the startup
crash above. It has been replaced: the suite runs first, and the built
executable is launched and checked to still be alive 25 seconds later before
either artifact is uploaded.

Bundle size came down from 1.1 GB to 948 MB by dropping Qt payload the
application never loads: the translations, the Quick3D and Qt3D stacks, charts,
multimedia, sensors and the rest. QtWebEngine stays, because the structure
viewer renders through it; the trimmed build was started and its web engine
confirmed to initialise.

**The Windows executable has to be built on Windows.** PyInstaller does not
cross-compile: it freezes the interpreter it runs under, so a Linux machine
produces a Linux binary. The build here verified the spec and found the fault
above; `dist\BIOINTELLIGENCE\BIOINTELLIGENCE.exe` comes from running
`build_windows.bat` on your own machine.

## Taskbar showed Python's icon instead of the application logo

The app runs under `pythonw.exe`. Windows takes a process's taskbar icon and
window grouping from its Application User Model ID, which defaults to the
host interpreter's — so the taskbar button and its window thumbnails carried
the generic Python icon no matter what `QApplication.setWindowIcon` was given.
The Start-menu and desktop shortcuts were already correct; only the running
window was wrong.

- `biointel/shell.py` now claims `APP_USER_MODEL_ID`
  (`BIOINTELLIGENCE.ResearchOS.Desktop.1`) via
  `SetCurrentProcessExplicitAppUserModelID` before the `QApplication` is
  built — after a window exists Windows ignores the call. It is cosmetic, so
  a failure is swallowed rather than allowed to stop startup, and it is a
  no-op off Windows.
- The icon is now set on the main window as well as the application: the
  taskbar reads the window's icon and only falls back to the application's.
- The installer records the same ID in `APPUSERMODELID` so the two cannot
  drift apart.
- `tests/test_app_icon.py` checks that `biointel.ico` ships, loads, and
  carries the 16/32/48/256 px images Windows asks for; that the ID is
  app-specific; that it is claimed before the `QApplication` is constructed;
  and that the installer records the same string.

## The window was unreadable on a Windows machine set to dark mode

Reported as "everything inside is dark, I cannot see what is there", with a
screen recording. Three separate faults, one root cause and two leftovers.

**The light theme followed the operating system.** `apply_theme` used
`app.style().standardPalette()`, which on Windows in dark mode returns a dark
palette. Every surface the stylesheet paints stayed light, but the widgets Qt
draws from the palette alone went dark: the menu bar rendered as a black strip
with invisible text, combo-box popups opened as black boxes, and tooltips went
dark. `_light_palette()` now spells the colours out, so the light theme is
light wherever the app runs. `QMenuBar`, `QMenu`, `QComboBox QAbstractItemView`
and `QToolTip` are also styled explicitly in both themes, so nothing is left to
the host system.

**Three panels hard-coded a dark surface behind text.** Build Status' detail
box and the `<pre>` blocks in Simulation and Experimental Design were written
when the app was dark-only; in the light theme they were black boxes holding
dark text. The detail box is now `QLabel#statusDetail`, styled per theme; the
rich-text blocks ask `code_block_style()` at display time.

`tests/test_theme_readability.py` measures WCAG contrast for every visible
label on every page, in both themes, and fails under 3:1. It also fails if
`standardPalette()` returns, if a styled rule sets a background without a text
colour, or if a panel hard-codes the dark surface again.

## The sidebar's lower block is gone

At the user's request: the utility row (Workspace, Build Status, Help), the
decorative helix, the ACTIVE PROJECT card and the status line. Nothing became
unreachable — Workspace and Build Status moved to the View menu, Help was
already in the Help menu, and the project actions were already in the Project
menu. The open project's name is shown in the window title, and status
messages go to the status bar.

## Group pages tile instead of stacking

Clicking a sidebar group listed one module per row: most of the page width sat
empty and a five-module group ran off the bottom. `GroupPage` now lays the
modules out in a three-column grid of cards, matching the Overview.
`tests/test_sidebar_and_group_pages.py` checks every group's card count,
that more than one column is used, that each card opens its module, and that
reopening a group does not duplicate cards.

## Application icon

Regenerated from the full-resolution logo: the transparent margin is trimmed
so the circle fills the square, downscaling is Lanczos, and the 16–64 px
images get a light unsharp pass so the ring and the letterform survive at
taskbar size.

## Swept for faults

Two sweeps were run over the built application: one opening every page, every
tab and every group (no exceptions, no Qt warnings), and one pressing every
button on every tab with nothing filled in (no exceptions — every panel
reports missing input rather than raising).

## The search buttons did nothing

Reported as "the search engines are not working properly". The cause was not
the search services.

`mod_literature.run_search` called `core_literature.search_pubmed`, which was
never written — a casualty of merging a panel and a core module that had been
developed against different contracts. Pressing Search raised `AttributeError`.
**Qt does not propagate an exception raised inside a slot**: it hands it to
`sys.excepthook` and carries on, and under `pythonw.exe` there is no console,
so nothing appeared anywhere. The button simply did nothing.

- `search_pubmed()` is now implemented against NCBI E-utilities — `esearch`
  for the PMIDs and total count, `efetch` for the records — parsing PubMed XML
  into exactly the fields the panel reads. It handles structured abstracts
  with their section labels, collective authors, `MedlineDate` ranges, records
  with no abstract or DOI, and preserves NCBI's relevance order (efetch
  returns records in PMID order, not the order requested). Both calls identify
  the tool as NCBI asks; an email and API key are passed through when given.
- Europe PMC "newest first" returned nothing. The sort was folded into the
  query as `... AND FIRST_PDATE_D:[* TO *] sort_date:y`; `FIRST_PDATE_D` is a
  sort field, not a searchable one, so the clause matched nothing. Europe PMC
  sorts through its own `sort` parameter, written `<field> asc|desc`, which is
  what is sent now.
- The `year` field held a full ISO date (`2021-03-15`). It holds a year; the
  full date is kept separately as `first_publication_date`.
- `install_error_reporter()` replaces `sys.excepthook` so an unexpected error
  shows a dialog naming it, with the traceback available to copy, instead of
  vanishing. No button can silently do nothing again.
- Stale `0.31.0` user-agent strings corrected to the shipped version.

`tests/test_panel_core_calls_resolve.py` resolves every `core_*.<name>` and
`services.<name>` reference in every panel — 519 of them — so a missing or
renamed function fails in the suite instead of in front of the user.
`tests/test_pubmed_search.py` (23 cases) and `tests/test_europepmc_sort.py`
(10 cases) run offline against recorded response shapes.

A sweep that presses every button with the network stubbed, and captures what
Qt swallows, found this one defect and now reports none.

## EXPERIMENT AI: synthetic chemistry

EXPERIMENT AI only answered nucleic-acid, protein and immunoassay requests; a
chemical request matched nothing. `core_chemistry.py` adds synthetic organic
chemistry in the same schema, merged into the same tables, so ranking,
missing-material detection, safety review and protocol building work on it
with no special cases.

Five method families, each with a primary reference checked against the
publisher's record before it was written down:

| Method | Primary reference |
|---|---|
| Suzuki–Miyaura cross-coupling | Miyaura, Yamada & Suzuki, *Tetrahedron Lett.* **1979**, 20, 3437–3440 |
| Sonogashira coupling | Sonogashira, Tohda & Hagihara, *Tetrahedron Lett.* **1975**, 16, 4467–4470 |
| CuAAC ("click") | Tornøe, Christensen & Meldal, *J. Org. Chem.* **2002**, 67, 3057–3064 |
| Swern oxidation | Mancuso, Huang & Swern, *J. Org. Chem.* **1978**, 43, 2480–2482 |
| Flash column chromatography | Still, Kahn & Mitra, *J. Org. Chem.* **1978**, 43, 2923–2925 |

With further reading recorded separately (Miyaura & Suzuki *Chem. Rev.* 1995;
Miyaura, Yanagi & Suzuki *Synth. Commun.* 1981; Rostovtsev, Green, Fokin &
Sharpless *Angew. Chem. Int. Ed.* 2002; Omura & Swern *Tetrahedron* 1978).

Also added: 20 material records with hazards, incompatibilities, storage and
waste routes; 12 routing categories; and three hard-blocked combinations that
are refused rather than warned about — sodium azide with dichloromethane
(diazidomethane), azide with acid (hydrazoic acid), and oxalyl chloride with
water.

Every step is tagged `published` or `general-practice` so a source's
conditions are never confused with ordinary bench practice, and substitutions
are only offered where evidence is recorded — chemical similarity alone is not
a reason to substitute, so where nothing is recorded the gap says so.

### Two bugs found while adding it

- **Material lookup was case-sensitive.** Names are normalised to lowercase
  before lookup, but the library spells reagents as a chemist writes them, so
  `EDTA`, `Taq polymerase`, `Coomassie G-250`, `Tris buffer` and
  `copper(II) sulfate pentahydrate` never matched. Their hazards, handling
  notes and waste routes never reached the safety review — the Bradford assay
  and the PCR method each reported zero hazards. Lookups now go through a
  case-folded index.
- **Suzuki and Sonogashira could not be told apart.** Sharing one
  `cross_coupling` category meant "couple an aryl bromide with a boronic acid"
  ranked the alkyne coupling first. Each now has a category of its own keyed
  on the words specific to it.

Waste routing is data-driven: a material states its own route rather than
being named in a hard-coded list.

`tests/test_chemistry_methods.py` (100 cases) requires every record to carry
every field the engine reads, every reference to carry a DOI or PMID, every
step to declare its source, and every numeric condition to name who reported
it — that last check caught an unattributed temperature while it was being
written. It also checks each request routes to the right reaction, that
biology requests are not pulled off course, and that a nonsense request
matches nothing.

## Driven with generated data: what it found

Every input in the application was filled with data of the type it asks for
and every action run. Coverage: **160 tabs, 751 inputs filled, 306 buttons
pressed**, with the network stubbed and file dialogs answered with generated
files whose type matches each dialog's own filter — FASTA, PDB, mmCIF, SDF,
VCF, mzML, MGF, pepXML, SBML, TIFF, PNG, JSON and tables in the specific
schemas the panels asked for.

Outcomes were classified, because "it refused my input" and "it crashed" are
not the same thing. `ValueError`, `RuntimeError` and `ServiceError` are the
panels' own validation. `TypeError`, `AttributeError`, `KeyError` and
`IndexError` are defects. Exceptions Qt swallows were captured too.

**Result: zero crashes.** Every panel validates its input and says what it
needs. Three real faults surfaced, all in how failures were reported:

- **`psims` was a missing dependency.** Importing mzML raised
  `PyteomicsError: Parsing PSI formats requires 'psims'` — pyteomics imports
  fine without it and only fails at parse time, so the gate that checked for
  pyteomics alone passed and the user got a raw traceback. `psims` is now
  recorded in requirements, and `optional_dependency_message()` checks every
  module a feature needs and names exactly what to install.
- **Raw exceptions reached the user as the whole explanation.** 120 sites
  reported with `str(exc)`, which is right for a deliberate `ValueError` and
  useless otherwise: a missing column showed as `'localization_probability'`
  and a missing file as the bare path. `explain_error()` turns any exception
  into a sentence; messages written for the user still pass through unchanged.
- **`validate_nfcore_samplesheet` raised `FileNotFoundError(path)`**, so the
  message was the path and nothing else. It carries a message now.

Also: the VCF filter boxes accepted any text and failed later with "must be
numeric". They take a `QDoubleValidator`, so non-numeric input cannot be typed
— while still allowing empty, which means "no filter".

`tests/test_error_reporting.py` (40 cases) covers the explainer, the
dependency checker, and fails if any panel goes back to showing a raw
exception.

## Workflows checked against known answers

Driving the panels proves nothing crashes; it does not prove the arithmetic is
right. `tests/test_workflows_end_to_end.py` runs the main workflows with data
whose answer is known in advance:

- ΔΔCt: control ΔCt 4, treated ΔCt 2 → ΔΔCt −2, fold change 4.000
- Michaelis–Menten: Vmax 42.0 and Km 0.35 recovered from data generated with
  them, r² = 1.0
- Molecular weights against published values: aspirin 180.16, caffeine 194.19,
  ibuprofen 206.28
- A BamHI site planted at a known offset is found there, and none is invented
  in a sequence that has none
- An ORF planted in a construct is found and begins at a methionine
- A missing reference gene or control group is refused rather than guessed

## EXPERIMENT AI: putting a probe on a nanoparticle

Asked "I have a nanoparticle and want to attach an aptamer", EXPERIMENT AI
matched only `drug_delivery` and offered **liposome preparation** — how to
make a liposome, not how to attach anything to one. Its missing-information
list asked for reagents and equipment, not for the two facts that decide the
chemistry.

`core_bioconjugation.py` is keyed on **(surface group, probe modification)**
rather than on what the particle is made of, because the chemistry does not
depend on the material: a carboxyl behaves the same on carbon, gold, silica,
PLGA or a liposome. That makes it answer for any particle whose surface
chemistry is known, including materials nobody has written an entry for.

`plan_conjugation()` returns direct routes, bridging routes, and what to
change instead. Thirteen routes are recorded. Those with no protocol in the
library are listed and **marked as such** rather than hidden or invented.

Two methods with verified references:

| Method | Reference |
|---|---|
| EDC/sulfo-NHS amide coupling (carboxyl + amine) | Staros, Wright & Swingle, *Anal. Biochem.* **1986**, 156, 220–222 |
| Homobifunctional NHS-ester crosslinking (amine + amine) | Staros, *Biochemistry* **1982**, 21, 3950–3955 |

The case the planner exists for: **an amine surface and an amine-modified
probe cannot be coupled directly** — both are nucleophiles, neither is
electrophilic. Ranking a method for that pair would be worse than saying
nothing, so the planner says why and offers a crosslinker, or suggests
changing one side. The same holds for thiol + thiol (gives a reducible
disulfide) and biotin + biotin.

Every conjugation method requires a **reagent-omitted control**, because
oligonucleotides adsorb to most nanoparticle surfaces with no chemistry at
all: a loading number without that control does not show covalent attachment.
The planner states plainly that it chooses a chemistry and does not predict
whether the conjugate will bind — folding, spacer length, packing density and
colloidal stability decide that, and none follow from the coupling chemistry.

A regression caught by the suite: the new methods first claimed the broad
`bioconjugation` category and outranked CuAAC on a click request. They claim
`nanoparticle_conjugation` now.

`tests/test_bioconjugation.py` (56 cases) checks that non-reacting pairs are
never offered as direct couplings, that each is explained and given an
alternative, that the user's own spelling (`NH2`, `-SH`, `COOH`, `gold`,
`neutravidin`) resolves, that routes without a protocol say so, and that the
request which failed now reaches a coupling method.

## Bioconjugation, batch 1: gold and SPDP

Two more methods, each with its reference checked against the publisher's
record before it was written down:

| Method | Reference |
|---|---|
| Thiol–gold with salt ageing (bare gold + thiol probe) | Hurst, Lytton-Jean & Mirkin, *Anal. Chem.* **2006**, 78, 8313–8318 (PMID 17165821) |
| SPDP thiolation and disulphide conjugation (amine + amine) | Carlsson, Drevin & Axén, *Biochem. J.* **1978**, 173, 723–737 (PMID 708370) |

Further reading recorded separately: Mirkin, Letsinger, Mucic & Storhoff,
*Nature* **1996**, 382, 607–609, where DNA–gold conjugates were introduced.

**SPDP changes the recommendation for an amine surface with an amine probe.**
That pair previously had one route, a homobifunctional NHS-ester crosslinker,
whose two ends are identical and which therefore crosslinks particle to
particle and aptamer to aptamer as readily as particle to aptamer — the SPDP
source itself notes that intermolecular crosslinking is very difficult to
achieve with such reagents. SPDP's two ends are chemically different: its NHS
ester reacts with an amine, its 2-pyridyl disulphide with a thiol. One amine
becomes a pyridyl disulphide, the other becomes a free thiol by reduction of
its own adduct, and the two are joined by thiol–disulphide exchange. Neither
side can crosslink to itself. It is also countable: reduction releases
pyridine-2-thione, which is measured at 343 nm. The planner now offers SPDP
first and keeps the crosslinker as the shorter route, with its trade-off
stated.

The thiol–gold entry records what the source actually measured: maximum
loading at about 0.7 M NaCl reached by salt ageing in the presence of DNA
carrying a PEG spacer, with salt concentration, spacer composition, particle
size and sonication evaluated as the governing variables. Salt is added
gradually over one to two days because adding it at once aggregates the
particles irreversibly, and the limitations record that the linkage is
chemisorption — displaced by other thiols, including cellular glutathione.

Its control is not a reagent-omitted one, because there is no coupling
reagent: it is the same oligonucleotide without its thiol, which still
adsorbs. The guard test was generalised to accept either form rather than
being loosened.

Library now holds 21 methods: 12 molecular biology, 5 synthetic chemistry,
4 bioconjugation.

## Cell culture, staining and inorganic synthesis

Three areas the library did not cover at all — no cell-culture method, no
stain, nothing inorganic. `core_wetlab.py` adds the steps around a conjugate
rather than the conjugation itself: make the particle, put it on cells, look
at the tissue.

| Method | Reference |
|---|---|
| MTT assay (viability / cytotoxicity) | Mosmann, *J. Immunol. Methods* **1983**, 65, 55–63 (PMID 6606682) |
| Citrate reduction of gold (Turkevich–Frens) | Turkevich, Stevenson & Hillier, *Discuss. Faraday Soc.* **1951**, 11, 55–75 |
| Klüver–Barrera stain (luxol fast blue + cresyl violet) | Klüver & Barrera, *J. Neuropathol. Exp. Neurol.* **1953**, 12, 400–403 |

Further reading recorded separately: Frens *Nature Phys. Sci.* 1973 (size
control by controlled nucleation); Denizot & Lang 1986, Hansen, Nielsen & Berg
1989 and Twentyman & Luscombe 1987 on MTT's pitfalls.

Each entry carries what the sources say can go wrong, because for these three
that is most of the value:

- **MTT measures tetrazolium reduction, not cell number.** Conditions can
  change metabolic activity without changing viability, and reduction can
  occur spontaneously in lipidic structures with no enzyme involved — so a
  compound that merely slows metabolism reads as cell death. Coloured and
  light-scattering test articles interfere directly, which matters for
  nanoparticles: the article-plus-MTT-without-cells control is listed as
  required, not optional. The sources also fix the pitfalls that bite in
  practice: remove the MTT-containing medium before solubilising, keep the
  extraction buffer at or below pH 5, and do not leave medium in contact with
  formazan in DMSO.
- **Gold colloid synthesis is governed by cleanliness.** The original work
  makes a point of the precautions taken over the water and reagents, and the
  entry records that trace contamination nucleates particles of its own. It
  also records that a plasmon band alone does not establish monodispersity.
- **The myelin stain cannot see peripheral nervous system myelination**, and
  differentiation is a judgement made under the microscope rather than by the
  clock — so intensity is not comparable between runs, and quantification
  needs sections stained together and scored blind.

Also: 20 material records with hazards, incompatibilities, storage and waste
routes, and 10 routing categories.

The three merge blocks became one loop. A new library now only names its
three dictionaries; duplicate keys are still raised rather than merged.

## The ranker could not tell what a request was for

Adding these exposed it. Three failures, all real:

- "Is my nanoparticle toxic to cells" ranked **liposome preparation** first.
  The word *nanoparticle* matched `drug_delivery` and nothing weighed that
  against the cytotoxicity assay.
- "Test the cytotoxicity of my conjugate on cells" ranked a **coupling
  chemistry** first, on the noun *conjugate*.
- "Quantify protein with Bradford" ranked the **BCA assay** first: both
  quantify protein, and nothing noticed one had been asked for by name.

Three changes:

1. **Fit to the objective is now scored** (40 points) and is the largest
   single contribution; reagents on hand dropped to 25 and equipment to 15.
   Previously a method matching one of three recognised topics scored exactly
   as much as one matching all three.
2. **Categories are split in two.** An objective category names what the user
   wants done — measure toxicity, purify, stain, synthesise, couple. The rest
   name a subject area, and a single noun drags one in. When a request names
   an objective at all, fit is judged on the objective categories alone, so a
   method that does not do the thing being asked for scores nothing for fit
   however much subject area it shares.
3. **Naming a method is worth 20 points.** Matched on the distinctive words of
   a method's name, with generic words like "assay", "protein" and "coupling"
   excluded so they cannot match everything.

Keyword lists were moved from nouns to verbs for the same reason: "my aptamer
conjugate" is what the user has and appears just as readily in a cytotoxicity
question, while "conjugate X to Y" is what they want done. Bare `nanoparticle`,
`aptamer` and `conjugat` each misrouted requests and were replaced.

Every candidate's score is still itemised, now including these two
contributions, so the ranking can be read rather than trusted.

`tests/test_wetlab_and_ranking.py` (58 cases) pins 18 request-to-method
routings, checks that naming a method beats a sibling doing the same job, that
a noun does not decide the objective, and that each new method states the
limitation that matters most for it.

Library now holds 24 methods: 12 molecular biology, 5 synthetic chemistry,
4 bioconjugation, 3 wet lab.

## Staining, properly

One stain is not staining coverage. But a full protocol for every stain is
not possible either — there are hundreds, and each enters this library only
once its reference has been checked. So `core_staining.py` covers staining at
two levels, and keeps the difference visible.

**Full methods**, each with a verified reference:

| Method | Reference |
|---|---|
| Haematoxylin and eosin (H&E) | Fischer, Jacobson, Rose & Zeller, *Cold Spring Harb. Protoc.* **2008**, pdb.prot4986 |
| Congo red for amyloid | Puchtler, Sweat & Levine, *J. Histochem. Cytochem.* **1962**, 10, 355–364 |
| Gram stain | Gram, *Fortschritte der Medicin* **1884**, 2, 185–189 |

Further reading recorded separately: Cooper *J. Clin. Pathol.* 1969 on how the
amyloid methods compare; Brown & Brenn 1931 and Brown & Hopps 1973 for the
Gram stain in tissue sections.

**A catalogue of 51 stains** — what each one targets, what the result looks
like, and the primary source where it is known, across histology,
neurohistology, microbiology, cell biology, fluorescence and gels. Four carry
full protocols; the rest say plainly that no checked recipe is held here.
`stains_for("iron")` answers Perls' Prussian blue, `stains_for("collagen")`
answers Masson's trichrome, Sirius red and van Gieson. That is what a stain
lookup is usually for, and it is honest about the difference between knowing
what a stain does and having a verified protocol for it.

Each full method records the thing most likely to mislead:

- **Congo red**: red in brightfield is not amyloid. The identification is
  green birefringence under crossed polarisers, and the comparative source
  reports that birefringence is specific but not completely sensitive — so a
  negative does not exclude amyloid.
- **H&E** is incompatible with immunofluorescence, and eosin stains protein
  non-specifically: it shows where protein is, not which protein.
- **The Gram stain** turns entirely on the decolourising step, which is
  judged rather than timed; ageing Gram-positive cells read as Gram-negative,
  and mycobacteria are not classified by it at all.

Every stain method requires a control stained **in the same run**, because
stain intensity is not comparable between runs. A test enforces it.

### The ranker tied every stain against every other

`staining` was treated as an objective category, and every stain carries it —
so "stain myelin in brain sections" and "H and E stain a section" both scored
all three stain methods identically and picked alphabetically.

Fit is now scored in two parts: 30 points for the objective (what the user
wants shown — amyloid, myelin, bacteria, general morphology) and 10 for
overall topic breadth, which separates methods that tie on the objective. A
shared family category can no longer flatten the ranking. 18 of 18 routing
cases pass, including every earlier one.

### A test that was too strict

`test_every_method_carries_a_complete_citation` required numeric page numbers
and a year from 1950 onwards. Both rejected legitimate citations: Cold Spring
Harbor Protocols numbers articles (`pdb.prot4986`) rather than pages, and the
Gram stain is from 1884. The test now accepts an article identifier that looks
like one, and allows a missing DOI only for a pre-1950 paper that carries a
note saying why — so the exception cannot become a way to skip verification.

Library now holds 27 methods and a 51-entry stain catalogue.

## Molecular docking

`core_docking.py` was a Vina command builder. It assumed two things a user
usually does not have: receptor and ligand already in PDBQT, and the box
already placed. Those two assumptions are most of the difficulty of docking.

**Placing the box** — three ways, none of which existed:

- `box_from_ligand()` — on a co-crystallised ligand, the most defensible
  choice. `ligand_residues()` lists what is in the file to choose from, and
  flags waters and common crystallisation additives so they are not mistaken
  for the site.
- `box_from_residues()` — on residue numbers from the literature. Residues
  listed but not present are **reported, not ignored**, because a silently
  dropped residue moves the box.
- `box_whole_protein()` — blind docking, with its own warning, and a check
  against Vina's 126 Å search-space limit.

A degenerate selection — one atom, or a planar set — would have produced a box
with zero depth, which Vina rejects; the minimum is enforced.

**Preparing the files** — `prepare_pdbqt()` converts through Open Babel,
stripping waters from the receptor first. This was the single biggest barrier
between having a structure and running a dock. It reports what it did and
states plainly that protonation and partial charges are *assignments at the
stated pH, not measurements*, and that both change the result.

**Reading the output** — `read_poses()` parses poses with their scores and
coordinates. `pose_contacts()` reports which receptor residues lie within a
cutoff of a pose, which is how you tell whether a pose is chemically sensible
and sits where the literature says the site is. It states that **proximity is
not interaction**: it measures distance and identifies no hydrogen bond, salt
bridge or stacking.

**Interpreting the score** — `interpret_scores()` summarises, and says what
the number is not. A Vina affinity is a scoring-function value in kcal/mol,
not a measured binding free energy and not a prediction of one. It flags when
the top two poses are within 0.5 kcal/mol — which this function cannot
meaningfully separate — and whether the search converged on one binding mode
or did not. `rank_ligands()` orders several ligands and states that this is
the weakest use of a docking score: the function was built to pick a pose for
one ligand, scores drift with molecular size, and the result is a shortlist to
test rather than a prediction of relative potency.

Cited to Trott & Olson, *J. Comput. Chem.* **2010**, 31, 455–461 (PMID
19499576), with Eberhardt, Santos-Martins, Tillack & Forli, *J. Chem. Inf.
Model.* **2021** recorded for Vina 1.2.

`tests/test_docking_preparation.py` (44 cases) builds a two-chain receptor
with a bound ligand and water, and checks box placement arithmetic against
hand-computed values, that missing residues are reported, that a pose in
solvent contacts nothing, that contacts are ordered nearest-first, and that
no function presents a score as a binding energy. Writing it caught an
off-by-one column error **in the test fixture's PDB writer**, not the parser.

## Inorganic chemistry

| Method | Reference |
|---|---|
| Hummers' method (graphite → graphite oxide) | Hummers & Offeman, *J. Am. Chem. Soc.* **1958**, 80, 1339 |
| Stöber process (monodisperse silica spheres) | Stöber, Fink & Bohn, *J. Colloid Interface Sci.* **1968**, 26, 62–69 |

Hummers' method matters for a carbon particle with nothing to couple to: it
puts carboxyl groups on the surface, which turns an amine-plus-amine problem
into ordinary EDC/NHS coupling. The entry records that graphite oxide is a
compound of carbon, oxygen and hydrogen *in variable ratios* — two batches are
not interchangeable, and the carboxyl density that matters for conjugation
varies with them — and that it decomposes partially at 60–80 °C. The
permanganate addition is flagged as the step that runs away if rushed, with
manganese heptoxide formation recorded as an incompatibility.

Seven material records added, including concentrated sulfuric acid,
potassium permanganate and tetraethyl orthosilicate, each with its real
hazards and incompatibilities.

### A keyword bug the tests did not catch until now

A keyword was written into the source as the literal text `stöber`
rather than `stöber`, so it matched nothing. Contiguous-substring keywords
also turned out to be brittle: "synthesise silica nanoparticles" does not
contain "synthesise nanoparticles", so the request fell through to liposome
preparation. Both fixed, and a test now fails if any keyword contains a
literal escape sequence.

Library now holds 29 methods and a 51-entry stain catalogue. 1793 tests pass.

## A stale text file opened itself after every install

Reported as "why does this file pop up after install". The installer's finish
page had `MUI_FINISHPAGE_SHOWREADME` pointing at `START_HERE.txt`, **ticked by
default**, so a text file opened over the application every time anyone
installed it.

Worse than the popup was the file. `START_HERE.txt` was written when the
deliverable was source plus build scripts, and still said so: build it with
`MAKE_WINDOWS_APP.bat`, or let GitHub Actions build it; 635 tests; outputs in
`dist\` and `dist_installer\`; Inno Setup and PyInstaller. None of that applies
to someone who has just run an installer, and the folders it named are not in
an installed copy. README.md's install section still named
`BIOINTELLIGENCE_Setup_0.6.0.exe`, two versions out of date.

- The finish-page checkbox is now **unchecked by default** — offered, not
  forced.
- `START_HERE.txt` was rewritten for an installed copy: how to start the
  application, what the menu bar holds, which pages need packages that cannot
  be installed on Windows automatically (pysam, OpenMM, pyteomics) and say so
  themselves, the error dialog and its copyable details box, what is in the
  install folder, how to run from source using the bundled Python, and how to
  uninstall. The SmartScreen explanation was kept, because an unsigned
  installer does still trigger it, and a note was added about Windows refusing
  to extract a downloaded zip containing an .exe until it is unblocked.
- README.md's install section now leads with the installer that actually
  ships, with the two build routes below it and the right version number.

`tests/test_shipped_documentation.py` (13 cases) fails if a shipped document
names a Setup .exe whose version is not the current one, points at a `.bat`
that is not shipped, states a fixed test count, or loses its CRLF line endings
— Notepad renders an LF-only file as one long line. It also fails if
`START_HERE.txt` mentions PyInstaller, Inno Setup, `dist\` or the GitHub build
again, or if the installer offers a readme that is not in the payload, or
re-ticks the checkbox.

The count test caught the new `START_HERE.txt` immediately: it said "1793
tests", which is the exact failure the test exists to prevent.

Two tests in `test_packaging.py` pinned `START_HERE.txt` to its old role as a
build guide. They were updated to the current contract rather than satisfied
by restoring the stale text: `START_HERE.txt` is checked for what an installed
user needs, and the build routes are checked in README.md, where they now
live.
