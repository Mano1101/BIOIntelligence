# Live Cell View — the interactive cell knowledge explorer

Live Cell View lives inside the **Cell Viewer** page, as two extra tabs beside
the drawing that was already there:

| Tab | What it answers |
|---|---|
| **Find a protein** | Where does this protein live, according to which database, on what evidence? |
| **Particle scenario** | If a foreign particle meets a cell, which routes could it take, and what proteins are at each step? |

It was put here rather than on a page of its own because the Cell Viewer
already draws a clickable cell from a 40-compartment atlas with GO Cellular
Component identifiers. A lookup result only has to light the compartments up.

---

## 1. Find a protein

### What you can type

| Input | Example | What the app does |
|---|---|---|
| UniProt accession | `P00533` | Fetches that entry from the UniProt REST API |
| Gene symbol | `EGFR` | Searches **reviewed human** entries only, then fetches the match |
| Protein name | `Epidermal growth factor receptor` | Same search path |
| Ensembl gene | `ENSG00000146648` | Offers the databases that use that identifier |
| PDB ID | `1M17` | Recognised, and you are told it is a structure, not a protein entry |
| Database URL | `https://www.uniprot.org/uniprotkb/P00533/entry` | **The page is never downloaded.** The identifier is read out of the link and the official API is asked instead |
| CSV / TSV of identifiers | a differential-expression table | Counts placements per compartment as an overlay |

A pasted FASTA header is read for an accession if it carries one. A bare
sequence is not searched: this build does not run a similarity search from
this tab, and it says so rather than guessing which protein you meant.

### What comes back

A table, one row per recorded location:

```
Compartment            GO ID        Layer       Evidence     Source
Plasma membrane        GO:0005886   membrane    evidence     UniProt
Endoplasmic reticulum  GO:0005783   organelle   PREDICTED    UniProt
```

and the matching compartments light up on the cell drawing — **all of them at
once**. A protein recorded in four places is shown in four places; lighting
one would make the answer look narrower than the evidence is.

### How evidence is labelled

The badge is read from the entry's ECO evidence codes, not guessed:

| ECO code | Shown as |
|---|---|
| ECO:0000269, ECO:0000314, ECO:0000353 … | `evidence` (experimental) |
| ECO:0000250, ECO:0000255 (curated by similarity) | `PREDICTED` (curated) |
| ECO:0000256, ECO:0000259, ECO:0007829 (automatic) | `PREDICTED` (machine) |
| none stated, or a code this build does not know | `PREDICTED` (unstated/unknown) |

An unknown code is never promoted to experimental. Guessing in either
direction would either dress a prediction as a measurement or bury a real one.

### Things it deliberately does not do

- **It does not merge sources.** If UniProt says plasma membrane and the Human
  Protein Atlas says nucleus, both are listed, with the source named. A merged
  answer would hide the question.
- **It does not place a location it does not recognise.** An unmatched string
  is reported in the status line (`1 location(s) this build does not
  recognise`), not rounded to the nearest compartment it knows.
- **A failed lookup is not an empty result.** If the request fails, the status
  says so explicitly: *"not evidence the protein has no recorded location."*
- **An unreviewed (TrEMBL) entry is flagged** as largely automatic annotation.

---

## 2. Particle scenario

Describe a particle — kind, size in nm, surface charge, coating, and the cell
it meets — and the tab builds the routes it **could** take, each as a sequence
of stages with the proteins involved, the conditions, the uncertainty and the
citation.

Every report is headed:

> **CONCEPTUAL ROUTE** — the actual fate depends on particle properties, the
> corona acquired in the medium, the cell type and its state, the dose and the
> time. Nothing here is a prediction for this particle.

That is the honest description of what it is: a guided walk through published
cell biology, not a model of this particle's fate. Specifically:

- More than one route is offered when more than one is plausible, because a
  cell has more than one entry mechanism available at once.
- A large particle at a non-phagocyte says so instead of engulfing it. The
  ~500 nm phagocytosis boundary is a **convention**, not a threshold the cell
  enforces.
- **Endosomal escape is marked HYPOTHESIS** and described as contested, because
  it is.
- *No detectable effect* is among the listed outcomes. A walkthrough that
  always ends in an effect would be a sales pitch.
- The protein corona is raised at the first stage for any synthetic particle:
  the cell does not meet the particle you made, it meets what adsorbed onto it.
- Unspecified fields are named in the report rather than filled with defaults.

---

## 3. Data sources

Only these hosts are contacted. Anything else is refused by the allowlist with
a message naming what is supported.

| Source | Used for | Licence |
|---|---|---|
| UniProt (rest.uniprot.org) | protein entries, locations, evidence codes | CC BY 4.0 |
| Ensembl | gene identifiers | Apache 2.0 / no restriction on data |
| RCSB PDB | structures | CC0 1.0 |
| AlphaFold DB (EBI) | predicted structures | CC BY 4.0 |
| Reactome | pathways | CC0 1.0 |
| Gene Ontology / QuickGO | compartment vocabulary | CC BY 4.0 |
| STRING | interaction partners (outward link) | CC BY 4.0 |
| Open Targets | target–disease evidence (outward link) | CC0 1.0 |
| ChEMBL | bioactivity (outward link) | CC BY-SA 3.0 |
| Human Protein Atlas | tissue/cell localisation (outward link) | CC BY-SA 3.0 |
| InterPro | domains (outward link) | CC0 1.0 |
| PubMed / Europe PMC | literature | per-record |
| GEO, IDR, Cellosaurus | datasets, images, cell lines | per-record |

Licences are as published by each resource at the time of writing; check the
source before redistributing anything derived from it.

### Security rules the handler follows

- HTTPS only; `ftp://`, `file://` and `javascript:` are refused.
- The host must match the allowlist exactly. An unknown host is **never**
  contacted, whatever the path looks like.
- The page is never scraped where an API exists, and HTML is never parsed.
- Nothing downloaded is executed, imported or written as code.
- Timeouts and a descriptive User-Agent on every request.
- Raw responses are cached under `cell_view_cache/` with the URL, HTTP status,
  retrieval timestamp and a SHA-256 of the body. Parsed output is stored
  separately from the raw response.
- **Offline mode** reads the cache only, and labels every answer with the date
  it was cached.

---

## 4. What this is not

- Not a measurement in your own cells. It is what the databases record, for
  the organisms and cell types those studies used.
- Not a localisation predictor. If no database records a location, none is
  invented.
- Not an enrichment test. The CSV overlay counts placements, and a protein in
  four compartments contributes four. Use a proper enrichment tool for
  statistics.
- Not a toxicity, pathogenicity or efficacy assessment of any particle.
