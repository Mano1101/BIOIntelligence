"""VCF parsing, filtering and reference validation for BIOINTELLIGENCE.

This module parses VCF 4.x records without silently changing alleles. Multi-allelic
records are split into one row per ALT allele while preserving original record
coordinates and genotype allele indexes. It does not perform left-normalisation;
use bcftools norm or another validated normaliser before clinical-grade analysis.
"""
from __future__ import annotations

import gzip
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class VCFVariant:
    chrom: str
    pos: int
    identifier: str
    ref: str
    alt: str
    qual: float | None
    filter: str
    info: dict[str, Any]
    format_keys: list[str] = field(default_factory=list)
    samples: dict[str, dict[str, Any]] = field(default_factory=dict)
    alt_index: int = 1
    alt_count: int = 1
    source_line: str = ""
    annotation: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.chrom}:{self.pos}:{self.ref}:{self.alt}"

    @property
    def variant_type(self) -> str:
        if len(self.ref) == len(self.alt) == 1:
            return "SNV"
        if len(self.ref) == len(self.alt):
            return "MNV"
        if len(self.ref) < len(self.alt):
            return "Insertion"
        if len(self.ref) > len(self.alt):
            return "Deletion"
        return "Complex"


@dataclass
class VCFDocument:
    meta: list[str]
    columns: list[str]
    samples: list[str]
    variants: list[VCFVariant]
    source_path: str = ""


def _open_text(path: str):
    p = str(path)
    if p.lower().endswith(".gz"):
        return gzip.open(p, "rt", encoding="utf-8", errors="replace")
    return open(p, "r", encoding="utf-8", errors="replace")


def _parse_scalar(value: str):
    if value == ".":
        return None
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    try:
        if re.fullmatch(r"[+-]?\d+", value):
            return int(value)
        if re.fullmatch(r"[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?", value):
            return float(value)
    except ValueError:
        pass
    return value


def parse_info(text: str) -> dict[str, Any]:
    out = {}
    if not text or text == ".":
        return out
    for item in text.split(";"):
        if not item:
            continue
        if "=" not in item:
            out[item] = True
        else:
            key, value = item.split("=", 1)
            out[key] = [_parse_scalar(x) for x in value.split(",")]
            if len(out[key]) == 1:
                out[key] = out[key][0]
    return out


def _parse_sample(format_keys: list[str], value: str, alt_count: int) -> dict[str, Any]:
    parts = value.split(":")
    row = {}
    for i, key in enumerate(format_keys):
        raw = parts[i] if i < len(parts) else "."
        if key == "GT":
            sep = "|" if "|" in raw else "/"
            alleles = raw.split(sep)
            parsed = []
            for a in alleles:
                if a == ".":
                    parsed.append(None)
                else:
                    try:
                        parsed.append(int(a))
                    except ValueError:
                        parsed.append(None)
            row[key] = {"alleles": parsed, "phased": sep == "|",
                        "is_carrier": any(a == alt_count for a in parsed),
                        "is_hom_alt": bool(parsed) and all(a == alt_count for a in parsed)}
        elif key in {"AD", "ADF", "ADR", "PL", "GL", "GP"}:
            row[key] = [_parse_scalar(x) for x in raw.split(",")]
        else:
            row[key] = _parse_scalar(raw)
    return row


def parse_vcf(path: str) -> VCFDocument:
    """Read VCF v4.x plain or gzip files and split multiallelic ALT alleles."""
    meta, columns, variants = [], [], []
    with _open_text(path) as fh:
        for line_no, raw in enumerate(fh, 1):
            line = raw.rstrip("\r\n")
            if not line:
                continue
            if line.startswith("##"):
                meta.append(line)
                continue
            if line.startswith("#CHROM"):
                columns = line.lstrip("#").split("\t")
                continue
            if line.startswith("#"):
                continue
            if not columns:
                raise ValueError(f"VCF line {line_no}: missing #CHROM header.")
            fields = line.split("\t")
            if len(fields) < 8:
                raise ValueError(f"VCF line {line_no}: expected at least 8 tab-separated columns.")
            chrom, pos_s, ident, ref, alt_s, qual_s, filt, info_s = fields[:8]
            try:
                pos = int(pos_s)
            except ValueError as e:
                raise ValueError(f"VCF line {line_no}: POS must be a positive integer.") from e
            if pos < 1:
                raise ValueError(f"VCF line {line_no}: POS must be >= 1.")
            if not chrom or not ref or ref == "." or not alt_s or alt_s == ".":
                raise ValueError(f"VCF line {line_no}: CHROM, REF and ALT are required.")
            alts = alt_s.split(",")
            if any(a in {"", "."} for a in alts):
                raise ValueError(f"VCF line {line_no}: malformed ALT field.")
            try:
                qual = None if qual_s == "." else float(qual_s)
            except ValueError as e:
                raise ValueError(f"VCF line {line_no}: QUAL must be numeric or '.'.") from e
            info = parse_info(info_s)
            format_keys = fields[8].split(":") if len(fields) > 8 else []
            sample_names = columns[9:] if len(columns) > 9 else []
            sample_fields = fields[9:] if len(fields) > 9 else []
            for alt_index, alt in enumerate(alts, 1):
                allele_info = dict(info)
                for key in ("AF", "AC", "MLEAC", "RPA"):
                    value = allele_info.get(key)
                    if isinstance(value, list) and len(value) == len(alts):
                        allele_info[key] = value[alt_index - 1]
                samples = {
                    sample_names[i]: _parse_sample(format_keys, sample_fields[i], alt_index)
                    for i in range(min(len(sample_names), len(sample_fields)))
                }
                variants.append(VCFVariant(
                    chrom=chrom, pos=pos, identifier=ident, ref=ref, alt=alt,
                    qual=qual, filter=filt, info=allele_info, format_keys=format_keys,
                    samples=samples, alt_index=alt_index, alt_count=len(alts),
                    source_line=line))
    if not columns:
        raise ValueError("No #CHROM header found. This does not look like a valid VCF file.")
    if not variants:
        raise ValueError("The VCF contains no variant records.")
    samples = columns[9:] if len(columns) > 9 else []
    return VCFDocument(meta, columns, samples, variants, str(path))


def filter_variants(variants: list[VCFVariant], pass_only: bool = False,
                    min_quality: float | None = None, max_af: float | None = None,
                    consequence: str = "") -> list[VCFVariant]:
    """Filter records using FILTER, QUAL, AF and optional VEP consequence term."""
    out = []
    for v in variants:
        if pass_only and v.filter not in {"PASS", "."}:
            continue
        if min_quality is not None and (v.qual is None or v.qual < min_quality):
            continue
        if max_af is not None:
            af = v.info.get("AF", v.info.get("MAX_AF"))
            vals = af if isinstance(af, list) else [af]
            vals = [float(x) for x in vals if isinstance(x, (int, float))]
            # If AF is absent, do not silently treat it as rare.
            if not vals or max(vals) > max_af:
                continue
        if consequence:
            terms = v.annotation.get("consequences", [])
            if consequence not in terms:
                continue
        out.append(v)
    return out


def read_fasta_reference(path: str) -> dict[str, str]:
    """Load a FASTA reference into memory, retaining first header token as contig."""
    seqs, name, chunks = {}, None, []
    opener = gzip.open if str(path).lower().endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            if line.startswith(">"):
                if name is not None:
                    seqs[name] = "".join(chunks).upper()
                name = line[1:].split()[0]
                chunks = []
            elif name is None:
                raise ValueError("Reference FASTA must begin with a >header line.")
            else:
                chunks.append(line)
    if name is not None:
        seqs[name] = "".join(chunks).upper()
    if not seqs:
        raise ValueError("No sequences found in reference FASTA.")
    return seqs


def validate_reference(variants: list[VCFVariant], reference: dict[str, str]) -> list[dict]:
    """Compare VCF REF alleles to reference FASTA at 1-based VCF coordinates."""
    result = []
    aliases = {}
    for name in reference:
        aliases.setdefault(name.removeprefix("chr"), name)
    for v in variants:
        contig = v.chrom if v.chrom in reference else aliases.get(v.chrom.removeprefix("chr"))
        if contig is None:
            result.append({"key": v.key, "status": "CONTIG_NOT_FOUND",
                           "expected": None, "observed": v.ref})
            continue
        seq = reference[contig]
        observed = seq[v.pos - 1:v.pos - 1 + len(v.ref)]
        status = "MATCH" if observed.upper() == v.ref.upper() else "REF_MISMATCH"
        if len(observed) != len(v.ref):
            status = "OUT_OF_BOUNDS"
        result.append({"key": v.key, "status": status,
                       "expected": observed, "observed": v.ref, "contig": contig})
    return result


def attach_annotations(variants: list[VCFVariant], annotations: list[dict]) -> None:
    """Attach Ensembl VEP transcript results to variants by canonical input key."""
    lookup = {}
    for item in annotations:
        lookup[item.get("input", "")] = item
    for v in variants:
        chrom = v.chrom.removeprefix("chr")
        region_key = f"{chrom} {v.pos} {v.pos + len(v.ref) - 1} {v.ref}/{v.alt} 1"
        for key in (v.key, region_key, f"{v.chrom} {v.pos} {v.ref} {v.alt}"):
            if key in lookup:
                item = lookup[key]
                transcripts = item.get("transcripts", [])
                terms = sorted({term for t in transcripts for term in t.get("consequences", [])})
                impacts = [t.get("impact", "") for t in transcripts]
                rank = {"HIGH": 0, "MODERATE": 1, "LOW": 2, "MODIFIER": 3}
                impact = min(impacts, key=lambda x: rank.get(x, 9)) if impacts else ""
                v.annotation = {
                    "most_severe": item.get("most_severe", ""),
                    "consequences": terms, "impact": impact,
                    "transcripts": transcripts, "vep": item,
                }
                break


def annotate_domain_overlap(variants: list[VCFVariant], domains: dict) -> None:
    """Map VEP protein positions to InterPro intervals; do not infer functional effect."""
    entries = domains.get("entries", []) if domains else []
    for v in variants:
        aa_positions = set()
        for t in v.annotation.get("transcripts", []):
            raw = t.get("protein_position")
            if raw is None or raw == "":
                continue
            try:
                if isinstance(raw, int):
                    aa_positions.add(raw)
                else:
                    m = re.match(r"(\d+)", str(raw))
                    if m:
                        aa_positions.add(int(m.group(1)))
            except (TypeError, ValueError):
                continue
        hits = []
        for pos in sorted(aa_positions):
            for e in entries:
                if int(e["start"]) <= pos <= int(e["end"]):
                    hits.append({"position": pos, "domain": e["name"],
                                 "accession": e["accession"], "start": e["start"],
                                 "end": e["end"], "database": e["source"]})
        v.annotation["domain_overlaps"] = hits


def variants_to_rows(variants: list[VCFVariant]) -> list[list]:
    rows = []
    for v in variants:
        a = v.annotation
        tx = a.get("transcripts", [])
        canonical = next((t for t in tx if t.get("canonical")), tx[0] if tx else {})
        domains = sorted({d["domain"] for d in a.get("domain_overlaps", [])})
        rows.append([
            v.chrom, v.pos, v.identifier, v.ref, v.alt, v.variant_type,
            v.qual, v.filter, str(v.info.get("AF", "")),
            canonical.get("gene", ""), canonical.get("transcript", ""),
            ",".join(a.get("consequences", [])), a.get("impact", ""),
            canonical.get("hgvsc", ""), canonical.get("hgvsp", ""),
            canonical.get("amino_acids", ""), "; ".join(domains),
            ",".join(s for s, sample in v.samples.items()
                     if sample.get("GT", {}).get("is_carrier")),
        ])
    return rows


def write_annotated_vcf(document: VCFDocument, path: str) -> None:
    """Write original VCF records plus aggregate INFO annotations per original row."""
    meta = list(document.meta)
    meta.extend([
        '##INFO=<ID=BIOINTEL_CONSEQUENCE,Number=.,Type=String,Description="Ensembl VEP consequence terms">',
        '##INFO=<ID=BIOINTEL_IMPACT,Number=.,Type=String,Description="Ensembl VEP impact category by ALT allele">',
        '##INFO=<ID=BIOINTEL_GENE,Number=.,Type=String,Description="Gene symbols from Ensembl VEP">',
        '##INFO=<ID=BIOINTEL_HGVSP,Number=.,Type=String,Description="Protein HGVS from Ensembl VEP">',
    ])
    grouped = {}
    for v in document.variants:
        grouped.setdefault(v.source_line, []).append(v)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        for line in meta:
            fh.write(line + "\n")
        fh.write("#" + "\t".join(document.columns) + "\n")
        for original_line, group in grouped.items():
            original = original_line.split("\t")
            terms, impacts, genes, proteins = [], [], [], []
            for v in group:
                a = v.annotation
                terms.extend(a.get("consequences", []))
                impacts.append(a.get("impact", ""))
                genes.extend(t.get("gene", "") for t in a.get("transcripts", []) if t.get("gene"))
                proteins.extend(t.get("hgvsp", "") for t in a.get("transcripts", []) if t.get("hgvsp"))
            additions = []
            if terms:
                additions.append("BIOINTEL_CONSEQUENCE=" + ",".join(sorted(set(terms))))
            if any(impacts):
                additions.append("BIOINTEL_IMPACT=" + ",".join(x or "NA" for x in impacts))
            if genes:
                additions.append("BIOINTEL_GENE=" + ",".join(sorted(set(genes))))
            if proteins:
                additions.append("BIOINTEL_HGVSP=" + ",".join(sorted(set(proteins))))
            existing = original[7] if len(original) > 7 else "."
            original[7] = ";".join([x for x in [existing if existing != "." else "", *additions] if x]) or "."
            fh.write("\t".join(original) + "\n")


def validate_reference_fasta_path(variants: list[VCFVariant], fasta_path: str) -> list[dict]:
    """Validate REF alleles by streaming FASTA, avoiding loading a whole genome into RAM."""
    targets = {}
    for i, v in enumerate(variants):
        targets.setdefault(v.chrom.removeprefix("chr"), []).append(
            (v.pos - 1, v.pos - 1 + len(v.ref), i))
    for key in targets:
        targets[key].sort()
    expected = [None] * len(variants)
    opener = gzip.open if str(fasta_path).lower().endswith(".gz") else open
    current = None
    offset = 0
    contig_targets = []
    pointer = 0
    with opener(fasta_path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            if line.startswith(">"):
                current = line[1:].split()[0].removeprefix("chr")
                offset = 0
                contig_targets = targets.get(current, [])
                pointer = 0
                continue
            if current is None or not contig_targets:
                continue
            seq_line = line.upper()
            line_start, line_end = offset, offset + len(seq_line)
            while pointer < len(contig_targets) and contig_targets[pointer][1] <= line_start:
                pointer += 1
            j = pointer
            while j < len(contig_targets) and contig_targets[j][0] < line_end:
                start, end, idx = contig_targets[j]
                if end > line_start:
                    lo, hi = max(start, line_start) - line_start, min(end, line_end) - line_start
                    piece = seq_line[lo:hi]
                    expected[idx] = (expected[idx] or "") + piece
                j += 1
            offset = line_end
    out = []
    for i, v in enumerate(variants):
        exp = expected[i]
        if exp is None:
            status = "CONTIG_NOT_FOUND"
        elif len(exp) != len(v.ref):
            status = "OUT_OF_BOUNDS"
        elif exp.upper() == v.ref.upper():
            status = "MATCH"
        else:
            status = "REF_MISMATCH"
        out.append({"key": v.key, "status": status, "expected": exp,
                    "observed": v.ref})
    return out
