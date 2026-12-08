"""Detect a SynthID Bio sequence watermark in a protein sequence.

Google DeepMind's SynthID Bio marks AI-designed protein sequences while the
model is decoding them, by nudging the choice between near-equally-good amino
acids towards those whose hash bit is 1. The mark is read back by recomputing
those hash bits -- the g-values -- over the finished sequence and asking
whether they come out at chance. An unmarked sequence averages 0.5; a marked
one, scored with the keys it was made with, averages higher.

What this module does is the reading, and only the reading. Writing a
watermark needs the generating model (a watermarked ProteinMPNN, or the
fine-tuned AlphaFold 3 for structures), and neither ships here.

The two things to understand before trusting a number from this module:

1. **The keys are the whole thing.** The g-values are a function of the
   sequence, the n-gram length and the watermark keys. Scored with the wrong
   keys, a watermarked sequence sits at 0.5 like any other. This answers
   "does this sequence carry *this* watermark", never "was this sequence made
   by an AI".
2. **0.5 is not innocence.** A mean g-value at chance means no evidence of
   this watermark with these keys. Unwatermarked AI design, a different
   watermark, different keys, a heavily edited sequence and a natural protein
   all look the same from here.

The algorithm is reimplemented from Google DeepMind's SynthID Bio and
SynthID-Text sources (Apache 2.0) so the application does not have to carry
PyTorch and JAX to read a hash. The reimplementation is checked against the
original implementation's own numbers in the test suite; the project will not
ship a detector that merely looks like the real one, because a hash that is
one detail different returns a plausible number for every input and never
says it is wrong.

Sources
-------
- Google DeepMind, SynthID Bio, https://github.com/google-deepmind/synthidbio
  (Apache 2.0). `compute_g_values.py` and the bundled SynthID-Text
  `logits_processing` / `hashing_function` / `detector_mean` modules.
- Dathathri S, See A, Ghaisas S, et al. Scalable watermarking for identifying
  large language model outputs. Nature. 2024;634:818-823.
  doi:10.1038/s41586-024-08025-4 -- the tournament-sampling watermark and the
  mean g-value detector this follows.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np

#: The residue alphabet SynthID Bio tokenises with, in its order. The index of
#: a residue in this string is its token id, and anything outside it maps to X.
#: The order is part of the hash input, so it is not ours to tidy.
ALPHABET = "ACDEFGHIKLMNPQRSTVWYX"
UNKNOWN_TOKEN = ALPHABET.index("X")

#: Linear congruential generator constants, from SynthID-Text's
#: hashing_function.accumulate_hash (newlib/musl parameters).
MULTIPLIER = np.uint64(6364136223846793005)
INCREMENT = np.uint64(1)

#: get_gvals applies the hash this many times, shifting each time, then takes
#: bit 30. Both numbers come from the original implementation's defaults.
NUM_APPLY_HASH = 12
GVAL_BIT = 30

DEFAULT_NGRAM_LEN = 5
#: The null mean: every g-value is a fair coin when the watermark is absent.
CHANCE = 0.5


def _accumulate(current: np.ndarray, value: np.ndarray | int) -> np.ndarray:
    """One LCG step: h = (h + value) * multiplier + increment, wrapping at 64 bits."""
    current = np.asarray(current, dtype=np.uint64)
    current = current + np.asarray(value, dtype=np.uint64)
    current = current * MULTIPLIER
    return current + INCREMENT


def _arithmetic_shift(values: np.ndarray, bits: int) -> np.ndarray:
    """Shift right the way the original does: on signed values, sign-propagating."""
    return (values.view(np.int64) >> bits).view(np.uint64)


def hash_seed(keys: list[int]) -> int:
    """The initialisation vector: SHA-256 of the keys, as the original derives it."""
    packed = np.asarray(list(keys), dtype=np.int64).tobytes()
    digest = int.from_bytes(hashlib.sha256(packed).digest(), byteorder="big")
    return digest % (2 ** 63 - 1)


def tokenise(sequence: str) -> np.ndarray:
    """Residues to token ids, skipping anything that is not a residue letter.

    Characters outside the alphabet entirely -- chain breaks, gaps, digits --
    are dropped rather than mapped to X, because the original detector drops
    them, and a token inserted where the generator had none shifts every
    n-gram after it and ruins the read.
    """
    upper = str(sequence).upper()
    index = {letter: position for position, letter in enumerate(ALPHABET)}
    return np.asarray([index[residue] for residue in upper if residue in index],
                      dtype=np.uint64)


def g_values(sequence: str, keys: list[int],
             ngram_len: int = DEFAULT_NGRAM_LEN) -> np.ndarray:
    """The watermark bits for every n-gram of `sequence`, one column per key.

    Returns an array of shape (number of n-grams, number of keys) holding 0s
    and 1s.
    """
    keys = [int(key) for key in keys]
    if not keys:
        raise ValueError("At least one watermark key is needed to read a mark.")
    if ngram_len < 2:
        raise ValueError("The n-gram length must be at least 2.")
    tokens = tokenise(sequence)
    if tokens.size < ngram_len:
        raise ValueError(
            f"The sequence has {tokens.size} usable residues, fewer than the "
            f"n-gram length of {ngram_len}, so it carries no n-gram to read.")

    count = tokens.size - ngram_len + 1
    strides = (tokens.strides[0], tokens.strides[0])
    ngrams = np.lib.stride_tricks.as_strided(
        tokens, shape=(count, ngram_len), strides=strides)

    seed = np.uint64(hash_seed(keys))
    hashed = np.full(count, seed, dtype=np.uint64)
    for position in range(ngram_len):
        hashed = _accumulate(hashed, ngrams[:, position])

    depth = len(keys)
    with_keys = np.empty((count, depth), dtype=np.uint64)
    for index, key in enumerate(keys):
        with_keys[:, index] = _accumulate(hashed, np.uint64(np.int64(key)))

    shift = 64 // NUM_APPLY_HASH
    for _ in range(NUM_APPLY_HASH):
        with_keys = _arithmetic_shift(_accumulate(with_keys, 1), shift)
    shifted = _arithmetic_shift(with_keys, GVAL_BIT).view(np.int64)
    # Python's modulo, which is what the original uses, so a negative hash
    # still gives 0 or 1 rather than 0 or -1.
    return np.mod(shifted, 2).astype(np.int8)


# ------------------------------------------------------------- scoring

#: p-value bands used to word the verdict. Conventions, reported with every
#: result so a reader can apply their own.
STRONG_P = 0.01
WEAK_P = 0.05

#: How far above chance the mean has to sit before the word "evidence" is used
#: at all, however small the p-value.
#:
#: Significance and size are different questions here, and with tens of
#: thousands of g-values they come apart badly: a long unwatermarked sequence
#: can land at 0.503 and clear p < 0.05 on length alone, while carrying no
#: mark whatsoever. The shift a real watermark leaves is an order of magnitude
#: larger -- the negative controls in SynthID Bio's own published g-values sit
#: within about 0.017 of chance, and the watermarked sequences from 0.05 to
#: 0.27 above it. So a deviation smaller than this is reported as no evidence
#: of a watermark, and the p-value is still printed for anyone who wants it.
MINIMUM_SHIFT = 0.02


def _one_sided_p(z: float) -> float:
    """P(Z >= z) for a standard normal."""
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def _repeated_contexts(sequence: str, ngram_len: int) -> int:
    """How many n-grams repeat a context seen earlier in the sequence.

    The generator does not re-mark a context it has already used, so n-grams
    sharing a context carry less independent evidence than their count
    suggests. The published detector scores them anyway; this is reported
    beside the score as a diagnostic rather than changing it.
    """
    tokens = tokenise(sequence)
    if tokens.size < ngram_len:
        return 0
    seen, repeats = set(), 0
    for start in range(tokens.size - ngram_len + 1):
        context = tuple(int(t) for t in tokens[start:start + ngram_len - 1])
        if context in seen:
            repeats += 1
        else:
            seen.add(context)
    return repeats


def score_sequence(sequence: str, keys: list[int],
                   ngram_len: int = DEFAULT_NGRAM_LEN,
                   name: str = "sequence") -> dict:
    """Score one sequence for the watermark these keys describe."""
    values = g_values(sequence, keys, ngram_len)
    count = int(values.size)
    mean = float(values.mean())
    deviation = CHANCE / math.sqrt(count)
    z = (mean - CHANCE) / deviation
    p = _one_sided_p(z)
    shift = mean - CHANCE
    if shift < MINIMUM_SHIFT:
        evidence = "no evidence of this watermark"
        if p < WEAK_P:
            evidence += (f"; the mean is {shift:+.4f} from chance, which this "
                         "many g-values can separate from chance but which is "
                         "far smaller than the shift a watermark leaves")
    elif p < STRONG_P:
        evidence = "strong evidence of this watermark"
    elif p < WEAK_P:
        evidence = "weak evidence of this watermark"
    else:
        evidence = "no evidence of this watermark"
    repeats = _repeated_contexts(sequence, ngram_len)
    repeat_fraction = repeats / values.shape[0] if values.shape[0] else 0.0
    if repeat_fraction > 0.2 and not evidence.startswith("no"):
        evidence += (f", but {repeat_fraction:.0%} of the n-grams repeat a "
                     "context already seen, so the p-value overstates how "
                     "much independent evidence there is")
    return {
        "name": name,
        "mean_g_value": round(mean, 4),
        "expected_without_watermark": CHANCE,
        "shift_from_chance": round(shift, 4),
        "minimum_shift_called_a_watermark": MINIMUM_SHIFT,
        "ngram_count": int(values.shape[0]),
        "watermark_depth": int(values.shape[1]),
        "g_value_count": count,
        "residues_scored": int(tokenise(sequence).size),
        "z_score": round(z, 3),
        "p_value": p,
        "evidence": evidence,
        "repeated_contexts": repeats,
        "repeated_context_fraction": round(repeat_fraction, 3),
        "ngram_len": int(ngram_len),
        "key_count": len(keys),
        "method": (
            "Mean of the SynthID Bio g-values over every n-gram of the "
            f"sequence at n={ngram_len}, with {len(keys)} watermark keys, "
            "computed exactly as Google DeepMind's detector computes them. "
            "The p-value is one-sided against the null that each g-value is a "
            "fair coin, which is what an unwatermarked sequence gives. A "
            f"result is only called evidence when the mean also sits at least "
            f"{MINIMUM_SHIFT} above chance, because with this many g-values a "
            "deviation far too small to be a watermark can still be "
            "statistically distinguishable from chance."),
        "limitations": (
            "This tests for one watermark with one set of keys. Scored with "
            "the wrong keys or the wrong n-gram length, a watermarked "
            "sequence looks exactly like an unwatermarked one, so a mean near "
            f"{CHANCE} is an absence of evidence and not evidence of absence: "
            "it does not show the sequence is natural, or that it was not "
            "designed by a model. The p-value treats the g-values as "
            "independent; overlapping n-grams and repeated contexts are not "
            "fully independent, so a borderline p-value is softer than it "
            "looks. Editing a watermarked sequence weakens the mark, so a "
            "mid-range value can mean a mark that has been partly erased."),
    }


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    """False-discovery-rate adjusted p-values, for scoring a whole file at once.

    Scoring two hundred sequences at p < 0.05 produces ten false positives
    before anything is watermarked, so a set of sequences needs the
    correction a single sequence does not.
    """
    count = len(p_values)
    if count == 0:
        return []
    order = sorted(range(count), key=lambda i: p_values[i])
    adjusted = [0.0] * count
    running = 1.0
    for rank, index in reversed(list(enumerate(order, start=1))):
        running = min(running, p_values[index] * count / rank)
        adjusted[index] = running
    return adjusted


def read_fasta(source: str | Path) -> list[tuple[str, str]]:
    """Read a FASTA file or FASTA text into (name, sequence) pairs."""
    text = str(source)
    candidate = None
    if "\n" not in text and len(text) < 1000:
        try:
            candidate = Path(text)
            if candidate.exists():
                text = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass
    entries, name, parts = [], None, []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        # ";" is the comment character of the original FASTA format. Treating
        # a comment as sequence would insert residues the generator never
        # wrote and shift every n-gram after it.
        if line.startswith(";"):
            continue
        if line.startswith(">"):
            if name is not None:
                entries.append((name, "".join(parts)))
            name, parts = line[1:].strip() or f"sequence {len(entries) + 1}", []
        else:
            parts.append(line)
    if name is not None:
        entries.append((name, "".join(parts)))
    if not entries and text.strip():
        # A bare sequence with no header is a reasonable thing to paste.
        entries = [("sequence", "".join(text.split()))]
    if not entries:
        raise ValueError("No sequences were found.")
    return entries


def parse_keys(text: str) -> list[int]:
    """Read the watermark keys from a comma or space separated list."""
    cleaned = str(text).replace(",", " ").split()
    if not cleaned:
        raise ValueError(
            "Watermark keys are required: without the keys the sequence was "
            "marked with, every sequence scores at chance.")
    try:
        return [int(value) for value in cleaned]
    except ValueError as error:
        raise ValueError(f"The watermark keys must be whole numbers: {error}") from error


def scan(source: str | Path, keys: list[int] | str,
         ngram_len: int = DEFAULT_NGRAM_LEN) -> dict:
    """Score every sequence in a FASTA file or pasted text."""
    if isinstance(keys, str):
        keys = parse_keys(keys)
    entries = read_fasta(source)
    results, skipped = [], []
    for name, sequence in entries:
        try:
            results.append(score_sequence(sequence, keys, ngram_len, name))
        except ValueError as problem:
            skipped.append({"name": name, "reason": str(problem)})
    if len(results) > 1:
        adjusted = benjamini_hochberg([row["p_value"] for row in results])
        for row, value in zip(results, adjusted):
            row["p_value_fdr_adjusted"] = value
    for row in results:
        row["p_value"] = float(f"{row['p_value']:.3g}")
        if "p_value_fdr_adjusted" in row:
            row["p_value_fdr_adjusted"] = float(f"{row['p_value_fdr_adjusted']:.3g}")
    flagged = [row["name"] for row in results
               if row["evidence"].startswith("strong")]
    return {
        "sequences": results,
        "sequence_count": len(results),
        "skipped": skipped,
        "with_strong_evidence": flagged,
        "ngram_len": int(ngram_len),
        "keys": list(keys),
        "key_count": len(keys),
        "multiple_testing": ("Benjamini-Hochberg across the sequences scored"
                             if len(results) > 1 else
                             "not applied: a single sequence"),
        "method": (
            "Every sequence is scored independently with the same keys and "
            "n-gram length, exactly as Google DeepMind's detector scores "
            "them, and the p-values are then corrected across the file."),
        "limitations": (
            "Only this watermark, only these keys. Sequences that score at "
            "chance are not shown to be natural or human-designed; they are "
            "shown not to carry this mark. Nothing here identifies which "
            "model made a sequence, and nothing here is a safety or "
            "biosecurity screen."),
        "reference": reference(),
    }


def reference() -> list[dict]:
    """Where the algorithm and the numbers come from."""
    return [
        {"what": "the watermark and the mean g-value detector",
         "citation": "Dathathri S, See A, Ghaisas S, et al. Scalable "
                     "watermarking for identifying large language model "
                     "outputs. Nature. 2024;634(8035):818-823.",
         "doi": "10.1038/s41586-024-08025-4"},
        {"what": "the protein implementation this follows, and its licence",
         "citation": "Google DeepMind. SynthID Bio. "
                     "https://github.com/google-deepmind/synthidbio "
                     "(Apache License 2.0). The hashing, g-value and mean "
                     "score here are reimplemented from compute_g_values.py "
                     "and the bundled SynthID-Text modules, and are checked "
                     "against that repository's own published values.",
         "doi": ""},
    ]


# ------------------------------------------- the original implementation

#: Where ``compute_g_values.py`` sits inside a checkout of the SynthID Bio
#: repository, so a user only has to point at the checkout.
CALCULATOR = ("synthidbio_sequence", "third_party", "ProteinMPNN",
              "compute_g_values.py")


def find_calculator(folder: str | Path) -> Path:
    """Locate Google DeepMind's own g-value script in a checkout.

    Accepts the repository root, the script's folder, or the script itself,
    because all three are things someone reasonably points at.
    """
    path = Path(str(folder)).expanduser()
    if path.is_file():
        return path
    for candidate in (path.joinpath(*CALCULATOR), path / "compute_g_values.py"):
        if candidate.is_file():
            return candidate
    matches = sorted(path.glob("**/compute_g_values.py"))
    if matches:
        return matches[0]
    raise FileNotFoundError(
        f"compute_g_values.py was not found under {path}. Point at a checkout "
        "of https://github.com/google-deepmind/synthidbio, or at the script "
        "itself.")


def cross_check_with_official_script(fasta: str | Path, checkout: str | Path,
                                     keys: "list[int] | str",
                                     ngram_len: int = DEFAULT_NGRAM_LEN,
                                     python: str = "", timeout: float = 900.0,
                                     num_leaves: int = 25) -> dict:
    """Score the same file with Google DeepMind's own script, if it is installed.

    The detector in this module is a reimplementation, and the test suite
    checks it against the three values that repository publishes. This runs
    the original end to end on the user's own sequences, which is a stronger
    check and the one to reach for before trusting a result that matters.

    It needs a checkout of the repository and the environment that script
    wants, PyTorch and JAX included. When that is not there the report says
    so; none of it is needed to read a watermark here.
    """
    import subprocess
    import sys
    import tempfile

    if isinstance(keys, str):
        keys = parse_keys(keys)
    try:
        script = find_calculator(checkout)
    except FileNotFoundError as error:
        return {"available": False, "reason": str(error)}
    source = Path(str(fasta))
    if not source.is_file():
        return {"available": False,
                "reason": ("the original script reads a file on disk and the "
                           f"path does not exist: {source}")}
    interpreter = python or sys.executable
    with tempfile.TemporaryDirectory() as workspace:
        output = Path(workspace) / "scored.fa"
        command = [interpreter, str(script),
                   "--input_fasta", str(source),
                   "--output_fasta", str(output),
                   "--ngram_len", str(int(ngram_len)),
                   "--num_leaves", str(int(num_leaves)),
                   "--watermark_keys", ",".join(str(int(k)) for k in keys)]
        try:
            finished = subprocess.run(command, capture_output=True, text=True,
                                      timeout=timeout, cwd=str(script.parent))
        except subprocess.TimeoutExpired:
            return {"available": True, "ran": False,
                    "reason": f"the script did not finish within {timeout:g} seconds."}
        except Exception as error:
            return {"available": True, "ran": False,
                    "reason": f"the script could not be started: {error}"}
        if finished.returncode != 0 or not output.is_file():
            detail = (finished.stderr or finished.stdout or "").strip().splitlines()
            tail = detail[-1] if detail else f"exit code {finished.returncode}"
            return {"available": True, "ran": False,
                    "reason": f"the script did not complete: {tail}",
                    "hint": ("It needs its own environment -- PyTorch, JAX and "
                             "the bundled synthid-text package. The reading "
                             "done here does not.")}
        scored = {}
        for name, _ in read_fasta(output):
            parts = [piece.strip() for piece in name.split(",")]
            for piece in parts[1:]:
                if piece.startswith("mean_g_value="):
                    try:
                        scored[parts[0]] = float(piece.split("=", 1)[1])
                    except ValueError:
                        pass
    return {"available": True, "ran": True, "script": str(script),
            "mean_g_values": scored,
            "method": ("Google DeepMind's compute_g_values.py, run in its own "
                       "process over the same file, with no input from this "
                       "module."),
            "limitations": ("It reports the mean g-value and nothing else: the "
                            "statistics, the effect-size floor and the "
                            "multiple-testing correction are this "
                            "application's and are not checked by it.")}


def compare_with_official(mine: dict, theirs: dict,
                          tolerance: float = 5e-4) -> dict:
    """Put the two sets of mean g-values side by side."""
    if not theirs.get("ran"):
        return {"compared": False,
                "reason": theirs.get("reason", "the original script did not run")}
    rows, disagreements = [], []
    for row in mine.get("sequences", []):
        name = row["name"].split(",")[0].strip()
        other = theirs["mean_g_values"].get(name)
        agrees = other is not None and abs(other - row["mean_g_value"]) <= tolerance
        rows.append({"name": name, "here": row["mean_g_value"],
                     "original_script": other, "agrees": agrees})
        if not agrees:
            disagreements.append(name)
    return {
        "compared": True,
        "rows": rows,
        "sequences_compared": len(rows),
        "disagreements": disagreements,
        "tolerance": tolerance,
        "method": ("Mean g-values from both implementations over the same "
                   f"file, called the same when they agree to {tolerance:g}."),
        "limitations": ("A sequence the original script did not report is "
                        "shown as no value rather than as agreement."),
    }
