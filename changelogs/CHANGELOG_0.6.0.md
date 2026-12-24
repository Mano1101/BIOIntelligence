# BIOINTELLIGENCE 0.6.0 changelog

This release merges the 0.5.0 work with the 0.3.1 fixes that 0.5.0 was branched
before, adds a new Home page, and fixes the bugs found by running 0.5.0 under Qt
for the first time.

## Module card artwork

- The cards now carry the pictures from the design mockup, cut out of
  `biointel/assets/mockup_source.png` by `tools_extract_mockup_art.py`. They are
  only about 122 x 86 there, so the script upscales them with EDSR x4
  super-resolution (OpenCV dnn_superres) rather than resampling, which keeps the
  edges clean at card size and in the larger panel on the right. A little CLAHE
  local contrast and a 7% saturation lift finish them.
- The two chart pictures are fitted inside the card with a blurred fill behind
  them instead of being centre-cropped, so their axes survive.
- The EDSR model is a build-time download, not shipped: see the note at the top
  of `tools_extract_mockup_art.py`.
- **Their origin is not recorded.** They came with the mockup; before the app is
  distributed, check that they can be redistributed, or replace them.
- A licence-free fallback set lives in `assets/thumbs/_generated/`: abstract
  renders drawn from scratch by `tools_render_art.py` (numpy and PIL, gradient
  light, bloom, depth blur, bokeh, vignette, grain), with nothing downloaded.
  Copy them over `thumbs/` to use them instead.
- `assets/thumbs/custom/WHERE_TO_GET_PICTURES.txt` lists public-domain and
  open-licence sources (NIAID, NCI, Wellcome, RCSB PDB, Unsplash and others) and
  a search term per module, for anyone who wants real photographs instead.

## Your own pictures on the module cards

- `biointel/assets/thumbs/custom/` holds your pictures. A file named after the module slot
  (`sequence.jpg`, `structure.png`, …) replaces the drawing that ships with the app; delete it
  and the drawing comes back. The folder's `README.txt` lists all 17 slot names.
- Right-click any card for **Use my own picture…**, **Remove my picture**, or **Open the
  pictures folder**.
- Any size and aspect ratio is accepted; pictures are centre-cropped to the card and to the
  larger panel on the right, so keep the subject near the middle.
- The panel still labels the picture as an illustration whatever is in the slot, because it
  does not come from the data you loaded.

## New Home page and shell

- Module catalogue: 17 research modules as picture cards in six groups, with a
  detail panel showing what the selected module does and the kind of figure it
  draws. Click a card for details, double-click (or "Open module") to go there.
- Branded header bar with the version and quick links to Home, Build Status and Help.
- Sidebar is now a category list — Home, Analysis, Structure, Omics, Experimental,
  Simulation, Discovery, Projects, Data, Help — with a drawn line icon each. Collapsed it
  reads as the short list; a category opens to put every page one click away, and it follows
  whatever page you are on. Recent projects sits underneath.
- Header carries the helix artwork, the version, and round buttons for build status, settings
  and help.
- The card pictures are drawn from the same kind of data each module handles
  (`tools_make_thumbs.py` regenerates them); they are labelled as illustrations,
  not as results.
- The project block (sequences, analysis history, saved files) is unchanged and
  still sits on the Home page.

## Fixes to 0.5.0 code

0.5.0 was written in an environment without PySide6, so the new Discovery Lab had
never been run. Running it found:

- **Docking froze the whole window.** `subprocess.run(..., timeout=24*3600)` ran on
  the UI thread, so the app was unresponsive for the entire docking job. Docking,
  the Scanpy workflow and mzML reading now run through the existing `run_job`
  worker, with their buttons disabled while they work.
- **`--log` is not a Vina 1.2 option.** It existed in 1.1.2 and was dropped when
  the command line was reworked; passing it makes 1.2.x exit with an error. The
  runner now captures stdout (where 1.2 prints the score table) and writes the log
  file itself, which works on both versions.
- **`self.size` shadowed `QWidget.size()`.** Qt's own C++ calls are unaffected, so
  this was not a crash, but any Python call to `panel.size()` would have raised
  "list is not callable". Renamed to `box_spins` / `center_spins`.
- Unused imports removed.

## Carried forward from 0.3.1 (missing in 0.5.0)

- `ProgressRelay`: background jobs no longer call window methods from a worker
  thread, which crashed the app if the window was closed mid-run.
- The before/after energy chart draws readable bars with value labels.

## Validation actually run in this build

- 13 unittest regression tests: passed.
- 46-check end-to-end GUI walkthrough of every module under Qt, including five new
  Discovery Lab checks (tab construction, tool detection, and perturbation ranking
  in both directions), three sidebar checks (10 categories, all 20 pages reachable, selection
  follows the page) and four picture-slot checks (all 17 present, a user file overrides the
  drawing, a wide picture is centre-cropped, removing it falls back): passed, no failures.
- pyflakes clean across the project.
- Still not verified here: Windows GUI and installer build, a real AutoDock Vina
  run, Scanpy on real data, and live calls to GTEx / HPA / STRING / Ensembl / ESM
  Atlas (this sandbox has no network route to them; their handling was exercised
  with responses shaped from the real API documentation).
