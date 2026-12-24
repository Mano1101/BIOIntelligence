# BIOINTELLIGENCE 1.28.0 — An interface you can edit

The appearance of the application lived in Python: stylesheets as strings in
`widgets.py`, every page built in code. Changing a colour meant editing source
and rebuilding. This release moves both into files that can be edited
directly, so the look of the program is yours to change without going through
the source.

Nothing here can stop the application starting. A stylesheet that will not
parse, or a page file that is not valid XML, leaves the shipped version on
screen and the Build Status page says what happened.

## Added — editable theme files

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

## Added — a Qt Designer file for every page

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

## Added — reporting

- The Build Status page ends with a line saying which stylesheets were read
  from file, how many page files were found and applied, how many properties
  they changed, and anything that matched nothing.
- `python tools/doctor.py` reports the same folders.
- `docs/EDITING_THE_INTERFACE.md` is the guide: what each file does, the
  object names worth knowing, and what can and cannot be changed this way.

## Added — the original SynthID Bio script as a cross-check

1.27.1's watermark reader is a reimplementation, checked against the three
values Google DeepMind publishes. It can now also be checked against the
original end to end: point `cross_check_with_official_script` at a checkout of
the SynthID Bio repository and it runs `compute_g_values.py` on your own
sequences and compares the means. That script needs its own environment —
PyTorch, JAX and the bundled synthid-text package — and when it is not there
the report says so. None of it is needed to read a watermark here.

## Changed

- The version is read from `biointel/version.py` in one place.

## Scientific limitations

Unchanged by this release: it changes how the application looks, not what it
computes. The limits stated in `CHANGELOG_1.27.0.md` and
`CHANGELOG_1.27.1.md` still hold.
