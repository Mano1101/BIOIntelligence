# Editing the interface

The application's appearance is in two sets of files you can edit without
touching Python and without rebuilding anything. Change a file, restart the
application, and the change is there.

| What you want to change | File |
| --- | --- |
| Colours, fonts, spacing, the look of every button and table at once | `biointel/theme/*.qss` |
| The wording, tooltips, sizes and appearance of the controls on one page | `biointel/ui/<page>.ui` |

Nothing here can stop the application starting. A stylesheet that will not
parse, or a page file that is not valid XML, leaves the shipped version on
screen and the application says so on the **Build Status** page.

## Colours, fonts and spacing — the theme files

`biointel/theme/` holds four stylesheets:

| File | What it paints | Applied |
| --- | --- | --- |
| `dark.qss` | the dark theme | dark theme, first |
| `light.qss` | the light theme | light theme, first |
| `command_center.qss` | the light theme's header, navigation, tiles **and its buttons** | light theme, after `light.qss` |
| `ui_polish.qss` | shared rules both themes get: control heights, padding, table spacing | both themes, last |

**Order matters.** The sheets are concatenated in the order above, and in Qt
Style Sheets a later rule of equal specificity wins. In the light theme
`command_center.qss` is applied after `light.qss`, so both define
`QPushButton#primary` and the one in `command_center.qss` is the one you see.
Editing the primary button in `light.qss` alone will appear to do nothing. If
a change seems to be ignored, search all four files for the selector.

They are Qt Style Sheets — CSS with Qt's widget names. Any text editor opens
them, and so does Qt Designer's stylesheet editor.

```css
/* make every primary button green */
QPushButton#primary { background: #1b7f4b; color: white; }

/* more room between rows in every table */
QTableWidget::item { padding: 8px 6px; }
```

A few object names worth knowing, because the application styles with them:
`#primary` (the main action button on a page), `#h1` and `#h2` (headings),
`#hint` (the grey explanatory line under a heading), `#moduleCard` (the card a
page sits on).

To start again from the shipped version:

```
python tools/export_theme.py
```

To keep an edited theme outside the installation folder, so an update does not
replace it, set `BIOINTELLIGENCE_THEME_DIR` to your own folder.

## The controls on a page — the `.ui` files

`biointel/ui/` holds one Qt Designer file per page, written out from the real,
built pages. Open one in Qt Designer, change it, save it, restart.

```
pyside6-designer biointel/ui/molecular_docking.ui
```

### What travels back into the application

* wording — labels, button text, group-box titles, tab titles
* tooltips and status tips
* fonts — family, size, bold, italic
* per-widget stylesheets, so one control can be styled on its own
* minimum and maximum sizes
* whether a control is shown or enabled
* layout spacing and margins

### What does not

Adding, deleting or moving controls, and signal connections. The Python code
owns the controls and what they do: a control deleted in the designer would
still exist in the running page, and a new one dragged in from the palette
would have nothing wired to it. Those changes have to be made in the source.

### How a change finds its widget

Each widget in the file is named by where it sits on the page, like
`ProteinPanel.ScrollSplitter1.QScrollArea1.ScrollTabWidget1.QScrollArea2.QWidget1.primary1`.
The name is a path rather than a number, so a widget added to one part of a
page does not shift the names in another part and send your edit to the wrong
control.

Those names are only in the file. Nothing on the page is renamed, so the
style names the stylesheets select on — `primary`, `hint`, `h1` — are
untouched.

If a name in your file matches nothing on the page, the edit is skipped and
the name is listed on the **Build Status** page rather than passed over in
silence. That usually means the file is older than the application: write the
pages out again and redo the change.

```
python tools/export_ui.py                        # every page
python tools/export_ui.py --page "Molecular Docking"
python tools/export_ui.py --out C:\my_ui         # somewhere else
```

To go back to the shipped layout for a page, delete its file. To keep edited
pages outside the installation folder, set `BIOINTELLIGENCE_UI_DIR`.

### Checking what happened

The **Build Status** page ends with a line saying which stylesheets were read
from file, how many page files were found and applied, how many properties
they changed, and anything that matched nothing. If an edit appears to have
done nothing, that line is the place to look first.
