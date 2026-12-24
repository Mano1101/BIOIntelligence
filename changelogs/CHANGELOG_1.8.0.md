# BIOINTELLIGENCE 1.8.0

The v1.7.0 digital-twin line merged in. It brought eight engines and the
first panel for them (Research Hub); it did not have the deepened
catalogues or the pure-Python BAM reader, having branched before both. All
three are here.

Where the two lines touched the same file, the 1.7 side had reverted
`core_technique_intelligence` and `core_universal_intelligence` to their
eighteen-technique, ten-gene versions. Those stay deep.

## CRISPR: the whole nuclease family, not just SpCas9

`core_gene_editing` enumerated SpCas9 NGG sites and nothing else, so any
locus without a conveniently placed NGG was simply unreachable. Expanding
the PAM repertoire is most of what the engineered Cas variants exist for.

Twenty-four nucleases now, each with the PAM from its published
characterisation and a `reference` field naming it:

- **S. pyogenes and its engineered variants** — SpCas9 (NGG), VQR (NGA),
  VRER (NGCG), EQR (NGAG), SpCas9-NG (NG), SpG (NGN), SpRY (NRN and NYN
  listed separately), xCas9 3.7 (NG)
- **Compact orthologs** — SaCas9 (NNGRRT), SaCas9-KKH (NNNRRT), ScCas9
  (NNG), St1Cas9 (NNAGAA), NmeCas9 (NNNNGATT), Nme2Cas9 (N4CC), CjCas9
  (N4RYAC), FnCas9 (YG), SauriCas9 (NNGG), SauriCas9-KKH (NNRG)
- **Cas12a family** — AsCas12a and LbCas12a (TTTV), enAsCas12a (TTYN),
  Mb3Cas12a (TTV), and the permissive TTTN form

### The structural point the old scanner could not have handled

**Cas12a reads its PAM on the 5' side of the protospacer**, the opposite of
Cas9. A scanner written for Cas9 and pointed at Cas12a does not return
nothing — it returns sites offset by the length of the guide, which still
look like a list of guides. PAM side is a property of each nuclease here
and the scanner honours it; a Cas12a result carries an explicit warning
that tools written for Cas9 place the PAM on the wrong side.

Coordinates are always 1-based on the supplied strand, including for
minus-strand sites, and the tests verify that by reverse-complementing the
reported span and checking it equals the reported protospacer.

`compare_nucleases` shows which enzymes can reach a locus at all, and says
in the result that more sites is not better: the near-PAMless variants find
a candidate almost everywhere, which makes off-target search harder.

### A test of mine that was wrong, and what it showed

I asserted that a poly-A sequence has no sites for any nuclease. It has
174, for the Cas12a family — a poly-A tract on one strand is a poly-T tract
on the other, and both strands are searched. The implementation was right
and the assumption behind the test was not. The test now checks the real
asymmetry: the strict Cas9 PAMs miss it, the T-rich Cas12a PAMs reach it
through the complement.

## Verification

3,221 tests pass, 4 skipped. 51 are new, covering every nuclease's PAM
against its published motif, Cas12a's 5' PAM placement, minus-strand
coordinate mapping checked by reverse-complementing the reported span, and
the refusals (protein sequence, impossible guide length, ambiguous base in
the PAM).

Still honest about what it is not: no genome-wide off-target search, no
accessibility model, no efficiency prediction. It enumerates motif matches
in the sequence it is given. Choosing between them needs a genome and
scoring them needs a model, and neither is in this build.
