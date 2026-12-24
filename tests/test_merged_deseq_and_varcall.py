"""PyDESeq2 differential expression and pileup variant calling.

Both are optional installs, so each test skips cleanly when the dependency is
absent rather than failing the suite on a machine that does not have it.
"""
from __future__ import annotations

import importlib.util
import os

import numpy as np
import pandas as pd
import pytest

from biointel import core_deseq, core_varcall

pydeseq2 = pytest.mark.skipif(importlib.util.find_spec("pydeseq2") is None,
                              reason="pydeseq2 is not installed")
pysam_only = pytest.mark.skipif(importlib.util.find_spec("pysam") is None,
                                reason="pysam is not installed (no Windows build)")


@pytest.fixture
def planted_counts(tmp_path):
    """200 genes, 4 vs 4 samples, the first 10 genes raised 4x in the treated arm."""
    rng = np.random.default_rng(0)
    n_genes, n_per = 200, 4
    counts = rng.poisson(200, (n_genes, n_per * 2)).astype(int)
    counts[:10, n_per:] = rng.poisson(800, (10, n_per))
    cols = [f"ctrl{i}" for i in range(n_per)] + [f"trt{i}" for i in range(n_per)]
    cp = tmp_path / "counts.csv"
    mp = tmp_path / "meta.csv"
    pd.DataFrame(counts, index=[f"g{i}" for i in range(n_genes)],
                 columns=cols).to_csv(cp)
    pd.DataFrame({"sample_id": cols,
                  "condition": ["ctrl"] * n_per + ["trt"] * n_per}).to_csv(mp, index=False)
    return str(cp), str(mp)


# ------------------------------------------------------------- DESeq2
@pydeseq2
def test_deseq2_recovers_the_planted_genes(planted_counts):
    cp, mp = planted_counts
    res = core_deseq.run_deseq2(cp, mp, "~condition", "condition", "trt", "ctrl")
    top10 = {r["feature"] for r in res["results"][:10]}
    assert len({f"g{i}" for i in range(10)} & top10) >= 9


@pydeseq2
def test_deseq2_reports_the_fold_change_that_was_planted(planted_counts):
    """Counts were raised 200 -> 800, so log2 fold change should be near 2."""
    cp, mp = planted_counts
    res = core_deseq.run_deseq2(cp, mp, "~condition", "condition", "trt", "ctrl")
    planted = [r for r in res["results"] if r["feature"] in
               {f"g{i}" for i in range(10)}]
    assert len(planted) == 10
    assert all(1.6 < r["log2_fold_change"] < 2.4 for r in planted)
    assert all(r["adjusted_p_value"] < 0.01 for r in planted)


@pydeseq2
def test_deseq2_records_its_engine_and_limits(planted_counts):
    cp, mp = planted_counts
    res = core_deseq.run_deseq2(cp, mp, "~condition", "condition", "trt", "ctrl")
    assert res["engine"] == "PyDESeq2"
    assert res["engine_version"]
    assert "reimplementation" in res["limitations"]


@pydeseq2
def test_deseq2_refuses_normalised_values(tmp_path):
    """TPM or CPM must be rejected, not silently modelled as counts."""
    cols = [f"s{i}" for i in range(8)]
    pd.DataFrame(np.full((20, 8), 3.7), index=[f"g{i}" for i in range(20)],
                 columns=cols).to_csv(tmp_path / "c.csv")
    pd.DataFrame({"sample_id": cols,
                  "condition": ["a"] * 4 + ["b"] * 4}).to_csv(tmp_path / "m.csv",
                                                              index=False)
    with pytest.raises(ValueError, match="integer raw counts"):
        core_deseq.run_deseq2(str(tmp_path / "c.csv"), str(tmp_path / "m.csv"),
                              "~condition", "condition", "b", "a")


@pytest.mark.parametrize("design,message", [
    ("condition", "must start with"),
    ("~condition*batch", "additive"),
    ("~condition+condition", "only once"),
])
def test_deseq2_rejects_designs_it_cannot_honour(planted_counts, design, message):
    cp, mp = planted_counts
    with pytest.raises(ValueError, match=message):
        core_deseq.run_deseq2(cp, mp, design, "condition", "trt", "ctrl")


def test_deseq2_requires_two_replicates_per_level(tmp_path):
    cols = [f"s{i}" for i in range(4)]
    rng = np.random.default_rng(1)
    pd.DataFrame(rng.poisson(100, (30, 4)), index=[f"g{i}" for i in range(30)],
                 columns=cols).to_csv(tmp_path / "c.csv")
    pd.DataFrame({"sample_id": cols,
                  "condition": ["a", "b", "c", "d"]}).to_csv(tmp_path / "m.csv",
                                                             index=False)
    with pytest.raises(ValueError, match="replicate"):
        core_deseq.run_deseq2(str(tmp_path / "c.csv"), str(tmp_path / "m.csv"),
                              "~condition", "condition", "b", "a")


# ----------------------------------------------------- variant calling
@pytest.fixture
def planted_bam(tmp_path):
    """A 100 bp reference and 20 identical reads carrying A>G at position 21."""
    pysam = pytest.importorskip("pysam")
    ref = tmp_path / "ref.fa"
    ref.write_text(">chr1\n" + "ACGT" * 25 + "\n", encoding="utf-8")
    pysam.faidx(str(ref))
    alt = list("ACGT" * 25)
    alt[20] = "G"                                   # 1-based position 21
    header = "@HD\tVN:1.6\tSO:coordinate\n@SQ\tSN:chr1\tLN:100\n"
    reads = "\n".join(
        f"r{i}\t0\tchr1\t1\t60\t100M\t*\t0\t0\t{''.join(alt)}\t{'I' * 100}"
        for i in range(20))
    sam = tmp_path / "r.sam"
    sam.write_text(header + reads + "\n", encoding="utf-8")
    bam = tmp_path / "r.bam"
    pysam.view("-b", "-o", str(bam), str(sam), catch_stdout=False)
    pysam.index(str(bam))
    return str(bam), str(ref)


@pysam_only
def test_variant_caller_finds_the_planted_snv(planted_bam, tmp_path):
    bam, ref = planted_bam
    out = str(tmp_path / "out.vcf")
    res = core_varcall.call_variants_from_bam(bam, ref, out)
    hits = [v for v in res["variants"] if v["position_1based"] == 21]
    assert len(hits) == 1
    assert hits[0]["reference"] == "A" and hits[0]["alternate"] == "G"
    assert hits[0]["depth"] == 20
    assert hits[0]["allele_fraction"] == pytest.approx(1.0)


@pysam_only
def test_variant_caller_writes_a_valid_vcf(planted_bam, tmp_path):
    bam, ref = planted_bam
    out = str(tmp_path / "out.vcf")
    core_varcall.call_variants_from_bam(bam, ref, out)
    text = open(out).read()
    assert text.startswith("##fileformat=VCF")
    assert "#CHROM\tPOS\tID\tREF\tALT" in text
    assert "\tchr1\t21\t" in text or "chr1\t21\t" in text


@pysam_only
def test_variant_caller_honours_the_depth_threshold(planted_bam, tmp_path):
    """Above the available depth, nothing is called and the sites count as skipped."""
    bam, ref = planted_bam
    res = core_varcall.call_variants_from_bam(bam, ref, str(tmp_path / "o.vcf"),
                                              min_depth=50)
    assert res["variants_called"] == 0
    assert res["low_depth_sites_skipped"] > 0


@pysam_only
def test_variant_caller_rejects_a_mismatched_reference(planted_bam, tmp_path):
    import pysam
    bam, _ = planted_bam
    other = tmp_path / "other.fa"
    other.write_text(">chrX\n" + "ACGT" * 25 + "\n", encoding="utf-8")
    pysam.faidx(str(other))
    with pytest.raises(ValueError, match="no sequence for BAM contig"):
        core_varcall.call_variants_from_bam(bam, str(other), str(tmp_path / "o.vcf"))


def test_variant_caller_reports_missing_files():
    with pytest.raises((FileNotFoundError, RuntimeError)):
        core_varcall.call_variants_from_bam("nope.bam", "nope.fa", "o.vcf")


def test_variant_caller_rejects_impossible_thresholds(tmp_path):
    open(tmp_path / "a.bam", "wb").close()
    open(tmp_path / "a.fa", "w").close()
    with pytest.raises(ValueError):
        core_varcall.call_variants_from_bam(str(tmp_path / "a.bam"),
                                            str(tmp_path / "a.fa"),
                                            str(tmp_path / "o.vcf"),
                                            min_allele_fraction=1.5)
    assert os.path.exists(tmp_path / "a.bam")
