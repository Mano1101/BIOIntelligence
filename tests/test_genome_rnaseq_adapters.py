import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd

from biointel import core_genomics as g
from biointel import core_rnaseq as r


class GenomeAdapterTests(unittest.TestCase):
    def test_fastq_qc_counts_and_lengths(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "x.fastq"
            f.write_text("@r1\nACGT\n+\nIIII\n@r2\nGGCC\n+\nHHHH\n", encoding="utf-8")
            result = g.fastq_qc(str(f))
            self.assertEqual(result["reads_examined"], 2)
            self.assertEqual(result["mean_read_length"], 4)
            self.assertAlmostEqual(result["gc_percent"], 75.0)

    def test_fastq_rejects_malformed(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "bad.fastq"
            f.write_text("@r1\nACGT\n+\nII\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                g.fastq_qc(str(f))

    def test_reference_manifest_checksum_and_assembly(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "ref.fa"
            f.write_text(">chr1\nACGT\n", encoding="utf-8")
            m = g.reference_manifest(str(f), "GRCh38", "Homo sapiens")
            self.assertEqual(len(m["sha256"]), 64)
            self.assertEqual(m["assembly"], "GRCh38")

    def test_reference_requires_assembly(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "ref.fa"
            f.write_text(">x\nACGT\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                g.reference_manifest(str(f), "")

    def test_minimap2_command_build(self):
        with tempfile.TemporaryDirectory() as td:
            ref = Path(td) / "ref.fa"
            fq = Path(td) / "r.fq"
            ref.write_text(">x\nACGT\n", encoding="utf-8")
            fq.write_text("@r\nACGT\n+\nIIII\n", encoding="utf-8")
            with patch("biointel.core_genomics._require", return_value="/usr/bin/minimap2"):
                cmd = g.build_minimap2_command(str(ref), [str(fq)], "out.sam", "sr")
            self.assertEqual(cmd[0], "/usr/bin/minimap2")
            self.assertIn("sr", cmd)

    def test_bwa_mem_command_uses_stdout_output(self):
        with tempfile.TemporaryDirectory() as td:
            fq = Path(td) / "r.fq"
            fq.write_text("@r\\nACGT\\n+\\nIIII\\n", encoding="utf-8")
            with patch("biointel.core_genomics._require", return_value="/usr/bin/bwa"):
                cmd = g.build_bwa_mem_command("ref_prefix", [str(fq)], "out.sam")
            self.assertEqual(cmd[:2], ["/usr/bin/bwa", "mem"])
            self.assertNotIn("-o", cmd)

    def test_minimap2_rejects_unknown_preset(self):
        with tempfile.TemporaryDirectory() as td:
            ref = Path(td) / "ref.fa"
            fq = Path(td) / "r.fq"
            ref.write_text(">x\\nACGT\\n", encoding="utf-8")
            fq.write_text("@r\\nACGT\\n+\\nIIII\\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                g.build_minimap2_command(str(ref), [str(fq)], "out.sam", "invalid")


class RNASeqAdapterTests(unittest.TestCase):
    def test_nfcore_samplesheet_validation(self):
        with tempfile.TemporaryDirectory() as td:
            f1, f2 = Path(td)/"r1.fq", Path(td)/"r2.fq"
            f1.write_text("x", encoding="utf-8")
            f2.write_text("x", encoding="utf-8")
            sheet = Path(td)/"samples.csv"
            pd.DataFrame([{"sample":"S1","fastq_1":str(f1),"fastq_2":str(f2),
                           "strandedness":"reverse"}]).to_csv(sheet,index=False)
            df = r.validate_nfcore_samplesheet(str(sheet))
            self.assertEqual(len(df), 1)

    def test_nfcore_rejects_duplicate_samples(self):
        with tempfile.TemporaryDirectory() as td:
            sheet = Path(td)/"samples.csv"
            pd.DataFrame([{"sample":"S1","fastq_1":"a","fastq_2":"b","strandedness":"reverse"},
                          {"sample":"S1","fastq_1":"c","fastq_2":"d","strandedness":"reverse"}]).to_csv(sheet,index=False)
            with self.assertRaises(ValueError):
                r.validate_nfcore_samplesheet(str(sheet), require_files=False)

    def test_nfcore_rejects_bad_strandedness(self):
        with tempfile.TemporaryDirectory() as td:
            sheet = Path(td)/"samples.csv"
            pd.DataFrame([{"sample":"S1","fastq_1":"a","fastq_2":"b","strandedness":"unknown"}]).to_csv(sheet,index=False)
            with self.assertRaises(ValueError):
                r.validate_nfcore_samplesheet(str(sheet), require_files=False)

    def test_nfcore_command_requires_nextflow(self):
        with tempfile.TemporaryDirectory() as td:
            files=[]
            for name in ("samples.csv","ref.fa","genes.gtf"):
                p=Path(td)/name
                p.write_text("dummy", encoding="utf-8")
                files.append(str(p))
            with patch("biointel.core_rnaseq.shutil.which", return_value=None):
                with self.assertRaises(RuntimeError):
                    r.build_nfcore_rnaseq_command(files[0],str(Path(td)/"out"),files[1],files[2])


if __name__ == "__main__":
    unittest.main()
