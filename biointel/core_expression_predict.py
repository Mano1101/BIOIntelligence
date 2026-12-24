"""Transcript-aware coding-sequence checks and heterologous-expression flags.

Two separate jobs, deliberately kept apart because their standing is different.

1. Transcript to protein. This is arithmetic on the reading frame: whether a
   CDS is a valid CDS, what protein it encodes, and what a variant at a given
   base does to that protein. These answers are exact.

2. Expression flags. These are the things experienced people look at before
   they clone something into E. coli: rare codons, GC extremes, internal
   Shine-Dalgarno-like stretches, cysteine count, hydrophobicity. They are
   flags, not a prediction. Nothing here estimates a yield in mg/L, because a
   sequence does not determine a yield -- the strain, the medium, the
   temperature and the induction do. Any tool that gives you a number from
   sequence alone is guessing, and this one says so instead.
"""
from __future__ import annotations

from .core_molecular_workbench import (CODON_TABLE, clean_sequence,
                                       reverse_complement, translate)

START_CODONS = ("ATG", "GTG", "TTG")
STOP_CODONS = ("TAA", "TAG", "TGA")

#: Codons E. coli reads slowly because their tRNAs are scarce. These are the
#: ones the Rosetta strains supply on pRARE, which is why that strain exists.
ECOLI_RARE_CODONS = {
    "AGA": "Arg", "AGG": "Arg", "CGA": "Arg",
    "ATA": "Ile", "CTA": "Leu", "CCC": "Pro", "GGA": "Gly",
}
ROSETTA_SUPPLIED = ("AGA", "AGG", "ATA", "CTA", "CCC", "GGA")

#: Kyte & Doolittle hydropathy, J Mol Biol 1982;157:105-132.
KD = {"A": 1.8, "R": -4.5, "N": -3.5, "D": -3.5, "C": 2.5, "Q": -3.5,
      "E": -3.5, "G": -0.4, "H": -3.2, "I": 4.5, "L": 3.8, "K": -3.9,
      "M": 1.9, "F": 2.8, "P": -1.6, "S": -0.8, "T": -0.7, "W": -0.9,
      "Y": -1.3, "V": 4.2}

#: Average residue masses, Da.
AA_MASS = {"A": 71.08, "R": 156.19, "N": 114.10, "D": 115.09, "C": 103.14,
           "Q": 128.13, "E": 129.12, "G": 57.05, "H": 137.14, "I": 113.16,
           "L": 113.16, "K": 128.17, "M": 131.19, "F": 147.18, "P": 97.12,
           "S": 87.08, "T": 101.10, "W": 186.21, "Y": 163.18, "V": 99.13}
WATER = 18.02


def check_cds(cds: str, name: str = "CDS") -> dict:
    """Is this a coding sequence, and what does it encode?"""
    seq = clean_sequence(cds)
    problems, notes = [], []
    if len(seq) % 3:
        problems.append(
            f"{len(seq)} bases is not a multiple of three, so there is no whole "
            f"reading frame. {len(seq) % 3} base(s) too many or "
            f"{3 - len(seq) % 3} too few.")
    start = seq[:3]
    if start not in START_CODONS:
        problems.append(
            f"The first codon is {start}, not a start codon. Bacterial genes do "
            f"start at GTG and TTG as well as ATG, but a construct for "
            f"expression normally begins ATG.")
    elif start != "ATG":
        notes.append(f"Starts at {start}. That initiates in bacteria and is read "
                     f"as methionine, but it will not initiate in a eukaryotic "
                     f"expression host.")
    protein = translate(seq[: len(seq) - len(seq) % 3], 0)
    internal = [i + 1 for i, aa in enumerate(protein[:-1]) if aa == "*"]
    if internal:
        problems.append(
            f"Stop codon(s) inside the reading frame at residue(s) "
            f"{', '.join(str(i) for i in internal[:6])}"
            f"{' and more' if len(internal) > 6 else ''}. The protein would end "
            f"at the first one.")
    ends_stopped = seq[-3:] in STOP_CODONS
    if not ends_stopped:
        notes.append("No stop codon at the end. That is correct for a fragment "
                     "meant to carry a C-terminal tag, and wrong for a complete gene.")
    mature = protein.split("*", 1)[0]
    return {
        "name": name, "length_bp": len(seq),
        "codons": len(seq) // 3,
        "start_codon": start, "ends_with_stop": ends_stopped,
        "protein": mature, "protein_length_aa": len(mature),
        "internal_stop_residues": internal,
        "valid_cds": not problems,
        "problems": problems, "notes": notes,
        "method": "Reading-frame arithmetic with the standard genetic code.",
        "limitations": [
            "The standard code only. Mitochondrial, ciliate and selenocysteine "
            "recoding are not applied.",
            "Introns are not spliced: give the CDS, not genomic sequence."],
    }


def variant_consequence(cds: str, position_1based: int, reference: str,
                        alternate: str, name: str = "CDS") -> dict:
    """What a change at one CDS base does to the protein.

    Transcript-aware: the codon is found from the position within the coding
    sequence, so the answer is the consequence on this transcript, not a
    guess from genomic coordinates.
    """
    seq = clean_sequence(cds)
    ref = clean_sequence(reference) if reference else ""
    alt = clean_sequence(alternate) if alternate else ""
    if not 1 <= position_1based <= len(seq):
        raise ValueError(
            f"Position {position_1based} is outside this {len(seq)} bp CDS.")
    i = position_1based - 1
    if ref and seq[i:i + len(ref)] != ref:
        raise ValueError(
            f"The CDS has {seq[i:i + len(ref)]} at position {position_1based}, "
            f"not {ref}. Check the coordinate and the strand.")
    mutated = seq[:i] + alt + seq[i + len(ref):]
    shift = (len(alt) - len(ref)) % 3
    original = translate(seq[: len(seq) - len(seq) % 3], 0).split("*", 1)[0]
    new_protein = translate(mutated[: len(mutated) - len(mutated) % 3], 0)
    new_mature = new_protein.split("*", 1)[0]

    codon_index = i // 3
    if shift:
        kind = "frameshift"
        detail = (f"{len(alt) - len(ref):+d} base(s) shifts the reading frame "
                  f"from codon {codon_index + 1} onward. Everything downstream "
                  f"is read differently and the protein ends at the first stop "
                  f"in the new frame, at residue {len(new_mature) + 1}.")
        hgvs_p = f"p.{original[codon_index] if codon_index < len(original) else '?'}{codon_index + 1}fs"
    else:
        old_codon = seq[codon_index * 3: codon_index * 3 + 3]
        new_codon = mutated[codon_index * 3: codon_index * 3 + 3]
        old_aa = CODON_TABLE.get(old_codon, "X")
        new_aa = CODON_TABLE.get(new_codon, "X")
        if old_aa == new_aa:
            kind = "synonymous"
            detail = (f"{old_codon} to {new_codon} both encode {old_aa}. The "
                      f"protein is unchanged; translation speed and mRNA "
                      f"structure can still differ.")
        elif new_aa == "*":
            kind = "nonsense"
            detail = (f"{old_codon} to {new_codon} introduces a stop at residue "
                      f"{codon_index + 1} of {len(original)}, truncating the "
                      f"protein by {len(original) - codon_index} residues.")
        elif old_aa == "*":
            kind = "stop-loss"
            detail = ("The stop codon is lost, so translation reads through "
                      "into whatever follows.")
        else:
            kind = "missense"
            detail = f"{old_codon} to {new_codon} changes {old_aa} to {new_aa}."
        hgvs_p = (f"p.{old_aa}{codon_index + 1}{new_aa}" if kind != "synonymous"
                  else f"p.{old_aa}{codon_index + 1}=")
    return {
        "name": name, "position_1based": position_1based,
        "reference": ref, "alternate": alt,
        "codon_number": codon_index + 1,
        "consequence": kind, "explanation": detail,
        "hgvs_c": f"c.{position_1based}{ref}>{alt}" if len(ref) == len(alt) == 1
                  else f"c.{position_1based}delins{alt}",
        "hgvs_p": hgvs_p,
        "protein_before": original, "protein_after": new_mature,
        "protein_length_change_aa": len(new_mature) - len(original),
        "method": "Codon-level consequence on the supplied transcript.",
        "limitations": [
            "Consequence on the reading frame only. Splicing, nonsense-mediated "
            "decay, regulatory and structural effects are not assessed.",
            "No pathogenicity call is made. That needs population frequency, "
            "clinical observation and functional data, none of which is here."],
    }


def expression_flags(cds: str, host: str = "E. coli", name: str = "CDS") -> dict:
    """Things to look at before cloning this into an expression host."""
    check = check_cds(cds, name)
    seq = clean_sequence(cds)
    protein = check["protein"]
    codons = [seq[i:i + 3] for i in range(0, len(seq) - len(seq) % 3, 3)]

    rare = [{"codon": c, "amino_acid": ECOLI_RARE_CODONS[c], "codon_number": i + 1}
            for i, c in enumerate(codons) if c in ECOLI_RARE_CODONS]
    runs = _rare_runs(codons)
    gc = 100.0 * (seq.count("G") + seq.count("C")) / len(seq) if seq else 0.0
    gc3 = _gc3(codons)
    cys = protein.count("C")
    gravy = (sum(KD.get(a, 0.0) for a in protein) / len(protein)
             if protein else 0.0)
    mass = sum(AA_MASS.get(a, 0.0) for a in protein) + WATER if protein else 0.0

    flags, good = [], []
    if runs:
        worst = max(runs, key=lambda r: r["length"])
        flags.append({
            "flag": "rare-codon cluster",
            "detail": f"{len(runs)} cluster(s) of consecutive rare codons; the "
                      f"longest is {worst['length']} codons at codon "
                      f"{worst['start_codon']}. Consecutive rare codons stall the "
                      f"ribosome far more than the same codons spread out.",
            "what_to_do": "Express in a strain that supplies these tRNAs "
                          "(Rosetta carries pRARE for AGA, AGG, AUA, CUA, CCC "
                          "and GGA), or recode the cluster."})
    elif rare:
        good.append(f"{len(rare)} rare codon(s), none adjacent.")
    else:
        good.append("No E. coli rare codons.")
    if gc < 35 or gc > 70:
        flags.append({
            "flag": "GC content",
            "detail": f"GC is {gc:.0f}%. Outside roughly 35-70% both synthesis "
                      f"and PCR across the gene get harder.",
            "what_to_do": "If the gene is synthesised, ask for codon "
                          "optimisation toward the host; if amplified, expect to "
                          "need additives."})
    else:
        good.append(f"GC {gc:.0f}%, within the usual range.")
    if cys >= 6:
        flags.append({
            "flag": "cysteine count",
            "detail": f"{cys} cysteines ({100.0 * cys / len(protein):.1f}% of "
                      f"residues). In the E. coli cytoplasm these stay reduced, "
                      f"so a protein that needs disulphides misfolds and goes "
                      f"into inclusion bodies.",
            "what_to_do": "Use a strain with an oxidising cytoplasm (SHuffle, "
                          "Origami) or export to the periplasm with a signal "
                          "peptide."})
    if gravy > 0.5:
        flags.append({
            "flag": "hydrophobic",
            "detail": f"GRAVY is {gravy:+.2f}. Strongly positive usually means "
                      f"membrane-associated, which rarely expresses as a soluble "
                      f"cytoplasmic protein.",
            "what_to_do": "Lower the temperature, use a membrane-protein "
                          "chassis such as C41/C43, or express a soluble domain."})
    sd = _internal_sd(seq)
    if sd:
        flags.append({
            "flag": "internal ribosome binding site",
            "detail": f"{len(sd)} Shine-Dalgarno-like stretch(es) inside the "
                      f"coding sequence, the first at base {sd[0]}. These can "
                      f"start a truncated product in bacteria.",
            "what_to_do": "Only a concern if you see a shorter band on the gel; "
                          "silent changes remove the motif."})
    if len(protein) > 700:
        flags.append({
            "flag": "size",
            "detail": f"{len(protein)} residues ({mass / 1000:.1f} kDa). Large "
                      f"proteins more often need lower induction temperature and "
                      f"longer expression.",
            "what_to_do": "Try 16-20 C overnight induction before giving up on "
                          "the soluble fraction."})
    return {
        "name": name, "host": host,
        "cds_valid": check["valid_cds"], "cds_problems": check["problems"],
        "protein_length_aa": len(protein),
        "molecular_weight_da": round(mass, 1),
        "gc_percent": round(gc, 1), "gc3_percent": round(gc3, 1),
        "rare_codons": rare, "rare_codon_count": len(rare),
        "rare_codon_clusters": runs,
        "cysteines": cys, "gravy": round(gravy, 3),
        "flags": flags, "looks_fine": good,
        "method": ("Sequence features that are known to affect heterologous "
                   "expression, each reported with what it means."),
        "not_predicted": (
            "No yield, titre, solubility fraction or expression level is "
            "predicted. Those depend on strain, medium, temperature, induction "
            "and the protein itself; sequence alone does not determine them, so "
            "no number is given."),
        "limitations": [
            "The rare-codon list is the E. coli set. For another host, supply "
            "that host's codon usage -- these codons are not rare everywhere.",
            "mRNA secondary structure around the start codon, which is one of "
            "the strongest determinants of bacterial expression, is not folded "
            "here.",
            "Flags are independent; they are not combined into a score, because "
            "there is no validated way to weight them."],
    }


def _rare_runs(codons, minimum: int = 2) -> list[dict]:
    runs, start = [], None
    for i, c in enumerate(codons + [""]):
        if c in ECOLI_RARE_CODONS:
            start = i if start is None else start
        elif start is not None:
            if i - start >= minimum:
                runs.append({"start_codon": start + 1, "end_codon": i,
                             "length": i - start,
                             "codons": codons[start:i]})
            start = None
    return runs


def _gc3(codons) -> float:
    third = [c[2] for c in codons if len(c) == 3]
    if not third:
        return 0.0
    return 100.0 * sum(1 for b in third if b in "GC") / len(third)


def _internal_sd(seq: str) -> list[int]:
    """Positions of AGGAGG-like stretches away from the start."""
    found = []
    for i in range(12, len(seq) - 6):
        window = seq[i:i + 6]
        if sum(1 for a, b in zip(window, "AGGAGG") if a == b) >= 5:
            found.append(i + 1)
    return found
