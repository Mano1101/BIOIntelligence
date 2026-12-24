"""Publication-oriented plotting and descriptive comparisons for animal-level neuroscience data."""
from __future__ import annotations
from collections import defaultdict
import math


def available_values(result: dict, field: str) -> list[str]:
    return sorted({str(r.get(field, "")) for r in result.get("animal_level", []) if str(r.get(field, ""))})


def select_animal_values(result: dict, marker: str, metric: str, region: str) -> list[dict]:
    rows=[r.copy() for r in result.get("animal_level", [])
          if r["marker"]==marker and r["metric"]==metric and r["brain_region"]==region]
    if not rows:
        raise ValueError("No animal-level measurements match the selected marker, metric and region.")
    return rows


def summarize_for_plot(rows: list[dict]) -> list[dict]:
    import numpy as np
    by=defaultdict(list)
    units={}
    for r in rows:
        by[str(r["group"])].append(float(r["animal_mean"]))
        units[str(r["group"])]=r["unit"]
    out=[]
    for group, values in sorted(by.items()):
        a=np.asarray(values,dtype=float)
        out.append({"group":group,"n_animals":int(a.size),"mean":float(a.mean()),
                    "sd":float(a.std(ddof=1)) if a.size>1 else float("nan"),
                    "sem":float(a.std(ddof=1)/math.sqrt(a.size)) if a.size>1 else float("nan"),
                    "unit":units[group],"animal_values":[float(v) for v in a]})
    return out


def compare_two_groups(rows: list[dict], group_a: str, group_b: str) -> dict:
    """Exploratory Welch comparison of animal-level means, not nested measurements."""
    from scipy import stats
    import numpy as np
    vals={g:np.asarray([float(r["animal_mean"]) for r in rows if r["group"]==g],dtype=float)
          for g in (group_a,group_b)}
    if group_a==group_b: raise ValueError("Choose two different groups.")
    if min(len(vals[group_a]),len(vals[group_b]))<2:
        raise ValueError("Each group needs at least two animals for a Welch test.")
    test=stats.ttest_ind(vals[group_a],vals[group_b],equal_var=False)
    return {"group_a":group_a,"group_b":group_b,"n_a":len(vals[group_a]),"n_b":len(vals[group_b]),
            "mean_difference_a_minus_b":float(vals[group_a].mean()-vals[group_b].mean()),
            "t_statistic":float(test.statistic),"p_value":float(test.pvalue),
            "method":"Welch two-sample t-test on animal-level means",
            "note":"Exploratory unadjusted comparison; pre-specify contrasts and multiplicity correction."}


def paired_region_comparison(animal_rows: list[dict], marker: str, metric: str,
                             region_a: str, region_b: str) -> dict:
    """Paired region comparison using animals with both region measurements."""
    from scipy import stats
    import numpy as np
    a={r["animal_id"]:float(r["animal_mean"]) for r in animal_rows
       if r["marker"]==marker and r["metric"]==metric and r["brain_region"]==region_a}
    b={r["animal_id"]:float(r["animal_mean"]) for r in animal_rows
       if r["marker"]==marker and r["metric"]==metric and r["brain_region"]==region_b}
    common=sorted(set(a)&set(b))
    if len(common)<2: raise ValueError("At least two animals must have both selected brain regions.")
    x=np.asarray([a[k] for k in common]); y=np.asarray([b[k] for k in common])
    t=stats.ttest_rel(x,y)
    return {"region_a":region_a,"region_b":region_b,"n_paired_animals":len(common),
            "mean_difference_a_minus_b":float(np.mean(x-y)),
            "t_statistic":float(t.statistic),"p_value":float(t.pvalue),
            "paired_animal_ids":common,
            "method":"Paired t-test across matched animal IDs",
            "note":"Exploratory unadjusted comparison; only use when regions are genuinely paired within animal."}
