#!/usr/bin/env python3
"""PostToolUse hook on Bash. After a `shipwright task ...` command, tell Claude which skill or agent comes next."""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402


def decide(event: dict):
    cmd = (event.get("tool_input") or {}).get("command") or ""
    if "shipwright" not in cmd or " task " not in cmd + " ":
        return None
    try:
        _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    except taskstate.TaskStateError as e:
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": taskstate.state_warning(e)}}
    if not t:
        return None
    ph, nxt = taskstate.phase(t)
    if not nxt:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "Phase is now %s. Next: %s" % (ph, nxt)}}


def main() -> int:
    if os.environ.get("SHIPWRIGHT_REVIEWER"):
        return 0      # the reviewer the CLI starts is not a Shipwright run: no hints, no holds, no scope (the guard still applies)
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
