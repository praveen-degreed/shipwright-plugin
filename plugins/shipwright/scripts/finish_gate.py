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
    """Under the driver, a run that hands over its proposal or its PR must first say what is worth remembering: candidate notes in
    $SHIPWRIGHT_HOME/knowledge-proposed (written within the last hour) or a line in $SHIPWRIGHT_RUN_DIR/notes.txt saying why there are none.
    Notes it wrote must pass `knowledge check`. It blocks at most twice per run (a counter in the run folder), so it can never trap a run."""
    run_dir = os.environ.get("SHIPWRIGHT_RUN_DIR")
    if not run_dir:
        return None
    try:
        with open(os.path.join(run_dir, "checkpoint.json")) as f:
            cp = json.load(f)
    except (OSError, ValueError):
        return None
    counter = os.path.join(run_dir, ".notes_gate")
    try:
        used = int(open(counter).read().strip() or 0)
    except (OSError, ValueError):
        used = 0
    if cp.get("kind") not in ("proposal", "pr") or os.path.exists(os.path.join(run_dir, "notes.txt")) or used >= 2:
        return None
    home = os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright")
    cutoff = float(cp.get("at") or 0) - 3600
    fresh = []
    for dp, _dn, fns in os.walk(os.path.join(home, "knowledge-proposed")):
        fresh += [os.path.join(dp, fn) for fn in fns if fn.endswith(".md") and os.path.getmtime(os.path.join(dp, fn)) >= cutoff]

    def block(reason):
        open(counter, "w").write(str(used + 1))
        return {"decision": "block", "reason": reason}

    if not fresh:
        return block("Before you stop: was anything in this run worth remembering for a later ticket (a cross-repo habit, a dropped field, a build, test or access fact, something the reviewers or the interrogator caught)? "
                     "Write up to 3 candidate notes as in step 4c of the investigate skill (into $SHIPWRIGHT_HOME/knowledge-proposed/), or write one line 'no notes: <why>' to "
                     "$SHIPWRIGHT_RUN_DIR/notes.txt. Then stop again.")
    import knowledge
    errs = []
    for f in fresh:
        errs += knowledge.check_note(__import__("pathlib").Path(f), __import__("pathlib").Path(os.environ.get("SHIPWRIGHT_REPOS_ROOT") or os.path.expanduser("~/Degreed")))[0]
    if errs:
        return block("The notes you wrote do not pass the check; fix each (re-copy the quote exactly from the file, or drop the claim) and stop again:\n- " + "\n- ".join(errs[:6]))
    return None


def decide(event: dict):
    g = notes_gate()
    if g:
        return g
    if event.get("stop_hook_active"):
        return None
    _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
