import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from biointel import core_proteomics as pro


class ProteomicsTests(unittest.TestCase):
    def test_read_generic_quant_table(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "matrix.csv"
            pd.DataFrame({
                "Protein": ["P1", "P2"],
                "Control_1": [10, 20], "Control_2": [12, 18],
                "Treatment_1": [30, 22], "Treatment_2": [32, 21],
            }).to_csv(path, index=False)
            df, meta = pro.read_quant_table(str(path))
        self.assertEqual(meta["feature_column"], "Protein")
        self.assertEqual(len(meta["sample_columns"]), 4)

    def test_maxquant_auto_detect_and_flag_filter(self):
        df = pd.DataFrame({
            "Protein IDs": ["P1", "P2", "REV__P3"],
            "Potential contaminant": ["", "+", ""],
            "Reverse": ["", "", "+"],
            "LFQ intensity S1": [10, 20, 30],
            "LFQ intensity S2": [11, 21, 31],
        })
        matrix = pro.build_abundance_matrix(
            df, "Protein IDs", ["LFQ intensity S1", "LFQ intensity S2"])
        self.assertEqual(list(matrix.index), ["P1"])
        self.assertEqual(matrix.shape, (1, 2))

    def test_duplicate_feature_ids_collapsed_by_median(self):
        df = pd.DataFrame({"Protein": ["P1", "P1", "P2"],
                           "S1": [10, 30, 50], "S2": [20, 40, 60]})
        matrix = pro.build_abundance_matrix(df, "Protein", ["S1", "S2"])
        self.assertEqual(matrix.loc["P1", "S1"], 20)

    def test_welch_and_bh_results(self):
        matrix = pd.DataFrame({
            "C1": [100, 50, 80], "C2": [110, 52, 78], "C3": [95, 48, 82],
            "T1": [260, 47, 45], "T2": [250, 51, 47], "T3": [280, 49, 43],
        }, index=["UP", "FLAT", "DOWN"])
        result = pro.differential_abundance(
            matrix, ["C1", "C2", "C3"], ["T1", "T2", "T3"])
        up = result.set_index("feature").loc["UP"]
        down = result.set_index("feature").loc["DOWN"]
        # log2FC is defined as Group A minus Group B.
        self.assertLess(up["log2_fold_change"], 0)
        self.assertGreater(down["log2_fold_change"], 0)
        self.assertTrue((result["q_value"] >= 0).all())
        self.assertTrue((result["q_value"] <= 1).all())

    def test_reject_overlapping_groups(self):
        matrix = pd.DataFrame({"A": [1, 2], "B": [2, 3], "C": [3, 4]})
        with self.assertRaises(ValueError):
            pro.differential_abundance(matrix, ["A", "B"], ["B", "C"])

    def test_requires_two_valid_replicates(self):
        matrix = pd.DataFrame({"A1": [1, np.nan], "A2": [2, np.nan],
                               "B1": [4, 4], "B2": [5, 5]})
        result = pro.differential_abundance(matrix, ["A1", "A2"], ["B1", "B2"])
        self.assertEqual(len(result), 1)
        self.assertEqual(result.iloc[0]["feature"], "0")

    def test_ptm_site_key_retains_site_position(self):
        df = pd.DataFrame({"Gene": ["TP53", "TP53"],
                           "Positions within proteins": ["S15", "S20"],
                           "Sample1": [10, 20], "Sample2": [12, 22]})
        out, meta = pro.parse_ptm_site_table(df)
        self.assertEqual(meta["feature_column"], "BIOINTELLIGENCE site key")
        self.assertEqual(out["BIOINTELLIGENCE site key"].tolist(), ["TP53 | S15", "TP53 | S20"])

    def test_export_csv(self):
        result = pd.DataFrame({"feature": ["P1"], "log2_fold_change": [1.2]})
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "out.csv"
            pro.export_results_csv(result, str(path))
            loaded = pd.read_csv(path)
        self.assertEqual(loaded.loc[0, "feature"], "P1")


if __name__ == "__main__":
    unittest.main()
