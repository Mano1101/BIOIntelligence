"""Restriction digestion, ligation, Gibson and Golden Gate."""
import random

import pytest

from biointel import core_cloning as cloning
from biointel.core_molecular_workbench import reverse_complement


def body(n, seed=0, avoid=()):
    rng = random.Random(seed)
    while True:
        seq = "".join(rng.choice("ACGT") for _ in range(n))
        if not any(a in seq or reverse_complement(a) in seq for a in avoid):
            return seq


# ------------------------------------------------------------------ enzymes
def test_every_enzyme_has_a_site_and_a_cut_description():
    for name, rec in cloning.ENZYMES.items():
        assert set(rec["site"]) <= set("ACGT"), name
        assert rec["note"], name
        assert 0 <= rec["cut_top"] <= len(rec["site"]) + 12, name


def test_aliases_resolve():
    assert cloning.enzyme("Esp3I")["name"] == "BsmBI"
    assert cloning.enzyme("bsai")["name"] == "BsaI"


def test_unknown_enzyme_names_the_known_ones():
    with pytest.raises(ValueError) as err:
        cloning.enzyme("NotAnEnzyme")
    assert "EcoRI" in str(err.value)


# ----------------------------------------------------------------- digestion
def test_ecori_leaves_a_five_prime_aatt_overhang():
    result = cloning.digest("TTTT" + "GAATTC" + "AAAA", ["EcoRI"])
    left, right = result["fragment_objects"]
    assert right.left.kind == "5' overhang"
    assert right.left.top_strand == "AATT"
    assert left.right.joins(right.left)


def test_kpni_leaves_a_three_prime_overhang():
    result = cloning.digest("TTTT" + "GGTACC" + "AAAA", ["KpnI"])
    left, right = result["fragment_objects"]
    assert right.left.kind == "3' overhang"
    assert left.right.joins(right.left)


def test_matching_letters_on_opposite_chemistry_do_not_join():
    """HindIII and SacI both leave AGCT -- as a 5' and a 3' overhang."""
    hind = cloning.digest("TTTT" + "AAGCTT" + "AAAA", ["HindIII"])["fragment_objects"]
    sac = cloning.digest("TTTT" + "GAGCTC" + "AAAA", ["SacI"])["fragment_objects"]
    assert hind[0].right.top_strand == sac[0].right.top_strand == "AGCT"
    assert not hind[0].right.joins(sac[1].left)


def test_compatible_groups_never_mix_chemistries():
    for group in cloning.COMPATIBLE_GROUPS:
        kinds = set()
        for name in group:
            if name not in cloning.ENZYMES:
                continue
            rec = cloning.ENZYMES[name]
            kinds.add("5" if rec["cut_bottom"] > rec["cut_top"] else "3")
        assert len(kinds) <= 1, group


def test_bamhi_and_bglii_ends_join():
    bam = cloning.digest("TTTT" + "GGATCC" + "AAAA", ["BamHI"])["fragment_objects"]
    bgl = cloning.digest("TTTT" + "AGATCT" + "AAAA", ["BglII"])["fragment_objects"]
    assert bam[0].right.joins(bgl[1].left)


def test_circular_digest_gives_one_fragment_per_cut():
    seq = body(400, seed=1, avoid=("GAATTC",))
    plasmid = seq[:100] + "GAATTC" + seq[100:250] + "GAATTC" + seq[250:]
    result = cloning.digest(plasmid, ["EcoRI"], circular=True)
    assert len(result["fragment_objects"]) == 2
    assert sum(len(f.sequence) for f in result["fragment_objects"]) == len(plasmid)


def test_linear_digest_keeps_total_length():
    seq = body(300, seed=2, avoid=("GGATCC",))
    linear = seq[:80] + "GGATCC" + seq[80:]
    result = cloning.digest(linear, ["BamHI"])
    assert sum(len(f.sequence) for f in result["fragment_objects"]) == len(linear)


def test_no_site_returns_the_whole_sequence_and_says_so():
    result = cloning.digest("AAAACCCCGGGGTTTT", ["EcoRI"])
    assert len(result["fragment_objects"]) == 1
    assert "No recognition site" in result["note"]


def test_site_map_finds_sites_on_the_minus_strand():
    # NdeI is palindromic; BsaI is not, so it must be found both ways round.
    plus = cloning.site_map("TTT" + "GGTCTC" + "AAA", ["BsaI"])
    minus = cloning.site_map("TTT" + "GAGACC" + "AAA", ["BsaI"])
    assert [h["strand"] for h in plus] == ["+"]
    assert [h["strand"] for h in minus] == ["-"]


# ------------------------------------------------------------------ ligation
def test_blunt_ends_are_warned_about():
    result = cloning.digest("TTTT" + "GATATC" + "AAAA", ["EcoRV"])
    report = cloning.ligation_options(result["fragment_objects"])
    assert any("Blunt ligation" in w for w in report["warnings"])


# -------------------------------------------------------------------- Gibson
def _gibson_set(seed=7, overlap=25):
    a, b, v = body(300, seed), body(280, seed + 1), body(400, seed + 2)
    first = a
    second = a[-overlap:] + b
    third = b[-overlap:] + v + a[:overlap]
    return [("insert1", first), ("insert2", second), ("vector", third)]


def test_gibson_joins_on_homology_and_closes_the_circle():
    result = cloning.gibson_assemble(_gibson_set())
    assert result["assembles"]
    assert result["product_topology"] == "circular"
    assert result["product_length_bp"] == 300 + 280 + 400
    assert [j["overlap_bp"] for j in result["junctions"]] == [25, 25]


def test_gibson_names_the_junction_that_cannot_form():
    parts = _gibson_set()
    parts[1] = ("insert2", body(280, 99))        # homology removed
    result = cloning.gibson_assemble(parts)
    assert not result["assembles"]
    assert any("insert1 -> insert2" in b for b in result["blocked"])


def test_gibson_flags_a_repeated_overlap():
    shared = body(25, 40)
    a, b, c = body(200, 41), body(200, 42), body(200, 43)
    parts = [("one", a + shared), ("two", shared + b + shared),
             ("three", shared + c)]
    result = cloning.gibson_assemble(parts, circular=False)
    assert any("more than one order" in b for b in result["blocked"])


def test_gibson_warns_on_an_at_rich_overlap():
    overlap = "ATATATATATATATATATAT"
    parts = [("one", body(200, 50) + overlap), ("two", overlap + body(200, 51))]
    result = cloning.gibson_assemble(parts, circular=False)
    assert any("overlap Tm" in w for w in result["warnings"])


def test_gibson_primers_carry_the_neighbours_end():
    parts = _gibson_set()
    design = cloning.design_gibson_primers(parts, overlap=20, anneal=20)
    for primer, (name, seq) in zip(design["primers"], parts):
        assert primer["forward_primer"].endswith(seq[:20])
        assert len(primer["forward_primer"]) == 40


def test_gibson_primer_overlap_below_the_minimum_is_refused():
    with pytest.raises(ValueError) as err:
        cloning.design_gibson_primers(_gibson_set(), overlap=8)
    assert "15" in str(err.value)


# -------------------------------------------------------------- Golden Gate
def _gg_part(name, inner, left, right):
    return {"name": name, "circular": False,
            "sequence": "TTGGTCTCA" + left + inner + right + "AGAGACCTT"}


def _gg_set():
    avoid = ("GGTCTC",)
    return [_gg_part("promoter", body(120, 60, avoid), "AATG", "TTCG"),
            _gg_part("cds", body(300, 61, avoid), "TTCG", "GCTT"),
            _gg_part("vector", body(500, 62, avoid), "GCTT", "AATG")]


def test_golden_gate_orders_parts_by_their_fusion_sites():
    parts = _gg_set()
    result = cloning.golden_gate_assemble([parts[2], parts[0], parts[1]], "BsaI")
    assert result["assembles"]
    assert result["product_topology"] == "circular"
    assert result["assembly_order"] == ["vector", "promoter", "cds"]


def test_golden_gate_product_length_counts_each_fusion_site_once():
    """Each four-base fusion site belongs to one junction, not to two parts.

    A released part is its body plus one fusion site (the cut puts the other
    one on the neighbour), so the three parts carry 124 + 304 + 504 bases and
    the three junctions -- two inside the chain and one closing the circle --
    each merge four of them away.
    """
    result = cloning.golden_gate_assemble(_gg_set(), "BsaI")
    released = (120 + 4) + (300 + 4) + (500 + 4)
    assert result["product_length_bp"] == released - 4 * 3 == 920


def test_golden_gate_refuses_a_palindromic_fusion_site():
    parts = [_gg_part("a", body(100, 70, ("GGTCTC",)), "AATT", "TTCG"),
             _gg_part("b", body(100, 71, ("GGTCTC",)), "TTCG", "AATT")]
    result = cloning.golden_gate_assemble(parts, "BsaI")
    assert any("palindromic" in b for b in result["blocked"])


def test_golden_gate_refuses_a_reused_fusion_site():
    parts = [_gg_part("a", body(100, 72, ("GGTCTC",)), "AATG", "TTCG"),
             _gg_part("b", body(100, 73, ("GGTCTC",)), "TTCG", "AATG"),
             _gg_part("c", body(100, 74, ("GGTCTC",)), "AATG", "TTCG")]
    result = cloning.golden_gate_assemble(parts, "BsaI")
    assert any("is used" in b for b in result["blocked"])


def test_golden_gate_reports_an_undomesticated_internal_site():
    inner = body(100, 75, ("GGTCTC",)) + "GGTCTC" + body(60, 76, ("GGTCTC",))
    parts = [_gg_part("dirty", inner, "AATG", "TTCG"),
             _gg_part("clean", body(100, 77, ("GGTCTC",)), "TTCG", "AATG")]
    result = cloning.golden_gate_assemble(parts, "BsaI")
    assert any("domestic" in n.lower() or "sites" in n for n in result["notes"]) \
        or result["blocked"]


def test_golden_gate_needs_a_type_iis_enzyme():
    with pytest.raises(ValueError) as err:
        cloning.golden_gate_assemble(_gg_set(), "EcoRI")
    assert "type IIS" in str(err.value)


def test_a_part_with_one_site_is_refused_by_name():
    parts = _gg_set()
    parts[0]["sequence"] = "TTGGTCTCAAATG" + body(120, 80, ("GGTCTC",))
    result = cloning.golden_gate_assemble(parts, "BsaI")
    assert any("promoter carries 1" in b for b in result["blocked"])


def test_results_always_carry_their_limitations():
    for payload in (cloning.digest("GAATTCAAAA", ["EcoRI"]),
                    cloning.gibson_assemble(_gibson_set()),
                    cloning.golden_gate_assemble(_gg_set(), "BsaI")):
        assert payload["limitations"]


# ------------------------------------------------- one enzyme universe
def test_an_enzyme_outside_the_built_in_table_comes_from_rebase():
    """The Cloning tab must not know fewer enzymes than Sequence Analysis."""
    rec = cloning.enzyme("AatII")
    assert rec["site"] == "GACGTC"
    assert "REBASE" in rec["note"]


def test_a_rebase_enzyme_digests_with_the_right_end():
    result = cloning.digest("AAAA" + "GACGTC" + "TTTT", ["AatII"])
    right = result["fragment_objects"][1].left
    assert right.kind == "3' overhang"
    assert right.top_strand == "ACGT"


def test_a_blunt_rebase_enzyme_gives_blunt_ends():
    result = cloning.digest("AAAA" + "TCGCGA" + "TTTT", ["NruI"])
    assert result["fragment_objects"][0].right.kind == "blunt"


def test_a_degenerate_site_is_refused_rather_than_guessed():
    with pytest.raises(ValueError):
        cloning.enzyme("HincII")      # GTYRAC -- not a plain ACGT string


def test_a_name_that_is_not_an_enzyme_still_fails_clearly():
    with pytest.raises(ValueError) as err:
        cloning.enzyme("Banana")
    assert "REBASE" in str(err.value)
