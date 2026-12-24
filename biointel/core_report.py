"""Assemble a traceable report from what a project has actually recorded.

This reads the project database and writes it out; it runs no analysis and
draws no conclusion. Every analysis row carries the provenance string the
module recorded at the time - which database, which version, which date - so
a reader can tell where a number came from.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path


def build_project_report(project) -> dict:
    """Collect everything the project has stored into one dictionary."""
    counts = project.counts()
    sequences = [{"id": r["id"], "name": r["name"], "kind": r["kind"],
                  "description": r["description"] or "",
                  "length": len(r["sequence"] or ""), "source": r["source"] or "",
                  "added_at": r["added_at"]}
                 for r in project.sequences()]
    analyses = []
    for r in project.analyses(limit=100000):
        try:
            params = json.loads(r["params_json"] or "{}")
        except (TypeError, ValueError):
            params = {}
        try:
            result = json.loads(r["result_json"] or "{}")
        except (TypeError, ValueError):
            result = {}
        analyses.append({"id": r["id"], "module": r["module"], "title": r["title"],
                         "subject": r["subject"] or "", "parameters": params,
                         "result": result, "provenance": r["provenance"] or "",
                         "created_at": r["created_at"]})
    files = [{"path": r["path"], "kind": r["kind"] or "", "created_at": r["created_at"]}
             for r in project.files()]
    return {
        "report_type": "project_analysis_summary",
        "project": {"name": project.name, "database": str(project.path),
                    "results_folder": project.results_dir},
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "counts": counts,
        "sequences": sequences,
        "analyses": analyses,
        "files": files,
        "interpretation": "This report compiles records saved in the local project "
                          "database. It creates no new analysis and draws no "
                          "biological conclusion.",
        "limitations": [
            "Source files are referenced by path, not embedded; move the results "
            "folder with the report if you share it.",
            "Each analysis keeps the limitations its own module recorded. Those "
            "limitations still apply here.",
            "Generating a report implies no scientific review or validation.",
        ],
    }


def report_markdown(report: dict) -> str:
    """Render the report as Markdown."""
    p = report["project"]
    c = report["counts"]
    out = [f"# {p['name']} — project report", "",
           f"Generated {report['generated_at']}  ",
           f"Database `{p['database']}`  ",
           f"Results folder `{p['results_folder']}`", "",
           f"**{c.get('sequences', 0)} sequences · {c.get('analyses', 0)} analyses · "
           f"{c.get('files', 0)} saved files**", ""]

    if report["sequences"]:
        out += ["## Sequences", "",
                "| Name | Type | Length | Source | Added |", "|---|---|---|---|---|"]
        for s in report["sequences"]:
            out.append(f"| {s['name']} | {s['kind']} | {s['length']} | "
                       f"{s['source']} | {s['added_at']} |")
        out.append("")

    if report["analyses"]:
        out += ["## Analyses", ""]
        for a in report["analyses"]:
            out.append(f"### {a['title']}")
            out.append("")
            out.append(f"- Module: {a['module']}")
            if a["subject"]:
                out.append(f"- Subject: {a['subject']}")
            out.append(f"- Run: {a['created_at']}")
            if a["provenance"]:
                out.append(f"- Provenance: {a['provenance']}")
            if a["parameters"]:
                out.append(f"- Parameters: `{json.dumps(a['parameters'], default=str)[:400]}`")
            res = a["result"]
            if isinstance(res, dict):
                for key in ("method", "limitations", "interpretation"):
                    if res.get(key):
                        value = res[key]
                        if isinstance(value, list):
                            value = " ".join(str(v) for v in value)
                        out.append(f"- {key.capitalize()}: {value}")
            out.append("")

    if report["files"]:
        out += ["## Saved files", "", "| File | Kind | Saved |", "|---|---|---|"]
        for f in report["files"]:
            out.append(f"| {Path(f['path']).name} | {f['kind']} | {f['created_at']} |")
        out.append("")

    out += ["## Limitations of this report", ""]
    out += [f"- {line}" for line in report["limitations"]]
    out += ["", f"_{report['interpretation']}_", ""]
    return "\n".join(out)
