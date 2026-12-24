"""Cloning and DNA assembly: restriction digestion with real cut offsets,
ligation, Gibson assembly and Golden Gate assembly.

What this module does and does not claim
----------------------------------------
Everything here is sequence arithmetic. It tells you what the DNA would be if
the enzymes cut where their suppliers say they cut and every end that can join
does join. It does not model reaction efficiency, star activity, methylation
blocking (Dam/Dcm), topoisomers, or the chance that a junction simply fails on
the bench. A design that passes every check here can still give no colonies.

Enzyme recognition sequences and cut offsets are the standard published values;
`ENZYMES[name]["note"]` carries the cut description in the supplier's own
(n/m) notation so it can be checked against a catalogue.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .core_molecular_workbench import clean_sequence, reverse_complement

#: name -> (recognition site, cut after n bases on the top strand measured from
#: the start of the site, cut after m bases on the bottom strand).
#: A positive overhang length means a 5' overhang, negative means 3'.
ENZYMES: dict[str, dict] = {}


def _add(name, site, top, bottom, kind="type II", note="", aliases=()):
    ENZYMES[name] = {"name": name, "site": site, "cut_top": top,
                     "cut_bottom": bottom, "kind": kind, "note": note,
                     "aliases": list(aliases),
                     "overhang_length": bottom - top}


# ---- palindromic type II enzymes; cut positions are inside the site
_add("EcoRI", "GAATTC", 1, 5, note="G^AATTC, 4-base 5' overhang AATT")
_add("BamHI", "GGATCC", 1, 5, note="G^GATCC, 4-base 5' overhang GATC")
_add("BglII", "AGATCT", 1, 5, note="A^GATCT, 4-base 5' overhang GATC")
_add("HindIII", "AAGCTT", 1, 5, note="A^AGCTT, 4-base 5' overhang AGCT")
_add("XhoI", "CTCGAG", 1, 5, note="C^TCGAG, 4-base 5' overhang TCGA")
_add("SalI", "GTCGAC", 1, 5, note="G^TCGAC, 4-base 5' overhang TCGA")
_add("XbaI", "TCTAGA", 1, 5, note="T^CTAGA, 4-base 5' overhang CTAG")
_add("SpeI", "ACTAGT", 1, 5, note="A^CTAGT, 4-base 5' overhang CTAG")
_add("NheI", "GCTAGC", 1, 5, note="G^CTAGC, 4-base 5' overhang CTAG")
_add("AvrII", "CCTAGG", 1, 5, note="C^CTAGG, 4-base 5' overhang CTAG")
_add("AflII", "CTTAAG", 1, 5, note="C^TTAAG, 4-base 5' overhang TTAA")
_add("NcoI", "CCATGG", 1, 5, note="C^CATGG, 4-base 5' overhang CATG")
_add("BspHI", "TCATGA", 1, 5, note="T^CATGA, 4-base 5' overhang CATG")
_add("NotI", "GCGGCCGC", 2, 6, note="GC^GGCCGC, 4-base 5' overhang GGCC")
_add("AscI", "GGCGCGCC", 2, 6, note="GG^CGCGCC, 4-base 5' overhang CGCG")
_add("MluI", "ACGCGT", 1, 5, note="A^CGCGT, 4-base 5' overhang CGCG")
_add("BssHII", "GCGCGC", 1, 5, note="G^CGCGC, 4-base 5' overhang CGCG")
_add("AgeI", "ACCGGT", 1, 5, note="A^CCGGT, 4-base 5' overhang CCGG")
_add("XmaI", "CCCGGG", 1, 5, note="C^CCGGG, 4-base 5' overhang CCGG")
_add("NgoMIV", "GCCGGC", 1, 5, note="G^CCGGC, 4-base 5' overhang CCGG")
_add("NdeI", "CATATG", 2, 4, note="CA^TATG, 2-base 5' overhang TA")
_add("ClaI", "ATCGAT", 2, 4, note="AT^CGAT, 2-base 5' overhang CG")
_add("BsrGI", "TGTACA", 1, 5, note="T^GTACA, 4-base 5' overhang GTAC")
_add("EcoRV", "GATATC", 3, 3, note="GAT^ATC, blunt")
_add("SmaI", "CCCGGG", 3, 3, note="CCC^GGG, blunt")
_add("DraI", "TTTAAA", 3, 3, note="TTT^AAA, blunt")
_add("PvuII", "CAGCTG", 3, 3, note="CAG^CTG, blunt")
_add("StuI", "AGGCCT", 3, 3, note="AGG^CCT, blunt")
_add("KpnI", "GGTACC", 5, 1, note="GGTAC^C, 4-base 3' overhang GTAC")
_add("PstI", "CTGCAG", 5, 1, note="CTGCA^G, 4-base 3' overhang TGCA")
_add("SbfI", "CCTGCAGG", 6, 2, note="CCTGCA^GG, 4-base 3' overhang TGCA")
_add("SacI", "GAGCTC", 5, 1, note="GAGCT^C, 4-base 3' overhang AGCT")
_add("SphI", "GCATGC", 5, 1, note="GCATG^C, 4-base 3' overhang CATG")
_add("ApaI", "GGGCCC", 5, 1, note="GGGCC^C, 4-base 3' overhang GGCC")
_add("PacI", "TTAATTAA", 5, 3, note="TTAAT^TAA, 2-base 3' overhang AT")

# ---- type IIS enzymes; they cut outside the recognition site, which is what
# makes Golden Gate work: the scar is whatever four bases you choose.
_add("BsaI", "GGTCTC", 7, 11, kind="type IIS",
     note="GGTCTC(1/5), 4-base 5' overhang chosen by the designer",
     aliases=("Eco31I", "BsaI-HFv2"))
_add("BsmBI", "CGTCTC", 7, 11, kind="type IIS",
     note="CGTCTC(1/5), 4-base 5' overhang", aliases=("Esp3I",))
_add("BbsI", "GAAGAC", 8, 12, kind="type IIS",
     note="GAAGAC(2/6), 4-base 5' overhang", aliases=("BpiI",))
_add("SapI", "GCTCTTC", 8, 11, kind="type IIS",
     note="GCTCTTC(1/4), 3-base 5' overhang", aliases=("LguI",))
_add("AarI", "CACCTGC", 11, 15, kind="type IIS",
     note="CACCTGC(4/8), 4-base 5' overhang", aliases=("PaqCI",))

#: Ends that look different but join, because the single-stranded overhang is
#: the same four bases.
COMPATIBLE_GROUPS = [
    {"BamHI", "BglII", "BclI"},
    {"SalI", "XhoI"},
    {"NheI", "SpeI", "XbaI", "AvrII"},
    {"AgeI", "XmaI", "NgoMIV"},
    {"MluI", "AscI", "BssHII"},
    {"NcoI", "BspHI"},
    # HindIII and SacI both leave AGCT and are deliberately NOT grouped:
    # HindIII leaves it as a 5' overhang and SacI as a 3' overhang, so the two
    # ends cannot anneal. Matching letters are not a compatible end.
]


def enzyme(name: str) -> dict:
    """Look up an enzyme by name, by alias, or in Biopython's REBASE data.

    The table above holds the enzymes this module needs to describe precisely.
    Everything else comes from Biopython's REBASE-derived data, so the Cloning
    tab is not limited to a hand-written list while Sequence Analysis knows
    hundreds -- that mismatch was the kind of thing that makes two pages give
    different answers for the same sequence.
    """
    key = (name or "").strip()
    if key in ENZYMES:
        return ENZYMES[key]
    for record in ENZYMES.values():
        if key.lower() == record["name"].lower() or any(
                key.lower() == a.lower() for a in record["aliases"]):
            return record
    found = _from_rebase(key)
    if found is not None:
        return found
    raise ValueError(
        f"{name!r} is not a known restriction enzyme. The built-in table holds "
        f"{', '.join(sorted(ENZYMES))}, and Biopython's REBASE data was also "
        f"searched.")


def _from_rebase(name: str) -> dict | None:
    """Build an enzyme record from Biopython's REBASE data, if it knows it.

    Biopython gives the recognition site and `fst5`/`fst3`, the cut offsets on
    each strand measured from the start of the site. Degenerate sites (any
    letter outside ACGT) are refused rather than guessed at: this module
    searches by plain string matching and would silently miss real sites.
    """
    try:
        from Bio import Restriction
    except ImportError:
        return None
    enz = getattr(Restriction, name, None)
    if enz is None:
        for candidate in Restriction.AllEnzymes:
            if str(candidate).lower() == name.lower():
                enz = candidate
                break
    if enz is None:
        return None
    site = str(enz.site).upper()
    if set(site) - set("ACGT"):
        return None
    try:
        top = int(enz.fst5)
        bottom = len(site) + int(enz.fst3) if enz.fst3 <= 0 else int(enz.fst3)
    except (TypeError, ValueError):
        return None
    if not (0 <= top <= len(site) + 20 and 0 <= bottom <= len(site) + 20):
        return None
    record = {"name": str(enz), "site": site, "cut_top": top,
              "cut_bottom": bottom,
              "kind": "type IIS" if getattr(enz, "is_unknown", lambda: False)() is False
                      and top > len(site) else "type II",
              "note": f"{enz.elucidate()} (Biopython REBASE data)",
              "aliases": [], "overhang_length": bottom - top}
    return record


@dataclass
class End:
    """One end of a fragment: the single-stranded overhang, if any.

    `overhang` is the protruding bases read 5'->3' *on the strand that actually
    protrudes*, which is the bottom strand at one side of a cut and the top
    strand at the other. That is what makes the annealing test a plain
    reverse-complement comparison. `top_strand` is the same bases written on
    the top strand, which is how a fusion site is usually quoted in a Golden
    Gate design, and is for display only.
    """
    overhang: str = ""
    kind: str = "blunt"         # blunt | 5' overhang | 3' overhang
    top_strand: str = ""

    def as_row(self) -> dict:
        return {"overhang": self.overhang, "kind": self.kind,
                "top_strand": self.top_strand}

    def joins(self, other: "End") -> bool:
        """Whether this end can be ligated to `other`.

        Blunt joins blunt. A sticky end joins an end whose overhang is its
        reverse complement and of the same chemistry -- a 5' overhang cannot
        anneal to a 3' overhang however well the letters match.
        """
        if self.kind == "blunt" and other.kind == "blunt":
            return True
        if self.kind != other.kind:
            return False
        return bool(self.overhang) and self.overhang == reverse_complement(other.overhang)


@dataclass
class Fragment:
    """A piece of double-stranded DNA, written as its top strand."""
    name: str
    sequence: str
    left: End = field(default_factory=End)
    right: End = field(default_factory=End)
    source: str = ""

    def as_row(self) -> dict:
        return {"name": self.name, "length_bp": len(self.sequence),
                "left_end": self.left.as_row(), "right_end": self.right.as_row(),
                "source": self.source,
                "sequence_start": self.sequence[:30],
                "sequence_end": self.sequence[-30:]}


def _sites(sequence: str, motif: str, circular: bool) -> list[int]:
    """Start offsets of every occurrence of `motif`, both strands for a
    non-palindromic site. A circular template is searched across the join."""
    seq = sequence + (sequence[:len(motif) * 4] if circular else "")
    hits = {m.start() for m in re.finditer(f"(?={motif})", seq)
            if m.start() < len(sequence)}
    rc = reverse_complement(motif)
    if rc != motif:
        for m in re.finditer(f"(?={rc})", seq):
            if m.start() < len(sequence):
                hits.add(m.start())
    return sorted(hits)


def site_map(sequence: str, enzymes=None, circular: bool = False) -> list[dict]:
    """Every recognition site, with the strand it reads on."""
    seq = clean_sequence(sequence)
    names = list(enzymes) if enzymes else list(ENZYMES)
    out = []
    for name in names:
        rec = enzyme(name)
        motif, rc = rec["site"], reverse_complement(rec["site"])
        search = seq + (seq[:len(motif) * 4] if circular else "")
        for m in re.finditer(f"(?={motif})", search):
            if m.start() < len(seq):
                out.append({"enzyme": rec["name"], "strand": "+",
                            "start_1based": m.start() + 1,
                            "site": motif, "cut_description": rec["note"]})
        if rc != motif:
            for m in re.finditer(f"(?={rc})", search):
                if m.start() < len(seq):
                    out.append({"enzyme": rec["name"], "strand": "-",
                                "start_1based": m.start() + 1,
                                "site": rc, "cut_description": rec["note"]})
    return sorted(out, key=lambda r: (r["start_1based"], r["enzyme"]))


def _cut_positions(seq: str, rec: dict, circular: bool) -> list[tuple[int, int]]:
    """(top-strand cut, bottom-strand cut) offsets for every site.

    For a site read on the minus strand the offsets are mirrored, which is why
    a type IIS enzyme pointing the other way cuts on the other side of itself.
    """
    motif = rec["site"]
    rc = reverse_complement(motif)
    cuts = []
    search = seq + (seq[:len(motif) * 4] if circular else "")
    for m in re.finditer(f"(?={motif})", search):
        if m.start() >= len(seq):
            continue
        cuts.append((m.start() + rec["cut_top"], m.start() + rec["cut_bottom"]))
    if rc != motif:
        for m in re.finditer(f"(?={rc})", search):
            if m.start() >= len(seq):
                continue
            end = m.start() + len(motif)
            cuts.append((end - rec["cut_bottom"], end - rec["cut_top"]))
    return sorted(cuts)


def digest(sequence: str, enzymes, circular: bool = False,
           name: str = "template") -> dict:
    """Cut a sequence and return the fragments with their real ends."""
    seq = clean_sequence(sequence)
    names = [enzymes] if isinstance(enzymes, str) else list(enzymes)
    recs = [enzyme(n) for n in names]
    cuts = []
    for rec in recs:
        for top, bottom in _cut_positions(seq, rec, circular):
            if 0 <= top <= len(seq) and 0 <= bottom <= len(seq):
                cuts.append((top, bottom, rec["name"]))
    cuts.sort()
    if not cuts:
        return {"enzymes": [r["name"] for r in recs], "circular": circular,
                "cuts": [], "fragments": [Fragment(name, seq).as_row()],
                "fragment_objects": [Fragment(name, seq)],
                "note": "No recognition site for these enzymes in this sequence.",
                "limitations": _LIMITS}

    frags: list[Fragment] = []
    order = list(range(len(cuts)))
    if circular:
        for i in order:
            top, bottom, enz = cuts[i]
            nxt_top, nxt_bottom, nxt_enz = cuts[(i + 1) % len(cuts)]
            piece = (seq[top:nxt_top] if i + 1 < len(cuts)
                     else seq[top:] + seq[:nxt_top])
            frags.append(Fragment(f"{name}_{enz}-{nxt_enz}_{len(frags) + 1}",
                                  piece,
                                  _end_from(seq, top, bottom, left=True),
                                  _end_from(seq, nxt_top, nxt_bottom, left=False),
                                  source=name))
    else:
        edges = [0] + [c[0] for c in cuts] + [len(seq)]
        for i in range(len(edges) - 1):
            left_cut = cuts[i - 1] if i > 0 else None
            right_cut = cuts[i] if i < len(cuts) else None
            piece = seq[edges[i]:edges[i + 1]]
            frags.append(Fragment(
                f"{name}_frag{i + 1}", piece,
                _end_from(seq, *left_cut[:2], left=True) if left_cut else End(),
                _end_from(seq, *right_cut[:2], left=False) if right_cut else End(),
                source=name))
    return {"enzymes": [r["name"] for r in recs], "circular": circular,
            "cuts": [{"enzyme": e, "top_strand_after_base": t,
                      "bottom_strand_after_base": b} for t, b, e in cuts],
            "fragments": [f.as_row() for f in frags],
            "fragment_objects": frags,
            "fragment_sizes_bp": sorted((len(f.sequence) for f in frags),
                                        reverse=True),
            "limitations": _LIMITS}


def _end_from(seq: str, top: int, bottom: int, left: bool) -> End:
    """Build the End created by a cut at (top, bottom).

    `left` means this is the left-hand end of the piece that lies downstream of
    the cut. The two pieces get complementary overhangs from the same cut, so
    which strand protrudes depends on which side you are standing on.
    """
    if top == bottom:
        return End("", "blunt", "")
    lo, hi = min(top, bottom), max(top, bottom)
    mid = seq[lo:hi]
    five_prime = bottom > top
    kind = "5' overhang" if five_prime else "3' overhang"
    if five_prime:
        protruding = mid if left else reverse_complement(mid)
    else:
        protruding = reverse_complement(mid) if left else mid
    return End(protruding, kind, mid)


_LIMITS = [
    "Cut positions come from the published recognition and cleavage sites. "
    "Star activity, blocking by Dam/Dcm or CpG methylation, and enzymes that "
    "need two sites to cut are not modelled.",
    "Fragment sizes are exact arithmetic on the sequence given. Gel mobility, "
    "partial digestion and co-migrating fragments are not.",
]


# ------------------------------------------------------------------ ligation
def ligation_options(fragments: list[Fragment]) -> dict:
    """Which fragment ends can join which. A list, not a prediction."""
    joins = []
    for i, a in enumerate(fragments):
        for j, b in enumerate(fragments):
            for a_side, a_end in (("right", a.right), ("left", a.left)):
                for b_side, b_end in (("left", b.left), ("right", b.right)):
                    if i == j and a_side == b_side:
                        continue
                    if a_end.joins(b_end):
                        joins.append({
                            "from": f"{a.name}.{a_side}", "to": f"{b.name}.{b_side}",
                            "overhang": a_end.overhang or "(blunt)",
                            "kind": a_end.kind,
                            "self_circularisation": i == j})
    blunt = sum(1 for f in fragments
                for e in (f.left, f.right) if e.kind == "blunt")
    warnings = []
    if blunt:
        warnings.append(
            f"{blunt} blunt end(s). Blunt ligation is non-directional, so the "
            f"insert can go in either way round and the vector can re-close on "
            f"itself. Dephosphorylate the vector or use two different sticky ends.")
    overhangs = [f.left.top_strand for f in fragments if f.left.top_strand] + \
                [f.right.top_strand for f in fragments if f.right.top_strand]
    repeated = {o for o in overhangs if overhangs.count(o) > 2}
    if repeated:
        warnings.append(
            f"Overhang(s) {', '.join(sorted(repeated))} appear more than twice, "
            f"so fragments can join in more than one order.")
    return {"joins": joins, "warnings": warnings,
            "method": "End-compatibility arithmetic on the overhang sequences.",
            "limitations": ["Ligation efficiency, insert:vector ratio and "
                            "transformation are not modelled."]}


# ------------------------------------------------------------------- Gibson
GIBSON_MIN_OVERLAP = 15
GIBSON_RECOMMENDED_OVERLAP = 20
GIBSON_REFERENCE = ("Gibson DG et al. Enzymatic assembly of DNA molecules up to "
                    "several hundred kilobases. Nat Methods 2009;6:343-345.")


def _overlap_tm(seq: str) -> float:
    """Wallace rule, which is what the overlap length guidance is quoted
    against for short duplexes. Not a nearest-neighbour value."""
    s = seq.upper()
    return 2 * (s.count("A") + s.count("T")) + 4 * (s.count("G") + s.count("C"))


def _terminal_overlap(left: str, right: str, min_len: int, max_len: int) -> str:
    """Longest suffix of `left` that is a prefix of `right`."""
    limit = min(max_len, len(left), len(right))
    for size in range(limit, min_len - 1, -1):
        if left[-size:] == right[:size]:
            return left[-size:]
    return ""


def gibson_assemble(fragments: list[dict] | list[tuple], circular: bool = True,
                    min_overlap: int = GIBSON_MIN_OVERLAP,
                    max_overlap: int = 60) -> dict:
    """Join fragments that already share terminal homology, in the order given.

    Gibson assembly is order-dependent on the homology, not on the order you
    pipette them in, so the check that matters is whether consecutive fragments
    actually share ends. Fragments are taken in the order supplied and each
    junction is reported separately, so a failure names the junction.
    """
    parts = _as_named(fragments)
    if len(parts) < 2:
        raise ValueError("Gibson assembly needs at least two fragments.")
    junctions, problems = [], []
    product = parts[0][1]
    for i in range(len(parts) - 1):
        left_name, left_seq = parts[i][0], product
        right_name, right_seq = parts[i + 1]
        shared = _terminal_overlap(left_seq, right_seq, min_overlap, max_overlap)
        if not shared:
            problems.append(
                f"{left_name} -> {right_name}: no shared end of at least "
                f"{min_overlap} bp. Gibson joins fragments by homology, so this "
                f"junction cannot form. Add the neighbour's end to the primer tail.")
            junctions.append({"from": left_name, "to": right_name,
                              "overlap_bp": 0, "overlap": "", "ok": False})
            product = left_seq + right_seq
            continue
        junctions.append({
            "from": left_name, "to": right_name, "overlap_bp": len(shared),
            "overlap": shared, "overlap_gc_percent": round(
                100.0 * (shared.count("G") + shared.count("C")) / len(shared), 1),
            "overlap_tm_wallace_c": _overlap_tm(shared), "ok": True})
        product = left_seq + right_seq[len(shared):]

    closing = None
    if circular:
        shared = _terminal_overlap(product, product, min_overlap, max_overlap)
        # the closing junction is the product's own 3' end against its 5' end
        shared = ""
        limit = min(max_overlap, len(product) // 2)
        for size in range(limit, min_overlap - 1, -1):
            if product[-size:] == product[:size]:
                shared = product[-size:]
                break
        if shared:
            closing = {"overlap_bp": len(shared), "overlap": shared,
                       "overlap_tm_wallace_c": _overlap_tm(shared), "ok": True}
            product = product[:-len(shared)]
        else:
            closing = {"overlap_bp": 0, "overlap": "", "ok": False}
            problems.append(
                "The last fragment does not share an end with the first, so the "
                "product stays linear. A circular plasmid needs that closing "
                "homology too.")

    warnings = []
    for j in junctions:
        if j.get("ok") and j.get("overlap_tm_wallace_c", 0) < 48:
            warnings.append(
                f"{j['from']} -> {j['to']}: overlap Tm is about "
                f"{j['overlap_tm_wallace_c']:.0f} C. Published guidance is to keep "
                f"the overlap above roughly 48 C; lengthen it or shift it into a "
                f"GC-richer stretch.")
        if j.get("ok") and j["overlap_bp"] < GIBSON_RECOMMENDED_OVERLAP:
            warnings.append(
                f"{j['from']} -> {j['to']}: {j['overlap_bp']} bp overlap works in "
                f"principle but 20-40 bp is the usual range.")
    seen = {}
    for j in junctions:
        if j.get("overlap"):
            seen.setdefault(j["overlap"], []).append(f"{j['from']}->{j['to']}")
    for overlap, where in seen.items():
        if len(where) > 1:
            problems.append(
                f"The same overlap sequence is used at {len(where)} junctions "
                f"({', '.join(where)}), so fragments can assemble in more than "
                f"one order.")
    return {
        "method": "Terminal-homology assembly in the order supplied.",
        "reference": GIBSON_REFERENCE,
        "fragments": [{"name": n, "length_bp": len(s)} for n, s in parts],
        "junctions": junctions, "closing_junction": closing,
        "product_length_bp": len(product),
        "product_topology": "circular" if circular and closing and closing["ok"]
                            else "linear",
        "product_sequence": product,
        "blocked": problems, "warnings": warnings,
        "assembles": not problems,
        "limitations": [
            "Exonuclease chew-back, polymerase fill-in and ligation are assumed "
            "to go to completion. Reaction efficiency is not modelled.",
            "Repeats elsewhere in the fragments can pair as well as the intended "
            "ends; only the terminal homology is examined here.",
            "A product that assembles on paper can still give no colonies."],
    }


def design_gibson_primers(fragments: list[dict] | list[tuple],
                          overlap: int = GIBSON_RECOMMENDED_OVERLAP,
                          anneal: int = 20, circular: bool = True) -> dict:
    """Primers that add each neighbour's end as a 5' tail.

    The annealing part is what sets the extension temperature; the tail is
    there for the assembly, not for the PCR, which is why the two Tm values
    are reported separately.
    """
    parts = _as_named(fragments)
    if len(parts) < 2:
        raise ValueError("Primer design for assembly needs at least two fragments.")
    if overlap < GIBSON_MIN_OVERLAP:
        raise ValueError(
            f"An overlap of {overlap} bp is below the {GIBSON_MIN_OVERLAP} bp "
            f"minimum this module will design to.")
    out = []
    for i, (name, seq) in enumerate(parts):
        if len(seq) < anneal:
            raise ValueError(f"{name} is shorter than the {anneal} bp annealing region.")
        before = parts[i - 1][1] if (i > 0 or circular) else ""
        after = parts[(i + 1) % len(parts)][1] if (i + 1 < len(parts) or circular) else ""
        f_tail = before[-overlap:] if before else ""
        r_tail = reverse_complement(after[:overlap]) if after else ""
        f_anneal = seq[:anneal]
        r_anneal = reverse_complement(seq[-anneal:])
        out.append({
            "fragment": name,
            "forward_primer": f_tail + f_anneal,
            "reverse_primer": r_tail + r_anneal,
            "forward_annealing_part": f_anneal,
            "reverse_annealing_part": r_anneal,
            "forward_tail": f_tail, "reverse_tail": r_tail,
            "annealing_tm_wallace_c": _overlap_tm(f_anneal),
            "full_length_tm_wallace_c": _overlap_tm(f_tail + f_anneal),
            "forward_length_nt": len(f_tail + f_anneal),
            "reverse_length_nt": len(r_tail + r_anneal)})
    return {"primers": out, "overlap_bp": overlap, "annealing_bp": anneal,
            "method": "Each primer carries the neighbouring fragment's end as a "
                      "5' tail; the 3' end anneals to its own template.",
            "note": "Set the PCR annealing temperature from the annealing part "
                    "alone. The tail does not bind the template in cycle 1.",
            "limitations": [
                "Tm is the Wallace rule, adequate for choosing a length and not "
                "for a difficult primer. Hairpins and primer dimers are not "
                "screened here -- run the primer-design tab for that.",
                "Long tails make long oligos; above about 60 nt synthesis error "
                "rate starts to matter."]}


def _as_named(fragments) -> list[tuple[str, str]]:
    parts = []
    for i, item in enumerate(fragments, start=1):
        if isinstance(item, Fragment):
            parts.append((item.name, clean_sequence(item.sequence)))
        elif isinstance(item, dict):
            parts.append((item.get("name") or f"fragment{i}",
                          clean_sequence(item["sequence"])))
        elif isinstance(item, (tuple, list)) and len(item) == 2:
            parts.append((str(item[0]), clean_sequence(item[1])))
        else:
            parts.append((f"fragment{i}", clean_sequence(item)))
    return parts


# -------------------------------------------------------------- Golden Gate
GOLDEN_GATE_REFERENCE = (
    "Engler C, Kandzia R, Marillonnet S. A one pot, one step, precision cloning "
    "method with high throughput capability. PLoS ONE 2008;3:e3647.")


def _released_fragments(name: str, sequence: str, rec: dict,
                        circular: bool) -> tuple[list[Fragment], list[str]]:
    """Fragments a type IIS digest leaves that are free of the enzyme's site.

    A piece that still carries the recognition site is dropped: in a one-pot
    reaction it is cut again, which is exactly why the method is one-pot.
    """
    result = digest(sequence, [rec["name"]], circular=circular, name=name)
    notes = []
    keep = []
    for frag in result["fragment_objects"]:
        if site_map(frag.sequence, [rec["name"]]):
            notes.append(f"{name}: a {len(frag.sequence)} bp piece still carries "
                         f"a {rec['name']} site and would be re-cut; dropped.")
            continue
        if frag.left.kind == "blunt" or frag.right.kind == "blunt":
            notes.append(f"{name}: a {len(frag.sequence)} bp piece has a blunt "
                         f"end, so it came from the end of a linear template "
                         f"rather than from a {rec['name']} cut; dropped.")
            continue
        keep.append(frag)
    return keep, notes


def golden_gate_assemble(parts, enzyme_name: str = "BsaI",
                         circular: bool = True) -> dict:
    """One-pot type IIS assembly: cut, read the four-base fusion sites, join.

    `parts` is a list of dicts with `name`, `sequence` and optional `circular`.
    The order they are listed in does not matter -- the overhangs decide the
    order, which is the point of the method.
    """
    rec = enzyme(enzyme_name)
    if rec["kind"] != "type IIS":
        raise ValueError(
            f"{rec['name']} is not a type IIS enzyme. Golden Gate needs one that "
            f"cuts outside its recognition site, such as BsaI, BsmBI, BbsI or SapI.")
    prepared, notes, blocked = [], [], []
    for i, item in enumerate(parts, start=1):
        if isinstance(item, dict):
            name = item.get("name") or f"part{i}"
            seq = clean_sequence(item["sequence"])
            circ = bool(item.get("circular", True))
        else:
            name, seq, circ = f"part{i}", clean_sequence(item), False
        sites = site_map(seq, [rec["name"]], circular=circ)
        if len(sites) < 2:
            blocked.append(
                f"{name} carries {len(sites)} {rec['name']} site(s). A part needs "
                f"two, one on each side of the piece to be released.")
            continue
        if len(sites) > 2:
            notes.append(
                f"{name} carries {len(sites)} {rec['name']} sites. Any site "
                f"inside the part has to be removed first (domestication), or "
                f"the part is cut into pieces you did not design.")
        kept, part_notes = _released_fragments(name, seq, rec, circ)
        notes.extend(part_notes)
        if not kept:
            blocked.append(f"{name}: the digest released nothing with two sticky ends.")
            continue
        kept.sort(key=lambda f: len(f.sequence), reverse=True)
        chosen = kept[0] if len(kept) == 1 else max(kept, key=lambda f: len(f.sequence))
        if len(kept) > 1:
            notes.append(
                f"{name}: {len(kept)} site-free pieces were released; the longest "
                f"({len(chosen.sequence)} bp) was taken as the part. Name the "
                f"piece you mean if that is wrong.")
        chosen.name = name
        prepared.append(chosen)

    fusion = []
    for frag in prepared:
        fusion.append({"part": frag.name, "left": frag.left.top_strand,
                       "right": frag.right.top_strand,
                       "length_bp": len(frag.sequence)})
    overhangs = [f["left"] for f in fusion] + [f["right"] for f in fusion]
    for o in sorted(set(overhangs)):
        if o and o == reverse_complement(o):
            blocked.append(
                f"Fusion site {o} is palindromic, so it anneals to itself and the "
                f"part can go in either orientation. Choose a non-palindromic "
                f"four-base site.")
        if overhangs.count(o) > 2:
            blocked.append(
                f"Fusion site {o} is used {overhangs.count(o)} times. Each junction "
                f"needs its own four bases or the parts assemble in the wrong order.")

    chain, order_notes = _chain_by_overhang(prepared)
    product, topology = "", "not assembled"
    if chain:
        product = chain[0].sequence
        for frag in chain[1:]:
            product += frag.sequence[len(frag.left.top_strand):]
        closes = chain[-1].right.joins(chain[0].left)
        if circular and closes:
            product = product[:-len(chain[-1].right.top_strand)] \
                if chain[-1].right.top_strand else product
            topology = "circular"
        elif circular:
            topology = "linear"
            blocked.append(
                "The last part's right-hand fusion site does not match the first "
                "part's left-hand one, so the assembly does not close into a plasmid.")
        else:
            topology = "linear"
    residual = site_map(product, [rec["name"]]) if product else []
    if residual:
        blocked.append(
            f"The assembled product still contains {len(residual)} {rec['name']} "
            f"site(s), so it is cut again in the same tube. Domesticate the part "
            f"that carries it.")
    return {
        "enzyme": rec["name"], "cut_description": rec["note"],
        "reference": GOLDEN_GATE_REFERENCE,
        "parts": fusion,
        "assembly_order": [f.name for f in chain],
        "product_length_bp": len(product),
        "product_topology": topology,
        "product_sequence": product,
        "assembles": bool(product) and not blocked,
        "blocked": blocked, "notes": notes + order_notes,
        "method": "Type IIS digestion, then joining on the four-base fusion sites.",
        "limitations": [
            "Ligation and the cut/ligate cycling are assumed to go to completion.",
            "Fusion-site ligation fidelity differs between four-base sites; "
            "published fidelity data are not built in, so a set that passes the "
            "uniqueness check here may still mis-ligate at low frequency.",
            "Methylation blocking and star activity are not modelled."],
    }


def _chain_by_overhang(frags: list[Fragment]) -> tuple[list[Fragment], list[str]]:
    """Order fragments so each right end meets the next left end."""
    if not frags:
        return [], []
    notes = []
    remaining = list(frags)
    chain = [remaining.pop(0)]
    progressed = True
    while remaining and progressed:
        progressed = False
        for frag in list(remaining):
            if chain[-1].right.joins(frag.left):
                chain.append(frag)
                remaining.remove(frag)
                progressed = True
                break
            if frag.right.joins(chain[0].left):
                chain.insert(0, frag)
                remaining.remove(frag)
                progressed = True
                break
    if remaining:
        notes.append(
            "Parts left over after ordering: "
            + ", ".join(f.name for f in remaining)
            + ". Their fusion sites do not meet any end in the chain.")
    return chain, notes
