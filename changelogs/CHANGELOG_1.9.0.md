# BIOINTELLIGENCE 1.9.0

Two things were reported: dialogs rendering black with unreadable grey
text, and no visualization.

## Dialogs no longer take their colours from Windows

The pathway database dialog came out black inside a light application. The
cause: neither stylesheet had a rule for `QDialog`, `QGroupBox`,
`QCheckBox`, `QRadioButton` or a plain `QLabel`, so those widgets painted
from the palette — and on Windows with the system in dark mode, Qt hands
every new top-level window the platform's dark palette. Buttons and text
fields, which did have rules, stayed light. That is the exact pattern in
the screenshot.

Both sheets now colour every one of those classes explicitly.

### The test that would have caught it

Checking palette values is what let this ship. Each window is now rendered
twice, under two opposite hostile palettes, and the two images must be
identical. If the stylesheet fully controls appearance the palette cannot
change a pixel, and that invariant holds on any platform — including this
one, which has no Windows theme to reproduce.

A second test compares the two sheets for parity, since a rule added to
one theme and forgotten in the other is how half of these happen. It found
four pre-existing gaps immediately: `QStackedWidget`, `QTextEdit` and
`QScrollBar` styled in light only, `QStatusBar` in dark only.

## Cell Viewer: the visualization that was missing

The existing 3D cell wrote an HTML file, opened an external browser and
loaded Three.js from a content delivery network. On an offline machine it
drew nothing, in an application whose premise is offline operation. It had
four organelle types and no labels.

The new page draws the cell **in the window**, with no network and no
external process, and every compartment is clickable.

- **18 compartments**, past the fourteen the specification lists: plasma
  membrane, cytoplasm, nucleus, nuclear envelope, nucleolus, mitochondria,
  ER, Golgi, lysosomes, endosomes, peroxisomes, ribosomes, cytoskeleton,
  vesicles, cell junctions, extracellular matrix, autophagosomes,
  centrosome.
- **Three cell shapes** — generic, neuron, polarised epithelial — because a
  neuron has no cell junctions to draw and an epithelial cell's whole point
  is that it does.
- Click one and you get what it does, the markers used to label it, the
  molecular machinery in it, and **the techniques in this build's catalogue
  that actually show it**. A mitochondrion answers TMRM, Seahorse, TEM. A
  test asserts every technique named resolves against the 194-entry
  catalogue, so the list cannot silently shrink.
- Exports as SVG or PNG, from the same description the screen draws from.

### Three bugs found while building it

1. `#RRGGBBAA` is not portable SVG: Qt renders `#00000000` as opaque black,
   so the nuclear envelope painted a black disc over the nucleus. Fills are
   `none` now, and a test rejects eight-digit hex in either palette.
2. Hit testing: the cytoplasm and the matrix cover nearly the whole frame,
   so a first-match rule made every click land on one of them. Smallest hit
   wins, and rotation is undone before the test, so the angled mitochondria
   are clickable where they are drawn.
3. The cytoskeleton is drawn only as lines and the label pass skipped
   line-only shapes, leaving the one compartment in the scene with no name.

## Verification

3,372 tests pass, 4 skipped. 98 are new: the palette-independence sweep,
the sheet parity check, every compartment's completeness and its technique
links, SVG well-formedness in both themes, hit testing including rotated
and nested shapes, and the assertion that the drawing fetches nothing.
