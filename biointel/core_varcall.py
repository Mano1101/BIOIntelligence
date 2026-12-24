"""A transparent single-sample SNV and simple-indel pileup caller.

This used to require pysam, which meant it did not run on Windows at all.
The pileup is now computed here, over records from `core_bamread`, so the
module works wherever Python does. Where pysam is installed it is used to
*read* the records -- htslib is faster at that -- but the pileup and the
calling are the same code either way, so both backends produce the same
VCF. A test asserts that byte for byte.

What the caller does, plainly: one streaming pass over a coordinate-sorted
BAM, accumulating per-position base counts from reads that pass the quality
filters, and emitting a site when a single alternate allele clears the depth,
count and fraction thresholds. It is a threshold caller, not a probabilistic
one: there is no genotype likelihood, no base-quality recalibration, no local
realignment around indels and no population prior. It is useful for a clean,
well-covered target region and it is not a replacement for GATK or bcftools.
"""
from __future__ import annotations

import time
from pathlib import Path

from . import core_bamread as bamread

#: Positions are flushed once no future read can reach them. A coordinate-
#: sorted BAM guarantees that, so only this much of a contig is ever held.
FLUSH_MARGIN = 2000

LIMITATIONS = [
    "A threshold caller, not a probabilistic one: no genotype likelihoods, "
    "no base quality score recalibration, no local realignment around "
    "indels, no population priors. Calls near indels and in repeats are the "
    "least reliable.",
    "Only one alternate allele per site is reported, and a site where two "
    "alternates both clear the thresholds is skipped rather than guessed at.",
    "Indels are called from the CIGAR as aligned, so an indel the aligner "
    "placed differently in different reads will be split across positions "
    "and may be missed.",
    "The genotype is a heuristic from the allele fraction, not a call with "
    "a confidence attached.",
]


class _PysamRecord:
    """pysam's record presented with the field names core_bamread uses.

    Both backends then feed the identical pileup, which is what makes the
    two produce the same VCF rather than two similar ones.
    """

    __slots__ = ("_r",)

    def __init__(self, record):
        self._r = record

    @property
    def ref_id(self):
        return self._r.reference_id

    @property
    def pos(self):
        return self._r.reference_start

    @property
    def mapq(self):
        return self._r.mapping_quality

    @property
    def flag(self):
        return self._r.flag

    @property
    def is_unmapped(self):
        return self._r.is_unmapped

    @property
    def is_secondary(self):
        return self._r.is_secondary

    @property
    def is_supplementary(self):
        return self._r.is_supplementary

    @property
    def is_qcfail(self):
        return self._r.is_qcfail

    @property
    def is_duplicate(self):
        return self._r.is_duplicate

    @property
    def query_sequence(self):
        return self._r.query_sequence

    @property
    def query_qualities(self):
        quals = self._r.query_qualities
        return bytes(quals) if quals is not None else None

    @property
    def cigar(self):
        return [(bamread.CIGAR_OPS[op], length)
                for op, length in (self._r.cigartuples or ())]


def open_alignments(path: str, prefer_pysam: bool = True):
    """(references, lengths, record iterator, backend name, header text)."""
    if prefer_pysam and bamread.pysam_available():
        import pysam

        handle = pysam.AlignmentFile(path, "rb", check_sq=False)

        def records():
            try:
                for record in handle:
                    yield _PysamRecord(record)
            finally:
                handle.close()

        return (list(handle.references), list(handle.lengths), records(),
                "pysam/htslib", str(handle.header))

    handle = bamread.BamFile(path)

    def records():
        try:
            yield from handle
        finally:
            handle.close()

    return (list(handle.references), list(handle.lengths), records(),
            "BIOINTELLIGENCE pure-Python BAM reader", handle.header_text)


def _sort_order(header_text: str) -> str:
    for line in (header_text or "").splitlines():
        if line.startswith("@HD"):
            for field in line.split("\t"):
                if field.startswith("SO:"):
                    return field[3:].strip()
    return ""


def call_variants_from_bam(bam_path: str, reference_fasta: str,
                           output_vcf: str, min_depth: int = 10,
                           min_alt_count: int = 3,
                           min_allele_fraction: float = 0.2,
                           min_base_quality: int = 20,
                           min_mapping_quality: int = 20,
                           sample_name: str = "sample",
                           prefer_pysam: bool = True,
                           progress=None) -> dict:
    bam_path, reference_fasta, output_vcf = (
        str(Path(p).resolve()) for p in (bam_path, reference_fasta, output_vcf))
    if not Path(bam_path).is_file():
        raise FileNotFoundError(f"BAM file not found: {bam_path}")
    if not Path(reference_fasta).is_file():
        raise FileNotFoundError(f"Reference FASTA not found: {reference_fasta}")
    if min_depth < 1 or min_alt_count < 1:
        raise ValueError("Depth and alternate count thresholds must be positive.")
    if not 0 < min_allele_fraction <= 1:
        raise ValueError("Minimum allele fraction must be in (0,1].")
    if not 0 <= min_base_quality <= 93 or not 0 <= min_mapping_quality <= 255:
        raise ValueError("Quality thresholds are outside valid ranges.")
    sample_name = "".join(c if c.isalnum() or c in "._-" else "_"
                          for c in sample_name) or "sample"

    started = time.time()
    references, lengths, records, backend, header_text = open_alignments(
        bam_path, prefer_pysam)
    order = _sort_order(header_text)
    truncated = not bamread.has_bgzf_eof(bam_path)

    reference = bamread.FastaFile(reference_fasta)
    try:
        missing = sorted(set(references) - set(reference.references))
        if missing:
            raise ValueError(
                f"The reference FASTA has no sequence for BAM contig(s): "
                f"{', '.join(missing[:10])}. The BAM must have been aligned "
                f"against a different reference, or the names differ "
                f"(chr1 against 1, for instance).")
        for name in references:
            in_bam = lengths[references.index(name)]
            in_fasta = reference.get_reference_length(name)
            if in_bam and in_fasta and in_bam != in_fasta:
                raise ValueError(
                    f"Contig {name} is {in_bam:,} bases in the BAM header and "
                    f"{in_fasta:,} in the FASTA. These are different "
                    f"references; calling against the wrong one produces "
                    f"variants that are not real.")

        variants = []
        reads_used = 0
        reads_skipped = 0
        sites_scanned = 0
        low_depth_sites = 0
        multi_allelic_sites = 0

        # position -> {"bases": {A,C,G,T counts}, "indels": {event: count}}
        columns: dict[int, dict] = {}
        current_ref = -1

        def flush(up_to, ref_index):
            nonlocal sites_scanned, low_depth_sites, multi_allelic_sites
            if ref_index < 0 or ref_index >= len(references):
                columns.clear()
                return
            contig = references[ref_index]
            ready = [p for p in columns if up_to is None or p < up_to]
            for position in sorted(ready):
                column = columns.pop(position)
                sites_scanned += 1
                call = _call_site(reference, contig, position, column,
                                  min_depth, min_alt_count,
                                  min_allele_fraction)
                if call == "low_depth":
                    low_depth_sites += 1
                elif call == "multi_allelic":
                    multi_allelic_sites += 1
                elif call:
                    variants.append(call)

        for record in records:
            if (record.is_unmapped or record.is_secondary
                    or record.is_supplementary or record.is_qcfail
                    or record.is_duplicate
                    or record.mapq < min_mapping_quality
                    or record.ref_id < 0):
                reads_skipped += 1
                continue
            sequence = record.query_sequence
            qualities = record.query_qualities
            if not sequence or qualities is None:
                reads_skipped += 1
                continue
            if record.ref_id != current_ref:
                flush(None, current_ref)
                current_ref = record.ref_id
            elif record.pos - FLUSH_MARGIN > 0:
                flush(record.pos - FLUSH_MARGIN, current_ref)
            reads_used += 1
            if progress and reads_used % 200000 == 0:
                progress(reads_used)
            _add_read(columns, record, sequence, qualities, min_base_quality)
        flush(None, current_ref)

        variants.sort(key=lambda v: (references.index(v["contig"]),
                                     v["position_1based"]))
        _write_vcf(output_vcf, variants, references, lengths, sample_name,
                   reference_fasta, backend)
    finally:
        reference.close()

    warnings = []
    if order != "coordinate":
        warnings.append(
            f"The BAM header says its sort order is "
            f"{order or 'unspecified'}, not 'coordinate'. This caller streams "
            f"in file order and holds only a window of positions, so an "
            f"unsorted BAM will produce incomplete depth. Sort it with "
            f"samtools sort first.")
    if truncated:
        warnings.append(
            "The BAM has no BGZF end-of-file marker, so it was truncated. "
            "Everything before the cut was read; anything after it is gone.")
    if not reads_used:
        warnings.append(
            "No read passed the filters, so no position had any depth. "
            "Check the mapping-quality threshold and that the BAM is aligned, "
            "not just converted from FASTQ.")

    return {
        "output_vcf": output_vcf, "variants": variants,
        "variants_called": len(variants),
        "sites_scanned": sites_scanned,
        "low_depth_sites_skipped": low_depth_sites,
        "multi_allelic_sites_skipped": multi_allelic_sites,
        "reads_used": reads_used, "reads_skipped": reads_skipped,
        "contigs": references, "backend": backend,
        "seconds": round(time.time() - started, 1),
        "warnings": warnings,
        "filters": {"minimum_depth": min_depth,
                    "minimum_alternate_count": min_alt_count,
                    "minimum_allele_fraction": min_allele_fraction,
                    "minimum_base_quality": min_base_quality,
                    "minimum_mapping_quality": min_mapping_quality},
        "method": (
            f"Single pass over the BAM, read with {backend}. Per position, "
            f"base counts from reads passing MAPQ >= {min_mapping_quality} "
            f"and per-base Phred >= {min_base_quality}, excluding secondary, "
            f"supplementary, duplicate, QC-fail and unmapped reads. A site is "
            f"called when exactly one alternate allele has depth >= "
            f"{min_depth}, alternate count >= {min_alt_count} and allele "
            f"fraction >= {min_allele_fraction}."),
        # A string, because the panel renders it straight into a label;
        # the list is kept alongside for anything that wants the items.
        "limitations": " ".join(_limitation_notes(backend)),
        "limitation_notes": _limitation_notes(backend),
    }


def _limitation_notes(backend: str) -> list[str]:
    notes = list(LIMITATIONS)
    if not backend.startswith("pysam"):
        notes.append(bamread.speed_note(backend))
    return notes


def _add_read(columns, record, sequence, qualities, min_base_quality):
    """Walk one read's CIGAR, adding its bases and indels to the columns."""
    ref = record.pos
    query = 0
    cigar = record.cigar
    for index, (op, length) in enumerate(cigar):
        if op in ("M", "=", "X"):
            for i in range(length):
                quality = qualities[query + i]
                if quality < min_base_quality:
                    continue
                base = sequence[query + i]
                column = columns.get(ref + i)
                if column is None:
                    column = columns[ref + i] = {
                        "bases": {"A": 0, "C": 0, "G": 0, "T": 0},
                        "indels": {}}
                if base in column["bases"]:
                    column["bases"][base] += 1
            ref += length
            query += length
        elif op == "I":
            # An insertion is recorded against the base before it, which is
            # how VCF represents one: REF is the anchor, ALT the anchor plus
            # the inserted bases.
            anchor = ref - 1
            if anchor >= 0 and query + length <= len(sequence):
                inserted = sequence[query:query + length]
                if all(q >= min_base_quality
                       for q in qualities[query:query + length]):
                    column = columns.get(anchor)
                    if column is not None:
                        key = "+" + inserted.upper()
                        column["indels"][key] = column["indels"].get(key, 0) + 1
            query += length
        elif op == "D":
            anchor = ref - 1
            if anchor >= 0:
                column = columns.get(anchor)
                if column is not None:
                    key = f"-{length}"
                    column["indels"][key] = column["indels"].get(key, 0) + 1
            ref += length
        elif op == "N":
            ref += length
        elif op == "S":
            query += length
        # H and P consume neither the read nor the reference.


def _call_site(reference, contig, position, column, min_depth, min_alt_count,
               min_allele_fraction):
    """'low_depth', 'multi_allelic', a variant dict, or None."""
    base_counts = column["bases"]
    depth = sum(base_counts.values())
    if depth < min_depth:
        return "low_depth"
    ref_base = reference.fetch(contig, position, position + 1).upper()
    if ref_base not in "ACGT":
        return None

    candidates = [(count, base) for base, count in base_counts.items()
                  if base != ref_base and count]
    candidates += [(count, event) for event, count in column["indels"].items()]
    if not candidates:
        return None
    significant = [c for c in candidates if c[0] >= min_alt_count]
    if len(significant) > 1:
        return "multi_allelic"
    alt_count, event = max(candidates)
    fraction = alt_count / depth
    if alt_count < min_alt_count or fraction < min_allele_fraction:
        return None

    if event.startswith("+"):
        ref_allele, alt_allele = ref_base, ref_base + event[1:]
    elif event.startswith("-"):
        deleted = reference.fetch(contig, position + 1,
                                  position + 1 + int(event[1:])).upper()
        if len(deleted) != int(event[1:]):
            return None
        ref_allele, alt_allele = ref_base + deleted, ref_base
    else:
        ref_allele, alt_allele = ref_base, event

    reference_count = base_counts[ref_base]
    genotype = "1/1" if fraction >= 0.85 else "0/1"
    return {"contig": contig, "position_1based": position + 1,
            "reference": ref_allele, "alternate": alt_allele, "depth": depth,
            "alternate_count": alt_count, "reference_count": reference_count,
            "allele_fraction": fraction, "genotype": genotype}


def _write_vcf(path, variants, references, lengths, sample_name,
               reference_fasta, backend):
    with open(path, "w", encoding="utf-8", newline="\n") as out:
        out.write("##fileformat=VCFv4.3\n")
        out.write("##source=BIOINTELLIGENCE-pileup-caller\n")
        out.write(f"##readerBackend={backend}\n")
        out.write(f"##reference={reference_fasta}\n")
        out.write('##INFO=<ID=DP,Number=1,Type=Integer,Description='
                  '"Quality-filtered depth at anchor">\n')
        out.write('##INFO=<ID=AF,Number=A,Type=Float,Description='
                  '"Alternate allele fraction">\n')
        out.write('##FORMAT=<ID=GT,Number=1,Type=String,Description='
                  '"Heuristic diploid genotype from allele fraction">\n')
        out.write('##FORMAT=<ID=AD,Number=R,Type=Integer,Description='
                  '"Reference and selected alternate read depth">\n')
        out.write('##FORMAT=<ID=DP,Number=1,Type=Integer,Description='
                  '"Quality-filtered depth at anchor">\n')
        out.write('##FORMAT=<ID=AF,Number=A,Type=Float,Description='
                  '"Alternate allele fraction">\n')
        for name, length in zip(references, lengths):
            out.write(f"##contig=<ID={name},length={length}>\n")
        out.write("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\t"
                  + sample_name + "\n")
        for v in variants:
            info = f"DP={v['depth']};AF={v['allele_fraction']:.4f}"
            fmt = (f"{v['genotype']}:{v['reference_count']},"
                   f"{v['alternate_count']}:{v['depth']}:"
                   f"{v['allele_fraction']:.4f}")
            out.write(f"{v['contig']}\t{v['position_1based']}\t.\t"
                      f"{v['reference']}\t{v['alternate']}\t"
                      f".\tPASS\t{info}\tGT:AD:DP:AF\t{fmt}\n")
