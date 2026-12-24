"""The names people actually type, and the gene symbols they mean.

A lab writes pJNK, cFos, p53 and beta-actin. None of those is an official
gene symbol, so a lookup keyed on symbols returns nothing and the page looks
broken when it is only being literal.

Two kinds of problem, handled separately because they are different:

* A phospho prefix -- pJNK, p-ERK, pAKT. The phosphorylated protein and the
  gene are the same gene. Strip the prefix and say so.
* A name for a protein family or an old name -- JNK is three genes, ERK is
  two, p53 is TP53. One name, sometimes several genes, and the user has to
  pick: choosing one silently would put another gene's pathways on screen.

Nothing here guesses. Every entry is a name in common use with the symbol or
symbols it refers to, and anything not listed is reported as unknown rather
than approximated.
"""
from __future__ import annotations

import re

#: Lab name -> the official symbol(s) it means.
LAB_NAMES: dict[str, dict] = {}


def _name(alias, symbols, note=""):
    LAB_NAMES[alias.lower()] = {"alias": alias, "symbols": list(symbols),
                                "note": note}


# --- families where one lab name covers several genes
_name("JNK", ["MAPK8", "MAPK9", "MAPK10"],
      "JNK is three genes: JNK1 is MAPK8, JNK2 is MAPK9, JNK3 is MAPK10. "
      "Most antibodies sold as anti-JNK see more than one.")
_name("JNK1", ["MAPK8"]); _name("JNK2", ["MAPK9"]); _name("JNK3", ["MAPK10"])
_name("ERK", ["MAPK3", "MAPK1"],
      "ERK1 is MAPK3 and ERK2 is MAPK1. The numbering is the other way round "
      "from what you would expect, which is a common source of error.")
_name("ERK1", ["MAPK3"]); _name("ERK2", ["MAPK1"])
_name("ERK1/2", ["MAPK3", "MAPK1"])
_name("p38", ["MAPK14", "MAPK11", "MAPK12", "MAPK13"],
      "p38-alpha is MAPK14 and is what is usually meant; beta, gamma and "
      "delta are MAPK11, MAPK12 and MAPK13.")
_name("AKT", ["AKT1", "AKT2", "AKT3"], "Three isoforms; AKT1 is the default.")
_name("PKA", ["PRKACA", "PRKACB"]); _name("PKC", ["PRKCA", "PRKCB", "PRKCD"])
_name("AMPK", ["PRKAA1", "PRKAA2"])
_name("NF-kB", ["NFKB1", "RELA"],
      "NF-kappaB is a dimer. The classical one is p50 (NFKB1) with p65 "
      "(RELA); which subunit you mean changes the answer.")
_name("NFkB", ["NFKB1", "RELA"]); _name("NF-kappaB", ["NFKB1", "RELA"])
_name("IKK", ["CHUK", "IKBKB"]); _name("IkB", ["NFKBIA"])
_name("TGF-beta", ["TGFB1", "TGFB2", "TGFB3"])
_name("VEGF", ["VEGFA"]); _name("PDGF", ["PDGFA", "PDGFB"])
_name("Caspase-3", ["CASP3"]); _name("Caspase 3", ["CASP3"])
_name("Caspase-9", ["CASP9"]); _name("Caspase-8", ["CASP8"])
_name("PARP", ["PARP1"]); _name("mTOR", ["MTOR"])
_name("STAT3", ["STAT3"]); _name("Nrf2", ["NFE2L2"])
_name("HIF1a", ["HIF1A"]); _name("HIF-1alpha", ["HIF1A"])

# --- old or informal names for one gene
_name("p53", ["TP53"]); _name("p63", ["TP63"]); _name("p73", ["TP73"])
_name("p21", ["CDKN1A"], "p21 is CDKN1A. p21-activated kinase is PAK1 and is "
                         "a different protein entirely.")
_name("p27", ["CDKN1B"]); _name("p16", ["CDKN2A"]); _name("p15", ["CDKN2B"])
_name("cFos", ["FOS"]); _name("c-Fos", ["FOS"]); _name("c fos", ["FOS"])
_name("cJun", ["JUN"]); _name("c-Jun", ["JUN"])
_name("cMyc", ["MYC"]); _name("c-Myc", ["MYC"])
_name("beta-actin", ["ACTB"]); _name("b-actin", ["ACTB"])
_name("alpha-tubulin", ["TUBA1A"]); _name("beta-tubulin", ["TUBB"])
_name("GAPDH", ["GAPDH"]); _name("Her2", ["ERBB2"]); _name("HER-2", ["ERBB2"])
_name("EGFR", ["EGFR"]); _name("PD-L1", ["CD274"]); _name("PD-1", ["PDCD1"])
_name("CTLA-4", ["CTLA4"]); _name("Ki-67", ["MKI67"]); _name("Ki67", ["MKI67"])
_name("Bcl-2", ["BCL2"]); _name("Bcl-xL", ["BCL2L1"]); _name("Mcl-1", ["MCL1"])
_name("COX-2", ["PTGS2"], "COX-2 is PTGS2. Cytochrome c oxidase subunits are "
                          "also called COX, and are not this.")
_name("COX-1", ["PTGS1"]); _name("iNOS", ["NOS2"]); _name("eNOS", ["NOS3"])
_name("TNF-alpha", ["TNF"]); _name("TNFa", ["TNF"]); _name("IL1b", ["IL1B"])
_name("IL-6", ["IL6"]); _name("IFN-gamma", ["IFNG"])
_name("CD11b", ["ITGAM"]); _name("Iba1", ["AIF1"]); _name("GFAP", ["GFAP"])
_name("NeuN", ["RBFOX3"], "NeuN is the antibody name; the gene is RBFOX3.")
_name("BDNF", ["BDNF"]); _name("AhR", ["AHR"])

#: Prefixes that mean a modified form of the protein, not a different gene.
MODIFIED_FORMS = (
    ("phospho-", "phosphorylated"), ("phospho", "phosphorylated"),
    ("p-", "phosphorylated"), ("p", "phosphorylated"),
    ("ac-", "acetylated"), ("acetyl-", "acetylated"),
    ("ub-", "ubiquitinated"), ("cleaved-", "cleaved"),
    ("cleaved ", "cleaved"), ("total-", "total"), ("total ", "total"),
)


def _normalise(text: str) -> str:
    return re.sub(r"[\s_]+", "", (text or "").strip().lower())


def resolve(query: str) -> dict:
    """What gene or genes a typed name refers to.

    Returns `symbols` (possibly several, possibly empty), the modification if
    the name carried one, and a note explaining anything the user should know
    before trusting the answer.
    """
    raw = (query or "").strip()
    if not raw:
        raise ValueError("Enter a gene or protein name.")

    modification = ""
    stem = raw
    lowered = raw.lower()
    for prefix, meaning in MODIFIED_FORMS:
        if lowered.startswith(prefix) and len(raw) > len(prefix) + 1:
            candidate = raw[len(prefix):]
            # a bare "p" prefix only counts if what follows is itself a name
            if prefix == "p" and _normalise(candidate) not in _lookup_keys():
                continue
            modification = meaning
            stem = candidate
            break

    entry = _find(stem)
    if entry is None:
        return {
            "query": raw, "stem": stem, "modification": modification,
            "symbols": [], "is_lab_name": False,
            "note": "",
        }
    note = entry["note"]
    if modification:
        note = (f"{raw} is the {modification} form of {entry['alias']}. "
                f"A modification is not a different gene, so the gene to look "
                f"up is {' or '.join(entry['symbols'])}. "
                f"Nothing in a pathway or expression database is keyed on the "
                f"modified form."
                + (f" {note}" if note else ""))
    elif len(entry["symbols"]) > 1 and not note:
        note = (f"{entry['alias']} covers {len(entry['symbols'])} genes. "
                f"Pick the one you mean.")
    return {
        "query": raw, "stem": entry["alias"], "modification": modification,
        "symbols": entry["symbols"], "is_lab_name": True,
        "ambiguous": len(entry["symbols"]) > 1,
        "note": note,
    }


_KEYS = None


def _lookup_keys():
    global _KEYS
    if _KEYS is None:
        _KEYS = {_normalise(k) for k in LAB_NAMES}
    return _KEYS


def _find(text: str):
    key = _normalise(text)
    for alias, entry in LAB_NAMES.items():
        if _normalise(alias) == key:
            return entry
    return None


def suggestions(query: str, limit: int = 8) -> list[str]:
    """Names in the list that look like what was typed."""
    key = _normalise(query)
    if len(key) < 2:
        return []
    hits = [e["alias"] for a, e in LAB_NAMES.items()
            if key in _normalise(a) or _normalise(a) in key]
    return sorted(set(hits))[:limit]
