#!/usr/bin/env python3
"""SessionStart hook. If a Shipwright task is active in this worktree, tell the model where it stands."""

from __future__ import annotations

import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402


def lessons() -> str:
    home = os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright")
    try:
        with open(os.path.join(home, "lessons.md")) as f:
            return "\n".join(f.read().splitlines()[-8:])
    except OSError:
        return ""


def waiting_runs() -> str:
    """Driver runs stopped for a person. They are handed to this session: the person answers here, not in a terminal they may not know to open."""
    if os.environ.get("SHIPWRIGHT_RUN_DIR"):
        return ""  # a driver run is not the person's session
    home = os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright")
    found = []
    for meta in sorted(glob.glob(os.path.join(home, "runs", "*", "meta.json"))):
        try:
            with open(meta) as f:
                run = json.load(f)
        except (OSError, ValueError):
            continue
        if run.get("status") == "awaiting_human":
            cp = run.get("checkpoint") or {}
            found.append("- run %s: [%s] %s" % (run.get("id"), cp.get("kind"), cp.get("title")))
    if not found:
        return ""
    return ("Shipwright runs are waiting for the person (handed over to this session):\n" + "\n".join(found) +
            "\nTell the person at the start of your first reply. If they want to deal with one, run `shipwright-driver show RUN_ID` to read its questions, put the questions to them here "
            "(AskUserQuestion), then pass their own words, verbatim, with `shipwright-driver answer RUN_ID --text \"...\"`. Never answer for them, and if they say to leave it, leave it.")


def decide(event: dict):
    waiting = waiting_runs()
    _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    if not t or t.get("status") != "active":
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": waiting}} if waiting else None
    ph, nxt = taskstate.phase(t)
    text = "Shipwright task %s (%s) is in the %s phase; scope %s. Next: %s" % (t.get("ticket"), t.get("kind"), ph, t.get("scope") or "not set yet", nxt)
    ls = lessons()
    if ls:
        text += "\nLessons from earlier work (apply them):\n" + ls
    hot = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "knowledge", "hot.md")
    try:
        with open(hot) as f:
            text += "\nShipwright knowledge (leads to check against the code, not answers; notes are in %s):\n%s" % (os.path.dirname(hot), f.read()[:1500])
    except OSError:
        pass
    if waiting:
        text += "\n" + waiting
    tail = taskstate.handoff_tail(_root)
    if tail:
        text += "\nHandoff notes so far:\n" + tail
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    out = decide(event if isinstance(event, dict) else {})
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
