# Structure audit — how the application is organised, and how it should be

Written 9 December 2026, against the build in `build/windows-1.0.0`.

> **Update, 15 December 2026.** The numbers below are from 9 December. Since
> then 68 methods that were listed twice (FlowSOM, BLAST, FCS import,
> Transformations and others) have been folded into the method they
> duplicated, keeping their names as "also listed as", and the clashing
> subcategory numbers were fixed. The catalogue now holds 326 methods in 53
> subcategories. `tools/fold_duplicate_methods.py` lists every fold and why.

MM's report: *"application is partly good and there's a lot in it, but it
isn't organised. If I click one method, only that one should come up — but
everything comes. Click ELISA and PCR is sitting right beside it."*

This audit measures that, says what else is wrong with the same root cause,
and describes what the organisation should be. Per CLAUDE.md §8 it comes
before the code, and the numbers in it were counted from the catalogue and
from the live interface — none is an estimate.

---

## 1. What is actually there

| | |
|---|---|
| Categories | 12 |
| Subcategories | 65 |
| Methods | 394 |
| Working pages | 34 |
| Tabs across those pages | 204 |

394 methods are served by 30 pages (4 of the 34 are never a method's
destination). So a page serves 11 methods on average, and the worst is
**Transcriptomics, which serves 31**.

Tabs per page, the extremes:

| Page | Tabs | Methods that open it |
|---|---|---|
| Pathways | 20 | 8 |
| Research Hub | 14 | 9 |
| Sequence Analysis | 12 | 12 |
| Protein Analysis | 12 | 25 |
| Transcriptomics | 11 | 31 |
| Structure Lab | 11 | 6 |
| Imaging | 10 | 26 |
| Build Status | 0 | **21** |
| Packages | 0 | 14 |

---

## 2. The problems, worst first

### 2.1 Choosing a method showed every tool on its page

This is MM's complaint, and it is exactly right. "Standard curve (ELISA)"
and "qPCR ΔΔCt" are two different methods in the catalogue. Both opened the
**Lab Assays** page, which shows ELISA, Western blot, qPCR, enzyme kinetics
and dose-response side by side. The application knew which method was
chosen and then showed everything.

**Measured, across all 394 methods:**

| | |
|---|---|
| Open a page with no tabs — already one thing | 37 |
| The one tool is now worked out from the wording | 100 |
| **Which tool the method means is not known** | **203** |
| No page at all | 54 |

The 100 are narrowed already (see §4). The **203 are decisions someone has
to make**: read what the method says, read what each tab does, and write
down the pairing. They cannot be guessed. Matching by wording was measured
first: it settles a third, and below that threshold it starts producing
wrong answers — "Language-model embeddings" matched "Signature scan
(sequence)", which is a different tool. A map that guessed the other 203
would look complete and be wrong where nobody could see it.

### 2.2 Some methods point at a page that is not about them at all

Not a focus problem — a mapping error.

- **21 methods point at Build Status**, which is the diagnostics page.
  "Report generation", "Figure builder", "Data export" and "Multi-panel
  publication figures" all land on a page that reports what was built. None
  of them is a diagnostics feature.
- **14 point at Packages**, the data-download page. For "Reference data
  packs" that is right. For "NCBI services" and "EMBL-EBI services" it is
  not — those are lookups, not downloads.
- **7 point at Home**, the project dashboard.

So roughly **42 of the 340 mappings send the user somewhere unrelated**.
Narrowing to one tab cannot help these; the destination itself is wrong.

### 2.3 The application is organised twice, two different ways

The catalogue has 12 categories. The working pages have their own grouping
of 34 entries. Neither is wrong, but a method crosses between them with no
rule: "Enzyme kinetics" sits under *Imaging & Experimental* in the
catalogue and opens *Lab Assays*, which the pages file under a different
group. 34 distinct category→page pairings exist.

The user sees the catalogue's 12 in the sidebar and then lands on a page
that belongs to a different scheme. Nothing tells them why.

### 2.4 54 methods open nothing

They say so — each carries a written reason — so this is honest rather than
broken. But it is a quarter of the Workflow and System categories.

---

## 3. How it should be organised

**One rule: a method is a destination, not a doorway.**

Choosing a method should put exactly one tool on screen, with its own name
on it, reached by one route, and the application should say how it got
there. Everything below follows from that.

### 3.1 Every method resolves to one tool

A method resolves to a `(page, tool)` pair, not a page. Three cases, and
the interface distinguishes them rather than blurring them:

- **recorded** — the pairing is written down. This is where all 394 should
  end up.
- **matched** — worked out from wording, acted on, and labelled as such so
  it can be checked.
- **unknown** — the whole page is shown and the footer says why. A fallback,
  never a resting state.

### 3.2 A method never lands on a system page

Build Status, Packages, Home and Help are the application talking about
itself. A method is a thing the user wants to do. The 42 mappings in §2.2
are re-pointed at the page that does the work, or — where no page does it
yet — at nothing, with the reason written down. "No page yet" is a true
statement; "here is the diagnostics page" is not.

### 3.3 The catalogue's 12 categories are the only navigation

The pages' own grouping stays inside the code. The user sees the catalogue's
structure and nothing else: category → subcategory → method → tool. The
breadcrumb on a working page names the path the user took, not the page's
internal group.

### 3.4 Reference data is reachable from everywhere

The question "where do I get the 21 GB" comes up while looking at a method
that needs it, not while looking for a settings page. The data button sits
in the brand band on every screen.

### 3.5 Nothing on screen is decoration

Stated separately because the overview failed it twice: two of its three
figures were invented, and its five cards did nothing when clicked. A
control that does nothing is worse than no control, and a number nobody
measured is worse than no number.

---

## 4. What is done, and what is left

**Done in this round:**

- One window. The working pages are drawn inside the catalogue window; the
  second window is gone.
- A method opens the page that runs it, not its specification.
- 100 methods narrow to a single tool, labelled "matched by wording", with
  "Show all tools on this page" beside it.
- 203 say plainly that it is not recorded which tool they mean, and show
  the whole page.
- The brand band, and with it the logo and the reference-data button, is on
  every screen.
- The overview's invented figures are gone; its cards open real categories.

**Left, in the order it should be done:**

1. **Re-point the 42 methods aimed at system pages** (§2.2). Smallest, and
   the one producing visibly wrong answers.
2. **Record the 203 undecided method→tool pairings** (§2.1), page by page,
   largest page first: Protein Analysis (18), Transcriptomics (17), Genome
   Variants (17), Imaging (13), Literature (13), Flow Cytometry (12),
   Proteomics (11), Structure (10), Chemistry (9), Experimental Design (9),
   then the tail.
3. **Review the 100 automatic matches** and promote the correct ones to
   recorded, so the "check this is right" label can come off.
4. **Make the breadcrumb follow the catalogue** rather than the pages'
   internal grouping (§3.3).
5. **Re-check the 54 methods with no page** — some may have gained one.

Steps 1 to 3 are about 345 individual decisions. They are not hard, but
each is a judgement about what a method means, and this document exists so
that the size of that is visible rather than discovered later.
