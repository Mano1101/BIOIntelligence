"""Regression tests for VCF parsing, allele handling, reference validation and domain mapping."""
import os
import tempfile
import unittest
import gzip
from unittest.mock import patch

from biointel import core_vcf as cv


class VCFWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vcf_path = os.path.join(self.tmp.name, "fixture.vcf")
        with open(self.vcf_path, "w", encoding="utf-8") as fh:
            fh.write("##fileformat=VCFv4.2\n")
            fh.write("##INFO=<ID=AF,Number=A,Type=Float,Description=\"Allele frequency\">\n")
            fh.write("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSAMPLE1\n")
            fh.write("1\t3\trsA\tG\tA,T\t60\tPASS\tAF=0.01,0.2;DP=40\tGT:AD:DP\t1/2:10,5,25:40\n")
            fh.write("1\t8\t.\tC\tT\t10\tq10\tAF=0.5;DP=12\tGT:DP\t0/1:12\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_vcf_splits_multi_allelic_record_and_keeps_metadata(self):
        doc = cv.parse_vcf(self.vcf_path)
        self.assertEqual(len(doc.variants), 3)
        self.assertEqual(doc.samples, ["SAMPLE1"])
        self.assertEqual(doc.variants[0].alt, "A")
        self.assertEqual(doc.variants[1].alt, "T")
        self.assertEqual(doc.variants[0].info["AF"], 0.01)
        self.assertEqual(doc.variants[1].info["AF"], 0.2)
        self.assertTrue(doc.variants[0].samples["SAMPLE1"]["GT"]["is_carrier"])
        self.assertTrue(doc.variants[1].samples["SAMPLE1"]["GT"]["is_carrier"])

    def test_filter_pass_quality_and_af(self):
        doc = cv.parse_vcf(self.vcf_path)
        filtered = cv.filter_variants(doc.variants, pass_only=True,
                                      min_quality=30, max_af=0.05)
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0].alt, "A")


    def test_parse_gzipped_vcf(self):
        gz_path = os.path.join(self.tmp.name, "fixture.vcf.gz")
        with gzip.open(gz_path, "wt", encoding="utf-8") as fh:
            with open(self.vcf_path, encoding="utf-8") as src:
                fh.write(src.read())
        doc = cv.parse_vcf(gz_path)
        self.assertEqual(len(doc.variants), 3)

    def test_parse_info_flags_and_arrays(self):
        info = cv.parse_info("DB;AF=0.1,0.2;DP=20;SOMATIC")
        self.assertTrue(info["DB"])
        self.assertEqual(info["AF"], [0.1, 0.2])
        self.assertEqual(info["DP"], 20)
        self.assertTrue(info["SOMATIC"])

    def test_reference_fasta_stream_validation(self):
        fasta = os.path.join(self.tmp.name, "ref.fa")
        with open(fasta, "w", encoding="utf-8") as fh:
            fh.write(">chr1 test reference\n")
            fh.write("AACCGGTT\n")
            fh.write("AACCGGTT\n")
        doc = cv.parse_vcf(self.vcf_path)
        # VCF row at chr1:3 expects G; reference position 3 is C, so mismatch.
        report = cv.validate_reference_fasta_path(doc.variants[:1], fasta)
        self.assertEqual(report[0]["status"], "REF_MISMATCH")
        self.assertEqual(report[0]["expected"], "C")

    def test_reference_match_and_contig_not_found(self):
        fasta = os.path.join(self.tmp.name, "ref.fa")
        with open(fasta, "w", encoding="utf-8") as fh:
            fh.write(">1\nAAGCGGTT\n")
        doc = cv.parse_vcf(self.vcf_path)
        report = cv.validate_reference_fasta_path([doc.variants[0]], fasta)
        self.assertEqual(report[0]["status"], "MATCH")
        other = os.path.join(self.tmp.name, "other.fa")
        with open(other, "w", encoding="utf-8") as fh:
            fh.write(">2\\nAACCGGTT\\n")
        report2 = cv.validate_reference_fasta_path([doc.variants[0]], other)
        self.assertEqual(report2[0]["status"], "CONTIG_NOT_FOUND")

    def test_malformed_vcf_rejected(self):
        bad = os.path.join(self.tmp.name, "bad.vcf")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("##fileformat=VCFv4.2\n#CHROM\tPOS\n1\tbad\n")
        with self.assertRaises(ValueError):
            cv.parse_vcf(bad)

    def test_vep_annotation_attaches_by_region_input(self):
        doc = cv.parse_vcf(self.vcf_path)
        v = doc.variants[0]
        rec = {
            "input": "1 3 3 G/A 1",
            "most_severe": "missense_variant",
            "transcripts": [{
                "gene": "GENE1", "transcript": "ENST1", "canonical": True,
                "consequences": ["missense_variant"], "impact": "MODERATE",
                "protein_position": 10, "hgvsp": "ENSP1:p.Gly10Asp"
            }]
        }
        cv.attach_annotations([v], [rec])
        self.assertEqual(v.annotation["impact"], "MODERATE")
        self.assertEqual(v.annotation["transcripts"][0]["gene"], "GENE1")


    def test_vep_region_service_formats_vcf_allele_and_parses_response(self):
        from biointel import services
        class FakeResponse:
            status_code = 200
            def json(self):
                return [{
                    "input": "1 3 3 G/A 1", "id": "rsA",
                    "seq_region_name": "1", "start": 3, "end": 3,
                    "allele_string": "G/A",
                    "most_severe_consequence": "missense_variant",
                    "transcript_consequences": [{
                        "gene_symbol": "GENE1", "transcript_id": "ENST1",
                        "consequence_terms": ["missense_variant"], "impact": "MODERATE",
                        "protein_start": 10, "hgvsp": "ENSP1:p.Gly10Asp"
                    }]
                }]
        with patch("biointel.services.requests.post", return_value=FakeResponse()) as mocked:
            out = services.vep_annotate_vcf(
                [{"chrom": "chr1", "pos": 3, "ref": "G", "alt": "A"}],
                "homo_sapiens")
        args, kwargs = mocked.call_args
        self.assertTrue(args[0].endswith("/vep/homo_sapiens/region"))
        self.assertEqual(kwargs["json"]["variants"], ["1 3 3 G/A 1"])
        self.assertEqual(out[0]["transcripts"][0]["gene"], "GENE1")

    def test_domain_overlap_maps_protein_residue(self):
        doc = cv.parse_vcf(self.vcf_path)
        v = doc.variants[0]
        v.annotation = {"transcripts": [{"protein_position": "10", "gene": "GENE1"}]}
        cv.annotate_domain_overlap([v], {"entries": [{
            "name": "Kinase domain", "accession": "PF00069",
            "start": 5, "end": 20, "source": "Pfam"
        }]})
        self.assertEqual(v.annotation["domain_overlaps"][0]["domain"], "Kinase domain")

    def test_annotated_vcf_preserves_original_multiallelic_record(self):
        doc = cv.parse_vcf(self.vcf_path)
        doc.variants[0].annotation = {
            "consequences": ["missense_variant"], "impact": "MODERATE",
            "transcripts": [{"gene": "GENE1", "hgvsp": "ENSP1:p.Gly10Asp"}]
        }
        out = os.path.join(self.tmp.name, "out.vcf")
        cv.write_annotated_vcf(doc, out)
        with open(out, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("BIOINTEL_CONSEQUENCE=missense_variant", text)
        self.assertIn("1\t3\trsA\tG\tA,T", text)
        self.assertEqual(sum(1 for line in text.splitlines() if line.startswith("1\t")), 2)

    def test_rows_include_domain_and_carrier_sample(self):
        doc = cv.parse_vcf(self.vcf_path)
        rows = cv.variants_to_rows(doc.variants)
        self.assertEqual(rows[0][17], "SAMPLE1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
