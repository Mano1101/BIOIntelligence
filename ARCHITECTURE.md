# Architecture

## The one rule that holds everything up

**Scientific code imports no Qt. Interface code does no science.**

`biointel/core_*.py` — 117 modules — hold the algorithms. None of them imports
PySide6, which is why the whole scientific surface of the application can be
tested without a display, and why a result can be checked by reading one file
rather than by tracing a signal through a window.

`biointel/mod_*.py` — 31 modules — hold the pages. Each one builds its
controls, gathers what the user typed, hands it to a core module, and renders
what comes back. They contain no formulas.

Everything below follows from that split.

```
run_biointelligence.py          the entry point
biointel/
  version.py                    APP_VERSION, imported by everything that
                                needs it, so no copy can drift
  shell.py                      the window: navigation, pages, project state
  mod_<page>.py                 one per page
  core_<subject>.py             the science
  widgets.py  ui_tabs.py  ui_polish.py  ui_chrome.py
                                shared controls, the stylesheets, the layout
                                polish applied to every page
  ui_blueprint.py               exports pages as Qt Designer files and reads
                                edited ones back
  core_theme_files.py           loads the editable stylesheets
  project.py                    the project database: sequences, analyses,
                                files, provenance
  theme/*.qss                   the stylesheets, editable
  ui/*.ui                       one Qt Designer file per page, editable
  assets/                       icons, the 3D viewer, artwork
tools/
  doctor.py                     what is installed and what is missing
  export_ui.py  export_theme.py regenerate the editable files
tests/                          135 files, 4,315 tests
docs/                           the guides, the audit, the validation record
installer/                      Inno Setup and NSIS scripts
```

## How a page is put together

Every working page is wrapped in a `ModuleFrame`, which gives it the
breadcrumb, the way back, and the card it sits on. Inside that, a page is a
`QWidget` with a `ScrollTabWidget`, so a page with more controls than fit does
not squash them — there is a test that fails if any page does.

A page never blocks the window. Anything that takes time goes through
`JobMixin.run_job`, which moves the work to a thread pool, disables the
buttons that started it, shows the busy state, and brings the result back on
the main thread. Pages that can be interrupted pass a `should_stop` callback
down into the core module, which checks it between units of work.

## How the science is arranged

A core module is a flat set of functions over plain data — dictionaries,
lists, NumPy arrays. No class hierarchy, no framework. Each public function
returns a dictionary that carries, alongside the result:

- `method` — what was actually computed, in words a reader can check;
- `limitations` — what the number does not mean;
- `reference` — the published work the criteria come from, with DOIs.

This is not decoration. It is how a result travels from the module to the
page, to the exported CSV, to the project history and into a report without
anyone having to remember what the number was or where the cutoff came from.
A module that cannot say what its number means has not finished.

Where a module depends on something that may be absent — an external engine,
a network service, an optional library — it reports that as part of the
result rather than raising or, worse, substituting a plausible default. A
report that says "PLIP is not installed" is a correct report; one that
silently omits the cross-check is not.

## Provenance

`project.py` owns a SQLite database per project holding sequences, analyses,
saved files, and the provenance of each. `log_analysis(module, title,
subject, params, result, provenance)` is how a module records what it did;
the Home page reads it back.

What is recorded today is the parameters, a summary of the result, and a
provenance sentence. What is **not** yet recorded, and is the main gap in this
area, is a full analysis manifest: input and output file hashes, an
environment snapshot, and the versions of every external tool and database
involved. That is the next structural piece of work, and it is described in
`DEVELOPMENT_ROADMAP.md`.

## The editable interface

The stylesheets and the page layouts are files, not code.

`core_theme_files.load_sheet(name, fallback)` reads `biointel/theme/<name>.qss`
when it is there and falls back to the string built into `widgets.py` when it
is not. `ui_blueprint.apply_page(page, title)` reads
`biointel/ui/<page>.ui` and applies the editable properties to the live page
by matching widgets on a path key.

Both are deliberately unable to break the application. A stylesheet that will
not parse changes nothing; a page file that is not valid XML leaves the
shipped page on screen; a name in a page file that matches no widget is
reported on the Build Status page rather than passed over. See
`docs/EDITING_THE_INTERFACE.md`.

## Where this departs from the master prompt's layout

The master prompt asks for `services/`, `workers/`, `models/`, `validators/`,
`exporters/`, `provenance/` and `workflows/` subpackages. They do not exist.

The separation those folders describe — interface apart from science,
reusable algorithms apart from page code — **already holds and is tested**.
What the folders would add is a finer sorting of 117 modules that are
currently flat. Moving them is a large mechanical change touching every
import and every test while changing no behaviour, and the honest judgement is
that it should happen incrementally, as modules are edited for other reasons.

A workflow engine with an analysis manifest now exists, as one flat module
like the rest: `core_workflow.py`, with its page in `mod_workflow.py`. It
covers analyses run as workflows; analyses run on the other pages still
record a provenance sentence rather than a manifest. What is still missing
is a manifest for those, cancellation on every long job rather than some,
and a central external-tool registry. Those are features, and they are in
the roadmap.

## Dependency direction

```
mod_*  →  core_*  →  numpy / scipy / rdkit / biopython / ...
  ↓         ↓
shell.py  project.py
```

Nothing points back up. A core module never imports a page module or the
shell; a page module never imports another page module. `widgets.py` and the
`ui_*` modules sit beside the pages and are imported by them.

There is one import-order constraint that is not visible from the dependency
graph and that has bitten this project: **RDKit must be imported before Open
Babel.** Both link their own copies of the InChI and Boost code, and in the
other order the process dies with a segmentation fault — not an exception, so
nothing downstream can catch or report it. `core_interaction_chemistry.py`
touches RDKit first, deliberately, and says why in a comment. Similarly, PLIP
is run in a subprocess because importing it after certain other libraries
aborts the interpreter.
