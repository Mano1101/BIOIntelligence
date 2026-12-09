# BIOINTELLIGENCE — working rules for Claude

Read this before touching anything. It is the standing agreement for this
project, not a description of it. For what the project *is*, read
`ARCHITECTURE.md`; for what it cannot do, read `KNOWN_LIMITATIONS.md` — and
read that one before claiming any result is usable.

The owner is Manojkumar Munusamy (MM), a biotechnologist. He prefers replies
in Tamil or Tanglish.

---

## 1. Hard rules — these are not negotiable

- **Never recreate from scratch** when a source package is supplied. Work on
  what exists.
- **Never remove a working module** to make something else fit.
- **Never replace a real algorithm with a mock, a stub or a placeholder.**
- **Never fabricate** a result, a citation, a DOI, a database entry, a
  p-value, a docking score, a proteome accession or a taxon ID. If a value
  cannot be verified, say so and leave it unresolved — `core_species.py` shows
  the pattern: no proteome accession is hard-coded, they are resolved at
  runtime and read "not resolved yet" until then.
- **Never claim a feature is complete** unless it is implemented,
  GUI-connected, tested and documented — all four.
- **Never claim a test passed unless it was executed.** Paste the count.
- **Never claim a tool ran when only a readiness check was performed.** The
  difference matters: `doctor` checking that Vina is on the PATH is not
  docking.
- **No dummy data presented as a successful analysis.**
- **Version stays `1.0.0`.** Single source: `biointel/version.py`. Do not
  invent 1.0.1 or 1.28.0.
- Respect licences and model-weight restrictions. Glide SP/XP are commercial
  Schrödinger software: they cannot be bundled or reimplemented.
- AI Protein Provenance stays inside Protein Analysis. Do not give it a page.
- Light theme is Ocean Blue.

## 2. The honesty pattern, concretely

Every result dict in this codebase carries `method`, `limitations` and, where
there is a source, `reference` with a DOI. Keep that up. A new module without
those three keys is not finished.

The failure class this project cares about most is **an absence of data
presented as a finding.** Two real examples, both caught by tests:

- `"reviewed" in "unreviewed"` is `True`, so every UniProt TrEMBL entry was
  being labelled as curated — automatic annotation shown as a curator's
  judgement.
- A parser returning `[]` for both "the list is empty" and "there is no list
  here" made a changed API look like "no such cell type".

So: a lookup that fails says it failed. A cache miss says "not asked", never
"nothing there". A cell type with no cells says "nothing measured", never
"not expressed". An unavailable tier is never evidence of absence, and the
code says that in words the user reads.

## 3. Tiers — read `core_tiers.py` before showing any value

A/B/C/D: measured, curated, inferred, unavailable. Decided in **one place**
(`classify`), on purpose: the rule "never present Tier C as measured" cannot
be kept by every caller remembering it.

A fact carried from another organism is Tier C **whatever resource it was read
out of**. A human UniProt annotation displayed for rabbit is an inference,
because UniProt never said it about rabbit.

Measured expression exists for **human and mouse only**. For the other seven
built-in organisms the expression column stays unavailable — never filled in
from human.

## 4. Testing

Write tests for every new scientific workflow. The project pattern is a
**ground-truth fixture**: build a geometry or dataset whose answer is known
*before* the code sees it, then assert both that the expected thing is found
*and that nothing else is*.

- Run: `python -m pytest tests/ -q`
- Current: **4687 passed, 4 skipped, 0 failed** (about 45 min)
- The suite aborts at interpreter shutdown (exit 134 or 139) **after** every
  test reports. Hundreds of Qt windows in one process, ~210 MB each not
  released. It is a harness problem, not a failure. Run one file for a clean
  exit. Splitting the suite across processes is still to do.
- On Linux as root, `tests/conftest.py` sets `--no-sandbox` for Qt WebEngine,
  which otherwise aborts the whole run. Not needed on Windows.
- The 265 tests for the online layer touch no network: every response comes
  from an injected fetcher or slice reader. Keep it that way — it is what
  makes a 429 asking for 600 seconds, a lookalike hostname and an API that
  changes shape testable at all.

## 5. Network rules

All online access goes through `core_resources.py`. Do not add a second HTTP
client.

- HTTPS only. Host must match the allowlist **exactly** — a suffix test would
  let `rest.uniprot.org.evil.com` through.
- Never scrape HTML where an API exists. Never parse HTML at all.
- Nothing downloaded is executed, imported or written as code.
- Descriptive User-Agent, timeouts, retry with backoff, obey `Retry-After`.
- A pasted link is never fetched as a page: the identifier is read out of it
  and the official API is asked.
- Every cached answer records URL, query, resource, release, HTTP status,
  retrieval time and a SHA-256 of the body. Offline mode serves the cache
  only, labelled with the date.

## 6. Import-order traps that cause uncatchable crashes

- **RDKit must be imported before Open Babel.** Both link their own
  InChI/Boost; the reverse order segfaults, and it cannot be caught. See
  `_ensure_chemistry_import_order()`.
- **PLIP aborts the interpreter** when imported after certain libraries. It
  and ProLIF run in a subprocess (`_run_isolated`), because an abort would
  take the application down.

## 7. The editable interface

32 `.ui` files in `biointel/ui/`, four `.qss` in `biointel/theme/`. MM edits
these directly, so do not break the round trip.

**Tab titles are matched by position**, which is the one place this leaks: a
`.ui` file written before a new tab was inserted silently renames every tab
after it. Two pages once shipped with wrong tab names this way. There is now
a guard that refuses to apply tab titles when the counts disagree — if you
add or remove a tab, **re-export that page**:

```
python tools/export_ui.py --page "Cell Viewer"
```

`objectName` is a style class here (`primary`, `hint`, `h1` repeat), not a
unique id. The blueprint uses hierarchical path keys.

## 8. Before writing new code

Section 21 of MM's master prompt: **audit first.** Produce an architecture and
functionality audit before new code — what exists, what the request assumes,
which assumptions actually hold, what must be built, in what order and why.
Two worked examples are in `docs/`:
`ARCHITECTURE_AND_FUNCTIONALITY_AUDIT.md` and
`LIVE_CELL_BLUEPRINT_AUDIT.md`.

Verify the request's assumptions against the real resources rather than
accepting them. The blueprint audit found that the spec listed HPA as a
curated source for rat, rabbit and guinea pig — HPA has no data for any of
them. Checking cost one web fetch and changed the design.

New capability goes **where its data and its drawing already are**. A new page
is justified only when nothing existing owns the subject. `NAV_ITEMS` has not
grown for the last two features, and a test asserts it.

## 9. The two gaps that need a real machine

These cannot be closed in a cloud sandbox, and they are the most important
things outstanding:

1. **Nothing has ever been run on Windows.** The three NSIS installers build
   and are valid PE32 executables, but have not been installed.
2. **No network connector has ever completed a live call.** Every
   bioinformatics host is blocked from the build environment. The Cell
   blueprint tab has a "Check the data sources" button for exactly this —
   run it first, and treat its report as the first evidence any connector
   works.

If you are running on MM's own machine: these two are the highest-value work
available. Do them before adding features.

## 9a. Two online features that write, not just read

**Packages centre** (`mod_packages.py` over `core_data_download.py`) is the
reference-data download, resumable. The resume is real and tested against a
server that drops mid-transfer (`tests/test_packages_resume.py`) — keep those
tests passing, because the whole point of the feature is that a 21 GB bundle
survives a bad line. Note `RESUME_THRESHOLD = 4 MB`: below it the code
refetches on purpose, so a test with a small payload will not exercise resume.

**BiOmni AI** (`mod_biomni.py` over `core_biomni.py`) calls Phylo's API:
`https://api.phylo.bio/v1`, bearer key, project → task → poll. Three rules:
the key never touches disk or the source; no project or session identifier
ships; an answer is labelled as an external agent's and is never cached. Do
not add a second HTTP client for it — `core_resources.post_json` and
`fetch_json_with_token` exist so this goes through the same allowlist, pacing
and classification as everything else.

## 10. Still outstanding

- Split the test suite across processes (fixes the shutdown abort)
- Timeline player for particle scenarios; depth/cross-section slider
- NetworkX interaction-network panel
- Multi-API protein card — HPA, STRING, Reactome, Open Targets, ChEMBL and
  Europe PMC are outward links only
- Unified 3D viewer with residue highlighting
- Ligand-bound MD actually run (currently readiness-checked only)
- Docking validation and benchmarking against a public set
- Ocean Blue redesign of Transcriptomics, Proteomics, Imaging, Molecular
  Biology and Research Hub
- Inno Setup and PyInstaller builds (Windows-only; scripts are ready)
