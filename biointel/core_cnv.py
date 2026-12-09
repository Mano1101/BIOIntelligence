"""Exploratory fixed-window read-depth copy-number screening.

Reads the BAM through `core_varcall.open_alignments`, so this works on
Windows without pysam. The depth is gathered in one streaming pass rather
than by random access per window, which also removes the old requirement
that the BAM carry a .bai index: there is nothing to seek to when every
record is visited once anyway.
"""

from __future__ import annotations

from pathlib import Path
import math
import statistics

from . import core_bamread as bamread
from . import core_varcall as varcall


def screen_copy_number_from_bam(bam_path: str, window_size: int = 50_000,
                                min_mapping_quality: int = 20, min_mean_depth: float = 5.0,
                                log2_threshold: float = 0.35, min_segment_bins: int = 2,
                                prefer_pysam: bool = True) -> dict:
    """Find adjacent windows with elevated/depleted depth relative to the sample median.

    This is a screening heuristic. It does not estimate absolute copy number.
    """
    bam_path = str(Path(bam_path).resolve())
    if not Path(bam_path).is_file():
        raise FileNotFoundError(f"BAM file not found: {bam_path}")
    if window_size < 100 or min_mapping_quality < 0 or min_mapping_quality > 255:
        raise ValueError("Window size must be at least 100 and mapping quality must be in [0,255].")
    if min_mean_depth <= 0 or log2_threshold <= 0 or min_segment_bins < 1:
        raise ValueError("Depth, log2 threshold, and minimum segment bins must be positive.")

    def read_ok(read):
        return not (read.is_unmapped or read.is_secondary or read.is_supplementary
                    or read.is_qcfail or read.is_duplicate
                    or read.mapq < min_mapping_quality or read.ref_id < 0)

    references, lengths, records, backend, _header = varcall.open_alignments(
        bam_path, prefer_pysam)
    # Aligned bases per window, accumulated in one pass. A read is added to
    # every window its reference span touches, so a read crossing a window
    # boundary contributes to both in proportion rather than to whichever
    # one its start happens to fall in.
    tallies: dict[tuple[int, int], int] = {}
    reads_used = 0
    try:
        for record in records:
            if not read_ok(record):
                continue
            reads_used += 1
            position = record.pos
            for op, length in record.cigar:
                if op in bamread.CONSUMES_REFERENCE:
                    if op in ("M", "=", "X"):
                        span_start, span_end = position, position + length
                        first = span_start // window_size
                        last = (span_end - 1) // window_size
                        for index in range(first, last + 1):
                            low = max(span_start, index * window_size)
                            high = min(span_end, (index + 1) * window_size)
                            if high > low:
                                key = (record.ref_id, index)
                                tallies[key] = tallies.get(key, 0) + (high - low)
                    position += length
    except (OSError, ValueError, bamread.BamFormatError) as exc:
        raise ValueError(f"Could not read BAM depth: {exc}") from exc

    windows = []
    for ref_index, (contig, length) in enumerate(zip(references, lengths)):
        for start in range(0, length, window_size):
            end = min(start + window_size, length)
            if end - start < min(100, window_size // 2):
                continue
            bases = tallies.get((ref_index, start // window_size), 0)
            windows.append({"contig": contig, "start_0based": start,
                            "end_0based": end,
                            "mean_depth": round(bases / (end - start), 4)})
    valid = [row for row in windows if row["mean_depth"] >= min_mean_depth]
    if not valid:
        raise ValueError("No windows met minimum mean depth; check the BAM or lower the depth filter.")
    baseline = statistics.median(row["mean_depth"] for row in valid)
    if baseline <= 0:
        raise ValueError("The usable-window median depth is zero.")
    for row in windows:
        ratio = row["mean_depth"] / baseline
        row["depth_ratio"] = round(ratio, 4)
        row["log2_ratio"] = round(math.log2(ratio), 4) if ratio > 0 else None
        row["usable"] = row["mean_depth"] >= min_mean_depth

    candidates = []
    ordered = sorted(windows, key=lambda row: (row["contig"], row["start_0based"]))
    run = []
    def emit():
        if len(run) < min_segment_bins:
            return
        values = [row["log2_ratio"] for row in run if row["log2_ratio"] is not None]
        candidates.append({"contig": run[0]["contig"], "start_0based": run[0]["start_0based"],
                           "end_0based": run[-1]["end_0based"], "direction": "gain" if statistics.mean(values) > 0 else "loss",
                           "mean_log2_ratio": round(statistics.mean(values), 4), "bins": len(run),
                           "baseline_mean_depth": round(baseline, 4)})
    for row in ordered:
        hit = row["usable"] and row["log2_ratio"] is not None and abs(row["log2_ratio"]) >= log2_threshold
        direction = "gain" if hit and row["log2_ratio"] > 0 else "loss" if hit else None
        if direction and run and (run[-1]["contig"] == row["contig"] and run[-1]["end_0based"] == row["start_0based"]
                                  and ("gain" if run[-1]["log2_ratio"] > 0 else "loss") == direction):
            run.append(row)
        else:
            emit(); run = [row] if direction else []
    emit()
    return {"bam": bam_path, "window_size": window_size, "windows_scanned": len(windows),
            "usable_windows": len(valid), "baseline_median_depth": round(baseline, 4),
            "segments": candidates, "backend": backend, "reads_used": reads_used,
            "filters": {"minimum_mapping_quality": min_mapping_quality, "minimum_mean_depth": min_mean_depth,
                        "absolute_log2_ratio_threshold": log2_threshold, "minimum_segment_bins": min_segment_bins},
            "method": (f"Fixed-window mean read depth normalized to the sample-wide median, "
                       f"adjacent thresholded bins merged. One streaming pass over the BAM "
                       f"read with {backend}; no index required."),
            "limitations": "Exploratory screening only; no GC or mappability correction, sex/ploidy or tumor-purity model, allele-specific evidence, formal segmentation, absolute copy-number estimates, or orthogonal validation. Validate candidate regions with an established CNV workflow and appropriate controls."}
