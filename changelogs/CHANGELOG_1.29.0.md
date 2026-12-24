# BIOINTELLIGENCE 1.29.0 — Staged-precision docking, and an audit

## The SP-versus-XP question, answered honestly

SP and XP are the two precision modes of **Glide**, commercial software from
Schrödinger. Glide cannot be bundled here, reimplemented from its papers, or
shipped inside this application, so "adding SP and XP docking" is not
something this project can do.

What the published comparison actually says:

- The modes are a funnel, not alternatives. HTVS docks at roughly 2 seconds a
  compound, SP at roughly 10, XP at roughly 2 minutes, with XP using
  anchor-and-grow sampling and a different scoring function.
- XP reports roughly an order of magnitude better enrichment than SP
  (Friesner et al. 2006, doi:10.1021/jm051256o) — a comparison internal to
  Glide.
- On pose accuracy the gap is small. Schrödinger's own 2024 benchmark over 765
  self-docking cases: SP 82.3% within 2 Å at 27 s per ligand; XP 84.1% at
  158 s.

So XP is not simply better. It buys enrichment at several times the cost and
buys very little pose accuracy. The part that transfers to any docking engine
is the practice: screen cheaply, refine the survivors.

## Added — staged-precision docking (`core_dock_staged.py`)

- A **Staged precision** tab on the Molecular Docking page, next to Dock.
  Paste a ligand set as `name = SMILES` lines, set the fraction to carry
  forward, and run.
- The screen uses few conformers, few restarts and a coarse grid; the
  refinement uses many of each and a fine grid, and the kept poses are
  rescored exactly so the reported numbers carry no grid error. Both stages
  use the same scoring function: the second searches harder, it does not score
  differently. The report says so, because that is the part of the Glide
  SP-to-XP step this cannot reproduce.
- Measured on the example pocket with six ligands: refining one ligand cost
  6.3 times screening one, which is close to the ratio Glide's own figures
  give between SP and XP.

### What the report measures, and why

A funnel's dangerous failure is silent. The cheap stage throws away the best
ligand, the expensive stage scores what is left very carefully, and the output
looks exactly as it would have if nothing had been lost. So every run reports:

- how far the refinement moved the order of the ligands the screen let
  through (Spearman's rho), with a note that this says nothing about the
  ligands the screen rejected, because those were never refined;
- what the funnel cost and saved, in seconds per ligand at each stage;
- and, when **"Also dock every ligand at the refinement settings"** is ticked,
  how many of the best ligands the screen discarded — named. That option
  undoes the saving the funnel exists to make, and it is the only way to find
  out what the cheap stage costs on a particular target. Worth doing once when
  setting up a screen.

Without that check the report says the loss is unknown, and that it is not
zero merely because none are listed.

- Ligands that fail are reported with the reason, not dropped from the table.
- Every run is recorded in the project history with its stage settings.
- Results export as CSV.

## Added — architecture and functionality audit

`docs/ARCHITECTURE_AND_FUNCTIONALITY_AUDIT.md`, written against the master
prompt's section 21. It records what exists (32 pages, 117 core modules, 135
test files), what is verified and how, and — at more length — what is not:

- nothing has been run on Windows, which is the shipping target;
- every external program is absent from the development environment, so those
  code paths are tested against recorded responses or not at all;
- every network API is blocked, so no connector has made a live call;
- ensemble docking has never run with real Vina output;
- molecular dynamics is readiness-checked, not run.

It also records that the folder layout in the master prompt
(`services/`, `workers/`, `models/` and the rest) does not exist, explains
that the separation those folders describe already holds in the flat `core_*`
and `mod_*` split, and argues for moving modules incrementally rather than in
one mechanical commit. The genuinely missing pieces — one analysis manifest,
a workflow engine, cancellation, an external-tool registry — are in the plan
rather than in the folder names.

A defect found during the audit: the environment report calls Open Babel
missing when only its command-line tool is absent, while the Python binding it
actually uses is installed.

## Scientific limitations

- A funnel can only refine what the screen let through.
- The stage settings are defaults chosen for a ten-to-one cost ratio, not
  optima measured on any target.
- Both stages share one scoring function, so a ligand that function scores
  badly is not rescued by searching harder.
- It remains docking: a score is not a binding affinity, and nothing here says
  whether binding inhibits, activates or does nothing.
