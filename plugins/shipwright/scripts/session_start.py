#!/usr/bin/env python3
"""SessionStart hook. If a Shipwright task is active in this worktree, tell the model where it stands."""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402


def decide(event: dict):
    _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    if not t or t.get("status") != "active":
        return None
    left = taskstate.unmet(t)
    text = "Shipwright task %s (%s) is active; scope %s. %s" % (
        t.get("ticket"), t.get("kind"), t.get("scope") or "any",
        "Still needed: " + "; ".join(left) if left else "All gates are met: run `shipwright task done`.")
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
