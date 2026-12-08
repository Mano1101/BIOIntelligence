"""Reproducible neuroscience results report generation (HTML and Markdown)."""
from __future__ import annotations
from datetime import datetime, timezone
from html import escape
import math


def _fmt(value, digits=4):
    try:
        x=float(value)
        return "NA" if not math.isfinite(x) else f"{x:.{digits}g}"
    except (TypeError,ValueError):
        return escape(str(value))


def build_report(result: dict, source_file: str = "", title: str = "Neuroscience experimental results",
                 objective: str = "", methods: str = "", interpretation: str = "",
                 generated_at: str | None = None) -> dict:
    """Create report strings strictly from supplied metadata and computed measurements."""
    if not result or not result.get("animal_level") or not result.get("group_summary"):
        raise ValueError("A non-empty animal-level result is required.")
    generated_at=generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    animal=result["animal_level"]; summaries=result["group_summary"]
    n_animals=len({r["animal_id"] for r in animal})
    n_groups=len({r["group"] for r in animal})
    n_regions=len({r["brain_region"] for r in animal})
    n_markers=len({r["marker"] for r in animal})
    summary_rows=[]
    for r in summaries:
        summary_rows.append(
            f"<tr><td>{escape(str(r['group']))}</td><td>{escape(str(r['brain_region']))}</td>"
            f"<td>{escape(str(r['marker']))}</td><td>{escape(str(r['metric']))}</td>"
            f"<td>{escape(str(r['unit']))}</td><td>{r['n_animals']}</td>"
            f"<td>{_fmt(r['mean'])}</td><td>{_fmt(r['sd'])}</td><td>{_fmt(r['sem'])}</td></tr>")
    detail_rows=[]
    for r in animal:
        detail_rows.append(
            f"<tr><td>{escape(str(r['animal_id']))}</td><td>{escape(str(r['group']))}</td>"
            f"<td>{escape(str(r.get('sex','')))}</td><td>{escape(str(r['brain_region']))}</td>"
            f"<td>{escape(str(r['marker']))}</td><td>{escape(str(r['metric']))}</td>"
            f"<td>{escape(str(r['unit']))}</td><td>{_fmt(r['animal_mean'])}</td>"
            f"<td>{r['n_image_section_measurements']}</td></tr>")
    def section(label, value):
        return f"<h2>{escape(label)}</h2><p>{escape(value).replace(chr(10),'<br>') if value else '<em>Not provided.</em>'}</p>"
    html_doc=f"""<!doctype html><html><head><meta charset="utf-8"><title>{escape(title)}</title>
<style>
body{{font-family:Arial,sans-serif;max-width:1100px;margin:36px auto;padding:0 24px;color:#202a35;line-height:1.5}}
h1{{font-size:26px}}h2{{margin-top:28px;border-bottom:1px solid #ccd3da;padding-bottom:6px}}
.meta{{color:#596777;font-size:13px}}table{{border-collapse:collapse;width:100%;font-size:13px;margin:12px 0 24px}}
th,td{{border:1px solid #d7dde3;padding:7px;text-align:left}}th{{background:#eef2f6}}
.note{{background:#f4f6f8;padding:14px;border-left:3px solid #64748b}}
</style></head><body><h1>{escape(title)}</h1>
<p class="meta">Generated (UTC): {escape(generated_at)} | Source: {escape(source_file or 'Not supplied')}</p>
<h2>Analysis overview</h2><p>{n_animals} animals; {n_groups} groups; {n_regions} brain regions; {n_markers} markers.
Biological replicate unit: animal.</p>
{section("Objective",objective)}{section("Methods supplied by researcher",methods)}
<h2>Group-level results</h2><p>Values are calculated from animal-level means. SD and SEM are across animals.</p>
<table><thead><tr><th>Group</th><th>Region</th><th>Marker</th><th>Metric</th><th>Unit</th><th>n animals</th><th>Mean</th><th>SD</th><th>SEM</th></tr></thead>
<tbody>{''.join(summary_rows)}</tbody></table>
<h2>Animal-level data</h2><p>Image/section measurements were averaged within each animal and endpoint before group summaries.</p>
<table><thead><tr><th>Animal</th><th>Group</th><th>Sex</th><th>Region</th><th>Marker</th><th>Metric</th><th>Unit</th><th>Animal mean</th><th>Image/section rows</th></tr></thead>
<tbody>{''.join(detail_rows)}</tbody></table>
{section("Researcher interpretation",interpretation)}
<h2>Methodological notes and limitations</h2><div class="note">
<ul><li>Animal is the biological replicate; sections, images and ROIs are nested observations.</li>
<li>Group summaries are descriptive and do not imply statistical significance.</li>
<li>No inferential test is included unless separately reported by the researcher.</li>
<li>Segmentation/ROI masks and marker-positive definitions are user supplied; the software does not automatically identify GFAP, c-Fos, MBP or LFB.</li>
<li>Biological interpretation requires validated acquisition settings, calibration, masks, experimental design and appropriate statistical analysis.</li></ul></div>
</body></html>"""
    md=[f"# {title}","",f"- Generated (UTC): {generated_at}",f"- Source file: {source_file or 'Not supplied'}",
        f"- Animals: {n_animals}",f"- Groups: {n_groups}",f"- Brain regions: {n_regions}",f"- Markers: {n_markers}",
        "- Biological replicate: animal",""]
    for heading,value in (("Objective",objective),("Methods supplied by researcher",methods)):
        md += [f"## {heading}","",value or "Not provided.",""]
    md += ["## Group-level results","",
           "| Group | Region | Marker | Metric | Unit | n animals | Mean | SD | SEM |",
           "|---|---|---|---|---:|---:|---:|---:|---:|"]
    for r in summaries:
        md.append("| "+" | ".join([str(r["group"]),str(r["brain_region"]),str(r["marker"]),
            str(r["metric"]),str(r["unit"]),str(r["n_animals"]),_fmt(r["mean"]),_fmt(r["sd"]),_fmt(r["sem"])])+" |")
    md += ["","## Animal-level data","","| Animal | Group | Sex | Region | Marker | Metric | Unit | Animal mean | Image/section rows |",
           "|---|---|---|---|---|---|---:|---:|---:|"]
    for r in animal:
        md.append("| "+" | ".join([str(r["animal_id"]),str(r["group"]),str(r.get("sex","")),
            str(r["brain_region"]),str(r["marker"]),str(r["metric"]),str(r["unit"]),
            _fmt(r["animal_mean"]),str(r["n_image_section_measurements"])])+" |")
    md += ["", "## Researcher interpretation","",interpretation or "Not provided.","",
           "## Methodological notes and limitations","",
           "- Animal is the biological replicate; sections, images and ROIs are nested observations.",
           "- Group summaries are descriptive and do not imply statistical significance.",
           "- No inferential test is included unless separately reported by the researcher.",
           "- Segmentation/ROI masks and marker-positive definitions are user supplied.",
           "- Biological interpretation requires validated methods and an appropriate statistical plan."]
    return {"html":html_doc,"markdown":"\n".join(md),"generated_at":generated_at,
            "n_animals":n_animals,"n_group_summary_rows":len(summaries),
            "source_file":source_file}


def write_report(path: str, report: dict) -> str:
    ext=path.lower().rsplit(".",1)[-1] if "." in path else ""
    if ext not in {"html","htm","md","markdown"}:
        raise ValueError("Report extension must be .html or .md.")
    content=report["html"] if ext in {"html","htm"} else report["markdown"]
    with open(path,"w",encoding="utf-8",newline="") as fh: fh.write(content)
    return path
