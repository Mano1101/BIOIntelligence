"""Workflows: analysis steps joined into a graph, run, recorded and shared.

This is the engine behind the Workflows page and the eight methods of
catalogue section 11.1. Each part answers one of them:

- DAG workflow engine: :class:`Workflow` holds steps and the data each one
  takes from another; :meth:`Workflow.validate` refuses unknown operations,
  missing inputs and cycles, and :meth:`Workflow.order` gives a run order.
- Execution (queue, pause/resume, cancel, retry): :class:`Runner` runs the
  steps whose inputs are ready, can be paused between steps, cancelled, and
  retries a failed step as many times as the step allows.
- Resource scheduling: every operation declares the processor threads and
  memory it needs; the runner starts steps in parallel only while they fit
  the budget the user set.
- Analysis manifest: :func:`build_manifest` writes what ran, with which
  settings, on which files (with their SHA-256), with which software.
- Provenance graph & re-run: :func:`provenance_graph` turns a manifest into
  entities and activities in the W3C PROV vocabulary; :func:`rerun` runs a
  manifest again, reusing every step whose inputs and settings are unchanged.
- Reproducibility bundle: :func:`write_bundle` zips the workflow, manifest,
  provenance, outputs, environment and, if asked, the input files.
- FAIR / RO-Crate export: :func:`write_ro_crate` writes an RO-Crate 1.1
  folder whose ro-crate-metadata.json describes every file and every step.
- Templates & workflow history: :class:`TemplateStore` and
  :class:`RunHistory`.

The operations are the application's own calculations (core_stats) and
ordinary table handling. Nothing here runs arbitrary code from a workflow
file: a step names an operation from :data:`OPERATIONS` and nothing else.

Two honest limits. A step that is already running cannot be stopped in the
middle -- Python threads cannot be killed safely -- so cancel and pause take
effect between steps, and the page says so. And the memory a step will use
is an estimate from its input sizes, not a measurement.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import platform
import re
import shutil
import sys
import threading
import time
import zipfile
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from .version import APP_VERSION

MANIFEST_SCHEMA = "biointelligence-analysis-manifest/1"
WORKFLOW_SCHEMA = "biointelligence-workflow/1"
RO_CRATE_CONTEXT = "https://w3id.org/ro/crate/1.1/context"
RO_CRATE_SPEC = "https://w3id.org/ro/crate/1.1"

# Step states, in the order a step usually passes through them.
QUEUED, WAITING, RUNNING, DONE, CACHED, FAILED, CANCELLED, SKIPPED = (
    "queued", "waiting for resources", "running", "done", "reused",
    "failed", "cancelled", "skipped")
FINISHED_OK = {DONE, CACHED}
FINAL = {DONE, CACHED, FAILED, CANCELLED, SKIPPED}


class WorkflowError(ValueError):
    """A workflow that cannot run, with the reason in words."""


# --------------------------------------------------------------------------
# Operations
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Param:
    key: str
    kind: str            # "text", "number", "integer", "choice", "path"
    default: object = ""
    help: str = ""
    choices: tuple = ()


@dataclass(frozen=True)
class Operation:
    name: str
    title: str
    description: str
    func: Callable
    params: tuple = ()
    n_inputs: int = 1            # tables taken from earlier steps
    cpu: int = 1                 # processor threads it may use
    memory_factor: float = 3.0   # estimated memory as a multiple of its input
    version: str = "1"
    reads_file: str = ""         # the parameter that names an input file
    writes_file: str = ""        # the parameter that names an output file

    def defaults(self) -> dict:
        return {p.key: p.default for p in self.params}


def _numeric(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]


def _columns(text: str, df: pd.DataFrame) -> list[str]:
    wanted = [c.strip() for c in str(text or "").split(",") if c.strip()]
    if not wanted:
        return _numeric(df)
    missing = [c for c in wanted if c not in df.columns]
    if missing:
        raise WorkflowError(f"no column called {', '.join(missing)}; "
                            f"the table has {', '.join(map(str, df.columns[:12]))}")
    return wanted


def op_read_table(inputs, path: str, separator: str = "auto",
                  index_column: str = ""):
    path = str(path or "").strip()
    if not path:
        raise WorkflowError("choose a file to read")
    if not os.path.isfile(path):
        raise WorkflowError(f"the file {path} does not exist")
    sep = {"auto": None, "comma": ",", "tab": "\t", "semicolon": ";"}.get(
        separator, separator or None)
    df = pd.read_csv(path, sep=sep, engine="python" if sep is None else "c")
    if index_column:
        if index_column not in df.columns:
            raise WorkflowError(f"no column called {index_column} to use as row names")
        df = df.set_index(index_column)
    return df


_COMPARE = {
    ">": lambda s, v: s > v, ">=": lambda s, v: s >= v,
    "<": lambda s, v: s < v, "<=": lambda s, v: s <= v,
    "==": lambda s, v: s == v, "!=": lambda s, v: s != v,
}


def op_filter_rows(inputs, column: str, operator: str = ">", value: str = "0"):
    df = inputs[0]
    if column not in df.columns:
        raise WorkflowError(f"no column called {column}")
    series = df[column]
    if operator == "contains":
        mask = series.astype(str).str.contains(str(value), regex=False, na=False)
    elif operator in _COMPARE:
        target: object = value
        if pd.api.types.is_numeric_dtype(series):
            try:
                target = float(value)
            except ValueError:
                raise WorkflowError(f"{column} holds numbers; {value!r} is not one")
        mask = _COMPARE[operator](series, target)
    else:
        raise WorkflowError(f"unknown comparison {operator}")
    return df[mask.fillna(False)]


def op_select_columns(inputs, columns: str):
    df = inputs[0]
    return df[_columns(columns, df)]


def op_log_transform(inputs, columns: str = "", base: str = "2",
                     pseudocount: float = 1.0):
    df = inputs[0].copy()
    cols = _columns(columns, df)
    values = df[cols].astype(float) + float(pseudocount)
    if (values <= 0).any().any():
        raise WorkflowError("log of zero or a negative number: raise the pseudocount")
    log = {"2": np.log2, "10": np.log10, "e": np.log}.get(str(base))
    if log is None:
        raise WorkflowError(f"unknown log base {base}")
    df[cols] = log(values)
    return df


def op_normalise_counts(inputs, method: str = "Median of ratios"):
    from . import core_stats
    df = inputs[0]
    cols = _numeric(df)
    if len(cols) < 2:
        raise WorkflowError("a count table needs at least two sample columns")
    out = df.copy()
    out[cols] = core_stats.normalise_counts(df[cols].to_numpy(float), method)
    return out


def op_compare_groups(inputs, value_column: str, group_column: str,
                      test: str = "Auto"):
    from . import core_stats
    df = inputs[0]
    for c in (value_column, group_column):
        if c not in df.columns:
            raise WorkflowError(f"no column called {c}")
    labels = [str(x) for x in pd.unique(df[group_column].dropna())]
    if len(labels) < 2:
        raise WorkflowError(f"{group_column} has fewer than two groups")
    groups = [df.loc[df[group_column].astype(str) == lab, value_column]
              .astype(float).tolist() for lab in labels]
    result = core_stats.compare_groups(groups, labels, test=test)
    rows = [{"group": g["label"], "n": g["n"], "mean": g["mean"], "sd": g["sd"],
             "median": g["median"], "test": result["test"],
             "statistic": result["statistic"], "p": result["p"],
             "note": result["note"]} for g in result["groups"]]
    return pd.DataFrame(rows)


def op_differential_expression(inputs, sample_groups: str, group_a: str,
                               group_b: str, normalisation: str = "Median of ratios",
                               test: str = "Welch's t-test", min_count: int = 10):
    from . import core_stats
    df = inputs[0]
    cols = _numeric(df)
    labels = [s.strip() for s in str(sample_groups).split(",") if s.strip()]
    if len(labels) != len(cols):
        raise WorkflowError(f"give one group per sample column: {len(cols)} columns "
                            f"({', '.join(map(str, cols))}), {len(labels)} groups")
    result = core_stats.differential_expression(
        df[cols].to_numpy(float), [str(i) for i in df.index], labels,
        group_a, group_b, normalisation=normalisation, test=test,
        min_count=int(min_count))
    return pd.DataFrame(result.table()).set_index("gene")


def op_pca(inputs, n_components: int = 2):
    from . import core_stats
    df = inputs[0]
    cols = _numeric(df)
    out = core_stats.pca(df[cols].to_numpy(float), int(n_components))
    scores = pd.DataFrame(out["scores"], index=cols,
                          columns=[f"PC{i + 1} ({v:.1f}%)" for i, v in
                                   enumerate(out["explained"])])
    scores.index.name = "sample"
    return scores


def op_merge_tables(inputs, on: str = "", how: str = "inner"):
    left, right = inputs
    if how not in ("inner", "left", "right", "outer"):
        raise WorkflowError(f"unknown join {how}")
    if on:
        for side, df in (("first", left), ("second", right)):
            if on not in df.columns:
                raise WorkflowError(f"the {side} table has no column called {on}")
        return left.merge(right, on=on, how=how)
    return left.join(right, how=how, lsuffix="_1", rsuffix="_2")


def op_summarise(inputs, group_by: str = ""):
    df = inputs[0]
    if group_by:
        if group_by not in df.columns:
            raise WorkflowError(f"no column called {group_by}")
        return df.groupby(group_by)[_numeric(df)].agg(["count", "mean", "std",
                                                       "median"])
    return df[_numeric(df)].describe().T


def op_write_table(inputs, path: str):
    path = str(path or "").strip()
    if not path:
        raise WorkflowError("choose where to write the table")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    sep = "\t" if path.lower().endswith((".tsv", ".txt")) else ","
    inputs[0].to_csv(path, sep=sep)
    return inputs[0]


_SEP = Param("separator", "choice", "auto", "How columns are separated",
             ("auto", "comma", "tab", "semicolon"))

OPERATIONS: dict[str, Operation] = {op.name: op for op in (
    Operation("read_table", "Read a table",
              "Reads a CSV or TSV file. Its SHA-256 goes into the manifest.",
              op_read_table, (Param("path", "path", "", "The file to read"), _SEP,
                              Param("index_column", "text", "",
                                    "Column to use as row names (gene IDs)")),
              n_inputs=0, memory_factor=4.0, reads_file="path"),
    Operation("filter_rows", "Filter rows",
              "Keeps the rows where a column passes a comparison.",
              op_filter_rows, (Param("column", "text", "", "Column to test"),
                               Param("operator", "choice", ">", "",
                                     (">", ">=", "<", "<=", "==", "!=", "contains")),
                               Param("value", "text", "0", "Value to compare with"))),
    Operation("select_columns", "Select columns",
              "Keeps the named columns, in that order.",
              op_select_columns, (Param("columns", "text", "",
                                        "Comma-separated column names"),)),
    Operation("log_transform", "Log transform",
              "Log of value + pseudocount for the chosen columns.",
              op_log_transform, (Param("columns", "text", "",
                                       "Comma-separated; blank means every numeric column"),
                                 Param("base", "choice", "2", "", ("2", "10", "e")),
                                 Param("pseudocount", "number", 1.0, ""))),
    Operation("normalise_counts", "Normalise counts",
              "CPM or median-of-ratios size factors, from core_stats.",
              op_normalise_counts, (Param("method", "choice", "Median of ratios", "",
                                          ("Median of ratios", "CPM", "None")),)),
    Operation("compare_groups", "Compare groups",
              "The application's group comparison: it chooses or uses the "
              "named test and reports n, mean, SD, statistic and p.",
              op_compare_groups, (Param("value_column", "text", "", "Measured values"),
                                  Param("group_column", "text", "", "Group labels"),
                                  Param("test", "choice", "Auto", "",
                                        ("Auto", "Unpaired t-test", "Welch's t-test",
                                         "Mann-Whitney U", "One-way ANOVA",
                                         "Kruskal-Wallis")))),
    Operation("differential_expression", "Differential expression (quick look)",
              "Normalisation, per-gene test and Benjamini-Hochberg, from "
              "core_stats. Not DESeq2: use the Transcriptomics page for that.",
              op_differential_expression,
              (Param("sample_groups", "text", "", "One group per sample column, comma-separated"),
               Param("group_a", "text", "", "Reference group"),
               Param("group_b", "text", "", "Compared group"),
               Param("normalisation", "choice", "Median of ratios", "",
                     ("Median of ratios", "CPM", "None")),
               Param("test", "choice", "Welch's t-test", "",
                     ("Welch's t-test", "Unpaired t-test", "Mann-Whitney U")),
               Param("min_count", "integer", 10, "Drop genes with fewer total counts")),
              cpu=1, memory_factor=6.0),
    Operation("pca", "PCA of samples",
              "Principal components of the sample columns on log2 values.",
              op_pca, (Param("n_components", "integer", 2, ""),), memory_factor=5.0),
    Operation("merge_tables", "Merge two tables",
              "Joins two tables on a shared column, or on row names.",
              op_merge_tables, (Param("on", "text", "", "Shared column; blank joins on row names"),
                                Param("how", "choice", "inner", "",
                                      ("inner", "left", "right", "outer"))),
              n_inputs=2),
    Operation("summarise", "Summary statistics",
              "Count, mean, SD and quartiles, optionally per group.",
              op_summarise, (Param("group_by", "text", "", "Optional group column"),)),
    Operation("write_table", "Write a table",
              "Writes the table to a CSV or TSV file you choose.",
              op_write_table, (Param("path", "path", "", "Where to write"),),
              writes_file="path"),
)}


# --------------------------------------------------------------------------
# The graph
# --------------------------------------------------------------------------

_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]{0,63}$")


@dataclass
class Step:
    id: str
    operation: str
    params: dict = field(default_factory=dict)
    inputs: list = field(default_factory=list)
    label: str = ""
    retries: int = 0

    def to_dict(self) -> dict:
        return {"id": self.id, "operation": self.operation,
                "params": dict(self.params), "inputs": list(self.inputs),
                "label": self.label, "retries": int(self.retries)}

    @classmethod
    def from_dict(cls, d: dict) -> "Step":
        return cls(str(d["id"]), str(d["operation"]), dict(d.get("params", {})),
                   [str(x) for x in d.get("inputs", [])], str(d.get("label", "")),
                   int(d.get("retries", 0)))


@dataclass
class Workflow:
    name: str = "Untitled workflow"
    steps: list = field(default_factory=list)
    description: str = ""

    def step(self, step_id: str) -> Step:
        for s in self.steps:
            if s.id == step_id:
                return s
        raise KeyError(step_id)

    def add(self, operation: str, inputs=(), step_id: str = "", **params) -> Step:
        op = OPERATIONS.get(operation)
        if op is None:
            raise WorkflowError(f"unknown operation {operation}")
        if not step_id:
            n = 1
            while any(s.id == f"{operation}_{n}" for s in self.steps):
                n += 1
            step_id = f"{operation}_{n}"
        merged = op.defaults()
        merged.update(params)
        step = Step(step_id, operation, merged, list(inputs))
        self.steps.append(step)
        return step

    def remove(self, step_id: str) -> None:
        users = [s.id for s in self.steps if step_id in s.inputs]
        if users:
            raise WorkflowError(f"{step_id} feeds {', '.join(users)}; remove those first")
        self.steps = [s for s in self.steps if s.id != step_id]

    def validate(self) -> list[str]:
        """Every reason this workflow cannot run. Empty means it can."""
        problems = []
        ids = [s.id for s in self.steps]
        seen = set()
        for s in self.steps:
            if not _ID.match(s.id):
                problems.append(f"{s.id!r}: a step name starts with a letter and "
                                f"uses letters, digits, - or _")
            if s.id in seen:
                problems.append(f"{s.id}: two steps have this name")
            seen.add(s.id)
            op = OPERATIONS.get(s.operation)
            if op is None:
                problems.append(f"{s.id}: unknown operation {s.operation}")
                continue
            if len(s.inputs) != op.n_inputs:
                problems.append(f"{s.id}: {op.title} takes {op.n_inputs} input "
                                f"table(s), it is given {len(s.inputs)}")
            for i in s.inputs:
                if i not in ids:
                    problems.append(f"{s.id}: takes its input from {i}, "
                                    f"which is not a step")
            known = {p.key for p in op.params}
            for k in s.params:
                if k not in known:
                    problems.append(f"{s.id}: {op.title} has no setting {k}")
            for p in op.params:
                v = s.params.get(p.key, p.default)
                if p.kind == "choice" and p.choices and str(v) not in p.choices:
                    problems.append(f"{s.id}: {p.key} must be one of "
                                    f"{', '.join(p.choices)}")
                if p.kind in ("number", "integer"):
                    try:
                        float(v)
                    except (TypeError, ValueError):
                        problems.append(f"{s.id}: {p.key} must be a number")
            if s.retries < 0 or s.retries > 5:
                problems.append(f"{s.id}: retries must be 0 to 5")
        if not problems:
            try:
                self.order()
            except WorkflowError as error:
                problems.append(str(error))
        if not self.steps:
            problems.append("the workflow has no steps")
        return problems

    def order(self) -> list[str]:
        """Step ids in an order where every input runs before its user.

        Kahn's algorithm, taking steps in the order they were written when
        more than one is ready, so the same workflow always runs the same way.
        """
        ids = [s.id for s in self.steps]
        remaining = {s.id: set(i for i in s.inputs if i in ids) for s in self.steps}
        ordered = []
        while remaining:
            ready = [i for i in ids if i in remaining and not remaining[i]]
            if not ready:
                raise WorkflowError("the steps feed each other in a loop: "
                                    + ", ".join(sorted(remaining)))
            for r in ready:
                ordered.append(r)
                del remaining[r]
                for deps in remaining.values():
                    deps.discard(r)
        return ordered

    def upstream(self, step_id: str) -> list[str]:
        """Every step this one depends on, nearest first."""
        out, todo = [], list(self.step(step_id).inputs)
        while todo:
            s = todo.pop(0)
            if s not in out:
                out.append(s)
                todo.extend(self.step(s).inputs)
        return out

    def to_dict(self) -> dict:
        return {"schema": WORKFLOW_SCHEMA, "name": self.name,
                "description": self.description,
                "steps": [s.to_dict() for s in self.steps]}

    @classmethod
    def from_dict(cls, d: dict) -> "Workflow":
        if d.get("schema", WORKFLOW_SCHEMA) != WORKFLOW_SCHEMA:
            raise WorkflowError(f"not a workflow file this version reads "
                                f"({d.get('schema')})")
        return cls(str(d.get("name", "Untitled workflow")),
                   [Step.from_dict(s) for s in d.get("steps", [])],
                   str(d.get("description", "")))

    def save(self, path) -> str:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return str(path)

    @classmethod
    def load(cls, path) -> "Workflow":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


# --------------------------------------------------------------------------
# Hashing and the step cache
# --------------------------------------------------------------------------

def sha256_file(path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def _stable(obj) -> str:
    return json.dumps(obj, sort_keys=True, default=str, separators=(",", ":"))


def step_key(step: Step, input_keys: list[str], file_hashes: dict) -> str:
    """What a step's result depends on, as one hash.

    The operation and its version, the settings, the keys of the steps it
    reads from and, for a step that reads a file, that file's content. The
    same key means the same result, so a re-run can reuse it.
    """
    op = OPERATIONS[step.operation]
    material = {"op": step.operation, "version": op.version,
                "params": step.params, "inputs": input_keys}
    if op.reads_file:
        material["file"] = file_hashes.get(str(step.params.get(op.reads_file, "")))
    return hashlib.sha256(_stable(material).encode()).hexdigest()


def _frame_hash(path) -> str:
    return sha256_file(path)


# --------------------------------------------------------------------------
# Running
# --------------------------------------------------------------------------

@dataclass
class StepRecord:
    id: str
    operation: str
    state: str = QUEUED
    attempts: int = 0
    key: str = ""
    queued_at: float = 0.0
    started_at: float = 0.0
    ended_at: float = 0.0
    error: str = ""
    output: str = ""
    output_sha256: str = ""
    rows: int = 0
    columns: int = 0
    cpu: int = 1
    memory_mb: float = 0.0

    @property
    def duration(self) -> float:
        if self.started_at and self.ended_at:
            return self.ended_at - self.started_at
        return 0.0


@dataclass
class RunResult:
    run_id: str
    folder: str
    workflow: Workflow
    records: dict
    started_at: float
    ended_at: float = 0.0
    status: str = RUNNING
    input_files: dict = field(default_factory=dict)
    budget: dict = field(default_factory=dict)
    manifest_path: str = ""

    def output(self, step_id: str) -> pd.DataFrame:
        rec = self.records[step_id]
        if not rec.output:
            raise WorkflowError(f"{step_id} produced no table")
        return pd.read_pickle(rec.output)


def default_home() -> Path:
    base = os.environ.get("BIOINTELLIGENCE_WORKFLOW_HOME")
    if base:
        return Path(base)
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return Path(root) / "BIOINTELLIGENCE" / "workflows"


class Runner:
    """Runs a workflow, a step as soon as its inputs and the budget allow.

    ``cpu_budget`` is how many processor threads the steps may use between
    them and ``memory_budget_mb`` how much memory. A step bigger than the
    whole budget still runs, alone, so a workflow is never stuck.

    ``pause()`` stops new steps starting; ``resume()`` lets them start
    again. ``cancel()`` stops new steps and marks the rest cancelled. Both
    wait for any running step to finish: a running step cannot be stopped
    in the middle.
    """

    def __init__(self, workflow: Workflow, home=None, cpu_budget: int | None = None,
                 memory_budget_mb: float = 2048.0, reuse: bool = True,
                 on_event: Callable | None = None):
        problems = workflow.validate()
        if problems:
            raise WorkflowError("; ".join(problems))
        self.workflow = copy.deepcopy(workflow)
        self.home = Path(home) if home else default_home()
        self.cpu_budget = max(1, int(cpu_budget or min(4, os.cpu_count() or 1)))
        self.memory_budget_mb = max(16.0, float(memory_budget_mb))
        self.reuse = reuse
        self.on_event = on_event
        self._pause = threading.Event()
        self._cancel = threading.Event()
        self._lock = threading.Lock()
        self.result: RunResult | None = None

    # -- control, safe from any thread ------------------------------------
    def pause(self):
        self._pause.set()
        self._emit("paused", "")

    def resume(self):
        self._pause.clear()
        self._emit("resumed", "")

    def cancel(self):
        self._cancel.set()
        self._pause.clear()
        self._emit("cancelling", "")

    @property
    def paused(self) -> bool:
        return self._pause.is_set()

    def _emit(self, kind: str, step_id: str, **extra):
        if self.on_event:
            try:
                self.on_event({"kind": kind, "step": step_id, **extra})
            except Exception:       # a broken listener must not stop a run
                pass

    # -- the run -----------------------------------------------------------
    def run(self) -> RunResult:
        wf = self.workflow
        run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + hashlib.sha1(
            _stable(wf.to_dict()).encode() + str(time.time()).encode()).hexdigest()[:6]
        folder = self.home / "runs" / run_id
        (folder / "steps").mkdir(parents=True, exist_ok=True)
        cache = self.home / "cache"
        cache.mkdir(parents=True, exist_ok=True)
        wf.save(folder / "workflow.json")

        now = time.time()
        records = {s.id: StepRecord(s.id, s.operation, queued_at=now,
                                    cpu=OPERATIONS[s.operation].cpu)
                   for s in wf.steps}
        result = RunResult(run_id, str(folder), wf, records, now,
                           budget={"cpu_threads": self.cpu_budget,
                                   "memory_mb": self.memory_budget_mb})
        self.result = result
        self._emit("started", "", run_id=run_id)

        # Input files are hashed once, before anything runs, so the manifest
        # records the file that was actually read.
        for s in wf.steps:
            op = OPERATIONS[s.operation]
            if op.reads_file:
                p = str(s.params.get(op.reads_file, ""))
                if p and os.path.isfile(p) and p not in result.input_files:
                    result.input_files[p] = {"sha256": sha256_file(p),
                                             "bytes": os.path.getsize(p)}
        hashes = {p: v["sha256"] for p, v in result.input_files.items()}

        order = wf.order()
        keys: dict[str, str] = {}
        for sid in order:
            s = wf.step(sid)
            keys[sid] = step_key(s, [keys[i] for i in s.inputs], hashes)
            records[sid].key = keys[sid]

        used_cpu, used_mem = 0, 0.0
        running = {}
        pending = list(order)

        def size_of(sid):
            s = wf.step(sid)
            op = OPERATIONS[s.operation]
            mb = 0.0
            for i in s.inputs:
                out = records[i].output
                if out and os.path.isfile(out):
                    mb += os.path.getsize(out) / 1e6
            if op.reads_file:
                p = str(s.params.get(op.reads_file, ""))
                if p in result.input_files:
                    mb += result.input_files[p]["bytes"] / 1e6
            return max(1.0, mb * op.memory_factor)

        with ThreadPoolExecutor(max_workers=self.cpu_budget) as pool:
            while pending or running:
                if self._cancel.is_set():
                    for sid in pending:
                        records[sid].state = CANCELLED
                        self._emit("state", sid, state=CANCELLED)
                    pending = []
                launched = False
                if not self._pause.is_set() and not self._cancel.is_set():
                    for sid in list(pending):
                        s = wf.step(sid)
                        rec = records[sid]
                        if any(records[i].state in (FAILED, CANCELLED, SKIPPED)
                               for i in s.inputs):
                            rec.state = SKIPPED
                            rec.error = "an earlier step it needs did not finish"
                            pending.remove(sid)
                            self._emit("state", sid, state=SKIPPED)
                            continue
                        if not all(records[i].state in FINISHED_OK for i in s.inputs):
                            continue
                        cached = cache / f"{rec.key}.pkl"
                        # A step that writes a file always runs: reusing its
                        # table would leave the file it promised unwritten.
                        writes = bool(OPERATIONS[s.operation].writes_file)
                        if self.reuse and cached.is_file() and not writes:
                            self._finish(rec, cached, folder, reused=True)
                            pending.remove(sid)
                            launched = True
                            continue
                        rec.memory_mb = size_of(sid)
                        fits = (used_cpu + rec.cpu <= self.cpu_budget and
                                used_mem + rec.memory_mb <= self.memory_budget_mb)
                        alone = not running
                        if not (fits or alone):
                            if rec.state != WAITING:
                                rec.state = WAITING
                                self._emit("state", sid, state=WAITING)
                            continue
                        rec.state = RUNNING
                        rec.started_at = time.time()
                        rec.attempts += 1
                        used_cpu += rec.cpu
                        used_mem += rec.memory_mb
                        inputs = [pd.read_pickle(records[i].output) for i in s.inputs]
                        running[pool.submit(self._call, s, inputs)] = sid
                        pending.remove(sid)
                        launched = True
                        self._emit("state", sid, state=RUNNING, attempt=rec.attempts)
                if not running:
                    if pending and (self._pause.is_set() or not launched):
                        time.sleep(0.05)
                    continue
                done, _ = wait(list(running), timeout=0.1, return_when=FIRST_COMPLETED)
                for fut in done:
                    sid = running.pop(fut)
                    rec = records[sid]
                    used_cpu -= rec.cpu
                    used_mem -= rec.memory_mb
                    step = wf.step(sid)
                    try:
                        frame = fut.result()
                    except Exception as error:      # noqa: BLE001 - recorded
                        rec.error = f"{type(error).__name__}: {error}" \
                            if not isinstance(error, WorkflowError) else str(error)
                        if rec.attempts <= step.retries and not self._cancel.is_set():
                            rec.state = QUEUED
                            pending.insert(0, sid)
                            self._emit("retry", sid, attempt=rec.attempts,
                                       error=rec.error)
                        else:
                            rec.state = FAILED
                            rec.ended_at = time.time()
                            self._emit("state", sid, state=FAILED, error=rec.error)
                        continue
                    if not isinstance(frame, pd.DataFrame):
                        frame = pd.DataFrame(frame)
                    target = cache / f"{rec.key}.pkl"
                    frame.to_pickle(target)
                    self._finish(rec, target, folder, reused=False)

        states = {r.state for r in records.values()}
        result.status = (CANCELLED if CANCELLED in states else
                         FAILED if states & {FAILED, SKIPPED} else DONE)
        result.ended_at = time.time()
        manifest = build_manifest(result)
        path = folder / "manifest.json"
        path.write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
        result.manifest_path = str(path)
        (folder / "provenance.json").write_text(
            json.dumps(provenance_graph(manifest), indent=2), encoding="utf-8")
        self._emit("finished", "", status=result.status)
        return result

    def _call(self, step: Step, inputs):
        op = OPERATIONS[step.operation]
        params = {}
        for p in op.params:
            v = step.params.get(p.key, p.default)
            if p.kind == "integer":
                v = int(float(v))
            elif p.kind == "number":
                v = float(v)
            params[p.key] = v
        return op.func(inputs, **params)

    def _finish(self, rec: StepRecord, cached: Path, folder: Path, reused: bool):
        frame = pd.read_pickle(cached)
        out = folder / "steps" / f"{rec.id}.pkl"
        shutil.copyfile(cached, out)
        csv = folder / "steps" / f"{rec.id}.csv"
        frame.to_csv(csv)
        now = time.time()
        if reused:
            rec.started_at = rec.started_at or now
        rec.ended_at = now
        rec.state = CACHED if reused else DONE
        rec.error = ""
        rec.output = str(out)
        rec.output_sha256 = sha256_file(csv)
        rec.rows, rec.columns = int(frame.shape[0]), int(frame.shape[1])
        self._emit("state", rec.id, state=rec.state, rows=rec.rows,
                   columns=rec.columns)


# --------------------------------------------------------------------------
# Manifest, provenance and re-run
# --------------------------------------------------------------------------

def _versions() -> dict:
    out = {"BIOINTELLIGENCE": APP_VERSION,
           "python": sys.version.split()[0],
           "platform": platform.platform()}
    for name in ("numpy", "pandas", "scipy", "statsmodels"):
        try:
            module = __import__(name)
            out[name] = getattr(module, "__version__", "unknown")
        except Exception:
            out[name] = "not installed"
    return out


def build_manifest(result: RunResult) -> dict:
    """Everything needed to say what ran and to run it again."""
    wf = result.workflow
    steps = []
    for sid in wf.order():
        s, rec = wf.step(sid), result.records[sid]
        op = OPERATIONS[s.operation]
        steps.append({
            "id": sid, "label": s.label, "operation": s.operation,
            "operation_title": op.title, "operation_version": op.version,
            "params": s.params, "inputs": s.inputs, "retries_allowed": s.retries,
            "key": rec.key, "state": rec.state, "attempts": rec.attempts,
            "started": _iso(rec.started_at), "ended": _iso(rec.ended_at),
            "duration_s": round(rec.duration, 4),
            "cpu_threads": rec.cpu, "estimated_memory_mb": round(rec.memory_mb, 2),
            "error": rec.error,
            "output_csv": f"steps/{sid}.csv" if rec.output else "",
            "output_sha256": rec.output_sha256,
            "rows": rec.rows, "columns": rec.columns,
            "reads_file": s.params.get(op.reads_file, "") if op.reads_file else "",
            "writes_file": s.params.get(op.writes_file, "") if op.writes_file else "",
        })
    return {"schema": MANIFEST_SCHEMA, "run_id": result.run_id,
            "workflow": wf.to_dict(), "status": result.status,
            "started": _iso(result.started_at), "ended": _iso(result.ended_at),
            "budget": result.budget,
            "input_files": [{"path": p, **v} for p, v in result.input_files.items()],
            "steps": steps, "software": _versions()}


def _iso(t: float) -> str:
    if not t:
        return ""
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t)) + \
        time.strftime("%z", time.localtime(t))


def load_manifest(path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != MANIFEST_SCHEMA:
        raise WorkflowError(f"not an analysis manifest ({data.get('schema')})")
    return data


def provenance_graph(manifest: dict) -> dict:
    """The run as W3C PROV entities, activities and the links between them.

    Each step is an activity; each table it produced and each file it read
    is an entity. ``used`` says what an activity read, ``wasGeneratedBy``
    what it made, and ``wasDerivedFrom`` follows a table back to the tables
    and files it came from.
    """
    run = manifest["run_id"]
    agent = f"software:BIOINTELLIGENCE-{manifest['software'].get('BIOINTELLIGENCE')}"
    graph = {"prefix": {"run": f"urn:biointelligence:run:{run}:",
                        "file": "urn:sha256:"},
             "entity": {}, "activity": {}, "agent": {agent: {"prov:type": "prov:SoftwareAgent"}},
             "used": {}, "wasGeneratedBy": {}, "wasDerivedFrom": {},
             "wasAssociatedWith": {}}
    files = {f["path"]: f for f in manifest.get("input_files", [])}
    for f in files.values():
        graph["entity"][f"file:{f['sha256']}"] = {"prov:label": os.path.basename(f["path"]),
                                                   "path": f["path"], "bytes": f["bytes"]}
    out_of = {}
    for s in manifest["steps"]:
        act = f"run:{s['id']}"
        graph["activity"][act] = {"prov:label": s["operation_title"],
                                  "prov:startTime": s["started"],
                                  "prov:endTime": s["ended"], "state": s["state"],
                                  "params": s["params"]}
        graph["wasAssociatedWith"][f"_:assoc_{s['id']}"] = {"prov:activity": act,
                                                            "prov:agent": agent}
        sources = []
        if s["reads_file"] and s["reads_file"] in files:
            ent = f"file:{files[s['reads_file']]['sha256']}"
            graph["used"][f"_:used_{s['id']}_file"] = {"prov:activity": act,
                                                       "prov:entity": ent}
            sources.append(ent)
        for i in s["inputs"]:
            if i in out_of:
                graph["used"][f"_:used_{s['id']}_{i}"] = {"prov:activity": act,
                                                         "prov:entity": out_of[i]}
                sources.append(out_of[i])
        if s["output_csv"]:
            ent = f"run:{s['id']}.csv"
            graph["entity"][ent] = {"prov:label": f"{s['id']} output",
                                    "sha256": s["output_sha256"],
                                    "rows": s["rows"], "columns": s["columns"]}
            graph["wasGeneratedBy"][f"_:gen_{s['id']}"] = {"prov:entity": ent,
                                                           "prov:activity": act}
            for src in sources:
                graph["wasDerivedFrom"][f"_:der_{s['id']}_{len(graph['wasDerivedFrom'])}"] = {
                    "prov:generatedEntity": ent, "prov:usedEntity": src}
            out_of[s["id"]] = ent
    return graph


def lineage(manifest: dict, step_id: str) -> list[str]:
    """What one step's result came from: steps and files, nearest first."""
    steps = {s["id"]: s for s in manifest["steps"]}
    if step_id not in steps:
        raise KeyError(step_id)
    out, todo = [], [step_id]
    while todo:
        sid = todo.pop(0)
        s = steps[sid]
        if s["reads_file"]:
            label = f"file {s['reads_file']}"
            if label not in out:
                out.append(label)
        for i in s["inputs"]:
            if f"step {i}" not in out:
                out.append(f"step {i}")
                todo.append(i)
    return out


def rerun(manifest_path, home=None, changes: dict | None = None,
          check_files: bool = True, **runner_options) -> tuple[RunResult, list[str]]:
    """Run a recorded analysis again.

    ``changes`` maps step id to settings to change. Steps whose operation,
    settings, inputs and input files are unchanged are reused from the
    cache; the rest run. Returns the new run and a list of warnings, such as
    an input file whose content has changed since it was recorded.
    """
    wf, warnings = prepare_rerun(manifest_path, changes, check_files)
    runner = Runner(wf, home=home, **runner_options)
    return runner.run(), warnings


def prepare_rerun(manifest_path, changes: dict | None = None,
                  check_files: bool = True) -> tuple[Workflow, list[str]]:
    """The recorded workflow with ``changes`` applied, and any warnings.

    Split from :func:`rerun` so a caller can hold the Runner itself, to
    pause or cancel the re-run.
    """
    manifest = load_manifest(manifest_path)
    wf = Workflow.from_dict(manifest["workflow"])
    for sid, params in (changes or {}).items():
        wf.step(sid).params.update(params)
    warnings = []
    if check_files:
        for f in manifest.get("input_files", []):
            p = f["path"]
            if not os.path.isfile(p):
                warnings.append(f"{p} is missing")
            elif sha256_file(p) != f["sha256"]:
                warnings.append(f"{p} has changed since the recorded run; "
                                f"the steps that read it run again")
    return wf, warnings


# --------------------------------------------------------------------------
# Sharing: the reproducibility bundle and RO-Crate
# --------------------------------------------------------------------------

_README = """Reproducibility bundle: {name}
Run {run_id}, made by BIOINTELLIGENCE {version} on {date}.

workflow.json     the steps and their settings
manifest.json     what ran: every step's settings, timings, result hash,
                  the input files' SHA-256 and the software versions
provenance.json   the same run as W3C PROV entities and activities
outputs/          each step's result table as CSV
inputs/           the input files, if they were included
environment.txt   Python and package versions
ro-crate-metadata.json  the bundle described as an RO-Crate 1.1

To run it again: open BIOINTELLIGENCE, go to Workflows, choose "Re-run a
manifest" and pick manifest.json. Steps whose inputs and settings are
unchanged are reused; an input file whose SHA-256 differs is reported.
"""


def write_bundle(result_or_manifest, target, include_inputs: bool = False,
                 max_input_mb: float = 200.0) -> str:
    """Zip everything needed to check or repeat a run."""
    manifest = (build_manifest(result_or_manifest)
                if isinstance(result_or_manifest, RunResult)
                else load_manifest(result_or_manifest)
                if not isinstance(result_or_manifest, dict) else result_or_manifest)
    folder = _run_folder(result_or_manifest, manifest)
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_suffix(".staging")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    try:
        write_ro_crate(manifest, staging, run_folder=folder,
                               include_inputs=include_inputs,
                               max_input_mb=max_input_mb)
        (staging / "environment.txt").write_text(
            "\n".join(f"{k}={v}" for k, v in manifest["software"].items()) + "\n",
            encoding="utf-8")
        (staging / "README.txt").write_text(_README.format(
            name=manifest["workflow"]["name"], run_id=manifest["run_id"],
            version=manifest["software"]["BIOINTELLIGENCE"],
            date=manifest["ended"] or manifest["started"]), encoding="utf-8")
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(staging.rglob("*")):
                if path.is_file():
                    zf.write(path, path.relative_to(staging).as_posix())
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return str(target)


def _run_folder(source, manifest) -> Path:
    if isinstance(source, RunResult):
        return Path(source.folder)
    if isinstance(source, (str, Path)):
        return Path(source).parent
    return default_home() / "runs" / manifest["run_id"]


def write_ro_crate(manifest, folder, run_folder=None, include_inputs: bool = False,
                   max_input_mb: float = 200.0, license_url: str = "",
                   license_name: str = "", author: str = "") -> str:
    """Write a run as an RO-Crate 1.1 folder and return its metadata path.

    The crate holds the workflow, manifest, provenance and every step's
    table, each described as a File with its size and SHA-256. Each step is
    a CreateAction naming the operation as its instrument, the files and
    tables it read as its object and its table as its result, which is how
    RO-Crate 1.1 records provenance. A licence is added only if one is
    given: the crate does not choose one for you.
    """
    if not isinstance(manifest, dict):
        run_folder = run_folder or Path(manifest).parent
        manifest = load_manifest(manifest)
    folder = Path(folder)
    run_folder = Path(run_folder) if run_folder else default_home() / "runs" / manifest["run_id"]
    (folder / "outputs").mkdir(parents=True, exist_ok=True)
    graph = []
    parts = []

    def file_entity(rel, name, fmt, description=""):
        path = folder / rel
        entity = {"@id": rel, "@type": "File", "name": name,
                  "contentSize": str(path.stat().st_size),
                  "encodingFormat": fmt, "sha256": sha256_file(path)}
        if description:
            entity["description"] = description
        graph.append(entity)
        parts.append({"@id": rel})
        return rel

    (folder / "workflow.json").write_text(json.dumps(manifest["workflow"], indent=2),
                                          encoding="utf-8")
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str),
                                          encoding="utf-8")
    (folder / "provenance.json").write_text(json.dumps(provenance_graph(manifest),
                                                       indent=2), encoding="utf-8")
    file_entity("workflow.json", "Workflow definition", "application/json",
                "The steps, their settings and how they connect.")
    file_entity("manifest.json", "Analysis manifest", "application/json",
                "What ran, with which settings, files and software.")
    file_entity("provenance.json", "Provenance graph (W3C PROV)", "application/json")

    inputs = {}
    for f in manifest.get("input_files", []):
        src = Path(f["path"])
        if include_inputs and src.is_file() and f["bytes"] <= max_input_mb * 1e6:
            rel = f"inputs/{src.name}"
            (folder / "inputs").mkdir(exist_ok=True)
            shutil.copyfile(src, folder / rel)
            inputs[f["path"]] = file_entity(rel, src.name, _mime(src.name),
                                            "Input file, copied as it was read.")
        else:
            # Not copied: described by its hash so the crate still says
            # exactly which file was used, without shipping it.
            eid = f"#input-{f['sha256'][:16]}"
            graph.append({"@id": eid, "@type": "File", "name": src.name,
                          "contentSize": str(f["bytes"]), "sha256": f["sha256"],
                          "description": "Input file, not included in this crate."})
            inputs[f["path"]] = eid

    outputs = {}
    for s in manifest["steps"]:
        if not s["output_csv"]:
            continue
        src = run_folder / s["output_csv"]
        if not src.is_file():
            continue
        rel = f"outputs/{s['id']}.csv"
        shutil.copyfile(src, folder / rel)
        outputs[s["id"]] = file_entity(rel, f"{s['id']}: {s['operation_title']}",
                                       "text/csv")

    software = f"#biointelligence-{manifest['software']['BIOINTELLIGENCE']}"
    graph.append({"@id": software, "@type": "SoftwareApplication",
                  "name": "BIOINTELLIGENCE",
                  "version": manifest["software"]["BIOINTELLIGENCE"]})
    actions = []
    for s in manifest["steps"]:
        aid = f"#step-{s['id']}"
        objects = [{"@id": outputs[i]} for i in s["inputs"] if i in outputs]
        if s["reads_file"] and s["reads_file"] in inputs:
            objects.append({"@id": inputs[s["reads_file"]]})
        action = {"@id": aid, "@type": "CreateAction",
                  "name": f"{s['id']}: {s['operation_title']}",
                  "instrument": {"@id": software},
                  "object": objects,
                  "actionStatus": {"@id": "http://schema.org/CompletedActionStatus"
                                   if s["state"] in FINISHED_OK
                                   else "http://schema.org/FailedActionStatus"},
                  "description": "Settings: " + _stable(s["params"])}
        if s["started"]:
            action["startTime"] = s["started"]
        if s["ended"]:
            action["endTime"] = s["ended"]
        if s["id"] in outputs:
            action["result"] = [{"@id": outputs[s["id"]]}]
        if s["error"]:
            action["error"] = s["error"]
        graph.append(action)
        actions.append({"@id": aid})

    root = {"@id": "./", "@type": "Dataset",
            "name": manifest["workflow"]["name"],
            "description": manifest["workflow"].get("description")
            or f"Analysis run {manifest['run_id']} made with BIOINTELLIGENCE.",
            "datePublished": (manifest["ended"] or manifest["started"])[:10]
            or time.strftime("%Y-%m-%d"),
            "hasPart": parts, "mentions": actions}
    if license_url:
        root["license"] = {"@id": license_url}
        graph.append({"@id": license_url, "@type": "CreativeWork",
                      "name": license_name or license_url})
    if author:
        root["author"] = {"@id": "#author"}
        graph.append({"@id": "#author", "@type": "Person", "name": author})
    descriptor = {"@id": "ro-crate-metadata.json", "@type": "CreativeWork",
                  "conformsTo": {"@id": RO_CRATE_SPEC}, "about": {"@id": "./"}}
    meta = {"@context": RO_CRATE_CONTEXT, "@graph": [descriptor, root] + graph}
    path = folder / "ro-crate-metadata.json"
    path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return str(path)


def _mime(name: str) -> str:
    low = name.lower()
    if low.endswith(".csv"):
        return "text/csv"
    if low.endswith((".tsv", ".txt")):
        return "text/tab-separated-values"
    if low.endswith(".json"):
        return "application/json"
    return "application/octet-stream"


# --------------------------------------------------------------------------
# Templates and history
# --------------------------------------------------------------------------

def _builtin_templates() -> dict[str, Workflow]:
    rna = Workflow("RNA-seq quick look",
                   description="Read a count table, normalise it, compare two "
                               "groups gene by gene, and look at the samples by PCA.")
    rna.add("read_table", step_id="counts", index_column="gene")
    rna.add("normalise_counts", ["counts"], step_id="normalised")
    rna.add("differential_expression", ["counts"], step_id="de")
    rna.add("filter_rows", ["de"], step_id="significant", column="q",
            operator="<", value="0.05")
    rna.add("pca", ["normalised"], step_id="samples")
    two = Workflow("Two-group comparison",
                   description="Read a long table of values with a group column, "
                               "summarise each group and test the difference.")
    two.add("read_table", step_id="data")
    two.add("summarise", ["data"], step_id="summary")
    two.add("compare_groups", ["data"], step_id="test")
    merge = Workflow("Merge two tables",
                     description="Read two tables, join them on a shared column "
                                 "and write the result.")
    merge.add("read_table", step_id="first")
    merge.add("read_table", step_id="second")
    merge.add("merge_tables", ["first", "second"], step_id="joined")
    merge.add("write_table", ["joined"], step_id="saved")
    return {w.name: w for w in (rna, two, merge)}


BUILTIN_TEMPLATES = _builtin_templates()


def _safe_file(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 _\-]+", "", name).strip()
    if not cleaned:
        raise WorkflowError("give the template a name with letters or digits")
    return cleaned[:80]


class TemplateStore:
    """Saved workflows, the user's own beside the built-in ones."""

    def __init__(self, home=None):
        self.folder = (Path(home) if home else default_home()) / "templates"
        self.folder.mkdir(parents=True, exist_ok=True)

    def names(self) -> list[str]:
        own = sorted(p.stem for p in self.folder.glob("*.json"))
        return list(BUILTIN_TEMPLATES) + [n for n in own if n not in BUILTIN_TEMPLATES]

    def is_builtin(self, name: str) -> bool:
        return name in BUILTIN_TEMPLATES

    def load(self, name: str) -> Workflow:
        if name in BUILTIN_TEMPLATES:
            return copy.deepcopy(BUILTIN_TEMPLATES[name])
        return Workflow.load(self.folder / f"{_safe_file(name)}.json")

    def save(self, workflow: Workflow, name: str = "") -> str:
        name = _safe_file(name or workflow.name)
        if name in BUILTIN_TEMPLATES:
            raise WorkflowError(f"{name} is a built-in template; save under another name")
        wf = copy.deepcopy(workflow)
        wf.name = name
        return wf.save(self.folder / f"{name}.json")

    def delete(self, name: str) -> None:
        if name in BUILTIN_TEMPLATES:
            raise WorkflowError("built-in templates cannot be deleted")
        (self.folder / f"{_safe_file(name)}.json").unlink(missing_ok=True)


class RunHistory:
    """Every run on this computer, newest first, read from its manifest."""

    def __init__(self, home=None):
        self.folder = (Path(home) if home else default_home()) / "runs"
        self.folder.mkdir(parents=True, exist_ok=True)

    def runs(self) -> list[dict]:
        out = []
        for d in self.folder.iterdir():
            m = d / "manifest.json"
            if not m.is_file():
                continue
            try:
                data = load_manifest(m)
            except (ValueError, WorkflowError, OSError):
                continue
            states = [s["state"] for s in data["steps"]]
            out.append({"run_id": data["run_id"], "name": data["workflow"]["name"],
                        "status": data["status"], "started": data["started"],
                        "steps": len(states),
                        "reused": sum(1 for s in states if s == CACHED),
                        "manifest": str(m)})
        out.sort(key=lambda r: r["run_id"], reverse=True)
        return out

    def clear_cache(self) -> int:
        cache = self.folder.parent / "cache"
        n = 0
        for p in cache.glob("*.pkl"):
            p.unlink(missing_ok=True)
            n += 1
        return n
