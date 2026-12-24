# BIOINTELLIGENCE 1.10.0

## The cell in 3D, inside the application

The 3D cell scene wrote an HTML file, opened an external browser and
loaded Three.js from a content delivery network. On a machine without
internet it rendered nothing, in an application whose premise is offline
operation.

Three.js now ships inside the build (MIT licence; the licence text sits
beside it in `assets/vendor`), the page references the local copy, and the
scene renders in a tab next to the 2D view rather than in another
application. Drag to rotate, scroll to zoom, click a compartment.

Both views are generated from the same atlas, so they cannot drift. The
third dimension is a `z` on each shape; a shape that sets none sits in the
mid-plane, which keeps every existing 2D shape valid.

Clicks come back as a document title change rather than through a
QWebChannel. That looks like a trick and is the robust choice: a channel
needs its transport injected before the page's scripts run, which is
fragile from a file URL in a frozen build, while a title change is an
ordinary Qt signal. Export writes a standalone page with the library
inlined, so the file opens on a machine that does not have this
application.

If the web engine is absent from a build, the tab says so and points at
the 2D view instead of showing an empty rectangle.

## Strain engineering, synthetic biology, metabolic engineering

A new module and a Research Hub tab covering the design questions rather
than the simulation:

- **24 host chassis** — E. coli (BL21(DE3), pLysS, Rosetta, SHuffle,
  Origami, C41/C43, MG1655, DH5-alpha, Nissle), B. subtilis 168 and WB800,
  C. glutamicum, P. putida, S. cerevisiae BY4741 and CEN.PK, K. phaffii,
  Y. lipolytica, A. niger, Synechocystis, CHO-K1 and DG44, HEK293F,
  Expi293F, Sf9. Each with what it is for, the genotype features that
  change a design, and the catch.
- **37 genetic parts** — promoters, origins, markers, terminators, tags and
  signal peptides, each with its induction, strength and failure mode.
- **13 biosynthetic routes** — mevalonate and MEP isoprenoids, fatty-acid
  chemicals, shikimate aromatics, lysine, glutamate, PHB, 1,4-butanediol,
  n-butanol, succinate, citrate, beta-lactams, monoclonal antibodies. Each
  with its precursor node, committed steps and the bottleneck usually
  reported.

### The compatibility check is the point

Most expression failures are not subtle, and each is a rule that can be
checked before anyone orders DNA. `check_design` separates blocks from
warnings:

- a T7 promoter in DH5-alpha — **blocked**, with the reason and the fix;
- a chloramphenicol marker in BL21(DE3) pLysS, whose own plasmid already
  uses it — **blocked**;
- ampicillin selection at fermenter scale — **warned**, because secreted
  beta-lactamase clears the antibiotic and plasmid-free cells take over;
- a constitutive promoter with a toxic product — **blocked**; a leaky one
  such as T7 or tac — **warned**, with araBAD or pLysS as the alternative;
- AOX1 means methanol, a two-phase feed and explosion-rated equipment;
  GAL1 means glucose must go first.

A clean result is reported as "no rule fired", not as a guarantee: codon
usage, mRNA structure and the specific product's folding are not modelled,
and the result says so.

`design_pathway` refuses a target it does not hold rather than generating
one, and lists what it does hold. An invented route to a molecule nobody
has made would be indistinguishable from a real one.

## Dialogs no longer take their colours from Windows

Carried from the report in this session: neither stylesheet had a rule for
`QDialog`, `QGroupBox`, `QCheckBox`, `QRadioButton` or a plain `QLabel`, so
those painted from the palette — and Windows in dark mode hands a new
top-level window the platform's dark palette. Both sheets colour them
explicitly now.

The test renders each window under two opposite hostile palettes and
requires identical images: if the stylesheet controls appearance, the
palette cannot change a pixel. A parity test between the two sheets found
four more gaps immediately — `QStackedWidget`, `QTextEdit` and `QScrollBar`
styled in light only, `QStatusBar` in dark only.

## Verification

3,480 tests pass, 4 skipped. New here: every chassis and part checked for a
specific caution, every compatibility rule checked by making it fire and by
confirming it stays quiet when it should, every route's hosts checked
against the chassis catalogue, the refusal to invent a route, and the 3D
scene's freedom from any remote reference.
