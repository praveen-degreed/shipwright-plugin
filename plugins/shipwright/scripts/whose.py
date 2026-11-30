#!/usr/bin/env python3
"""Which task a tool call works on. Standard library only.

One session may work several tickets at once: the chief sits in one folder and starts a subagent per ticket, each in its own worktree. The
session's working directory then says nothing about the call (2026-11-30, nine tickets in one session: subagents started while the session sat in
PD-139759's worktree were treated as PD-139759 and refused their own files). So a call's task is read from the call itself, in this order:

  1. the paths it acts on (a file it reads or writes, a folder it `cd`s or `git -C`s into, an absolute path in the command) that lie in a task's
     worktree;
  2. for a subagent, the brief it was started with: a task worktree it names, else the one ticket it names that has a task;
  3. the working directory, as before.

The same brief rule books a subagent's time, tokens and last action to its ticket (`ticket_of_brief`)."""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402
from common import home  # noqa: E402

KEY_IN = re.compile(r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]{1,9}-\d{1,7})(?![0-9])")
PATH_IN = re.compile(r"(?:^|[\s'\"=(])((?:~|/)[^\s'\";|&<>()`]+)")
BRIEF_CHARS = 4000


def keys_in(text: str) -> list:
    """Ticket keys in a text, in order, each once; an item suffix (KEY-W3) is its ticket."""
    out = []
    for k in KEY_IN.findall(text or ""):
        if k not in out:
            out.append(k)
    return out


def paths_in(text: str) -> list:
    out = []
    for p in PATH_IN.findall(text or ""):
        p = os.path.expanduser(p.rstrip(".,:;"))
        if p not in out:
            out.append(p)
    return out


def targets(event: dict) -> list:
    """The paths a tool call acts on: the file or folder of a file tool; for a shell command the folders it moves into (cd, git -C, --cwd) first,
    then every absolute path it names."""
    ti = (event or {}).get("tool_input") or {}
    out = [str(ti[k]) for k in ("file_path", "notebook_path", "path") if ti.get(k)]
    cmd = str(ti.get("command") or "")
    if cmd:
        try:
            words = shlex.split(cmd, comments=False, posix=True)
        except ValueError:
            words = cmd.split()
        for i, w in enumerate(words[:-1]):
            if w in ("cd", "pushd", "-C", "--cwd", "--work-tree"):
                out.append(words[i + 1])
        out += paths_in(cmd)
    cwd = (event or {}).get("cwd") or os.getcwd()
    return [os.path.normpath(os.path.join(cwd, os.path.expanduser(p))) for p in out if p and not p.startswith("-")]


def task_at(path: str) -> tuple:
    """(root, task) when PATH lies in a task's worktree, else (None, None). An unreadable task.json raises taskstate.TaskStateError."""
    root, t = taskstate.find_task(path)
    return (root, t) if t else (None, None)


def _snapshots() -> dict:
    """ticket -> worktree, from the snapshots every `shipwright task` command writes."""
    out = {}
    for f in (home() / "tasks").glob("*/state.json"):
        try:
            s = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if s.get("worktree"):
            out[str(s.get("ticket") or f.parent.name)] = s["worktree"]
    return out


def task_of_text(text: str) -> tuple:
    """(root, task) named by a text (a subagent's brief): a task worktree it names, else the one ticket it names that has a task."""
    for p in paths_in(text):
        try:
            root, t = task_at(p)
        except taskstate.TaskStateError:
            continue
        if t:
            return root, t
    snaps = _snapshots()
    have = [k for k in keys_in(text) if k in snaps]
    if len(have) == 1:
        try:
            return task_at(snaps[have[0]])
        except taskstate.TaskStateError:
            pass
    return None, None


def ticket_of_brief(text: str, known=()) -> str:
    """The one ticket a brief is about, among KNOWN (the tickets its session worked) when given; "" when it names none or several."""
    named = [k for k in keys_in(text) if not known or k in known]
    return named[0] if len(named) == 1 else ""


def _agent_file(event: dict, agent_id: str) -> Path:
    tp = str((event or {}).get("transcript_path") or "")
    if not tp or not agent_id:
        return None
    return Path(tp).with_suffix("") / "subagents" / ("agent-%s.jsonl" % agent_id)


def _first_prompt(f: Path) -> str:
    try:
        with open(f, errors="replace") as fh:
            for line in fh:
                d = json.loads(line)
                m = d.get("message") if isinstance(d.get("message"), dict) else {}
                if d.get("type") == "user" and m.get("role") == "user":
                    c = m.get("content")
                    if isinstance(c, list):
                        c = " ".join(str(x.get("text") or "") for x in c if isinstance(x, dict))
                    return str(c or "")[:BRIEF_CHARS]
    except (OSError, ValueError):
        pass
    return ""


def _cache(agent_id: str) -> Path:
    return home() / "runs" / "agents" / ("%s.json" % "".join(c for c in agent_id if c.isalnum())[:60])


def brief(event: dict, depth: int = 0) -> str:
    """The brief a subagent was started with (its transcript's first prompt), and its parent agent's when it names no ticket and no path; ""
    for the main thread or when the transcript is not readable. Cached per agent."""
    aid = str((event or {}).get("agent_id") or "")
    if not aid or depth > 3:
        return ""
    c = _cache(aid)
    try:
        return json.loads(c.read_text()).get("brief", "")
    except (OSError, ValueError):
        pass
    f = _agent_file(event, aid)
    text = _first_prompt(f) if f else ""
    if text and not keys_in(text) and not paths_in(text):
        try:
            parent = json.loads(f.with_suffix(".meta.json").read_text()).get("parentAgentId") or ""
        except (OSError, ValueError, AttributeError):
            parent = ""
        if parent:
            text = brief(dict(event, agent_id=parent), depth + 1) or text
    if text:
        try:
            c.parent.mkdir(parents=True, exist_ok=True)
            c.write_text(json.dumps({"brief": text}))
        except OSError:
            pass
    return text


def task_of(event: dict) -> tuple:
    """(root, task) the call works on: its own paths, else its subagent's brief, else the working directory. (None, None) when none has a task.
    Raises taskstate.TaskStateError for an unreadable task.json, like taskstate.find_task."""
    for p in targets(event):
        root, t = task_at(p)
        if t:
            return root, t
    if (event or {}).get("agent_id"):
        root, t = task_of_text(brief(event))
        if t:
            return root, t
    return taskstate.find_task((event or {}).get("cwd") or os.getcwd())


def key_of(event: dict) -> str:
    """The ticket the call works on ("" when none): its task's ticket, else the one ticket its subagent's brief names."""
    try:
        _root, t = task_of(event)
    except taskstate.TaskStateError:
        t = None
    if t and t.get("ticket"):
        return str(t.get("breakdown") or t["ticket"])
    return ticket_of_brief(brief(event)) if (event or {}).get("agent_id") else ""
