#!/usr/bin/env python3
"""UserPromptSubmit hook.

- A task is active in this directory: remind Claude which phase it is in and what to trigger next.
- The user asks Shipwright to deliver something (the word "shipwright" plus a ticket key, or "shipwright" plus a request): tell Claude to start the full delivery now through the
  `shipwright:ship` skill, in this session, instead of just answering.
- A ticket key alone is only a nudge, because the user may just be asking a question about it.
"""

from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402

KEY = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d{1,7}\b")


def project_prefixes() -> set:
    """The Jira project prefixes the playbooks' PR-title patterns name (PD, AIDATASCI, DV ...). A label like P0-2 or SEC-067 in pasted text is not a ticket."""
    out = set()
    try:
        import glob
        import json
        for f in glob.glob(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "playbooks", "*.json")):
            for grp in re.findall(r"\(([A-Z]{2,}(?:\|[A-Z]{2,})*)\)-", json.load(open(f)).get("pr_title_pattern", "")):
                out |= set(grp.split("|"))
    except (OSError, ValueError):
        return set()
    return out
MENTION = re.compile(r"(?<![\w/.-])shipwright(?![\w/.-])", re.IGNORECASE)  # the word, not a path or a `shipwright task ...` command
SYSTEM_EVENT = re.compile(r"\[SYSTEM NOTIFICATION|<task-notification>|<system-reminder>|<agent-message|\[Subagent hand-back\]|Another Claude session sent a message")
COMMAND = re.compile(r"`?shipwright\s+(task|triage|ask|playbook|pack|surface|design-compare|conform|lesson|repos|profile)\b", re.IGNORECASE)


def taskstate_home():
    from pathlib import Path
    return Path(os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright"))


def out(text: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}


def decide(event: dict):
    prompt = event.get("prompt") or ""
    try:
        _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    except taskstate.TaskStateError as e:
        return out(taskstate.state_warning(e))
    if t and t.get("status") == "active":
        ph, nxt = taskstate.phase(t)
        return out("Shipwright %s is in the %s phase. Next: %s" % (t["ticket"], ph, nxt))
    if prompt.lstrip().lower().startswith("/shipwright"):
        return None  # the skill is already being started by the slash command
    if SYSTEM_EVENT.search(prompt):
        return None  # a background-task notification is not the person asking for anything; its text may quote commands and ticket keys
    known = project_prefixes()
    keys = [k for k in dict.fromkeys(KEY.findall(prompt)) if not known or k.split("-")[0] in known]
    if MENTION.search(COMMAND.sub("", prompt)) and (keys or prompt.lstrip().lower().startswith("shipwright")):   # talking about the plugin in passing is not a request
        what = ", ".join(keys) if keys else "the request in the prompt"
        return out("The user asked Shipwright to deliver %s. Do NOT just answer: invoke the `shipwright:ship` skill now (Skill tool, with the request as args) and run it end to end in this session "
                   "as the chief. You may spawn subagents. Read the ticket and the repos first, then ask the person every open question once, in one round (`shipwright ask open`), before any work begins; "
                   "after that round, run the whole journey to completion without asking again. A ticket may be an epic, story, task or bug: the skill routes it. If no ticket key was "
                   "given, treat the request as a new feature with a working name and ask for the Jira key in the question round only if one exists." % what)
    try:
        import resume
        sid = str(event.get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID") or "")
        cut = [r["ticket"] for r in resume.mine(resume.interrupted(3), sid)]     # only work THIS session did: a new terminal never continues another one's
    except Exception:  # noqa: BLE001
        cut = []
    if cut and not keys and re.match(r"\s*(continue|resume|go on|carry on|keep going|proceed|retry|try again)\b", prompt, re.I):
        return out("The person wants the cut-off Shipwright work continued (%s). Run `shipwright resume %s`, read the files it lists and carry on from the recorded next step with the shipwright:ship skill, "
                   "without starting over (an open question batch is asked first: `shipwright ask show KEY`)." % (", ".join(cut), cut[0]))
    saved = [k for k in keys if (taskstate_home() / "tasks" / k).is_dir() or (taskstate_home() / "investigations" / k).is_dir()]
    try:
        import resume
        info = {k: resume.describe(k) for k in saved}
    except Exception:  # noqa: BLE001
        info = {}
    done = {k: i["finished"] for k, i in info.items() if i.get("finished") and str(i.get("next", "")).startswith("finished")}   # the same rule as `shipwright resume`
    closed = [k for k in saved if k in done and not done[k].get("pr")]
    if closed:
        return out("Shipwright closed %s earlier without a code change (for example works as designed): there is no fix to prove. Report that decision from "
                   "`shipwright resume %s` and its scratchpad. If the person asks for new work on it, start it fresh with the shipwright:ship skill."
                   % (", ".join(closed), closed[0]))
    over = [k for k in saved if k in done]
    if over:
        return out("Shipwright already finished %s%s. Do not redo it: prove the fix works instead. `shipwright step start %s` starts the confirm checklist (the same command red before the fix and green on it, the fix's tests, a verdict), "
                   "and the run ends when it is closed; then report the PR and the verdict. A change the person asked for is new work on that PR (`--kind bug --reopen`), never a second PR."
                   % (", ".join(over), "".join(" (%s)" % done[k]["pr"] for k in over if done[k].get("pr")), over[0]))
    if saved:
        return out("Saved Shipwright work exists for %s (an earlier session stopped, for example on an API error). Resume it now, do not start over and do not ask what the files already say: run `shipwright resume %s`, read the files it lists, and continue "
                   "from the recorded next step with the shipwright:ship skill. Never run `shipwright task init` again if a task exists." % (", ".join(saved), saved[0]))
    if keys:
        return out("The prompt mentions ticket %s and there is no active Shipwright task. If the user wants it worked on (not just a question), use the shipwright:ship skill: "
                   "it starts the task and the hooks enforce the order. If they only want it investigated or a fix proposed, use shipwright:investigate (read-only)." % ", ".join(keys))
    return None


def main() -> int:
    if os.environ.get("SHIPWRIGHT_REVIEWER"):
        return 0      # the reviewer the CLI starts is not a Shipwright run: no hints, no holds, no scope (the guard still applies)
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    try:
        import health
        health.beat(event if isinstance(event, dict) else {}, "prompt", phase="prompt")      # the person spoke: the turn is open again
    except Exception:  # noqa: BLE001
        pass
    res = decide(event if isinstance(event, dict) else {})
    if res:
        print(json.dumps(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
