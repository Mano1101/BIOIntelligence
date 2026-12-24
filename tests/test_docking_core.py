import tempfile
import unittest
from pathlib import Path
from biointel import core_docking as d


class DockingCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rec = Path(self.tmp.name) / "receptor.pdbqt"
        self.lig = Path(self.tmp.name) / "ligand.pdbqt"
        atom = "ATOM      1  C   ALA A   1      10.000  11.000  12.000  1.00  0.00     0.000 C\n"
        self.rec.write_text(atom + "ENDROOT\n", encoding="utf-8")
        self.lig.write_text("ROOT\n" + atom + "ENDROOT\nTORSDOF 0\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_inspect_pdbqt(self):
        report = d.inspect_pdbqt(str(self.lig))
        self.assertEqual(report.atom_count, 1)
        self.assertTrue(report.has_coordinates)
        self.assertTrue(report.has_torsion_tree)

    def test_empty_pdbqt_rejected(self):
        p = Path(self.tmp.name) / "empty.pdbqt"
        p.write_text("REMARK empty\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            d.inspect_pdbqt(str(p))

    def test_validate_box(self):
        c, s = d.validate_box([1, 2, 3], [20, 20, 20])
        self.assertEqual(c, (1.0, 2.0, 3.0))
        with self.assertRaises(ValueError):
            d.validate_box([0, 0, 0], [0, 20, 20])
        with self.assertRaises(ValueError):
            d.validate_box([0, 0], [20, 20, 20])

    def test_build_command(self):
        args = d.build_vina_command("vina", str(self.rec), str(self.lig),
                                    str(Path(self.tmp.name)/"out.pdbqt"),
                                    [0, 1, 2], [18, 18, 18], seed=42, cpu=4)
        self.assertIn("--energy_range", args)
        self.assertEqual(args[args.index("--seed")+1], "42")
        self.assertEqual(args[args.index("--cpu")+1], "4")

    def test_build_command_rejects_bad_size(self):
        with self.assertRaises(ValueError):
            d.build_vina_command("vina", str(self.rec), str(self.lig), "out.pdbqt",
                                 [0, 0, 0], [0, 20, 20])

    def test_parse_vina_scores(self):
        text = """Some output
mode |   affinity | dist from best mode
     | (kcal/mol) | rmsd l.b.| rmsd u.b.
-----+------------+----------+----------
   1        -8.2      0.000      0.000
   2        -7.9      1.200      2.300
"""
        rows = d.parse_vina_scores(text)
        self.assertEqual(len(rows), 2)
        self.assertAlmostEqual(rows[0]["affinity_kcal_mol"], -8.2)
        self.assertEqual(rows[1]["mode"], 2)

    def test_sha256(self):
        self.assertEqual(len(d.sha256_file(str(self.rec))), 64)


if __name__ == "__main__":
    unittest.main()
