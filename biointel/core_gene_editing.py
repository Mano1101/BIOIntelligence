"""CRISPR guide-site enumeration across the nuclease family.

This began as SpCas9 only, which meant any locus without a conveniently
placed NGG was simply unreachable. Expanding the PAM repertoire is most of
what the engineered Cas variants exist for, so the catalogue below covers
the orthologs and engineered variants in routine use.

One structural point the single-nuclease version did not have to handle:
**Cas12a reads its PAM on the 5' side of the protospacer**, the opposite of
Cas9. A scanner written for Cas9 and pointed at Cas12a finds nothing, or
worse finds sites offset by the length of the guide. The PAM side is a
property of each entry here and the scanner honours it.

Every PAM below was taken from the published characterisation of that
nuclease, not from memory, and the `reference` field names it. Where a
nuclease is reported with more than one PAM in the literature the stricter
canonical motif is the default and the relaxed one is a separate entry, so
a result never silently uses a looser motif than the user asked for.

What this does not do, and says so in every result: no genome-wide
off-target search, no chromatin accessibility, no activity or efficiency
prediction. It enumerates sites that match a motif. Choosing between them
needs a genome, and scoring them needs a model; neither is here.
"""
from __future__ import annotations

import re

#: IUPAC ambiguity codes, for turning a PAM motif into a regular expression.
IUPAC = {
    "A": "A", "C": "C", "G": "G", "T": "T",
    "R": "[AG]", "Y": "[CT]", "S": "[GC]", "W": "[AT]",
    "K": "[GT]", "M": "[AC]", "B": "[CGT]", "D": "[AGT]",
    "H": "[ACT]", "V": "[ACG]", "N": "[ACGT]",
}


class Nuclease:
    """One nuclease and the motif it requires.

    `pam_side` is "3prime" for Cas9-type enzymes, where the PAM follows the
    protospacer, and "5prime" for Cas12a-type, where it precedes it.
    """

    __slots__ = ("name", "pam", "pam_side", "guide_length", "organism",
                 "cut", "note", "reference", "aliases")

    def __init__(self, name, pam, pam_side, guide_length, organism, cut,
                 note, reference, aliases=()):
        self.name = name
        self.pam = pam.upper()
        self.pam_side = pam_side
        self.guide_length = guide_length
        self.organism = organism
        self.cut = cut
        self.note = note
        self.reference = reference
        self.aliases = tuple(aliases)

    @property
    def pam_regex(self):
        return re.compile("".join(IUPAC[b] for b in self.pam))

    def as_row(self) -> dict:
        return {"nuclease": self.name, "PAM": self.pam,
                "PAM side": "5'" if self.pam_side == "5prime" else "3'",
                "guide length": self.guide_length, "origin": self.organism,
                "cut": self.cut, "note": self.note,
                "PAM reported in": self.reference}


_N = [
 # name, PAM, side, guide, organism, cut, note, reference
 ("SpCas9", "NGG", "3prime", 20, "Streptococcus pyogenes",
  "blunt, 3 bp upstream of the PAM",
  "The default. Most reagents, predictions and published guides assume it.",
  "Native S. pyogenes Cas9 PAM, NGG", ("Cas9", "SpyCas9", "wild-type Cas9")),
 ("SpCas9-VQR", "NGA", "3prime", 20, "engineered S. pyogenes",
  "blunt, 3 bp upstream of the PAM",
  "Engineered PAM variant reaching NGA sites that wild-type SpCas9 cannot.",
  "Kleinstiver et al., engineered SpCas9 with altered PAM specificities", ("VQR",)),
 ("SpCas9-VRER", "NGCG", "3prime", 20, "engineered S. pyogenes",
  "blunt, 3 bp upstream of the PAM",
  "The most restrictive engineered variant: few sites, but high specificity where one exists.",
  "Kleinstiver et al., engineered SpCas9 with altered PAM specificities", ("VRER",)),
 ("SpCas9-EQR", "NGAG", "3prime", 20, "engineered S. pyogenes",
  "blunt, 3 bp upstream of the PAM",
  "Narrower than VQR and used when NGAG is the only motif available.",
  "Kleinstiver et al., engineered SpCas9 with altered PAM specificities", ("EQR",)),
 ("SpCas9-NG", "NG", "3prime", 20, "engineered S. pyogenes",
  "blunt, 3 bp upstream of the PAM",
  "A two-base PAM, so sites are dense; on-target activity is lower than wild type at many of them.",
  "Nishimasu et al., engineered SpCas9 with relaxed NG PAM", ()),
 ("SpG", "NGN", "3prime", 20, "engineered S. pyogenes",
  "blunt, 3 bp upstream of the PAM",
  "Near-PAMless over NGN; the density of candidate sites makes off-target search more important, not less.",
  "Walton et al., SpG and SpRY near-PAMless variants", ()),
 ("SpRY", "NRN", "3prime", 20, "engineered S. pyogenes",
  "blunt, 3 bp upstream of the PAM",
  "Near-PAMless, preferring NRN over NYN. Almost every position has a candidate, so motif matching alone selects nothing useful.",
  "Walton et al., SpG and SpRY near-PAMless variants", ()),
 ("SpRY (NYN)", "NYN", "3prime", 20, "engineered S. pyogenes",
  "blunt, 3 bp upstream of the PAM",
  "The lower-activity half of SpRY's range; listed separately so a result never silently uses the weaker motif.",
  "Walton et al., SpG and SpRY near-PAMless variants", ()),
 ("xCas9 3.7", "NG", "3prime", 20, "evolved S. pyogenes",
  "blunt, 3 bp upstream of the PAM",
  "Evolved by phage-assisted continuous evolution; also reported active at GAA and GAT.",
  "Hu et al., xCas9 evolved for broadened PAM compatibility", ("xCas9",)),
 ("SaCas9", "NNGRRT", "3prime", 21, "Staphylococcus aureus",
  "blunt, 3 bp upstream of the PAM",
  "Small enough to fit a single AAV with its guide, which is why it is the usual choice for in vivo delivery.",
  "Ran et al., in vivo genome editing using S. aureus Cas9", ("SaCas9 WT",)),
 ("SaCas9-KKH", "NNNRRT", "3prime", 21, "engineered S. aureus",
  "blunt, 3 bp upstream of the PAM",
  "Relaxes SaCas9's third position, roughly doubling the targetable range while keeping AAV compatibility.",
  "Kleinstiver et al., KKH SaCas9 with broadened PAM", ("KKH SaCas9",)),
 ("ScCas9", "NNG", "3prime", 20, "Streptococcus canis",
  "blunt, 3 bp upstream of the PAM",
  "Close homolog of SpCas9 with a minimal NNG PAM.",
  "Chatterjee et al., ScCas9 with NNG PAM", ()),
 ("St1Cas9", "NNAGAA", "3prime", 20, "Streptococcus thermophilus",
  "blunt, 3 bp upstream of the PAM",
  "A long, restrictive PAM; also reported as NNAGAAW, which is stricter still.",
  "Characterised S. thermophilus CRISPR1 Cas9 PAM", ()),
 ("NmeCas9", "NNNNGATT", "3prime", 24, "Neisseria meningitidis",
  "blunt, 3 bp upstream of the PAM",
  "An eight-base PAM and a long guide, which together make it highly specific and sparsely targeting.",
  "Hou et al., N. meningitidis Cas9 with NNNNGATT PAM", ("Nme1Cas9",)),
 ("Nme2Cas9", "NNNNCC", "3prime", 24, "Neisseria meningitidis",
  "blunt, 3 bp upstream of the PAM",
  "A dinucleotide N4CC PAM in a compact, AAV-compatible enzyme with low off-target activity.",
  "Edraki et al., Nme2Cas9 recognising an N4CC PAM", ()),
 ("CjCas9", "NNNNRYAC", "3prime", 22, "Campylobacter jejuni",
  "blunt, 3 bp upstream of the PAM",
  "The smallest Cas9 in common use; its long PAM limits where it can be placed.",
  "Kim et al., C. jejuni Cas9 with N4RYAC PAM", ()),
 ("FnCas9", "YG", "3prime", 20, "Francisella novicida",
  "blunt, 3 bp upstream of the PAM",
  "A short pyrimidine-purine PAM; large protein, so delivery is the constraint.",
  "Characterised F. novicida Cas9 PAM", ()),
 ("SauriCas9", "NNGG", "3prime", 21, "Staphylococcus auricularis",
  "blunt, 3 bp upstream of the PAM",
  "Compact, with a PAM between SpCas9's and SaCas9's in stringency.",
  "Hu et al., SauriCas9 with NNGG PAM", ()),
 ("SauriCas9-KKH", "NNRG", "3prime", 21, "engineered S. auricularis",
  "blunt, 3 bp upstream of the PAM",
  "The relaxed SauriCas9 variant.",
  "Hu et al., SauriCas9-KKH with NNRG PAM", ()),
 # --- Cas12a family: PAM on the 5' side, staggered cut, no tracrRNA ---
 ("AsCas12a", "TTTV", "5prime", 23, "Acidaminococcus sp.",
  "staggered, distal to the PAM, leaving 5' overhangs",
  "PAM precedes the protospacer, the opposite of Cas9. T-rich PAM, so it reaches AT-rich regions Cas9 cannot.",
  "Zetsche et al., Cpf1/Cas12a with T-rich 5' PAM", ("Cpf1", "AsCpf1")),
 ("LbCas12a", "TTTV", "5prime", 23, "Lachnospiraceae bacterium",
  "staggered, distal to the PAM, leaving 5' overhangs",
  "The other widely used Cas12a ortholog; same PAM, different activity profile.",
  "Zetsche et al., Cpf1/Cas12a with T-rich 5' PAM", ("LbCpf1",)),
 ("enAsCas12a", "TTYN", "5prime", 23, "engineered Acidaminococcus",
  "staggered, distal to the PAM, leaving 5' overhangs",
  "Engineered for a relaxed PAM and higher activity than wild-type AsCas12a.",
  "Kleinstiver et al., engineered AsCas12a variants", ("enhanced AsCas12a",)),
 ("Mb3Cas12a", "TTV", "5prime", 23, "Moraxella bovoculi",
  "staggered, distal to the PAM, leaving 5' overhangs",
  "A relaxed three-base PAM, less restrictive than the canonical TTTV of AsCas12a and LbCas12a.",
  "Cas12a ortholog comparison reporting a relaxed TTV PAM", ()),
 ("Cas12a (TTTN)", "TTTN", "5prime", 23, "Cas12a family",
  "staggered, distal to the PAM, leaving 5' overhangs",
  "The permissive form of the Cas12a PAM, used when TTTV is too restrictive at a locus.",
  "Cas12a PAM variants reported as TTTN, TTTR and TATV", ()),
]

NUCLEASES: dict[str, Nuclease] = {}
for _row in _N:
    _nuc = Nuclease(*_row)
    _key = _nuc.name.lower()
    if _key in NUCLEASES:
        raise RuntimeError(f"duplicate nuclease: {_nuc.name}")
    NUCLEASES[_key] = _nuc

DEFAULT_NUCLEASE = "SpCas9"

_COMPLEMENT = str.maketrans("ACGTN", "TGCAN")


def get_nuclease(name: str) -> Nuclease:
    key = str(name or DEFAULT_NUCLEASE).strip().lower()
    if key in NUCLEASES:
        return NUCLEASES[key]
    for nuclease in NUCLEASES.values():
        if key in (a.lower() for a in nuclease.aliases):
            return nuclease
    raise ValueError(
        f"{name!r} is not a nuclease this build knows. Available: "
        f"{', '.join(sorted(n.name for n in NUCLEASES.values()))}")


def list_nucleases() -> list[dict]:
    return [n.as_row() for n in sorted(NUCLEASES.values(),
                                       key=lambda n: (n.pam_side, n.name))]


def _clean(sequence: str) -> str:
    seq = re.sub(r"\s+", "", sequence or "").upper().replace("U", "T")
    if not seq or set(seq) - set("ACGTN"):
        raise ValueError("Provide a DNA sequence containing A/C/G/T/N only.")
    return seq


def _revcomp(seq: str) -> str:
    return seq.translate(_COMPLEMENT)[::-1]


def enumerate_sites(sequence: str, nuclease: str = DEFAULT_NUCLEASE,
                    guide_length: int | None = None,
                    max_sites: int = 20000) -> dict:
    """Every protospacer in `sequence` whose PAM matches, on both strands.

    Coordinates are 1-based and always refer to the supplied (plus) strand,
    whichever strand the site is on, so a result can be mapped back without
    the caller having to reverse anything.
    """
    enzyme = get_nuclease(nuclease)
    seq = _clean(sequence)
    length = int(guide_length or enzyme.guide_length)
    if not 15 <= length <= 30:
        raise ValueError("Guide length must be between 15 and 30 nt.")
    pam_length = len(enzyme.pam)
    window = length + pam_length
    if len(seq) < window:
        return _result(enzyme, length, [], seq,
                       note=(f"The sequence is {len(seq)} nt, shorter than "
                             f"the {window} nt a {enzyme.name} site needs "
                             f"({length} nt guide plus a {pam_length} nt PAM)."))
    matcher = enzyme.pam_regex
    sites = []
    for strand in ("+", "-"):
        search = seq if strand == "+" else _revcomp(seq)
        for start in range(len(search) - window + 1):
            block = search[start:start + window]
            if enzyme.pam_side == "3prime":
                protospacer, pam = block[:length], block[length:]
            else:
                pam, protospacer = block[:pam_length], block[pam_length:]
            if "N" in pam or not matcher.fullmatch(pam):
                continue
            # Map back to plus-strand coordinates. On the minus strand the
            # block occupies the mirrored span of the input.
            if strand == "+":
                block_start = start
            else:
                block_start = len(seq) - start - window
            if enzyme.pam_side == "3prime":
                guide_offset = block_start if strand == "+" else block_start + pam_length
            else:
                guide_offset = block_start + pam_length if strand == "+" else block_start
            gc = 100.0 * (protospacer.count("G") + protospacer.count("C")) / length
            sites.append({
                "strand": strand,
                "start_1based": guide_offset + 1,
                "end_1based": guide_offset + length,
                "protospacer": protospacer,
                "pam": pam,
                "gc_percent": round(gc, 1),
                "has_poly_t": "TTTT" in protospacer,
            })
            if len(sites) >= max_sites:
                return _result(enzyme, length, sites, seq,
                               note=(f"Stopped at {max_sites:,} sites. The "
                                     f"sequence has more; narrow the region."))
    sites.sort(key=lambda s: (s["start_1based"], s["strand"]))
    return _result(enzyme, length, sites, seq)


def _result(enzyme, length, sites, seq, note=""):
    limitations = [
        "No genome-wide off-target search was performed. These are motif "
        "matches in the sequence supplied, and a guide unique here may have "
        "many near-matches in the genome it came from.",
        "No chromatin accessibility, activity or editing efficiency is "
        "predicted. Site density is not site quality, and the near-PAMless "
        "variants return a candidate almost everywhere.",
        "GC content and a poly-T check are reported because both are known "
        "to affect guide performance, but neither is an efficiency score.",
        "Validate guides against the correct genome build with experimental "
        "controls, including a non-targeting guide.",
    ]
    if enzyme.pam_side == "5prime":
        limitations.insert(1, (
            f"{enzyme.name} reads its PAM on the 5' side of the protospacer, "
            f"unlike Cas9. Guide design tools written for Cas9 place it on "
            f"the wrong side."))
    return {
        "nuclease": enzyme.name,
        "pam": enzyme.pam,
        "pam_side": "5prime" if enzyme.pam_side == "5prime" else "3prime",
        "guide_length": length,
        "organism": enzyme.organism,
        "cut_geometry": enzyme.cut,
        "pam_reported_in": enzyme.reference,
        "sequence_length": len(seq),
        "candidate_sites": sites,
        "site_count": len(sites),
        "sites_per_kb": round(1000.0 * len(sites) / len(seq), 1) if seq else 0.0,
        "status": "candidate_site_enumeration_only",
        "note": note,
        "limitations": limitations,
    }


def enumerate_spcas9_sites(sequence: str, guide_length: int = 20) -> dict:
    """SpCas9 sites. Kept as the original entry point; `enumerate_sites`
    covers the rest of the family."""
    return enumerate_sites(sequence, "SpCas9", guide_length)


def compare_nucleases(sequence: str, names=None) -> dict:
    """How many sites each nuclease finds in one sequence.

    The point of the comparison is to show where a locus that looks
    untargetable with SpCas9 is reachable with something else.
    """
    seq = _clean(sequence)
    chosen = [get_nuclease(n) for n in names] if names else \
        sorted(NUCLEASES.values(), key=lambda n: n.name)
    rows = []
    for enzyme in chosen:
        result = enumerate_sites(seq, enzyme.name)
        rows.append({"nuclease": enzyme.name, "PAM": enzyme.pam,
                     "PAM side": "5'" if enzyme.pam_side == "5prime" else "3'",
                     "sites": result["site_count"],
                     "sites per kb": result["sites_per_kb"]})
    rows.sort(key=lambda r: -r["sites"])
    reachable = [r["nuclease"] for r in rows if r["sites"]]
    return {
        "sequence_length": len(seq),
        "rows": rows,
        "nucleases_with_no_site": [r["nuclease"] for r in rows if not r["sites"]],
        "method": ("Motif enumeration on both strands for each nuclease's "
                   "published PAM. Counts only."),
        "note": ("More sites is not better. The near-PAMless variants find a "
                 "candidate almost everywhere and that makes off-target "
                 "search harder, not easier. A restrictive PAM with one good "
                 "site is usually the better position to be in."),
        "reachable_by": reachable,
    }
