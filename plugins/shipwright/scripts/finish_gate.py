#!/usr/bin/env python3
"""Stop hook. If an active Shipwright task has unmet gates, block the stop once with the reasons.

Loop guard: when Claude Code reports `stop_hook_active`, always allow, so a stuck task never traps the session."""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402


def notes_gate():
    """Under the driver, an investigation that hands over its proposal must first say what is worth remembering: candidate notes in
    $SHIPWRIGHT_HOME/knowledge-proposed (written within the last hour) or a line in $SHIPWRIGHT_RUN_DIR/notes.txt saying why there are none."""
    run_dir = os.environ.get("SHIPWRIGHT_RUN_DIR")
    if not run_dir:
        return None
    try:
        with open(os.path.join(run_dir, "checkpoint.json")) as f:
            cp = json.load(f)
    except (OSError, ValueError):
        return None
    if cp.get("kind") != "proposal" or os.path.exists(os.path.join(run_dir, "notes.txt")):
        return None
    home = os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright")
    cutoff = float(cp.get("at") or 0) - 3600
    for dp, _dn, fns in os.walk(os.path.join(home, "knowledge-proposed")):
        if any(fn.endswith(".md") and os.path.getmtime(os.path.join(dp, fn)) >= cutoff for fn in fns):
            return None
    return {"decision": "block", "reason": "Before you stop: was anything in this run worth remembering for a later ticket (a cross-repo habit, a dropped field, a build or access fact)? "
            "Write up to 3 candidate notes as in step 4c of the investigate skill (into $SHIPWRIGHT_HOME/knowledge-proposed/), or write one line 'no notes: <why>' to $SHIPWRIGHT_RUN_DIR/notes.txt. Then stop again."}


def decide(event: dict):
    if event.get("stop_hook_active"):
        return None
    g = notes_gate()
    if g:
        return g
    _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    if not t:
        return None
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
