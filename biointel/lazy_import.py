"""Load a heavy library the first time it is used, not when a page opens.

SciPy's statistics, statsmodels and scikit-learn together take about a
second to import. Pages imported them at the top, so the first page that
needed any of them froze for that second while it opened, before the user
had asked for anything. With these stand-ins the cost moves to the first
analysis that really uses them, which is already a moment of waiting.

    stats = lazy_module("scipy.stats")          # stats.ttest_ind(...) works
    PCA = lazy_attr("sklearn.decomposition", "PCA")   # PCA(n_components=2)

Nothing else changes: the real module or object is fetched on first use and
every later use goes straight to it.
"""
from __future__ import annotations

import importlib


class _LazyModule:
    __slots__ = ("_name", "_module")

    def __init__(self, name: str):
        self._name = name
        self._module = None

    def _load(self):
        if self._module is None:
            self._module = importlib.import_module(self._name)
        return self._module

    def __getattr__(self, attribute):
        return getattr(self._load(), attribute)

    def __repr__(self):
        state = "loaded" if self._module is not None else "not loaded yet"
        return f"<lazy module {self._name!r}, {state}>"


class _LazyAttr:
    __slots__ = ("_module", "_attribute", "_target")

    def __init__(self, module: str, attribute: str):
        self._module = module
        self._attribute = attribute
        self._target = None

    def _load(self):
        if self._target is None:
            self._target = getattr(importlib.import_module(self._module),
                                   self._attribute)
        return self._target

    def __call__(self, *args, **kwargs):
        return self._load()(*args, **kwargs)

    def __getattr__(self, attribute):
        return getattr(self._load(), attribute)

    def __repr__(self):
        return f"<lazy {self._module}.{self._attribute}>"


def lazy_module(name: str):
    return _LazyModule(name)


def lazy_attr(module: str, attribute: str):
    return _LazyAttr(module, attribute)
