# BIOINTELLIGENCE 1.14.0

## Data manager: three profiles, one disk, no duplicates

The deciding question for every source is not its size. It is how many round
trips one analysis costs. A single gene lookup is one request and belongs
online; a loop over twenty thousand genes is twenty thousand requests and
belongs on disk. Every source in the catalogue carries which of the two it is
and why.

**Three tiers**

| Tier | What it means | Examples |
|---|---|---|
| `local` | Downloaded and kept | Human genome, Reactome, GO, STRING, NCBI gene table, Cellpose and StarDist weights |
| `cache` | Fetched on first use, then kept | UniProt entries, PDB structures, AlphaFold structures, PubMed abstracts |
| `online` | Queried live, never stored | ClinVar, dbSNP, GEO, PubChem, BLAST web service, KEGG, the imaging repositories |

**Three profiles, cumulative** — upgrading a disk downloads the difference,
not everything again.

| Profile | Size | What it adds |
|---|---|---|
| Essential | ~2 GB | Everything the modules iterate over, plus the segmentation models |
| Research | ~21 GB | Model organisms, AlphaFold human and model proteomes, ChEMBL, ChEBI, BioGRID, BiGG, ESM-2 650M |
| Complete | ~70 GB | AlphaFold Swiss-Prot (38 GB, verified), ESM-2 3B, and everything above |

### The bulk archives are in no profile

The first version of this catalogue put the whole PDB in the Complete
profile, which made that profile 1,660 GB — and 86% of it was one archive
that is free, has a per-entry URL for every structure, and is read fifty
entries at a time. Mirroring 1,437 GB to save fifty downloads of a few
hundred kilobytes each is not a trade.

Five archives moved out of the profiles into a `bulk` tier that nothing
selects by default, each listed with what to use instead:

| Archive | Size | Instead |
|---|---|---|
| PDB Core Archive | 1,437 GB | Per-entry fetch, cached after the first time |
| BLAST nt | 62 GB | The NCBI web service, on their hardware, newer than any copy |
| BLAST nr | not published here | The NCBI web service, or Swiss-Prot locally |
| UniProt TrEMBL | 60 GB | Swiss-Prot at 90 MB, plus per-accession fetches |
| PubMed baseline | 30 GB | Europe PMC and NCBI per paper |

They are still reachable for the two cases that justify them: a computation
that reads most of an archive, or a machine that will never have internet.

### Fetch and keep, not fetch and delete

Deleting a cached file straight after use sounds tidy and costs a re-download
for nothing: a PDB entry is well under a megabyte and the one you opened is
the one you will open again. The cache has a ceiling instead (2 GB by
default) and evicts least-recently-used first, only when it is over. A dry
run shows what would go before anything is deleted.

The earlier estimate for Phase 1+2 was 40–60 GB. Itemised it comes to about
**21 GB**, so Research fits in the 25 GB already available.

### What the manager does

- **Picks the disk.** Choose any folder; it reports free space and, when the
  folder does not exist yet, names the disk it actually measured. An unmounted
  drive letter is refused rather than silently measured against another disk.
- **Skips what is there.** A source already recorded in the folder's manifest
  is skipped and not counted against the free space. Tick replace to override.
- **Checks for updates.** One HEAD request per installed file, comparing the
  tag, date and size against what was recorded at install. A server that sends
  none of the three is reported as *unknown*, never as unchanged.
- **Refuses to guess sizes.** Verified figures are separated from estimates in
  every summary, a source with no known size is listed rather than counted as
  zero, and the real size is read from the server before anything is written.

### The rate limit

Without an NCBI API key, E-utilities allows three requests a second. A loop
over 20,000 genes would spend about 110 minutes waiting — which is exactly why
anything that iterates is in the download list rather than the live list. The
manager says this, and says that a free NCBI account raises it to ten.

### One home

This replaced the Research Hub's old Data packs tab rather than adding a
second place for the same job. The manifest installer is still there, inside
it.

## Also
- Status badge reduced from 172×44 to 126×30: it is a status light, not a
  headline.

## Tests
`test_data_catalogue.py` — 29 new tests.
