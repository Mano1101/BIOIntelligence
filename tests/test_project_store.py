"""Regression tests for project persistence and provenance."""
import json
import os
import tempfile
import unittest
from biointel.project import Project


class ProjectStoreTests(unittest.TestCase):
    def test_project_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, 'roundtrip.bioproj')
            p = Project(path, 'Regression project')
            sid = p.add_sequence('TP53 fragment', 'dna', 'ATGGCC', source='test fixture')
            aid = p.log_analysis('Sequence', 'GC analysis', subject='TP53 fragment',
                                 params={'window': 3}, result={'gc_percent': 66.7},
                                 provenance='test-suite')
            p.add_file(os.path.join(td, 'result.csv'), 'table', aid)
            self.assertEqual(p.name, 'Regression project')
            self.assertEqual(p.get_sequence(sid)['sequence'], 'ATGGCC')
            row = p.get_analysis(aid)
            self.assertEqual(json.loads(row['params_json']), {'window': 3})
            self.assertEqual(json.loads(row['result_json']), {'gc_percent': 66.7})
            self.assertEqual(row['provenance'], 'test-suite')
            self.assertEqual(p.counts(), {'sequences': 1, 'analyses': 1, 'files': 1})
            p.close()
            # Reopening must preserve the project and its stored data.
            p2 = Project(path)
            self.assertEqual(p2.name, 'Regression project')
            self.assertEqual(p2.counts()['analyses'], 1)
            p2.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
