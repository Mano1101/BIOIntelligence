"""The watermark reader is checked against the authors' own published numbers.

A hash that is one detail different from the original returns a plausible
number for every input and never announces that it is wrong, so this detector
is only worth shipping if it reproduces Google DeepMind's values exactly. The
three expected means in `tests/data/synthid_bio_test_sequences.fa` come from
that project's own test file; nothing here is an expectation of ours.
"""
from pathlib import Path

import numpy as np
import pytest

from biointel import core_sequence_watermark as wm

DATA = Path(__file__).resolve().parent / "data" / "synthid_bio_test_sequences.fa"

#: ngram_len=4 with 25 zero keys, the settings the published values used.
GOLDEN = {"test_seq_1": 0.7286, "test_seq_2": 0.7714,
          "test_seq_3_multichain": 0.5512}
KEYS = [0] * 25
NGRAM = 4


@pytest.fixture(scope="module")
def scored():
    return wm.scan(DATA, KEYS, NGRAM)


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_the_published_mean_g_value_is_reproduced_exactly(scored, name):
    row = next(r for r in scored["sequences"] if r["name"] == name)
    assert row["mean_g_value"] == pytest.approx(GOLDEN[name], abs=5e-5)


def test_the_wrong_keys_put_a_watermarked_sequence_back_at_chance():
    """The keys are the whole mechanism: with the wrong ones there is nothing
    to find, which is also why a score at chance proves nothing."""
    wrong = wm.scan(DATA, [7] * 25, NGRAM)
    for row in wrong["sequences"]:
        assert abs(row["mean_g_value"] - 0.5) < 0.1
        assert row["evidence"].startswith("no evidence")


def test_the_wrong_ngram_length_also_finds_nothing():
    other = wm.scan(DATA, KEYS, 6)
    for row in other["sequences"]:
        assert abs(row["mean_g_value"] - 0.5) < 0.1


def test_an_unmarked_sequence_sits_at_chance():
    """A random sequence should average 0.5 to within sampling error."""
    rng = np.random.default_rng(20261125)
    residues = "".join(rng.choice(list("ACDEFGHIKLMNPQRSTVWY"), size=4000))
    row = wm.score_sequence(residues, KEYS, NGRAM, "random")
    spread = 0.5 / np.sqrt(row["g_value_count"])
    assert abs(row["mean_g_value"] - 0.5) < 4 * spread
    assert row["evidence"].startswith("no evidence")


def test_keys_must_be_supplied():
    with pytest.raises(ValueError) as problem:
        wm.parse_keys("")
    assert "keys" in str(problem.value).lower()


def test_a_sequence_shorter_than_the_ngram_is_refused():
    with pytest.raises(ValueError) as problem:
        wm.score_sequence("MKV", KEYS, 8)
    assert "n-gram" in str(problem.value)


def test_characters_outside_the_alphabet_are_dropped_not_substituted():
    """compute_g_values skips them, and a token inserted where the generator
    had none shifts every n-gram after it."""
    plain = wm.tokenise("MKVLA")
    broken = wm.tokenise("MKV/LA")
    assert np.array_equal(plain, broken)
    assert wm.tokenise("MKVXLA").size == 6     # X is a real token


def test_fasta_comment_lines_are_not_read_as_sequence():
    entries = wm.read_fasta("; a comment\n>one\nMKVLA\n")
    assert entries == [("one", "MKVLA")]


def test_a_bare_sequence_with_no_header_is_accepted():
    assert wm.read_fasta("MKVLA\nMKVLA") == [("sequence", "MKVLAMKVLA")]


def test_the_statistics_match_the_null_they_claim(scored):
    row = scored["sequences"][0]
    expected_z = ((row["mean_g_value"] - 0.5)
                  / (0.5 / np.sqrt(row["g_value_count"])))
    assert row["z_score"] == pytest.approx(expected_z, abs=0.01)
    assert row["g_value_count"] == row["ngram_count"] * row["watermark_depth"]
    assert row["watermark_depth"] == len(KEYS)
    assert 0.0 <= row["p_value"] <= 1.0


def test_scoring_several_sequences_corrects_for_multiple_testing(scored):
    assert "Benjamini" in scored["multiple_testing"]
    for row in scored["sequences"]:
        assert row["p_value_fdr_adjusted"] >= row["p_value"]


def test_one_sequence_is_not_corrected():
    single = wm.scan(">one\n" + "ACDEFGHIKLMNPQRSTVWY" * 20, KEYS, NGRAM)
    assert "not applied" in single["multiple_testing"]
    assert "p_value_fdr_adjusted" not in single["sequences"][0]


def test_benjamini_hochberg_is_monotonic_and_bounded():
    values = [0.001, 0.01, 0.04, 0.2, 0.9]
    adjusted = wm.benjamini_hochberg(values)
    assert all(a >= p for a, p in zip(adjusted, values))
    assert adjusted == sorted(adjusted)
    assert all(a <= 1.0 for a in adjusted)
    assert wm.benjamini_hochberg([]) == []


def test_repeated_contexts_are_counted_and_flagged(scored):
    """The multichain record is one chain written twice, so about half its
    n-grams repeat a context and the verdict has to say so."""
    row = next(r for r in scored["sequences"]
               if r["name"] == "test_seq_3_multichain")
    assert row["repeated_context_fraction"] > 0.2
    assert "independent evidence" in row["evidence"]
    single = next(r for r in scored["sequences"] if r["name"] == "test_seq_1")
    assert single["repeated_contexts"] == 0
    assert "independent evidence" not in single["evidence"]


def test_the_report_refuses_to_turn_chance_into_innocence(scored):
    text = scored["limitations"].lower()
    assert "not shown to be natural" in text
    row = scored["sequences"][0]
    assert "absence of evidence" in row["limitations"].lower()
    assert "biosecurity" in text or "safety" in text


def test_the_source_and_its_licence_are_named():
    sources = wm.reference()
    joined = " ".join(entry["citation"] for entry in sources)
    assert "SynthID Bio" in joined
    assert "Apache" in joined
    assert any(entry["doi"] for entry in sources)


def test_the_hash_seed_depends_on_the_keys():
    assert wm.hash_seed([0] * 25) != wm.hash_seed([1] * 25)
    assert wm.hash_seed([1, 2]) != wm.hash_seed([2, 1])
    assert 0 <= wm.hash_seed([0]) < 2 ** 63 - 1


def test_negative_keys_are_accepted_as_the_original_accepts_them():
    """Keys are int64 in the original, so a negative key is legal and must
    not fall over on the unsigned arithmetic used here."""
    values = wm.g_values("ACDEFGHIKLMNPQRSTVWY" * 5, [-3, 7], 4)
    assert set(np.unique(values)) <= {0, 1}
