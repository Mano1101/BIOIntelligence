# BIOINTELLIGENCE — build and run

Version 1.0.0. Windows 11 x64, Python 3.11+, PySide6, CPU only.

## Run from source

    python -m pip install -r requirements.txt            # needed to start
    python -m pip install -r requirements-optional.txt   # the rest
    python run_biointelligence.py            # the catalogue
    python run_biointelligence.py --shell    # straight to the working pages

`requirements.txt` holds the fourteen packages the application imports in
order to open. That is measured rather than judged: run
`python tools/probe_startup_imports.py` and it launches the application,
opens all 34 pages, and prints what was imported. The other seventeen are in
`requirements-optional.txt`, imported only by the page that uses them, and
each page says so when its package is absent.

The catalogue opens first: 12 categories, 65 subcategories, 394 methods.
Choosing a method opens its workspace. Where a method is served by a page of
this application, the workspace offers to open it; where nothing implements
it, the workspace says so and why.

## What is in this build

| | |
|---|---|
| Catalogue methods | 394 |
| — from the V7 workbook | 298 |
| — from the 289-topic map | 96 |
| Methods reachable from a working page | 340 |
| Methods with no implementation | 54 |
| Working pages | 34 |
| Pictures installed | 157 |
| Session skills indexed | 96 |
| Reference skills indexed (CC0) | 1,609 |
| Biomni agent tools catalogued | 224 |
| Stages that collect their own reference data | 9 of 12 |
| Tests | 4,971 passing, 4 skipped |

## What this build does not claim

* **Pictures are illustrations.** 115 were made by an image model and 51 are
  plots drawn by code from invented numbers. Each one is labelled on its face.
  None is a micrograph, a measurement, or anybody's result.
* **A catalogue entry is not a feature.** 340 methods reach a page that does
  real work on that kind of data. That does not mean each of those 340 is
  finished on that page: the method's own Implementation status field, which
  comes from the owner's audit column, is what says so.
* **Reference skills do not run.** The 1,609 CC0 skills are published
  descriptions of how tasks are done. This application runs none of them.
  Session skills run in the owner's Biomni session, not here.
* **Biomni tools do not run here.** The 224 tools are read from the Biomni
  repository's own `tool_description` files (Apache-2.0). Every one of them
  executes on the owner's Phylo account, reached from the BiOmni AI page, and
  the data each reaches for carries its own licence — the repository's
  `license_info.md` marks several non-commercial.
* **The stage-to-data map is a judgement, not a derivation.** Which reference
  datasets each of the twelve stages needs was decided in
  `biointel/core_stage_resources.py` and each entry carries its reason. The
  catalogue's own `resource` field says "CPU" or "Network/API", which is what
  a method costs, not which file it opens, so no mapping could be derived from
  it. Three stages have nothing mapped and say so.
* **87 topics are unmerged.** The V7 crosswalk marked them "possibly related"
  and asked for a review that has not happened. They are in
  `biointel/data/catalogue_unified.json` under `needs_review`, neither merged
  nor dropped.
* **Not tested on Windows.** Every number above was measured on Linux. The
  installers have not been built or installed from this build.

## Test the build

    python tools/run_tests.py

Not `pytest -q`. Qt tears down its web engine profile at interpreter
shutdown, **after** pytest has printed its summary, and a process that has
built enough windows dies there with every test already passed. The runner
tells the two apart: a chunk whose summary shows no failures and whose
output names no failing test, but whose process then died, is reported as a
shutdown abort and does not fail the run. A chunk that actually failed a
test does.

That distinction is the whole reason the build can now be completed:
`build_windows.bat` read the non-zero exit as a failing suite and refused to
build, every time.

The runner uses six processes **one after another**. Six at once segfaulted
two of them on this machine and made one unrelated test fail; run on its own
that test passes.

## Open every screen and check nothing raises

    python -I tools/sweep_everything.py

It opens all 12 categories, all 65 subcategories, every one of the 394
workspaces across all 7 tabs (2,758 tab renders) and every one of the 34
working pages, and reports what raised. It asserts nothing about whether a
screen is *correct* — only that opening it does not fail. Last run: 0
failures.

## Packaging for Windows

    packaging\BUILD_WINDOWS.bat            build, running the tests first
    packaging\BUILD_WINDOWS.bat nocheck    build without running the tests

One script, one spec, one installer script, all under `packaging/`. It makes
the virtual environment, installs the core requirements, installs the
optional ones one at a time and carries on past any that will not install,
runs the suite in six processes, builds `dist\BIOINTELLIGENCE`, then compiles
the installer if Inno Setup 6 is there. Everything goes to `build_log.txt`.

### What was wrong with the old build, and is now fixed

| | |
|---|---|
| `build_windows.bat` ran `pytest -q` over all 155 files in one process | That aborts at interpreter shutdown, **after** every test has passed. pytest returned non-zero, the script read that as a failed suite, and refused to build. Now `tools/run_tests.py` runs six processes one after another. |
| `pip install -r requirements.txt` installed 34 packages including several with no Windows wheel | One failure stopped everything. Split: 14 core packages that must install, 17 optional ones installed one at a time by `tools/install_optional.py`, which never fails the build. |
| Every entry in `biointel.ico` was PNG-compressed | Windows reads that, so the icon looked right, but Inno Setup's `SetupIconFile` refuses it and the installer build stopped. `tools/make_icon.py` writes BMP entries, and a test checks it. |
| `ArchitecturesAllowed=x64compatible` | Only exists from Inno Setup 6.3. On 6.0–6.2 the compiler stops with "directive is invalid". Now behind `#if VER >= EncodeVer(6,3,0)`. |
| The spec collected data files by extension | `.ui .qss .json .csv .png .svg` — which leaves out `3Dmol-min.js` and `viewer.html`, so the structure viewer came up blank in the built application while working from source. The spec now walks the package and ships every non-Python file: 251 of them. |
| The spec named data files one at a time | So `biomni_tools.json` was missing the day it was added. Same fix. |
| Three build chains side by side | A top-level spec, a packaging spec, two Inno scripts and an NSIS one. The top-level pair — the ones you reach first — were the broken ones. There is now one of each; the rest are in `packaging/retired/` with a note saying what was wrong with each. |
| The installer script had no `AppId` | An upgrade installed beside the old copy instead of over it. |
| `build_installer.bat` printed that the installer was in `installer\Output` | The script it ran wrote to `dist_installer`. |
| The GitHub workflow had the same two faults | It used `pytest -q` and the retired top-level spec. It now runs the same chain as the local build, which is checked by a test. |

### What has actually been built and run

A full PyInstaller build was run here and the result was started:

    catalogue: 12 categories, 394 methods
    pages: 34
    assets: .../BIOINTELLIGENCE/_internal/biointel/assets
    self-check passed

That is `BIOINTELLIGENCE --self-check` inside the frozen application, not
from source: it builds both windows, loads the catalogue, opens all 34 pages
and checks the asset files are there. It is the first time anything in this
project has been verified as a built application. The build script and the
GitHub workflow both run it now, so a build that packages without its data
files fails at the build rather than on your machine.

**It was built and run on Linux, not Windows.** PyInstaller does not
cross-compile, so this says the spec is right, the data is collected and the
application starts from a frozen build — it does not say the Windows
executable works. The Inno Setup faults above were found by reading the
script against what the compiler accepts; no installer has been compiled.

The lean build came to 2.2 GB, most of it Qt WebEngine. A `full` build adds
about 2 GB of deep-learning libraries that nothing in the application
imports.

## Not in this archive

`installer/*.exe` — three NSIS installers, 68 MB, built from an earlier
version. They are stale and were left out rather than shipped looking current.
Build fresh ones on Windows from `packaging/`.
