import unittest
import numpy as np
from biointel import core_seq


class SequenceAdvancedWorkflowTests(unittest.TestCase):
    def test_iupac_motif_search_forward_and_reverse(self):
        hits = core_seq.motif_search("AAGCTTCCGAATTC", "NNGCTT", both_strands=False)
        self.assertEqual(len(hits), 1)
        self.assertEqual((hits[0]["start"], hits[0]["end"], hits[0]["strand"]), (1, 6, "+"))

    def test_palindromic_motif_is_reported_on_both_strands(self):
        hits = core_seq.motif_search("AAGCTT", "AAGCTT", both_strands=True)
        self.assertEqual({h["strand"] for h in hits}, {"+", "-"})

    def test_motif_invalid_iupac_symbol_raises(self):
        with self.assertRaises(ValueError):
            core_seq.motif_search("ACGTACGT", "AXX")

    def test_global_alignment_recovers_single_insertion(self):
        result = core_seq.pairwise_align("ACGTACGT", "ACGTTACGT", mode="global")
        self.assertAlmostEqual(result["identity_percent"], 100.0)
        self.assertEqual(result["alignment_length"], 9)
        self.assertIn("-", result["sequence_a"] + result["sequence_b"])

    def test_local_alignment_finds_shared_region(self):
        result = core_seq.pairwise_align("TTTACGTACGTAAA", "GGGACGTACGTCCC", mode="local")
        self.assertAlmostEqual(result["identity_percent"], 100.0)
        self.assertGreaterEqual(result["residue_pairs"], 8)

    def test_invalid_alignment_mode_raises(self):
        with self.assertRaises(ValueError):
            core_seq.pairwise_align("ACGT", "ACGT", mode="semi")

    def test_orf_search_reports_nested_start_sites(self):
        hits = core_seq.find_orfs("ATGAAATGATAA", min_aa=1)
        plus = [h for h in hits if h.strand == "+"]
        self.assertEqual(len(plus), 2)
        self.assertEqual({h.start for h in plus}, {1, 6})

    def test_primer_pair_design_returns_valid_candidates(self):
        rng = np.random.default_rng(7)
        template = "".join(rng.choice(list("ACGT"), size=1200))
        pairs = core_seq.design_primer_pairs(
            template, min_product=150, max_product=400, max_pairs=5)
        self.assertTrue(pairs)
        for pair in pairs:
            self.assertTrue(150 <= pair["product_size"] <= 400)
            self.assertLessEqual(pair["tm_delta"], 2.0)
            self.assertEqual(len(pair["forward"]), len(pair["reverse"]))
            self.assertIn("Primer-BLAST", pair["warning"])

    def test_primer_design_rejects_invalid_product_range(self):
        with self.assertRaises(ValueError):
            core_seq.design_primer_pairs("ACGT" * 100, min_product=500, max_product=100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
