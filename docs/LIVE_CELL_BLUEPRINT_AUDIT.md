# Audit — Live Cell Blueprint (online-first, species × cell type)

Written before any code, as §21 of the master prompt and §10 of the request
require. It covers what already exists, what the request assumes, which of
those assumptions hold, and what must be built. **No code has been written
against this request yet.**

---

## 1. What already exists in the application

The previous Live Cell View work (shipped in 1.0.0) is the foundation, not
something to be replaced:

| Module | What it does | Fate under this request |
|---|---|---|
| `core_db_links` | 16-host allowlist, URL → identifier, per-source licence | **Extend.** Add OLS, CELLxGENE Census, GOA, NCBI Taxonomy. The allowlist design is exactly what §6 asks for. |
| `core_cell_locations` | 40 compartments with GO CC IDs, ECO evidence classification, disagreement reporting | **Keep as is.** It is species-agnostic. |
| `core_cell_protein` | fetch → cache → parse → place, with a provenance envelope | **Refactor.** Its cache and envelope become the shared cache manager; its UniProt parsing becomes one connector among many. |
| `core_particle_route` | conceptual particle walkthrough with citations | **Extend.** §5 wants stage proteins resolved by GO/Reactome and cell-type expression shown where measured. |
| `mod_cell_viewer` | the clickable cell, now with two lookup tabs | **Extend.** Add species and cell-type selectors. |

The existing cache already stores URL, HTTP status, retrieval timestamp and a
SHA-256 of the body, and the existing offline mode already labels answers with
the date they were cached. §1 of the request is therefore partly in place; what
is missing is a **TTL policy, a size limit, a user-clearable control, and
release/version capture**.

### What the request supersedes

The earlier approach of downloading reference data in three edition profiles
("about 1.6 GB / 21 GB / 70 GB", in the installers) is what §1 now rules out
for proteome-scale data. The installers' data step is not deleted — genomes and
structures are still better local — but **no proteome, expression matrix or
annotation set is to be mirrored.** The blueprint is an index plus a cache.

---

## 2. The request's assumptions, checked

I checked these against the resources themselves rather than assuming them.

| Assumption in the request | Verdict | What I found |
|---|---|---|
| Census is human and mouse only, queried per organism | **Confirmed** | The Census schema states it includes only human and mouse cells, and that data for each organism is stored in an independent `SOMAExperiment`, so one organism is queried at a time. |
| Ensembl has homology endpoints usable for ortholog transfer | **Confirmed** | `homology/symbol/:species/:symbol` takes `target_species`, `target_taxon`, and `type` (`orthologues`, `paralogues`, `projections`, `all`), and returns JSON. |
| HPA can serve Tier B for the listed species | **Partly false — important** | HPA is a *human* resource. Non-human data exists only in the Brain Atlas, covering mouse and pig, and only for human genes with **one-to-one orthologues**. There is **no HPA data at all for rat, rabbit or guinea pig.** |
| Cell Ontology is reachable through the EBI OLS API | **Unverified** | EBI rate-limited my requests before I could confirm the OLS4 endpoint shape. It must be verified against the live API — including whether the Cell Ontology's term, parents and hierarchicalDescendants endpoints have the paths the implementation assumes — before the cell-type tree is built on it. Recorded as a blocking check, not an assumption. |
| Rabbit and guinea pig have usable data tiers | **Must be measured, not declared** | Both are in Ensembl, so Tier C (ortholog transfer) is plausible. Whether either has a UniProt *reviewed* annotation set worth calling Tier B is a per-species question, and the request's own §2 says the agent must verify coverage before enabling a feature. |

### The consequence for the species table

The honest starting position, to be confirmed per resource at build time:

| Species | Tier A measured | Tier B curated | Tier C inferred |
|---|---|---|---|
| Human | Census | UniProt, GO, Reactome, HPA | — |
| Mouse | Census | UniProt, GO, Reactome, HPA (brain only) | from human |
| Rat | **none** | UniProt, GO | from human/mouse |
| Rabbit | **none** | UniProt (mostly unreviewed) | from human |
| Guinea pig | **none** | UniProt (mostly unreviewed) | from human |

Three of the five named species have **no measured expression source at all**.
That is not a gap to be papered over with an ortholog number: for rat, rabbit
and guinea pig the expression panel must show Tier D (unavailable), with Tier C
offered only as an explicitly labelled inference. The request says this (§4);
the audit's job is to say it is the *majority* case, not the exception.

---

## 3. What has to be built

| # | Piece | Why it cannot be skipped |
|---|---|---|
| 1 | `core_resources.py` — connector registry: one record per source with host, base URL, health check, version/release probe, rate limit, retry with backoff, licence | §6. The allowlist in `core_db_links` covers hosts and licences but has no health check, no release capture and no rate-limit state. |
| 2 | `core_cache.py` — TTL, size cap, clear, and an entry record carrying URL, query, timestamp, HTTP status, release, hash | §1. Today's cache has no TTL beyond 30 days, no size cap and no release field. |
| 3 | `core_species.py` — JSON registry: common and scientific name, NCBI taxon ID, Ensembl species name, UniProt proteome ID, **measured** tiers per resource | §2, and user-addable. |
| 4 | `core_cell_ontology.py` — OLS-backed CL search, term, hierarchy, Uberon cross-references, with provisional terms flagged | §3. Blocked on the OLS verification above. |
| 5 | `core_expression_census.py` — Census slice by `cell_type_ontology_term_id`, returning mean expression, fraction expressing, dataset count and links | §4 Tier A. Needs `cellxgene-census`, which is **not installed here**; adding it is a dependency decision to record in `requirements.txt` with its size. |
| 6 | `core_orthologs.py` — Ensembl homology with ortholog type and confidence retained, never flattened to a yes/no | §4 Tier C. |
| 7 | `core_tiers.py` — one place that decides and labels A/B/C/D | §4's "never present Tier C as measured" has to be enforced by a single function with its own tests, not by each caller remembering. |
| 8 | `core_blueprint.py` — assembles (species, cell type) → compartments → proteins, with the per-session manifest of §7 | §5, §7. |
| 9 | Cell Viewer selectors, on-demand compartment loading, expression overlay, species and cell-type comparison tables | §5. |
| 10 | Tests per §9, and docs per §10 | Standing rule, and the request repeats it. |

### Order, and why

1 → 2 → 3 → 7 first. The connector layer, the cache, the species registry and
the tier labeller are what everything else is built out of, and the tier
labeller written *last* is how a Tier C number ends up in a Tier A column. Then
4 and 6 (both verifiable offline against recorded responses), then 5 (the
heaviest dependency), then 8 and 9, then the comparison views.

---

## 4. Risks named up front

- **No live call has ever succeeded from this build environment.** Every
  bioinformatics host is blocked here. Connectors will be written against
  recorded fixtures, which tests parsing and failure handling but not the live
  endpoint. The first run on MM's machine is the first real test.
- **`cellxgene-census` is a substantial dependency** (TileDB-SOMA). Pinning it
  affects install size and the Windows install path, which is already the
  longest-standing fragility in the installer.
- **Cell-type definitions differ between studies.** §8 requires the source
  dataset and annotation method to be shown; this means the Census query must
  keep and display `dataset_id`, not just aggregate.
- **Expression is not abundance.** Every overlay has to carry that sentence,
  because a number next to a protein name reads as "how much protein is there"
  unless it is told otherwise.
- **Ortholog transfer across 90 million years.** Human → guinea pig inference
  for a compartment assignment is weak evidence. The tier badge is necessary
  but not sufficient; the confidence and ortholog type must be on the row.

---

## 5. What this audit does not settle

- The OLS4 endpoint paths (rate-limited; must be verified live).
- Whether any non-Census atlas has an API and a licence that permit Tier A for
  rat, rabbit or guinea pig. The request allows "other verified atlases if the
  agent confirms their APIs and licences" — none has been confirmed, so none is
  planned yet.
- Whether UniProt's reviewed coverage for rabbit and guinea pig is large enough
  to call Tier B rather than Tier C. To be measured per species, by counting
  reviewed entries in the proteome, not estimated.
