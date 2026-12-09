"""Advanced experimental design, power and reproducible allocation."""
from __future__ import annotations

import math
import random


def sample_size_ttest(effect_size: float, alpha: float = 0.05,
                      power: float = 0.8, ratio: float = 1.0) -> dict:
    """Sample size for two independent groups, reported per group.

    The arithmetic lives in core_stats.sample_size_ttest; this adds the
    reporting shape the Experimental Design page uses. There was a second
    copy of the same statsmodels call here, which is one copy too many.
    """
    from . import core_stats
    if not math.isfinite(effect_size) or effect_size <= 0:
        raise ValueError("Effect size must be positive and finite.")
    if not 0 < alpha < 1 or not 0 < power < 1 or ratio <= 0:
        raise ValueError("alpha and power must be between 0 and 1; ratio must be positive.")
    n1 = core_stats.sample_size_ttest(effect_size, power=power, alpha=alpha,
                                      ratio=ratio)
    n2 = n1 * ratio
    return {"method": "Independent two-sample t-test", "effect_size_d": effect_size,
            "alpha": alpha, "target_power": power, "ratio_group2_to_group1": ratio,
            "n_group1_exact": float(n1), "n_group2_exact": float(n2),
            "n_group1": math.ceil(n1), "n_group2": math.ceil(n2),
            "assumptions": "Two independent groups, continuous outcome, common pooled SD, two-sided test."}


def sample_size_paired_t(effect_size_dz: float, alpha: float = 0.05,
                         power: float = 0.8) -> dict:
    from statsmodels.stats.power import TTestPower
    if not math.isfinite(effect_size_dz) or effect_size_dz <= 0:
        raise ValueError("Paired effect size dz must be positive and finite.")
    if not 0 < alpha < 1 or not 0 < power < 1:
        raise ValueError("alpha and power must be between 0 and 1.")
    n = TTestPower().solve_power(effect_size=effect_size_dz, alpha=alpha,
                                 power=power, alternative="two-sided")
    return {"method": "Paired t-test", "effect_size_dz": effect_size_dz,
            "alpha": alpha, "target_power": power, "n_pairs_exact": float(n),
            "n_pairs": math.ceil(n),
            "assumptions": "Matched pairs, continuous paired differences, two-sided test."}


def sample_size_factorial(cohen_f: float, groups: int = 4,
                          alpha: float = 0.05, power: float = 0.8) -> dict:
    from statsmodels.stats.power import FTestAnovaPower
    if not math.isfinite(cohen_f) or cohen_f <= 0:
        raise ValueError("Cohen's f must be positive and finite.")
    if groups < 2 or not 0 < alpha < 1 or not 0 < power < 1:
        raise ValueError("Groups must be >=2; alpha and power must be between 0 and 1.")
    total = FTestAnovaPower().solve_power(effect_size=cohen_f, nobs=None,
                                          alpha=alpha, power=power, k_groups=groups)
    per_group = math.ceil(total / groups)
    return {"method": "Balanced one-way ANOVA approximation for factorial design",
            "cohen_f": cohen_f, "groups": groups, "alpha": alpha,
            "target_power": power, "total_n_exact": float(total),
            "per_cell": per_group, "total_n_balanced": per_group * groups,
            "assumptions": "This estimates omnibus between-cell effect only. It does not separately power main effects or interaction; use a dedicated factorial contrast/pilot simulation for those."}


def attrition_adjustment(n: int, attrition_percent: float) -> dict:
    if n < 1 or not math.isfinite(attrition_percent) or not 0 <= attrition_percent < 100:
        raise ValueError("n must be >=1 and attrition must be between 0 and <100%.")
    adjusted = math.ceil(n / (1 - attrition_percent / 100))
    return {"required_evaluable": n, "attrition_percent": attrition_percent,
            "recruit_or_enrol": adjusted}


def factorial_2x2(factor_a: str, levels_a: list[str],
                  factor_b: str, levels_b: list[str]) -> dict:
    a, b = (factor_a or "").strip(), (factor_b or "").strip()
    la = [str(x).strip() for x in levels_a]
    lb = [str(x).strip() for x in levels_b]
    if not a or not b or a == b or len(la) < 2 or len(lb) < 2:
        raise ValueError("Provide two distinct factor names and at least two levels for each.")
    if any(not x for x in la + lb) or len(set(la)) != len(la) or len(set(lb)) != len(lb):
        raise ValueError("Factor levels must be non-empty and unique within each factor.")
    cells = [{"group_id": f"G{i+1}", a: av, b: bv}
             for i, (av, bv) in enumerate((x, y) for x in la for y in lb)]
    return {"factor_a": a, "levels_a": la, "factor_b": b, "levels_b": lb,
            "n_cells": len(cells), "cells": cells}


def randomize_subjects(subjects: list[dict], group_labels: list[str], seed: int = 17,
                       stratify_by: list[str] | None = None,
                       allocation_unit: str = "animal") -> dict:
    """Balanced seeded allocation by stratum; optionally randomize whole cages."""
    if not subjects or len(group_labels) < 2 or len(set(group_labels)) != len(group_labels):
        raise ValueError("Provide subjects and at least two unique group labels.")
    if allocation_unit not in {"animal", "cage"}:
        raise ValueError("allocation_unit must be 'animal' or 'cage'.")
    stratify_by = list(stratify_by or [])
    allowed = {"sex", "litter_id"}
    if set(stratify_by) - allowed:
        raise ValueError("Stratification supports sex and litter_id.")
    ids = [str(x.get("animal_id", "")).strip() for x in subjects]
    if any(not x for x in ids) or len(set(ids)) != len(ids):
        raise ValueError("Each subject needs a unique, non-empty animal_id.")
    rng = random.Random(int(seed))
    units = {}
    for subject in subjects:
        if allocation_unit == "cage":
            cage = str(subject.get("cage_id", "")).strip()
            if not cage:
                raise ValueError("Cage-level allocation requires cage_id for every subject.")
            units.setdefault(cage, []).append(subject)
        else:
            units[str(subject["animal_id"])] = [subject]
    # Cage allocation requires cages not to cross stratification strata.
    buckets = {}
    for unit_id, members in units.items():
        signatures = []
        for key in stratify_by:
            vals = {str(m.get(key, "")).strip() for m in members}
            if len(vals) != 1:
                raise ValueError(f"All members of a cage must share {key} for cage-level stratification.")
            signatures.append(next(iter(vals)))
        bucket = tuple(signatures)
        buckets.setdefault(bucket, []).append((unit_id, members))
    assignments = []
    for bucket, items in sorted(buckets.items(), key=lambda x: str(x[0])):
        rng.shuffle(items)
        counts = {g: 0 for g in group_labels}
        # Greedy balance by subject count, so cage-size differences are considered.
        for unit_id, members in items:
            group = min(group_labels, key=lambda g: (counts[g], group_labels.index(g)))
            for member in members:
                assignments.append({**member, "assigned_group": group,
                                    "allocation_unit": unit_id,
                                    "stratum": "|".join(bucket) if bucket else "all"})
                counts[group] += 1
    # For animal-level randomization within strata, greedy balancing can produce
    # near-perfect balance but preserve deterministic reproducibility.
    assignments.sort(key=lambda x: str(x["animal_id"]))
    summary = {}
    for g in group_labels:
        members = [x for x in assignments if x["assigned_group"] == g]
        summary[g] = {"n_animals": len(members),
                      "sex_counts": {sex: sum(1 for x in members if str(x.get("sex","")) == sex)
                                     for sex in sorted({str(x.get("sex","")) for x in assignments})}}
    return {"seed": int(seed), "allocation_unit": allocation_unit,
            "stratify_by": stratify_by, "assignments": assignments,
            "group_summary": summary,
            "interpretation": "Reproducible allocation based on supplied subject metadata. Review cage/litter dependence and ensure the allocation unit matches the experimental unit."}


def export_allocation_csv(result: dict, path: str) -> None:
    import csv
    rows = result.get("assignments", [])
    if not rows:
        raise ValueError("No allocations to export.")
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
