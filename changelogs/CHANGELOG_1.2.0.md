# BIOINTELLIGENCE 1.2.0

## Genome Variants runs on Windows

The module used to open with a brown box saying it could not run: pysam is a
wrapper around htslib and has no Windows build. That was true about pysam and
wrong about the problem. BAM is a published format — BGZF blocks holding
fixed-layout records — and Python reads it with `zlib` and `struct`, no C
toolchain involved.

`core_bamread.py` implements it: BGZF block decompression with CRC and size
checks, the BAM header, alignment records with lazy field decoding, and
random access to a plain FASTA with a self-built cached index (no `.fai`
needed). `core_varcall.py` now computes the pileup itself in one streaming
pass, and `core_cnv.py` gathers window depth the same way, which also removed
the old requirement for a `.bai` index — there is nothing to seek to when
every record is visited once.

Where pysam is installed it still reads the records. The pileup and the
calling are the same code for both readers, so the two produce the same VCF;
the test suite asserts that line for line on every fixture.

### Checked against htslib, not against itself

A reader written from a specification and tested against a writer written
from the same reading of the same specification proves nothing — both carry
the same misunderstanding. So every fixture in `test_bamread.py` is written
by pysam, and the pure-Python reader has to agree with it field by field:
name, flag, position, MAPQ, CIGAR, sequence, qualities, reference span,
aligned pairs. Including the awkward cases: all sixteen nibble codes, an
odd-length sequence whose final nibble is undefined, soft clips, a read with
no qualities stored.

The FASTA reader is checked the same way, with ten fetches chosen to cross
line boundaries, plus different line widths, CRLF files and a deliberately
ragged one.

### What the measurement changed

The plan was to warn that pure Python would be much slower. It is not. On a
200,000-read benchmark:

| reader | time | throughput |
|---|---|---|
| pysam/htslib | 15.9s | ~12,600 reads/s |
| pure Python | 16.7s | ~12,000 reads/s |

Within 5%, because the pileup is the same Python code in both cases and *it*
is the bottleneck, not the record decoding. So the honest limit is not "pure
Python is slow" — it is that this caller does about 12,000 reads a second
whichever reader is installed: a region, an amplicon panel or a small exome
is comfortable, a 30x whole genome is not, and installing pysam does not
change that. Every place in the application that used to say "slower than
htslib" now says the measured figure instead.

### Also stricter than before

- A reference whose contig is a different length from the BAM header stops
  the run. Same names, different build is the failure that produces
  plausible variants that are not real.
- A BAM that is not coordinate-sorted is reported rather than quietly
  under-counted: the caller streams and holds a window, so an unsorted file
  gives incomplete depth.
- A BAM with no BGZF end-of-file marker is reported as truncated.
- Damaged blocks fail on CRC or declared size rather than yielding garbage.

## Molecular perturbation opens without a dialog on it

The mapped-element list was filled only by a "Load model elements" button, so
pressing Run first produced a warning telling you to press that button. The
list now fills itself from the model that is already written — on load, when
the mapping kind changes, and again before a run. The button remains, renamed
"Reload from model", for when the model has been edited. A model with nothing
of the requested kind now says which kind is missing and where to look,
instead of blaming the user for not pressing something.

## Verification

2,117 tests pass. 112 are new:

- `test_bamread.py` (46) — the cross-check against htslib described above,
  plus BGZF failure modes built by hand: a wrong CRC, a wrong declared size,
  plain gzip, an uncompressed file, a BGZF file that is not BAM.
- `test_varcall_windows.py` (30) — planted substitutions, insertions and
  deletions asserted at the exact VCF position and allele, every filter
  checked by making it bite, and both backends compared on every fixture.
- `test_molecular_perturbation_ux.py` (8) — the dialog is gone and the list
  fills itself.
- The rest are the pathway-pack tests carried over from 1.1.0.

Three of my own mistakes that the tests caught, recorded because they are the
interesting part:

1. `all()` over an empty sequence is true, so a GAF's empty "With (or) From"
   column made every header-stripped GAF look like a Reactome mapping file.
2. The result dictionary of the variant caller was quietly renamed while
   rewriting it, which broke the panel that reads it; the pre-existing tests
   caught every key.
3. A UI test left a real background job running against a widget the fixture
   then deleted, and the late failure signal aborted the whole test process
   rather than raising.
