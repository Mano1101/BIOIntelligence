import unittest
from unittest.mock import patch
from biointel import core_reactome as r


class FakeResponse:
    def __init__(self, data): self._data=data
    def raise_for_status(self): pass
    def json(self): return self._data


class ReactomeKnowledgeTests(unittest.TestCase):
    @patch("biointel.core_reactome._request")
    def test_identifier_analysis_parses_pathway_statistics(self, request):
        request.return_value=FakeResponse({
            "summary":{"token":"abc123","version":"test"},
            "pathways":[{
                "stId":"R-HSA-123","name":"Apoptosis",
                "species":{"name":"Homo sapiens"},
                "entities":{"found":{"identifier":["TP53","BAX"],"name":["TP53","BAX"]},
                            "total":200,"pValue":0.001,"fdr":0.01},
                "reactions":{"found":3,"total":12}}],
            "identifiersNotFound":["NOT_A_GENE"]})
        out=r.analyse_identifiers(["TP53","BAX","TP53"],"9606")
        self.assertEqual(out["token"],"abc123")
        self.assertEqual(len(out["input_identifiers"]),2)
        self.assertEqual(out["pathways"][0]["found_entities"],2)
        self.assertEqual(out["pathways"][0]["total_entities"],200)
        self.assertEqual(out["pathways"][0]["fdr"],0.01)
        self.assertEqual(out["identifiers_not_found"],["NOT_A_GENE"])
        self.assertIn("ANALYSIS=abc123",out["analysis_url"])

    @patch("biointel.core_reactome._request")
    def test_pathway_detail_extracts_disease_annotations(self, request):
        request.return_value=FakeResponse({
            "stId":"R-HSA-123","displayName":"Disease pathway",
            "species":{"displayName":"Homo sapiens"},
            "isInDisease":True,
            "disease":[{"displayName":"Example disease","identifier":"OMIM:1"}]})
        out=r.pathway_details("R-HSA-123")
        self.assertTrue(out["is_disease"])
        self.assertEqual(out["diseases"],["Example disease"])
        self.assertEqual(out["disease_identifiers"],["OMIM:1"])

    def test_rejects_short_gene_lists(self):
        with self.assertRaises(ValueError): r.analyse_identifiers(["TP53"])

    def test_rejects_invalid_reactome_stable_id(self):
        with self.assertRaises(ValueError): r.pathway_details("not-an-id")

    @patch("biointel.core_reactome._request")
    def test_pathway_rows_are_export_safe(self, request):
        request.return_value=FakeResponse({"summary":{},"pathways":[
            {"stId":"R-HSA-1","name":"Pathway","entities":{"found":2,"total":5,
             "pValue":0.02,"fdr":0.04}}]})
        out=r.analyse_identifiers(["A","B"])
        rows=r.pathway_analysis_rows(out)
        self.assertEqual(rows[0]["stId"],"R-HSA-1")
        self.assertNotIn("raw",rows[0])


if __name__=="__main__":
    unittest.main()
