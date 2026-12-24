import tempfile
import unittest
from pathlib import Path
import pandas as pd

from biointel import core_ptm as ptm


class PTMLocalizationTests(unittest.TestCase):
    def test_modification_string(self):
        self.assertEqual(
            ptm.modification_string(["Phosphorylation", "Oxidation"]),
            "STY:79.966331,MW:15.994915")
        with self.assertRaises(ValueError):
            ptm.modification_string(["Unknown"])

    def test_philosopher_command(self):
        with tempfile.TemporaryDirectory() as td:
            pep = Path(td) / "in.pep.xml"
            pep.write_text("<root/>", encoding="utf-8")
            exe = Path(td) / "philosopher"
            exe.write_text("#!/bin/sh\\n", encoding="utf-8")
            cmd = ptm.build_philosopher_command(
                str(exe), str(pep), ["Phosphorylation"], em=2,
                extra_flags=["--direct"])
            with self.assertRaises(ValueError):
                ptm.build_philosopher_command(str(exe), str(pep),
                                              ["Phosphorylation"], extra_flags=["--bad"])
        self.assertIn("ptmprophet", cmd)
        self.assertIn("STY:79.966331", cmd)
        self.assertIn("--direct", cmd)
    def test_parse_ptmprophet_mod_aminoacid_probability(self):
        xml = """<msms_pipeline_analysis><msms_run_summary>
        <spectrum_query spectrum="run.10.10.2" start_scan="10" assumed_charge="2">
          <search_result><search_hit hit_rank="1" peptide="ASTY" protein="P1">
            <analysis_result analysis="ptmprophet">
              <ptmprophet_result ptm="Phosphorylation">
                <mod_aminoacid_probability position="2" probability="0.98" mass="79.9663"/>
                <mod_aminoacid_probability position="4" probability="0.02" mass="79.9663"/>
              </ptmprophet_result>
            </analysis_result>
          </search_hit></search_result>
        </spectrum_query></msms_run_summary></msms_pipeline_analysis>"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "localized.pep.xml"
            p.write_text(xml, encoding="utf-8")
            df = ptm.parse_ptmprophet_pepxml(str(p), 0.75)
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["residue"], "S")
        self.assertAlmostEqual(df.iloc[0]["localization_probability"], 0.98)

    def test_parse_ptm_peptide_probability_encoding(self):
        rows = ptm._parse_ptm_peptide("A(0.0)S(0.97)TY(0.03)", "ASTY", "Phosphorylation", 0.5)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["peptide_position"], 2)
        self.assertEqual(rows[0]["residue"], "S")

    def test_map_peptide_site_to_protein_coordinates_and_repeats(self):
        df = pd.DataFrame([{
            "peptide": "AST", "peptide_position": 2, "residue": "S",
            "protein_ids": "P1", "localization_probability": 0.95,
            "modification": "Phosphorylation"
        }])
        out = ptm.map_peptide_sites_to_protein(df, {"P1": "XXASTYYAST"})
        self.assertEqual(out["protein_position"].tolist(), [4, 9])
        self.assertEqual(out["mapping_count_for_protein"].tolist(), [2, 2])

    def test_site_aggregation(self):
        df = pd.DataFrame({
            "protein_id": ["P1", "P1", "P1", "P2"],
            "protein_position": [10, 10, 10, 5],
            "modification": ["Phosphorylation"] * 4,
            "localization_probability": [0.9, 0.8, 0.4, 0.99],
        })
        out = ptm.aggregate_site_evidence(df, 0.75)
        row = out[out["protein_id"] == "P1"].iloc[0]
        self.assertEqual(row["psm_count"], 3)
        self.assertEqual(row["high_confidence_psms"], 2)

    def test_confidence_labels_are_descriptive(self):
        self.assertEqual(ptm.classify_localization(0.97), "High (≥0.95)")
        self.assertEqual(ptm.classify_localization(0.8), "Moderate (0.75–0.949)")
        self.assertEqual(ptm.classify_localization(0.3), "Low (<0.75)")
        self.assertEqual(ptm.classify_localization(None), "Not assessed")


if __name__ == "__main__":
    unittest.main()
