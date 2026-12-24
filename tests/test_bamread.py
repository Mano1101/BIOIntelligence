"""The pure-Python BAM reader, checked against htslib.

This is the test that matters. The reader was written from the SAM/BAM
specification, and a reader checked only against a writer built from the
same reading of the same document proves nothing -- both would carry the
same misunderstanding. So every fixture here is written by pysam, which is
htslib, and the pure-Python reader has to agree with it field by field.

pysam is present in the environment this suite runs in and absent from the
Windows build, which is the whole reason the pure-Python reader exists.
These tests skip where it is missing; they are the cross-check, and on a
machine without htslib there is nothing to cross-check against.
"""
import os
import struct

import pytest

from biointel import core_bamread as bam

pysam = pytest.importorskip("pysam", reason="htslib is the reference here")


REFERENCE = {
    "chr1": ("ACGTACGTAAGGCCTTACGTACGTGGCCAATTACGTACGTTTAACCGGACGTACGT"
             "GATTACAGATTACAGGCCTTAAGGCCTTAACGTACGTACGTACGTAAGGCCTTAC"),
    "chr2": "TTTTAAAACCCCGGGGTTTTAAAACCCCGGGGATATATATCGCGCGCGTATATATA",
}


def write_fasta(path, sequences=REFERENCE, width=60):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        for name, seq in sequences.items():
            handle.write(f">{name} test contig\n")
            for i in range(0, len(seq), width):
                handle.write(seq[i:i + width] + "\n")
    return str(path)


def build_bam(path, reads, sequences=REFERENCE, sort_order="coordinate"):
    """Write a BAM with pysam -- the reference implementation.

    No index is written: the pure-Python reader scans and has no BAI
    support, so indexing a fixture would only add a sortedness requirement
    none of these tests need.
    """
    header = {"HD": {"VN": "1.6", "SO": sort_order},
              "SQ": [{"SN": name, "LN": len(seq)}
                     for name, seq in sequences.items()]}
    with pysam.AlignmentFile(str(path), "wb", header=header) as out:
        for spec in reads:
            record = pysam.AlignedSegment(out.header)
            record.query_name = spec["name"]
            record.query_sequence = spec["seq"]
            record.flag = spec.get("flag", 0)
            record.reference_id = spec.get("ref_id", 0)
            record.reference_start = spec["pos"]
            record.mapping_quality = spec.get("mapq", 60)
            record.cigarstring = spec.get("cigar", f"{len(spec['seq'])}M")
            record.query_qualities = pysam.qualitystring_to_array(
                spec.get("qual", "I" * len(spec["seq"])))
            record.next_reference_id = -1
            record.next_reference_start = -1
            record.template_length = 0
            out.write(record)
    return str(path)


def simple_reads(n=12, contig="chr1", start=10, length=20, ref_id=0):
    seq = REFERENCE[contig]
    return [{"name": f"read{i}", "seq": seq[start:start + length],
             "pos": start, "ref_id": ref_id} for i in range(n)]


@pytest.fixture
def plain_bam(tmp_path):
    return build_bam(tmp_path / "plain.bam", simple_reads())


# --------------------------------------------------------------------------
# BGZF
# --------------------------------------------------------------------------

def test_a_real_bam_is_recognised_as_bgzf(plain_bam):
    with bam.BgzfReader(plain_bam) as reader:
        assert reader.read(4) == b"BAM\x01"
        assert reader.blocks_read >= 1


def test_the_end_of_file_marker_is_found_on_a_complete_file(plain_bam):
    assert bam.has_bgzf_eof(plain_bam)


def test_a_truncated_file_is_reported_as_truncated(tmp_path, plain_bam):
    cut = tmp_path / "cut.bam"
    cut.write_bytes(open(plain_bam, "rb").read()[:-40])
    assert not bam.has_bgzf_eof(str(cut))
    assert bam.BamFile(str(cut)).truncated


def test_a_plain_gzip_file_is_refused_with_the_reason(tmp_path):
    import gzip
    path = tmp_path / "notbgzf.gz"
    with gzip.open(path, "wb") as handle:
        handle.write(b"BAM\x01 but gzipped the ordinary way")
    with pytest.raises(bam.BamFormatError) as caught:
        bam.BgzfReader(str(path)).read(4)
    assert "not BGZF" in str(caught.value)


def test_an_uncompressed_file_is_refused_before_anything_is_decoded(tmp_path):
    path = tmp_path / "plain.sam"
    path.write_text("@HD\tVN:1.6\n", encoding="utf-8")
    with pytest.raises(bam.BamFormatError) as caught:
        bam.BgzfReader(str(path))
    assert "not a BGZF file" in str(caught.value)


def _bgzf_block(payload: bytes, crc: int | None = None) -> bytes:
    """One BGZF block built to the specification, optionally with a wrong
    CRC so the reader's integrity check can be exercised."""
    import zlib
    deflated = zlib.compressobj(6, zlib.DEFLATED, -15)
    body = deflated.compress(payload) + deflated.flush()
    bsize = len(body) + 25 + 1 - 1          # header 12 + xlen 6 + trailer 8 - 1
    head = struct.pack("<BBBBIBBH", 31, 139, 8, 4, 0, 0, 255, 6)
    extra = struct.pack("<BBHH", 66, 67, 2, bsize)
    trailer = struct.pack("<II",
                          zlib.crc32(payload) if crc is None else crc,
                          len(payload))
    return head + extra + body + trailer


def test_a_block_whose_checksum_is_wrong_is_refused(tmp_path):
    path = tmp_path / "badcrc.bgzf"
    path.write_bytes(_bgzf_block(b"BAM\x01" + b"\x00" * 64, crc=0xDEADBEEF)
                     + bam.BGZF_EOF)
    with pytest.raises(bam.BamFormatError) as caught:
        bam.BgzfReader(str(path)).read(8)
    assert "CRC" in str(caught.value)
    assert "damaged" in str(caught.value)


def test_a_block_whose_declared_size_is_wrong_is_refused(tmp_path):
    import zlib
    payload = b"BAM\x01" + b"\x00" * 64
    block = bytearray(_bgzf_block(payload))
    struct.pack_into("<I", block, len(block) - 4, len(payload) + 10)
    path = tmp_path / "badsize.bgzf"
    path.write_bytes(bytes(block) + bam.BGZF_EOF)
    with pytest.raises(bam.BamFormatError) as caught:
        bam.BgzfReader(str(path)).read(8)
    assert "declares" in str(caught.value)


def test_a_handmade_block_reads_back_identically(tmp_path):
    """Confirms the block builder above really is BGZF, so the two failure
    tests are failing for the reason they claim."""
    payload = b"hello bgzf" * 500
    path = tmp_path / "ok.bgzf"
    path.write_bytes(_bgzf_block(payload) + bam.BGZF_EOF)
    with bam.BgzfReader(str(path)) as reader:
        assert reader.read(len(payload)) == payload


def test_the_eof_marker_constant_matches_what_htslib_writes(plain_bam):
    with open(plain_bam, "rb") as handle:
        handle.seek(os.path.getsize(plain_bam) - 28)
        assert handle.read(28) == bam.BGZF_EOF


# --------------------------------------------------------------------------
# the header
# --------------------------------------------------------------------------

def test_the_header_matches_pysam(plain_bam):
    with pysam.AlignmentFile(plain_bam, "rb") as reference, \
            bam.BamFile(plain_bam) as mine:
        assert mine.references == list(reference.references)
        assert mine.lengths == list(reference.lengths)
        for name in reference.references:
            assert mine.get_reference_length(name) == \
                reference.get_reference_length(name)


def test_the_sort_order_is_read_from_the_header(plain_bam):
    with bam.BamFile(plain_bam) as mine:
        assert mine.sort_order == "coordinate"


def test_an_unknown_contig_names_the_ones_that_exist(plain_bam):
    with bam.BamFile(plain_bam) as mine:
        with pytest.raises(KeyError) as caught:
            mine.get_reference_length("chrZ")
        assert "chr1" in str(caught.value)


def test_a_bgzf_file_that_is_not_bam_says_so(tmp_path):
    path = tmp_path / "other.gz"
    with pysam.BGZFile(str(path), "wb") as handle:
        handle.write(b"##fileformat=VCFv4.3\n")
    with pytest.raises(bam.BamFormatError) as caught:
        bam.BamFile(str(path))
    assert "BAM" in str(caught.value)


# --------------------------------------------------------------------------
# records, against htslib field by field
# --------------------------------------------------------------------------

def test_every_record_field_matches_pysam(tmp_path):
    reads = [
        {"name": "exact", "seq": "ACGTACGTAA", "pos": 0, "cigar": "10M"},
        {"name": "softclipped", "seq": "TTACGTACGTAAGG", "pos": 2,
         "cigar": "2S10M2S"},
        {"name": "deletion", "seq": "ACGTACGT", "pos": 4, "cigar": "4M3D4M"},
        {"name": "insertion", "seq": "ACGTTTTACGT", "pos": 6,
         "cigar": "4M3I4M"},
        {"name": "reversed", "seq": "ACGTACGTAA", "pos": 8, "cigar": "10M",
         "flag": 16},
        {"name": "lowmapq", "seq": "ACGTACGTAA", "pos": 10, "cigar": "10M",
         "mapq": 3},
        {"name": "odd_length", "seq": "ACGTACG", "pos": 12, "cigar": "7M"},
        {"name": "chr2read", "seq": "TTTTAAAACC", "pos": 0, "cigar": "10M",
         "ref_id": 1},
    ]
    path = build_bam(tmp_path / "varied.bam", reads, sort_order="unsorted")
    with pysam.AlignmentFile(path, "rb") as reference:
        expected = list(reference)
    with bam.BamFile(path) as mine:
        got = list(mine)
    assert len(got) == len(expected) == len(reads)
    for theirs, ours in zip(expected, got):
        assert ours.query_name == theirs.query_name
        assert ours.flag == theirs.flag
        assert ours.ref_id == theirs.reference_id
        assert ours.pos == theirs.reference_start
        assert ours.mapq == theirs.mapping_quality
        assert ours.query_sequence == theirs.query_sequence
        assert list(ours.query_qualities) == list(theirs.query_qualities)
        assert ours.cigar == [(bam.CIGAR_OPS[op], length)
                              for op, length in theirs.cigartuples]
        assert ours.reference_end == theirs.reference_end
        assert ours.reference_length == theirs.reference_length
        assert ours.is_reverse == theirs.is_reverse
        assert ours.is_unmapped == theirs.is_unmapped


def test_an_odd_length_sequence_is_not_given_a_phantom_base(tmp_path):
    """The low nibble of the final packed byte is undefined; a reader that
    keeps it reports a read one base longer than it is."""
    path = build_bam(tmp_path / "odd.bam",
                     [{"name": "odd", "seq": "ACGTACG", "pos": 0,
                       "cigar": "7M"}])
    with bam.BamFile(path) as mine:
        record = next(iter(mine))
    assert record.query_sequence == "ACGTACG"
    assert len(record.query_sequence) == 7


def test_every_nibble_code_decodes_as_the_specification_says(tmp_path):
    """Ambiguity codes are rare in real data and must still be right."""
    sequence = "ACGTNRYKMSWBDHV"
    path = build_bam(tmp_path / "ambig.bam",
                     [{"name": "amb", "seq": sequence, "pos": 0,
                       "cigar": f"{len(sequence)}M"}])
    with pysam.AlignmentFile(path, "rb") as reference:
        theirs = next(iter(reference)).query_sequence
    with bam.BamFile(path) as mine:
        ours = next(iter(mine)).query_sequence
    assert ours == theirs


def test_aligned_pairs_agree_with_pysam_through_indels(tmp_path):
    reads = [
        {"name": "d", "seq": "ACGTACGT", "pos": 4, "cigar": "4M3D4M"},
        {"name": "i", "seq": "ACGTTTTACGT", "pos": 6, "cigar": "4M3I4M"},
        {"name": "s", "seq": "TTACGTACGTAAGG", "pos": 2, "cigar": "2S10M2S"},
    ]
    path = build_bam(tmp_path / "pairs.bam", reads, sort_order="unsorted")
    with pysam.AlignmentFile(path, "rb") as reference:
        expected = [[(r, q) for q, r in record.get_aligned_pairs(matches_only=True)]
                    for record in reference]
    with bam.BamFile(path) as mine:
        got = [list(record.aligned_pairs()) for record in mine]
    assert got == expected


def test_missing_qualities_are_reported_as_absent(tmp_path):
    """htslib writes 0xFF bytes when a read has no qualities; that must come
    back as None and not as a run of score 255."""
    path = str(tmp_path / "noqual.bam")
    header = {"HD": {"VN": "1.6"},
              "SQ": [{"SN": "chr1", "LN": len(REFERENCE["chr1"])}]}
    with pysam.AlignmentFile(path, "wb", header=header) as out:
        record = pysam.AlignedSegment(out.header)
        record.query_name = "noqual"
        record.query_sequence = "ACGTACGTAA"
        record.flag = 0
        record.reference_id = 0
        record.reference_start = 0
        record.mapping_quality = 60
        record.cigarstring = "10M"
        out.write(record)
    with bam.BamFile(path) as mine:
        assert next(iter(mine)).query_qualities is None


def test_an_empty_bam_yields_no_records(tmp_path):
    path = build_bam(tmp_path / "empty.bam", [])
    with bam.BamFile(path) as mine:
        assert mine.references == ["chr1", "chr2"]
        assert list(mine) == []


def test_a_thousand_records_all_round_trip(tmp_path):
    reads = simple_reads(n=1000)
    path = build_bam(tmp_path / "many.bam", reads)
    with bam.BamFile(path) as mine:
        got = list(mine)
    assert len(got) == 1000
    assert {r.query_sequence for r in got} == {reads[0]["seq"]}


def test_a_record_shorter_than_its_fixed_portion_is_refused(tmp_path,
                                                            plain_bam):
    """A length field claiming less than 32 bytes cannot be a record."""
    import io
    raw = io.BytesIO()
    with bam.BgzfReader(plain_bam) as reader:
        raw.write(reader.read(1 << 20))
    data = raw.getvalue()
    # Rebuild a BAM whose first record claims to be 8 bytes long.
    header_end = data.index(b"BAM\x01")
    l_text = struct.unpack_from("<I", data, header_end + 4)[0]
    at = header_end + 8 + l_text
    n_ref = struct.unpack_from("<I", data, at)[0]
    at += 4
    for _ in range(n_ref):
        l_name = struct.unpack_from("<I", data, at)[0]
        at += 4 + l_name + 4
    broken = bytearray(data)
    struct.pack_into("<I", broken, at, 8)
    path = tmp_path / "shortrec.bam"
    with pysam.BGZFile(str(path), "wb") as handle:
        handle.write(bytes(broken))
    with pytest.raises(bam.BamFormatError) as caught:
        list(bam.BamFile(str(path)))
    assert "shorter than" in str(caught.value)


# --------------------------------------------------------------------------
# FASTA
# --------------------------------------------------------------------------

@pytest.fixture
def fasta(tmp_path):
    return write_fasta(tmp_path / "ref.fa")


def test_fasta_contigs_and_lengths_match_pysam(fasta):
    pysam.faidx(fasta)
    with pysam.FastaFile(fasta) as theirs, bam.FastaFile(fasta) as ours:
        assert ours.references == list(theirs.references)
        for name in theirs.references:
            assert ours.get_reference_length(name) == \
                theirs.get_reference_length(name)


@pytest.mark.parametrize("name,start,end", [
    ("chr1", 0, 1), ("chr1", 0, 10), ("chr1", 5, 25), ("chr1", 55, 70),
    ("chr1", 59, 61), ("chr1", 60, 61), ("chr1", 100, 111),
    ("chr2", 0, 56), ("chr2", 30, 40), ("chr1", 0, 111),
])
def test_every_fetch_matches_pysam(fasta, name, start, end):
    """Including spans that cross a line boundary, which is where offset
    arithmetic goes wrong."""
    pysam.faidx(fasta)
    with pysam.FastaFile(fasta) as theirs, bam.FastaFile(fasta) as ours:
        assert ours.fetch(name, start, end) == theirs.fetch(name, start, end)


def test_fetching_past_the_end_stops_at_the_end(fasta):
    with bam.FastaFile(fasta) as ours:
        whole = ours.fetch("chr1")
        assert ours.fetch("chr1", 0, 10_000) == whole
        assert ours.fetch("chr1", len(whole), len(whole) + 5) == ""
        assert ours.fetch("chr1", 20, 10) == ""


def test_a_fasta_with_a_different_line_width_still_reads(tmp_path):
    path = write_fasta(tmp_path / "w17.fa", width=17)
    pysam.faidx(path)
    with pysam.FastaFile(path) as theirs, bam.FastaFile(path) as ours:
        for name in theirs.references:
            assert ours.fetch(name) == theirs.fetch(name)
            assert ours.fetch(name, 3, 40) == theirs.fetch(name, 3, 40)


def test_a_single_line_fasta_reads(tmp_path):
    path = write_fasta(tmp_path / "oneline.fa", width=10_000)
    with bam.FastaFile(path) as ours:
        assert ours.fetch("chr1") == REFERENCE["chr1"]
        assert ours.fetch("chr1", 10, 20) == REFERENCE["chr1"][10:20]


def test_windows_line_endings_do_not_shift_the_sequence(tmp_path):
    path = tmp_path / "crlf.fa"
    body = ">chr1 test\r\n" + "\r\n".join(
        REFERENCE["chr1"][i:i + 20]
        for i in range(0, len(REFERENCE["chr1"]), 20)) + "\r\n"
    path.write_bytes(body.encode())
    with bam.FastaFile(str(path)) as ours:
        assert ours.fetch("chr1") == REFERENCE["chr1"]
        assert ours.fetch("chr1", 25, 45) == REFERENCE["chr1"][25:45]


def test_a_ragged_fasta_is_read_correctly_not_quickly(tmp_path):
    """Uneven line lengths break the arithmetic, so the scan marks the
    sequence and fetch falls back to reading it whole."""
    path = tmp_path / "ragged.fa"
    path.write_text(">chr1 ragged\nACGTACGTAA\nGGCC\nTTACGTACGTAC\nGT\n",
                    encoding="utf-8")
    expected = "ACGTACGTAAGGCCTTACGTACGTACGT"
    with bam.FastaFile(str(path)) as ours:
        assert ours.fetch("chr1") == expected
        assert ours.fetch("chr1", 8, 20) == expected[8:20]


def test_the_index_is_cached_and_reused(tmp_path):
    path = write_fasta(tmp_path / "cached.fa")
    with bam.FastaFile(path) as first:
        first.fetch("chr1", 0, 5)
    assert os.path.isfile(path + ".biointel-index.json")
    with bam.FastaFile(path) as second:
        assert second.fetch("chr1", 0, 5) == REFERENCE["chr1"][:5]


def test_a_stale_cache_is_rebuilt_rather_than_trusted(tmp_path):
    path = write_fasta(tmp_path / "stale.fa")
    with bam.FastaFile(path) as handle:
        handle.fetch("chr1", 0, 5)
    write_fasta(path, {"chrNEW": "GGGGCCCCAAAATTTT"})
    with bam.FastaFile(path) as handle:
        assert handle.references == ["chrNEW"]
        assert handle.fetch("chrNEW") == "GGGGCCCCAAAATTTT"


def test_a_corrupt_cache_is_rebuilt_rather_than_crashing(tmp_path):
    path = write_fasta(tmp_path / "badcache.fa")
    with bam.FastaFile(path) as handle:
        handle.fetch("chr1", 0, 5)
    open(path + ".biointel-index.json", "w").write("{not json")
    with bam.FastaFile(path) as handle:
        assert handle.fetch("chr1", 0, 5) == REFERENCE["chr1"][:5]


def test_a_file_with_no_fasta_records_says_so(tmp_path):
    path = tmp_path / "notfasta.txt"
    path.write_text("just some text\nwith no header line\n", encoding="utf-8")
    with pytest.raises(bam.BamFormatError) as caught:
        bam.FastaFile(str(path))
    assert "no line begins with '>'" in str(caught.value)


def test_an_unknown_contig_lists_what_is_there(fasta):
    with bam.FastaFile(fasta) as ours:
        with pytest.raises(KeyError) as caught:
            ours.fetch("chrZ", 0, 5)
        assert "chr1" in str(caught.value)


# --------------------------------------------------------------------------
# which backend
# --------------------------------------------------------------------------

def test_the_backend_is_named_so_results_can_record_it():
    assert bam.pysam_available() is True
    assert bam.backend_name() == "pysam/htslib"


def test_the_speed_note_quotes_a_measurement_not_a_guess():
    note = bam.speed_note("BIOINTELLIGENCE pure-Python BAM reader")
    assert "12,000 reads per second" in note
    assert "within 5%" in note
    assert "whole genome is not practical" in note


def test_the_speed_note_is_the_same_honest_figure_for_both_readers():
    """The bottleneck is the shared pileup, so the throughput claim does not
    change with the reader; only the reader's name does."""
    pure = bam.speed_note("BIOINTELLIGENCE pure-Python BAM reader")
    fast = bam.speed_note("pysam/htslib")
    assert "12,000 reads per second" in fast
    assert "pysam/htslib" in fast and "no Windows build" not in fast
    assert "no Windows build" in pure
