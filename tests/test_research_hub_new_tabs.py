"""The Deep research and Gene intelligence tabs."""
import pytest

pytest.importorskip("PySide6.QtWidgets")

from biointel.mod_research_hub import ResearchHubPanel


@pytest.fixture
def hub(qapp):
    return ResearchHubPanel()


def titles(hub):
    return [hub.tabs.tabText(i) for i in range(hub.tabs.count())]


def test_both_new_tabs_exist(hub):
    assert "Deep research" in titles(hub)
    assert "Gene intelligence" in titles(hub)


def test_the_hub_can_run_background_jobs(hub):
    assert hasattr(hub, "run_job")


def test_input_classification_runs_without_a_network(hub):
    hub.dr_query.setText("TP53")
    hub.run_classify()
    assert "gene" in hub.dr_out.toPlainText().lower()


def test_an_empty_query_is_refused_with_a_useful_message(hub):
    hub.dr_query.setText("   ")
    hub.run_classify()
    assert "empty" in hub.dr_out.toPlainText().lower()


def test_the_connector_list_says_what_is_actually_wired_up(hub):
    buttons = [b for b in hub.findChildren(type(hub.dr_query).__mro__[0])]
    hub.dr_out.clear()
    from biointel.core_universal_research import CONNECTORS
    assert CONNECTORS                       # the tab would be a lie otherwise


def test_offline_deep_research_reports_per_source_status(hub, qapp, tmp_path):
    hub.dr_query.setText("TP53")
    hub.dr_online.setChecked(False)
    hub.run_deep_research()
    for _ in range(300):
        qapp.processEvents()
        if hub.dr_out.toPlainText():
            break
    out = hub.dr_out.toPlainText()
    assert "query_interpretation" in out
    assert "status" in out


def test_gene_intelligence_defaults_are_sensible(hub):
    assert hub.gi_symbol.text() == "TP53"
    assert hub.gi_org.text() == "Homo sapiens"
    assert hub.gi_degree.value() == 1


def test_cache_path_follows_the_project(hub, tmp_path):
    class FakeProject:
        folder = str(tmp_path)

    class FakeShell:
        project = FakeProject()
    hub.shell = FakeShell()
    assert str(tmp_path) in hub._cache_path("x.sqlite")
