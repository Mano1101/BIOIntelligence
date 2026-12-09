# BIOINTELLIGENCE 1.11.0

## Merged from the v1.17.0 reference archive
The archive was labelled 1.17.0 but its own `APP_VERSION` read 1.10.0, so this
release continues this line's numbering at 1.11.0 rather than claiming 1.17.

Four engines came across intact, with their tests:

- `core_universal_research` — one query fanned out to NCBI Gene, UniProt,
  Europe PMC, Reactome and ChEMBL, every record keeping its database, record
  id, evidence type and licence.
- `core_gene_intelligence` — one gene symbol to Ensembl, STRING, Reactome,
  ClinVar and GEO, with per-source status so a layer that did not answer shows
  as unavailable rather than being quietly dropped.
- `core_molecular_workbench` — primer design and scoring, qPCR, digital PCR,
  dilutions, reaction mixes, BLAST links.
- `core_molecular_advanced` — nearest-neighbour Tm, primer interaction
  screening, local specificity, gel ladder calibration, Sanger .ab1, qPCR
  fluorescence and RT-qPCR.
- `core_metabolic` — the reference copy is a strict superset of ours (FBA
  validation, flux variability, reaction deletion screen) and replaced it.

None of this was reachable from the interface in the reference build, and that
build was never launched. All of it is now on screen and exercised.

## New: Molecular Biology Workbench page
Nine tabs, reachable from Molecular Analysis.

| Tab | What it does |
|---|---|
| Sequence | Summary, reverse complement, complement, six-frame translation, ORFs |
| Primer design | Pairs from a template; nearest-neighbour Tm, hairpin and dimer screen; product and band size; local specificity against a FASTA; NCBI BLAST and Primer-BLAST |
| PCR & qPCR | Dilutions, reaction mix, predicted Ct from a standard curve, efficiency from slope, curve fitting from CSV, amplification curves, ΔΔCt |
| Digital PCR | Poisson copy number, partition quality |
| Gel | Automatic lane and band detection from a photograph, sizing against the ladder on the same gel |
| Cloning | Site map, digestion with real cut offsets, ligation compatibility |
| Assembly | Gibson and Golden Gate, with primer design for Gibson |
| CDS & expression | Frame checking, transcript-aware variant consequence, expression flags |
| CRISPR off-target | Exhaustive mismatch search against a reference you supply |

## New engines written for this release
- **`core_cloning`** — 38 enzymes with published recognition sites and cut
  offsets, including five type IIS. Real 5′ and 3′ overhangs, circular
  templates, ligation compatibility. HindIII and SacI both leave AGCT and are
  deliberately *not* compatible: one is a 5′ overhang, one a 3′. Gibson
  assembly by terminal homology with per-junction reporting and overlap Tm
  warnings; Golden Gate with fusion-site uniqueness, palindrome and
  domestication checks.
- **`core_crispr_offtarget`** — pigeonhole k-mer index, verified against brute
  force on randomised targets at 0–5 mismatches: identical counts every time.
  300 kb in about 0.2 s. Reports mismatch count, positions and seed
  mismatches, and says plainly that it applies no CFD or MIT score and models
  no bulges.
- **`core_expression_predict`** — CDS validation, transcript-aware variant
  consequence with HGVS, and heterologous-expression flags (rare-codon
  clusters tied to Rosetta's pRARE, cysteine count tied to SHuffle/Origami,
  GRAVY, GC, internal Shine–Dalgarno). No yield is predicted, and the result
  says why not.
- **`core_gel`** — Otsu lane finding, per-lane band peaks with a dual noise and
  relative-intensity threshold, semi-log sizing against the ladder. On a
  synthetic gel with known sizes every band came back within 2%.

## Research Hub
Two new tabs: **Deep research** and **Gene intelligence**, both with an
offline switch that returns only what is cached and labels it as such.

## Fixed
- Combo boxes sorted for reading were defaulting to whatever sorted first: the
  off-target tab opened on CjCas9 and the assembly tab on AarI, so a scan
  silently used the wrong PAM. Both now open on the intended default, with
  tests.

## Tests
3,677 passed, 4 skipped (was 3,516). 161 new tests.
