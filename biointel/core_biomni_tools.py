"""The Biomni agent's own tool catalogue, read into this application.

What this is
------------
The Biomni repository describes each of its tools in
``biomni/tool/tool_description/*.py``: a name, what it does, and the
parameters it takes. :mod:`tools.build_biomni_tools` copies those into
``data/biomni_tools.json`` and this module reads them.

What this is not
----------------
**None of these tools runs inside this application.** Biomni runs on the
user's own Phylo account, reached from the BiOmni AI page. A tool listed
here tells you what that agent can be asked to do and what it will need;
it is not a button in this window, and :attr:`BiomniTool.runnable` is
false for every entry so no part of the interface can imply otherwise.

The licence is two-sided and both sides are recorded: the descriptions are
Apache-2.0 from the repository, while the databases the tools reach for
carry their own terms, several of them non-commercial.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .core_skills import STOPWORDS

DATA = Path(__file__).resolve().parent / "data" / "biomni_tools.json"


class BiomniToolsError(Exception):
    """The registry file exists but could not be read."""


@dataclass(frozen=True)
class BiomniTool:
    name: str
    module: str
    description: str
    required: tuple[str, ...] = field(default_factory=tuple)
    optional: tuple[str, ...] = field(default_factory=tuple)
    #: Whether this application executes the tool. Always false: Biomni runs
    #: elsewhere. A field rather than a constant so that wiring one up later
    #: is a change to data and the interface needs no edit to stop
    #: over-claiming.
    runnable: bool = False

    @property
    def status(self) -> str:
        return "Runnable here" if self.runnable else "Ask Biomni (runs on your account)"

    @property
    def subject(self) -> str:
        """The repository's own module name, in words."""
        return self.module.replace("_", " ")

    def explain(self) -> str:
        needs = ", ".join(self.required) if self.required else "no required parameters"
        return (f"{self.name}: {self.description} Needs {needs}. This "
                f"application does not run it -- ask your Biomni agent from "
                f"the BiOmni AI page.")


@lru_cache(maxsize=1)
def registry() -> dict:
    """The installed registry.

    A missing file is an empty registry, not an error: the application runs
    without the Biomni catalogue installed. A file that is there but will not
    parse is an error, because silently showing nothing would be
    indistinguishable from a build that has no Biomni tools at all.
    """
    if not DATA.exists():
        return {"tools": [], "count": 0, "installed": False}
    try:
        payload = json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BiomniToolsError(f"{DATA.name} could not be read: {error}") from error
    if not isinstance(payload, dict) or "tools" not in payload:
        raise BiomniToolsError(f"{DATA.name} is not a Biomni tool registry")
    payload["installed"] = True
    return payload


@lru_cache(maxsize=1)
def tools() -> tuple[BiomniTool, ...]:
    out = []
    for entry in registry().get("tools", []):
        out.append(BiomniTool(
            name=entry["name"],
            module=entry.get("module", ""),
            description=entry.get("description", ""),
            required=tuple(entry.get("required", ())),
            optional=tuple(entry.get("optional", ())),
        ))
    return tuple(out)


def summary() -> dict:
    """What the interface prints about the catalogue as a whole."""
    reg = registry()
    modules = sorted({t.module for t in tools()})
    return {
        "installed": reg.get("installed", False),
        "count": len(tools()),
        "modules": modules,
        "source_repo": reg.get("source_repo", ""),
        "code_licence": reg.get("code_licence", ""),
        "data_licence_note": reg.get("data_licence_note", ""),
        "runnable_here": 0,
    }


#: Words that are rare in this 224-tool catalogue but say nothing about what
#: a method is. Rarity alone cannot tell "pubmed" from "quick": both are used
#: by a handful of tools, so both score as distinctive. Sharing one of these
#: with a tool is a coincidence of English, and left in they produced matches
#: like "Favourites / recent modules / quick access" against three
#: image-registration tools. Each word below was taken from the list of words
#: actually driving matches, not guessed at.
GENERIC = frozenset({
    "access", "batch", "compute", "custom", "default", "download", "evidence",
    "export", "file", "files", "general", "handling", "human", "import",
    "institutional", "manager", "map", "metadata", "modules", "multiple",
    "overlay", "page", "panel", "properties", "quick", "read", "recent",
    "reference", "research", "review", "run", "settings", "single", "status",
    "summary", "support", "system", "table", "tables", "time", "view",
    "viewer", "workflow",
})


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
            if w not in STOPWORDS and w not in GENERIC and len(w) > 2}


def _tool_words(tool: BiomniTool) -> set[str]:
    return _words(f"{tool.name} {tool.subject} {tool.description}")


@lru_cache(maxsize=1)
def _rarity() -> dict[str, float]:
    """How much one shared word is worth, by how few tools use it.

    The same reasoning as the skills registry: without this, "analysis" and
    "qPCR" count the same and the common word wins.
    """
    found = tools()
    if not found:
        return {}
    seen: dict[str, int] = {}
    for tool in found:
        for word in _tool_words(tool):
            seen[word] = seen.get(word, 0) + 1
    return {word: math.log(len(found) / count) for word, count in seen.items()}


def _weight(words: set[str]) -> float:
    """What a set of words is worth in total.

    A word no tool in the catalogue uses counts for nothing. The skills
    registry treats an unseen word as very rare, which is right there: with
    1,609 skills, a word none of them uses really is distinctive. Here it is
    wrong. "PubMed / Europe PMC search" shares "pubmed" with ``query_pubmed``
    and nothing with "europe" or "pmc", and charging the method for two words
    no tool could ever match pushed the one correct tool below the threshold.
    """
    rarity = _rarity()
    return sum(rarity.get(word, 0.0) for word in words)


NAME_WEIGHT = 1.0
SUB_WEIGHT = 0.45
#: How much of the method's own matchable vocabulary a tool has to share.
MIN_SCORE = 0.34
#: ...and how much that share has to be worth on its own. The relative test
#: alone is generous to a short method name: "Favourites / recent modules /
#: quick access" has little vocabulary, so sharing the single word "quick"
#: with three image-registration tools cleared the relative bar outright. A
#: word has to be rare in absolute terms before it is evidence of anything;
#: 3.0 is the rarity of a word used by about one tool in twenty.
MIN_HIT_WEIGHT = 3.0


def for_method(method: dict, *, limit: int = 5,
               min_score: float = MIN_SCORE) -> list[BiomniTool]:
    """The Biomni tools worth showing on one method's page.

    A method whose vocabulary nothing shares gets an empty list; the
    interface then says so rather than offering the least-bad match.
    """
    name_words = _words(method.get("name", ""))
    sub_words = _words(method.get("sub", "")) - name_words
    if not name_words and not sub_words:
        return []
    budget = NAME_WEIGHT * _weight(name_words) + SUB_WEIGHT * _weight(sub_words)
    if budget <= 0:
        return []
    scored = []
    for tool in tools():
        haystack = _tool_words(tool)
        hit_name = name_words & haystack
        hit_sub = sub_words & haystack
        if not hit_name and len(hit_sub) < 2:
            continue
        earned = (NAME_WEIGHT * _weight(hit_name)
                  + SUB_WEIGHT * _weight(hit_sub))
        if earned < MIN_HIT_WEIGHT:
            continue
        score = earned / budget
        if score < min_score:
            continue
        scored.append((-score, tool.name, tool))
    scored.sort()
    return [t for _, _, t in scored[:limit]]


def search(query: str, *, limit: int = 30) -> list[BiomniTool]:
    """Free-text search over the catalogue, for the browser in the panel."""
    wanted = _words(query)
    if not wanted:
        return list(tools())[:limit]
    scored = []
    for tool in tools():
        hit = wanted & _tool_words(tool)
        if not hit:
            continue
        scored.append((-_weight(hit), tool.name, tool))
    scored.sort()
    return [t for _, _, t in scored[:limit]]


def by_module(module: str) -> list[BiomniTool]:
    return [t for t in tools() if t.module == module]


def coverage(methods: list[dict]) -> dict:
    """How many of the catalogue's methods have a Biomni tool to point at."""
    matched = sum(1 for m in methods if for_method(m))
    return {"methods": len(methods), "with_tool": matched,
            "without_tool": len(methods) - matched}
