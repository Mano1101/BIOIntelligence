# Scientific validation

What has been checked, against what, and what the check proves. Everything
here was run; nothing is asserted from reading the code. Where a claim has no
evidence it is in `KNOWN_LIMITATIONS.md` instead, not here.

A test that only shows the code ran is not validation. The entries below each
name a reference the result was compared against: a published number, an
independently written tool, a geometry constructed so the answer is known
before the code sees it, or a mathematical property that a correct
implementation must have and a plausible-looking wrong one will not.

---

## Docking — the scoring function

**Reference:** Trott & Olson 2010, doi:10.1002/jcc.21334.

| Check | Result |
| --- | --- |
| Self-docking recovery: redock a ligand into the structure it came from | 0.46 Å from the original, ranked first |
| Grid convergence: interpolation error against grid spacing | Error falls as spacing², which is what a correct trilinear grid does |

The second check is the one that distinguishes a working grid from a bug. A
wrong grid still returns numbers and still ranks poses; it does not converge
quadratically. Kept poses are additionally rescored exactly, pairwise, so the
numbers the user sees carry no grid error at all.

**What it does not prove:** that a score corresponds to a measured binding
affinity. It does not, and the application says so wherever a score appears.

---

## Superposition across receptor conformations

**Reference:** the mathematical property itself — a rigid motion must not
change an internal energy.

| Check | Result |
| --- | --- |
| A shape translated 9–12 Å, then superposed back | 0.000 Å RMSD |
| Its score after superposition | within 0.006 kcal/mol of the original |
| A deliberately squeezed conformer | scores 1.6 kcal/mol worse, ligand shifts 5.7 Å |

This matters because one docking box over models in different coordinate
frames is a different pocket in each, and nothing in the output would say so.
The failure it guards against is silent.

---

## Interaction chemistry

**Reference:** a complex built on purpose. Residue coordinates are real,
taken from the 1UBQ crystal structure so bond lengths and angles are
physical; each residue was then placed as a rigid body at a chosen distance
and orientation from the ligand. The right answer is therefore known before
the detector runs.

| Built | Detected |
| --- | --- |
| PHE45 ring stacked parallel at 3.70 Å | π-stacking, 3.70 Å, 0.0° interplanar, 0.0 Å offset |
| ASP21 carboxylate 3.80 Å from the amidinium | salt bridge, 3.80 Å |
| SER65 hydroxyl 2.90 Å from an amidinium nitrogen | hydrogen bond, 2.90 Å, H···A 1.99 Å, D–H···A 153.7° |
| LEU50 side chain 3.80 Å from the ligand methyl | hydrophobic contact, 3.80 Å |

Four built, four found, at the geometry they were built with — **and nothing
else reported.** A detector that finds a fifth interaction in a geometry that
contains four is inventing one, so that is tested too.

**Independent cross-check:** PLIP 3.0.1, a separately written implementation
sharing no code, confirms three of the four residues. The fourth difference
(SER65) is explained: PLIP's own ligand protonation leaves the amidine
neutral where this application protonates it at pH 7.4, which changes whether
that nitrogen donates or accepts. The `agreement()` report names such a
difference rather than hiding it, and calls neither side correct.

**Criteria and their sources:** McDonald & Thornton 1994
(doi:10.1006/jmbi.1994.1334) for hydrogen-bond geometry; Barlow & Thornton
1983 and Salentin et al. 2015 (doi:10.1093/nar/gkv315) for salt bridges,
stacking, hydrophobic contacts, metals and water bridges; Gallivan &
Dougherty 1999 (doi:10.1073/pnas.96.17.9459) for cation–π; Auffinger et al.
2004 (doi:10.1073/pnas.0407607101) for halogen bonds; Grimsley, Scholtz &
Pace 2009 (doi:10.1002/pro.19) for the pKa values.

---

## Ensemble docking intelligence

**Reference:** pose sets arranged so the grouping is known, and the
mathematical property of symmetry-corrected RMSD.

| Check | Result |
| --- | --- |
| Three poses within 0.5 Å across two models, one 7 Å away in a third | Two clusters: 3 poses from 2 models, and 1 from 1 |
| A toluene ring flipped 180° about its own C2 axis | 1.83 Å without symmetry correction, 0.03 Å with it |
| Six poses each 1.5 Å from the next, spanning 7.5 Å | More than one cluster — average linkage does not chain |
| Two conformations whose best scores differ by 0.3 kcal/mol | Reported as not distinguished, not as first and second |

The ring-flip check matters because without symmetry correction the same pose
reads as a different one and a cluster splits in two. The chaining check
matters because single-linkage clustering would merge a string of poses into
one "binding mode" spanning far more than the cutoff.

---

## SynthID Bio watermark reading

**Reference:** the three mean g-values Google DeepMind publishes in its own
test (`test_compute_g_values.py`), at `ngram_len=4` with 25 keys set to zero.

| Sequence | Published | This application |
| --- | --- | --- |
| test_seq_1 | 0.7286 | 0.7286 |
| test_seq_2 | 0.7714 | 0.7714 |
| test_seq_3_multichain | 0.5512 | 0.5512 |

Exact, to four decimal places. This was the condition for shipping the
feature: the detector is a NumPy reimplementation so the application need not
carry PyTorch and JAX, and a hash that is one detail different returns a
plausible number for every input and never announces that it is wrong.

Two further checks: scored with the wrong keys, the same watermarked
sequences fall back to chance (0.42–0.49), which is the mechanism working as
designed and also the reason a score at chance proves nothing; and a random
4,000-residue sequence sits at chance within sampling error.

---

## qPCR relative quantification

**Reference:** Livak & Schmittgen 2001, and the project's own three
independent implementations of ΔΔCt, which were checked against each other
before being consolidated into one.

---

## Staged-precision docking

**Reference:** pose sets with known scores driven through a stand-in engine,
so the funnel's arithmetic is tested apart from the docking.

| Check | Result |
| --- | --- |
| The cut carries the right ligands | The best 25%, floored at three |
| A ligand the screen ranks last but the refinement ranks first | Named in the report as discarded, with recovery 0.0 |
| Without the full check | The report says the loss is unknown, and that it is not zero merely because none are listed |
| Measured cost ratio on the example pocket | Refining one ligand cost 6.3× screening one |

The second row is the point of the feature. A funnel's dangerous failure is
silent, and the report is built to expose it rather than to look good.

---

## Interface

| Check | Result |
| --- | --- |
| An edit to one widget in a page file | Lands on that widget and on no other |
| All 32 shipped page files applied at startup | Every key resolves; zero unmatched names |
| A stylesheet that will not parse | The application starts; the built-in stylesheet is used |
| A page file that is not valid XML | The shipped page stays on screen; the problem is reported |
| Every page at 1280×720 and 1366×768 | No application control squashed below its minimum |

---

## The test suite

4,320 tests, 136 files. The verification run for this release:
**4,316 passed, 4 skipped, 0 failed**, in 38 minutes 31 seconds.

One honest caveat about that run: the process aborts inside the C allocator
near the end of a full single-process run, because roughly 210 MB is not
released per Qt window and hundreds are built in one process. It was measured
with and without the editable interface files to confirm those are not the
cause (839/1048/1259 MB over three windows with them, 836/1044/1253 MB
without). Every test passes; the suite needs splitting across processes, and
that is in the roadmap. The application builds one window per process and is
not affected.

---

## What is not validated here

Deliberately not listed above, because there is no evidence for it:
anything on Windows, any external engine actually running, any live network
call, any molecular dynamics production run, and any comparison of a
computed result against an experiment. `KNOWN_LIMITATIONS.md` holds the full
list.
