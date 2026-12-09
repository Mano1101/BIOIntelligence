import unittest
import numpy as np
from biointel import core_sim as sim


class ModelValidationDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.model = sim.parse_model_text("""# species
A = 10
B = 0
# parameters
k = 0.4
# reactions
conversion: A -> B ; k * A
""", "simple")
        obs=[]
        for t in [0, .5, 1, 2, 3, 4]:
            obs.append({"time":t,"species":"A","value":10*np.exp(-.7*t),"replicate":"r1"})
        self.data={"observations":obs,"species":["A"],"n_observations":len(obs),"format":"long"}
        self.fit=sim.fit_ode_to_timecourse(self.model,self.data,["k"],bounds={"k":(.01,2)})

    def test_independent_validation_uses_fixed_parameters(self):
        validation={"observations":[
            {"time":0,"species":"A","value":10},
            {"time":1,"species":"A","value":10*np.exp(-.7)},
            {"time":2,"species":"A","value":10*np.exp(-1.4)}]}
        result=sim.validate_ode_timecourse(self.fit["model"],validation)
        self.assertLess(result["rmse"],1e-4)
        self.assertEqual(result["n_observations"],3)
        self.assertAlmostEqual(self.fit["model"].parameters["k"],.7,places=3)

    def test_validation_rejects_unknown_species(self):
        with self.assertRaises(ValueError):
            sim.validate_ode_timecourse(self.fit["model"],{"observations":[
                {"time":0,"species":"Z","value":1}]})

    def test_residual_diagnostics_and_local_sensitivity(self):
        out=sim.calibration_diagnostics(self.fit["model"],self.data,self.fit,["k"])
        self.assertIn("residual_sd",out)
        self.assertEqual(len(out["parameter_sensitivity"]),1)
        self.assertTrue(np.isfinite(out["parameter_sensitivity"][0]["normalized_prediction_sensitivity"]))

    def test_residual_bootstrap_produces_interval(self):
        out=sim.calibration_diagnostics(self.fit["model"],self.data,self.fit,["k"],
                                        bootstrap_reps=20,seed=3,max_nfev=80)
        self.assertGreaterEqual(out["bootstrap_replicates_successful"],10)
        self.assertIn("k",out["confidence_intervals"])
        lo,hi=out["confidence_intervals"]["k"]
        self.assertLessEqual(lo,hi)

    def test_bootstrap_count_validation(self):
        with self.assertRaises(ValueError):
            sim.calibration_diagnostics(self.fit["model"],self.data,self.fit,["k"],
                                        bootstrap_reps=5)


if __name__ == "__main__":
    unittest.main()
