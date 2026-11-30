#!/usr/bin/env python3
"""Stop hook. If an active Shipwright task has unmet gates, block the stop once with the reasons.

Loop guard: when Claude Code reports `stop_hook_active`, always allow, so a stuck task never traps the session."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402


REAL_STOPS = ("stuck", "access-unrecoverable")   # a need of these classes is a genuine reason to stop


def recent_task(max_age_s: int = 1200, now: float = None, session_id: str = ""):
    """The task a delivery in progress is working on, wherever this session's working directory is: the chief often works from one folder and runs the task in a worktree, so the walk up from the cwd finds nothing. Looks at the snapshots every `shipwright task` command writes."""
    now = now or time.time()
    home = Path(os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright"))
    best = None
    for f in (home / "tasks").glob("*/state.json"):
        try:
            snap = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        for one in snap.get("repos") or [snap]:          # a ticket with a task in several repos: each repo's worktree is a candidate
            if one.get("status") != "active" or now - one.get("updated", 0) > max_age_s or not one.get("worktree"):
                continue
            if session_id and one.get("sessions") and session_id not in one["sessions"]:
                continue   # another session's task (a watcher, a second delivery): never held by it
            if best is None or one.get("updated", 0) > best.get("updated", 0):
                best = one
    if best is None:
        return None, None
    try:
        return taskstate.find_task(best["worktree"])
    except (taskstate.TaskStateError, OSError):
        return None, None


def own_work(event: dict) -> tuple:
    """(an agent of the run is working, the gates job if it runs). A background agent's end wakes the session; the gates job wakes nobody."""
    try:
        import health
        work = health.live_work(str(event.get("session_id") or ""))
    except Exception:  # noqa: BLE001
        return False, None
    return any(w.get("kind") == "agent" for w in work), next((w for w in work if w.get("kind") == "gates"), None)


def decide(event: dict):
    agent_working, gates_job = own_work(event)   # a run waiting on its own work is not held: the hold demands a step it cannot take yet
    if event.get("stop_hook_active"):
        if agent_working:
            return None
        # a stop right after a hold is let through, except a breakdown still moving: held again while an item finished since the last hold
        # (the fifth epic run, 2026-11-21, delivered W0 and W1 and then stopped by choice with three items ready)
        try:
            import sw
            why = sw.surfaces_hold(str(event.get("session_id") or ""), repeat=True)
        except Exception:  # noqa: BLE001
            why = ""
        return {"decision": "block", "reason": why} if why else None
    try:   # the question round is with the person: the session waits for the answers (never pushed on past them)
        import journey
        if journey.waiting_for_person(str(event.get("session_id") or "")):
            return None
    except Exception:  # noqa: BLE001
        pass
    try:
        _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    except taskstate.TaskStateError as e:
        return {"decision": "block", "reason": taskstate.state_warning(e)}
    if not t:
        _root, t = recent_task(session_id=str(event.get("session_id") or ""))
    if not t:
        if agent_working:
            return None
        try:   # before item 9 no task exists: hold an open checklist that THIS session worked on (never another session's)
            import checklist
            why = checklist.session_hold(str(event.get("session_id") or ""))
        except ImportError:
            why = ""
        if not why:
            try:   # a breakdown this session split and reviewed (an epic, or a story or task split into items), with an item ready: keep going
                import sw
                why = sw.surfaces_hold(str(event.get("session_id") or ""))
            except Exception:  # noqa: BLE001
                why = ""
        return {"decision": "block", "reason": why} if why else None
    if any(n.get("class") in REAL_STOPS for n in taskstate.open_needs(t)):
        return None
    try:   # a checklist item blocked with a recorded reason is a genuine stop: the reason goes to the person
        import checklist
        if checklist.is_blocked(str(t.get("ticket") or "")):
            return None
    except ImportError:
        pass
    taskstate.refresh_repo_review(t, _root)
    reasons = taskstate.unmet(t)
    if not reasons:
        if t.get("breakdown") and not agent_working:   # the item's task is done; the breakdown is not: record the item and go on to the next
            try:
                import sw
                why = sw.surfaces_hold(str(event.get("session_id") or ""))
            except Exception:  # noqa: BLE001
                why = ""
            return {"decision": "block", "reason": why} if why else None
        return None
    # PD-135675: 66 blast-radius holds while the experts, reviewers and gates job that the write-up needs first were still running
    if agent_working:
        return None              # a background agent's end wakes the session, and this hook checks again then
    if gates_job:                # the gates job wakes nobody: wait for it inside one command instead of being held again and again
        import health
        return {"decision": "block", "reason": "The gates job is still running (started %s ago). Wait for it in one command: `shipwright task gates --wait` "
                "with the Bash timeout set to 600000 (it returns when the gates end, or after about nine minutes; run it again until they end). Then: %s" % (
                    health._ago(time.time() - float(gates_job.get("since") or time.time())), "; ".join(reasons))}
    ph, nxt = taskstate.phase(t)
    return {"decision": "block", "reason": "Shipwright task %s is not finished (phase: %s):\n- %s\nNext: %s\nIf you are truly stuck (an ask-class decision with no safe default), run `shipwright task need-human --class stuck --question Q --default D --evidence E`, finish the independent parts and then stop; otherwise continue with the next step." % (t.get("ticket", "?"), ph, "\n- ".join(reasons), nxt)}


def main() -> int:
    if os.environ.get("SHIPWRIGHT_REVIEWER"):
        return 0      # the reviewer the CLI starts is not a Shipwright run: no hints, no holds, no scope (the guard still applies)
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    out = decide(event if isinstance(event, dict) else {})
    try:
        import telemetry
        key = ""
        try:
            import taskstate
            _, t = taskstate.find_task(event.get("cwd") or os.getcwd())
            key = (t or {}).get("ticket", "")
        except Exception:  # noqa: BLE001
            pass
        if out:
            telemetry.emit("stop_blocked", key=key, reason=str(out.get("reason") or out.get("decision") or ""))
        u = telemetry.usage(event.get("transcript_path") or "")
        if u:
            telemetry.context(str(event.get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID") or ""), model=u.get("model", ""))
            telemetry.emit("session_usage", key=key, **u)        # cumulative for the session; the summary keeps the latest line per session
        try:   # how the run stands at this stop: the last one per session is its outcome
            import checklist
            ck, cs = checklist.session_checklist(str(event.get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID") or ""))
            if cs:
                telemetry.emit("run_state", key=ck, held=bool(out), **checklist.run_state(cs), **{k: u.get(k) for k in telemetry.TOKEN_KEYS + ("model",) if k in u})
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    try:
        import health
        if out:
            health.beat(event, "stop held: %s" % str(out.get("reason") or "")[:80], phase="post")
            health.mark(str(event.get("session_id") or ""), shipwright=True)       # Shipwright held this session: it is a Shipwright run
        else:
            split = health.turn_ended(event)          # the turn ended: the run waits on the person, or on background work it started
            if split and health.load(str(event.get("session_id") or "")).get("shipwright"):
                import telemetry
                telemetry.emit("time_split", session=str(event.get("session_id") or ""), **split)    # cumulative; the report keeps the latest
    except Exception:  # noqa: BLE001
        pass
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
