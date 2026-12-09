"""Reference-fixture integration tests for BIOINTELLIGENCE core engines.

These are deterministic regression checks on synthetic/reference-like fixtures.
They do not replace external-tool benchmarking or biological validation.
"""
import unittest
import numpy as np
import pandas as pd

from biointel import (
    core_seq, core_stats, core_chem, core_sim, core_image,
    core_flow, core_omics, core_struct,
)


class SequenceReferenceTests(unittest.TestCase):
    def test_standard_genetic_code_translation(self):
        frames = core_seq.translate_frames("ATGGCCATTGTAATGGGCCGCTGAAAGGGTGCCCGATAG")
        self.assertTrue(any("MAIVMGR" in aa for aa in frames.values()))

    def test_orf_start_stop_and_coordinates(self):
        hits = core_seq.find_orfs("ATGAAATAG", min_aa=1)
        plus = [h for h in hits if h.strand == "+"]
        self.assertTrue(plus)
        self.assertEqual(plus[0].nt_length, 9)
        self.assertEqual(plus[0].protein, "MK")

    def test_protein_composition_sums_to_100(self):
        result = core_seq.protein_stats("ACDEFGHIKLMNPQRSTVWY")
        self.assertEqual(result["length"], 20)
        self.assertAlmostEqual(sum(result["composition"].values()), 100.0, places=6)


class AssayReferenceTests(unittest.TestCase):
    def test_four_pl_standard_curve_recovers_midpoint(self):
        x = [0, 1, 2, 4, 8, 16]
        y = [0.05, 0.2, 0.35, 0.55, 0.72, 0.84]
        fit = core_stats.fit_standard_curve(x, y, model="4PL")
        self.assertGreater(fit["r2"], 0.999)
        unknown = core_stats.interpolate_unknowns(fit, [0.35])
        self.assertAlmostEqual(unknown[0]["concentration"], 2.0, delta=0.15)

    def test_western_normalisation_control_is_one(self):
        result = core_stats.western_normalise(
            {"control": [10, 12, 11], "treated": [20, 22, 21]},
            {"control": [5, 6, 5.5], "treated": [5, 5.5, 5.2]},
            "control",
        )
        self.assertTrue(np.allclose(result["relative"]["control"], [1, 1, 1]))
        self.assertGreater(float(np.mean(result["relative"]["treated"])), 1.9)


class ChemistryReferenceTests(unittest.TestCase):
    def test_ethanol_reference_descriptors(self):
        mol = core_chem.parse_molecule("CCO")
        d = core_chem.descriptors(mol)
        self.assertEqual(d["formula"], "C2H6O")
        self.assertAlmostEqual(d["mw"], 46.069, places=2)
        self.assertTrue(d["inchikey"])

    def test_identical_molecule_similarity_is_one(self):
        a = core_chem.parse_molecule("CCO")
        b = core_chem.parse_molecule("CCO")
        self.assertAlmostEqual(core_chem.tanimoto(a, b), 1.0, places=8)


class SimulationReferenceTests(unittest.TestCase):
    def test_first_order_decay_matches_analytic_solution(self):
        model = core_sim.parse_model_text(
            "# species\nA = 1\n# parameters\nk = 0.5\n# reactions\nA -> ; k*A"
        )
        result = core_sim.simulate_ode(model, t_end=2, n_points=21)
        self.assertTrue(result.success)
        expected = np.exp(-0.5 * 2)
        self.assertAlmostEqual(float(result.y[0, -1]), expected, delta=2e-3)

    def test_expression_engine_blocks_python_execution(self):
        with self.assertRaises(Exception):
            core_sim.compile_expression('__import__("os").system("echo unsafe")', {"A"})


class ImagingReferenceTests(unittest.TestCase):
    def test_two_object_segmentation_and_measurement(self):
        img = np.zeros((80, 80), dtype=float)
        yy, xx = np.ogrid[:80, :80]
        img[(xx-22)**2 + (yy-40)**2 <= 8**2] = 1
        img[(xx-58)**2 + (yy-40)**2 <= 8**2] = 1
        result = core_image.segment(img, method="Otsu", min_size=20, split=False)
        self.assertEqual(result["n_objects"], 2)
        measured = core_image.measure_objects(result["labels"], intensity=img)
        self.assertEqual(len(measured.rows), 2)


class FlowReferenceTests(unittest.TestCase):
    def test_compensation_recovers_unmixed_signals(self):
        true = np.array([[100., 20.], [50., 80.], [0., 100.]])
        spill = np.array([[1.0, 0.1], [0.05, 1.0]])
        observed = true @ spill
        recovered = core_flow.apply_compensation(observed, spill)
        self.assertTrue(np.allclose(recovered, true, atol=1e-8))

    def test_array_sample_preserves_channel_metadata(self):
        data = np.array([[1., 2.], [3., 4.]])
        sample = core_flow.sample_from_array("fixture", data, ["FSC-A", "SSC-A"])
        self.assertEqual(sample.name, "fixture")
        self.assertEqual(sample.channels, ["FSC-A", "SSC-A"])
        self.assertEqual(sample.data.shape, (2, 2))


class MultiOmicsReferenceTests(unittest.TestCase):
    def test_joint_pca_aligns_shared_samples(self):
        layer1 = core_omics.OmicsLayer(
            "RNA", ["g1", "g2", "g3"], ["S1", "S2", "S3"],
            np.array([[1, 2, 3], [3, 2, 1], [2, 4, 6]], dtype=float)
        )
        layer2 = core_omics.OmicsLayer(
            "Protein", ["p1", "p2"], ["S1", "S2", "S3"],
            np.array([[2, 3, 4], [4, 3, 2]], dtype=float)
        )
        result = core_omics.joint_pca([layer1, layer2], n_components=2)
        self.assertEqual(len(result["samples"]), 3)
        self.assertEqual(result["scores"].shape[0], 3)


class StructureReferenceTests(unittest.TestCase):
    def test_pdb_parser_reads_ca_residues(self):
        pdb = (
            "ATOM      1  N   ALA A   1      11.104  13.207   9.123  1.00 20.00           N\n"
            "ATOM      2  CA  ALA A   1      12.104  13.207   9.123  1.00 20.00           C\n"
            "ATOM      3  C   ALA A   1      13.104  13.207   9.123  1.00 20.00           C\n"
            "ATOM      4  CA  GLY A   2      14.104  13.207   9.123  1.00 20.00           C\n"
            "END\n"
        )
        structure = core_struct.parse_pdb(pdb, title="fixture")
        self.assertGreaterEqual(len(structure.residues), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
