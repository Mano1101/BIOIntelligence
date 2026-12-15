"""The workflow engine behind the Workflows page (catalogue section 11.1).

One block of tests per catalogue method: the DAG engine, execution control
(queue, pause/resume, cancel, retry), resource scheduling, the analysis
manifest, provenance and re-run, the reproducibility bundle, RO-Crate
export, and templates with run history.
"""
import json
import threading
import time
import zipfile

import numpy as np
import pandas as pd
import pytest

from biointel import core_workflow as cw


# -- fixtures ---------------------------------------------------------------

@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


@pytest.fixture
def counts(tmp_path):
    rng = np.random.default_rng(1)
    genes = [f"G{i:03d}" for i in range(80)]
    base = rng.integers(100, 3000, size=80)
    table = {}
    for j in range(3):
        table[f"ctrl_{j}"] = rng.poisson(base)
    for j in range(3):
        up = base.copy()
        up[:8] = up[:8] * 4
        table[f"trt_{j}"] = rng.poisson(up)
    frame = pd.DataFrame(table, index=pd.Index(genes, name="gene"))
    path = tmp_path / "counts.csv"
    frame.to_csv(path)
    return str(path)


def rna_workflow(path):
    wf = cw.BUILTIN_TEMPLATES["RNA-seq quick look"]
    wf = cw.Workflow.from_dict(wf.to_dict())
    wf.step("counts").params["path"] = path
    wf.step("de").params.update(sample_groups="c,c,c,t,t,t", group_a="c", group_b="t")
    return wf


@pytest.fixture
def extra_ops(monkeypatch):
    """Operations that fail, sleep or count calls, for the runner tests."""
    calls = {"flaky": 0, "slow": 0}
    lock = threading.Lock()
    active = {"now": 0, "max": 0}

    def flaky(inputs, fail_times: int = 1):
        calls["flaky"] += 1
        if calls["flaky"] <= int(fail_times):
            raise RuntimeError("transient")
        return inputs[0]

    def slow(inputs, seconds: float = 0.2):
        with lock:
            active["now"] += 1
            active["max"] = max(active["max"], active["now"])
        calls["slow"] += 1
        time.sleep(float(seconds))
        with lock:
            active["now"] -= 1
        return inputs[0] if inputs else pd.DataFrame({"x": [1]})

    ops = dict(cw.OPERATIONS)
    ops["flaky"] = cw.Operation("flaky", "Flaky", "", flaky,
                                (cw.Param("fail_times", "integer", 1, ""),))
    ops["slow"] = cw.Operation("slow", "Slow", "", slow,
                               (cw.Param("seconds", "number", 0.2, ""),), n_inputs=0)
    ops["slow_in"] = cw.Operation("slow_in", "Slow with input", "", slow,
                                  (cw.Param("seconds", "number", 0.2, ""),))
    monkeypatch.setattr(cw, "OPERATIONS", ops)
    return calls, active


# -- DAG workflow engine ------------------------------------------------------

def test_a_valid_workflow_validates_and_orders_its_steps(counts):
    wf = rna_workflow(counts)
    assert wf.validate() == []
    order = wf.order()
    for s in wf.steps:
        for i in s.inputs:
            assert order.index(i) < order.index(s.id)


def test_validation_names_every_problem():
    wf = cw.Workflow("bad")
    wf.add("read_table", step_id="a")                   # no path
    wf.add("filter_rows", ["missing"], step_id="b")     # unknown input
    wf.steps.append(cw.Step("c", "no_such_operation"))
    problems = " | ".join(wf.validate())
    assert "missing" in problems
    assert "no_such_operation" in problems
    assert "a" in problems


def test_a_cycle_is_refused():
    wf = cw.Workflow("loop")
    wf.add("read_table", step_id="r", path="x.csv")
    wf.add("filter_rows", ["r"], step_id="a", column="v")
    wf.add("filter_rows", ["a"], step_id="b", column="v")
    wf.step("a").inputs = ["b"]
    assert any("loop" in p for p in wf.validate())
    with pytest.raises(cw.WorkflowError):
        wf.order()


def test_a_step_others_need_cannot_be_removed(counts):
    wf = rna_workflow(counts)
    with pytest.raises(cw.WorkflowError):
        wf.remove("counts")
    wf.remove("samples")
    assert "samples" not in [s.id for s in wf.steps]


def test_a_workflow_file_round_trips(tmp_path, counts):
    wf = rna_workflow(counts)
    path = wf.save(tmp_path / "wf.json")
    data = json.loads(open(path, encoding="utf-8").read())
    assert data["schema"] == cw.WORKFLOW_SCHEMA
    again = cw.Workflow.load(path)
    assert again.to_dict() == wf.to_dict()


def test_the_rna_template_runs_and_finds_the_raised_genes(home, counts):
    result = cw.Runner(rna_workflow(counts), home=home).run()
    assert result.status == cw.DONE
    assert all(r.state == cw.DONE for r in result.records.values())
    significant = set(result.output("significant").index)
    raised = {f"G{i:03d}" for i in range(8)}
    assert len(significant & raised) >= 5
    assert len(significant - raised) <= 3
    pcs = result.output("samples")
    assert len(pcs) == 6


# -- execution: queue, pause/resume, cancel, retry ----------------------------

def test_a_failed_step_is_retried_as_often_as_it_allows(home, extra_ops, counts):
    calls, _ = extra_ops
    wf = cw.Workflow("retry")
    wf.add("read_table", step_id="r", path=counts, index_column="gene")
    step = wf.add("flaky", ["r"], step_id="f", fail_times=2)
    step.retries = 2
    events = []
    result = cw.Runner(wf, home=home, reuse=False, on_event=events.append).run()
    assert result.records["f"].state == cw.DONE
    assert result.records["f"].attempts == 3
    assert sum(1 for e in events if e["kind"] == "retry") == 2


def test_a_step_out_of_retries_fails_and_its_dependants_are_skipped(home, extra_ops,
                                                                    counts):
    wf = cw.Workflow("fail")
    wf.add("read_table", step_id="r", path=counts, index_column="gene")
    wf.add("flaky", ["r"], step_id="f", fail_times=5)
    wf.add("summarise", ["f"], step_id="s")
    result = cw.Runner(wf, home=home, reuse=False).run()
    assert result.records["f"].state == cw.FAILED
    assert "transient" in result.records["f"].error
    assert result.records["s"].state == cw.SKIPPED
    assert result.status == cw.FAILED


def test_pause_holds_new_steps_and_resume_finishes_the_run(home, extra_ops):
    calls, _ = extra_ops
    wf = cw.Workflow("pause")
    wf.add("slow", step_id="a", seconds=0.3)
    wf.add("slow_in", ["a"], step_id="b", seconds=0.05)
    runner = cw.Runner(wf, home=home, reuse=False, cpu_budget=1)
    seen = []

    def listen(event):
        seen.append(event)
        if event["kind"] == "state" and event["step"] == "a" \
                and event.get("state") == cw.RUNNING:
            runner.pause()

    runner.on_event = listen
    box = {}
    thread = threading.Thread(target=lambda: box.setdefault("r", runner.run()))
    thread.start()
    time.sleep(0.8)
    assert calls["slow"] == 1, "the second step started while paused"
    assert runner.paused
    runner.resume()
    thread.join(10)
    assert box["r"].status == cw.DONE
    assert calls["slow"] == 2


def test_cancel_lets_the_running_step_finish_and_stops_the_rest(home, extra_ops):
    wf = cw.Workflow("cancel")
    wf.add("slow", step_id="a", seconds=0.3)
    wf.add("slow_in", ["a"], step_id="b")
    wf.add("slow_in", ["b"], step_id="c")
    runner = cw.Runner(wf, home=home, reuse=False, cpu_budget=1)

    def listen(event):
        if event["kind"] == "state" and event["step"] == "a" \
                and event.get("state") == cw.RUNNING:
            runner.cancel()

    runner.on_event = listen
    result = runner.run()
    assert result.records["a"].state == cw.DONE
    assert result.records["b"].state == cw.CANCELLED
    assert result.records["c"].state == cw.CANCELLED
    assert result.status == cw.CANCELLED


# -- resource scheduling --------------------------------------------------------

def test_independent_steps_run_side_by_side_within_the_thread_budget(home, extra_ops):
    _, active = extra_ops
    wf = cw.Workflow("parallel")
    for i in range(4):
        wf.add("slow", step_id=f"s{i}", seconds=0.25)
    cw.Runner(wf, home=home, reuse=False, cpu_budget=2,
              memory_budget_mb=10_000).run()
    assert active["max"] == 2


def test_a_memory_budget_holds_steps_back_and_says_so(home, extra_ops):
    _, active = extra_ops
    wf = cw.Workflow("memory")
    for i in range(3):
        wf.add("slow", step_id=f"s{i}", seconds=0.15)
    events = []
    runner = cw.Runner(wf, home=home, reuse=False, cpu_budget=4,
                       on_event=events.append)
    # Each of these steps is estimated at the 1 MB floor; a budget of 1.5 MB
    # fits one at a time. The constructor's own floor is 16 MB, so the
    # budget is set on the runner directly.
    runner.memory_budget_mb = 1.5
    result = runner.run()
    assert result.status == cw.DONE
    assert active["max"] == 1, "steps ran together past the memory budget"
    assert any(e.get("state") == cw.WAITING for e in events)


# -- reuse ------------------------------------------------------------------------

def test_an_unchanged_step_is_reused_and_a_changed_one_runs(home, counts):
    first = cw.Runner(rna_workflow(counts), home=home).run()
    wf = rna_workflow(counts)
    wf.step("significant").params["value"] = "0.2"
    second = cw.Runner(wf, home=home).run()
    states = {k: r.state for k, r in second.records.items()}
    assert states["significant"] == cw.DONE
    assert {states[k] for k in ("counts", "normalised", "de", "samples")} == {cw.CACHED}
    assert first.output("de").equals(second.output("de"))


def test_a_step_that_writes_a_file_always_runs(home, counts, tmp_path):
    out = tmp_path / "out.csv"
    wf = cw.Workflow("write")
    wf.add("read_table", step_id="r", path=counts, index_column="gene")
    wf.add("write_table", ["r"], step_id="w", path=str(out))
    cw.Runner(wf, home=home).run()
    out.unlink()
    again = cw.Runner(wf, home=home).run()
    assert again.records["w"].state == cw.DONE
    assert out.is_file()


# -- analysis manifest ------------------------------------------------------------

def test_the_manifest_records_inputs_settings_outputs_and_software(home, counts):
    result = cw.Runner(rna_workflow(counts), home=home).run()
    manifest = cw.load_manifest(result.manifest_path)
    assert manifest["schema"] == cw.MANIFEST_SCHEMA
    files = manifest["input_files"]
    assert files[0]["path"] == counts
    assert files[0]["sha256"] == cw.sha256_file(counts)
    de = next(s for s in manifest["steps"] if s["id"] == "de")
    assert de["params"]["group_b"] == "t"
    assert len(de["output_sha256"]) == 64
    assert manifest["software"]["BIOINTELLIGENCE"]
    assert "pandas" in manifest["software"]


def test_something_else_is_not_mistaken_for_a_manifest(tmp_path):
    path = tmp_path / "x.json"
    path.write_text('{"schema": "other"}', encoding="utf-8")
    with pytest.raises(cw.WorkflowError):
        cw.load_manifest(path)


# -- provenance graph & re-run ----------------------------------------------------

def test_the_provenance_graph_uses_the_prov_vocabulary(home, counts):
    result = cw.Runner(rna_workflow(counts), home=home).run()
    manifest = cw.load_manifest(result.manifest_path)
    graph = cw.provenance_graph(manifest)
    for part in ("entity", "activity", "agent", "used", "wasGeneratedBy",
                 "wasDerivedFrom"):
        assert graph[part], part
    file_entity = f"file:{cw.sha256_file(counts)}"
    assert file_entity in graph["entity"]
    derived = {(d["prov:generatedEntity"], d["prov:usedEntity"])
               for d in graph["wasDerivedFrom"].values()}
    assert ("run:counts.csv", file_entity) in derived
    assert cw.lineage(manifest, "significant") == ["step de", "step counts",
                                                    f"file {counts}"]


def test_a_rerun_reuses_everything_when_nothing_changed(home, counts):
    result = cw.Runner(rna_workflow(counts), home=home).run()
    again, warnings = cw.rerun(result.manifest_path, home=home)
    assert warnings == []
    assert {r.state for r in again.records.values()} == {cw.CACHED}


def test_a_rerun_with_a_change_runs_only_what_depends_on_it(home, counts):
    result = cw.Runner(rna_workflow(counts), home=home).run()
    again, _ = cw.rerun(result.manifest_path, home=home,
                        changes={"samples": {"n_components": 3}})
    assert again.records["samples"].state == cw.DONE
    assert again.records["de"].state == cw.CACHED


def test_a_rerun_warns_when_an_input_file_changed(home, counts):
    result = cw.Runner(rna_workflow(counts), home=home).run()
    frame = pd.read_csv(counts, index_col=0)
    frame.iloc[0, 0] += 1000
    frame.to_csv(counts)
    again, warnings = cw.rerun(result.manifest_path, home=home)
    assert any("changed" in w for w in warnings)
    assert again.records["counts"].state == cw.DONE


# -- reproducibility bundle ---------------------------------------------------------

def test_the_bundle_holds_what_someone_needs_to_repeat_the_run(home, counts, tmp_path):
    result = cw.Runner(rna_workflow(counts), home=home).run()
    path = cw.write_bundle(result.manifest_path, tmp_path / "b.zip", include_inputs=True)
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for needed in ("workflow.json", "manifest.json", "provenance.json",
                       "environment.txt", "README.txt", "ro-crate-metadata.json"):
            assert needed in names, needed
        assert any(n.startswith("outputs/") and n.endswith(".csv") for n in names)
        assert any(n.startswith("inputs/") for n in names)
        workflow = json.loads(z.read("workflow.json"))
    assert cw.Workflow.from_dict(workflow).validate() == []


def test_the_bundle_leaves_inputs_out_unless_asked(home, counts, tmp_path):
    result = cw.Runner(rna_workflow(counts), home=home).run()
    path = cw.write_bundle(result.manifest_path, tmp_path / "b.zip")
    with zipfile.ZipFile(path) as z:
        assert not any(n.startswith("inputs/") for n in z.namelist())


# -- FAIR / RO-Crate --------------------------------------------------------------------

def test_the_ro_crate_has_the_properties_the_specification_requires(home, counts,
                                                                    tmp_path):
    result = cw.Runner(rna_workflow(counts), home=home).run()
    meta_path = cw.write_ro_crate(result.manifest_path, tmp_path / "crate",
                                  license_url="https://spdx.org/licenses/MIT",
                                  license_name="MIT License", author="A. Researcher")
    crate = json.loads(open(meta_path, encoding="utf-8").read())
    assert crate["@context"] == cw.RO_CRATE_CONTEXT
    graph = {e["@id"]: e for e in crate["@graph"]}
    descriptor = graph["ro-crate-metadata.json"]
    assert descriptor["about"] == {"@id": "./"}
    assert descriptor["conformsTo"] == {"@id": cw.RO_CRATE_SPEC}
    root = graph["./"]
    assert "Dataset" in (root["@type"] if isinstance(root["@type"], list)
                         else [root["@type"]])
    for key in ("name", "description", "datePublished", "license"):
        assert root.get(key), key
    for part in root["hasPart"]:
        entity = graph[part["@id"]]
        assert entity["@type"] == "File"
        assert (tmp_path / "crate" / part["@id"]).is_file(), part["@id"]
    actions = [e for e in graph.values() if e["@type"] == "CreateAction"]
    assert len(actions) == len(result.records)


def test_a_crate_states_no_licence_unless_one_is_chosen(home, counts, tmp_path):
    result = cw.Runner(rna_workflow(counts), home=home).run()
    meta_path = cw.write_ro_crate(result.manifest_path, tmp_path / "crate")
    crate = json.loads(open(meta_path, encoding="utf-8").read())
    root = next(e for e in crate["@graph"] if e["@id"] == "./")
    assert "license" not in root


# -- templates & history -------------------------------------------------------------

def test_templates_keep_the_built_in_ones_and_save_the_users(home, counts):
    store = cw.TemplateStore(home)
    assert set(cw.BUILTIN_TEMPLATES) <= set(store.names())
    with pytest.raises(cw.WorkflowError):
        store.save(cw.BUILTIN_TEMPLATES["Merge two tables"])
    with pytest.raises(cw.WorkflowError):
        store.delete("Merge two tables")
    wf = rna_workflow(counts)
    wf.name = "My RNA run"
    store.save(wf)
    assert "My RNA run" in store.names()
    assert store.load("My RNA run").step("counts").params["path"] == counts
    store.delete("My RNA run")
    assert "My RNA run" not in store.names()


def test_every_built_in_template_is_a_valid_graph():
    for wf in cw.BUILTIN_TEMPLATES.values():
        problems = [p for p in wf.validate() if "path" not in p and "group" not in p
                    and "column" not in p and "needs" not in p]
        assert not problems, (wf.name, problems)
        wf.order()


def test_the_history_lists_runs_newest_first_and_counts_reuse(home, counts):
    cw.Runner(rna_workflow(counts), home=home).run()
    time.sleep(1.1)
    cw.Runner(rna_workflow(counts), home=home).run()
    runs = cw.RunHistory(home).runs()
    assert len(runs) == 2
    assert runs[0]["run_id"] > runs[1]["run_id"]
    assert runs[0]["reused"] == runs[0]["steps"]
    assert runs[1]["reused"] == 0
    assert cw.RunHistory(home).clear_cache() > 0


# -- the page ----------------------------------------------------------------------------

def test_the_workflows_page_runs_its_example_and_shares_it(qapp, tmp_path, monkeypatch):
    from biointel import core_examples
    from biointel.mod_workflow import WorkflowPanel
    page = WorkflowPanel(None, home=tmp_path / "home")
    outcome = core_examples.apply(page)
    assert not outcome["not_found"]
    assert page.problems.text() == "Ready to run."
    page.start_run()
    assert page.wait(60)
    qapp.processEvents()
    qapp.processEvents()
    assert "done" in page.run_status.text()
    assert page.history_table.rowCount() == 1
    assert page.rerun_btn.isEnabled()
    page.lineage_step.setCurrentText("significant")
    text = page.lineage.toPlainText()
    assert "step de" in text and "file" in text and '"<"' in text
    bundle = page.write_bundle_to(str(tmp_path / "b.zip"))
    assert zipfile.is_zipfile(bundle)
    crate = page.write_crate_to(str(tmp_path / "crate"))
    assert crate.endswith("ro-crate-metadata.json")
    page.deleteLater()


def test_the_build_tab_adds_edits_and_removes_a_step(qapp, tmp_path):
    from biointel.mod_workflow import WorkflowPanel
    page = WorkflowPanel(None, home=tmp_path / "home")
    page._start_empty()
    page.add_op.setCurrentIndex(page.add_op.findData("read_table"))
    page._add_step()
    page.add_op.setCurrentIndex(page.add_op.findData("summarise"))
    page._add_step()
    assert [s.operation for s in page.workflow.steps] == ["read_table", "summarise"]
    assert page.workflow.steps[1].inputs == [page.workflow.steps[0].id]
    page.steps.selectRow(0)
    page._editors["__id__"].setText("raw")
    page._editors["path"].line.setText("data.csv")
    page._apply_step()
    assert page.workflow.steps[0].id == "raw"
    assert page.workflow.steps[0].params["path"] == "data.csv"
    assert page.workflow.steps[1].inputs == ["raw"], "renaming broke the link"
    page.steps.selectRow(1)
    page._remove_step()
    assert len(page.workflow.steps) == 1
    page.deleteLater()
