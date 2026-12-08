"""Experimental perturbation validation against model-generated trajectories.

Input CSV schema: time,species,condition,value[,replicate].
Rows are individual measured observations; replicates are retained.
"""
from __future__ import annotations

import csv
import math
from collections import defaultdict


def load_perturbation_observations(path: str) -> dict:
    observations = []
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("CSV needs a header row.")
        headers = {h.strip().lower(): h for h in reader.fieldnames if h}
        required = {"time", "species", "condition", "value"}
        missing = required - set(headers)
        if missing:
            raise ValueError("Missing required CSV columns: " + ", ".join(sorted(missing)))
        for line, row in enumerate(reader, start=2):
            try:
                t = float(row[headers["time"]])
                value = float(row[headers["value"]])
            except (TypeError, ValueError):
                raise ValueError(f"Row {line}: time and value must be numeric.")
            species = (row[headers["species"]] or "").strip()
            condition = (row[headers["condition"]] or "").strip()
            replicate = (row.get(headers.get("replicate", ""), "") or "").strip() if "replicate" in headers else ""
            if not species or not condition:
                raise ValueError(f"Row {line}: species and condition cannot be blank.")
            if not math.isfinite(t) or t < 0 or not math.isfinite(value):
                raise ValueError(f"Row {line}: time must be finite/non-negative and value finite.")
            observations.append({"time": t, "species": species, "condition": condition,
                                 "value": value, "replicate": replicate or "unspecified",
                                 "source_row": line})
    if not observations:
        raise ValueError("CSV contains no observations.")
    return {"observations": observations, "source": path,
            "n_observations": len(observations),
            "conditions": sorted({x["condition"] for x in observations}),
            "species": sorted({x["species"] for x in observations})}


def _metrics(values, predictions):
    import numpy as np
    y = np.asarray(values, dtype=float)
    p = np.asarray(predictions, dtype=float)
    residual = p - y
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    ss_res = float(np.sum(residual ** 2))
    return {"n": int(len(y)), "rmse": float(np.sqrt(np.mean(residual ** 2))),
            "mae": float(np.mean(np.abs(residual))),
            "r_squared": float(1 - ss_res / ss_tot) if ss_tot > 0 else float("nan"),
            "bias": float(np.mean(residual))}


def validate_perturbation_experiment(model, dataset: dict, scenario: dict,
                                     control_condition: str, perturbed_condition: str,
                                     method: str = "LSODA") -> dict:
    """Compare independent measured control/perturbation rows with two model runs."""
    import numpy as np
    from .core_sim import simulate_ode, simulate_perturbation

    obs = dataset.get("observations", [])
    control = (control_condition or "").strip()
    perturbed = (perturbed_condition or "").strip()
    if not control or not perturbed or control == perturbed:
        raise ValueError("Choose two different, non-empty condition labels.")
    conditions = {x["condition"] for x in obs}
    absent = {control, perturbed} - conditions
    if absent:
        raise ValueError("Condition(s) not found in CSV: " + ", ".join(sorted(absent)))
    unknown = {x["species"] for x in obs} - set(model.species)
    if unknown:
        raise ValueError("Measured species absent from ODE model: " + ", ".join(sorted(unknown)))
    max_time = max(float(x["time"]) for x in obs)
    if max_time <= 0:
        raise ValueError("At least one observation time must be greater than zero.")
    base = simulate_ode(model, t_end=max_time, n_points=max(200, min(5000, len(obs) * 5)),
                        method=method)
    pert = simulate_perturbation(
        model, scenario.get("parameter_overrides"), scenario.get("initial_overrides"),
        scenario.get("blocked_reactions"), t_end=max_time,
        n_points=max(200, min(5000, len(obs) * 5)), method=method)
    if not base.success or not pert.success:
        raise RuntimeError("Control or perturbation model simulation failed.")
    base_series = {s: base.series(s) for s in base.species}
    pert_series = {s: pert.series(s) for s in pert.species}

    rows = []
    by_group = defaultdict(lambda: {"observed": [], "predicted": []})
    for item in obs:
        cond = item["condition"]
        if cond not in {control, perturbed}:
            continue
        curve = base_series if cond == control else pert_series
        prediction = float(np.interp(float(item["time"]), base.t, curve[item["species"]]))
        row = {**item, "model_prediction": prediction,
               "residual_model_minus_observed": prediction - float(item["value"]),
               "model_run": "control" if cond == control else "perturbed"}
        rows.append(row)
        key = (cond, item["species"])
        by_group[key]["observed"].append(float(item["value"]))
        by_group[key]["predicted"].append(prediction)

    summaries = []
    for (cond, species), group in sorted(by_group.items()):
        summaries.append({"condition": cond, "species": species,
                          **_metrics(group["observed"], group["predicted"])})
    # Compare observed and predicted perturbation effects on condition means,
    # only for species represented in both conditions.
    means = defaultdict(dict)
    for (cond, species), group in by_group.items():
        means[species][cond] = {
            "observed": float(np.mean(group["observed"])),
            "predicted": float(np.mean(group["predicted"])),
        }
    effects = []
    for species, groups in sorted(means.items()):
        if control not in groups or perturbed not in groups:
            continue
        obs_delta = groups[perturbed]["observed"] - groups[control]["observed"]
        pred_delta = groups[perturbed]["predicted"] - groups[control]["predicted"]
        obs_direction = "increase" if obs_delta > 0 else "decrease" if obs_delta < 0 else "unchanged"
        pred_direction = "increase" if pred_delta > 0 else "decrease" if pred_delta < 0 else "unchanged"
        effects.append({
            "species": species,
            "observed_control_mean": groups[control]["observed"],
            "observed_perturbed_mean": groups[perturbed]["observed"],
            "predicted_control_mean": groups[control]["predicted"],
            "predicted_perturbed_mean": groups[perturbed]["predicted"],
            "observed_effect": obs_delta, "predicted_effect": pred_delta,
            "observed_direction": obs_direction, "predicted_direction": pred_direction,
            "direction_match": obs_direction == pred_direction,
        })
    return {
        "rows": rows, "condition_metrics": summaries, "effects": effects,
        "control_condition": control, "perturbed_condition": perturbed,
        "n_compared_observations": len(rows),
        "scenario": scenario,
        "interpretation": (
            "Exploratory comparison of supplied measurements with two simulations. "
            "Direction agreement is descriptive, not causal validation. Metrics depend on "
            "measurement units, replicate structure, noise, initial conditions and model calibration. "
            "Use independent biological replicates and pre-specified readouts; do not treat "
            "technical replicates as independent biological samples."
        ),
    }


def export_validation_csv(result: dict, path: str) -> None:
    fields = ["time", "species", "condition", "replicate", "value",
              "model_prediction", "residual_model_minus_observed", "model_run", "source_row"]
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(result.get("rows", []))
