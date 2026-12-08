"""Biological-replicate-aware statistics for long-format experimental data.

Technical observations are averaged within biological replicate before inferential
statistics. The resulting biological replicate is the unit of analysis.
"""
from __future__ import annotations

import csv
import math
from collections import defaultdict


REQUIRED = {"group", "biological_replicate", "time", "species", "value"}


def load_replicate_dataset(path: str) -> dict:
    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("CSV needs a header row.")
        headers = {h.strip().lower(): h for h in reader.fieldnames if h}
        missing = REQUIRED - set(headers)
        if missing:
            raise ValueError("Missing required columns: " + ", ".join(sorted(missing)))
        for line, row in enumerate(reader, start=2):
            try:
                time = float(row[headers["time"]])
                value = float(row[headers["value"]])
            except (TypeError, ValueError):
                raise ValueError(f"Row {line}: time and value must be numeric.")
            group = (row[headers["group"]] or "").strip()
            rep = (row[headers["biological_replicate"]] or "").strip()
            species = (row[headers["species"]] or "").strip()
            tech = (row.get(headers.get("technical_replicate", ""), "") or "").strip() if "technical_replicate" in headers else ""
            if not group or not rep or not species:
                raise ValueError(f"Row {line}: group, biological_replicate and species cannot be blank.")
            if not math.isfinite(time) or time < 0 or not math.isfinite(value):
                raise ValueError(f"Row {line}: time must be finite/non-negative and value finite.")
            rows.append({"group": group, "biological_replicate": rep,
                         "technical_replicate": tech or "unspecified",
                         "time": time, "species": species, "value": value,
                         "source_row": line})
    if not rows:
        raise ValueError("CSV contains no observations.")
    return {"rows": rows, "source": path, "n_rows": len(rows),
            "groups": sorted({r["group"] for r in rows}),
            "species": sorted({r["species"] for r in rows}),
            "times": sorted({r["time"] for r in rows})}


def aggregate_technical_replicates(dataset: dict, species: str, time: float) -> dict:
    """Average technical rows within group × biological replicate at one time/species."""
    import numpy as np
    groups = defaultdict(list)
    for row in dataset.get("rows", []):
        if row["species"] == species and float(row["time"]) == float(time):
            groups[(row["group"], row["biological_replicate"])].append(float(row["value"]))
    result = []
    for (group, rep), vals in sorted(groups.items()):
        result.append({"group": group, "biological_replicate": rep,
                       "technical_n": len(vals), "value": float(np.mean(vals)),
                       "technical_sd": float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0})
    if not result:
        raise ValueError("No observations match the selected species and time.")
    return {"biological_observations": result,
            "n_biological": len(result),
            "technical_rows": sum(x["technical_n"] for x in result)}


def _holm_adjust(p_values):
    ordered = sorted(enumerate(p_values), key=lambda x: x[1])
    adjusted = [0.0] * len(p_values)
    running = 0.0
    m = len(p_values)
    for rank, (idx, p) in enumerate(ordered):
        running = max(running, min(1.0, (m - rank) * float(p)))
        adjusted[idx] = running
    return adjusted


def _group_summary(aggregated):
    import numpy as np
    by = defaultdict(list)
    for row in aggregated["biological_observations"]:
        by[row["group"]].append(float(row["value"]))
    summaries = []
    for group, vals in sorted(by.items()):
        a = np.asarray(vals, dtype=float)
        summaries.append({"group": group, "n_biological": int(len(a)),
                          "mean": float(a.mean()),
                          "sd": float(a.std(ddof=1)) if len(a) > 1 else float("nan"),
                          "sem": float(a.std(ddof=1) / np.sqrt(len(a))) if len(a) > 1 else float("nan")})
    return by, summaries


def between_group_analysis(dataset: dict, species: str, time: float,
                           method: str = "welch_anova") -> dict:
    """One-way between-group test using biological replicate means as n."""
    from scipy import stats
    aggregated = aggregate_technical_replicates(dataset, species, time)
    by, summaries = _group_summary(aggregated)
    arrays = [by[g] for g in sorted(by)]
    if len(arrays) < 2:
        raise ValueError("At least two groups are required.")
    if any(len(a) < 2 for a in arrays):
        raise ValueError("Each group needs at least two biological replicates.")
    if method == "welch_anova":
        from statsmodels.stats.oneway import anova_oneway
        test = anova_oneway(arrays, use_var="unequal", welch_correction=True)
        statistic, pvalue = float(test.statistic), float(test.pvalue)
        label = "Welch one-way ANOVA"
    elif method == "one_way_anova":
        test = stats.f_oneway(*arrays)
        statistic, pvalue = float(test.statistic), float(test.pvalue)
        label = "Ordinary one-way ANOVA"
    else:
        raise ValueError("Choose welch_anova or one_way_anova.")
    pairwise = []
    names = sorted(by)
    raw = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = by[names[i]], by[names[j]]
            t = stats.ttest_ind(a, b, equal_var=False)
            pairwise.append({"group_a": names[i], "group_b": names[j],
                             "mean_difference_a_minus_b": float(sum(a)/len(a)-sum(b)/len(b)),
                             "t": float(t.statistic), "p_raw": float(t.pvalue)})
            raw.append(float(t.pvalue))
    adj = _holm_adjust(raw)
    for row, p in zip(pairwise, adj):
        row["p_holm"] = p
    return {"method": label, "species": species, "time": float(time),
            "n_technical_rows": aggregated["technical_rows"],
            "n_biological": aggregated["n_biological"],
            "groups": summaries, "statistic": statistic, "p_value": pvalue,
            "pairwise_welch_holm": pairwise,
            "unit_of_analysis": "biological replicate mean",
            "interpretation": "Technical observations were averaged within biological replicate before testing. "
            "One-way tests assume independent biological replicates. Pairwise Welch tests use Holm correction."}


def paired_group_analysis(dataset: dict, species: str, time: float,
                          group_a: str, group_b: str) -> dict:
    """Paired t-test using biological replicate IDs shared across two conditions."""
    from scipy import stats
    import numpy as np
    agg = aggregate_technical_replicates(dataset, species, time)
    vals = defaultdict(dict)
    for row in agg["biological_observations"]:
        vals[row["biological_replicate"]][row["group"]] = row["value"]
    pairs = [(v[group_a], v[group_b]) for v in vals.values()
             if group_a in v and group_b in v]
    if len(pairs) < 2:
        raise ValueError("At least two matched biological replicate IDs are required.")
    a = np.asarray([x[0] for x in pairs], float)
    b = np.asarray([x[1] for x in pairs], float)
    test = stats.ttest_rel(a, b)
    diff = a - b
    return {"method": "Paired t-test", "species": species, "time": float(time),
            "group_a": group_a, "group_b": group_b, "n_matched_biological": len(pairs),
            "mean_difference_a_minus_b": float(diff.mean()),
            "sd_difference": float(diff.std(ddof=1)), "t": float(test.statistic),
            "p_value": float(test.pvalue),
            "unit_of_analysis": "matched biological replicate",
            "interpretation": "Pairing is based on identical biological_replicate IDs across the two conditions. "
            "Use only when the design genuinely contains matched/repeated biological units."}


def repeated_measures_friedman(dataset: dict, species: str, group: str,
                               times: list[float] | None = None) -> dict:
    """Friedman test across time within the same biological replicates in one group."""
    from scipy import stats
    import numpy as np
    selected = sorted(set(float(t) for t in (times if times is not None else dataset["times"])))
    if len(selected) < 3:
        raise ValueError("Friedman repeated-measures test requires at least three time points.")
    lookup = defaultdict(dict)
    tech = defaultdict(list)
    for row in dataset.get("rows", []):
        if row["species"] == species and row["group"] == group and row["time"] in selected:
            tech[(row["biological_replicate"], float(row["time"]))].append(float(row["value"]))
    for (rep, t), values in tech.items():
        lookup[rep][t] = float(np.mean(values))
    complete = [(rep, lookup[rep]) for rep in sorted(lookup)
                if all(t in lookup[rep] for t in selected)]
    if len(complete) < 2:
        raise ValueError("At least two biological replicates with complete measurements at every selected time are required.")
    arrays = [np.asarray([v[t] for _, v in complete], float) for t in selected]
    test = stats.friedmanchisquare(*arrays)
    return {"method": "Friedman repeated-measures test", "species": species,
            "group": group, "times": selected, "n_biological": len(complete),
            "chi_square": float(test.statistic), "p_value": float(test.pvalue),
            "complete_replicate_ids": [rep for rep, _ in complete],
            "time_means": [{"time": t, "mean": float(np.mean(a)),
                            "sd": float(np.std(a, ddof=1)) if len(a)>1 else float("nan")}
                           for t, a in zip(selected, arrays)],
            "unit_of_analysis": "biological replicate with complete repeated measurements",
            "interpretation": "Friedman is a non-parametric repeated-measures test. It uses only complete biological replicate trajectories."}



def _aggregate_all_times(dataset: dict, species: str):
    import numpy as np
    grouped = defaultdict(list)
    for row in dataset.get("rows", []):
        if row["species"] == species:
            grouped[(row["group"], row["biological_replicate"], float(row["time"]))].append(float(row["value"]))
    return [{"group": g, "biological_replicate": rep, "time": t,
             "value": float(np.mean(vals)), "technical_n": len(vals)}
            for (g, rep, t), vals in sorted(grouped.items())]


def two_way_anova(dataset: dict, species: str) -> dict:
    """Two-way group × time ANOVA on biological-replicate/time means.

    This is appropriate only when rows across time are independent; use the
    mixed-effects option for repeated observations from the same biological unit.
    """
    import pandas as pd
    from statsmodels.formula.api import ols
    from statsmodels.stats.anova import anova_lm
    rows = _aggregate_all_times(dataset, species)
    if len({x["group"] for x in rows}) < 2 or len({x["time"] for x in rows}) < 2:
        raise ValueError("Two-way ANOVA requires at least two groups and two time points.")
    frame = pd.DataFrame(rows)
    table = anova_lm(ols("value ~ C(group) * C(time)", data=frame).fit(), typ=2)
    terms = []
    for term, row in table.iterrows():
        terms.append({"term": str(term), "sum_sq": float(row["sum_sq"]),
                      "df": float(row["df"]), "F": float(row["F"]),
                      "p_value": float(row["PR(>F)"])})
    return {"method": "Two-way ANOVA (group × time)", "species": species,
            "n_biological_timepoints": len(rows), "terms": terms,
            "unit_of_analysis": "biological replicate mean at each time point",
            "interpretation": "This ordinary two-way ANOVA assumes independent observations. "
            "If the same biological replicates are measured repeatedly over time, use the mixed-effects model instead."}


def mixed_effects_group_time(dataset: dict, species: str) -> dict:
    """Random-intercept mixed model for repeated time points nested in group/replicate."""
    import pandas as pd
    import statsmodels.formula.api as smf
    rows = _aggregate_all_times(dataset, species)
    frame = pd.DataFrame(rows)
    if frame.empty or frame["group"].nunique() < 2 or frame["time"].nunique() < 2:
        raise ValueError("Mixed-effects model requires at least two groups and two time points.")
    frame["subject"] = frame["group"].astype(str) + "::" + frame["biological_replicate"].astype(str)
    counts = frame.groupby("subject")["time"].nunique()
    if int((counts >= 2).sum()) < 2:
        raise ValueError("At least two biological replicates must have repeated measurements.")
    model = smf.mixedlm("value ~ C(group) * C(time)", frame, groups=frame["subject"])
    fit = model.fit(reml=False, method="lbfgs", maxiter=500, disp=False)
    fixed = []
    for name, estimate in fit.fe_params.items():
        fixed.append({"term": str(name), "estimate": float(estimate),
                      "se": float(fit.bse_fe[name]), "z": float(fit.tvalues[name]),
                      "p_value": float(fit.pvalues[name])})
    return {"method": "Linear mixed-effects model (random intercept)",
            "species": species, "n_biological_timepoints": len(rows),
            "n_biological_replicates": int(frame["subject"].nunique()),
            "converged": bool(fit.converged), "aic": float(fit.aic),
            "fixed_effects": fixed,
            "unit_of_analysis": "technical-replicate mean within biological replicate and time",
            "interpretation": "Random intercept accounts for repeated observations within each biological replicate. "
            "Model assumptions, convergence, sample size and residual diagnostics still require review."}
