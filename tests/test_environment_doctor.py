import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import doctor


class EnvironmentDoctorTests(unittest.TestCase):
    def test_package_check_has_required_core_rows(self):
        rows = doctor.check_packages()
        names = {r["name"] for r in rows}
        self.assertTrue({"PySide6", "Biopython", "NumPy", "RDKit"}.issubset(names))

    def test_executable_check_has_scientific_engines(self):
        rows = doctor.check_executables()
        names = {r["name"] for r in rows}
        self.assertTrue({"AutoDock Vina", "GROMACS", "GATK", "STAR"}.issubset(names))

    def test_report_schema(self):
        report = doctor.build_report(Path(__file__).resolve().parents[1], run_tests=False)
        self.assertEqual(report["application"], "BIOINTELLIGENCE")
        self.assertIn("python_packages", report)
        self.assertIn("external_executables", report)
        self.assertTrue(report["regression_tests"]["skipped"])


if __name__ == "__main__":
    unittest.main()
