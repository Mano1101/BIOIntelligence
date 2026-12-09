"""Guide-site enumeration across the nuclease family.

The module used to handle SpCas9 only. The tests that matter most here are
the ones about Cas12a, because its PAM sits on the 5' side of the
protospacer and a scanner written for Cas9 gets those sites wrong rather
than missing them — the worst kind of failure, since the output still looks
like a list of guides.

Coordinates are checked against sequences built so the answer is known by
construction, on both strands, rather than against whatever the code
happens to return.
"""
import pytest

from biointel import core_gene_editing as ge


def test_the_family_covers_more_than_one_enzyme():
    assert len(ge.NUCLEASES) >= 20
    sides = {n.pam_side for n in ge.NUCLEASES.values()}
    assert sides == {"3prime", "5prime"}, \
        "both PAM orientations have to be represented"


@pytest.mark.parametrize("key", sorted(ge.NUCLEASES))
def test_every_nuclease_states_where_its_pam_came_from(key):
    nuclease = ge.NUCLEASES[key]
    assert nuclease.reference and len(nuclease.reference) > 15, \
        f"{nuclease.name}: no source for its PAM"
    assert nuclease.note and len(nuclease.note) > 25
    assert set(nuclease.pam) <= set(ge.IUPAC), \
        f"{nuclease.name}: PAM {nuclease.pam} has a non-IUPAC character"
    assert 17 <= nuclease.guide_length <= 25


def test_the_well_known_pams_are_the_published_ones():
    """Each of these is the motif the enzyme is defined by; a typo here
    would silently produce guides that do not cut."""
    expected = {
        "SpCas9": "NGG", "SaCas9": "NNGRRT", "SaCas9-KKH": "NNNRRT",
        "SpCas9-NG": "NG", "SpG": "NGN", "SpRY": "NRN",
        "SpCas9-VQR": "NGA", "SpCas9-VRER": "NGCG", "SpCas9-EQR": "NGAG",
        "ScCas9": "NNG", "NmeCas9": "NNNNGATT", "Nme2Cas9": "NNNNCC",
        "CjCas9": "NNNNRYAC", "FnCas9": "YG", "SauriCas9": "NNGG",
        "SauriCas9-KKH": "NNRG", "AsCas12a": "TTTV", "LbCas12a": "TTTV",
        "Mb3Cas12a": "TTV",
    }
    for name, pam in expected.items():
        assert ge.get_nuclease(name).pam == pam, f"{name} PAM is wrong"


def test_cas12a_reads_its_pam_on_the_five_prime_side():
    for name in ("AsCas12a", "LbCas12a", "enAsCas12a", "Mb3Cas12a"):
        assert ge.get_nuclease(name).pam_side == "5prime"
    for name in ("SpCas9", "SaCas9", "Nme2Cas9"):
        assert ge.get_nuclease(name).pam_side == "3prime"


def test_an_alias_resolves():
    assert ge.get_nuclease("Cpf1").name == "AsCas12a"
    assert ge.get_nuclease("Cas9").name == "SpCas9"
    assert ge.get_nuclease("KKH SaCas9").name == "SaCas9-KKH"


def test_an_unknown_nuclease_lists_what_is_available():
    with pytest.raises(ValueError) as caught:
        ge.get_nuclease("Cas99")
    assert "SpCas9" in str(caught.value) and "AsCas12a" in str(caught.value)


# --------------------------------------------------------------------------
# coordinates, known by construction
# --------------------------------------------------------------------------

def test_a_single_spcas9_site_is_found_at_the_built_position():
    guide = "ACGTACGTACGTACGTACGT"          # 20 nt, no NGG inside
    sequence = "AAAA" + guide + "TGG" + "AAAA"
    result = ge.enumerate_sites(sequence, "SpCas9")
    plus = [s for s in result["candidate_sites"] if s["strand"] == "+"]
    assert any(s["protospacer"] == guide and s["pam"] == "TGG"
               and s["start_1based"] == 5 and s["end_1based"] == 24
               for s in plus), plus


def test_a_cas12a_site_puts_the_pam_before_the_guide():
    guide = "ACGACGACGACGACGACGACGAC"        # 23 nt
    sequence = "AAAA" + "TTTA" + guide + "AAAA"
    result = ge.enumerate_sites(sequence, "AsCas12a")
    plus = [s for s in result["candidate_sites"] if s["strand"] == "+"]
    assert any(s["pam"] == "TTTA" and s["protospacer"] == guide
               and s["start_1based"] == 9 and s["end_1based"] == 31
               for s in plus), plus


def test_the_same_sequence_gives_different_sites_to_the_two_families():
    """The whole reason for supporting both: a T-rich region is Cas12a
    territory and a Cas9 scanner finds little there."""
    at_rich = "TTTA" + "ACGACGACGACGACGACGACGAC" + "TTTATTTATTTATTTA"
    cas12a = ge.enumerate_sites(at_rich, "AsCas12a")["site_count"]
    cas9 = ge.enumerate_sites(at_rich, "SpCas9")["site_count"]
    assert cas12a > 0
    assert cas12a > cas9


def test_a_minus_strand_site_is_reported_in_plus_strand_coordinates():
    guide = "ACGTACGTACGTACGTACGT"
    # On the minus strand this reads as guide + CCA -> revcomp gives TGG PAM.
    sequence = "AAAA" + "CCA" + ge._revcomp(guide) + "AAAA"
    result = ge.enumerate_sites(sequence, "SpCas9")
    minus = [s for s in result["candidate_sites"] if s["strand"] == "-"]
    assert minus, "the site on the reverse strand was missed"
    site = [s for s in minus if s["protospacer"] == guide][0]
    assert site["pam"] == "TGG"
    assert site["start_1based"] == 8 and site["end_1based"] == 27
    # And the coordinates really do point at the reverse complement there.
    clean = sequence.upper()
    span = clean[site["start_1based"] - 1:site["end_1based"]]
    assert ge._revcomp(span) == guide


def test_both_strands_are_searched():
    guide = "ACGTACGTACGTACGTACGT"
    sequence = ("AAAA" + guide + "TGG" + "AAAAAAAA"
                + "CCA" + ge._revcomp(guide) + "AAAA")
    strands = {s["strand"] for s in
               ge.enumerate_sites(sequence, "SpCas9")["candidate_sites"]}
    assert strands == {"+", "-"}


def test_an_ambiguous_base_in_the_pam_disqualifies_the_site():
    guide = "ACGTACGTACGTACGTACGT"
    result = ge.enumerate_sites("AAAA" + guide + "NGG", "SpCas9")
    assert all("N" not in s["pam"] for s in result["candidate_sites"])


def test_a_relaxed_pam_finds_at_least_as_many_sites_as_a_strict_one():
    sequence = "ACGTAGGCTTAGCCGATCGGATCGATCGGCTAGCTAGCATCGATCGGATCGGCTA" * 2
    counts = {name: ge.enumerate_sites(sequence, name)["site_count"]
              for name in ("SpCas9", "SpCas9-NG", "SpG", "SpRY")}
    assert counts["SpCas9-NG"] >= counts["SpCas9"]
    assert counts["SpG"] >= counts["SpCas9"]
    assert counts["SpRY"] >= counts["SpCas9"]


def test_a_restrictive_pam_finds_fewer():
    sequence = "ACGTAGGCTTAGCCGATCGGATCGATCGGCTAGCTAGCATCGATCGGATCGGCTA" * 2
    assert ge.enumerate_sites(sequence, "SpCas9-VRER")["site_count"] <= \
        ge.enumerate_sites(sequence, "SpCas9")["site_count"]


# --------------------------------------------------------------------------
# refusals and reporting
# --------------------------------------------------------------------------

def test_a_sequence_shorter_than_one_site_explains_the_arithmetic():
    result = ge.enumerate_sites("ACGTACGT", "SpCas9")
    assert result["candidate_sites"] == []
    assert "shorter than" in result["note"]
    assert "20 nt guide" in result["note"] and "3 nt PAM" in result["note"]


def test_protein_letters_are_refused_rather_than_scanned():
    with pytest.raises(ValueError) as caught:
        ge.enumerate_sites("MKWVTFISLLFLFSSAYS", "SpCas9")
    assert "A/C/G/T/N only" in str(caught.value)


def test_rna_is_accepted_and_read_as_dna():
    guide = "ACGUACGUACGUACGUACGU"
    result = ge.enumerate_sites("AAAA" + guide + "UGG", "SpCas9")
    assert result["candidate_sites"][0]["protospacer"] == guide.replace("U", "T")


def test_an_impossible_guide_length_is_refused():
    with pytest.raises(ValueError):
        ge.enumerate_sites("ACGT" * 30, "SpCas9", guide_length=5)
    with pytest.raises(ValueError):
        ge.enumerate_sites("ACGT" * 30, "SpCas9", guide_length=99)


def test_every_result_says_what_it_did_not_do():
    result = ge.enumerate_sites("ACGT" * 40, "SpCas9")
    joined = " ".join(result["limitations"])
    assert "No genome-wide off-target search" in joined
    assert "not site quality" in joined
    assert result["status"] == "candidate_site_enumeration_only"


def test_a_cas12a_result_warns_about_the_pam_side():
    joined = " ".join(ge.enumerate_sites("TTTA" + "ACGT" * 10,
                                         "AsCas12a")["limitations"])
    assert "5' side of the protospacer" in joined
    assert "written for Cas9 place it on the wrong side" in joined


def test_every_result_names_the_source_of_its_pam():
    for name in ("SpCas9", "SaCas9", "AsCas12a", "Nme2Cas9"):
        result = ge.enumerate_sites("ACGT" * 40, name)
        assert result["pam_reported_in"]


def test_gc_and_poly_t_are_reported_without_being_called_a_score():
    result = ge.enumerate_sites("ACGTACGTACGTACGTACGTTGG" * 3, "SpCas9")
    site = result["candidate_sites"][0]
    assert 0 <= site["gc_percent"] <= 100
    assert site["has_poly_t"] in (True, False)
    assert any("neither is an efficiency score" in line
               for line in result["limitations"])


def test_the_original_entry_point_still_works():
    guide = "ACGTACGTACGTACGTACGT"
    legacy = ge.enumerate_spcas9_sites("AAAA" + guide + "TGG")
    assert legacy["nuclease"] == "SpCas9"
    assert legacy["candidate_sites"]


# --------------------------------------------------------------------------
# comparison
# --------------------------------------------------------------------------

def test_comparing_nucleases_shows_which_can_reach_a_locus():
    at_rich = "TTTATTTATTTA" + "ACGACGACGACGACGACGACGAC" + "TTTATTTA"
    result = ge.compare_nucleases(at_rich)
    assert result["rows"]
    assert "AsCas12a" in result["reachable_by"]
    assert result["rows"] == sorted(result["rows"],
                                    key=lambda r: -r["sites"])


def test_the_comparison_warns_that_more_sites_is_not_better():
    result = ge.compare_nucleases("ACGT" * 30)
    assert "More sites is not better" in result["note"]
    assert "off-target search harder" in result["note"]


def test_the_comparison_names_the_nucleases_that_found_nothing():
    """A poly-A tract is a poly-T tract on the other strand, which is why
    the Cas12a family reaches it and the strict Cas9 PAMs do not. Both
    strands are searched, so 'no sites anywhere' is rarer than it looks."""
    result = ge.compare_nucleases("A" * 200)
    missed = set(result["nucleases_with_no_site"])
    assert {"SpCas9", "SpCas9-VRER", "SaCas9", "CjCas9", "AsCas12a"} <= missed
    reached = set(result["reachable_by"])
    assert "SpRY" in reached, "NRN matches AAA on the plus strand"
    assert "Cas12a (TTTN)" in reached, "TTTN matches the minus strand"


def test_a_minus_strand_only_hit_is_still_a_hit():
    """The reverse complement is a real target, and a scanner that only
    looks at the strand it was handed misses half the genome."""
    plus_only = ge.enumerate_sites("A" * 60, "Cas12a (TTTN)")
    assert plus_only["site_count"] > 0
    assert {s["strand"] for s in plus_only["candidate_sites"]} == {"-"}


def test_the_nuclease_list_is_presentable():
    rows = ge.list_nucleases()
    assert len(rows) == len(ge.NUCLEASES)
    first = rows[0]
    for column in ("nuclease", "PAM", "PAM side", "guide length", "origin",
                   "cut", "PAM reported in"):
        assert column in first
    assert {r["PAM side"] for r in rows} == {"5'", "3'"}
