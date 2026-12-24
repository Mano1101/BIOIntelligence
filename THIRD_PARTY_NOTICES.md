# Third-party notices

Work by others that this application carries, reimplements or relies on, and
the terms it comes under. Libraries installed from `requirements.txt` keep
their own licences and are not repeated here; this file covers the code and
data that this project reproduces or reimplements directly.

## SynthID Bio — Google DeepMind

- Source: https://github.com/google-deepmind/synthidbio
- Licence: Apache License 2.0 (software); the data under
  `synthidbio_sequence/data/` is CC-BY 4.0.

`biointel/core_sequence_watermark.py` reimplements the watermark **reading**
side of SynthID Bio in NumPy: the linear congruential hash, the per-n-gram
g-values and the mean score, as `compute_g_values.py` and the bundled
SynthID-Text modules (`hashing_function.py`, `logits_processing.py`,
`detector_mean.py`) compute them. It is a reimplementation rather than a copy
so the application does not have to ship PyTorch and JAX to read a hash. It is
checked against that repository's own published values in
`tests/test_sequence_watermark.py`.

`tests/data/synthid_bio_test_sequences.fa` holds three protein sequences and
their expected mean g-values, taken from that repository's
`test_data/test_sequences.fa` and `test_compute_g_values.py`, so the detector
is tested against the authors' numbers and not against our own.

The **writing** side is not included. Generating watermarked sequences needs a
watermarked ProteinMPNN, and watermarking structures needs the fine-tuned
AlphaFold 3 model whose weights come under their own Terms of Use. Neither
ships with BIOINTELLIGENCE, and nothing here generates a watermark.

## 3Dmol.js

- Source: https://3dmol.csb.pitt.edu/
- Licence: BSD 3-Clause. Shipped in `biointel/assets/` with its licence file,
  and used by the structure and ensemble viewers.

## ProteinMPNN

Not shipped. Named here because the SynthID Bio watermark this application can
read is embedded by a modified ProteinMPNN, whose code and parameters are
under the MIT licence.
