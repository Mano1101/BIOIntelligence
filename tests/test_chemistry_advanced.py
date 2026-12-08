import os
import tempfile
import unittest

from biointel import core_chem as cc


class ChemistryAdvancedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_validate_smiles_returns_canonical_identity(self):
        result = cc.validate_structure("CCO")
        self.assertTrue(result["valid"])
        self.assertEqual(result["formula"], "C2H6O")
        self.assertTrue(result["inchikey"])

    def test_invalid_smarts_rejected(self):
        with self.assertRaises(ValueError):
            cc.parse_smarts("not a SMARTS query")

    def test_substructure_match_and_nonmatch(self):
        rows = cc.substructure_matches(
            "c1ccccc1",
            [("benzene", "c1ccccc1"), ("ethanol", "CCO")])
        self.assertTrue(rows[0]["match"])
        self.assertFalse(rows[1]["match"])
        self.assertEqual(rows[0]["match_count"], 1)

    def test_batch_descriptors_keeps_invalid_rows(self):
        rows = cc.batch_descriptors([("ethanol", "CCO"), ("bad", "not_smiles")])
        self.assertEqual(rows[0]["formula"], "C2H6O")
        self.assertFalse(rows[0]["error"])
        self.assertTrue(rows[1]["error"])

    def test_read_csv_auto_detects_smiles_column(self):
        path = os.path.join(self.tmp.name, "compounds.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("Compound Name,SMILES\nEthanol,CCO\nBenzene,c1ccccc1\n")
        compounds = cc.read_compound_file(path)
        self.assertEqual(compounds, [("Ethanol", "CCO"), ("Benzene", "c1ccccc1")])

    def test_read_txt_compound_list(self):
        path = os.path.join(self.tmp.name, "compounds.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("Ethanol, CCO\nCC(=O)O\n")
        compounds = cc.read_compound_file(path)
        self.assertEqual(compounds[0], ("Ethanol", "CCO"))
        self.assertEqual(compounds[1][1], "CC(=O)O")

    def test_sdf_export_and_reload(self):
        path = os.path.join(self.tmp.name, "out.sdf")
        count = cc.export_sdf([("Ethanol", "CCO"), ("Benzene", "c1ccccc1")], path)
        self.assertEqual(count, 2)
        supplier = cc.Chem.SDMolSupplier(path)
        self.assertEqual(sum(m is not None for m in supplier), 2)

    def test_3d_sdf_export(self):
        path = os.path.join(self.tmp.name, "3d.sdf")
        count = cc.export_sdf([("Ethanol", "CCO")], path, generate_3d=True)
        self.assertEqual(count, 1)
        mol = cc.Chem.SDMolSupplier(path, removeHs=False)[0]
        self.assertIsNotNone(mol)
        self.assertGreater(mol.GetNumConformers(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
