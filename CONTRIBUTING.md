# Contributing

## The principle

**Preserve. Integrate. Validate. Improve. Release.**

This application is built on, not rebuilt. A change that removes a working
module to make development easier, or replaces a real algorithm with a stub,
is not an improvement however much cleaner the result looks.

## Before you change anything

Read the module you are changing. The project has 117 scientific modules and
31 page modules; almost every feature already has a home. A new top-level
module is the wrong answer when a feature belongs inside an existing one.

Run the suite first, so you know what was already failing:

```
python -m pytest tests -q
```

## The rules that are not negotiable

- **No fabricated results.** Not a score, not a p-value, not a citation, not
  a database entry, not a model output. If a number cannot be computed, the
  code says so.
- **No example data presented as a successful analysis.** Constructed data is
  for testing a detector, and the test says that in its own words.
- **Nothing is complete until it is implemented, reachable from the GUI,
  tested, and documented.** A tab with no computation behind it is not a
  feature.
- **A prediction is never reported as experimental confirmation**, and a
  readiness check is never reported as a tool having run.
- **Scientific code imports no Qt.** If you need Qt in a `core_*` module, the
  logic belongs somewhere else.
- **Every result carries `method`, `limitations` and, where it rests on
  published criteria, `reference` with DOIs.** A module that cannot say what
  its number means is not finished.
- **Report test results honestly.** Passed, failed, skipped, and blocked by a
  missing dependency are four different things.

## Tests

Every scientific workflow needs a test that checks the *result*, not that the
code ran. The best tests in this project share a shape: build a situation
where the right answer is known before the code sees it, then check both that
the expected thing is found and that nothing else is.

Where a published reference exists — a benchmark value, another tool's
output, a mathematical property a correct implementation must have — compare
against it. `SCIENTIFIC_VALIDATION.md` is the record of those comparisons,
and a new scientific feature should add an entry to it.

## The interface

Keep the Ocean Blue light theme and the existing navigation. Small
improvements should be small: preserve the layout and make a focused change.

Colours, fonts, spacing and per-page wording now live in editable files
(`biointel/theme/*.qss` and `biointel/ui/*.ui`), so many appearance changes
need no Python at all. See `docs/EDITING_THE_INTERFACE.md`. If you change a
page's structure in Python, regenerate its file:

```
python tools/export_ui.py --page "Molecular Docking"
```

## Comments

Write them for the reader who arrives in six months wondering why. Comments
that explain a non-obvious constraint — why RDKit must be imported before
Open Babel, why clustering uses average linkage rather than single — are the
ones worth keeping. Comments that restate the code are not.

## Releases

Semantic versioning. The version lives in `biointel/version.py` and nowhere
else; a test fails if a copy drifts. For a release: update `CHANGELOG.md`,
add the per-release note under `changelogs/`, update `README.md`, run the
full suite, and record what was and was not tested.
