import json
import os
import tempfile
import unittest
from unittest.mock import patch

from biointel import core_protein as cp


class ProteinAnnotationTests(unittest.TestCase):
    def test_uniprot_feature_grouping_and_metadata(self):
        payload = {
            "primaryAccession": "P04637",
            "uniProtkbId": "P53_HUMAN",
            "organism": {"scientificName": "Homo sapiens"},
            "proteinDescription": {"recommendedName": {"fullName": {"value": "Cellular tumor antigen p53"}}},
            "genes": [{"geneName": {"value": "TP53"}}],
            "sequence": {"length": 10, "value": "MEEPQSDPSV"},
            "keywords": [{"name": "Transcription"}],
            "comments": [
                {"commentType": "FUNCTION", "texts": [{"value": "Sequence-specific DNA binding."}]}
            ],
            "uniProtKBCrossReferences": [
                {"database": "GO", "id": "GO:0003677",
                 "properties": [{"key": "GoTerm", "value": "F:DNA binding"},
                                {"key": "GoEvidenceType", "value": "IEA:InterPro"}]}
            ],
            "features": [
                {"type": "Domain", "description": "DNA-binding domain",
                 "location": {"start": {"value": 1}, "end": {"value": 5}}},
                {"type": "Modified residue", "description": "Phosphoserine",
                 "location": {"start": {"value": 6}, "end": {"value": 6}}},
                {"type": "Region", "description": "Transactivation region",
                 "location": {"start": {"value": 7}, "end": {"value": 9}}},
            ],
        }
        with patch.object(cp, "_http_json", return_value=payload):
            result = cp.fetch_uniprot_annotation("P04637")
        self.assertEqual(result["accession"], "P04637")
        self.assertEqual(result["gene_names"], ["TP53"])
        self.assertEqual(len(result["domains"]), 2)
        self.assertEqual(len(result["ptms"]), 1)
        self.assertEqual(result["ptms"][0]["start"], 6)
        self.assertEqual(result["go_terms"][0]["go_id"], "GO:0003677")
        self.assertEqual(result["functional_comments"][0]["type"], "FUNCTION")
        self.assertEqual(result["keywords"], ["Transcription"])

    def test_interpro_result_normalisation(self):
        payload = {"results": [{
            "metadata": {"accession": "IPR0001", "name": "Example domain",
                         "type": "Domain", "source_database": "Pfam"},
            "proteins": [{"entry_protein_locations": [{
                "fragments": [{"start": 4, "end": 20, "description": "Active site region"}]
            }]}],
        }], "next": None}
        with patch.object(cp, "_http_json", return_value=payload):
            rows = cp.fetch_interpro_annotation("P04637")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["accession"], "IPR0001")
        self.assertEqual(rows[0]["locations"][0]["start"], 4)

    def test_accession_validation(self):
        with self.assertRaises(ValueError):
            cp.fetch_uniprot_annotation("bad accession!")

    def test_annotation_export_preserves_provenance(self):
        # A folder, not NamedTemporaryFile: on Windows a NamedTemporaryFile
        # cannot be opened a second time while it is still open.
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "annotation.json")
            cp.export_annotation_json({"accession": "P04637", "source": "UniProtKB"}, [], path)
            with open(path, encoding="utf-8") as handle:
                saved = json.load(handle)
        self.assertEqual(saved["uniprot"]["source"], "UniProtKB")
        self.assertEqual(saved["interpro"], [])


if __name__ == "__main__":
    unittest.main()
