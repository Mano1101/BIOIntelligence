# Categorisation audit — what is where now, and where it should be

Written before any UI work, because the navigation cannot be redesigned around
a structure that is wrong. Counts are read from the running application, not
from a design document.

---

## 1. What exists today

**5 scientific categories · 28 modules · 171 sub-tabs** (plus 3 ungrouped
pages and 3 utilities, 34 pages in all).

| Category | Modules | Sub-tabs |
|---|---:|---:|
| Molecular Analysis | 9 | 70 |
| Structure & Dynamics | 4 | 24 |
| Omics Analysis | 5 | 24 |
| Imaging & Experimental | 3 | 19 |
| Simulation & Discovery | 7 | 31 |

The imbalance is the first signal: **Molecular Analysis holds 41% of the
sub-tabs**, and one module inside it (Research Hub) holds 14 on its own.

---

## 2. The mismatches, named

### 2.1 Two junk drawers

**Research Hub (14 tabs, in Molecular Analysis)** is not molecular analysis.
Its tabs belong in six different places:

| Tab | Where it actually belongs |
|---|---|
| Digital Twin Cell, Virtual cell | Modelling & Simulation |
| Universal search, Cross-dataset explorer, Knowledge graph, Deep research | Research & Knowledge |
| Gene intelligence | Omics |
| Antibody lab | Molecular Biology |
| Strain engineering | Molecular Biology |
| Experiment design | **duplicate** — there is already an Experimental Design page |
| Data packs | **duplicate** — there is already a Packages page |
| Techniques, Compute & tools, Advanced engines | Utilities / Settings |

**Discovery Lab (5 tabs, in Simulation & Discovery)** is the same problem
smaller. Every one of its tabs is a pointer to a page that already exists:
Molecular docking, Proteomics / PTMs, Single-cell, Virtual cell & reverse
design, External pipelines.

Neither module is a subject. Both are lists of links wearing the costume of a
module, and both should be dissolved into the pages they point at.

### 2.2 Modules filed under the wrong category

| Module | Now in | Should be in | Why |
|---|---|---|---|
| Molecular Docking | Molecular Analysis | Chemistry & Drug Discovery | Docking is a ligand–structure method, not sequence work |
| Chemistry | Molecular Analysis | Chemistry & Drug Discovery | Small-molecule properties are not molecular biology |
| Cell Viewer | Molecular Analysis | Cell Biology | It is a cell model with compartments |
| Expression | Omics Analysis | Omics — but merge with Transcriptomics | It is reference expression atlases, a sub-topic |
| Lab Assays | Imaging & Experimental | Bench & Assays | Standard curves and Westerns are not imaging |
| Flow Cytometry | Imaging & Experimental | Bench & Assays | Not microscopy |
| Experimental Design | Simulation & Discovery | Study Design & Statistics | Power and test choice are not simulation |
| Literature | Simulation & Discovery | Research & Knowledge | Not a simulation |
| Experiment AI, BiOmni AI | Simulation & Discovery | Research & Knowledge | Assistants, not simulations |

### 2.3 The same subject in several places

Found by comparing every tab name across every page:

| Subject | Appears as |
|---|---|
| **qPCR ΔΔCt** | Transcriptomics → qPCR (ΔΔCt) · Lab Assays → qPCR ΔΔCt · Molecular Biology → PCR & qPCR |
| **Primers** | Sequence Analysis → Primers, PCR & cloning · Molecular Biology → Primer design · Transcriptomics → Primer efficiency |
| **CRISPR** | Sequence Analysis → CRISPR guides · Molecular Biology → CRISPR off-target |
| **Variants** | Variants & Domains → Variant effect (VEP) · Genome Variants → Call variants |
| **Protein domains** | Variants & Domains → Protein domains (InterPro) · Protein Analysis → Domains & PTMs |
| **PTMs** | Protein Analysis · Proteomics (×3) · Discovery Lab |
| **Single-cell** | Transcriptomics → Single-cell & spatial · Discovery Lab → Single-cell |
| **Virtual cell** | Research Hub → Virtual cell · Discovery Lab → Virtual cell & reverse design |
| **Sequence** | Structure → Sequence · Molecular Biology → Sequence · (and the whole Sequence Analysis page) |

A user looking for qPCR has three places to try and no way to know which one
is meant. That is the "mismatch" in one sentence.

### 2.4 Two pages that are one subject

**Variants & Domains** (5 tabs) and **Genome Variants** (3 tabs) both do
variant work, and "Domains" sits inside the first for no reason — domains are
protein, not variants. Split and merge: variants into one page, domains into
Protein Analysis.

### 2.5 Naming that does not line up

* "Simulation" / "Simulations" / "Cell Stimulation" — three similar names,
  and *Stimulation* vs *Simulation* differ by one letter in a sidebar.
* "Variants & Domains" vs "Genome Variants".
* "Expression" as a page, while expression also means the Transcriptomics
  result and "CDS & expression" in Molecular Biology.
* Four separate tabs called "How to read these", two called "Properties",
  two called "Summary", two called "What this cannot do".

### 2.6 Rows that are too long to read

12 tabs (Sequence Analysis), 14 (Research Hub), 10 (Molecular Biology),
10 (Imaging), 9 (Molecular Docking). A tab row stops working past about six.
This is the structural reason for the cramped look, not a styling problem —
restyling a 14-tab row leaves a 14-tab row.

---

## 3. Proposed structure

**8 categories · 30 modules · ~165 techniques**, with nothing in two places.

| # | Category | Modules |
|---|---|---|
| 1 | **Sequence & Genome** | Sequence Analysis · Alignment & Phylogeny · Variants · Genome Pipelines |
| 2 | **Molecular Biology** | Primer & PCR Design · Cloning & Assembly · CRISPR · Gel & Electrophoresis · Peptides · Strain Engineering · Antibody Lab |
| 3 | **Protein & Structure** | Protein Analysis · Structure · Structure Lab · Dynamics (MD) |
| 4 | **Chemistry & Drug Discovery** | Compound Properties · Screening & Similarity · Molecular Docking · Interaction Chemistry |
| 5 | **Omics** | Transcriptomics · Single-cell & Spatial · Proteomics · Multi-omics · Expression Atlases · Pathways & Enrichment |
| 6 | **Cell Biology & Imaging** | Cell Viewer · Cell Models & Stimulation · Microscopy · 3D & Neuroscience |
| 7 | **Modelling & Simulation** | ODE Models · Boolean Networks · Perturbation · Virtual Cell |
| 8 | **Design, Stats & Knowledge** | Experimental Design · Statistics · Literature · Knowledge Graph & Search · Experiment AI · BiOmni AI |

Plus a **Workspace** row that is not a science category: Home · Packages ·
Compute & Tools · Build Status · Help.

### What this fixes

* Research Hub and Discovery Lab disappear; their 19 tabs go to the eight
  places that own them.
* Every duplicate above collapses to one home, with the others becoming links
  to it rather than second copies.
* No category holds more than six modules, and no module more than about
  seven techniques — so a tab row is never longer than it can be read.
* Molecular Analysis stops holding 41% of the application.

---

## 4. Navigation this allows

The structure above is what makes the interface you described possible:

```
  [icon row]  Sequence · MolBio · Protein · Chemistry · Omics · Cell · Model · Design
       │
       └── click → the category's techniques LIST, with a picture for each
                   │
                   └── pick one → it opens in the full width of the window
```

One narrow icon row instead of a tall sidebar; the technique list is a
*page*, not a cramped tab strip; and the work area gets the whole window
because the DNA banner is only on the dashboard.

---

## 5. What I need from you before changing code

1. **Does the 8-category split above match how you think about the work?**
   You are the biotechnologist — if Chemistry & Drug Discovery should be two,
   or Molecular Biology should be split into design and bench, say so now
   rather than after it is built.
2. **The duplicates: merge or keep?** My recommendation is one home each,
   with cross-links. Three qPCR calculators that give the same answer are
   three places to maintain and three places to be inconsistent.
3. **The BehavioralTracker font** — which family? It is not recorded
   anywhere I can read, so send the name or BT's stylesheet.
