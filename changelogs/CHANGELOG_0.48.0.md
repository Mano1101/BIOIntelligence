# BIOINTELLIGENCE v0.48.0

## Three-way merge: v0.47.0 UI, the ported analysis modules, and the staged device source

This release keeps the v0.47.0 interface unchanged as the shell and brings in the
analysis modules that existed only in the other two trees. Nothing was redesigned.
Tests were written before the merge wiring, which is how the four startup faults
below were found.

### Pages added to the navigation (22 → 25)
- **Alignment & Phylogeny** — BLAST against NCBI (blastn, blastp), offline centre-star
  multiple alignment with per-column conservation, and a neighbour-joining tree from
  uncorrected p-distances written out as Newick. The tree is exploratory and says so:
  no substitution model, no bootstrap support, no outgroup rooting, and the displayed
  root is arbitrary.
- **Genome Variants** — pileup calling of SNVs and simple indels from a sorted, indexed
  BAM against its reference, with depth, allele-fraction, base- and mapping-quality
  filters and a VCF with a proper header; plus a fixed-window read-depth copy-number
  screen. Needs pysam, which has no Windows build — on Windows the page says so rather
  than offering a button that cannot work.
- **Literature** — PubMed search with title, journal, year and PMID, kept with the
  project. An assistant summary is attempted only with an API key you supply; with no
  key, or a model name that does not resolve, it refuses instead of guessing.

### Tabs added to existing pages
- Sequence Analysis: **CRISPR guides** (SpCas9 NGG enumeration with GC filtering and
  heuristic flags — a list to screen, not a ranking) and **Point mutations** (an edit is
  applied only if the reference residue you name is actually at that position).
- Transcriptomics: **PyDESeq2** alongside the built-in test, running the real
  negative-binomial model with dispersion shrinkage. Normalised input is refused.
- Structure Lab: **Ligand contacts** (heavy-atom proximity to one hetero residue) and
  **Advanced PPI** (buried surface area per residue, residue contact pairs, candidate
  polar contacts and salt bridges, HADDOCK AIR restraint template).
- Pathways: the **Evidence-based network** tab, which the other evidence tabs depend on.

### Fixed — four faults that stopped v0.47.0 from starting or gave wrong numbers
- `StructToolsPanel._advanced_interface_tab` and `_advanced_chains_refresh` were called
  from `_build` but never defined, so **Structure Lab could not be constructed and the
  application could not open at all**. Both are now written against the
  `core_structtools` functions that were already there.
- `PathwayPanel._evidence_tab` had its `def` line merged into the preceding section
  comment. Python does not treat that as an error: the whole method body silently became
  part of `_show_term_genes`, so the tab was missing and clicking a row in the enrichment
  table re-ran the tab construction. The line break is restored.
- `interface_buried_surface_area` measured the "complex" SASA of each chain in isolation,
  so **every buried-area result was 0.00 Å²**, for chains in contact as much as for chains
  200 Å apart. The complex SASA is now computed with both chains present and then split
  per chain. Verified against geometry: separated copies bury nothing, closer copies bury
  more, and the residues reported as buried lie on the facing side of the molecule.
- Missing imports in three modules (`os` and `core_search` in `mod_structtools`,
  `pandas` in `mod_transcriptomics`) that would raise on first use.

### Tests — 403 → 472
- `test_interface_buried_area.py` (15) — buried-area and interface-contact checks whose
  expected answers come from geometry, not from the code: zero burial when separated,
  monotonic increase as chains approach, the same total when the chain arguments are
  swapped, per-residue burial never exceeding free SASA, and burial confined to the
  facing side.
- `test_panel_integrity.py` (54 parametrised) — a static guard for the exact class of
  fault above: every `self._method()` called inside a UI class must exist, and no
  attribute may shadow a QWidget method. pyflakes cannot see these, which is how they
  shipped.
- Carried forward from the testing pass that preceded the merge: BLAST input validation
  offline, MSA conservation, guide design, point mutations, PyDESeq2 planted-gene
  recovery, planted-BAM variant calling, NJ tree distances, ligand contacts against a
  structure with known geometry, CNV windowing, 1UBQ/1A8O secondary structure against
  the depositors' own HELIX and SHEET records, published MW/pI/SASA figures, and exact
  InChIKeys for aspirin, caffeine and ibuprofen.
- A 54-check GUI pass builds all 25 pages, switches to each one, and runs the new
  offline features for real.

### Scientific limitations
- The phylogeny is a quick look at a handful of sequences, not a validated analysis.
  Use RAxML, IQ-TREE or MEGA for anything published.
- The copy-number tab is a screen, not a caller: no GC or mappability correction, no
  ploidy or purity model, no formal segmentation. A hit is a region to check.
- Buried surface area is geometric. It is not binding free energy, and polar and
  salt-bridge rows are distance-based candidates — hydrogens, protonation state and
  angular geometry are not evaluated, so neither list confirms a hydrogen bond.
- CRISPR guides carry no off-target search and no activity score.
- Variant calling and the copy-number screen need pysam, so neither runs on Windows.
