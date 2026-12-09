"""Reading BAM and FASTA without htslib, so variant calling runs on Windows.

Why this exists
---------------
pysam is a wrapper around htslib, a C library the project does not build for
Windows. That left the Genome Variants module permanently switched off on the
platform most of this application's users are on, with a message telling them
to go and find a Linux machine.

But BAM is not a secret. It is a published, stable binary format: BGZF blocks
holding a header and fixed-layout alignment records. Decompressing BGZF needs
zlib, which is in the Python standard library, and parsing the records needs
`struct`. Neither needs a C toolchain. So the format is implemented here
directly, against the SAM/BAM specification, and the module works everywhere
Python does.

Every byte layout below was taken from the specification, not from memory:

* BGZF: each block is a gzip member with ID1=31, ID2=139, CM=8, FLG=4, and an
  extra subfield SI1=66 SI2=67 ("BC") SLEN=2 carrying BSIZE, which is the
  total block size minus one. CDATA is BSIZE - XLEN - 19 bytes of raw
  deflate, followed by CRC32 and ISIZE.
* BAM header: magic `BAM\\1`, uint32 l_text, l_text bytes of text, uint32
  n_ref, then per reference uint32 l_name, the NUL-terminated name, uint32
  l_ref.
* Alignment record: uint32 block_size then a 32-byte fixed portion --
  int32 refID, int32 pos, uint8 l_read_name, uint8 mapq, uint16 bin,
  uint16 n_cigar_op, uint16 flag, uint32 l_seq, int32 next_refID,
  int32 next_pos, int32 tlen -- then the read name, the CIGAR as uint32
  values encoding op_len<<4|op over "MIDNSHP=X", the sequence 4-bit packed
  high nibble first over "=ACMGRSVTWYHKDBN", and l_seq quality bytes with no
  +33 offset (0xFF means absent).

What this is not
----------------
It is not htslib. It reads; it does not write BAM, and it has no BAI index
support, so a region query is a filtered scan rather than a seek. Where
pysam is installed it is still used to read the records, because a C
implementation tested by thousands of people is the better choice when it is
there.

On speed, the measurement was a surprise worth recording: on a 200,000-read
benchmark the pure-Python reader finished within 5% of pysam (16.7s against
15.9s). Decoding records is not the bottleneck -- the pileup is, and that is
the same Python code whichever reader supplies the records. So the honest
limit is not "pure Python is slow", it is that this caller does about 12,000
reads a second in either configuration: fine for a region or a panel,
impractical for a 30x genome no matter which reader is installed.
"""
from __future__ import annotations

import json
import os
import struct
import zlib

BGZF_MAGIC = b"\x1f\x8b"
BAM_MAGIC = b"BAM\x01"

#: The 28-byte empty block htslib writes at the end of every BGZF file.
BGZF_EOF = bytes.fromhex(
    "1f8b08040000000000ff0600424302001b0003000000000000000000")

#: 4-bit sequence codes, in specification order for values 0-15.
SEQ_CODES = "=ACMGRSVTWYHKDBN"
#: Expanded to a 256-entry table so one packed byte becomes two bases in one
#: lookup instead of two shifts and two index operations per base.
_NIBBLE_PAIRS = [SEQ_CODES[b >> 4] + SEQ_CODES[b & 0x0F] for b in range(256)]

#: CIGAR operation codes are the index into this string.
CIGAR_OPS = "MIDNSHP=X"
#: Operations that advance along the reference.
CONSUMES_REFERENCE = frozenset("MDN=X")
#: Operations that advance along the read.
CONSUMES_QUERY = frozenset("MIS=X")

# SAM flag bits used here.
FLAG_UNMAPPED = 0x4
FLAG_REVERSE = 0x10
FLAG_SECONDARY = 0x100
FLAG_QCFAIL = 0x200
FLAG_DUPLICATE = 0x400
FLAG_SUPPLEMENTARY = 0x800

_FIXED = struct.Struct("<iiBBHHHiiii")   # 32 bytes after block_size


class BamFormatError(RuntimeError):
    """A file is not the format it claims to be, or is truncated."""


# --------------------------------------------------------------------------
# BGZF
# --------------------------------------------------------------------------

class BgzfReader:
    """Sequential reader over a BGZF file.

    Blocks are decompressed one at a time and the decompressed bytes are
    served through `read`. Only one block is held, so memory does not grow
    with file size.
    """

    def __init__(self, path: str):
        self.path = path
        self._handle = open(path, "rb")
        self._buffer = b""
        self._offset = 0
        self._eof = False
        self.blocks_read = 0
        head = self._handle.read(2)
        self._handle.seek(0)
        if head != BGZF_MAGIC:
            self._handle.close()
            raise BamFormatError(
                f"{os.path.basename(path)} does not start with the gzip magic "
                f"number, so it is not a BGZF file. A BAM file is always "
                f"BGZF-compressed; an uncompressed SAM file will not work here.")

    # -- block handling ----------------------------------------------------

    def _read_block(self) -> bytes:
        header = self._handle.read(12)
        if not header:
            self._eof = True
            return b""
        if len(header) < 12:
            raise BamFormatError(
                f"{os.path.basename(self.path)} ends in the middle of a BGZF "
                f"block header. The file is truncated.")
        id1, id2, method, flags, _mtime, _xfl, _os, xlen = struct.unpack(
            "<BBBBIBBH", header)
        if (id1, id2, method) != (31, 139, 8):
            raise BamFormatError(
                f"{os.path.basename(self.path)} has a block that is not gzip "
                f"(ID1={id1}, ID2={id2}, CM={method}).")
        if not flags & 0x04:
            raise BamFormatError(
                f"{os.path.basename(self.path)} is gzip but not BGZF: its "
                f"header carries no extra field. Plain gzip has no block "
                f"index and cannot be read as BAM. If this is a .sam.gz, "
                f"convert it with samtools.")
        extra = self._handle.read(xlen)
        if len(extra) < xlen:
            raise BamFormatError(f"{os.path.basename(self.path)} is truncated "
                                 f"inside a block header.")
        bsize = None
        at = 0
        while at + 4 <= xlen:
            si1, si2, slen = struct.unpack_from("<BBH", extra, at)
            if si1 == 66 and si2 == 67 and slen == 2:
                bsize = struct.unpack_from("<H", extra, at + 4)[0]
                break
            at += 4 + slen
        if bsize is None:
            raise BamFormatError(
                f"{os.path.basename(self.path)} has no BGZF 'BC' subfield in "
                f"a block header, so it is gzip but not BGZF.")
        # BSIZE is the whole block minus one; CDATA is BSIZE - XLEN - 19.
        payload_length = bsize - xlen - 19
        if payload_length < 0:
            raise BamFormatError(
                f"{os.path.basename(self.path)} declares a block smaller than "
                f"its own header (BSIZE={bsize}, XLEN={xlen}).")
        payload = self._handle.read(payload_length)
        trailer = self._handle.read(8)
        if len(payload) < payload_length or len(trailer) < 8:
            raise BamFormatError(f"{os.path.basename(self.path)} is truncated "
                                 f"inside a BGZF block.")
        expected_crc, expected_size = struct.unpack("<II", trailer)
        data = zlib.decompress(payload, -15) if payload_length else b""
        if len(data) != expected_size:
            raise BamFormatError(
                f"A BGZF block in {os.path.basename(self.path)} unpacked to "
                f"{len(data)} bytes but declares {expected_size}. The file is "
                f"damaged.")
        if zlib.crc32(data) != expected_crc:
            raise BamFormatError(
                f"A BGZF block in {os.path.basename(self.path)} failed its "
                f"CRC check. The file is damaged or was truncated and "
                f"repaired badly.")
        self.blocks_read += 1
        return data

    def read(self, count: int) -> bytes:
        """Exactly `count` bytes, or fewer only at end of file."""
        parts = []
        need = count
        while need > 0:
            available = len(self._buffer) - self._offset
            if available == 0:
                block = self._read_block()
                if not block:
                    break
                self._buffer, self._offset = block, 0
                available = len(block)
            take = min(need, available)
            parts.append(self._buffer[self._offset:self._offset + take])
            self._offset += take
            need -= take
        return b"".join(parts)

    def read_exactly(self, count: int, what: str) -> bytes:
        data = self.read(count)
        if len(data) != count:
            raise BamFormatError(
                f"{os.path.basename(self.path)} ended while reading {what}: "
                f"wanted {count} bytes, got {len(data)}. The file is truncated.")
        return data

    def close(self):
        try:
            self._handle.close()
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def has_bgzf_eof(path: str) -> bool:
    """Whether the file carries the end-of-file marker block.

    A BAM without it was truncated, usually by a copy that was interrupted.
    Reported rather than enforced: the data before the cut is still readable
    and the caller says what it found.
    """
    try:
        size = os.path.getsize(path)
        if size < len(BGZF_EOF):
            return False
        with open(path, "rb") as handle:
            handle.seek(size - len(BGZF_EOF))
            return handle.read(len(BGZF_EOF)) == BGZF_EOF
    except OSError:
        return False


# --------------------------------------------------------------------------
# BAM
# --------------------------------------------------------------------------

class BamRecord:
    """One alignment. Fields past the fixed portion are decoded on demand.

    A pileup touches the sequence and qualities of every record but the tags
    of none, and name only on error, so decoding everything up front would
    be most of the cost of a run for nothing.
    """

    __slots__ = ("ref_id", "pos", "mapq", "flag", "_raw", "_name_length",
                 "_n_cigar", "_l_seq", "next_ref_id", "next_pos", "tlen",
                 "_cigar", "_seq", "_qual")

    def __init__(self, raw: bytes):
        (self.ref_id, self.pos, self._name_length, self.mapq, _bin,
         self._n_cigar, self.flag, self._l_seq, self.next_ref_id,
         self.next_pos, self.tlen) = _FIXED.unpack_from(raw, 0)
        self._raw = raw
        self._cigar = None
        self._seq = None
        self._qual = None

    # -- flags -------------------------------------------------------------

    @property
    def is_unmapped(self):
        return bool(self.flag & FLAG_UNMAPPED)

    @property
    def is_reverse(self):
        return bool(self.flag & FLAG_REVERSE)

    @property
    def is_secondary(self):
        return bool(self.flag & FLAG_SECONDARY)

    @property
    def is_supplementary(self):
        return bool(self.flag & FLAG_SUPPLEMENTARY)

    @property
    def is_qcfail(self):
        return bool(self.flag & FLAG_QCFAIL)

    @property
    def is_duplicate(self):
        return bool(self.flag & FLAG_DUPLICATE)

    @property
    def query_name(self) -> str:
        end = _FIXED.size + self._name_length - 1      # drop the NUL
        return self._raw[_FIXED.size:end].decode("ascii", "replace")

    # -- decoded payload ---------------------------------------------------

    @property
    def cigar(self) -> list[tuple[str, int]]:
        if self._cigar is None:
            start = _FIXED.size + self._name_length
            values = struct.unpack_from(f"<{self._n_cigar}I", self._raw, start)
            self._cigar = [(CIGAR_OPS[v & 0x0F], v >> 4) for v in values]
        return self._cigar

    @property
    def query_sequence(self) -> str:
        if self._seq is None:
            start = _FIXED.size + self._name_length + 4 * self._n_cigar
            packed = self._raw[start:start + (self._l_seq + 1) // 2]
            # Two bases per byte; the last nibble of an odd-length read is
            # undefined, so the string is cut back to l_seq.
            self._seq = "".join(
                _NIBBLE_PAIRS[b] for b in packed)[:self._l_seq]
        return self._seq

    @property
    def query_qualities(self) -> bytes | None:
        """Phred scores as raw bytes, or None when the file stores 0xFF."""
        if self._qual is None:
            start = (_FIXED.size + self._name_length + 4 * self._n_cigar
                     + (self._l_seq + 1) // 2)
            raw = self._raw[start:start + self._l_seq]
            self._qual = b"" if (raw[:1] == b"\xff") else raw
        return self._qual or None

    @property
    def reference_length(self) -> int:
        """How far the alignment spans on the reference."""
        return sum(length for op, length in self.cigar
                   if op in CONSUMES_REFERENCE)

    @property
    def reference_end(self) -> int:
        return self.pos + self.reference_length

    def aligned_pairs(self):
        """(reference position, query position) for each aligned base.

        Only positions where both advance are produced, so an insertion or a
        soft clip yields nothing and a deletion yields nothing -- the caller
        handles those from the CIGAR itself.
        """
        ref = self.pos
        query = 0
        for op, length in self.cigar:
            if op in ("M", "=", "X"):
                for i in range(length):
                    yield ref + i, query + i
                ref += length
                query += length
            elif op in ("I", "S"):
                query += length
            elif op in ("D", "N"):
                ref += length
            # H and P consume neither.


class BamFile:
    """A BAM file read with Python only."""

    def __init__(self, path: str):
        self.path = path
        if not os.path.isfile(path):
            raise FileNotFoundError(f"BAM file not found: {path}")
        self.truncated = not has_bgzf_eof(path)
        self._reader = BgzfReader(path)
        self.header_text = ""
        self.references: list[str] = []
        self.lengths: list[int] = []
        self._read_header()

    def _read_header(self):
        magic = self._reader.read_exactly(4, "the BAM magic number")
        if magic != BAM_MAGIC:
            raise BamFormatError(
                f"{os.path.basename(self.path)} decompressed, but does not "
                f"begin with 'BAM\\1'. It is a BGZF file of something else "
                f"— a bgzipped VCF or FASTA, perhaps.")
        l_text = struct.unpack("<I", self._reader.read_exactly(4, "l_text"))[0]
        self.header_text = self._reader.read_exactly(
            l_text, "the header text").decode("utf-8", "replace").rstrip("\0")
        n_ref = struct.unpack("<I", self._reader.read_exactly(4, "n_ref"))[0]
        for i in range(n_ref):
            l_name = struct.unpack(
                "<I", self._reader.read_exactly(4, f"reference {i} name length"))[0]
            name = self._reader.read_exactly(l_name, f"reference {i} name")
            self.references.append(
                name[:-1].decode("utf-8", "replace"))   # strip the NUL
            self.lengths.append(struct.unpack(
                "<I", self._reader.read_exactly(4, f"reference {i} length"))[0])

    def get_reference_length(self, name: str) -> int:
        try:
            return self.lengths[self.references.index(name)]
        except ValueError:
            raise KeyError(f"{name} is not a reference in this BAM. "
                           f"It has: {', '.join(self.references[:10])}")

    @property
    def sort_order(self) -> str:
        """What the @HD SO tag claims, or '' if the header does not say."""
        for line in self.header_text.splitlines():
            if line.startswith("@HD"):
                for field in line.split("\t"):
                    if field.startswith("SO:"):
                        return field[3:].strip()
        return ""

    def __iter__(self):
        while True:
            size_bytes = self._reader.read(4)
            if len(size_bytes) < 4:
                if size_bytes:
                    raise BamFormatError(
                        f"{os.path.basename(self.path)} ends part-way through "
                        f"a record length. The file is truncated.")
                return
            block_size = struct.unpack("<I", size_bytes)[0]
            if block_size < _FIXED.size:
                raise BamFormatError(
                    f"{os.path.basename(self.path)} declares a {block_size}-byte "
                    f"alignment record, which is shorter than the "
                    f"{_FIXED.size}-byte fixed portion every record has.")
            yield BamRecord(self._reader.read_exactly(block_size,
                                                      "an alignment record"))

    def close(self):
        self._reader.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


# --------------------------------------------------------------------------
# FASTA
# --------------------------------------------------------------------------

class FastaFile:
    """Random access to a plain (not bgzipped) FASTA.

    The index is built by scanning the file once and is cached beside it, so
    the cost is paid on first use. A samtools `.fai` is not required and not
    read: building the index costs one pass and removes a dependency on a
    file the user may not have.
    """

    def __init__(self, path: str, use_cache: bool = True):
        self.path = os.path.abspath(path)
        if not os.path.isfile(self.path):
            raise FileNotFoundError(f"Reference FASTA not found: {path}")
        self._handle = open(self.path, "rb")
        self.index = self._load_index(use_cache)
        self.references = list(self.index)
        self._cache_name = None
        self._cache_seq = ""

    # -- index -------------------------------------------------------------

    def _cache_path(self) -> str:
        return self.path + ".biointel-index.json"

    def _load_index(self, use_cache):
        cache = self._cache_path()
        if use_cache and os.path.isfile(cache):
            try:
                with open(cache, encoding="utf-8") as handle:
                    saved = json.load(handle)
                stat = os.stat(self.path)
                if (saved.get("size") == stat.st_size
                        and saved.get("mtime") == int(stat.st_mtime)):
                    return {k: tuple(v) for k, v in saved["index"].items()}
            except (OSError, ValueError, KeyError, TypeError):
                pass                      # a bad cache is rebuilt, not fatal
        index = self._scan()
        if use_cache:
            try:
                stat = os.stat(self.path)
                with open(cache, "w", encoding="utf-8") as handle:
                    json.dump({"size": stat.st_size,
                               "mtime": int(stat.st_mtime),
                               "index": {k: list(v) for k, v in index.items()}},
                              handle)
            except OSError:
                pass                      # read-only folder: just rescan next time
        return index

    def _scan(self) -> dict:
        """One pass, recording where each sequence starts and its line shape.

        Line length has to be uniform within a sequence for arithmetic to
        find a position without reading everything before it. Real FASTA
        files are written that way; one that is not is detected here and the
        sequence is marked for the slow path rather than silently returning
        the wrong bases.
        """
        index: dict[str, tuple] = {}
        name = None
        start = 0
        length = 0
        line_bases = 0
        line_width = 0
        ragged = False
        self._handle.seek(0)
        offset = 0
        for raw in self._handle:
            width = len(raw)
            stripped = raw.rstrip(b"\r\n")
            if raw.startswith(b">"):
                if name is not None:
                    index[name] = (start, length, line_bases, line_width,
                                   ragged)
                name = stripped[1:].split()[0].decode("utf-8", "replace") \
                    if len(stripped) > 1 else ""
                start = offset + width
                length = 0
                line_bases = 0
                line_width = 0
                ragged = False
            elif name is not None and stripped:
                if line_bases == 0:
                    line_bases, line_width = len(stripped), width
                elif len(stripped) != line_bases:
                    # The last line of a sequence is allowed to be short.
                    if offset + width < os.path.getsize(self.path):
                        peek = self._handle.tell()
                        nxt = self._handle.readline()
                        self._handle.seek(peek)
                        if nxt and not nxt.startswith(b">"):
                            ragged = True
                length += len(stripped)
            offset += width
        if name is not None:
            index[name] = (start, length, line_bases, line_width, ragged)
        if not index:
            raise BamFormatError(
                f"{os.path.basename(self.path)} holds no FASTA records: no "
                f"line begins with '>'.")
        return index

    def get_reference_length(self, name: str) -> int:
        try:
            return self.index[name][1]
        except KeyError:
            raise KeyError(f"{name} is not in {os.path.basename(self.path)}. "
                           f"It holds: {', '.join(list(self.index)[:10])}")

    # -- reading -----------------------------------------------------------

    def _whole(self, name: str) -> str:
        """A whole sequence, kept for repeated access to the same contig."""
        if self._cache_name == name:
            return self._cache_seq
        start, length, _lb, _lw, _ragged = self.index[name]
        self._handle.seek(start)
        parts = []
        collected = 0
        while collected < length:
            line = self._handle.readline()
            if not line or line.startswith(b">"):
                break
            stripped = line.rstrip(b"\r\n")
            parts.append(stripped)
            collected += len(stripped)
        self._cache_name = name
        self._cache_seq = b"".join(parts).decode("ascii", "replace")
        return self._cache_seq

    def fetch(self, name: str, start: int = 0, end: int | None = None) -> str:
        """Bases in [start, end), 0-based and half-open, as pysam does it."""
        if name not in self.index:
            raise KeyError(
                f"{name} is not in {os.path.basename(self.path)}. It holds: "
                f"{', '.join(list(self.index)[:10])}")
        offset, length, line_bases, line_width, ragged = self.index[name]
        if end is None:
            end = length
        start = max(0, int(start))
        end = min(int(end), length)
        if end <= start:
            return ""
        if ragged or not line_bases:
            return self._whole(name)[start:end]
        # Walk straight to the byte: whole lines before the start, plus the
        # offset into the line it falls in.
        first_line, into_line = divmod(start, line_bases)
        begin = offset + first_line * line_width + into_line
        wanted = end - start
        # Enough bytes to cover the bases plus the line endings between them.
        span = wanted + (wanted // line_bases + 2) * (line_width - line_bases)
        self._handle.seek(begin)
        raw = self._handle.read(span)
        text = raw.replace(b"\r", b"").replace(b"\n", b"")
        return text[:wanted].decode("ascii", "replace")

    def close(self):
        try:
            self._handle.close()
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


# --------------------------------------------------------------------------
# which implementation to use
# --------------------------------------------------------------------------

def pysam_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("pysam") is not None


def backend_name() -> str:
    """Which reader will be used, for reporting in results and provenance."""
    return "pysam/htslib" if pysam_available() else "BIOINTELLIGENCE pure-Python BAM reader"


#: Measured on this project's own benchmark: 200,000 150bp reads over a
#: 200 kb contig, called end to end. pysam 15.9s, pure Python 16.7s. The
#: two are close because the pileup is the same Python code in both cases
#: and it, not the record decoding, is the bottleneck.
THROUGHPUT_READS_PER_SECOND = 12_000


def speed_note(backend: str = "") -> str:
    """What to expect, in numbers that were measured rather than guessed."""
    backend = backend or backend_name()
    reader = ("pysam/htslib" if backend.startswith("pysam")
              else "BIOINTELLIGENCE's own pure-Python BAM reader, because "
                   "pysam has no Windows build")
    return (
        f"Reading through {reader}. Throughput is about "
        f"{THROUGHPUT_READS_PER_SECOND:,} reads per second either way: the "
        f"pileup is the same Python code for both readers and it, not the "
        f"record decoding, is what takes the time \u2014 on a 200,000-read "
        f"benchmark the two finish within 5% of each other. So a region, an "
        f"amplicon panel or a small exome is comfortable, and a 30x whole "
        f"genome is not practical here with either reader.")
