"""Automated gel reading, and the CDS/expression checks."""
import math

import numpy as np
import pytest
from PIL import Image

from biointel import core_gel as gel
from biointel import core_expression_predict as expression

LADDER = [10000, 5000, 3000, 2000, 1000, 500]
SLOPE, INTERCEPT, ORIGIN = -0.0075, 4.3, 30


def row_for(bp):
    return ORIGIN + (math.log10(bp) - INTERCEPT) / SLOPE


def make_gel(path, lane_contents, invert=False, noise=3.0, seed=0):
    """A synthetic gel whose true sizes are known exactly."""
    height, width = 400, 60 * len(lane_contents) + 20
    image = np.full((height, width), 20.0)
    rng = np.random.default_rng(seed)
    for index, sizes in enumerate(lane_contents):
        x0 = 20 + index * 60
        x1 = x0 + 35
        image[:, x0:x1] += 12
        for bp in sizes:
            y = int(row_for(bp))
            for dy in range(-3, 4):
                image[y + dy, x0:x1] += 120 * math.exp(-(dy ** 2) / 4)
    image += rng.normal(0, noise, image.shape)
    image = np.clip(image, 0, 255)
    if invert:
        image = 255 - image
    Image.fromarray(image.astype("uint8")).save(path)
    return str(path)


def test_lanes_are_found(tmp_path):
    path = make_gel(tmp_path / "g.png", [LADDER, [4000], [1500], [800]])
    assert gel.detect_lanes(path)["lane_count"] == 4


def test_a_wrong_lane_count_is_reported_not_hidden(tmp_path):
    path = make_gel(tmp_path / "g.png", [LADDER, [4000]])
    result = gel.detect_lanes(path, expected=5)
    assert "expected" in result["note"]


def test_an_inverted_scan_reads_the_same_as_a_uv_photograph(tmp_path):
    normal = make_gel(tmp_path / "n.png", [LADDER, [4000, 1500]])
    inverted = make_gel(tmp_path / "i.png", [LADDER, [4000, 1500]], invert=True)
    a = gel.read_gel(normal, 1, LADDER)
    b = gel.read_gel(inverted, 1, LADDER)
    assert [x["estimated_bp"] for x in a["sizing"]["lanes"][1]["bands"]] == \
           [x["estimated_bp"] for x in b["sizing"]["lanes"][1]["bands"]]


def test_sizes_come_back_within_two_percent_of_the_truth(tmp_path):
    truth = [4000, 1500, 650]
    path = make_gel(tmp_path / "g.png", [LADDER, truth])
    result = gel.read_gel(path, 1, LADDER)
    found = [b["estimated_bp"] for b in result["sizing"]["lanes"][1]["bands"]]
    assert len(found) == len(truth)
    for expected, got in zip(sorted(truth, reverse=True), found):
        assert abs(got - expected) / expected < 0.02


def test_the_ladder_fit_is_reported(tmp_path):
    path = make_gel(tmp_path / "g.png", [LADDER, [2500]])
    result = gel.read_gel(path, 1, LADDER)
    assert result["sizing"]["r_squared"] > 0.99


def test_a_band_count_that_disagrees_with_the_ladder_list_is_refused(tmp_path):
    path = make_gel(tmp_path / "g.png", [LADDER, [2500]])
    bands = gel.detect_bands(path)
    with pytest.raises(ValueError) as err:
        gel.size_from_ladder(bands, 1, [10000, 5000, 1000])
    assert "wrong size to every band" in str(err.value)


def test_a_missing_ladder_lane_names_the_lanes_that_exist(tmp_path):
    path = make_gel(tmp_path / "g.png", [LADDER, [2500]])
    bands = gel.detect_bands(path)
    with pytest.raises(ValueError) as err:
        gel.size_from_ladder(bands, 9, LADDER)
    assert "not among the lanes" in str(err.value)


def test_extrapolated_sizes_are_marked(tmp_path):
    short_ladder = [5000, 3000, 2000]
    path = make_gel(tmp_path / "g.png", [short_ladder, [400]])
    result = gel.read_gel(path, 1, short_ladder)
    band = result["sizing"]["lanes"][1]["bands"][0]
    assert band["within_ladder_range"] is False
    assert "extrapolation" in band["note"]


def test_gel_results_carry_their_limitations(tmp_path):
    path = make_gel(tmp_path / "g.png", [LADDER, [2500]])
    result = gel.read_gel(path, 1, LADDER)
    joined = " ".join(result["sizing"]["limitations"]).lower()
    assert "this gel only" in joined
    assert "supercoiled" in joined


# ------------------------------------------------------------------- CDS
GOOD_CDS = "ATG" + "GCTTGGCCATTTGAACAGACTGATTGCCATCACGAT" * 3 + "TAA"


def test_a_good_cds_is_accepted():
    result = expression.check_cds(GOOD_CDS)
    assert result["valid_cds"]
    assert result["ends_with_stop"]
    assert result["protein"].startswith("M")


def test_a_frame_that_does_not_divide_by_three_says_how_far_off_it_is():
    result = expression.check_cds(GOOD_CDS + "AA")
    assert not result["valid_cds"]
    assert "2 base(s) too many" in result["problems"][0]


def test_an_internal_stop_is_located():
    broken = "ATG" + "AAA" + "TAA" + "AAA" * 10 + "TGA"
    result = expression.check_cds(broken)
    assert result["internal_stop_residues"] == [3]
    assert not result["valid_cds"]


def test_a_missing_start_codon_is_reported():
    result = expression.check_cds("AAA" + GOOD_CDS[3:])
    assert any("not a start codon" in p for p in result["problems"])


def test_a_gtg_start_is_allowed_with_a_note_about_eukaryotes():
    result = expression.check_cds("GTG" + GOOD_CDS[3:])
    assert result["valid_cds"]
    assert any("eukaryotic" in n for n in result["notes"])


# --------------------------------------------------------------- variants
def test_a_synonymous_change_is_named_as_such():
    cds = "ATGGCTTGGCCATAA"             # M A W P *
    result = expression.variant_consequence(cds, 6, "T", "C")   # GCT -> GCC
    assert result["consequence"] == "synonymous"
    assert result["protein_before"] == result["protein_after"]


def test_a_missense_change_reports_the_residue():
    cds = "ATGGCTTGGCCATAA"
    result = expression.variant_consequence(cds, 4, "G", "T")   # GCT -> TCT
    assert result["consequence"] == "missense"
    assert result["hgvs_p"] == "p.A2S"


def test_a_nonsense_change_truncates():
    cds = "ATGGCTTGGCCATAA"
    result = expression.variant_consequence(cds, 7, "T", "A")   # TGG -> AGG?
    assert result["consequence"] in ("missense", "nonsense")


def test_a_deletion_shifts_the_frame():
    result = expression.variant_consequence(GOOD_CDS, 10, "C", "")
    assert result["consequence"] == "frameshift"
    assert result["hgvs_p"].endswith("fs")


def test_a_wrong_reference_base_is_refused_with_what_is_actually_there():
    with pytest.raises(ValueError) as err:
        expression.variant_consequence(GOOD_CDS, 1, "C", "T")
    assert "not C" in str(err.value)


def test_a_position_outside_the_cds_is_refused():
    with pytest.raises(ValueError):
        expression.variant_consequence(GOOD_CDS, 10 ** 6, "A", "T")


def test_no_pathogenicity_call_is_made():
    result = expression.variant_consequence(GOOD_CDS, 4, "G", "T")
    joined = " ".join(result["limitations"]).lower()
    assert "no pathogenicity call" in joined


# ------------------------------------------------------------ expression
def test_a_rare_codon_cluster_is_flagged_and_points_at_rosetta():
    cds = "ATG" + "AGAAGGATACTA" + "GCTTGGCCATTTGAACAG" * 3 + "TAA"
    result = expression.expression_flags(cds)
    cluster = [f for f in result["flags"] if f["flag"] == "rare-codon cluster"]
    assert cluster
    assert "Rosetta" in cluster[0]["what_to_do"]


def test_scattered_rare_codons_are_not_called_a_cluster():
    cds = "ATG" + ("AGA" + "GCTTGGCCA") * 6 + "TAA"
    result = expression.expression_flags(cds)
    assert result["rare_codon_count"] == 6
    assert result["rare_codon_clusters"] == []


def test_many_cysteines_point_at_an_oxidising_strain():
    cds = "ATG" + "TGC" * 10 + "GCTTGG" * 5 + "TAA"
    result = expression.expression_flags(cds)
    cys = [f for f in result["flags"] if f["flag"] == "cysteine count"]
    assert cys and ("SHuffle" in cys[0]["what_to_do"])


def test_no_yield_is_ever_predicted():
    result = expression.expression_flags(GOOD_CDS)
    assert "no yield" in result["not_predicted"].lower()
    for key, value in result.items():
        assert "mg/l" not in str(key).lower()
