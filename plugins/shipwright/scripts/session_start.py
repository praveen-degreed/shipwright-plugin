#!/usr/bin/env python3
"""SessionStart hook. If a Shipwright task is active in this worktree, tell the model where it stands."""

from __future__ import annotations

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


def decide(event: dict):
    _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    if not t or t.get("status") != "active":
        return None
    ph, nxt = taskstate.phase(t)
    text = "Shipwright task %s (%s) is in the %s phase; scope %s. Next: %s" % (t.get("ticket"), t.get("kind"), ph, t.get("scope") or "not set yet", nxt)
    ls = lessons()
    if ls:
        text += "\nLessons from earlier work (apply them):\n" + ls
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
