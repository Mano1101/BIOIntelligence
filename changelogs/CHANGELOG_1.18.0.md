# BIOINTELLIGENCE 1.18.0

This release answers the fourteen problems reported against 1.16.0. Seven were
fixed in 1.16.0 itself; the remaining seven are below, with what was actually
built and what was verified rather than assumed.

## Three installers, and the data arrives with them

There are now three installers, built from one script:

| Installer | Reference data | Profile |
| --- | --- | --- |
| `BIOINTELLIGENCE_Setup_1.18.0_Essential.exe` | about 1.6 GB | `essential` |
| `BIOINTELLIGENCE_Setup_1.18.0_Research.exe` | about 21 GB | `research` |
| `BIOINTELLIGENCE_Setup_1.18.0_Complete.exe` | about 70 GB | `complete` |

The application in all three is identical. They differ in one thing: which set
of source files is downloaded while installing.

* The installer asks **twice** where things go — once for the application, and
  separately for the disk the reference data goes on, so the data can live on
  another drive.
* The data then downloads **during installation**, not from a button someone
  has to find afterwards. A file already on the disk with the right size is
  skipped; a half-finished one resumes from where it stopped. Running the
  installer again is therefore safe and does not start over.
* Free space is checked before anything is written. If the disk is too small
  the installation still completes and says so, rather than filling the drive.
* The chosen folder, profile and edition are recorded, and the application
  opens **Research Hub → Data packs** on that folder. Moving up an edition
  later downloads only the difference.
* Uninstalling asks before deleting the data, because it can be tens of
  gigabytes and was downloaded over someone's connection once already.

The very large archives — the full PDB (about 1.4 TB), BLAST `nt`, TrEMBL —
are in no edition. They are read from their own sites when a page needs one.

New: `biointel/install_data.py`, the command line the installer calls.

## A page for molecular docking, and two ways to put a pose under pressure

Docking used to be one form inside the Discovery Lab that did nothing at all
unless AutoDock Vina happened to be installed. It is now a page of its own
with a search that runs on this computer and needs no external program.

* **Dock** — receptor from a PDB file or from the Structure page; ligand as
  SMILES or a file. The box can cover the whole protein, or be centred on a
  co-crystallised ligand the page finds for you. Conformers come from RDKit;
  each is placed by Powell search from random starts on a pre-computed grid of
  the published AutoDock Vina scoring function.
* **Pose stability** — push the pose and re-optimise it, many times. A pose
  that returns from most pushes sits in a sharp minimum; one that wanders, or
  that finds a better score, was not at the bottom, and the page says so.
* **Live simulation** — Metropolis Monte Carlo on the pose at a temperature,
  with the score and the displacement plotted as it runs. Frames can be saved
  as a multi-model PDB.
* **AutoDock Vina** — the runner that used to be on the Discovery Lab, moved
  here with PDBQT preparation, so docking is in one place. Nothing installs
  Vina; the Dock tab does not need it.

What was verified, not assumed:

* The grid agrees with the direct pairwise sum, and the gap falls as the
  spacing² — which is what trilinear interpolation error does and what a bug
  would not. The poses that are kept are rescored exactly, so no reported
  number carries grid error.
* A ligand hidden inside a pocket built around it comes back **ranked first,
  0.46 Å RMSD** from where it was hidden.
* The five scoring terms are tested against the published definitions at
  their break points.

What it does not do, stated on the page and in every result: it is an
independent implementation of that scoring function, not Vina, and has not
been benchmarked against Vina's output or against measured affinities. The
score ranks poses; it is not a binding free energy. The receptor is rigid,
each conformer is rigid, water is excluded unless kept. Neither simulation is
molecular dynamics — steps are not time, and nothing reported is a rate or a
residence time. Every result carries the paper the function comes from.

## Simulations you can watch

* The **Simulation** page draws the curve as it integrates, in 24 pieces, and
  can be stopped part way.
* What is kept is **not** the streamed preview. When the run finishes the
  whole interval is integrated once more in a single unbroken pass, and that
  is the curve that is stored — verified identical to a plain solve, to the
  last bit, for every preset. Restarting the solver at segment boundaries
  drifts the phase of an oscillating model by enough to see, which is why the
  preview is thrown away. A checkbox turns the second pass off for anyone who
  would rather have the speed, and the page then says the curve is the
  streamed one.
* **Cell Stimulation → "Watch a generic time course"** hands the planned time
  points to the Simulation page. The model it loads is generic and labelled as
  such: there are no fitted parameters in this application for any particular
  cell or stimulus, and inventing some would produce a plausible curve that
  means nothing.

## Example data on every page

One button in the header: **Load example data**. It fills whichever page is
open with an example that page can run — 27 pages, nothing left out. The
examples are generated, not shipped: a count matrix with a real difference in
it, a qPCR table, a standard curve with the ideal slope, a gel photograph
drawn from known sizes, a synthetic contig with a guide and one near-match, a
synthetic pocket shaped around the example ligand.

Every example says it is synthetic, and the synthetic structures carry
`NOT AN EXPERIMENTAL OR PREDICTED STRUCTURE` and `NO BIOLOGICAL MEANING` in
their own headers so they cannot be mistaken for data if they are saved.

The examples go through each page's real loader rather than a copy of it:
twenty file-opening methods now accept a path as well as opening a dialog.

Verified: the gel example reads back within 5% of the sizes it was drawn from;
the model example parses and runs; the pocket example docks to a negative
score.

## One home for each job

Options that existed in two places now exist in one. Where something moved,
the old place says where it went and takes you there.

* **qPCR ΔΔCt** — was on both Lab Assays and Transcriptomics. Transcriptomics
  keeps it: that version corrects for amplification efficiency, puts the
  statistics on ΔCt rather than on fold change, and plots the result. The
  three ΔΔCt implementations in the core were checked against each other and
  agree exactly; they are kept for their different output shapes.
* **Perturbation** — the Simulation page had two tabs, "Perturbation &
  signalling" and "Molecular perturbation", running the same comparison and
  differing only in how the intervention was entered. One tab now, with a
  switch between entering model elements and entering a biological target.
* **Docking** — removed from the Discovery Lab, which now points at the new
  page.
* **Virtual cell** — the Research Hub ran a fixed three-species ODE behind a
  form, and wrote a 3D cell out as an HTML file. The model is now a Simulation
  preset, where it can be edited, perturbed and fitted; verified to reproduce
  the code it replaced to within a thousandth. The 3D cell has been on the
  Cell Viewer page, drawn in the application, since 1.15.0.
* **Experiment design** — the Research Hub planned the same stimulation
  experiment as the Cell Stimulation page from the same inputs. Cell
  Stimulation keeps it, and now also produces the metadata and analysis lists
  that tab produced.
* **Sample size** — two implementations of the same statsmodels call. One now,
  with the other reporting around it; verified to give identical numbers.
* A duplicate in-silico digest in the Structure Lab turned out to be
  unreachable code — no widgets, no caller — and was removed rather than
  given a signpost.

After this pass, the capabilities reachable from more than one page are the
shared utilities only: table loading, CSV writing, column typing. Those are
reuse, not duplication.

## The technique catalogue, and the protocols that were already there

**Twenty-one verified protocols were in the build with nothing pointing at
them.** The catalogue matched a protocol to a technique by comparing their
names, which silently missed every protocol whose title is not the
technique's name: "PCR with a thermostable polymerase" is the protocol for
"Polymerase chain reaction", and nothing in those two strings says so. So the
application told people there was no protocol for PCR, qPCR, SDS-PAGE, Gram
stain and H&E while referenced protocols for all of them sat one module away.

The module that holds the protocols now states which technique each one is
for, and the catalogue reads that. **Techniques at protocol depth: 8 → 29**,
every one carrying a primary reference with a PMID or DOI — Saiki 1988 for
PCR, Livak & Schmittgen 2001 for ΔΔCt, Laemmli 1970 for SDS-PAGE, Birnboim &
Doly 1979 for plasmid prep, Chomczynski & Sacchi 1987 for TRIzol, Gibson 2009,
Turkevich 1951, Stöber 1968, Hummers 1958, Bangham 1965 and the rest.

**Chemistry and nanomaterials: a category that did not exist.** Twenty-one
entries, sixteen of them arriving at protocol depth because their protocols
were among the unlinked ones: RNA extraction, plasmid prep, Gibson assembly,
liposome preparation, citrate gold, Stöber silica, Hummers graphene oxide,
CuAAC click, EDC/NHS coupling, NHS-ester crosslinking, SPDP conjugation,
thiol–gold conjugation, flash chromatography, Swern oxidation, Suzuki–Miyaura
and Sonogashira.

**The characterisation methods that were missing:** powder XRD,
thermogravimetric analysis, ICP-MS, BET surface area and UV–visible
spectroscopy. DLS, zeta potential, TEM, SEM, FTIR, Raman, AFM and DSC were
already there. An NMR entry was *not* added, because one already existed —
adding a second would have been the duplication this release removes; the
existing entry gained the aliases people search for instead.

**Techniques: 194 → 215.**

## Conflict detection was looking straight at contradictions and reporting none

Two faults, both silent:

* The relation-polarity table held only noun forms. A record saying
  "activates" carried no sign, so it could not contradict one saying
  "inhibits". The table now covers the verb, noun and phrase forms the
  different feeds actually use — activates/activation/upregulates/induces/
  promotes/agonist against inhibits/inhibition/represses/suppresses/
  antagonist, and others.
* The pair key read a record's `source` field as the upstream entity. In most
  feeds that field names the *database*, so records were grouped by database
  and two databases reporting opposite signs for one pair were never
  compared. Records are now keyed on the entities, with the database names
  excluded — and `source` is still read as an entity for the feeds that do
  use it that way.

A worked case — BioGRID and IntAct saying TP53 activates CDKN1A, SIGNOR
saying it inhibits — reported no conflict before and reports one now, with
the counts on each side and a warning to check species, cell type, stimulus,
time and assay before reading anything into it.

## Research connectors: 5 → 8

Ensembl (gene lookup), STRING (interaction partners) and Open Targets
(target–disease associations, resolving a symbol through Ensembl first) join
NCBI Gene, UniProt, Europe PMC, Reactome and ChEMBL. Each endpoint was
checked against that service's own documentation as it was written.

Each connector now also declares whether it needs a key, its rate limit and
its licence, so a run can say why a source was skipped. No connector in this
build needs a key: a source requiring one the user does not have would fail
on every run, so those are left out until the key is asked for.

A STRING combined score mixes predicted and experimental channels, so the
grade is taken from the experimental channel alone — a text-mining score is
not laundered into experimental support.

**Not verified:** none of these endpoints is reachable from the machine this
was built on, whose network reaches package registries only. The parsing is
tested against recorded responses; the first live call happens on your
machine. A connector that fails returns nothing and the run reports the
source as unavailable.

## Also

* Version numbers across the application, the installers, the user agents and
  the documentation are consistent — the three tests that enforce that caught
  this release's bump, which is what they are for.
* **4,089 tests pass, 4 skipped, none failing** (3,894 before this release).
