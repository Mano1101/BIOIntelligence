import unittest
import pandas as pd
from biointel import core_ptm_advanced as p


class AdvancedPTMTests(unittest.TestCase):
    def setUp(self):
        self.df = pd.DataFrame([
            {"protein_id":"P1","position":10,"modification":"Phosphorylation","sample":"C1","intensity":10},
            {"protein_id":"P1","position":10,"modification":"Phosphorylation","sample":"C2","intensity":12},
            {"protein_id":"P1","position":10,"modification":"Phosphorylation","sample":"T1","intensity":40},
            {"protein_id":"P1","position":10,"modification":"Phosphorylation","sample":"T2","intensity":44},
            {"protein_id":"P2","position":5,"modification":"Acetylation","sample":"C1","intensity":8},
            {"protein_id":"P2","position":5,"modification":"Acetylation","sample":"C2","intensity":9},
            {"protein_id":"P2","position":5,"modification":"Acetylation","sample":"T1","intensity":8},
            {"protein_id":"P2","position":5,"modification":"Acetylation","sample":"T2","intensity":9},
        ])

    def test_differential_and_bh(self):
        out = p.differential_ptm_abundance(self.df, ["C1","C2"], ["T1","T2"])
        self.assertEqual(len(out), 2)
        self.assertIn("q_value", out.columns)
        self.assertLess(out.iloc[0]["log2_fold_change_a_minus_b"], 0)

    def test_missing_group_sample_rejected(self):
        with self.assertRaises(ValueError):
            p.differential_ptm_abundance(self.df, ["C1","bad"], ["T1"])

    def test_occupancy_matched_ratio(self):
        df = pd.DataFrame([{"protein_id":"P1","position":10,"modification":"Phosphorylation",
                            "sample":"S1","modified_intensity":75,"unmodified_intensity":25}])
        out = p.estimate_site_occupancy(df)
        self.assertAlmostEqual(out.iloc[0]["occupancy_ratio_estimate"], .75)

    def test_occupancy_rejects_site_intensity_only(self):
        with self.assertRaises(ValueError):
            p.estimate_site_occupancy(self.df)

    def test_kinase_enrichment(self):
        sig = pd.DataFrame({"protein_id":["P1"],"position":[10]})
        bg = pd.DataFrame({"protein_id":["P1","P2","P3"],"position":[10,5,8]})
        mapping = pd.DataFrame({"kinase":["K1"],"substrate_protein_id":["P1"],"substrate_position":[10]})
        out = p.kinase_substrate_enrichment(sig,bg,mapping)
        self.assertEqual(out.iloc[0]["kinase"], "K1")
        self.assertIn("q_value", out.columns)

    def test_domain_interval_mapping(self):
        sites = pd.DataFrame({"protein_id":["P1","P1"],"position":[10,30]})
        domains = pd.DataFrame({"protein_id":["P1"],"start":[5],"end":[15],"domain":["Kinase"]})
        out = p.map_sites_to_domains(sites,domains)
        hit = out[out.position == 10].iloc[0]
        self.assertEqual(hit.domain, "Kinase")
        self.assertTrue(pd.isna(out[out.position == 30].iloc[0].domain))

    def test_invalid_domain_coordinates(self):
        sites = pd.DataFrame({"protein_id":["P1"],"position":[10]})
        domains = pd.DataFrame({"protein_id":["P1"],"start":[20],"end":[10],"domain":["bad"]})
        with self.assertRaises(ValueError):
            p.map_sites_to_domains(sites,domains)


if __name__ == "__main__":
    unittest.main()
