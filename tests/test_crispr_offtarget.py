"""Off-target scanning: exhaustive within the budget, honest about the rest."""
import random

import pytest

from biointel import core_crispr_offtarget as off

GUIDE = "GACCTGGAGTTCGACTACAA"


def random_dna(n, seed):
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(n))


def brute_force(target, guide, budget):
    """The definition the index has to agree with."""
    total = 0
    for strand in ("+", "-"):
        seq = target if strand == "+" else off._rc(target)
        for i in range(len(seq) - len(guide) - 2):
            protospacer = seq[i:i + len(guide)]
            pam = seq[i + len(guide):i + len(guide) + 3]
            if len(pam) == 3 and pam[1:] == "GG" and sum(
                    a != b for a, b in zip(protospacer, guide)) <= budget:
                total += 1
    return total


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("budget", [0, 2, 4])
def test_the_index_finds_exactly_what_brute_force_finds(seed, budget):
    target = random_dna(20000, seed)
    result = off.scan_offtargets(GUIDE, target, max_mismatches=budget,
                                 max_hits=10 ** 6)
    assert result["total_hits"] == brute_force(target, GUIDE, budget)


def test_a_planted_site_is_found_with_its_position_and_alignment():
    target = random_dna(5000, 11)
    target = target[:1000] + GUIDE + "TGG" + target[1023:]
    result = off.scan_offtargets(GUIDE, target, max_mismatches=0)
    assert result["total_hits"] == 1
    hit = result["hits"][0]
    assert hit["start_1based"] == 1001
    assert hit["strand"] == "+"
    assert hit["alignment"] == "." * 20


def test_a_site_on_the_minus_strand_is_reported_in_plus_strand_coordinates():
    target = random_dna(5000, 12)
    insert = off._rc(GUIDE + "AGG")
    target = target[:2000] + insert + target[2023:]
    result = off.scan_offtargets(GUIDE, target, max_mismatches=0)
    assert result["total_hits"] == 1
    hit = result["hits"][0]
    assert hit["strand"] == "-"
    assert target[hit["start_1based"] - 1:hit["end_1based"]] == off._rc(GUIDE)


def test_seed_mismatches_are_counted_at_the_pam_proximal_end():
    target = random_dna(3000, 13)
    # GUIDE starts "GA", so swapping the pair gives two real mismatches
    # at the PAM-distal end, well away from the seed.
    seed_hit = "AG" + GUIDE[2:]
    target = target[:500] + seed_hit + "CGG" + target[523:]
    result = off.scan_offtargets(GUIDE, target, max_mismatches=2)
    hit = [h for h in result["hits"] if h["mismatches"] == 2][0]
    assert hit["seed_mismatches"] == 0
    assert hit["mismatch_positions"] == [1, 2]


def test_a_site_without_a_pam_is_not_a_site():
    target = random_dna(3000, 14)
    target = target[:800] + GUIDE + "TAA" + target[823:]
    assert off.scan_offtargets(GUIDE, target, max_mismatches=0)["total_hits"] == 0


def test_cas12a_reads_its_pam_on_the_other_side():
    guide = "TCTACTATTGCCTGAAAGTGAACC"
    target = random_dna(3000, 15)
    target = target[:900] + "TTTA" + guide + target[928:]
    result = off.scan_offtargets(guide, target, nuclease="AsCas12a",
                                 max_mismatches=0)
    assert result["pam_side"] == "5'"
    assert result["total_hits"] == 1
    assert result["hits"][0]["pam"] == "TTTA"


def test_a_guide_containing_n_is_refused_rather_than_matched_everywhere():
    with pytest.raises(ValueError) as err:
        off.scan_offtargets("GACCTGGAGTTCGACTACNN", random_dna(1000, 16))
    assert "N" in str(err.value)


def test_an_absurd_mismatch_budget_is_refused():
    with pytest.raises(ValueError):
        off.scan_offtargets(GUIDE, random_dna(1000, 17), max_mismatches=12)


def test_the_result_says_what_it_does_not_do():
    result = off.scan_offtargets(GUIDE, random_dna(2000, 18), max_mismatches=2)
    joined = " ".join(result["limitations"]).lower()
    assert "cfd" in joined or "mit score" in joined
    assert "bulge" in joined
    assert "reference supplied" in joined


def test_no_perfect_match_is_called_out():
    result = off.scan_offtargets(GUIDE, random_dna(4000, 19), max_mismatches=4)
    if result["perfect_matches"] == 0 and result["total_hits"]:
        assert "not in the reference" in result["interpretation"]


def test_a_fasta_file_can_be_searched(tmp_path):
    path = tmp_path / "ref.fasta"
    target = random_dna(2000, 20)
    target = target[:300] + GUIDE + "AGG" + target[323:]
    path.write_text(f">chrDemo demo contig\n{target}\n", encoding="utf-8")
    result = off.scan_offtargets(GUIDE, str(path), max_mismatches=0)
    assert result["total_hits"] == 1
    assert result["hits"][0]["sequence_name"] == "chrDemo"


def test_hit_cap_is_reported_rather_than_silently_applied():
    target = GUIDE + "AGG"
    target = target * 200
    result = off.scan_offtargets(GUIDE, target, max_mismatches=0, max_hits=10)
    assert result["truncated"] is True
    assert result["total_hits"] == 10
