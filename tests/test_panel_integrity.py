"""Static guards for the faults that only show up when a panel is constructed.

pyflakes catches undefined *names*; it cannot see that `self._foo()` has no
`_foo`. That is how a missing tab method shipped in an installer able to crash
on startup, so it is checked here by walking the AST of every UI module.
"""
import ast
import pathlib

import pytest

PKG = pathlib.Path(__file__).resolve().parent.parent / "biointel"
UI_MODULES = sorted(PKG.glob("mod_*.py")) + [PKG / "shell.py", PKG / "widgets.py"]


def _class_defs(tree):
    return [node for node in tree.body if isinstance(node, ast.ClassDef)]


def _inherited_names(class_node, tree):
    """Method names a class gets from base classes defined in the same file."""
    bases = {b.id for b in class_node.bases if isinstance(b, ast.Name)}
    names = set()
    for other in _class_defs(tree):
        if other.name in bases:
            names |= {n.name for n in other.body
                      if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    return names


# Names supplied by Qt base classes or set dynamically at runtime.
QT_AND_RUNTIME = {
    "_build", "_build_ui", "setLayout", "layout", "parent", "window",
}


@pytest.mark.parametrize("path", UI_MODULES, ids=lambda p: p.name)
def test_every_self_method_called_in_a_panel_exists(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    problems = []
    for cls in _class_defs(tree):
        defined = {n.name for n in cls.body
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        defined |= _inherited_names(cls, tree)
        defined |= QT_AND_RUNTIME
        # only underscore-prefixed calls: those are this class's own helpers,
        # so a miss is a real fault rather than something Qt provides.
        for node in ast.walk(cls):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "self"
                    and node.func.attr.startswith("_")
                    and not node.func.attr.startswith("__")
                    and node.func.attr not in defined):
                problems.append(f"{path.name}:{node.lineno} {cls.name}.{node.func.attr}()")
    assert not problems, "called but never defined:\n  " + "\n  ".join(problems)


@pytest.mark.parametrize("path", UI_MODULES, ids=lambda p: p.name)
def test_no_module_shadows_a_qwidget_method(path):
    """An attribute named like a QWidget method hides it from Qt and from us."""
    shadowed = {"size", "width", "height", "update", "close", "show", "hide",
                "raise_", "move", "font", "style", "property", "children"}
    tree = ast.parse(path.read_text(encoding="utf-8"))
    hits = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Attribute)
                and isinstance(node.targets[0].value, ast.Name)
                and node.targets[0].value.id == "self"
                and node.targets[0].attr in shadowed):
            hits.append(f"{path.name}:{node.lineno} self.{node.targets[0].attr}")
    assert not hits, "shadows a QWidget method:\n  " + "\n  ".join(hits)
