"""Small stoichiometric flux-balance analysis helper using SciPy when installed."""
from __future__ import annotations

def run_fba(stoichiometry: dict, bounds: dict, objective: dict) -> dict:
    """Solve max c·v subject to S·v=0 and reaction bounds.

    `stoichiometry`: metabolite -> reaction -> coefficient; bounds: reaction ->
    [lower, upper]; objective: reaction -> coefficient.
    """
    try:
        import numpy as np
        from scipy.optimize import linprog
    except Exception as exc: raise RuntimeError("FBA requires NumPy and SciPy.") from exc
    reactions=sorted(bounds); metabolites=sorted(stoichiometry)
    if not reactions or not metabolites or not objective: raise ValueError("Model requires reactions, metabolites and an objective.")
    try:
        S=np.array([[float(stoichiometry[m].get(r,0)) for r in reactions] for m in metabolites],dtype=float)
        b=[(float(bounds[r][0]),float(bounds[r][1])) for r in reactions]
        if any(lo>hi for lo,hi in b): raise ValueError("Reaction lower bound exceeds upper bound.")
        c=np.array([-float(objective.get(r,0)) for r in reactions])
    except (TypeError,ValueError,IndexError) as exc: raise ValueError(f"Invalid stoichiometric model: {exc}") from exc
    if not np.isfinite(S).all() or not np.isfinite(c).all(): raise ValueError("Model coefficients must be finite.")
    result=linprog(c,A_eq=S,b_eq=np.zeros(len(metabolites)),bounds=b,method="highs")
    return {"solver":"scipy.optimize.linprog","status":"optimal" if result.success else "not_solved",
        "solver_message":result.message,"objective_value":float(-result.fun) if result.success else None,
        "fluxes":{r:float(v) for r,v in zip(reactions,result.x)} if result.success else {},
        "metabolites":metabolites,"reactions":reactions,
        "limitations":["Results depend entirely on supplied stoichiometry, bounds and objective.","A feasible optimum is not evidence that the biological cell uses this flux state.","No thermodynamic, enzyme-capacity or isotope-tracing constraints are added automatically."]}


def validate_fba_model(stoichiometry: dict, bounds: dict, objective: dict) -> dict:
    """Validate an FBA model before solving; returns explicit structural diagnostics."""
    import math
    errors, warnings = [], []
    reactions = sorted(bounds or {})
    metabolites = sorted(stoichiometry or {})
    if not reactions: errors.append("No reactions/bounds supplied.")
    if not metabolites: errors.append("No metabolites supplied.")
    if not objective: errors.append("No objective coefficients supplied.")
    unknown_objective = sorted(set(objective or {}) - set(reactions))
    if unknown_objective: errors.append("Objective references unknown reactions: " + ", ".join(unknown_objective))
    for reaction, interval in (bounds or {}).items():
        if not isinstance(interval, (list, tuple)) or len(interval) != 2:
            errors.append(f"{reaction}: bounds must be [lower, upper].")
            continue
        try:
            lo, hi = map(float, interval)
            if not (math.isfinite(lo) and math.isfinite(hi)): errors.append(f"{reaction}: bounds must be finite.")
            elif lo > hi: errors.append(f"{reaction}: lower bound exceeds upper bound.")
        except (TypeError, ValueError):
            errors.append(f"{reaction}: bounds must be numeric.")
    for metabolite, row in (stoichiometry or {}).items():
        if not isinstance(row, dict):
            errors.append(f"{metabolite}: stoichiometry row must be a reaction-to-coefficient mapping.")
            continue
        unknown = sorted(set(row) - set(reactions))
        if unknown: errors.append(f"{metabolite}: references unknown reactions: {', '.join(unknown)}")
        for reaction, coefficient in row.items():
            try:
                if not math.isfinite(float(coefficient)): errors.append(f"{metabolite}/{reaction}: coefficient must be finite.")
            except (TypeError, ValueError):
                errors.append(f"{metabolite}/{reaction}: coefficient must be numeric.")
    if not errors:
        participating = {r for row in stoichiometry.values() for r, v in row.items() if float(v) != 0}
        unused = sorted(set(reactions) - participating)
        if unused: warnings.append("Reactions without stoichiometric participation: " + ", ".join(unused))
        zero_objective = [r for r, v in objective.items() if float(v) == 0]
        if zero_objective: warnings.append("Zero-valued objective terms are ignored.")
    return {"valid": not errors, "errors": errors, "warnings": warnings,
            "reaction_count": len(reactions), "metabolite_count": len(metabolites),
            "objective_reactions": sorted(objective or {})}


def flux_variability_analysis(stoichiometry: dict, bounds: dict, objective: dict,
                              fraction_of_optimum: float = 0.9) -> dict:
    """Calculate per-reaction min/max flux while retaining a fraction of optimum.

    This is classical FVA on a user-supplied steady-state model. It does not add
    thermodynamic, enzyme-capacity, gene-regulatory or measured-flux constraints.
    """
    import numpy as np
    from scipy.optimize import linprog
    fraction = float(fraction_of_optimum)
    if not 0 < fraction <= 1:
        raise ValueError("fraction_of_optimum must be > 0 and <= 1.")
    validation = validate_fba_model(stoichiometry, bounds, objective)
    if not validation["valid"]:
        raise ValueError("Invalid FBA model: " + " | ".join(validation["errors"]))
    base = run_fba(stoichiometry, bounds, objective)
    if base["status"] != "optimal":
        return {"status": "not_solved", "base_fba": base, "ranges": {},
                "limitations": ["FVA requires a feasible optimal base solution."]}
    reactions = base["reactions"]
    metabolites = base["metabolites"]
    S = np.array([[float(stoichiometry[m].get(r, 0)) for r in reactions]
                  for m in metabolites], dtype=float)
    c = np.array([float(objective.get(r, 0)) for r in reactions], dtype=float)
    optimum = float(base["objective_value"])
    # For maximisation, retain at least fraction * optimum. Handle negative
    # objectives correctly by using a small tolerance around the requested level.
    target = fraction * optimum if optimum >= 0 else optimum / fraction
    A_ub = np.array([-c]); b_ub = np.array([-target])
    ranges = {}
    for idx, reaction in enumerate(reactions):
        unit = np.zeros(len(reactions)); unit[idx] = 1.0
        lo = linprog(unit, A_eq=S, b_eq=np.zeros(len(metabolites)),
                     A_ub=A_ub, b_ub=b_ub,
                     bounds=[tuple(map(float, bounds[r])) for r in reactions], method="highs")
        hi = linprog(-unit, A_eq=S, b_eq=np.zeros(len(metabolites)),
                     A_ub=A_ub, b_ub=b_ub,
                     bounds=[tuple(map(float, bounds[r])) for r in reactions], method="highs")
        ranges[reaction] = {
            "minimum": float(lo.fun) if lo.success else None,
            "maximum": float(-hi.fun) if hi.success else None,
            "minimum_status": "optimal" if lo.success else str(lo.message),
            "maximum_status": "optimal" if hi.success else str(hi.message)}
    return {"status": "complete", "fraction_of_optimum": fraction,
            "base_objective": optimum, "retained_objective_threshold": target,
            "ranges": ranges,
            "limitations": ["FVA ranges are conditional on the supplied stoichiometry and bounds.",
                            "A flux range is not a measured intracellular flux.",
                            "No thermodynamic, enzyme-capacity, regulatory or isotope constraints are inferred."]}


def reaction_deletion_screen(stoichiometry: dict, bounds: dict, objective: dict,
                             reactions_to_test=None) -> dict:
    """In-silico single-reaction deletion screen; zeroes both flux bounds per deletion."""
    validation = validate_fba_model(stoichiometry, bounds, objective)
    if not validation["valid"]:
        raise ValueError("Invalid FBA model: " + " | ".join(validation["errors"]))
    baseline = run_fba(stoichiometry, bounds, objective)
    if baseline["status"] != "optimal":
        return {"status": "baseline_not_optimal", "baseline": baseline, "deletions": {}}
    targets = sorted(set(reactions_to_test if reactions_to_test is not None else bounds))
    unknown = sorted(set(targets) - set(bounds))
    if unknown:
        raise ValueError("Unknown reactions requested for deletion: " + ", ".join(unknown))
    base_value = float(baseline["objective_value"])
    results = {}
    for reaction in targets:
        changed = dict(bounds)
        changed[reaction] = [0.0, 0.0]
        result = run_fba(stoichiometry, changed, objective)
        value = result["objective_value"] if result["status"] == "optimal" else None
        results[reaction] = {
            "status": result["status"], "objective_value": value,
            "relative_objective_change": (float(value) - base_value) / abs(base_value)
                if value is not None and abs(base_value) > 1e-12 else None,
            "solver_message": result["solver_message"]}
    return {"status": "complete", "baseline_objective": base_value,
            "deletions": results,
            "interpretation": "Reaction deletion is a stoichiometric in-silico screen, not a gene knockout prediction. Gene-protein-reaction rules are not inferred.",
            "limitations": ["Reaction deletion is not equivalent to gene deletion when enzymes are shared or reactions have isoenzymes.",
                            "No gene-protein-reaction associations are inferred.",
                            "No adaptive evolution, regulation, toxicity, growth-coupling or experimental titre is predicted."]}
