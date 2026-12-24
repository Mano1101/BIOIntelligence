"""The funnel has to save time, keep the right ligands, and admit what it lost.

The dangerous failure of a precision funnel is silent: the cheap stage throws
away the best ligand, the expensive stage scores what is left very carefully,
and the report looks exactly as it would have if nothing had been lost. These
tests check the arithmetic, and they check that the report says what it does
not know.
"""
import pytest

from biointel import core_dock_staged as staged


# ---------------------------------------------------------------- ranking

def test_ranking_puts_the_most_negative_first():
    ranks = staged._rank({"a": -5.0, "b": -9.0, "c": -1.0})
    assert ranks == {"b": 1, "a": 2, "c": 3}


def test_ties_share_a_rank():
    ranks = staged._rank({"a": -5.0, "b": -5.0, "c": -1.0})
    assert ranks["a"] == ranks["b"] == 1
    assert ranks["c"] == 3


def test_spearman_is_one_for_the_same_order():
    first = {"a": -9.0, "b": -5.0, "c": -1.0}
    second = {"a": -8.0, "b": -4.0, "c": -2.0}
    assert staged.spearman(first, second) == pytest.approx(1.0)


def test_spearman_is_minus_one_for_the_reverse():
    first = {"a": -9.0, "b": -5.0, "c": -1.0}
    second = {"a": -1.0, "b": -5.0, "c": -9.0}
    assert staged.spearman(first, second) == pytest.approx(-1.0)


def test_spearman_declines_to_answer_on_too_little_data():
    assert staged.spearman({"a": 1.0}, {"a": 1.0}) is None
    assert staged.spearman({"a": 1.0, "b": 2.0}, {"a": 1.0, "b": 2.0}) is None


def test_spearman_declines_when_every_score_is_the_same():
    flat = {"a": -5.0, "b": -5.0, "c": -5.0}
    assert staged.spearman(flat, {"a": -1.0, "b": -2.0, "c": -3.0}) is None


# ------------------------------------------------------------ the funnel

class FakeEngine:
    """Stands in for the docking engine so the funnel can be tested on its own.

    Scores come from a table, so a run is instant and the right answer is
    known. The refinement is allowed to score differently from the screen,
    which is the whole point: that is where a funnel can go wrong.
    """

    def __init__(self, screen, refine):
        self.screen, self.refine = screen, refine
        self.calls = []

    def dock(self, receptor, ligand, centre, size, conformers, restarts,
             keep_poses, spacing, should_stop=None, **kwargs):
        table = self.refine if restarts > 10 else self.screen
        self.calls.append((ligand, "refine" if restarts > 10 else "screen"))
        score = table.get(ligand)
        if score is None:
            return {"poses": []}
        return {"poses": [{"score_kcal_per_mol": score, "rank": 1}
                          for _ in range(keep_poses)]}


@pytest.fixture
def fake(monkeypatch):
    def _install(screen, refine):
        engine = FakeEngine(screen, refine)
        monkeypatch.setattr(staged.engine, "dock", engine.dock)
        return engine
    return _install


LIGANDS = {name: name for name in "abcdefgh"}


def test_only_the_carried_ligands_are_refined(fake):
    screen = {name: -float(10 - index) for index, name in enumerate("abcdefgh")}
    engine = fake(screen, screen)
    report = staged.staged_dock("receptor", LIGANDS, (0, 0, 0), (10, 10, 10),
                                keep_fraction=0.25)
    refined = [name for name, stage in engine.calls if stage == "refine"]
    assert len(refined) == 3                      # 25% of 8, floored at three
    assert set(refined) == {"a", "b", "c"}        # the best three by the screen
    assert report["cost"]["ligands_screened"] == 8
    assert report["cost"]["ligands_refined"] == 3


def test_a_small_set_is_not_cut_to_nothing(fake):
    fake({"a": -3.0, "b": -2.0, "c": -1.0}, {"a": -3.0, "b": -2.0, "c": -1.0})
    report = staged.staged_dock("receptor", {"a": "a", "b": "b", "c": "c"},
                                (0, 0, 0), (10, 10, 10), keep_fraction=0.01)
    assert report["cost"]["ligands_refined"] == 3


def test_the_refinement_can_reorder_what_the_screen_ranked(fake):
    screen = {"a": -9.0, "b": -8.0, "c": -7.0, "d": -1.0}
    refine = {"a": -5.0, "b": -9.5, "c": -7.2, "d": -1.0}
    fake(screen, refine)
    report = staged.staged_dock("receptor", {k: k for k in "abcd"},
                                (0, 0, 0), (10, 10, 10), keep_fraction=0.75)
    rows = {row["ligand"]: row for row in report["ligands"]}
    assert rows["b"]["refined_rank"] == 1
    assert rows["a"]["screen_rank"] == 1 and rows["a"]["refined_rank"] == 3
    assert report["best_ligand"] == "b"
    assert report["funnel"]["rank_agreement_on_the_refined_set"] < 1.0


def test_the_check_names_the_ligand_the_screen_threw_away(fake):
    """The failure the report exists to expose."""
    screen = {"a": -9.0, "b": -8.0, "c": -7.0, "d": -6.0,
              "e": -5.0, "f": -4.0, "g": -3.0, "h": -0.5}
    refine = dict(screen)
    refine["h"] = -20.0                  # the best ligand, ranked last cheaply
    fake(screen, refine)
    report = staged.staged_dock("receptor", LIGANDS, (0, 0, 0), (10, 10, 10),
                                keep_fraction=0.25, check_against_full=True)
    top = report["funnel"]["top_1_recovered_by_the_screen"]
    assert top["missed"] == ["h"]
    assert top["recovery"] == 0.0
    assert any("discarded h" in line for line in report["summary"])


def test_without_the_check_the_report_says_the_loss_is_unknown(fake):
    fake({name: -float(10 - i) for i, name in enumerate("abcdefgh")},
         {name: -float(10 - i) for i, name in enumerate("abcdefgh")})
    report = staged.staged_dock("receptor", LIGANDS, (0, 0, 0), (10, 10, 10))
    assert report["funnel"]["checked_against_refining_everything"] is False
    assert "not zero merely because none are listed" in report["funnel"]["check_note"]
    assert any("not measured" in line for line in report["summary"])
    assert not any(key.startswith("top_") for key in report["funnel"])


def test_a_ligand_that_fails_is_reported_not_dropped(fake):
    fake({"a": -9.0, "b": -8.0, "c": -7.0}, {"a": -9.0, "b": -8.0, "c": -7.0})
    ligands = {"a": "a", "b": "b", "c": "c", "bad": "not-in-the-table"}
    report = staged.staged_dock("receptor", ligands, (0, 0, 0), (10, 10, 10))
    assert "bad" in report["errors"]
    assert "no pose" in report["errors"]["bad"]
    assert report["ligand_count"] == 4
    assert report["cost"]["ligands_screened"] == 3


def test_no_ligand_scoring_at_all_is_an_error_not_an_empty_report(fake):
    fake({}, {})
    with pytest.raises(ValueError) as problem:
        staged.staged_dock("receptor", LIGANDS, (0, 0, 0), (10, 10, 10))
    assert "nothing to refine" in str(problem.value)


def test_an_empty_ligand_set_is_refused():
    with pytest.raises(ValueError):
        staged.staged_dock("receptor", {}, (0, 0, 0), (10, 10, 10))


def test_an_impossible_fraction_is_refused(fake):
    fake({"a": -1.0}, {"a": -1.0})
    for fraction in (0.0, -0.5, 1.5):
        with pytest.raises(ValueError):
            staged.staged_dock("receptor", LIGANDS, (0, 0, 0), (10, 10, 10),
                               keep_fraction=fraction)


def test_the_stages_differ_in_effort_and_the_report_says_by_how_much(fake):
    fake({name: -float(10 - i) for i, name in enumerate("abcdefgh")},
         {name: -float(10 - i) for i, name in enumerate("abcdefgh")})
    report = staged.staged_dock("receptor", LIGANDS, (0, 0, 0), (10, 10, 10))
    screen, refine = report["stages"]["screen"], report["stages"]["refine"]
    assert refine["conformers"] > screen["conformers"]
    assert refine["restarts"] > screen["restarts"]
    assert refine["spacing"] < screen["spacing"]
    assert "ligands_refined" in report["cost"]


def test_stage_settings_can_be_overridden(fake):
    engine = fake({"a": -3.0, "b": -2.0, "c": -1.0},
                  {"a": -3.0, "b": -2.0, "c": -1.0})
    report = staged.staged_dock(
        "receptor", {"a": "a", "b": "b", "c": "c"}, (0, 0, 0), (10, 10, 10),
        stages={"refine": {"conformers": 40}})
    assert report["stages"]["refine"]["conformers"] == 40
    assert report["stages"]["refine"]["restarts"] == staged.STAGES["refine"]["restarts"]


def test_the_report_does_not_claim_the_expensive_stage_scores_differently(fake):
    fake({"a": -3.0, "b": -2.0, "c": -1.0}, {"a": -3.0, "b": -2.0, "c": -1.0})
    report = staged.staged_dock("receptor", {"a": "a", "b": "b", "c": "c"},
                                (0, 0, 0), (10, 10, 10))
    text = (report["method"] + report["limitations"]).lower()
    assert "same scoring function" in text
    assert "not the glide sp-to-xp step" in text
    assert "not a binding affinity" in text


def test_glide_is_named_as_something_this_does_not_include():
    sources = staged.reference()
    joined = " ".join(entry["citation"] for entry in sources)
    assert "Glide is commercial software" in joined
    assert "neither included in nor reimplemented" in joined
    assert any(entry["doi"] == "10.1002/jcc.21334" for entry in sources)


def test_stopping_part_way_leaves_what_was_done(fake):
    fake({name: -float(10 - i) for i, name in enumerate("abcdefgh")},
         {name: -float(10 - i) for i, name in enumerate("abcdefgh")})
    seen = {"n": 0}

    def should_stop():
        seen["n"] += 1
        return seen["n"] > 4

    report = staged.staged_dock("receptor", LIGANDS, (0, 0, 0), (10, 10, 10),
                                should_stop=should_stop)
    assert report["cost"]["ligands_screened"] < 8


# ---------------------------------------------------------- the GUI side

@pytest.fixture
def panel(qapp):
    from biointel.mod_docking import DockingPanel
    return DockingPanel()


def test_the_tab_sits_next_to_docking(panel):
    labels = [panel.tabs.tabText(i) for i in range(panel.tabs.count())]
    assert "Staged precision" in labels
    assert labels.index("Staged precision") == labels.index("Dock") + 1


def test_the_controls_are_connected(panel):
    for button in (panel.btn_staged_run, panel.btn_staged_export):
        assert button.receivers("2clicked()") > 0, button.text()
    assert not panel.btn_staged_stop.isEnabled()
    assert panel.staged_fraction.value() == pytest.approx(0.25)
    assert panel.staged_refine_restarts.value() > panel.staged_screen_restarts.value()


def test_ligand_lines_are_read_with_and_without_names(panel):
    parsed = panel.parse_ligand_lines(
        "benzamidine = NC(=N)c1ccccc1\n"
        "Cc1ccccc1\n"
        "# a comment\n"
        "\n"
        "  aspirin  =  CC(=O)Oc1ccccc1C(=O)O  \n")
    assert parsed["benzamidine"] == "NC(=N)c1ccccc1"
    assert parsed["aspirin"] == "CC(=O)Oc1ccccc1C(=O)O"
    assert "Cc1ccccc1" in parsed.values()
    assert len(parsed) == 3


def test_a_repeated_name_does_not_overwrite_the_first(panel):
    parsed = panel.parse_ligand_lines("x = CCO\nx = CCC")
    assert len(parsed) == 2


def test_one_ligand_is_refused_with_a_reason(panel, monkeypatch, tmp_path):
    shown = {}
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *args, **kwargs: shown.update(message=args[2]))
    receptor = tmp_path / "r.pdb"
    receptor.write_text(
        "ATOM      1  CA  ALA A   1       0.000   0.000   0.000  1.00  0.00           C\n",
        encoding="utf-8")
    panel.rec_path.setText(str(receptor))
    panel.staged_ligands.setPlainText("only = CCO")
    panel.run_staged()
    assert "at least two" in shown["message"]


def test_the_table_fills_from_a_report(panel):
    report = {
        "ligands": [
            {"ligand": "a", "screen_score": -9.0, "screen_rank": 1,
             "carried_forward": True, "refined_score": -9.4, "refined_rank": 1,
             "score_change": -0.4, "pose_count": 5, "seconds": {}, "error": ""},
            {"ligand": "b", "screen_score": -2.0, "screen_rank": 2,
             "carried_forward": False, "refined_score": None,
             "refined_rank": None, "score_change": None, "pose_count": 0,
             "seconds": {}, "error": ""},
        ],
        "ligand_count": 2, "stages": staged.STAGES,
        "funnel": {"keep_fraction": 0.5, "carried_forward": ["a"],
                   "rank_agreement_on_the_refined_set": None,
                   "checked_against_refining_everything": False,
                   "check_note": "not measured"},
        "cost": {"ligands_screened": 2, "ligands_refined": 1,
                 "refinement_cost_ratio": 6.0},
        "best_ligand": "a", "best_score": -9.4, "errors": {},
        "summary": ["2 ligand(s) screened, 1 refined."],
        "method": "m", "limitations": "l", "reference": staged.reference(),
    }
    panel._staged_done(report)
    assert panel.staged_table.rowCount() == 2
    assert panel.staged_table.item(0, 0).text() == "a"
    assert panel.staged_table.item(0, 3).text() == "-9.400"
    assert panel.staged_table.item(1, 6).text() == "screened only"
    assert "screened" in panel.staged_status.text()


def test_export_without_a_run_says_so(panel, monkeypatch):
    shown = {}
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *args, **kwargs: shown.update(message=args[2]))
    panel.export_staged()
    assert "staged docking" in shown["message"].lower()
