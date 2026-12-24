"""The two new pages: the Biomni agent connector and the Packages centre.

The Biomni tests are mostly about what must *not* happen — no key in the
source, no personal session shipped, no answer presented as this
application's own, no blocking on a task that Phylo say can run for hours.
No test here reaches the network.
"""
import pytest

from biointel import core_biomni as biomni
from biointel import core_resources as resources


# ===========================================================================
# the API shape
# ===========================================================================

def responder(*answers):
    """Returns the queued answers in order, recording what was asked."""
    calls = []

    def call(url, body=None, token="", **kwargs):
        calls.append({"url": url, "body": body, "token": token})
        answer = answers[min(len(calls) - 1, len(answers) - 1)]
        if isinstance(answer, BaseException):
            raise answer
        return {"data": answer}

    call.calls = calls
    return call


def seams(getter, poster=None):
    return {"fetcher": getter, "poster": poster or getter}


def test_the_base_url_is_the_api_host_not_the_web_app():
    """An earlier draft posted to the web app's host, which has no such
    endpoint, so the feature could never have worked."""
    assert biomni.base_url() == "https://api.phylo.bio/v1"
    assert "biomni.phylo.bio" not in biomni.base_url()


def test_no_api_key_is_built_into_the_application(monkeypatch):
    monkeypatch.delenv("PHYLO_API_KEY", raising=False)
    assert biomni.configured() is False
    with pytest.raises(biomni.NoApiKey) as problem:
        biomni.api_key()
    message = str(problem.value)
    assert "Settings -> API Keys" in message
    assert "Nothing is sent until a key is supplied" in message


def test_the_key_comes_from_the_environment_when_not_typed(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "from-the-environment")
    assert biomni.api_key() == "from-the-environment"
    assert biomni.api_key("typed-in") == "typed-in", "a typed key wins"


def test_no_personal_project_or_session_is_shipped():
    """A session id compiled into an installer would point every other
    installation at one person's account."""
    import inspect

    from biointel import mod_biomni

    for module in (biomni, mod_biomni):
        source = inspect.getsource(module)
        assert "proj_" not in source, f"{module.__name__} ships a project id"
        assert "sess_" not in source, f"{module.__name__} ships a session id"
        assert "tsk_" not in source


def test_the_question_travels_in_initial_messages(monkeypatch):
    """Not as a bare {"question": ...} POST: the API takes a task whose first
    message is the question."""
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    call = responder({"id": "prj_1"},
                     {"id": "tsk_1", "status": "running"},
                     {"status": "completed",
                      "assistant_message": {"content": [
                          {"type": "text", "text": "the answer"}]}})
    report = biomni.ask("what is EGFR?", sleep=lambda s: None, **seams(call))

    created = call.calls[1]
    assert created["url"].endswith("/experimental/tasks")
    assert created["body"]["initial_messages"] == [
        {"role": "user", "content": "what is EGFR?"}]
    assert created["body"]["project_id"] == "prj_1"
    assert report["answer"] == "the answer"


def test_every_request_carries_the_key_as_a_bearer_token(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "secret-key")
    call = responder({"id": "prj_1"}, {"id": "tsk_1", "status": "running"},
                     {"status": "completed", "answer": "x"})
    biomni.ask("q", sleep=lambda s: None, **seams(call))
    assert all(row["token"] == "secret-key" for row in call.calls)


def test_the_key_is_never_put_in_a_url(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "secret-key")
    call = responder({"id": "prj_1"}, {"id": "tsk_1", "status": "running"},
                     {"status": "completed", "answer": "x"})
    biomni.ask("q", sleep=lambda s: None, **seams(call))
    for row in call.calls:
        assert "secret-key" not in row["url"], \
            "a key in a query string ends up in server logs"


def test_an_existing_project_is_used_rather_than_a_new_one(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    call = responder({"id": "tsk_1", "status": "running"},
                     {"status": "completed", "answer": "x"})
    report = biomni.ask("q", project_id="prj_mine", sleep=lambda s: None,
                        **seams(call))
    assert report["created_project"] is False
    assert report["project_id"] == "prj_mine"
    assert not any(row["url"].endswith("/projects") for row in call.calls)


# ===========================================================================
# polling — the part that must not block
# ===========================================================================

def test_a_task_still_running_is_not_an_error_and_not_an_empty_answer(
        monkeypatch):
    """Phylo's documentation says a task can run for hours."""
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    call = responder({"id": "prj_1"}, {"id": "tsk_1", "status": "running"},
                     {"status": "running"})
    clock = [0.0]

    def now():
        clock[0] += 10
        return clock[0]

    report = biomni.ask("q", wait_seconds=5, sleep=lambda s: None, now=now,
                        **seams(call))
    assert report["ok"] is True
    assert report["finished"] is False
    assert report["answer"] == ""
    assert "can run for hours" in report["still_running"]
    assert report["task_id"] == "tsk_1"
    assert "error" not in report


def test_polling_stops_as_soon_as_the_task_finishes(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    answers = [{"id": "prj_1"}, {"id": "tsk_1", "status": "running"},
               {"status": "running"}, {"status": "running"},
               {"status": "completed", "answer": "done"}]
    calls = []

    def call(url, body=None, token="", **kwargs):
        calls.append(url)
        return {"data": answers[min(len(calls) - 1, len(answers) - 1)]}

    report = biomni.ask("q", wait_seconds=600, sleep=lambda s: None,
                        **seams(call))
    assert report["finished"] is True
    assert report["polls"] == 3
    assert report["answer"] == "done"


def test_a_failed_task_says_so_and_keeps_whatever_text_there_was(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    call = responder({"id": "prj_1"}, {"id": "tsk_1", "status": "running"},
                     {"status": "failed", "answer": "got this far"})
    report = biomni.ask("q", sleep=lambda s: None, **seams(call))
    assert report["ok"] is False
    assert "ended as failed" in report["error"]
    assert report["answer"] == "got this far"


def test_a_completed_task_with_no_readable_answer_does_not_claim_silence(
        monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    call = responder({"id": "prj_1"}, {"id": "tsk_1", "status": "running"},
                     {"status": "completed", "unexpected": "shape"})
    report = biomni.ask("q", sleep=lambda s: None, **seams(call))
    assert report["ok"] is False
    assert "shape this build reads" in report["error"]
    assert "open it in Biomni Lab rather than asking again" in report["error"]


def test_the_report_links_to_the_task_so_nothing_is_lost(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    call = responder({"id": "prj_1"}, {"id": "tsk_1", "status": "running"},
                     {"status": "completed", "answer": "x"})
    report = biomni.ask("q", sleep=lambda s: None, **seams(call))
    assert report["task_url"] == \
        "https://biomni.phylo.bio/projects/prj_1/tasks/tsk_1"


# ===========================================================================
# reading the answer out of whatever shape arrives
# ===========================================================================

@pytest.mark.parametrize("payload,expected", [
    ({"assistant_message": {"content": [{"type": "text", "text": "hello"}]}},
     "hello"),
    ({"assistant_message": {"content": [{"type": "text", "text": "a"},
                                        {"type": "text", "text": "b"}]}},
     "a\nb"),
    ({"message_result": {"assistant_message": {"content": "flat"}}}, "flat"),
    ({"answer": "direct"}, "direct"),
    ({"messages": [{"role": "user", "content": "q"},
                   {"role": "assistant", "content": "the reply"}]},
     "the reply"),
])
def test_the_answer_is_found_in_the_shapes_the_api_uses(payload, expected):
    assert biomni.answer_text(payload) == expected


@pytest.mark.parametrize("payload", [
    None, {}, {"status": "running"}, [], "", {"content": []},
    {"assistant_message": {"content": [{"type": "image", "url": "x"}]}},
])
def test_an_unreadable_payload_yields_nothing_rather_than_a_guess(payload):
    assert biomni.answer_text(payload) == ""


def test_a_tool_call_block_is_not_mistaken_for_the_answer():
    payload = {"assistant_message": {"content": [
        {"type": "tool_use", "name": "search", "input": {"q": "x"}},
        {"type": "text", "text": "the real answer"}]}}
    assert biomni.answer_text(payload) == "the real answer"


# ===========================================================================
# errors
# ===========================================================================

def test_a_rejected_key_is_reported_as_a_key_problem(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "stale")

    def call(url, body=None, token="", **kwargs):
        raise resources.ResourceError("no", url=url, status=401)

    with pytest.raises(biomni.BiomniProblem) as problem:
        biomni.create_project("x", **seams(call))
    assert "rejected the API key" in str(problem.value)


def test_a_network_failure_is_passed_through_readably(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "k")

    def call(url, body=None, token="", **kwargs):
        raise resources.Offline("could not be reached", url=url)

    with pytest.raises(biomni.BiomniProblem) as problem:
        biomni.create_project("x", **seams(call))
    assert "could not be reached" in str(problem.value)


def test_an_empty_question_is_refused_before_anything_is_sent(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    call = responder({"id": "prj_1"})
    with pytest.raises(ValueError):
        biomni.start_task("   ", "prj_1", **seams(call))
    assert call.calls == []


def test_a_task_without_a_project_is_refused(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    with pytest.raises(ValueError) as problem:
        biomni.start_task("q", "", **seams(responder({})))
    assert "needs a project" in str(problem.value)


def test_a_missing_task_id_is_not_silently_retried(monkeypatch):
    """Asking twice could run the agent's billed work twice."""
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    call = responder({"status": "running"})
    with pytest.raises(biomni.BiomniProblem) as problem:
        biomni.start_task("q", "prj_1", **seams(call))
    assert "check Biomni Lab before asking again" in str(problem.value)


def test_a_follow_up_says_the_reply_may_be_incomplete(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    call = responder({"assistant_message": {"content": "partial so far"}})
    report = biomni.follow_up("tsk_1", "and then?", **seams(call))
    assert report["answer"] == "partial so far"
    assert "may be incomplete" in report["note"]


def test_result_files_warn_that_their_links_expire(monkeypatch):
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    call = responder({"data": [{"name": "out.vcf",
                                "download_url": "https://x/y"}]})
    report = biomni.results("tsk_1", **seams(call))
    assert report["files"][0]["name"] == "out.vcf"
    assert "short-lived" in report["note"]


# ===========================================================================
# what it refuses to claim
# ===========================================================================

def test_the_limitations_say_the_answer_is_not_validated_here():
    text = biomni.LIMITATIONS
    assert "not validated by it" in text
    assert "nothing here checks whether it is right" in text
    assert "do not send unpublished or confidential data" in text
    assert "not cached" in text


def test_nothing_from_biomni_is_cached(monkeypatch, tmp_path):
    """These are the user's own conversations, and an agent still working
    would make a cached answer wrong as well as stale."""
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PHYLO_API_KEY", "k")
    from biointel import core_cache as cache

    call = responder({"id": "prj_1"}, {"id": "tsk_1", "status": "running"},
                     {"status": "completed", "answer": "x"})
    biomni.ask("q", sleep=lambda s: None, **seams(call))
    assert cache.status()["entries"] == 0


def test_the_phylo_host_is_on_the_allowlist_and_a_lookalike_is_not():
    assert resources.check_url(
        "https://api.phylo.bio/v1/projects").key == "phylo"
    with pytest.raises(resources.HostNotAllowed):
        resources.check_url("https://api.phylo.bio.evil.com/v1/projects")


def test_the_phylo_record_warns_about_training_on_sessions():
    note = resources.BY_KEY["phylo"].licence + resources.BY_KEY["phylo"].note
    assert "train" in note
    assert "API key" in note
    assert "No key is bundled" in note


def test_the_status_report_names_the_real_request_sequence():
    report = biomni.status()
    flow = " ".join(report["flow"])
    assert "POST /projects" in flow
    assert "initial_messages" in flow
    assert "poll until status leaves" in flow
    assert "No key ships with this application" in report["key_source"]


# ===========================================================================
# the panels
# ===========================================================================

@pytest.fixture
def biomni_panel(qapp, monkeypatch):
    monkeypatch.delenv("PHYLO_API_KEY", raising=False)
    from biointel.mod_biomni import BiOmniPanel
    return BiOmniPanel(None)


def test_the_key_field_is_masked_and_not_persisted(biomni_panel):
    from PySide6.QtWidgets import QLineEdit
    assert biomni_panel.key_edit.echoMode() == QLineEdit.Password
    assert biomni_panel.key_edit.text() == ""
    assert "never written to disk" in biomni_panel.key_edit.toolTip()


def test_the_panel_has_no_default_project_or_question(biomni_panel):
    assert biomni_panel.project_edit.text() == ""
    assert biomni_panel.question.toPlainText() == ""


def test_every_biomni_control_is_connected(biomni_panel):
    for button in (biomni_panel.btn_ask, biomni_panel.btn_lab,
                   biomni_panel.btn_projects, biomni_panel.btn_poll,
                   biomni_panel.btn_open_task):
        assert button.receivers("2clicked()") > 0, button.text()


def test_poll_and_open_are_off_until_there_is_a_task(biomni_panel):
    assert biomni_panel.btn_poll.isEnabled() is False
    assert biomni_panel.btn_open_task.isEnabled() is False


def test_asking_with_no_key_explains_the_setup_step(biomni_panel, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = {}
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: shown.update(message=a[2]))
    biomni_panel.question.setPlainText("what is EGFR?")
    biomni_panel.ask()
    assert "API key" in shown["message"]
    assert "Settings -> API Keys" in shown["message"]


def test_asking_with_no_question_asks_for_one(biomni_panel, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = {}
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: shown.update(message=a[2]))
    biomni_panel.ask()
    assert "Type a question" in shown["message"]


def test_an_answer_is_labelled_as_an_external_agents(biomni_panel):
    """It must not read as a result this application produced."""
    biomni_panel._show({"ok": True, "task_id": "tsk_1", "status": "completed",
                        "finished": True, "answer": "EGFR is a receptor.",
                        "project_id": "prj_1", "task_url": "https://x",
                        "question": "q", "method": "m"})
    shown = biomni_panel.answer.toPlainText()
    assert "EXTERNAL AI AGENT" in shown
    assert "Not produced or checked by this application" in shown
    assert "EGFR is a receptor." in shown
    assert "nothing here validates it" in biomni_panel.status_label.text()


def test_a_running_task_offers_a_recheck_rather_than_an_empty_answer(
        biomni_panel):
    biomni_panel._show({"ok": True, "task_id": "tsk_1", "status": "running",
                        "finished": False, "answer": "", "project_id": "prj_1",
                        "task_url": "https://x",
                        "still_running": "A task can run for hours."})
    assert biomni_panel.btn_poll.isEnabled() is True
    assert biomni_panel.answer.toPlainText() == ""
    assert "can run for hours" in biomni_panel.status_label.text()


def test_a_finished_task_stops_offering_a_recheck(biomni_panel):
    biomni_panel._show({"ok": True, "task_id": "tsk_1", "status": "completed",
                        "finished": True, "answer": "x",
                        "project_id": "prj_1", "task_url": "https://x"})
    assert biomni_panel.btn_poll.isEnabled() is False
    assert biomni_panel.btn_open_task.isEnabled() is True


def test_a_logging_failure_does_not_lose_the_answer_on_screen(biomni_panel):
    class Breaks:
        def log_analysis(self, *args, **kwargs):
            raise RuntimeError("the project file is read-only")

    class FakeShell:
        project = Breaks()

    biomni_panel.shell = FakeShell()
    biomni_panel._show({"ok": True, "task_id": "tsk_1", "status": "completed",
                        "finished": True, "answer": "still here",
                        "project_id": "prj_1", "task_url": "https://x",
                        "question": "q", "method": "m"})
    assert "still here" in biomni_panel.answer.toPlainText()


# --------------------------------------------------------------- packages

@pytest.fixture
def packages_panel(qapp):
    from biointel.mod_packages import PackagesPanel
    return PackagesPanel(None)


def test_the_packages_panel_offers_the_three_bundles(packages_panel):
    from biointel import mod_packages
    keys = [packages_panel.preset.itemData(index)
            for index in range(packages_panel.preset.count())]
    assert keys == [key for key, _, _ in mod_packages.PRESETS]
    assert keys == ["essential", "research", "complete"]


def test_every_packages_control_is_connected(packages_panel):
    for button in (packages_panel.plan_btn, packages_panel.go_btn,
                   packages_panel.pause_btn):
        assert button.receivers("2clicked()") > 0, button.text()


def test_pause_is_off_until_a_download_is_running(packages_panel):
    assert packages_panel.pause_btn.isEnabled() is False


def test_the_panel_promises_resume_and_the_download_layer_delivers_it(
        packages_panel):
    """The claim on screen has to match what core_data_download does, which
    tests/test_packages_resume.py checks against a server that drops."""
    from biointel import core_data_download as download
    assert hasattr(download, "RESUME_THRESHOLD")
    assert download.RESUME_THRESHOLD > 0


def test_sizes_are_shown_in_units_a_person_reads(packages_panel):
    from biointel.mod_packages import human_bytes
    assert human_bytes(512) == "512 B"
    assert human_bytes(21_000_000_000).endswith("GB")
    assert human_bytes(2_500_000_000_000).endswith("TB")


def test_no_download_starts_without_a_folder(packages_panel, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = {}
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: shown.update(message=a[2]))
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a, **k: shown.update(message=a[2]))
    packages_panel.folder.setText("")
    packages_panel.start()
    assert packages_panel.worker is None, \
        "a download must not start with nowhere to put it"
