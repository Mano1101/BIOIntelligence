"""Thermodynamic RNA secondary-structure estimates through ViennaRNA.

Ported from the 0.3.x tree. The length cap is deliberate: partition-function work
and memory grow steeply with transcript length, and a desktop machine should
refuse a job it cannot finish rather than freeze on it.
"""
from __future__ import annotations

import math

MIN_LENGTH_NT = 4
MAX_LENGTH_NT = 2000


def _one_record(sequence: str) -> str:
    """Accept a bare sequence or exactly one FASTA record; refuse a multi-FASTA."""
    text = str(sequence).strip()
    if text.startswith(">"):
        lines = text.splitlines()
        if len(lines) < 2 or any(line.lstrip().startswith(">") for line in lines[1:]):
            raise ValueError("Enter one FASTA record only.")
        text = "".join("".join(lines[1:]).split())
    else:
        text = "".join(text.split())
    return text.upper()


def fold_rna(sequence: str, temperature_c: float = 37.0,
             probability_cutoff: float = 0.05) -> dict:
    """Minimum free energy, ensemble and centroid structures for one transcript.

    DNA `T` is read as `U`. Ambiguity codes are refused rather than guessed at,
    because the nearest-neighbour parameters are defined only for A, C, G and U.
    """
    try:
        import RNA
    except ImportError as exc:                              # pragma: no cover
        raise RuntimeError(
            "RNA folding needs ViennaRNA. Install it with "
            "'pip install ViennaRNA' and try again.") from exc

    rna = _one_record(sequence).replace("T", "U")
    if not MIN_LENGTH_NT <= len(rna) <= MAX_LENGTH_NT:
        raise ValueError(
            f"RNA sequence length must be between {MIN_LENGTH_NT} and "
            f"{MAX_LENGTH_NT:,} nt for this desktop analysis; got {len(rna)}.")
    if not set(rna) <= set("ACGU"):
        extra = "".join(sorted(set(rna) - set("ACGU")))
        raise ValueError(
            "RNA folding accepts only unambiguous A, C, G and U bases "
            f"(DNA T is read as U). Unusable: {extra}")

    temperature_c = float(temperature_c)
    probability_cutoff = float(probability_cutoff)
    if not math.isfinite(temperature_c) or not -10.0 <= temperature_c <= 100.0:
        raise ValueError("Folding temperature must be finite and between -10 and 100 °C.")
    if not math.isfinite(probability_cutoff) or not 0.0 <= probability_cutoff <= 1.0:
        raise ValueError("Pair-probability cutoff must be between 0 and 1.")

    model = RNA.md()
    model.temperature = temperature_c
    compound = RNA.fold_compound(rna, model)
    mfe_structure, mfe_kcal_mol = compound.mfe()
    # Rescale the Boltzmann factors around the MFE before the partition function,
    # which is what keeps long transcripts from overflowing.
    compound.exp_params_rescale(mfe_kcal_mol)
    ensemble_structure, ensemble_free_energy = compound.pf()
    centroid_structure, centroid_distance = compound.centroid()

    pairs = [
        {"left_position_1based": int(pair.i),
         "right_position_1based": int(pair.j),
         "probability": round(float(pair.p), 6)}
        for pair in compound.plist_from_probs(probability_cutoff)
    ]
    pairs.sort(key=lambda item: (-item["probability"],
                                item["left_position_1based"],
                                item["right_position_1based"]))

    return {
        "sequence_rna_5_to_3": rna,
        "length_nt": len(rna),
        "temperature_c": temperature_c,
        "mfe_structure_dot_bracket": mfe_structure,
        "mfe_energy_kcal_mol": round(float(mfe_kcal_mol), 3),
        "ensemble_representative_structure_dot_bracket": ensemble_structure,
        "ensemble_free_energy_kcal_mol": round(float(ensemble_free_energy), 3),
        "centroid_structure_dot_bracket": centroid_structure,
        "centroid_distance": round(float(centroid_distance), 3),
        "base_pairs_above_probability_cutoff": pairs,
        "base_pair_probability_cutoff": probability_cutoff,
        "method": (
            f"ViennaRNA {RNA.__version__}; Turner nearest-neighbour thermodynamic "
            f"model at {temperature_c:g} °C; MFE dynamic programming plus "
            "partition-function ensemble, centroid structure and base-pair "
            "probabilities"),
        "limitations": (
            "Predicted secondary structure only; pseudoknots are not modelled. "
            "Results depend on the ViennaRNA parameter set and the temperature, "
            "and omit cellular crowding, ions beyond the model's assumptions, "
            "protein binding, cotranscriptional folding, chemical modification "
            "and transcript-specific experimental constraints. A sequence "
            "occupies an ensemble of structures rather than one: these outputs "
            "are hypotheses, not measured structures or stability assays."),
        "provenance": "local ViennaRNA computation; nothing is sent anywhere",
    }
