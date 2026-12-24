# BIOINTELLIGENCE 1.1.0

## Gene to pathways

The Pathways module answered one question — "which pathways are
over-represented in this gene list?" — and had no way to answer the one
asked more often at the bench: *which pathways is my gene in?* Enrichment on
a single identifier is meaningless; there is nothing to over-represent. The
module now has two tabs, one per question, and the membership lookup is the
one it opens on.

**Pathways → Gene to pathways** takes one gene, lists every curated pathway
containing it smallest first, lets you tick the ones that matter, and then
reports how much those picks overlap.

### Overlap is a result, not a nuisance

Curated databases are hierarchies. A gene in "p53-Dependent G1 DNA Damage
Response" is also in the DNA damage branch above it and in "Cell Cycle"
above that, so three hits can be one annotation at three zoom levels.
`overlap_report` names the reason for every pair:

| reason | meaning |
|---|---|
| `hierarchy` | one pathway contains the other — expected, not a finding |
| `cross-database` | two databases curating the same biology — one finding, two names |
| `crosstalk` | neither contains the other, yet they share genes — the overlap worth reading |

It also quantifies the double counting (gene counts summed versus distinct
genes involved) and groups picks that say the same thing. The grouping uses
**containment**, not Jaccard: a 20-gene pathway sitting entirely inside a
400-gene one scores a Jaccard of 0.05, which looks like independence and is
the opposite of the truth.

### Databases held locally

`core_pathway_db.py` keeps membership in SQLite so lookups need no internet:

- **Reactome** — pathways, hierarchy and membership.
- **WikiPathways** — one species at a time.
- **Gene Ontology** — biological process terms with evidence codes.
- **NCBI gene table** — symbols, aliases and accessions to gene ids.

**KEGG is deliberately absent from disk.** KEGG states it is not a public
database and its bulk distribution requires a licence arranged through
Pathway Solutions. `core_kegg.py` queries the public REST service per gene
and stores nothing; a test asserts the module contains no file-writing call
at all, and another asserts no KEGG importer exists.

### Reactome's columns are sniffed, not assumed

Reactome's download page documents neither the column order nor the count of
its `*2Reactome_All_Levels.txt` mapping files. Hard-coding positions would
mean silently mis-parsing the day the layout changes, so
`sniff_reactome_mapping` reads the layout off the data: the stable identifier
and the evidence code are unambiguous by shape, the URL column starts with
http, the pathway name is the longest free text. A file with no Reactome
identifier in any column is refused rather than half-read. Tests import the
same content with the columns moved and assert identical memberships.

### Typed symbols reach id-keyed databases

Reactome's membership files are keyed on NCBI gene ids and UniProt
accessions; users type symbols. Without translation, typing `TP53` returned
nothing from Reactome while gene 7157 sat in three of its pathways.
`core_gene_ids.py` loads NCBI's own `gene_info` table and keeps official
symbols and aliases apart:

- an **official symbol** match resolves, and the search runs on the id, the
  symbol and the accession;
- an **alias** match is returned as a candidate for the user to confirm.

`PAP` is an unofficial name for both ACPP and PAPPA. Choosing one silently
would put another gene's pathways on screen with nothing to show it had
happened, so the panel says so in red instead.

## The data does not depend on a server being up

Two things followed from a simple point: a publisher's host can be down,
blocked by an institution, or no longer carrying the release you want.

**Build from files you already have.** `core_pathway_pack.import_folder`
takes a folder of files obtained any way at all — a browser, a colleague, a
USB stick — and builds the databases with the network untouched (a test
monkeypatches `requests.get` to raise, and the import still succeeds). Each
file is recognised by its *content*, not its name, so a download your
browser saved as `download.txt` still imports.

**Keep the result forever.** `export_pack` writes the finished databases into
one zip with a manifest: what is inside, which release, when, under which
licence, and a SHA-256 per file. `import_pack` restores it on any machine.
Download once where there is internet, keep the file, use it for as long as
you like.

The manifest carries each licence with it, because a pack that travels apart
from the application still has to say what its contents are and on what
terms. It also records, in writing, that no KEGG content is inside.

### Three detection bugs the tests caught

- A GAF's "With (or) From" column is empty, and `all()` over an empty
  sequence is true, so every header-stripped GAF was being identified as a
  Reactome mapping file. Columns now have to contain at least one non-empty
  value to qualify.
- A GMT row for a pathway whose members have all been retired has two
  fields, so a minimum-width test rejected real WikiPathways releases.
  Detection now looks at the shape of most rows.
- A 17-column GAF also satisfies the GMT shape, so the GAF check had to run
  first.

### Restoring left every source unticked

A restored pack filled the databases but the panel's source checkboxes
stayed clear, because they were only ever unticked — never re-ticked when a
database arrived. The result was indistinguishable from a failed restore:
search, get nothing, no explanation. A source that has just appeared is now
ticked.

## Honesty

- Nothing in the membership path produces a p-value; a test tokenises
  `core_pathway_db.py` and fails if `p_value`, `fdr` or `enrich` appears as a
  name in the code.
- Every overlap report carries its method and three limitations, including
  that pathway membership is curation — a missing gene means no curator has
  placed it there, not that it has no role.
- No download entry claims a file size; sizes come from the server's
  `Content-Length` as the transfer starts, and a test asserts no size is
  hard-coded.
- WikiPathways names its GMT files after the release date, so the current
  name is read from the directory listing. An unreadable listing is an error,
  not a guessed filename.
- GO annotations qualified `NOT` are dropped (they record that a gene product
  does *not* have a function) and machine-transferred `IEA` evidence is
  excluded by default, with a switch to include it.

## Verification

2,018 tests pass. 156 are new:

- `test_pathway_db.py` (57) — column sniffing both ways round, membership
  lookup, hierarchy walks including a deliberately cyclic release, the three
  overlap reasons, redundancy by containment, GMT and GAF and OBO import,
  download planning.
- `test_gene_ids.py` (21) — header-driven column reading, official versus
  alias resolution, the shared-alias case, per-species separation.
- `test_kegg_lookup.py` (14) — parsing the documented tab-delimited
  responses, rejection of malformed ids before any request is made, and the
  assertion that the module writes nothing.
- `test_pathway_lookup_panel.py` (32) — the panel driven as a user drives it,
  including a full carry-it-to-another-machine round trip.
- `test_pathway_pack.py` (38) — format detection on deliberately renamed
  files, offline folder import with the network poisoned, pack round trip,
  a tampered pack refused with nothing replaced, and a crafted zip whose
  `../../escaped.txt` entry is ignored rather than extracted.

Widget overlap in the Pathways page: 0 pairs at 1060×680, 1280×800, 1366×768
and 1920×1080, checking the whole module frame and not only tab pages.

Storage, measured rather than guessed: Reactome's own directory listing
gives 113M + 93M + 1.5M + 621K for its four files, and the human
WikiPathways GMT is 336K. Importing synthetic rows of the same shape, sized
to those byte counts, produced a 284 MB SQLite database from 1.9M
memberships in 42 seconds. About 1 GB covers everything with room to spare.

**Not verified here:** the downloads themselves. This build environment
reaches package registries and GitHub only — `reactome.org` returns 403 at
the proxy — so every importer is tested against fixtures written in the
publishers' own formats, and no live transfer has been exercised. The first
real download is the test of that path.
