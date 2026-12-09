# BIOINTELLIGENCE 1.0.0

A desktop research platform that connects experimental biology with
computational analysis. Thirty-four pages covering molecular biology, genomes
and variants, protein and structural biology, molecular docking and dynamics,
transcriptomics and proteomics, chemistry, microscopy, flow cytometry, assays,
pathways and research discovery — in one application, on one project
database, with every result carrying what it means and what it does not.

Built with PySide6 for Windows 11. 117 scientific modules that import no Qt
and are tested without a display; 31 page modules that hold the interface; a
test suite that checks results against published values, independently
written tools, and geometries whose answer is known before the code runs.

## Start here

| You want to | Read |
| --- | --- |
| Install and run it | `START_HERE.txt` |
| Know what it can do and how each number was checked | `SCIENTIFIC_VALIDATION.md` |
| Know what it cannot do | `KNOWN_LIMITATIONS.md` — read this one |
| Change how it looks | `docs/EDITING_THE_INTERFACE.md` |
| Understand how it is built | `ARCHITECTURE.md` |
| See what exists, what is tested, and what is next | `docs/ARCHITECTURE_AND_FUNCTIONALITY_AUDIT.md` |
| Work on it | `CONTRIBUTING.md` |
| See what changed | `CHANGELOG.md` |

## The principle it is built on

Every result says what was computed, what it means, and what it does not
mean. A docking score is a ranking number and never a measured affinity. A
prediction is never reported as experimental confirmation. A readiness check
is never reported as a tool having run. Where an external engine or a
database is missing, the application says so rather than substituting
something plausible.

`KNOWN_LIMITATIONS.md` is long on purpose. A short limitations page in a
scientific application usually means nobody looked.

## What is in it

**Molecular analysis** — sequence analysis, alignment and phylogeny, variants
and domains, genome variants from BAM to VCF, chemistry, protein analysis
including AI design provenance.

**Structure and dynamics** — structure viewing and prediction handling,
structure tools, molecular dynamics, molecular docking with chemistry-aware
interaction profiling, conformation-ensemble docking and staged-precision
screening.

**Omics** — transcriptomics, proteomics, expression, multi-omics.

**Imaging and experimental** — microscopy image analysis, cell viewer with
Live Cell View (look a protein up and see every compartment it is recorded in,
with its GO identifier, its source and whether the evidence is experimental or
predicted; plus a cited foreign-particle walkthrough), flow cytometry, lab
assays, experimental design. Alongside it a Cell blueprint: pick an organism and a Cell Ontology cell type and the cell lays out compartment by compartment, built from live resources rather than a mirrored database, every value badged A measured / B curated / C inferred / D unavailable. See `docs/LIVE_CELL_VIEW.md` and `docs/CELL_BLUEPRINT.md`.

**Simulation and discovery** — pathways, biological simulation, cell
stimulation, discovery lab, literature, research hub, experiment AI.

## Installing

One installer, `installer/BIOINTELLIGENCE_Setup_1.0.0.exe`, built by
`packaging/BUILD_WINDOWS.bat`. It installs the application only; the
reference data is collected afterwards, from inside the application.

The three "editions" are gone. They were one application wrapped three times,
differing only in how much reference data the installer offered to download
afterwards -- 1.6 GB, 21 GB or 70 GB, decided before you knew what you would
be working on. **Research Hub -> Packages** now does that job better: tick the
stages you are working at, pick a depth, and it collects what those stages
read and nothing else. The old NSIS scripts are in `packaging/retired/`.

If data has ended up on the wrong disk, use **"Move it to another disk..."**
on that page rather than dragging the folder in Explorer -- the manifest that
records what is installed sits beside the files, and a move that leaves it
behind costs the whole download again.

## Running from source

```
pip install -r requirements.txt              # the 14 packages it needs to start
pip install -r requirements-optional.txt     # the rest, as you need them
python run_biointelligence.py                # or run_from_source.bat on Windows
```

Or `conda env create -f environment.yml`, which installs both sets plus the
four that come from conda-forge.

`requirements.txt` holds only what the application imports in order to open.
That list is measured, not judged: `tools/probe_startup_imports.py` launches
the application, opens all 34 pages and records what was imported. Everything
else is in `requirements-optional.txt`, loaded when you reach the page that
needs it, and each page says so when its package is absent.

`requirements-lock.txt` holds the exact versions the verification run used.

## Checking the environment

```
python tools/doctor.py
```

Reports which Python packages and external programs are present, what each
one is needed for, and what is missing.

## Earlier release notes

## 1.26.0 highlights
- New **Conformation ensemble** tab in Molecular Docking.
- Batch receptor inputs: PDB, ENT and PDBQT.
- Shared ligand PDBQT and common search box for independent per-conformation runs.
- Per-model docking pose files and Vina logs.
- Ranked `ensemble_docking_summary.csv`, including conformation identity and RMSD.
- Explicit distinction between docking hypotheses and experimentally established functional effects.


The application version is 1.0.0. External dependencies such as AutoDock Vina and Open Babel are not bundled or installed by this source update. Existing installer artifacts are not rebuilt; create fresh installers from this source before distribution.


See `docs/ENSEMBLE_FUNCTIONAL_ANALYSIS_1.26.0.md` for the full ensemble structure, interaction, heatmap, MD trajectory and interpretation workflow.

## Running from source

`run_from_source.bat` starts the application without installing anything,
once `pip install -r requirements.txt` has been run.

## Building

One script:

```
packaging\BUILD_WINDOWS.bat            build, running the tests first
packaging\BUILD_WINDOWS.bat nocheck    build without running the tests
```

It makes a virtual environment, installs the core requirements, installs the
optional ones one at a time and carries on past any that will not install,
runs the test suite in six processes, builds `dist\BIOINTELLIGENCE` with
PyInstaller from `packaging/BIOINTELLIGENCE.spec`, and then compiles
`packaging/BIOINTELLIGENCE.iss` with Inno Setup 6 if it is installed.
Everything it prints also goes to `build_log.txt`.

The tests are run by `tools/run_tests.py`, not by `pytest -q`: all 155 test
files in one process abort at interpreter shutdown on memory held by the Qt
windows, **after** every test has passed, and the non-zero exit code used to
stop the build. Six processes, one after another, pass clean.

If a build is blocked and you need the application anyway, `nocheck` skips
the tests and says on the way out that nothing was checked.

`.github/workflows/windows-build.yml` does the same in the cloud: tests, then
build, then it starts the built application before uploading anything.

## Checking the environment

```
python tools/doctor.py
```

Reports which Python packages and external programs are present, what each
one is needed for, and what is missing.
