# BIOINTELLIGENCE 1.12.0

## The overlapping controls

Reproduced, found, fixed. The Imaging control column needs about 690 px; a
1366×768 window gave it 490. A splitter pane that is handed less height than
it needs does not stop at its children's minimum sizes — Qt keeps squeezing
until the rows are drawn on top of each other, which is exactly what the
Segmentation group looked like in the screenshot.

A sweep across every page at three window sizes found **73 squashed widgets**
on nine pages, not one. The fix is structural: a `ScrollSplitter` that scrolls
its panes instead of crushing them, used by all 24 panels that have a control
column. After it: **10**, and the worst remaining is a button 4 px short of
its hint.

`test_no_squashed_controls.py` opens every page at 1366×768 and 1280×720 and
fails if anything is drawn shorter than the minimum it asked for, so a new
dense page cannot reintroduce this quietly.

## Duplicates removed

An audit walked every page and recorded every tab title and control label.
Three real duplicates, each one a case where the same question got two
different answers depending on where you asked it:

| Was | Now |
|---|---|
| Two primer designers — Sequence Analysis scored on nearest-neighbour Tm, the Workbench on the Wallace rule | One designer, the nearest-neighbour one. The Workbench keeps its dimer screen and output shape, and a test asserts both routes return the same candidates |
| Three restriction-enzyme tables (12 enzymes, 40 enzymes, and Biopython's REBASE set) | One lookup. `core_cloning` falls back to REBASE, so the Cloning tab now knows hundreds of enzymes instead of 40, with their real cut offsets |
| qPCR relative expression in both Transcriptomics and the Workbench | Transcriptomics only, next to the expression data. The Workbench keeps planning (mix, dilution, predicted Ct, efficiency) and says where the analysis went |

Sequence Analysis lost its "Primer Design" and "Primer check" tabs and gained
one "Primers, PCR & cloning" tab whose buttons carry the loaded sequence
straight into the Workbench, so nothing has to be pasted twice.

## Real cell images

The 3D cell is a drawing, and it now says so: a banner above it reads
**SIMULATED — this is drawn geometry, not a micrograph.**

Making the drawing prettier would have made that worse, so instead there is a
third tab, **Real images (datasets)**: an index of 10 public repositories and
49 cell types across 8 categories, with a download planner.

- Every figure that can be checked carries where and when it was checked.
  RxRx1: about 300 GB, 125,510 images, 1,138 perturbations, 51 batches, four
  cell types (HUVEC, RPE, HepG2, U2OS). Cell Painting Gallery: 656 TB as of
  January 2024, JUMP alone 358.4 TB. Fields that were not verified are listed
  as unverified rather than guessed.
- **No size is estimated for a plan.** A per-cell-type size would need a file
  index this module does not have, and an invented number is worse than none
  when the collections run to hundreds of terabytes.
- Nothing is downloaded. The planner writes the commands.
- Four evidence classes — experimental, reference, predicted, simulated — and
  `label()` refuses anything else. A drawing can never be filed as a
  measurement.

## The segmentation limits, answered

Three of the module's own stated limits were really checks nobody was running.

- **Saturation** now runs on every segmentation, on the raw channel rather
  than the rescaled one. Above 1% of pixels clipped it refuses intensity
  outright; between 0.1% and 1% it warns that intensity is a lower bound.
  Counting and shape stay usable either way.
- **One threshold across a comparison.** Pick the images and it computes each
  one's automatic threshold, reports the spread, and sets a single value for
  the set — or refuses, when they disagree by more than 25% and the honest
  answer is that they were not acquired the same way.
- **Counting objects is not counting cells.** Tick "Count cells, not objects"
  and the second channel is segmented as outlines; a binucleate cell counts
  once, debris outside every cell is listed separately, an outline with no
  nucleus is flagged. Without a second channel the panel says plainly that the
  number is an object count and what it would take to make it a cell count.

Still not done, and now stated as such in the module: **no time series and no
tracking.** Z-stacks have their own tab; following one cell across frames does
not exist.

## Tests
`test_no_squashed_controls.py` (14), `test_no_duplicate_features.py` (8),
`test_cell_datasets.py` (21), `test_image_quality.py` (18).
