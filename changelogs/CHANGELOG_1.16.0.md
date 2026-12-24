# BIOINTELLIGENCE 1.16.0

A remediation release. Fourteen things were reported broken or missing; this
fixes seven of them. The rest are listed at the end, not quietly dropped.

## Fixed

**Downloads actually download.** The data manager planned and never fetched.
There is now a real engine: streamed to a `.part` file and renamed only on
completion, **resuming** an interrupted transfer with a Range request,
SHA-256 recorded in the manifest, progress bar, and a Stop button that keeps
the partial file so the next run continues from it. Verified against a local
server, including the resume path and the checksum across the join.

**"Single gene → pathway doesn't work."** It was not broken, it was empty:
with no database installed the lookup returned zero rows and said *not
found*, which reads as a bug because nothing was searched. It now checks
whether any source is loaded first and says so, with a button that opens the
data manager. The subtlety that caused this: the app creates an empty
database file when the page opens, so "the file exists" was never the right
test — "has any source been imported" is.

**pJNK and cFos returned nothing.** Neither is a gene symbol. A lab-name
resolver now translates the names people actually type: phospho, acetyl and
cleaved prefixes (`pJNK` → the JNK gene, because a modification is not a
different gene), family names that cover several genes (`ERK` → MAPK3 and
MAPK1, with a note that the numbering runs the other way from what you
expect), and old names (`p53` → TP53, `cFos` → FOS, `NeuN` → RBFOX3). Where
a name covers more than one gene it says so rather than silently picking.
`p21` carries a warning that p21-activated kinase is PAK1 and a different
protein.

**BLAST landed on the NCBI front page.** The links carried parameters the
pages do not read — `PRIMER5` instead of `PRIMER_LEFT_INPUT`, and no
`PAGE_TYPE`, so the form never opened. Both are fixed, and there is now a
**Run BLAST here** button that submits through NCBI's documented URL API
(`CMD=Put` → request id → `CMD=Get`), polls at the 15-second interval NCBI
asks for, and lists the hits in the window.

**The font looked like an old computer.** No font family was ever set, so Qt
used the platform default. Both themes now specify Segoe UI Variable / Segoe
UI with fallbacks.

**Sidebar text changed size between sections.** The nav was 14px as a list,
13.5px as a tree and 12px for recent items. All 13px now, in both themes,
with a test.

**The pysam note read as an error.** It opened "pysam is not installed",
which looks like something to go and install. It now opens with "BAM reading
is built in — nothing to install" and says explicitly that pysam is not
required and not asked for.

## Not done in this release

Three separate installers; auto-download during install; live simulation;
example data on every page; a dedicated docking and simulation page;
consolidating the remaining overlapping options.

## Fixed in passing
A new module was briefly given a name that already existed (`core_blast`,
used by Alignment). The existing one is restored and the new URL-API client
sits beside it as `core_blast_urlapi`. Six tests caught it.
