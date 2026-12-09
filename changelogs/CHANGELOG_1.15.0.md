# BIOINTELLIGENCE 1.15.0

## The AI models that were named but never listed

The Complete profile said "large AI models" and then listed four: Cellpose,
StarDist and two sizes of ESM-2. The rest of the list that phrase stood for
is now in the catalogue — eleven more: ESM-2 15B, ESMFold, AlphaFold 2
parameters, OpenFold, Boltz, Chai-1, ProteinMPNN, RFdiffusion, scGPT,
Geneformer and ProtT5.

Each carries its licence, and each says what it needs rather than what to use
instead, because weights have no API substitute: a model is loaded once and
run on every input. **What decides whether to take one is the hardware, not
the disk.**

Sizes are marked `unknown` rather than guessed. Two entries carry the warning
that matters more than their size:

- **AlphaFold 2 parameters** — the parameters are the small part. The MSA
  databases a local install needs (BFD, UniRef90, MGnify) run to terabytes,
  and AlphaFold DB already holds the predictions for 214 million sequences.
- **RFdiffusion** — produces backbones. ProteinMPNN is what puts a sequence
  on them, so the two are taken together or not at all.

They sit in the `bulk` tier, outside every profile, so the profile sizes are
unchanged: 1.6 GB, 21 GB, 70 GB.

## New: the Peptides tab

Protein Analysis gives molecular weight, pI and hydropathy. None of that is
what decides whether a peptide can be made, what will go wrong on the bench,
or whether the vial that arrived holds what the label says.

**Mass**, checked against published peptides. Bradykinin (RPPGFSPFR) comes
out at 1059.5614 Da and oxytocin (CYIQNCPLG, C-terminal amide, one
disulphide) at 1006.4365 against a published 1006.4367. Monoisotopic and
average are both given, with which instrument each belongs to — mixing them
up is a common reason a correct peptide looks wrong. Expected *m/z* for each
charge state. A disulphide subtracts 2.0157 Da, which is exactly the
difference that makes a cysteine peptide's certificate look wrong when it is
right.

**Synthesis liabilities**, each with its chemistry and its fix: aspartimide
pairs (Asp-Gly worst) and the backbone-protected building block that stops
them; beta-sheet runs that make a "difficult sequence" and aggregate on the
resin; cysteine counts with the number of ways they can mispair (four
cysteines pair three ways, six pair fifteen, and every pairing has the same
mass); N-terminal Gln that cyclises and loses 17 Da; arginine load; length,
with what 99% per coupling compounds to.

**Degradation**: deamidation (+0.984 Da), isomerisation (which changes no
mass at all, so a mass spectrum will never see it — only the retention time
moves), oxidation of Met, Trp and Cys, and the trypsin and chymotrypsin sites
that decide what happens in serum.

**Solubility**: acid for a basic peptide, base for an acidic one, and the
honest answer that a near-neutral peptide is the hardest case. Labelled a
rule of thumb, with the instruction to dissolve a weighed test aliquot first.

Nothing here predicts activity, binding, permeability or half-life. The
report says so.

## Fixed, for the third time
A combo box sorted for reading defaulted to whatever sorted first. It opened
the Peptides tab on `acetyl`, which silently adds 42 Da to every mass — after
the same bug put the off-target scan on CjCas9 and the assembly tab on AarI.
There is now a test across the panel's combos, not just a fix.

## Tests
`test_peptide.py` (33), plus catalogue and panel tests. Two of the peptide
tests are published masses, so the arithmetic is checked against the
literature rather than against itself.
