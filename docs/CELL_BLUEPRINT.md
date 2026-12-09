# Cell blueprint — species × cell type, assembled from live resources

The **Cell blueprint** tab in the Cell Viewer. Pick an organism and a cell
type, and the cell is laid out compartment by compartment; open a compartment
and its proteins are fetched then, not before.

Nothing is mirrored onto your machine. What is stored locally is a species
registry, the compartment atlas, and a time-limited cache of answers to
questions you actually asked.

---

## 1. The four tiers

Every value in this tab carries one, and the badge is text rather than colour
so it survives a print-out and a colour-blind reader.

| Badge | Means | Where it comes from |
|---|---|---|
| **A MEASURED** | An experiment in this organism, in cells annotated as this cell type | CELLxGENE Census |
| **B CURATED** | Recorded in a database for this organism | UniProt, GO, Reactome, HPA |
| **C INFERRED** | Transferred from another organism by orthology, or predicted | Ensembl Compara, AlphaFold |
| **D UNAVAILABLE** | No resource in this build holds it | — |

A tier says **where a fact came from, not how strong it is.** A measurement in
one cell line can be weaker evidence than a careful curation; these are not
ranked by confidence.

The rule the code enforces, in one place (`core_tiers.classify`): a fact
carried across from another organism is Tier C *whatever resource it was read
out of*. A human UniProt annotation displayed for rabbit is an inference,
because UniProt never said it about rabbit.

---

## 2. Which organisms can show what

| Organism | A measured | B curated | C inferred |
|---|---|---|---|
| Human | ✓ Census | ✓ UniProt, GO, Reactome, HPA | — (reference) |
| Mouse | ✓ Census | ✓ UniProt, GO | ✓ from human |
| Rat | — | ✓ UniProt, GO | ✓ |
| Rabbit | — | ✓ UniProt, GO | ✓ |
| Guinea pig | — | ✓ UniProt, GO | ✓ |
| Pig, dog, macaque, zebrafish | — | ✓ UniProt, GO | ✓ |
| Anything you add | — | ✓ | ✓ |

**Seven of the nine built-in organisms have no measured expression source at
all.** That is not a gap this build papers over: the species selector marks
them before you choose, the blueprint warns again when you build it, and the
expression column stays *unavailable* rather than being filled from human.

Why: the CELLxGENE Census holds human and mouse only. The Human Protein Atlas
is a human resource — its non-human data is the Brain Atlas alone, for mouse
and pig, and only for human genes with one-to-one orthologues, so it is not
offered as a general expression source for any organism but human.

### Adding an organism

The registry is JSON in your data folder and does not need a new build. An
added organism starts unverified; "Check the data sources" confirms its
Ensembl name against Ensembl's own species list and tells you if it is wrong,
rather than silently returning no orthologs.

No UniProt proteome accession is hard-coded anywhere in this build. Accessions
are resolved from UniProt on first use and then remembered; until then they
read "not resolved yet", never a guess.

---

## 3. Cell types

The master vocabulary is the **Cell Ontology**, through EMBL-EBI's Ontology
Lookup Service. Type a name and pick from the matches; type an identifier and
it is looked up directly.

The identifier is what travels, never the name — the Census is filtered on
`cell_type_ontology_term_id`, so a name would have to be guessed back into an
identifier and a wrong guess returns another cell type's cells. Nothing is
matched approximately: a name with no term is reported as not in the ontology.

Provisional Cell Ontology (PCL) terms are off by default. Switched on, they
are flagged everywhere they appear, because they are not settled.

The Cell Ontology is species-neutral. A term existing says nothing about
whether any resource has data for it in the organism you chose.

---

## 4. What a compartment's protein list is

GO annotations to that Cellular Component term **and its descendants**, for
your organism's taxon, protein products only, with each annotation's evidence
code kept.

Two things it is not:

- **Not specific to your cell type.** GO annotates proteins to compartments,
  not to cell types. The list is for the organism. This is the easiest wrong
  claim the blueprint could make, so the tab says it out loud.
- **Not complete.** A compartment such as the cytoplasm has tens of thousands
  of annotations; what loads is a page, and the footer says so with the full
  count. A short list for a non-model organism almost always means little has
  been annotated, not that few proteins are there.

Expression is overlaid in its own column, with its own tier. The two are never
combined into a single score — they answer different questions and have
different provenance. Only the proteins on the visible page are queried, to
keep the number of Census reads down; the rest say why they are blank.

---

## 5. What the expression numbers mean

Cells are selected by ontology term and `is_primary_data`, and the count
matrix is **streamed in chunks and reduced as it goes** — a cell-type slice
can be millions of cells wide and is never loaded whole.

Two numbers per gene, because either alone misleads:

- **mean** across *every* selected cell, zeros included;
- **fraction of cells with any count**.

A high mean over 3% of cells and a moderate mean over 90% of them are
completely different findings. Where a gene is detected in under 10% of cells,
the row carries a caution.

Cells with no count are part of the cell type, so they are in the mean.
Excluding them would turn "expressed in a few cells" into "highly expressed".

These are **mRNA counts — not protein abundance and not protein activity.** A
transcript can be present with no protein made, and the reverse. The figures
are aggregated across every Census dataset annotating that cell type, and each
dataset's authors applied their own definition of it, which is why the
contributing dataset count is shown. No statistical test is performed and no
comparison between cell types is implied.

---

## 6. Comparing organisms

One gene, every organism in the registry: the ortholog, its type, the
alignment identity, and expression where a measured source exists.

- A one-to-many ortholog is **not** reduced to its best hit. The alternatives
  are listed, because choosing between them is your judgement.
- An ambiguous ortholog is flagged on the row — a comparison built on one is
  comparing two things that may not correspond.
- Expression figures are not comparable between organisms as absolute numbers.
  Different datasets, protocols and sequencing depths.
- Percentage identity is sequence similarity, which is not function. A
  95%-identical protein can be regulated or localised quite differently.

---

## 7. Storage, caching and offline use

| What | Where | Size |
|---|---|---|
| Species registry | `species_registry.json` in your data folder | a few KB |
| Cached answers | `online_cache/` | capped at 500 MB |

Each cache entry records the URL, the query, the resource, its release, the
HTTP status, the retrieval time and a SHA-256 of the body. Entries are
refetched once older than 30 days; past the size cap the oldest go first.

**"Cache…"** shows what is held and clears all of it in one step. Only cached
answers are deleted — projects, results and downloaded reference data live
elsewhere and are untouched.

**Offline** serves the cache only, and labels every answer with the date it
was cached. A question that is not cached reports exactly that, and says so is
not evidence the record does not exist.

---

## 8. The manifest

Every blueprint session records what it asked and of whom: each query, the
resource, its release, the tier, whether it came from the cache, the row
count, the time, the ortholog method, and every warning raised. "Export with
manifest" writes it beside the data, with the tier legend, so a result can be
checked rather than believed.

---

## 9. The data sources

Only these hosts are ever contacted. The host must match the allowlist
**exactly** — a lookalike like `rest.uniprot.org.example.com` ends with a
trusted name and is refused. HTTPS only. Nothing downloaded is executed, and
HTML is never parsed where an API exists.

| Source | Used for | Licence |
|---|---|---|
| UniProt | protein entries, locations, evidence, proteome accessions | CC BY 4.0 |
| EMBL-EBI OLS | Cell Ontology terms and hierarchy | CC BY 4.0 |
| Ensembl REST | species list, gene IDs, Compara orthologues | Apache 2.0 / data unrestricted |
| GO (QuickGO) | compartment annotations and evidence codes | CC BY 4.0 |
| CELLxGENE Census | measured single-cell expression (human, mouse) | CC BY 4.0 + per-dataset terms |
| Reactome | pathways | CC0 1.0 |
| Human Protein Atlas | human tissue and cell-type expression | CC BY-SA 3.0 |
| STRING | interaction partners | CC BY 4.0 |
| AlphaFold DB | predicted structures | CC BY 4.0 |
| RCSB PDB | experimental structures | CC0 1.0 |
| Europe PMC | literature | per-record |
| Open Targets | target–disease evidence | CC0 1.0 |
| ChEMBL | bioactivity | CC BY-SA 3.0 |
| NCBI Taxonomy | species name → taxon ID | public domain |

Licences are as published at the time of writing. Check the source before
redistributing anything derived from it.

**"Check the data sources"** asks each one whether it is answering and reports
its release. Run it first on a new machine: no live call has ever succeeded
from the environment this was built in, so that report is the first evidence
any connector works.

---

## 10. What this is not

- **Not a simulation.** Nothing here models a cell. It is an evidence-linked
  view of what databases record, with the gaps visible.
- **Not a measurement in your own cells.** It is what published studies, in
  their organisms and their cell types, recorded.
- **Not an enrichment or statistical analysis.** No test is run, no background
  model exists, no p-value is produced.
- **Not a basis for any claim about a drug or a particle.** None is made.
- **Unavailable never means absent.** It means no source in this build holds
  the fact.
