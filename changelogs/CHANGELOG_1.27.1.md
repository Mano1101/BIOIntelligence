# BIOINTELLIGENCE 1.27.1 — Design provenance, and the edition installers

A point release on top of 1.27.0. It adds one capability, and it puts the
three edition installers into the source tree where they can actually be
built from it.

## Added — SynthID Bio watermark detection (`core_sequence_watermark.py`)

Google DeepMind's SynthID Bio marks AI-designed protein sequences while the
model is decoding them. The mark is read back by recomputing the hash bits —
the g-values — over the finished sequence and asking whether they come out at
chance. This release reads that mark.

- A **Design provenance** tab on the Protein Analysis page: paste sequences or
  open a FASTA, give the watermark keys and the n-gram length, and every
  sequence is scored. Results export as CSV.
- The hash, the g-values and the mean score are reimplemented in NumPy from
  the Apache-2.0 sources, so the application does not have to carry PyTorch
  and JAX to read a hash. The reimplementation reproduces the three mean
  g-values published in that repository's own test — 0.7286, 0.7714 and
  0.5512 — exactly, and the test suite checks it against those numbers rather
  than against ours. A hash one detail different returns a plausible number
  for every input and never says it is wrong, so this was the condition for
  shipping it at all.
- Each sequence gets a z-score and a one-sided p-value against the null that
  every g-value is a fair coin, and a whole file gets Benjamini-Hochberg
  correction across its sequences.
- Repeated n-gram contexts are counted and reported. The generator does not
  re-mark a context it has already used, so n-grams sharing a context are not
  independent evidence; where they are more than a fifth of the n-grams the
  verdict says the p-value overstates the case. The multichain sequence in the
  reference data is one chain written twice, and is reported accordingly.
- A result is called evidence only when the mean also sits at least 0.02 above
  chance. With tens of thousands of g-values a long unwatermarked sequence can
  land at 0.503 and clear p < 0.05 on length alone; the shift a real watermark
  leaves is an order of magnitude larger.

### What it does not do

- It answers "does this sequence carry **this** watermark, with **these**
  keys". Scored with the wrong keys or the wrong n-gram length, a watermarked
  sequence looks exactly like an unwatermarked one.
- A score at chance is an absence of evidence, not evidence of absence. It
  does not show a sequence is natural, or that no model designed it.
- It does not generate watermarks. That needs a watermarked ProteinMPNN;
  watermarking structures needs the fine-tuned AlphaFold 3 whose weights come
  under their own Terms of Use. Neither ships here.
- It identifies no model, and it is not a biosecurity screen.

## Added — the edition installers, in the source tree

`installer/BIOINTELLIGENCE.nsi` and `build_editions.bat` now ship with the
source. The three editions — Essential, Research, Complete — are one
application: the edition is a build flag that decides which data profile the
installer offers to download afterwards, so there is one source tree and three
installers, not three builds of the program. `build_editions.bat` stages the
source and runs `makensis` three times.

## Added — licence notices

`THIRD_PARTY_NOTICES.md` records the third-party work this project carries or
reimplements, and under what terms.

## Fixed

- `;` comment lines in a FASTA are no longer read as sequence. They would have
  inserted residues the generator never wrote and shifted every n-gram after
  them.
