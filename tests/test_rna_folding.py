"""RNA secondary-structure checks against thermodynamics, not against the code.

Every expected value here follows either from the Turner nearest-neighbour model's
own constraints (a hairpin loop cannot be shorter than three nucleotides, pairs are
complementary, brackets balance) or from physics that must hold whatever the
implementation does: the ensemble free energy can never be above the minimum free
energy, and heating a structure destabilises it.
"""
import pytest

from biointel import core_rnafold as rf


@pytest.fixture(scope="module")
def _vienna():
    return pytest.importorskip("RNA")


def _pairs_from_dot_bracket(structure: str):
    stack, pairs = [], []
    for i, ch in enumerate(structure):
        if ch == "(":
            stack.append(i)
        elif ch == ")":
            pairs.append((stack.pop(), i))
    assert not stack, "unbalanced dot-bracket string"
    return pairs


def test_a_simple_hairpin_folds_into_a_stem_and_loop(_vienna):
    res = rf.fold_rna("GGGGAAACCCC")
    assert res["mfe_structure_dot_bracket"] == "((((...))))"
    assert res["mfe_energy_kcal_mol"] < 0
    assert res["length_nt"] == 11


def test_pairs_are_complementary_and_the_loop_is_at_least_three_nt(_vienna):
    """Both are hard constraints of the model, not outputs to be taken on trust."""
    res = rf.fold_rna("GCGCGCAAAGCGCGC")
    seq = res["sequence_rna_5_to_3"]
    allowed = {("G", "C"), ("C", "G"), ("A", "U"), ("U", "A"), ("G", "U"), ("U", "G")}
    for i, j in _pairs_from_dot_bracket(res["mfe_structure_dot_bracket"]):
        assert (seq[i], seq[j]) in allowed, f"{seq[i]}-{seq[j]} is not a valid pair"
        assert j - i - 1 >= 3, f"hairpin loop of {j - i - 1} nt is sterically impossible"


def test_the_ensemble_can_never_sit_above_the_minimum(_vienna):
    """The partition function sums over every structure, the MFE is one of them."""
    for seq in ("GGGGAAACCCC", "GCGCGCAAAGCGCGC", "AUGGCCAUUGUAAUGGGCCGCUGAAAGGGUGCCCGAUAG"):
        res = rf.fold_rna(seq)
        assert res["ensemble_free_energy_kcal_mol"] <= res["mfe_energy_kcal_mol"] + 1e-9, seq


def test_the_ensemble_stays_below_the_minimum_on_a_long_transcript(_vienna):
    """Partition-function scaling is where long sequences go wrong, so check there."""
    import random
    random.seed(7)
    seq = "".join(random.choice("ACGU") for _ in range(1800))
    res = rf.fold_rna(seq)
    assert res["length_nt"] == 1800
    assert res["ensemble_free_energy_kcal_mol"] <= res["mfe_energy_kcal_mol"] + 1e-9


def test_heating_destabilises_the_structure(_vienna):
    cold = rf.fold_rna("GGGGAAACCCC", temperature_c=20.0)
    warm = rf.fold_rna("GGGGAAACCCC", temperature_c=70.0)
    assert cold["mfe_energy_kcal_mol"] < warm["mfe_energy_kcal_mol"]
    assert cold["temperature_c"] == 20.0 and warm["temperature_c"] == 70.0


def test_gc_pairs_hold_more_strongly_than_au_pairs(_vienna):
    """Three hydrogen bonds against two — a stem of G-C must beat the same stem of A-U."""
    gc = rf.fold_rna("GGGGGGAAAACCCCCC")
    au = rf.fold_rna("AAAAAAAAAAUUUUUUUUUU")
    assert gc["mfe_energy_kcal_mol"] < au["mfe_energy_kcal_mol"]


def test_a_sequence_that_cannot_pair_stays_open(_vienna):
    res = rf.fold_rna("AAAAAAAAAAAA")
    assert set(res["mfe_structure_dot_bracket"]) == {"."}
    assert res["mfe_energy_kcal_mol"] == pytest.approx(0.0, abs=1e-9)
    assert res["base_pairs_above_probability_cutoff"] == []


def test_dna_input_is_converted_to_rna(_vienna):
    dna = rf.fold_rna("GGGGTTTCCCC")
    rna = rf.fold_rna("GGGGUUUCCCC")
    assert "T" not in dna["sequence_rna_5_to_3"]
    assert dna["sequence_rna_5_to_3"] == rna["sequence_rna_5_to_3"]
    assert dna["mfe_energy_kcal_mol"] == rna["mfe_energy_kcal_mol"]


def test_one_fasta_record_is_accepted_and_several_are_refused(_vienna):
    res = rf.fold_rna(">hairpin\nGGGGAAA\nCCCC\n")
    assert res["sequence_rna_5_to_3"] == "GGGGAAACCCC"
    with pytest.raises(ValueError):
        rf.fold_rna(">a\nGGGGAAACCCC\n>b\nGGGGAAACCCC\n")


def test_base_pair_probabilities_are_probabilities(_vienna):
    res = rf.fold_rna("GCGCGCAAAGCGCGC", probability_cutoff=0.01)
    pairs = res["base_pairs_above_probability_cutoff"]
    assert pairs, "a stable stem must have pairs above a 1% cutoff"
    for pair in pairs:
        assert 0.01 <= pair["probability"] <= 1.0
        assert 1 <= pair["left_position_1based"] < pair["right_position_1based"] <= res["length_nt"]
    assert pairs == sorted(pairs, key=lambda p: (-p["probability"],
                                                 p["left_position_1based"],
                                                 p["right_position_1based"]))


def test_a_higher_cutoff_cannot_return_more_pairs(_vienna):
    loose = rf.fold_rna("GCGCGCAAAGCGCGC", probability_cutoff=0.01)
    tight = rf.fold_rna("GCGCGCAAAGCGCGC", probability_cutoff=0.90)
    assert len(tight["base_pairs_above_probability_cutoff"]) <= \
           len(loose["base_pairs_above_probability_cutoff"])


@pytest.mark.parametrize("bad", ["", "ACG", "ACGUN", "ACGU ACGX", "123"])
def test_unusable_sequences_are_refused(_vienna, bad):
    with pytest.raises(ValueError):
        rf.fold_rna(bad)


def test_too_long_a_sequence_is_refused_rather_than_attempted(_vienna):
    with pytest.raises(ValueError):
        rf.fold_rna("A" * 2001)


@pytest.mark.parametrize("temp", [-11.0, 101.0, float("nan")])
def test_impossible_temperatures_are_refused(_vienna, temp):
    with pytest.raises(ValueError):
        rf.fold_rna("GGGGAAACCCC", temperature_c=temp)


@pytest.mark.parametrize("cutoff", [-0.1, 1.1, float("nan")])
def test_impossible_cutoffs_are_refused(_vienna, cutoff):
    with pytest.raises(ValueError):
        rf.fold_rna("GGGGAAACCCC", probability_cutoff=cutoff)


def test_the_result_names_its_model_and_its_limits(_vienna):
    res = rf.fold_rna("GGGGAAACCCC")
    assert "ViennaRNA" in res["method"]
    assert "Turner" in res["method"]
    assert "pseudoknot" in res["limitations"].lower()
    assert "not measured structures" in res["limitations"]


def test_centroid_is_reported_with_its_distance(_vienna):
    res = rf.fold_rna("GCGCGCAAAGCGCGC")
    assert len(res["centroid_structure_dot_bracket"]) == res["length_nt"]
    assert res["centroid_distance"] >= 0.0
    _pairs_from_dot_bracket(res["centroid_structure_dot_bracket"])
