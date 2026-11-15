#!/usr/bin/env python3
"""Stop hook. If an active Shipwright task has unmet gates, block the stop once with the reasons.

Loop guard: when Claude Code reports `stop_hook_active`, always allow, so a stuck task never traps the session."""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402


def decide(event: dict):
    if event.get("stop_hook_active"):
        return None
    try:
        _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    except taskstate.TaskStateError as e:
        return {"decision": "block", "reason": taskstate.state_warning(e)}
    if not t:
        return None
    taskstate.refresh_repo_review(t, _root)
    reasons = taskstate.unmet(t)
    if not reasons:
        return None
    ph, nxt = taskstate.phase(t)
    return {"decision": "block", "reason": "Shipwright task %s is not finished (phase: %s):\n- %s\nNext: %s\nOr tell the human what is blocking." % (t.get("ticket", "?"), ph, "\n- ".join(reasons), nxt)}


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    out = decide(event if isinstance(event, dict) else {})
    if out:
        print(json.dumps(out))
    else:
        try:
            import resume
            resume.mark_clean_stop()   # a normal end of turn: anything unfinished is waiting for the person, not cut off
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
