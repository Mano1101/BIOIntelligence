"""Watching a simulation run, and the options that used to exist twice."""
import numpy as np
import pytest

from biointel import core_sim as sim


ODE_PRESETS = [name for name, preset in sim.PRESETS.items()
               if preset["kind"] == "ode"]


@pytest.mark.parametrize("name", ODE_PRESETS)
def test_what_is_kept_is_identical_to_one_unbroken_solve(name):
    """The streamed curve is a preview; the kept curve must be exact."""
    model = sim.parse_model_text(sim.PRESETS[name]["text"])
    model.compile()
    one = sim.simulate_ode(model, t_end=120.0, n_points=400)
    live = sim.simulate_ode_live(model, t_end=120.0, n_points=400, chunks=12)
    assert np.array_equal(one.t, live.t)
    assert np.allclose(one.y, live.y, atol=0, rtol=0)


def test_the_run_is_handed_back_in_pieces_as_it_goes():
    model = sim.parse_model_text(sim.PRESETS[ODE_PRESETS[0]]["text"])
    model.compile()
    seen = []
    sim.simulate_ode_live(model, t_end=100.0, n_points=400, chunks=10,
                          on_chunk=lambda info: seen.append(info))
    assert len(seen) == 10
    fractions = [round(info["fraction"], 3) for info in seen]
    assert fractions == sorted(fractions)
    assert fractions[-1] == pytest.approx(1.0)
    # each piece carries more of the curve than the one before
    lengths = [info["y"].shape[1] for info in seen]
    assert lengths == sorted(lengths)
    assert lengths[0] < lengths[-1]
    for info in seen:
        assert info["y"].shape[0] == len(info["species"])
        assert len(info["t"]) == info["y"].shape[1]


def test_a_streamed_run_can_be_stopped_and_says_so():
    model = sim.parse_model_text(sim.PRESETS[ODE_PRESETS[0]]["text"])
    model.compile()
    calls = {"n": 0}

    def stop_after_three():
        calls["n"] += 1
        return calls["n"] > 3

    result = sim.simulate_ode_live(model, t_end=1000.0, n_points=800,
                                   chunks=20, should_stop=stop_after_three)
    assert result.stopped is True
    assert result.t[-1] < 1000.0            # it did not reach the end
    assert len(result.t) > 1                # but it kept what it computed


def test_without_the_exact_pass_the_streamed_curve_is_what_comes_back():
    model = sim.parse_model_text(sim.PRESETS[ODE_PRESETS[0]]["text"])
    model.compile()
    one = sim.simulate_ode(model, t_end=120.0, n_points=400)
    streamed = sim.simulate_ode_live(model, t_end=120.0, n_points=400,
                                     chunks=12, exact_final=False)
    assert streamed.stopped is False
    # close, but not the same grid: this is why exact_final exists
    assert not np.array_equal(one.t, streamed.t)


def test_the_model_that_moved_off_the_research_hub_is_now_a_preset():
    name = "Illustrative stimulus to cytokine mRNA (uncalibrated)"
    assert name in sim.PRESETS
    text = sim.PRESETS[name]["text"]
    assert "NOT fitted" in text          # it must not look like a real model
    model = sim.parse_model_text(text)
    model.compile()
    assert set(model.species) == {"NFkB_cytoplasm", "NFkB_nucleus",
                                  "cytokine_mRNA"}


def test_that_preset_reproduces_the_code_it_replaced():
    """Moving a capability must not change its numbers."""
    from biointel import core_virtual_cell
    name = "Illustrative stimulus to cytokine mRNA (uncalibrated)"
    model = sim.parse_model_text(sim.PRESETS[name]["text"])
    model.compile()
    result = sim.simulate_ode(model, t_end=240.0, n_points=241)
    old = core_virtual_cell.simulate_virtual_cell(240.0, 0.01, 1.0)["results"][-1]
    for index, species in enumerate(result.species):
        assert float(result.y[index][-1]) == pytest.approx(old[species],
                                                           rel=1e-3)


def test_the_two_sample_size_functions_now_share_one_implementation():
    from biointel import core_stats, core_advanced_design
    for effect in (0.2, 0.5, 0.8, 1.5):
        plain = core_stats.sample_size_ttest(effect, power=0.8, alpha=0.05)
        reported = core_advanced_design.sample_size_ttest(effect, 0.05, 0.8)
        assert reported["n_group1_exact"] == pytest.approx(plain, rel=1e-12)


def test_the_three_delta_delta_ct_paths_agree():
    """They are kept for their different output shapes, not different maths."""
    import numpy as np
    from biointel import core_stats, core_molecular_assays, core_molecular_workbench
    data = {"control": [(25.1, 22.0), (25.3, 22.1), (24.9, 21.9)],
            "treated": [(23.3, 22.0), (23.5, 22.2), (23.1, 21.8)]}
    target = {g: [t for t, _ in pairs] for g, pairs in data.items()}
    reference = {g: [r for _, r in pairs] for g, pairs in data.items()}
    rows = [{"sample_id": f"{g}_{i}", "group": g, "gene": gene, "ct": ct}
            for g, pairs in data.items()
            for i, (t, r) in enumerate(pairs, 1)
            for gene, ct in (("TP53", t), ("ACTB", r))]
    first = core_stats.delta_delta_ct(target, reference, "control")
    second = core_molecular_assays.qpcr_delta_delta_ct(rows, "ACTB", "control")
    by_group = {}
    for row in second:
        by_group.setdefault(row["group"], []).append(row["delta_delta_ct"])
    third = core_molecular_workbench.qpcr_delta_delta_ct(
        [{"sample": f"{g}_{i}", "group": g, "target_ct": t, "reference_ct": r}
         for g, pairs in data.items() for i, (t, r) in enumerate(pairs, 1)],
        "ACTB", "control")
    third_fold = {row["group"]: row["fold_change_2^-ddCt"]
                  for row in third["groups"]}
    for group in ("control", "treated"):
        from_assays = 2 ** -float(np.mean(by_group[group]))
        assert from_assays == pytest.approx(first.fold[group], rel=1e-9)
        assert third_fold[group] == pytest.approx(first.fold[group], rel=1e-9)


def test_docking_is_offered_from_one_place():
    """It was a form on the Discovery Lab that needed Vina to do anything."""
    import ast
    import pathlib
    source = pathlib.Path("biointel/mod_discovery.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    names = {node.name for node in ast.walk(tree)
             if isinstance(node, ast.FunctionDef)}
    assert "run_docking" not in names
    assert "check_vina" not in names
    assert "core_docking" not in source
    # and the page says where it went
    assert "Molecular Docking" in source


def test_the_pages_that_moved_something_say_where_it_went():
    import pathlib
    for module, page in (("mod_assays.py", "Transcriptomics"),
                         ("mod_discovery.py", "Molecular Docking"),
                         ("mod_research_hub.py", "Simulation")):
        source = pathlib.Path("biointel") .joinpath(module).read_text(encoding="utf-8")
        assert "moved_notice" in source, module
        assert page in source, module
