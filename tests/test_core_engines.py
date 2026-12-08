"""Fast, deterministic regression tests for BIOINTELLIGENCE computational engines.

Run with: python -m unittest discover -s tests -v
These tests do not require PySide6 or external scientific executables.
"""
import unittest
import numpy as np

from biointel import core_seq, core_stats, core_sim, core_chem, core_image


class SequenceEngineTests(unittest.TestCase):
    def test_multifasta_parsing(self):
        records = core_seq.parse_fasta('>geneA description\nATGGCC\n>geneB\nTTTAAA')
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].name, 'geneA')
        self.assertEqual(records[0].sequence, 'ATGGCC')
        self.assertEqual(records[1].kind, 'dna')

    def test_reverse_complement(self):
        self.assertEqual(core_seq.reverse_complement('ATGC'), 'GCAT')

    def test_nucleotide_gc(self):
        result = core_seq.nucleotide_stats('GGCCATAT', 'dna')
        self.assertAlmostEqual(result['gc_percent'], 50.0, places=6)

    def test_invalid_fasta_is_empty(self):
        self.assertEqual(core_seq.parse_fasta('   '), [])


class StatisticsTests(unittest.TestCase):
    def test_benjamini_hochberg_monotonic(self):
        q = core_stats.benjamini_hochberg([0.01, 0.04, 0.03])
        self.assertTrue(np.all((q >= 0) & (q <= 1)))
        self.assertAlmostEqual(float(q[0]), 0.03, places=6)

    def test_qpcr_delta_delta_ct(self):
        # Treatment target shifts 2 cycles earlier while reference is unchanged => 4x.
        result = core_stats.delta_delta_ct(
            {'control': [25, 25, 25], 'treated': [23, 23, 23]},
            {'control': [20, 20, 20], 'treated': [20, 20, 20]},
            control_group='control'
        )
        # QpcrResult field names are intentionally checked via its public object fields.
        self.assertTrue(hasattr(result, 'fold'))
        self.assertAlmostEqual(float(np.mean(result.fold['treated'])), 4.0, places=5)

    def test_sample_size_is_positive(self):
        n = core_stats.sample_size_ttest(effect_size=0.8, power=0.8, alpha=0.05)
        self.assertGreater(n, 1)


class SimulationTests(unittest.TestCase):
    def test_restricted_expression_rejects_imports(self):
        with self.assertRaises(Exception):
            core_sim.compile_expression('__import__("os").system("whoami")', {'A'})

    def test_ode_decay(self):
        model = core_sim.parse_model_text('''# species\nA = 1\n# parameters\nk = 0.5\n# reactions\nA -> ; k*A''')
        result = core_sim.simulate_ode(model, t_end=2, n_points=10)
        self.assertTrue(result.success)
        self.assertLess(float(result.y[0, -1]), 1.0)
        self.assertGreater(float(result.y[0, -1]), 0.0)


class ChemistryTests(unittest.TestCase):
    def test_ethanol_descriptors(self):
        mol = core_chem.parse_molecule('CCO')
        d = core_chem.descriptors(mol)
        self.assertEqual(d['formula'], 'C2H6O')
        self.assertAlmostEqual(d['mw'], 46.069, places=2)
        self.assertTrue(d['inchikey'])

    def test_invalid_smiles_rejected(self):
        with self.assertRaises(ValueError):
            core_chem.parse_molecule('not-a-smiles-structure')


class ImagingTests(unittest.TestCase):
    def test_segmentation_finds_two_disjoint_objects(self):
        img = np.zeros((80, 80), dtype=float)
        yy, xx = np.ogrid[:80, :80]
        img[(xx-22)**2 + (yy-40)**2 <= 8**2] = 1.0
        img[(xx-58)**2 + (yy-40)**2 <= 8**2] = 1.0
        result = core_image.segment(img, method='Otsu', min_size=20, split=False)
        self.assertEqual(result['n_objects'], 2)
        measured = core_image.measure_objects(result['labels'], intensity=img)
        self.assertEqual(len(measured.rows), 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
