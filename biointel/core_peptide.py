"""Peptides: what you need before you order one, and after it arrives.

Protein Analysis already gives molecular weight, pI and hydropathy for a
sequence. None of that is what decides whether a peptide can be made, what
will go wrong on the bench, or whether the vial that arrived is the peptide
that was ordered. That is what this module is for.

Nothing here predicts activity, affinity or whether a peptide will work. It
reports mass arithmetic, which is exact, and the known liabilities of
particular residue pairs, which are chemistry and come with their reason.
"""
from __future__ import annotations

import re

#: Monoisotopic residue masses, Da. The mass of the residue in the chain,
#: so a peptide's mass is the sum of these plus one water.
MONOISOTOPIC = {
    "G": 57.02146, "A": 71.03711, "S": 87.03203, "P": 97.05276,
    "V": 99.06841, "T": 101.04768, "C": 103.00919, "L": 113.08406,
    "I": 113.08406, "N": 114.04293, "D": 115.02694, "Q": 128.05858,
    "K": 128.09496, "E": 129.04259, "M": 131.04049, "H": 137.05891,
    "F": 147.06841, "R": 156.10111, "Y": 163.06333, "W": 186.07931,
}
AVERAGE = {
    "G": 57.0519, "A": 71.0788, "S": 87.0782, "P": 97.1167, "V": 99.1326,
    "T": 101.1051, "C": 103.1388, "L": 113.1594, "I": 113.1594,
    "N": 114.1038, "D": 115.0886, "Q": 128.1307, "K": 128.1741,
    "E": 129.1155, "M": 131.1926, "H": 137.1411, "F": 147.1766,
    "R": 156.1875, "Y": 163.1760, "W": 186.2132,
}
WATER_MONO, WATER_AVG = 18.010565, 18.01528
PROTON = 1.007276

#: Terminal modifications, with the mass they add. Only the ones whose
#: formula is unambiguous are listed; a dye or a linker has to come from the
#: supplier's own certificate, because vendors differ on what they count.
TERMINAL_MODIFICATIONS = {
    "free": {"mass": 0.0, "where": "both",
             "note": "Unmodified: free amine at the N terminus, free acid at "
                     "the C terminus."},
    "acetyl": {"mass": 42.010565, "where": "N",
               "note": "N-terminal acetylation removes the positive charge at "
                       "that end and blocks aminopeptidases."},
    "amide": {"mass": -0.984016, "where": "C",
              "note": "C-terminal amidation removes the negative charge and "
                      "matches many natural peptides, which are amidated in "
                      "vivo."},
    "pyroglutamate": {"mass": -17.026549, "where": "N",
                      "note": "An N-terminal Gln cyclises to pyroglutamate on "
                              "its own, losing ammonia. It is often not a "
                              "choice but something that happened."},
}

#: Pairs that form aspartimide during Fmoc synthesis, worst first.
ASPARTIMIDE_PRONE = ("DG", "DN", "DS", "DR", "DT", "DC")
#: Pairs that deamidate in solution, Asn-Gly worst.
DEAMIDATION_PRONE = ("NG", "NS", "NT", "NA", "QG")
#: Pairs that isomerise, Asp-Gly worst.
ISOMERISATION_PRONE = ("DG", "DS")
#: Residues that oxidise.
OXIDISES = {"M": "methionine sulphoxide, +16 Da",
            "W": "oxidised tryptophan, +16 and +32 Da",
            "C": "disulphide or sulphonic acid"}
#: Residues that make a stretch aggregate on the resin.
BETA_FORMERS = set("VILYFWTQAM")

#: pKa values used for the charge curve. These are the common set for peptide
#: calculations; different tables differ by a few tenths and move a computed
#: pI by a similar amount.
PKA = {"C_term": 3.65, "N_term": 8.2, "D": 3.9, "E": 4.07, "C": 8.18,
       "Y": 10.46, "H": 6.04, "K": 10.54, "R": 12.48}


def clean(sequence: str) -> str:
    seq = re.sub(r"[^A-Za-z]", "", str(sequence or "")).upper()
    if not seq:
        raise ValueError("Enter a peptide sequence.")
    unknown = sorted(set(seq) - set(MONOISOTOPIC))
    if unknown:
        raise ValueError(
            f"{''.join(unknown)} is not a standard amino acid. This module "
            f"works on the twenty standard residues; a non-natural residue "
            f"has to come with its own mass from the supplier.")
    return seq


def _modification(name: str, end: str):
    key = (name or "free").strip().lower()
    if key not in TERMINAL_MODIFICATIONS:
        raise ValueError(
            f"{name!r} is not a listed terminal modification. Known: "
            f"{', '.join(sorted(TERMINAL_MODIFICATIONS))}.")
    record = TERMINAL_MODIFICATIONS[key]
    if record["where"] not in (end, "both"):
        raise ValueError(
            f"{key} is a {record['where']}-terminal modification; it cannot go "
            f"on the {end} terminus.")
    return key, record


#: Each disulphide bond removes two hydrogens.
DISULPHIDE_MASS = -2.015650


def masses(sequence: str, n_term: str = "free", c_term: str = "free",
           disulphides: int = 0) -> dict:
    """Monoisotopic and average mass, and the ions a mass spectrum will show.

    This is the number to check a certificate of analysis against. If the
    observed mass does not match, the vial does not hold what the label says,
    whatever else is true.
    """
    seq = clean(sequence)
    n_key, n_mod = _modification(n_term, "N")
    c_key, c_mod = _modification(c_term, "C")
    cysteines = seq.count("C")
    if disulphides < 0:
        raise ValueError("A peptide cannot have a negative number of bonds.")
    if disulphides * 2 > cysteines:
        raise ValueError(
            f"{disulphides} disulphide(s) need {disulphides * 2} cysteines and "
            f"this peptide has {cysteines}.")
    extra = n_mod["mass"] + c_mod["mass"] + disulphides * DISULPHIDE_MASS
    mono = sum(MONOISOTOPIC[a] for a in seq) + WATER_MONO + extra
    avg = sum(AVERAGE[a] for a in seq) + WATER_AVG + extra
    charges = []
    basic = seq.count("K") + seq.count("R") + seq.count("H") + (
        0 if n_key == "acetyl" else 1)
    for z in range(1, max(2, min(basic, 5)) + 1):
        charges.append({"charge": z, "m_over_z": round((mono + z * PROTON) / z, 4)})
    return {
        "sequence": seq, "length": len(seq),
        "n_terminus": n_key, "c_terminus": c_key,
        "disulphides": disulphides, "cysteines": cysteines,
        "free_thiols": cysteines - disulphides * 2,
        "monoisotopic_mass_da": round(mono, 4),
        "average_mass_da": round(avg, 3),
        "modification_mass_da": round(extra, 5),
        "expected_ions": charges,
        "which_to_use": (
            "Compare the monoisotopic mass with a high-resolution instrument "
            "(Orbitrap, TOF) and the average mass with a low-resolution one. "
            "Mixing them up is a common reason a correct peptide looks wrong."),
        "method": "Residue masses summed, plus one water, plus the terminal "
                  "modifications.",
        "limitations": [
            "Standard residues only. A non-natural residue, a dye or a linker "
            "adds a mass this module does not know; take it from the "
            "supplier's certificate.",
            "Isotope distribution is not modelled, so for a peptide above "
            "about 3 kDa the monoisotopic peak is not the tallest one.",
            "A matching mass says the formula is right. It does not say the "
            "sequence is right: two sequences with the same composition weigh "
            "the same, and a disulphide tells you nothing about which "
            "cysteines are joined -- every pairing has the same mass."],
    }


def charge_at(sequence: str, ph: float, n_term: str = "free",
              c_term: str = "free") -> float:
    """Net charge at a given pH, Henderson-Hasselbalch on each ionisable group."""
    seq = clean(sequence)
    n_key = _modification(n_term, "N")[0]
    c_key = _modification(c_term, "C")[0]
    positive = 0.0
    if n_key not in ("acetyl", "pyroglutamate"):
        positive += 1 / (1 + 10 ** (ph - PKA["N_term"]))
    for residue, pka in (("K", PKA["K"]), ("R", PKA["R"]), ("H", PKA["H"])):
        positive += seq.count(residue) / (1 + 10 ** (ph - pka))
    negative = 0.0
    if c_key != "amide":
        negative += 1 / (1 + 10 ** (PKA["C_term"] - ph))
    for residue, pka in (("D", PKA["D"]), ("E", PKA["E"]),
                         ("C", PKA["C"]), ("Y", PKA["Y"])):
        negative += seq.count(residue) / (1 + 10 ** (pka - ph))
    return positive - negative


def isoelectric_point(sequence: str, n_term: str = "free",
                      c_term: str = "free") -> float:
    low, high = 0.0, 14.0
    for _ in range(100):
        mid = (low + high) / 2
        if charge_at(sequence, mid, n_term, c_term) > 0:
            low = mid
        else:
            high = mid
    return round((low + high) / 2, 2)


def solubility_guidance(sequence: str, n_term: str = "free",
                        c_term: str = "free") -> dict:
    """Which solvent to try first, from charge and hydrophobicity.

    This is the rule of thumb every peptide supplier prints, not a prediction.
    It gets the first attempt right most of the time and is wrong often enough
    that you dissolve a test aliquot, never the whole vial.
    """
    seq = clean(sequence)
    net = charge_at(seq, 7.0, n_term, c_term)
    charged = sum(seq.count(a) for a in "DEKRH")
    hydrophobic = sum(seq.count(a) for a in "AVLIMFWYC")
    fraction_charged = charged / len(seq)
    fraction_hydrophobic = hydrophobic / len(seq)

    if net > 0.5:
        first = ("Water. If it resists, add a little dilute acetic acid "
                 "(0.1%) — a basic peptide dissolves in acid.")
    elif net < -0.5:
        first = ("Water. If it resists, add a little dilute ammonium "
                 "hydroxide or ammonium bicarbonate — an acidic peptide "
                 "dissolves in base.")
    else:
        first = ("Near-neutral net charge, which is the hardest case. Try a "
                 "small volume of DMSO or DMF first, then dilute into buffer "
                 "slowly and watch for cloudiness.")
    warnings = []
    if fraction_hydrophobic > 0.5:
        warnings.append(
            f"{fraction_hydrophobic:.0%} hydrophobic residues. Expect it to be "
            f"hard to dissolve and to stick to plastic; use glass or "
            f"low-binding tubes and make the stock in organic solvent.")
    if fraction_charged < 0.1:
        warnings.append(
            f"Only {fraction_charged:.0%} charged residues, so there is little "
            f"to keep it in water.")
    if "C" in seq:
        warnings.append(
            "Contains cysteine, which oxidises in solution. Degas the buffer "
            "or add a reducing agent, and do not store it dissolved in air.")
    return {
        "net_charge_at_pH7": round(net, 2),
        "isoelectric_point": isoelectric_point(seq, n_term, c_term),
        "charged_fraction": round(fraction_charged, 3),
        "hydrophobic_fraction": round(fraction_hydrophobic, 3),
        "try_first": first, "warnings": warnings,
        "method": "Net charge from Henderson-Hasselbalch, plus composition.",
        "limitations": [
            "A rule of thumb, not a measurement. Dissolve a weighed test "
            "aliquot before committing the vial.",
            "pI from a standard pKa table. Tables differ, and a computed pI "
            "within half a unit of 7 should be treated as 'near neutral' "
            "rather than as a number.",
            "Says nothing about whether the peptide stays dissolved: "
            "aggregation over hours is not modelled."],
    }


def synthesis_report(sequence: str) -> dict:
    """What will make this hard to synthesise, and what to do about it."""
    seq = clean(sequence)
    problems, notes = [], []

    if len(seq) > 50:
        problems.append({
            "issue": "length",
            "detail": f"{len(seq)} residues. Above about 50, stepwise Fmoc "
                      f"synthesis loses yield to accumulated deletion "
                      f"sequences — at 99% per coupling, 50 couplings leave "
                      f"{0.99 ** len(seq):.0%} of the full-length product.",
            "what_to_do": "Ask about native chemical ligation of two "
                          "fragments, or recombinant expression."})
    elif len(seq) > 30:
        notes.append(
            f"{len(seq)} residues: routine, but expect lower crude purity than "
            f"a short peptide.")

    for pair in ASPARTIMIDE_PRONE:
        for match in re.finditer(f"(?={pair})", seq):
            problems.append({
                "issue": "aspartimide",
                "detail": f"{pair} at position {match.start() + 1}. Aspartic "
                          f"acid followed by this residue cyclises to "
                          f"aspartimide during repeated piperidine "
                          f"treatment, which then opens to a mixture "
                          f"including the beta-aspartyl peptide and the "
                          f"D-isomer.",
                "what_to_do": "Ask the supplier to use a backbone-protected "
                              "Asp building block (Dmb or Hmb) at this "
                              "position."})
            break

    runs = _beta_runs(seq)
    if runs:
        worst = max(runs, key=lambda r: r["length"])
        problems.append({
            "issue": "aggregation on the resin",
            "detail": f"{len(runs)} stretch(es) of beta-sheet-forming "
                      f"residues; the longest is {worst['length']} residues at "
                      f"position {worst['start']} ({worst['residues']}). These "
                      f"are the 'difficult sequences': the growing chain "
                      f"folds back on itself and the next coupling fails.",
            "what_to_do": "Pseudoproline dipeptides, a lower resin loading, or "
                          "elevated-temperature coupling. Say it is a "
                          "difficult sequence when you order."})

    cysteines = seq.count("C")
    if cysteines >= 2:
        pairings = _double_factorial(cysteines - 1) if cysteines % 2 == 0 else None
        problems.append({
            "issue": "disulphides",
            "detail": (f"{cysteines} cysteines"
                       + (f", which can pair {pairings} different ways"
                          if pairings else ", an odd number, so one is left "
                          "unpaired")
                       + ". Air oxidation gives a mixture, and the mixture has "
                       "one mass."),
            "what_to_do": "Specify the pairing you want and ask for "
                          "orthogonal protection (Trt/Acm/tBu), or order it "
                          "reduced and fold it yourself with a defined redox "
                          "buffer."})
    elif cysteines == 1:
        notes.append("One cysteine: free thiol, useful for maleimide coupling, "
                     "and it will dimerise if left in air.")

    arginines = seq.count("R")
    if arginines >= 4:
        notes.append(f"{arginines} arginines. Pbf deprotection is slow and the "
                     f"cleavage will need longer with good scavengers.")
    if seq.startswith("Q"):
        notes.append("Starts with glutamine, which cyclises to pyroglutamate "
                     "and loses 17 Da. Order it as pyroGlu deliberately, or "
                     "expect the mass to drift.")
    if "PP" in seq or "P" * 3 in seq:
        notes.append("Consecutive prolines couple slowly; double coupling is "
                     "usual there.")

    difficulty = ("routine" if not problems else
                  "difficult" if len(problems) <= 2 else "very difficult")
    return {
        "sequence": seq, "length": len(seq),
        "difficulty": difficulty,
        "problems": problems, "notes": notes,
        "theoretical_crude_yield_at_99_percent_coupling":
            f"{0.99 ** max(len(seq) - 1, 0):.0%}",
        "method": "Known liabilities of particular residues and residue pairs "
                  "in Fmoc solid-phase synthesis.",
        "limitations": [
            "A checklist, not a yield prediction. A supplier's chemistry, "
            "resin and scale matter more than the sequence for anything that "
            "is not on this list.",
            "The crude-yield figure assumes a fixed 99% per coupling, which "
            "is an illustration of how length compounds, not a measurement of "
            "this peptide.",
            "Non-natural residues, cyclisation and labels are not assessed."],
    }


def stability_report(sequence: str) -> dict:
    """What degrades, where, and what it does to the mass."""
    seq = clean(sequence)
    found = []
    for motif in DEAMIDATION_PRONE:
        for match in re.finditer(f"(?={motif})", seq):
            found.append({
                "liability": "deamidation", "motif": motif,
                "position": match.start() + 1,
                "mass_change_da": +0.984,
                "detail": f"{motif} deamidates in solution, fastest at "
                          f"neutral-to-basic pH. Asn-Gly is the quickest "
                          f"because the backbone can reach round.",
                "what_to_do": "Store lyophilised, reconstitute cold, keep the "
                              "working buffer slightly acidic."})
    for motif in ISOMERISATION_PRONE:
        for match in re.finditer(f"(?={motif})", seq):
            found.append({
                "liability": "isomerisation", "motif": motif,
                "position": match.start() + 1, "mass_change_da": 0.0,
                "detail": f"{motif} isomerises to the beta-aspartyl form. The "
                          f"mass does not change, so a mass spectrum will not "
                          f"see it — only the retention time moves.",
                "what_to_do": "Watch for a shoulder on the HPLC trace over time."})
    for residue, what in OXIDISES.items():
        for match in re.finditer(residue, seq):
            found.append({
                "liability": "oxidation", "motif": residue,
                "position": match.start() + 1,
                "mass_change_da": 16.0 if residue in "MW" else None,
                "detail": f"{residue} oxidises to {what}.",
                "what_to_do": "Degas buffers, avoid metal ions, store under "
                              "nitrogen or with a reducing agent."})
    protease = []
    for name, residues in (("trypsin", "KR"), ("chymotrypsin", "FYW")):
        sites = [m.start() + 1 for m in re.finditer(f"[{residues}]", seq[:-1])]
        if sites:
            protease.append({"enzyme": name, "cuts_after": sites,
                             "note": f"{len(sites)} site(s). In serum or in a "
                                     f"cell culture this is where it goes "
                                     f"first."})
    suggestions = []
    if protease:
        suggestions.append(
            "For anything applied to cells or animals: N-terminal acetylation "
            "and C-terminal amidation block the exopeptidases, and a D-amino "
            "acid or an N-methyl at the cleaved bond blocks the endopeptidase.")
    return {
        "sequence": seq, "liabilities": found, "liability_count": len(found),
        "protease_sites": protease, "suggestions": suggestions,
        "method": "Sequence motifs with known degradation chemistry.",
        "limitations": [
            "Motifs only. Rate depends on pH, temperature, buffer and "
            "neighbouring structure, none of which is here, so this says what "
            "can happen and not how fast.",
            "Protease sites are the cleavage specificity of the enzyme. "
            "Whether a site is reachable in a folded or cyclic peptide is a "
            "different question.",
            "No half-life is given, because a sequence does not determine one."],
    }


def peptide_report(sequence: str, n_term: str = "free",
                   c_term: str = "free", disulphides: int = 0) -> dict:
    """Everything above, for one peptide, in one call."""
    return {
        "mass": masses(sequence, n_term, c_term, disulphides),
        "solubility": solubility_guidance(sequence, n_term, c_term),
        "synthesis": synthesis_report(sequence),
        "stability": stability_report(sequence),
        "not_assessed": (
            "Activity, binding, cell permeability, immunogenicity and "
            "half-life. None of them follows from a sequence, and nothing "
            "here estimates them."),
    }


def _beta_runs(seq: str, minimum: int = 5) -> list[dict]:
    runs, start = [], None
    for i, residue in enumerate(seq + " "):
        if residue in BETA_FORMERS:
            start = i if start is None else start
        elif start is not None:
            if i - start >= minimum:
                runs.append({"start": start + 1, "end": i,
                             "length": i - start,
                             "residues": seq[start:i]})
            start = None
    return runs


def _double_factorial(n: int) -> int:
    result = 1
    while n > 1:
        result *= n
        n -= 2
    return result
