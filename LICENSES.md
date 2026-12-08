# Licences

## This application

BIOINTELLIGENCE is the work of Manojkumar Munusamy. The licence under which
it is distributed is the author's to set; this file records the terms of
everything it depends on or carries.

## Carried in this source tree

| What | Licence | Where |
| --- | --- | --- |
| 3Dmol.js | BSD 3-Clause | `biointel/assets/3Dmol-min.js`, with its licence file beside it |
| SynthID Bio g-value algorithm (reimplemented) | Apache 2.0 | `biointel/core_sequence_watermark.py`, see `THIRD_PARTY_NOTICES.md` |
| SynthID Bio reference sequences | Apache 2.0 / CC-BY 4.0 | `tests/data/synthid_bio_test_sequences.fa`, attributed in the file |
| 1UBQ, 1A8O coordinates | Public domain (RCSB PDB) | `tests/data/` |

## Python dependencies

Each keeps its own licence. The principal ones, and what they are used for:

| Package | Licence | Used for |
| --- | --- | --- |
| PySide6 / Qt | LGPL v3 | the entire interface |
| NumPy, SciPy, pandas | BSD 3-Clause | every numerical page |
| Matplotlib | PSF-based | every plot |
| Biopython | Biopython License | sequence, alignment and structure parsing |
| RDKit | BSD 3-Clause | chemistry, ligand conformers, interaction features |
| Open Babel | GPL v2 | polar hydrogen placement, format conversion |
| scikit-learn, scikit-image | BSD 3-Clause | clustering, PCA, image analysis |
| OpenMM | MIT / LGPL | molecular dynamics |
| pysam | MIT | BAM reading |
| scanpy, anndata, h5py, zarr | BSD 3-Clause | single-cell and large-array data |
| statsmodels | BSD 3-Clause | statistics |
| networkx | BSD 3-Clause | pathway and interaction networks |
| PLIP | GPL v2 | optional independent interaction cross-check |
| ProLIF | Apache 2.0 | optional independent interaction cross-check |

Open Babel and PLIP are GPL. They are used through their published
interfaces, and PLIP is run in a separate process. Anyone redistributing a
build that bundles them should check that their own distribution terms are
compatible.

## Deliberately not included

| What | Why |
| --- | --- |
| Glide (SP, XP) | Commercial Schrödinger software. Not bundled, not reimplemented. The application provides the screen-then-refine practice on its own engine instead. |
| AlphaFold 3 weights | Distributed under their own Terms of Use, not redistributable. |
| ProteinMPNN weights | Not shipped. Named because the watermark this application reads is written by a modified ProteinMPNN. |
| Commercial databases | The application reads public services under their own terms and respects their rate limits. |

## Public data

Reference data downloaded by the installer comes from public sources under
their own terms — Ensembl, UniProt, AlphaFold DB, ChEMBL, RCSB PDB and
others. The application records which source each dataset came from and when.
Users remain responsible for the terms of any database they query.
