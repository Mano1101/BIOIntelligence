import tempfile
import unittest
from pathlib import Path

import pandas as pd

from biointel import core_search as cs


class PeptideSearchTests(unittest.TestCase):
    def test_parse_fasta_and_reject_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "in.fa"
            p.write_text(">P1 protein one\nMKWVTFISLL\n>P2\nACDEFGHIK\n", encoding="utf-8")
            self.assertEqual(len(cs.parse_fasta(str(p))), 2)
            p.write_text(">P1 first\nAAAA\n>P1 second\nCCCC\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                cs.parse_fasta(str(p))

    def test_target_decoy_database(self):
        with tempfile.TemporaryDirectory() as td:
            src, out = Path(td) / "target.fa", Path(td) / "td.fa"
            src.write_text(">P1 protein\nMKWVTFISLLK\n>P2\nACDEFGHIKR\n", encoding="utf-8")
            result = cs.create_target_decoy_fasta(str(src), str(out))
            records = cs.parse_fasta(str(out))
        self.assertEqual(result["total_records"], 4)
        self.assertEqual(sum(h.startswith("DECOY_") for h, _ in records), 2)
        self.assertEqual(records[2][1][-1], "K")
        self.assertEqual(records[3][1][-1], "R")

    def test_tryptic_digest_preserves_cleavage_after_lys_arg(self):
        peptides = cs.in_silico_digest("AAAAKBBBBRCCCC", "trypsin", 0, 1, 30)
        self.assertEqual([x["peptide"] for x in peptides], ["AAAAK", "BBBBR", "CCCC"])

    def test_trypsin_p_digests_before_proline(self):
        peptides = cs.in_silico_digest("AAAKPBBBBR", "trypsin/P", 0, 1, 30)
        self.assertEqual([x["peptide"] for x in peptides], ["AAAK", "PBBBBR"])

    def test_parameter_template_patch_preserves_other_values(self):
        with tempfile.TemporaryDirectory() as td:
            src, out = Path(td) / "template.params", Path(td) / "out.params"
            src.write_text("database_name = old.fa\nnum_threads = 2\npeptide_mass_tolerance = 20\n", encoding="utf-8")
            cs.patch_parameter_file(str(src), str(out), {"database_name": "new.fa", "num_threads": "8"})
            text = out.read_text(encoding="utf-8")
        self.assertIn("database_name = new.fa", text)
        self.assertIn("num_threads = 8", text)
        self.assertIn("peptide_mass_tolerance = 20", text)

    def test_comet_params_combined_database_mode(self):
        with tempfile.TemporaryDirectory() as td:
            template, out = Path(td) / "comet.params", Path(td) / "out.params"
            template.write_text("database_name = x\n", encoding="utf-8")
            cs.build_comet_params(str(template), str(out), "/tmp/td.fa", 6)
            text = out.read_text(encoding="utf-8")
        self.assertIn("decoy_search = 0", text)
        self.assertIn("output_pepxmlfile = 1", text)
        self.assertIn("output_txtfile = 1", text)

    def test_msfragger_params_sets_database_threads_and_decoy_tag(self):
        with tempfile.TemporaryDirectory() as td:
            template, out = Path(td) / "fragger.params", Path(td) / "out.params"
            template.write_text("database_name = old.fa\\nnum_threads = 2\\n", encoding="utf-8")
            cs.build_msfragger_params(str(template), str(out), "/tmp/td.fa", 12, "DECOY_")
            text = out.read_text(encoding="utf-8")
        self.assertIn("num_threads = 12", text)
        self.assertIn("decoy_prefix = DECOY_", text)
        self.assertIn("output_format = tsv_pepXML", text)

    def test_parse_comet_txt(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "run.txt"
            p.write_text("CometVersion 2026.03\nscan\tcharge\tplain_peptide\tpeptide\txcorr\te-value\tprotein\n"
                         "100\t2\tPEPTIDE\tK.PEPTIDE.R\t4.2\t0.0001\tP1\n", encoding="utf-8")
            df = cs.parse_comet_txt(str(p))
        self.assertEqual(df.iloc[0]["peptide"], "PEPTIDE")
        self.assertEqual(float(df.iloc[0]["score_xcorr"]), 4.2)
        self.assertNotIn("rank", df.columns)

    def test_parse_pepxml(self):
        xml = """<?xml version="1.0"?>
        <msms_pipeline_analysis>
          <msms_run_summary>
            <spectrum_query spectrum="run.100.100.2" start_scan="100" assumed_charge="2">
              <search_result>
                <search_hit hit_rank="1" peptide="PEPTIDE" protein="P1">
                  <search_score name="xcorr" value="3.5"/>
                  <search_score name="expect" value="0.001"/>
                  <alternative_protein protein="P2"/>
                </search_hit>
              </search_result>
            </spectrum_query>
          </msms_run_summary>
        </msms_pipeline_analysis>"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.pep.xml"
            p.write_text(xml, encoding="utf-8")
            df = cs.parse_pepxml(str(p))
        self.assertEqual(df.iloc[0]["peptide"], "PEPTIDE")
        self.assertEqual(df.iloc[0]["score_xcorr"], 3.5)
        self.assertEqual(df.iloc[0]["protein_ids"], "P1;P2")

    def test_target_decoy_qvalues_rank1_and_shared_exclusion(self):
        df = pd.DataFrame({
            "rank": [1, 1, 2, 1],
            "score_xcorr": [10, 9, 100, 8],
            "protein_ids": ["P1", "DECOY_P2", "P3", "P4;DECOY_P4"],
            "peptide": ["AAA", "BBB", "CCC", "DDD"],
        })
        out = cs.add_target_decoy_qvalues(df, "score_xcorr", True)
        self.assertEqual(len(out), 3)
        shared = out[out["is_shared_target_decoy"]]
        self.assertTrue(pd.isna(shared.iloc[0]["q_value"]))
        self.assertTrue(out.loc[~out["is_shared_target_decoy"], "q_value"].between(0, 1).all())

    def test_protein_evidence_summary_is_descriptive(self):
        df = pd.DataFrame({
            "q_value": [0.001, 0.002, 0.001],
            "is_shared_target_decoy": [False, False, False],
            "protein_ids": ["P1", "P1", "DECOY_P2"],
            "peptide": ["PEPTIDE", "ANOTHER", "DECOYPEP"],
        })
        out = cs.protein_evidence_summary(df, 0.01)
        self.assertEqual(len(out), 1)
        self.assertEqual(out.iloc[0]["distinct_peptide_count"], 2)

    def test_import_msfragger_tsv_mapping(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "fragger.tsv"
            p.write_text("Spectrum\tPeptide\tProtein\tHyperscore\tCharge\n"
                         "run.1.1.2\tPEPTIDE\tP1\t45.2\t2\n", encoding="utf-8")
            df = cs.parse_msfragger_tsv(str(p))
        self.assertEqual(df.iloc[0]["peptide"], "PEPTIDE")
        self.assertEqual(df.iloc[0]["score_hyperscore"], "45.2")


if __name__ == "__main__":
    unittest.main()
