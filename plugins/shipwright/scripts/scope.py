#!/usr/bin/env python3
"""PreToolUse hook for file edits. With an active task that has a scope, deny edits outside it."""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402


def decide(event: dict):
    ti = event.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("notebook_path")
    if not path:
        return None
    root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    if not t or t.get("status") != "active":
        return None
    try:
        rel = os.path.relpath(os.path.realpath(path), str(root))
    except ValueError:
        return None
    phase = taskstate.phase_block(rel, t)
    if rel.startswith(".."):
        reason = "%s is outside the task's worktree" % path
    elif phase:
        reason = phase
    elif not t.get("scope"):
        return None
    elif taskstate.in_scope(rel, t["scope"]):
        return None
    else:
        reason = "%s is outside the approved scope %s; ask the human to widen it" % (rel, t["scope"])
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "Shipwright scope: " + reason}}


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
