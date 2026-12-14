"""Every core function a panel names must actually exist, with a usable signature.

The Literature panel called ``core_literature.search_pubmed``, which was never
written. Nothing caught it: the name is only looked up when the button is
pressed, and Qt swallows the AttributeError, so the button did nothing at all
and the fault looked like a broken search service.

This reads every ``core_*.<name>`` and ``services.<name>`` reference in the
panel modules and resolves it, so a missing or renamed function fails here
instead of silently in front of the user.
"""
import ast
import importlib
import inspect
import pathlib

import pytest

import biointel

PACKAGE = pathlib.Path(biointel.__file__).parent
PANELS = sorted(PACKAGE.glob("mod_*.py"))


def _references(path: pathlib.Path):
    """(module, attribute, line) for every core_x.y / services.y in the file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    # Panels import these under short aliases -- `from . import core_protein as
    # cp` -- so the local name has to be mapped back to the real module.
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 1:
            for alias in node.names:
                if alias.name.startswith("core_") or alias.name == "services":
                    imported[alias.asname or alias.name] = alias.name
    found = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id in imported):
            found.append((imported[node.value.id], node.attr, node.lineno))
    return found


ALL = [(p, module, attr, line)
       for p in PANELS for module, attr, line in _references(p)]


def test_the_sweep_actually_found_references():
    """A silent zero here would make every case below pass for nothing."""
    assert len(ALL) > 100, f"only {len(ALL)} references found; the parser is wrong"


@pytest.mark.parametrize(
    "panel,module_name,attribute,line",
    ALL, ids=[f"{p.stem}:{m}.{a}:{n}" for p, m, a, n in ALL])
def test_panel_reference_resolves(panel, module_name, attribute, line):
    module = importlib.import_module(f"biointel.{module_name}")
    assert hasattr(module, attribute), (
        f"{panel.name}:{line} calls {module_name}.{attribute}, which does not "
        f"exist. Pressing that button raises AttributeError, and Qt swallows "
        f"it, so the button appears to do nothing.")


@pytest.mark.parametrize(
    "panel,module_name,attribute,line",
    [r for r in ALL if r[2].startswith(("search", "run", "scan", "fetch", "analyse",
                                        "analyze", "annotate"))],
    ids=[f"{p.stem}:{m}.{a}" for p, m, a, n in ALL
         if a.startswith(("search", "run", "scan", "fetch", "analyse",
                          "analyze", "annotate"))])
def test_action_entry_points_are_callable(panel, module_name, attribute, line):
    """The ones wired to buttons -- the ones a user hits first."""
    target = getattr(importlib.import_module(f"biointel.{module_name}"), attribute)
    assert callable(target), f"{module_name}.{attribute} is not callable"
    inspect.signature(target)
