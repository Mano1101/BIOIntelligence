"""The Biomni (Phylo) agent API — the user's own account, asked properly.

Biomni is Phylo's biomedical AI agent. This module talks to its public API so
a question can be asked from inside BIOINTELLIGENCE and the answer logged
beside the rest of a project's analyses.

**What the API actually requires**, because an earlier draft of this feature
guessed and the guess could never have worked:

* the base URL is ``https://api.phylo.bio/v1`` — not the web app's host;
* every request carries ``Authorization: Bearer <key>``, where the key is
  created in Biomni Lab under Settings → API Keys. There is no unauthenticated
  path;
* a question is not one POST. A project is created, then a task whose
  ``initial_messages`` carry the question, and the task is **polled** until its
  status leaves ``running``. Phylo's own documentation says a task can run for
  hours, so nothing here blocks waiting for one.

**No key is bundled and none is written into the source.** The key is read
from the ``PHYLO_API_KEY`` environment variable or passed in by the caller.
Nor is any project or session identifier hard-coded: a personal session id
compiled into an installer would point every other user at that account.

**Nothing is cached.** The rest of this application caches aggressively, which
is right for public reference data and wrong here: these are the user's own
agent conversations, Phylo states that task sessions may be used to train
their models, and a cached answer would also go stale the moment the agent
kept working. Answers are returned, shown, and logged into the user's project
if they choose — not stored in the shared cache.

This module makes no claim about the quality of an agent's answer. It
transports it and records where it came from.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Callable

from . import core_resources as resources

BASE = "https://api.phylo.bio/v1"
#: How long to wait between polls, and how long before giving up and handing
#: the task id back so the user can look at it in Biomni Lab. A task may run
#: for hours; this application does not sit on one for hours.
POLL_SECONDS = 3.0
DEFAULT_WAIT_SECONDS = 120
RUNNING = "running"
FINISHED = ("completed", "failed", "cancelled")


class BiomniProblem(Exception):
    """A Biomni request could not be completed."""


class NoApiKey(BiomniProblem):
    """No key was supplied. This is a setup step, not a failure."""


def base_url() -> str:
    return os.environ.get("BIOINTELLIGENCE_PHYLO_URL", BASE).rstrip("/")


#: Written for a person to read and act on, kept here rather than built from
#: an exception, so the panel can show it without passing an exception
#: straight to the user.
KEY_HELP = (
    "Biomni needs an API key. Create one in Biomni Lab under "
    "Settings -> API Keys, then either paste it into this panel or set "
    "PHYLO_API_KEY. The API is in early access and needs a Pro or Team plan "
    "with a prepaid balance. Nothing is sent until a key is supplied."
)


def api_key(supplied: str = "") -> str:
    """The key, from the caller or the environment. Never from the source."""
    key = (supplied or os.environ.get("PHYLO_API_KEY", "")).strip()
    if not key:
        raise NoApiKey(KEY_HELP)
    return key


def configured(supplied: str = "") -> bool:
    try:
        api_key(supplied)
    except NoApiKey:
        return False
    return True


def _ask(path: str, *, token: str, body: dict | None = None,
         fetcher: Callable[..., dict] | None = None,
         poster: Callable[..., dict] | None = None) -> dict:
    url = f"{base_url()}{path}"
    try:
        if body is None:
            call = fetcher or resources.fetch_json_with_token
            envelope = call(url, token=token)
        else:
            call = poster or resources.post_json
            envelope = call(url, body, token=token)
    except resources.ResourceError as error:
        if getattr(error, "status", None) in (401, 403):
            raise BiomniProblem(
                "Biomni rejected the API key (HTTP "
                f"{error.status}). Check that it is current and that the "
                "workspace it belongs to still has API access.") from None
        raise BiomniProblem(str(error)) from None
    data = envelope.get("data")
    if not isinstance(data, dict):
        raise BiomniProblem(
            "Biomni answered with something this build cannot read. That is "
            "an API change, not an empty answer.")
    return data


# ---------------------------------------------------------------------------
# projects and tasks
# ---------------------------------------------------------------------------

def create_project(title: str, *, key: str = "", **seams) -> str:
    """Make a project and return its id. The caller remembers it."""
    data = _ask("/projects", token=api_key(key),
                body={"title": (title or "BIOINTELLIGENCE").strip()}, **seams)
    identifier = str(data.get("id") or "")
    if not identifier:
        raise BiomniProblem(
            "Biomni created no project id. Nothing was asked, because a task "
            "needs a project to belong to.")
    return identifier


def list_projects(*, key: str = "", **seams) -> list[dict]:
    data = _ask("/projects", token=api_key(key), **seams)
    rows = data.get("data") if isinstance(data.get("data"), list) else None
    if rows is None:
        rows = data.get("projects") if isinstance(data.get("projects"), list) \
            else []
    return [{"id": str(row.get("id") or ""),
             "title": str(row.get("title") or "")}
            for row in rows if isinstance(row, dict)]


def start_task(question: str, project_id: str, *, key: str = "",
               title: str = "", auto_mode: bool = True, **seams) -> dict:
    """Open a task with the question as its first message."""
    text = (question or "").strip()
    if not text:
        raise ValueError("Type a question for Biomni.")
    if not (project_id or "").strip():
        raise ValueError("A task needs a project; create or choose one first.")

    data = _ask("/experimental/tasks", token=api_key(key), body={
        "project_id": project_id.strip(),
        "title": (title or text[:80]).strip(),
        "auto_mode": bool(auto_mode),
        "initial_messages": [{"role": "user", "content": text}],
    }, **seams)
    identifier = str(data.get("id") or "")
    if not identifier:
        raise BiomniProblem(
            "Biomni accepted the request but returned no task id, so there is "
            "nothing to poll. The question may still have been received -- "
            "check Biomni Lab before asking again.")
    return {"task_id": identifier,
            "status": str(data.get("status") or RUNNING),
            "title": str(data.get("title") or "")}


def task_status(task_id: str, *, key: str = "", **seams) -> dict:
    """One poll. Returns the status and whatever answer text exists so far."""
    data = _ask(f"/experimental/tasks/{task_id}", token=api_key(key), **seams)
    status = str(data.get("status") or "").lower() or RUNNING
    return {"task_id": task_id, "status": status,
            "running": status == RUNNING,
            "finished": status in FINISHED,
            "answer": answer_text(data),
            "raw_status": data.get("status")}


def answer_text(payload: Any) -> str:
    """Pull the agent's text out of a message or task payload.

    The documented shape is ``assistant_message.content``, a list whose items
    of ``"type": "text"`` carry a ``text`` field. Several shapes are accepted
    because the API is in early access, but an unrecognised one returns ``""``
    rather than a guess — and an empty string is reported by the caller as
    "no answer yet", never as the agent having nothing to say.
    """
    if payload is None:
        return ""
    if isinstance(payload, str):
        return payload.strip()
    if isinstance(payload, list):
        parts = []
        for item in payload:
            if isinstance(item, dict):
                if item.get("type") in (None, "text") and item.get("text"):
                    parts.append(str(item["text"]))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts).strip()
    if not isinstance(payload, dict):
        return ""
    for key in ("assistant_message", "message_result", "result"):
        if key in payload:
            found = answer_text(payload[key])
            if found:
                return found
    for key in ("content", "text", "answer"):
        if key in payload:
            found = answer_text(payload[key])
            if found:
                return found
    messages = payload.get("messages")
    if isinstance(messages, list):
        for item in reversed(messages):
            if isinstance(item, dict) and item.get("role") == "assistant":
                found = answer_text(item)
                if found:
                    return found
    return ""


def follow_up(task_id: str, question: str, *, key: str = "", **seams) -> dict:
    """Add a turn to a task that already exists."""
    text = (question or "").strip()
    if not text:
        raise ValueError("Type a follow-up question.")
    data = _ask(f"/experimental/tasks/{task_id}/messages",
                token=api_key(key), body={"content": text}, **seams)
    return {"task_id": task_id, "answer": answer_text(data),
            "partial": True,
            "note": ("Phylo describes this as the agent's reply so far, so it "
                     "may be incomplete. Poll the task for the rest.")}


def results(task_id: str, *, key: str = "", **seams) -> dict:
    """Files a finished task produced, with short-lived download links."""
    data = _ask(f"/experimental/tasks/{task_id}/results?with_urls=true",
                token=api_key(key), **seams)
    rows = data.get("data") if isinstance(data.get("data"), list) else []
    return {"task_id": task_id,
            "files": [{"name": str(row.get("name") or ""),
                       "download_url": str(row.get("download_url") or "")}
                      for row in rows if isinstance(row, dict)],
            "note": ("The download links are presigned and short-lived. "
                     "Fetch anything you want soon after listing it.")}


def ask(question: str, *, project_id: str = "", key: str = "",
        wait_seconds: float = DEFAULT_WAIT_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], float] = time.monotonic,
        **seams) -> dict:
    """Ask one question and poll until the task finishes or the wait is up.

    A task that is still running when the wait expires is **not** an error and
    not an empty answer: the task id comes back so the panel can keep polling
    or the user can open it in Biomni Lab. Phylo's documentation is explicit
    that tasks can run for hours.
    """
    token = api_key(key)
    project = (project_id or "").strip()
    created_project = False
    if not project:
        project = create_project("BIOINTELLIGENCE", key=token, **seams)
        created_project = True

    started = start_task(question, project, key=token, **seams)
    task_id = started["task_id"]

    deadline = now() + max(0.0, float(wait_seconds))
    polls = 0
    state = {"status": started["status"], "answer": "", "running": True,
             "finished": False}
    while True:
        state = task_status(task_id, key=token, **seams)
        polls += 1
        if state["finished"] or now() >= deadline:
            break
        sleep(POLL_SECONDS)

    report = {
        "ok": True,
        "question": question.strip(),
        "project_id": project,
        "created_project": created_project,
        "task_id": task_id,
        "status": state["status"],
        "answer": state["answer"],
        "finished": state["finished"],
        "polls": polls,
        "task_url": f"https://biomni.phylo.bio/projects/{project}/tasks/{task_id}",
        "method": ("Asked through the Phylo API: a task was created with the "
                   "question as its first message, then polled. The answer is "
                   "the agent's, reproduced as returned."),
        "limitations": LIMITATIONS,
    }
    if not state["finished"]:
        report["still_running"] = (
            f"The task is still running after {polls} poll(s). Nothing has "
            f"gone wrong -- Phylo's own documentation says a task can run for "
            f"hours. Keep polling, or open it in Biomni Lab.")
    elif state["status"] != "completed":
        report["ok"] = False
        report["error"] = (
            f"The task ended as {state['status']}, not completed. Any text "
            f"below is whatever the agent produced before it stopped.")
    elif not state["answer"]:
        report["ok"] = False
        report["error"] = (
            "The task completed but no answer text came back in a shape this "
            "build reads. The task exists -- open it in Biomni Lab rather "
            "than asking again.")
    return report


LIMITATIONS = (
    "This is an external AI agent on the user's own Phylo account, not part "
    "of this application and not validated by it: the answer is reproduced as "
    "returned, and nothing here checks whether it is right, whether its "
    "citations exist, or whether its reasoning holds. Treat it as you would a "
    "colleague's suggestion, not as a result. An API key is required and is "
    "never bundled. Phylo states that task sessions may be used to train "
    "their models, so do not send unpublished or confidential data. Usage "
    "draws on the account's prepaid balance. Answers are not cached, because "
    "they are the user's own conversations and because an agent that is still "
    "working would make a cached answer wrong as well as stale."
)


def status() -> dict:
    return {
        "service": "Biomni (Phylo) public API, early access",
        "base_url": base_url(),
        "authenticated": configured(),
        "key_source": ("PHYLO_API_KEY environment variable, or typed into the "
                       "panel. No key ships with this application."),
        "flow": ["POST /projects",
                 "POST /experimental/tasks  (question in initial_messages)",
                 "GET /experimental/tasks/{id}  (poll until status leaves "
                 "running)",
                 "POST /experimental/tasks/{id}/messages  (follow-up turn)",
                 "GET /experimental/tasks/{id}/results?with_urls=true"],
        "method": ("Polled, never blocked on: a task can run for hours. "
                   "Requests go through the application's one HTTP client, so "
                   "the host allowlist, timeouts and retry policy apply here "
                   "too."),
        "limitations": LIMITATIONS,
    }
