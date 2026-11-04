#!/usr/bin/env python3
"""UserPromptSubmit hook. A ticket key in the prompt with no active task: point Claude at the ship flow."""

from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402

KEY = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d{1,7}\b")


def decide(event: dict):
    _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    if t and t.get("status") == "active":
        ph, nxt = taskstate.phase(t)
        return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "Shipwright %s is in the %s phase. Next: %s" % (t["ticket"], ph, nxt)}}
    m = KEY.search(event.get("prompt") or "")
    if not m:
        return None
    text = ("The prompt mentions ticket %s and there is no active Shipwright task. If the user wants it worked on (not just a question), "
            "use the shipwright:ship skill: triage first for a bug, then plan, and run `shipwright task init %s --kind bug|feature` "
            "in a worktree so the hooks enforce the order." % (m.group(0), m.group(0)))
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}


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
