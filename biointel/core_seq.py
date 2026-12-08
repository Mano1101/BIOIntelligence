"""BIOINTELLIGENCE — sequence analysis engine.

Real algorithms only. Validated quantities (pI, instability index, GRAVY,
extinction coefficient, restriction sites, codon tables) come from Biopython
rather than hand-copied tables, so the numbers match standard tools.

No GUI code here: every function is independently testable.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

from Bio.Seq import Seq
from Bio.SeqUtils import gc_fraction, molecular_weight as bio_mw
from Bio.SeqUtils.ProtParam import ProteinAnalysis
from Bio.Data import CodonTable

DNA_LETTERS = set("ACGTN")
RNA_LETTERS = set("ACGUN")
AMBIG = set("RYSWKMBDHVN")
AA20 = "ACDEFGHIKLMNPQRSTVWY"

# Kyte & Doolittle hydropathy (used for the sliding-window plot)
KD = {"A": 1.8, "R": -4.5, "N": -3.5, "D": -3.5, "C": 2.5, "Q": -3.5, "E": -3.5,
      "G": -0.4, "H": -3.2, "I": 4.5, "L": 3.8, "K": -3.9, "M": 1.9, "F": 2.8,
      "P": -1.6, "S": -0.8, "T": -0.7, "W": -0.9, "Y": -1.3, "V": 4.2}

AA_NAMES = {
    "A": "Ala", "R": "Arg", "N": "Asn", "D": "Asp", "C": "Cys", "Q": "Gln",
    "E": "Glu", "G": "Gly", "H": "His", "I": "Ile", "L": "Leu", "K": "Lys",
    "M": "Met", "F": "Phe", "P": "Pro", "S": "Ser", "T": "Thr", "W": "Trp",
    "Y": "Tyr", "V": "Val",
}


# ------------------------------------------------------------------ records
@dataclass
class SeqRecord:
    name: str
    sequence: str
    kind: str = "unknown"          # dna | rna | protein | unknown
    description: str = ""


def parse_fasta(text: str) -> list[SeqRecord]:
    """Parse FASTA, multi-FASTA, or a bare sequence."""
    text = (text or "").strip()
    if not text:
        return []
    out: list[SeqRecord] = []
    if text.lstrip().startswith(">"):
        header, buf = None, []
        for line in text.splitlines():
            line = line.strip()
            if line.startswith(">"):
                if header is not None:
                    out.append(_mk(header, "".join(buf)))
                header, buf = line[1:].strip(), []
            elif line:
                buf.append(line)
        if header is not None:
            out.append(_mk(header, "".join(buf)))
    else:
        out.append(_mk("sequence", text))
    return [r for r in out if r.sequence]


def _mk(header: str, raw: str) -> SeqRecord:
    name = (header.split()[0] if header.split() else "sequence")
    desc = header[len(name):].strip()
    seq = clean(raw)
    return SeqRecord(name=name or "sequence", sequence=seq, kind=detect_kind(seq), description=desc)


def clean(seq: str) -> str:
    """Strip whitespace, digits, gaps and '*' — keep letters only."""
    return re.sub(r"[^A-Za-z]", "", seq or "").upper()


def detect_kind(seq: str) -> str:
    """Decide DNA / RNA / protein from composition."""
    s = clean(seq)
    if not s:
        return "unknown"
    letters = set(s)
    acgt = sum(s.count(c) for c in "ACGTU")
    frac = acgt / len(s)
    if frac >= 0.85 and letters <= (DNA_LETTERS | RNA_LETTERS | AMBIG):
        return "rna" if s.count("U") > s.count("T") else "dna"
    return "protein"


def validate(seq: str, kind: str) -> list[str]:
    """Return a list of problems; empty means the sequence is usable."""
    problems = []
    if not seq:
        return ["Sequence is empty."]
    if kind in ("dna", "rna"):
        allowed = (DNA_LETTERS if kind == "dna" else RNA_LETTERS) | AMBIG
        bad = sorted(set(seq) - allowed)
        if bad:
            problems.append(f"Characters that are not valid {kind.upper()}: " + ", ".join(bad))
    elif kind == "protein":
        bad = sorted(set(seq) - set(AA20 + "XBZUO"))
        if bad:
            problems.append("Characters that are not amino acids: " + ", ".join(bad))
    return problems


# ------------------------------------------------------------------ nucleotide
def nucleotide_stats(seq: str, kind: str = "dna") -> dict:
    s = clean(seq)
    n = len(s) or 1
    counts = {b: s.count(b) for b in ("ACGU" if kind == "rna" else "ACGT")}
    counts["Other"] = len(s) - sum(counts.values())
    g, c = s.count("G"), s.count("C")
    a = s.count("A")
    t = s.count("U") if kind == "rna" else s.count("T")
    skew_gc = (g - c) / (g + c) if (g + c) else 0.0
    skew_at = (a - t) / (a + t) if (a + t) else 0.0
    return {
        "length": len(s),
        "counts": counts,
        "percent": {k: 100.0 * v / n for k, v in counts.items()},
        "gc_percent": 100.0 * gc_fraction(s) if s else 0.0,
        "at_percent": 100.0 * (a + t) / n,
        "gc_skew": skew_gc,
        "at_skew": skew_at,
        "mw_kda": _safe_nt_mw(s, kind) / 1000.0,
        "ambiguous": sum(s.count(x) for x in AMBIG),
    }


def _safe_nt_mw(s: str, kind: str) -> float:
    try:
        return bio_mw(Seq(s), seq_type="RNA" if kind == "rna" else "DNA", double_stranded=False)
    except Exception:
        return 0.0


def gc_window(seq: str, window: int = 100, step: int = 1) -> tuple[list[int], list[float]]:
    """Sliding-window GC% — for spotting GC-rich islands."""
    s = clean(seq)
    window = max(10, min(window, len(s))) if s else 10
    xs, ys = [], []
    for i in range(0, max(1, len(s) - window + 1), max(1, step)):
        chunk = s[i:i + window]
        xs.append(i + window // 2 + 1)
        ys.append(100.0 * gc_fraction(chunk))
    return xs, ys


def reverse_complement(seq: str, kind: str = "dna") -> str:
    s = Seq(clean(seq))
    return str(s.reverse_complement_rna() if kind == "rna" else s.reverse_complement())


def transcribe(seq: str) -> str:
    return str(Seq(clean(seq)).transcribe())


def back_transcribe(seq: str) -> str:
    return str(Seq(clean(seq)).back_transcribe())


def translate_frames(seq: str, table: str = "Standard", kind: str = "dna") -> dict[str, str]:
    """All six reading frames, '*' marking stop codons."""
    s = clean(seq)
    if kind == "rna":
        s = str(Seq(s).back_transcribe())
    s = re.sub(r"[^ACGTN]", "N", s)
    rc = str(Seq(s).reverse_complement())
    out = {}
    for f in range(3):
        sub = s[f:]
        out[f"+{f + 1}"] = str(Seq(sub[:len(sub) - len(sub) % 3]).translate(table=table))
        sub = rc[f:]
        out[f"-{f + 1}"] = str(Seq(sub[:len(sub) - len(sub) % 3]).translate(table=table))
    return out


def codon_table_names() -> list[str]:
    return sorted(CodonTable.unambiguous_dna_by_name.keys())


@dataclass
class ORF:
    strand: str
    frame: int
    start: int       # 1-based, on the given (plus-strand) coordinates
    end: int
    nt_length: int
    aa_length: int
    protein: str
    dna: str


def find_orfs(seq: str, min_aa: int = 30, table: str = "Standard",
              require_atg: bool = True, kind: str = "dna") -> list[ORF]:
    """Find ORFs on both strands. Coordinates are reported on the input sequence."""
    s = clean(seq)
    if kind == "rna":
        s = str(Seq(s).back_transcribe())
    s = re.sub(r"[^ACGTN]", "N", s)
    L = len(s)
    rc = str(Seq(s).reverse_complement())
    tbl = CodonTable.unambiguous_dna_by_name[table]
    starts = set(tbl.start_codons) if not require_atg else {"ATG"}
    stops = set(tbl.stop_codons)
    orfs: list[ORF] = []
    for strand, src in (("+", s), ("-", rc)):
        for frame in range(3):
            i = frame
            while i + 3 <= len(src):
                if src[i:i + 3] in starts:
                    j = i
                    while j + 3 <= len(src):
                        if src[j:j + 3] in stops:
                            break
                        j += 3
                    stop_found = j + 3 <= len(src)
                    end_nt = j + 3 if stop_found else j
                    dna = src[i:end_nt]
                    prot = str(Seq(dna[:len(dna) - len(dna) % 3]).translate(table=table)).rstrip("*")
                    if len(prot) >= min_aa:
                        if strand == "+":
                            a, b = i + 1, end_nt
                        else:
                            a, b = L - end_nt + 1, L - i
                        orfs.append(ORF(strand, frame + 1, a, b, len(dna), len(prot), prot, dna))
                        # Advance one codon from this start so nested ORFs are also
                        # reported. A start inside an upstream ORF is biologically valid
                        # and may represent an alternative coding sequence.
                i += 3
    orfs.sort(key=lambda o: o.aa_length, reverse=True)
    return orfs


# ------------------------------------------------------------------ restriction
def restriction_sites(seq: str, enzyme_names: list[str] | None = None,
                      linear: bool = True, unique_only: bool = False) -> list[dict]:
    """Cut sites using Biopython's curated REBASE-derived enzyme data."""
    from Bio.Restriction import Analysis, CommOnly, RestrictionBatch
    s = Seq(re.sub(r"[^ACGTN]", "N", clean(seq)))
    batch = RestrictionBatch(enzyme_names) if enzyme_names else CommOnly
    res = Analysis(batch, s, linear=linear).full()
    rows = []
    for enz, sites in res.items():
        if not sites:
            continue
        if unique_only and len(sites) != 1:
            continue
        rows.append({
            "enzyme": str(enz),
            "site": str(enz.site),
            "n_cuts": len(sites),
            "positions": sorted(sites),
            "overhang": ("blunt" if enz.is_blunt() else "5'" if enz.is_5overhang() else
                         "3'" if enz.is_3overhang() else "other"),
        })
    rows.sort(key=lambda r: (r["n_cuts"], r["enzyme"]))
    return rows


def common_enzyme_names() -> list[str]:
    from Bio.Restriction import CommOnly
    return sorted(str(e) for e in CommOnly)


# ------------------------------------------------------------------ primers
def tm_wallace(s: str) -> float:
    """Wallace rule — rough, for short primers only."""
    s = clean(s)
    return 2 * (s.count("A") + s.count("T")) + 4 * (s.count("G") + s.count("C"))


def tm_nearest_neighbour(s: str, na_mM: float = 50.0, primer_nM: float = 500.0) -> float:
    """SantaLucia nearest-neighbour Tm via Biopython (salt-corrected)."""
    from Bio.SeqUtils import MeltingTemp as mt
    s = re.sub(r"[^ACGT]", "", clean(s))
    if len(s) < 2:
        return 0.0
    return mt.Tm_NN(Seq(s), Na=na_mM, dnac1=primer_nM, dnac2=primer_nM / 2)


def primer_report(s: str) -> dict:
    s = re.sub(r"[^ACGT]", "", clean(s))
    n = len(s) or 1
    gc = 100.0 * gc_fraction(s) if s else 0.0
    runs = max((len(m.group(0)) for m in re.finditer(r"(.)\1*", s)), default=0)
    clamp = s[-5:].count("G") + s[-5:].count("C") if len(s) >= 5 else 0
    warnings = []
    if not 18 <= n <= 30:
        warnings.append("Length outside the usual 18–30 nt range.")
    if not 40 <= gc <= 60:
        warnings.append("GC% outside the usual 40–60% range.")
    if runs >= 5:
        warnings.append(f"Run of {runs} identical bases — may misprime.")
    if clamp == 0:
        warnings.append("No G/C in the last 5 bases (weak 3' clamp).")
    if clamp >= 4:
        warnings.append("4 or more G/C in the last 5 bases (3' end too strong).")
    return {
        "length": len(s), "gc_percent": gc,
        "tm_nn": tm_nearest_neighbour(s), "tm_wallace": tm_wallace(s),
        "gc_clamp": clamp, "longest_run": runs,
        "self_complementary": _self_comp(s), "warnings": warnings,
    }


def _self_comp(s: str) -> int:
    """Longest self-complementary stretch (crude hairpin/dimer flag)."""
    rc = str(Seq(s).reverse_complement()) if s else ""
    best = 0
    for size in range(4, len(s) // 2 + 1):
        for i in range(len(s) - size + 1):
            if s[i:i + size] in rc:
                best = max(best, size)
    return best


# ------------------------------------------------------------------ protein
def protein_stats(seq: str) -> dict:
    """ProtParam-equivalent values, computed by Biopython."""
    s = re.sub(r"[^" + AA20 + "]", "", clean(seq))
    if not s:
        return {}
    pa = ProteinAnalysis(s)
    ext_red, ext_cys = pa.molar_extinction_coefficient()
    n = len(s)
    helix, turn, sheet = pa.secondary_structure_fraction()
    neg = s.count("D") + s.count("E")
    pos = s.count("R") + s.count("K")
    return {
        "length": n,
        "mw_da": pa.molecular_weight(),
        "pI": pa.isoelectric_point(),
        "instability_index": pa.instability_index(),
        "stable": pa.instability_index() < 40,
        "aromaticity": pa.aromaticity(),
        "gravy": pa.gravy(),
        "aliphatic_index": _aliphatic_index(s),
        "ext_reduced": ext_red,
        "ext_cystines": ext_cys,
        "abs_reduced": ext_red / pa.molecular_weight() if pa.molecular_weight() else 0,
        "neg_residues": neg,
        "pos_residues": pos,
        "charge_pH7": pa.charge_at_pH(7.0),
        "helix_frac": helix, "turn_frac": turn, "sheet_frac": sheet,
        "composition": {aa: 100.0 * s.count(aa) / n for aa in AA20},
        "counts": {aa: s.count(aa) for aa in AA20},
    }


def _aliphatic_index(s: str) -> float:
    """Ikai (1980): A + 2.9*V + 3.9*(I+L), as mole percentages."""
    n = len(s) or 1
    a = 100.0 * s.count("A") / n
    v = 100.0 * s.count("V") / n
    il = 100.0 * (s.count("I") + s.count("L")) / n
    return a + 2.9 * v + 3.9 * il


def hydropathy_window(seq: str, window: int = 9) -> tuple[list[int], list[float]]:
    """Kyte-Doolittle sliding window. Peaks above ~1.8 suggest membrane regions."""
    s = re.sub(r"[^" + AA20 + "]", "", clean(seq))
    window = max(3, min(window, len(s))) if s else 3
    xs, ys = [], []
    half = window // 2
    for i in range(len(s) - window + 1):
        xs.append(i + half + 1)
        ys.append(sum(KD.get(c, 0.0) for c in s[i:i + window]) / window)
    return xs, ys


def charge_curve(seq: str) -> tuple[list[float], list[float]]:
    """Net charge across pH 0–14 (the zero crossing is the pI)."""
    s = re.sub(r"[^" + AA20 + "]", "", clean(seq))
    if not s:
        return [], []
    pa = ProteinAnalysis(s)
    xs = [i * 0.1 for i in range(0, 141)]
    return xs, [pa.charge_at_pH(x) for x in xs]


def predict_tm_regions(seq: str, window: int = 19, cutoff: float = 1.6) -> list[tuple[int, int]]:
    """Candidate transmembrane helices: long windows of high hydropathy.

    This is a simple Kyte-Doolittle screen, not a trained predictor like TMHMM
    or DeepTMHMM. Treat the output as a hint to check, not an annotation.
    """
    xs, ys = hydropathy_window(seq, window)
    regions, start = [], None
    for i, (x, y) in enumerate(zip(xs, ys)):
        if y >= cutoff and start is None:
            start = x
        elif y < cutoff and start is not None:
            if x - start >= window - 2:
                regions.append((max(1, start - window // 2), x + window // 2))
            start = None
    if start is not None and xs and xs[-1] - start >= window - 2:
        regions.append((max(1, start - window // 2), xs[-1] + window // 2))
    return regions


# ------------------------------------------------------------------ export
def to_fasta(name: str, seq: str, width: int = 60) -> str:
    s = clean(seq)
    body = "\n".join(s[i:i + width] for i in range(0, len(s), width))
    return f">{name}\n{body}\n"


def table_to_csv(headers: list[str], rows: list[list]) -> str:
    import csv
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    w.writerows(rows)
    return buf.getvalue()


# ------------------------------------------------------------------ motif search
IUPAC_DNA = {
    "A": "A", "C": "C", "G": "G", "T": "T",
    "R": "[AG]", "Y": "[CT]", "S": "[GC]", "W": "[AT]",
    "K": "[GT]", "M": "[AC]", "B": "[CGT]", "D": "[AGT]",
    "H": "[ACT]", "V": "[ACG]", "N": "[ACGT]",
}

def motif_search(seq: str, motif: str, kind: str = "dna",
                 both_strands: bool = True, overlapping: bool = True) -> list[dict]:
    """Search a DNA/RNA sequence for an IUPAC-degenerate motif.

    Coordinates are 1-based inclusive on the input strand. Reverse-strand
    hits are mapped back to input-sequence coordinates.
    """
    from Bio.Seq import Seq
    s = clean(seq).replace("U", "T")
    m = clean(motif).replace("U", "T")
    if not s:
        raise ValueError("Input sequence is empty.")
    if not m:
        raise ValueError("Motif is empty.")
    invalid = sorted(set(s) - set(IUPAC_DNA))
    bad_motif = sorted(set(m) - set(IUPAC_DNA))
    if invalid:
        raise ValueError("Invalid DNA symbols in sequence: " + ", ".join(invalid))
    if bad_motif:
        raise ValueError("Invalid IUPAC motif symbols: " + ", ".join(bad_motif))
    pattern = "".join(IUPAC_DNA[c] for c in m)
    flags = re.compile(f"(?=({pattern}))")
    rows = []
    strands = [("+", s)]
    if both_strands:
        strands.append(("-", str(Seq(s).reverse_complement())))
    seen = set()
    for strand, target in strands:
        for match in flags.finditer(target):
            start0 = match.start()
            end0 = start0 + len(m)
            if strand == "+":
                start, end = start0 + 1, end0
            else:
                start, end = len(s) - end0 + 1, len(s) - start0
            key = (start, end, strand)
            if key in seen:
                continue
            seen.add(key)
            rows.append({"motif": motif.upper(), "matched": match.group(1),
                         "start": start, "end": end, "strand": strand,
                         "length": len(m)})
    rows.sort(key=lambda x: (x["start"], x["strand"]))
    if not overlapping:
        selected, last_end = [], 0
        for row in rows:
            if row["start"] > last_end:
                selected.append(row)
                last_end = row["end"]
        rows = selected
    return rows


# ------------------------------------------------------------------ pairwise alignment
def pairwise_align(seq_a: str, seq_b: str, mode: str = "global",
                   match_score: float = 2.0, mismatch_score: float = -1.0,
                   open_gap_score: float = -5.0, extend_gap_score: float = -0.5) -> dict:
    """Needleman-Wunsch global or Smith-Waterman local pairwise alignment.

    Uses Biopython PairwiseAligner. The returned aligned strings are rendered
    with gaps; identity is calculated over aligned residue pairs (not gaps).
    """
    from Bio.Align import PairwiseAligner
    a, b = clean(seq_a), clean(seq_b)
    if not a or not b:
        raise ValueError("Both sequences must be non-empty.")
    mode = mode.lower().strip()
    if mode not in {"global", "local"}:
        raise ValueError("Alignment mode must be 'global' or 'local'.")
    aligner = PairwiseAligner()
    aligner.mode = mode
    aligner.match_score = float(match_score)
    aligner.mismatch_score = float(mismatch_score)
    aligner.open_gap_score = float(open_gap_score)
    aligner.extend_gap_score = float(extend_gap_score)
    alignments = aligner.align(a, b)
    if len(alignments) == 0:
        raise ValueError("No alignment could be generated.")
    aln = alignments[0]
    blocks_a, blocks_b = aln.aligned
    out_a, out_b = [], []
    ia = ib = 0
    matches = aligned_pairs = 0
    # Walk aligned blocks and insert gaps between them.
    for (a0, a1), (b0, b1) in zip(blocks_a, blocks_b):
        if a0 > ia:
            out_a.append(a[ia:a0])
            out_b.append("-" * (a0 - ia))
        if b0 > ib:
            out_a.append("-" * (b0 - ib))
            out_b.append(b[ib:b0])
        aa, bb = a[a0:a1], b[b0:b1]
        out_a.append(aa)
        out_b.append(bb)
        n = min(len(aa), len(bb))
        matches += sum(x == y for x, y in zip(aa[:n], bb[:n]))
        aligned_pairs += n
        ia, ib = a1, b1
    if mode == "global":
        if ia < len(a):
            out_a.append(a[ia:])
            out_b.append("-" * (len(a) - ia))
        if ib < len(b):
            out_a.append("-" * (len(b) - ib))
            out_b.append(b[ib:])
    aligned_a, aligned_b = "".join(out_a), "".join(out_b)
    # PairwiseAligner coordinates provide a reliable alignment length and
    # score; percent identity is over residue-residue columns only.
    residue_pairs = sum(1 for x, y in zip(aligned_a, aligned_b) if x != "-" and y != "-")
    identity = (100.0 * sum(x == y for x, y in zip(aligned_a, aligned_b)
                            if x != "-" and y != "-") / residue_pairs) if residue_pairs else 0.0
    return {
        "mode": mode, "score": float(aln.score),
        "sequence_a": aligned_a, "sequence_b": aligned_b,
        "alignment_length": max(len(aligned_a), len(aligned_b)),
        "residue_pairs": residue_pairs, "identical_pairs": int(round(identity * residue_pairs / 100)),
        "identity_percent": identity,
        "alignments_found": len(alignments),
        "algorithm": "Biopython PairwiseAligner",
    }


# ------------------------------------------------------------------ primer pair design
def design_primer_pairs(seq: str, min_product: int = 100, max_product: int = 500,
                        primer_min: int = 18, primer_max: int = 24,
                        tm_min: float = 57.0, tm_max: float = 63.0,
                        max_tm_delta: float = 2.0, max_pairs: int = 20) -> list[dict]:
    """Design candidate PCR primer pairs from a supplied template sequence.

    This is an in-silico candidate generator, not an off-target specificity
    guarantee. Candidates are ranked by Tm balance, GC proximity and product
    length. Validate specificity with Primer-BLAST and wet-lab gradient PCR.
    """
    from Bio.Seq import Seq
    s = clean(seq).replace("U", "T")
    problems = validate(s, "dna")
    if problems:
        raise ValueError("; ".join(problems))
    if min_product < primer_min * 2 or max_product < min_product:
        raise ValueError("Product range must be valid and large enough for two primers.")
    if len(s) < min_product:
        raise ValueError(f"Template is shorter than minimum product size ({min_product} bp).")
    if not (18 <= primer_min <= primer_max <= 35):
        raise ValueError("Primer length range must be within 18–35 nt.")
    if not (40 <= tm_min < tm_max <= 80):
        raise ValueError("Tm range must be valid (40–80 °C).")
    candidates = []
    for length in range(primer_min, primer_max + 1):
        for start in range(0, len(s) - length + 1):
            p = s[start:start + length]
            if set(p) - set("ACGT"):
                continue
            report = primer_report(p)
            if tm_min <= report["tm_nn"] <= tm_max and 40 <= report["gc_percent"] <= 60:
                # Avoid long homopolymers and extreme 3' clamps.
                if report["longest_run"] < 5 and 1 <= report["gc_clamp"] <= 3:
                    candidates.append((start, p, report))
    forward = candidates
    reverse = [(start, str(Seq(p).reverse_complement()), report, len(p))
               for start, p, report in candidates]
    pairs = []
    for f_start, f_seq, f_rep in forward:
        f_end = f_start + len(f_seq)
        for r_start, r_seq, r_rep, r_len in reverse:
            r_end = r_start + r_len
            product_size = r_end - f_start
            if r_start <= f_end or not min_product <= product_size <= max_product:
                continue
            delta = abs(f_rep["tm_nn"] - r_rep["tm_nn"])
            if delta > max_tm_delta:
                continue
            gc_mid = (f_rep["gc_percent"] + r_rep["gc_percent"]) / 2
            score = delta + abs(gc_mid - 50.0) / 10.0 + abs(product_size - (min_product + max_product)/2) / 1000.0
            pairs.append({
                "forward": f_seq, "reverse": r_seq,
                "forward_start": f_start + 1, "forward_end": f_end,
                "reverse_start": r_start + 1, "reverse_end": r_end,
                "product_size": product_size,
                "forward_tm": f_rep["tm_nn"], "reverse_tm": r_rep["tm_nn"],
                "tm_delta": delta, "forward_gc": f_rep["gc_percent"],
                "reverse_gc": r_rep["gc_percent"], "score": score,
                "warning": "Candidate only; confirm specificity with Primer-BLAST and wet-lab PCR."
            })
    pairs.sort(key=lambda x: x["score"])
    # Remove duplicate sequence pairs generated through equivalent lengths/positions.
    unique, seen = [], set()
    for row in pairs:
        key = (row["forward"], row["reverse"])
        if key not in seen:
            seen.add(key)
            unique.append(row)
        if len(unique) >= max_pairs:
            break
    return unique
