import csv
import os
import tempfile
import unittest
import numpy as np
from biointel import core_sim as sim


class ExperimentalCalibrationTests(unittest.TestCase):
    def setUp(self):
        self.model = sim.parse_model_text("""# species
A = 10
B = 0
# parameters
k = 0.4
# reactions
conversion: A -> B ; k * A
""", "simple")

    def test_load_wide_csv(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", newline="", encoding="utf-8", delete=False) as fh:
            writer = csv.writer(fh)
            writer.writerow(["time", "A", "B"])
            writer.writerow([0, 10, 0])
            writer.writerow([1, 6.7, 3.3])
            path = fh.name
        data = sim.load_timecourse_csv(path)
        os.unlink(path)
        self.assertEqual(data["format"], "wide")
        self.assertEqual(data["n_observations"], 4)
        self.assertEqual(set(data["species"]), {"A", "B"})

    def test_load_long_csv_replicates(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", newline="", encoding="utf-8", delete=False) as fh:
            writer = csv.writer(fh)
            writer.writerow(["time", "species", "value", "replicate"])
            writer.writerow([0, "A", 10, "r1"])
            writer.writerow([0, "A", 10.1, "r2"])
            writer.writerow([1, "A", 6.7, "r1"])
            path = fh.name
        data = sim.load_timecourse_csv(path)
        os.unlink(path)
        self.assertEqual(data["format"], "long")
        self.assertEqual(data["n_observations"], 3)
        self.assertEqual(data["observations"][1]["replicate"], "r2")

    def test_fit_recovers_rate_constant(self):
        obs=[]
        for t in [0, 0.5, 1, 2, 3, 4]:
            obs.append({"time":t,"species":"A","value":10*np.exp(-0.7*t),"replicate":"r1"})
        data={"observations":obs,"species":["A"],"n_observations":len(obs),"format":"long"}
        out=sim.fit_ode_to_timecourse(self.model,data,["k"],bounds={"k":(0.01,2)})
        self.assertTrue(out["success"])
        self.assertAlmostEqual(out["parameters"]["k"],0.7,places=3)
        self.assertLess(out["rmse"],1e-4)
        self.assertEqual(len(out["predictions"]),len(obs))

    def test_rejects_unknown_species(self):
        data={"observations":[{"time":0,"species":"X","value":1}],"species":["X"]}
        with self.assertRaises(ValueError):
            sim.fit_ode_to_timecourse(self.model,data,["k"])

    def test_rejects_invalid_bounds(self):
        data={"observations":[{"time":0,"species":"A","value":10},
                              {"time":1,"species":"A","value":7}]}
        with self.assertRaises(ValueError):
            sim.fit_ode_to_timecourse(self.model,data,["k"],bounds={"k":(1,2)})

    def test_original_model_is_not_mutated(self):
        data={"observations":[{"time":0,"species":"A","value":10},
                              {"time":1,"species":"A","value":5}]}
        original=self.model.parameters["k"]
        sim.fit_ode_to_timecourse(self.model,data,["k"])
        self.assertEqual(self.model.parameters["k"],original)


if __name__ == "__main__":
    unittest.main()
