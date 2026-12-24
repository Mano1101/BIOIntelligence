"""Variant calling with no htslib, checked against known planted variants.

Two things are being established.

First, that the caller finds what was put there. Each fixture plants a
specific substitution, insertion or deletion at a known position, and the
test asserts the exact VCF line -- not merely that "a variant was found".

Second, that the pure-Python reader and pysam produce the *same* VCF. One
pileup runs over records from whichever backend is in use, so a difference
between the two would mean the record decoding differs, which is the one
thing that could silently corrupt results on Windows and not on Linux.
"""
import os

import pytest

from biointel import core_bamread as bamread
from biointel import core_varcall as vc
from tests.test_bamread import REFERENCE, build_bam, write_fasta

pysam = pytest.importorskip("pysam", reason="needed as the comparison backend")

CHR1 = REFERENCE["chr1"]


def reads_covering(start, length, depth, sequence=None, name="r",
                   qual_char="I", mapq=60, ref_id=0, cigar=None):
    seq = sequence if sequence is not None else CHR1[start:start + length]
    return [{"name": f"{name}{i}", "seq": seq, "pos": start, "mapq": mapq,
             "ref_id": ref_id, "cigar": cigar or f"{len(seq)}M",
             "qual": qual_char * len(seq)} for i in range(depth)]


def run(tmp_path, reads, prefer_pysam, tag="", **kw):
    bam_path = build_bam(tmp_path / f"in{tag}.bam", reads)
    fasta = write_fasta(tmp_path / f"ref{tag}.fa")
    out = str(tmp_path / f"out{tag}.vcf")
    result = vc.call_variants_from_bam(bam_path, fasta, out,
                                       prefer_pysam=prefer_pysam, **kw)
    body = [line for line in open(out, encoding="utf-8").read().splitlines()
            if not line.startswith("#")]
    return result, body


def both_backends(tmp_path, reads, **kw):
    pure, pure_lines = run(tmp_path, reads, False, "_pure", **kw)
    fast, fast_lines = run(tmp_path, reads, True, "_pysam", **kw)
    assert pure["backend"].startswith("BIOINTELLIGENCE")
    assert fast["backend"] == "pysam/htslib"
    assert pure_lines == fast_lines, \
        "the two readers disagree, so one of them decodes records wrongly"
    return pure, pure_lines


# --------------------------------------------------------------------------
# finding what was planted
# --------------------------------------------------------------------------

def test_a_clean_region_produces_no_calls(tmp_path):
    result, lines = both_backends(tmp_path, reads_covering(10, 30, 20))
    assert lines == []
    assert result["reads_used"] == 20
    assert result["sites_scanned"] == 30


def test_a_homozygous_substitution_is_called_at_the_right_base(tmp_path):
    start, length = 10, 30
    seq = list(CHR1[start:start + length])
    seq[5] = "T" if seq[5] != "T" else "A"
    planted_pos = start + 5
    result, lines = both_backends(
        tmp_path, reads_covering(start, length, 20, sequence="".join(seq)))
    assert len(lines) == 1
    fields = lines[0].split("\t")
    assert fields[0] == "chr1"
    assert int(fields[1]) == planted_pos + 1          # VCF is 1-based
    assert fields[3] == CHR1[planted_pos]
    assert fields[4] == seq[5]
    assert "DP=20" in fields[7]
    assert "AF=1.0000" in fields[7]
    assert fields[9].startswith("1/1:0,20:20")


def test_a_heterozygous_substitution_is_called_as_het(tmp_path):
    start, length = 10, 30
    variant = list(CHR1[start:start + length])
    variant[7] = "G" if variant[7] != "G" else "C"
    reads = (reads_covering(start, length, 10, name="ref")
             + reads_covering(start, length, 10, sequence="".join(variant),
                              name="alt"))
    result, lines = both_backends(tmp_path, reads)
    assert len(lines) == 1
    fields = lines[0].split("\t")
    assert int(fields[1]) == start + 7 + 1
    assert fields[4] == variant[7]
    assert fields[9].startswith("0/1:10,10:20")
    assert "AF=0.5000" in fields[7]


def test_a_deletion_is_called_with_the_anchor_base(tmp_path):
    """VCF represents a deletion as anchor+deleted -> anchor."""
    start = 10
    left = CHR1[start:start + 10]
    right = CHR1[start + 13:start + 23]
    reads = reads_covering(start, 0, 20, sequence=left + right,
                           cigar="10M3D10M")
    result, lines = both_backends(tmp_path, reads)
    assert len(lines) == 1
    fields = lines[0].split("\t")
    anchor = start + 9
    assert int(fields[1]) == anchor + 1
    assert fields[3] == CHR1[anchor:anchor + 4]
    assert fields[4] == CHR1[anchor]
    assert len(fields[3]) - len(fields[4]) == 3


def test_an_insertion_is_called_with_the_anchor_base(tmp_path):
    start = 10
    left = CHR1[start:start + 10]
    inserted = "GGG"
    right = CHR1[start + 10:start + 20]
    reads = reads_covering(start, 0, 20, sequence=left + inserted + right,
                           cigar="10M3I10M")
    result, lines = both_backends(tmp_path, reads)
    assert len(lines) == 1
    fields = lines[0].split("\t")
    anchor = start + 9
    assert int(fields[1]) == anchor + 1
    assert fields[3] == CHR1[anchor]
    assert fields[4] == CHR1[anchor] + inserted


def test_two_variants_on_two_contigs_are_both_found(tmp_path):
    chr1_variant = list(CHR1[10:40])
    chr1_variant[4] = "T" if chr1_variant[4] != "T" else "A"
    chr2 = REFERENCE["chr2"]
    chr2_variant = list(chr2[5:35])
    chr2_variant[9] = "G" if chr2_variant[9] != "G" else "C"
    reads = (reads_covering(10, 30, 20, sequence="".join(chr1_variant))
             + reads_covering(5, 30, 20, sequence="".join(chr2_variant),
                              name="b", ref_id=1))
    result, lines = both_backends(tmp_path, reads)
    assert len(lines) == 2
    assert [line.split("\t")[0] for line in lines] == ["chr1", "chr2"]
    assert int(lines[0].split("\t")[1]) == 10 + 4 + 1
    assert int(lines[1].split("\t")[1]) == 5 + 9 + 1


# --------------------------------------------------------------------------
# the filters doing what they say
# --------------------------------------------------------------------------

def test_depth_below_the_threshold_is_not_called(tmp_path):
    variant = list(CHR1[10:40])
    variant[5] = "T" if variant[5] != "T" else "A"
    result, lines = both_backends(
        tmp_path, reads_covering(10, 30, 5, sequence="".join(variant)),
        min_depth=10)
    assert lines == []
    assert result["low_depth_sites_skipped"] == 30


def test_low_mapping_quality_reads_are_excluded(tmp_path):
    variant = list(CHR1[10:40])
    variant[5] = "T" if variant[5] != "T" else "A"
    result, lines = both_backends(
        tmp_path,
        reads_covering(10, 30, 20, sequence="".join(variant), mapq=5),
        min_mapping_quality=20)
    assert lines == []
    assert result["reads_used"] == 0
    assert result["reads_skipped"] == 20
    assert any("No read passed the filters" in w for w in result["warnings"])


def test_low_base_quality_bases_are_excluded(tmp_path):
    """'!' is Phred 0, so every base is below the threshold."""
    variant = list(CHR1[10:40])
    variant[5] = "T" if variant[5] != "T" else "A"
    result, lines = both_backends(
        tmp_path, reads_covering(10, 30, 20, sequence="".join(variant),
                                 qual_char="!"),
        min_base_quality=20)
    assert lines == []


def test_a_variant_below_the_allele_fraction_is_not_called(tmp_path):
    variant = list(CHR1[10:40])
    variant[5] = "T" if variant[5] != "T" else "A"
    reads = (reads_covering(10, 30, 18, name="ref")
             + reads_covering(10, 30, 2, sequence="".join(variant),
                              name="alt"))
    result, lines = both_backends(tmp_path, reads, min_allele_fraction=0.2,
                                  min_alt_count=3)
    assert lines == []


def test_two_competing_alternates_are_skipped_rather_than_guessed(tmp_path):
    base = CHR1[15]
    others = [b for b in "ACGT" if b != base][:2]
    first = list(CHR1[10:40])
    first[5] = others[0]
    second = list(CHR1[10:40])
    second[5] = others[1]
    reads = (reads_covering(10, 30, 10, sequence="".join(first), name="a")
             + reads_covering(10, 30, 10, sequence="".join(second), name="b"))
    result, lines = both_backends(tmp_path, reads)
    assert lines == []
    assert result["multi_allelic_sites_skipped"] == 1


def test_duplicate_and_secondary_reads_are_excluded(tmp_path):
    variant = list(CHR1[10:40])
    variant[5] = "T" if variant[5] != "T" else "A"
    reads = reads_covering(10, 30, 20, sequence="".join(variant))
    for read in reads[:10]:
        read["flag"] = 0x400          # duplicate
    for read in reads[10:15]:
        read["flag"] = 0x100          # secondary
    result, lines = both_backends(tmp_path, reads, min_depth=5)
    assert result["reads_used"] == 5
    assert result["reads_skipped"] == 15
    assert len(lines) == 1


def test_a_soft_clipped_read_does_not_shift_its_bases(tmp_path):
    """Soft-clipped bases are in the read but not aligned; counting them
    would move every call downstream of the clip."""
    start = 10
    clipped = "TTTT" + CHR1[start:start + 20]
    reads = reads_covering(start, 0, 20, sequence=clipped, cigar="4S20M")
    result, lines = both_backends(tmp_path, reads)
    assert lines == [], "the soft-clipped T bases must not be called"
    assert result["sites_scanned"] == 20


# --------------------------------------------------------------------------
# the two backends, and refusing to call against the wrong reference
# --------------------------------------------------------------------------

def test_the_vcf_records_which_reader_built_it(tmp_path):
    reads = reads_covering(10, 30, 20)
    build_bam(tmp_path / "x.bam", reads)
    fasta = write_fasta(tmp_path / "x.fa")
    out = str(tmp_path / "x.vcf")
    vc.call_variants_from_bam(str(tmp_path / "x.bam"), fasta, out,
                              prefer_pysam=False)
    text = open(out, encoding="utf-8").read()
    assert "##readerBackend=BIOINTELLIGENCE pure-Python BAM reader" in text


def test_a_large_run_agrees_between_backends(tmp_path):
    """Enough reads and positions that an off-by-one in record decoding
    would show up somewhere."""
    reads = []
    for offset in range(0, 60, 5):
        variant = list(CHR1[offset:offset + 25])
        if offset % 10 == 0 and len(variant) > 3:
            variant[3] = "T" if variant[3] != "T" else "A"
        reads += reads_covering(offset, 0, 12, sequence="".join(variant),
                                name=f"o{offset}_")
    result, lines = both_backends(tmp_path, reads, min_depth=5)
    assert lines, "the planted variants should produce some calls"


def test_a_reference_with_the_wrong_contigs_is_refused(tmp_path):
    build_bam(tmp_path / "a.bam", reads_covering(10, 20, 10))
    other = write_fasta(tmp_path / "other.fa", {"chrX": "ACGT" * 30})
    with pytest.raises(ValueError) as caught:
        vc.call_variants_from_bam(str(tmp_path / "a.bam"), other,
                                  str(tmp_path / "a.vcf"))
    assert "chr1" in str(caught.value)
    assert "aligned against a different reference" in str(caught.value)


def test_a_reference_whose_contig_is_a_different_length_is_refused(tmp_path):
    """Same names, different build -- the case that silently produces
    plausible-looking nonsense."""
    build_bam(tmp_path / "b.bam", reads_covering(10, 20, 10))
    wrong = write_fasta(tmp_path / "wrong.fa",
                        {"chr1": "ACGT" * 50, "chr2": REFERENCE["chr2"]})
    with pytest.raises(ValueError) as caught:
        vc.call_variants_from_bam(str(tmp_path / "b.bam"), wrong,
                                  str(tmp_path / "b.vcf"))
    assert "different references" in str(caught.value)


def test_an_unsorted_bam_is_warned_about_not_silently_miscounted(tmp_path):
    reads = reads_covering(10, 20, 10)
    path = build_bam(tmp_path / "u.bam", reads, sort_order="unsorted")
    fasta = write_fasta(tmp_path / "u.fa")
    result = vc.call_variants_from_bam(path, fasta, str(tmp_path / "u.vcf"),
                                       prefer_pysam=False)
    assert any("not 'coordinate'" in w for w in result["warnings"])
    assert any("samtools sort" in w for w in result["warnings"])


def test_a_truncated_bam_is_reported(tmp_path):
    path = build_bam(tmp_path / "t.bam", reads_covering(10, 20, 10))
    data = open(path, "rb").read()
    cut = tmp_path / "cut.bam"
    cut.write_bytes(data[:-28])          # remove the EOF block only
    fasta = write_fasta(tmp_path / "t.fa")
    result = vc.call_variants_from_bam(str(cut), fasta,
                                       str(tmp_path / "t.vcf"),
                                       prefer_pysam=False)
    assert any("truncated" in w for w in result["warnings"])


def test_a_missing_bam_names_the_path(tmp_path):
    fasta = write_fasta(tmp_path / "m.fa")
    with pytest.raises(FileNotFoundError) as caught:
        vc.call_variants_from_bam(str(tmp_path / "nope.bam"), fasta,
                                  str(tmp_path / "m.vcf"))
    assert "nope.bam" in str(caught.value)


@pytest.mark.parametrize("kwargs", [
    {"min_depth": 0}, {"min_alt_count": 0}, {"min_allele_fraction": 0},
    {"min_allele_fraction": 1.5}, {"min_base_quality": 200},
])
def test_impossible_thresholds_are_rejected(tmp_path, kwargs):
    path = build_bam(tmp_path / "v.bam", reads_covering(10, 20, 10))
    fasta = write_fasta(tmp_path / "v.fa")
    with pytest.raises(ValueError):
        vc.call_variants_from_bam(path, fasta, str(tmp_path / "v.vcf"),
                                  **kwargs)


# --------------------------------------------------------------------------
# honesty
# --------------------------------------------------------------------------

def test_the_result_states_its_method_and_its_limits(tmp_path):
    result, _ = run(tmp_path, reads_covering(10, 20, 10), False)
    assert "Single pass over the BAM" in result["method"]
    assert "MAPQ >= 20" in result["method"]
    assert len(result["limitation_notes"]) >= 4
    assert any("threshold caller" in line.lower()
               for line in result["limitation_notes"])
    assert isinstance(result["limitations"], str), \
        "the panel renders this straight into a label"


def test_the_pure_python_run_says_what_throughput_to_expect(tmp_path):
    result, _ = run(tmp_path, reads_covering(10, 20, 10), False)
    assert any("12,000 reads per second" in line
               for line in result["limitation_notes"])
    assert any("no Windows build" in line
               for line in result["limitation_notes"])


def test_the_pysam_run_does_not_carry_the_backend_note(tmp_path):
    """With htslib there is nothing to explain about the reader choice."""
    result, _ = run(tmp_path, reads_covering(10, 20, 10), True)
    assert not any("no Windows build" in line
                   for line in result["limitation_notes"])


def test_the_vcf_header_is_well_formed(tmp_path):
    variant = list(CHR1[10:40])
    variant[5] = "T" if variant[5] != "T" else "A"
    build_bam(tmp_path / "h.bam", reads_covering(10, 30, 20,
                                                 sequence="".join(variant)))
    fasta = write_fasta(tmp_path / "h.fa")
    out = str(tmp_path / "h.vcf")
    vc.call_variants_from_bam(str(tmp_path / "h.bam"), fasta, out,
                              prefer_pysam=False)
    text = open(out, encoding="utf-8").read()
    assert text.startswith("##fileformat=VCFv4.3\n")
    assert '##contig=<ID=chr1,length=111>' in text
    assert "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tsample" in text
    # pysam will refuse to open a VCF whose header it cannot parse.
    with pysam.VariantFile(out) as check:
        assert "chr1" in check.header.contigs
        assert len(list(check)) == 1


def test_the_sample_name_is_sanitised_into_the_header(tmp_path):
    build_bam(tmp_path / "s.bam", reads_covering(10, 20, 10))
    fasta = write_fasta(tmp_path / "s.fa")
    out = str(tmp_path / "s.vcf")
    vc.call_variants_from_bam(str(tmp_path / "s.bam"), fasta, out,
                              sample_name="my sample\tname",
                              prefer_pysam=False)
    header = [l for l in open(out, encoding="utf-8")
              if l.startswith("#CHROM")][0]
    assert header.rstrip("\n").endswith("my_sample_name")
