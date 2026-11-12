#!/usr/bin/env python3
"""UserPromptSubmit hook.

- A task is active in this directory: remind Claude which phase it is in and what to trigger next.
- The user asks Shipwright to deliver something (the word "shipwright" plus a ticket key, or "shipwright" plus a request): tell Claude to start the full delivery now through the
  `shipwright:ship` skill, in this session, instead of just answering.
- A ticket key alone is only a nudge, because the user may just be asking a question about it.
Driver runs (SHIPWRIGHT_RUN_DIR is set) are already inside a delivery: the hook stays silent for the "start" hints there."""

from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402

KEY = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d{1,7}\b")
MENTION = re.compile(r"(?<![\w/.-])shipwright(?![\w/.-])", re.IGNORECASE)  # the word, not a path or a `shipwright task ...` command
SYSTEM_EVENT = re.compile(r"\[SYSTEM NOTIFICATION|<task-notification>|<system-reminder>|<agent-message|\[Subagent hand-back\]|Another Claude session sent a message")
COMMAND = re.compile(r"`?shipwright\s+(task|triage|epic|delivery|playbook|pack|surface|design-compare|conform|lesson|checkpoint|repos|profile)\b", re.IGNORECASE)


def out(text: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}


def decide(event: dict):
    prompt = event.get("prompt") or ""
    _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    if t and t.get("status") == "active":
        ph, nxt = taskstate.phase(t)
        return out("Shipwright %s is in the %s phase. Next: %s" % (t["ticket"], ph, nxt))
    if os.environ.get("SHIPWRIGHT_RUN_DIR"):
        return None  # a driver run is already a delivery: do not start another one
    if prompt.lstrip().lower().startswith("/shipwright"):
        return None  # the skill is already being started by the slash command
    if SYSTEM_EVENT.search(prompt):
        return None  # a background-task notification is not the person asking for anything; its text may quote commands and ticket keys
    keys = list(dict.fromkeys(KEY.findall(prompt)))
    if MENTION.search(COMMAND.sub("", prompt)) and (keys or prompt.lstrip().lower().startswith("shipwright")):   # talking about the plugin in passing is not a request
        what = ", ".join(keys) if keys else "the request in the prompt"
        return out("The user asked Shipwright to deliver %s. Do NOT just answer: invoke the `shipwright:ship` skill now (Skill tool, with the request as args) and run it end to end in this session "
                   "as the chief. You may spawn subagents. Ask only the one batch of questions (at triage for a bug, at the start for a feature), then run to the draft PR. A ticket may be an epic, story, task or bug: the skill routes it. If no ticket key was "
                   "given, treat the request as a new feature with a working name and ask for the Jira key only if one exists." % what)
    if keys:
        return out("The prompt mentions ticket %s and there is no active Shipwright task. If the user wants it worked on (not just a question), use the shipwright:ship skill: "
                   "it starts the task and the hooks enforce the order. If they only want it investigated or a fix proposed, use shipwright:investigate (read-only)." % ", ".join(keys))
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    res = decide(event if isinstance(event, dict) else {})
    if res:
        print(json.dumps(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
