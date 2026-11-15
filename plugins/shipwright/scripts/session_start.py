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


SETUP_HINT = ("Shipwright has not been set up on this machine yet. Tell the person once, in one line, that `/shipwright:setup` checks the machine and "
              "walks them through the few one-time steps (logins, test user); do not start it unasked and do not repeat this.")


def needs_setup() -> bool:
    home = os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright")
    return not os.path.exists(os.path.join(home, ".setup-done"))


def decide(event: dict):
    try:
        _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    except taskstate.TaskStateError as e:
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": taskstate.state_warning(e)}}
    if not t or t.get("status") != "active":
        if needs_setup():
            return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": SETUP_HINT}}
        return None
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
