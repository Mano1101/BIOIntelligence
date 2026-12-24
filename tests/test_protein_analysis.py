import os
import tempfile
import unittest
from biointel import core_protein as cp

class ProteinAnalysisTests(unittest.TestCase):
    def test_parse_single_and_multifasta(self):
        rows = cp.parse_fasta('>sp|P1|ONE description\nACDEFGHIKL\n>two\nMNPQRSTVWY')
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['name'], 'sp|P1|ONE description')
        self.assertEqual(rows[1]['sequence'], 'MNPQRSTVWY')

    def test_validation_rejects_nucleotide_and_invalid_symbols(self):
        self.assertTrue(any('nucleotide' in x for x in cp.validate_sequence('ACGTACGTACGT')))
        self.assertTrue(any('Unsupported' in x for x in cp.validate_sequence('ACDE*')))

    def test_protparam_metrics_are_finite(self):
        result = cp.analyse_sequence('MKWVTFISLLFLFSSAYS', 'test')
        self.assertEqual(result['length'], 18)
        self.assertGreater(result['molecular_weight_da'], 1000)
        self.assertGreater(result['isoelectric_point'], 0)
        self.assertEqual(len(result['amino_acid_percent']), 20)
        self.assertAlmostEqual(sum(result['amino_acid_percent'].values()), 100.0, places=2)

    def test_hydropathy_window_coordinates(self):
        rows = cp.hydropathy_profile('ACDEFGHIKL', 5)
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0]['start'], 1)
        self.assertEqual(rows[-1]['end'], 10)

    def test_motif_scan_uses_one_based_coordinates(self):
        hits = cp.scan_motifs('AANASAA')
        glyco = [h for h in hits if h['motif'].startswith('N-linked')]
        self.assertEqual(glyco[0]['start'], 3)
        self.assertEqual(glyco[0]['end'], 5)

    def test_custom_regex_and_bad_regex(self):
        self.assertEqual(len(cp.scan_motifs('AAAAKASTAA', {'custom':'K.ST'})), 1)
        with self.assertRaises(ValueError): cp.scan_motifs('ACDEFGHIKL', {'bad':'['})

    def test_batch_keeps_invalid_record(self):
        rows = cp.batch_analyse('>good\nACDEFGHIKLMNPQRSTVWY\n>bad\nACD*')
        self.assertEqual(len(rows), 2)
        self.assertFalse(rows[0]['error'])
        self.assertTrue(rows[1]['error'])

    def test_csv_export(self):
        rows = cp.batch_analyse('>p1\nACDEFGHIKLMNPQRSTVWY')
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'out.csv')
            cp.export_results_csv(rows, path)
            with open(path, encoding='utf-8-sig') as f: data = f.read()
            self.assertIn('molecular_weight_da', data)
            self.assertIn('p1', data)

if __name__ == '__main__': unittest.main()
