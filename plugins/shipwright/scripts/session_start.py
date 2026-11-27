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


def unfinished_hint() -> str:
    """Work a crash left behind (an API error, a closed terminal), found from what is on disk. Cut-off work is resumed automatically; work waiting for the person is only mentioned."""
    try:
        import resume
        rows = [r for r in resume.unfinished(7) if r["age_s"] is not None][:3]
        cut = [r for r in resume.interrupted(3) if r["ticket"] in {x["ticket"] for x in rows}]
    except Exception:  # noqa: BLE001  a hint must never break a session
        return ""
    if not rows:
        return ""
    lines = ["%s (%s, %s)%s" % (r["ticket"], r["phase"], r["status"], (": " + r["next"][:120]) if r["next"] else "") for r in rows]
    if cut:
        k = cut[0]["ticket"]
        return ("An earlier Shipwright session was cut off while working on %s (%s). RESUME IT AUTOMATICALLY: when the person sends their first message, say in one line that you are "
                "resuming %s, run `shipwright resume %s`, read the files it lists, and carry on from the recorded next step with the shipwright:ship skill, without asking and without starting over "
                "(never run `shipwright task init` again if a task exists). Only if their message is clearly about something else, answer that first and mention the unfinished work in one line. Other unfinished work: %s."
                % (k, cut[0]["phase"], k, k, "; ".join(lines)))
    return ("Unfinished Shipwright work, waiting for the person: " + "; ".join(lines) + ". Mention it in one line and offer to continue (`shipwright resume KEY` shows where it stood); do not start it unasked.")


def decide(event: dict):
    if event.get("source") == "compact":   # the context was only summarised; the session is still working
        return None
    try:
        _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    except taskstate.TaskStateError as e:
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": taskstate.state_warning(e)}}
    if not t or t.get("status") != "active":
        parts = [x for x in (SETUP_HINT if needs_setup() else "", unfinished_hint()) if x]
        if parts:
            return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "\n".join(parts)}}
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
    if os.environ.get("SHIPWRIGHT_REVIEWER"):
        return 0      # the reviewer the CLI starts is not a Shipwright run: no hints, no holds, no scope (the guard still applies)
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    try:
        import health
        health.ensure_watcher()          # one per machine: it tells the person when a run stalls mid-turn
    except Exception:  # noqa: BLE001
        pass
    out = decide(event if isinstance(event, dict) else {})
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
