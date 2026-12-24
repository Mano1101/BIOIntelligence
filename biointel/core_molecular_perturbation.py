"""Molecular perturbation scenario adapter for BIOINTELLIGENCE.

This module translates an explicitly user-mapped molecular intervention into
existing ODE model overrides. It does not infer biochemical mappings or kinetics.
"""
from __future__ import annotations

PERTURBATION_TYPES = (
    "Gene knockout",
    "Gene knockdown",
    "Gene overexpression",
    "Receptor activation",
    "Receptor inhibition",
    "Phosphorylation increase",
    "Phosphorylation decrease",
)

MAPPING_KINDS = {
    "Gene knockout": ("reaction_block",),
    "Gene knockdown": ("parameter_scale", "species_initial_scale"),
    "Gene overexpression": ("parameter_scale", "species_initial_scale"),
    "Receptor activation": ("parameter_set", "species_initial_set"),
    "Receptor inhibition": ("parameter_set", "species_initial_set", "reaction_block"),
    "Phosphorylation increase": ("parameter_scale", "species_initial_scale", "parameter_set"),
    "Phosphorylation decrease": ("parameter_scale", "species_initial_scale", "parameter_set"),
}


def build_molecular_perturbation(model, biological_target: str, perturbation_type: str,
                                 mapping_kind: str, mapped_element: str,
                                 magnitude: float = 1.0) -> dict:
    """Return explicit model intervention dictionaries from a user-supplied mapping.

    magnitude is a multiplier for *_scale mappings and an absolute value for
    *_set mappings. reaction_block ignores magnitude.
    """
    import math
    target = (biological_target or "").strip()
    element = (mapped_element or "").strip()
    if not target:
        raise ValueError("Enter the biological target (gene, receptor or protein).")
    if perturbation_type not in MAPPING_KINDS:
        raise ValueError("Choose a supported perturbation type.")
    if mapping_kind not in MAPPING_KINDS[perturbation_type]:
        allowed = ", ".join(MAPPING_KINDS[perturbation_type])
        raise ValueError(f"{perturbation_type} requires one of these mappings: {allowed}.")
    if not element:
        raise ValueError("Choose the exact model element to map to the biological target.")
    try:
        value = float(magnitude)
    except (TypeError, ValueError) as exc:
        raise ValueError("Perturbation magnitude must be numeric.") from exc
    if not math.isfinite(value) or value < 0:
        raise ValueError("Perturbation magnitude must be finite and non-negative.")

    params, initial, blocked = {}, {}, []
    if mapping_kind.startswith("parameter_"):
        if element not in model.parameters:
            raise ValueError(f"'{element}' is not a parameter in the loaded ODE model.")
        baseline = float(model.parameters[element])
        new_value = baseline * value if mapping_kind == "parameter_scale" else value
        params[element] = new_value
    elif mapping_kind.startswith("species_initial_"):
        if element not in model.species:
            raise ValueError(f"'{element}' is not a species in the loaded ODE model.")
        baseline = float(model.species[element])
        new_value = baseline * value if mapping_kind == "species_initial_scale" else value
        initial[element] = new_value
    elif mapping_kind == "reaction_block":
        names = {r.name for r in model.reactions}
        if element not in names:
            raise ValueError(f"'{element}' is not a reaction in the loaded ODE model.")
        blocked.append(element)
        baseline, new_value = None, 0.0
    else:
        raise ValueError("Unsupported model mapping.")

    return {
        "biological_target": target,
        "perturbation_type": perturbation_type,
        "mapping_kind": mapping_kind,
        "mapped_element": element,
        "magnitude": value,
        "baseline_model_value": baseline,
        "perturbed_model_value": new_value,
        "parameter_overrides": params,
        "initial_overrides": initial,
        "blocked_reactions": blocked,
        "interpretation": (
            "Model-generated scenario only. The biological target-to-model mapping and "
            "intervention magnitude were supplied by the user; they are not inferred or "
            "validated by BIOINTELLIGENCE. A reaction block is not equivalent to a gene "
            "knockout unless the model explicitly represents that gene's complete function."
        ),
    }


def compare_molecular_perturbation(model, readout: str, biological_target: str,
                                   perturbation_type: str, mapping_kind: str,
                                   mapped_element: str, magnitude: float = 1.0,
                                   t_end: float = 200.0, n_points: int = 400,
                                   method: str = "LSODA") -> dict:
    """Build and run one molecularly labelled, explicitly mapped ODE scenario."""
    from .core_sim import compare_perturbation
    scenario = build_molecular_perturbation(
        model, biological_target, perturbation_type, mapping_kind, mapped_element, magnitude
    )
    result = compare_perturbation(
        model, readout,
        parameter_overrides=scenario["parameter_overrides"],
        initial_overrides=scenario["initial_overrides"],
        blocked_reactions=scenario["blocked_reactions"],
        t_end=t_end, n_points=n_points, method=method,
    )
    result["molecular_scenario"] = scenario
    result["interpretation"] = scenario["interpretation"] + " " + result["interpretation"]
    return result
