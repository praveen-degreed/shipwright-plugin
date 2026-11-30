#!/usr/bin/env python3
"""PostToolUse hook on every tool. After a `shipwright task ...` command, tell Claude which skill or agent comes next. Records telemetry: a usage
mark after each `shipwright step` command (tokens per checklist item), a phase mark and a cost mark when a task's, item's or checklist's phase
changes or an item ends (tokens and dollars per piece of work and phase), and each subagent's end (tokens and time, booked to the work)."""

from __future__ import annotations

import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402
import whose  # noqa: E402


def decide(event: dict):
    cmd = (event.get("tool_input") or {}).get("command") or ""
    if "shipwright" not in cmd or " task " not in cmd + " ":
        return None
    try:
        _root, t = whose.task_of(event)
    except taskstate.TaskStateError as e:
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": taskstate.state_warning(e)}}
    if not t:
        return None
    ph, nxt = taskstate.phase(t)
    if not nxt:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "Phase is now %s. Next: %s" % (ph, nxt)}}


SW_CMD = re.compile(r"\bshipwright\s+(task|surface|step)\b")
SURFACE = re.compile(r"\bshipwright\s+surface\s+(\w+)\s+([A-Z][A-Z0-9]{1,9}-\d{1,7})\b")
SURFACE_PHASE = {"next": "items", "done": "items", "block": "items", "verify": "whole-ticket check"}
ITEM_END = re.compile(r"\bshipwright\s+(?:surface\s+(?:done|block)|step\s+(?:done|skip|block))\b")


def where(event: dict) -> tuple:
    """(work, phase, key, task) for the session now: the task in the working directory ("KEY" or "KEY W3" for a breakdown's item) and its phase;
    without a task, the bug checklist's key and the phase of its current item; ("", "", "", None) when neither exists."""
    try:
        _root, t = whose.task_of(event)
    except taskstate.TaskStateError:
        t = None
    if t:
        return ("%s %s" % (t.get("ticket", ""), t.get("item") or "")).strip(), taskstate.phase(t)[0], t.get("breakdown") or t.get("ticket", ""), t
    try:
        import checklist
        import telemetry
        key, s = checklist.session_checklist(str(event.get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID") or ""))
        cur = checklist.current(s) if s else None
        if key:
            n = cur["id"] if cur else 0
            return key, next((name for name, rng in telemetry.PHASES if n in rng), "finished" if s and not cur else "triage"), key, None
    except Exception:  # noqa: BLE001
        pass
    m = SURFACE.search((event.get("tool_input") or {}).get("command") or "")
    if m:            # the chief between items, outside any item's task: the breakdown itself
        return m.group(2), SURFACE_PHASE.get(m.group(1), "breakdown"), m.group(2), None
    return "", "", "", None


def _size(t: dict):
    """A ticket's size for the stamps: the breakdown's work items, or 1 for a single task."""
    try:
        if t.get("surfaces"):
            return len(json.loads(open(t["surfaces"]).read()).get("work_items") or []) or 1
    except (OSError, ValueError, TypeError):
        pass
    return 1


def _breakdown_kind(t: dict) -> str:
    """The kind of the ticket an item belongs to, from its breakdown file (`ticket_kind`: epic or story), or ""."""
    try:
        return str(json.loads(open(t["surfaces"]).read()).get("ticket_kind") or "")
    except (OSError, ValueError, TypeError, KeyError):
        return ""


def cost_mark(event: dict, work: str, phase: str, sid: str) -> None:
    """The session's cumulative tokens now, booked to WORK in PHASE: the tokens since the mark before were spent there."""
    import telemetry
    u = telemetry.usage(event.get("transcript_path") or "")
    if not u:
        return
    telemetry.context(sid, model=u.get("model", ""), transcript=event.get("transcript_path") or "")
    telemetry.emit("cost_mark", session=sid, work=work, phase=phase or "?", **{k: u.get(k) for k in telemetry.TOKEN_KEYS + ("turns", "model") if k in u},
                   **split_now(sid))


def split_now(sid: str) -> dict:
    """The heartbeat's time split so far (cumulative seconds per bucket), as split_<bucket> fields: two marks give the time between them
    as working, waiting on the person and stalled, for runs whose transcript is not on the machine. {} when the session has no heartbeat."""
    try:
        import health
        d = health.load(sid)
        return {"split_" + k: v for k, v in health.split(d).items()} if d else {}
    except Exception:  # noqa: BLE001
        return {}


def phase_mark(event: dict) -> None:
    """After a `shipwright task|surface|step` command: telemetry `phase_entered` when the work's phase changed, with a cost mark for the phase
    that ended, and a cost mark when an item ended (0.20.9: phases were marked after `task` commands only, and tokens per item for bugs only)."""
    try:
        import health
        import telemetry
        if event.get("agent_id") or not SW_CMD.search((event.get("tool_input") or {}).get("command") or ""):
            return          # a subagent's own commands: its transcript is not the session's, so its marks would book the wrong tokens
        sid = str(event.get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID") or "")
        work, ph, key, t = where(event)
        if not sid or not work:
            return
        telemetry.context(sid, transcript=event.get("transcript_path") or "")
        if t:          # an item's task is not the ticket: the ticket's kind (epic, story) is its breakdown's (0.21.3: an epic's run read "kind ?")
            telemetry.context(sid, ticket_kind=_breakdown_kind(t) if t.get("breakdown") else t.get("kind", ""), ticket_size=_size(t))
        with health._locked(sid):
            d = health.load(sid)
            prev = (d.get("phases") or {}).get(work)
            if (d.get("now") or {}).get("work") != work or prev != ph:
                d["now"] = {"work": work, "phase": ph, "since": time.time()}    # what the run works on now, for the live views
            if prev != ph:
                d.setdefault("phases", {})[work] = ph
                d["shipwright"] = True
            d.setdefault("session", sid)
            health._save(sid, d)
        if prev != ph:
            cost_mark(event, work, prev or "start", sid)
            telemetry.emit("phase_entered", session=sid, key=key, item=work, phase=ph)
        elif ITEM_END.search((event.get("tool_input") or {}).get("command") or ""):
            cost_mark(event, work, ph, sid)
    except Exception:  # noqa: BLE001
        pass


STEP_CMD = re.compile(r"\bshipwright\s+step\s+(done|skip|block|facts)\b(?:\s+(\d+))?")


def record(event: dict) -> None:
    """Telemetry after a tool call. After `shipwright step done|skip|block|facts`: a usage mark, the session's cumulative tokens at that moment, so an
    item's tokens are the difference between its mark and the one before. After a subagent (Agent or Task): its end, tokens and time. Never raises."""
    try:
        import telemetry
        import checklist
        sid = str(event.get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID") or "")
        tool = event.get("tool_name") or ""
        inp = event.get("tool_input") or {}
        if tool == "SendMessage":
            # a message to a finished subagent resumes it in the background: the run waits on it again until its SubagentStop (2026-11-30, a
            # resumed design author was not seen, and the Stop hook held the session on an item the batch plan itself was holding)
            res = event.get("tool_response")
            res = res if isinstance(res, dict) else {}
            aid = str(res.get("resumedAgentId") or "")
            if aid and sid:
                import health
                health.wait(sid, "agent", "resumed", ref=aid, work=where(event)[0])
            return
        if tool == "Bash" and not STEP_CMD.search(inp.get("command") or ""):
            return
        # the ticket the call names (a `step` command's KEY, a subagent's brief), else the session's latest checklist: with several tickets in
        # one session, the latest checklist is some other ticket's (2026-11-30)
        named = whose.keys_in(inp.get("command") or "") if tool == "Bash" else []
        if tool in ("Agent", "Task"):
            _r, bt = whose.task_of_text(inp.get("prompt") or "")
            one = (bt.get("breakdown") or bt.get("ticket")) if bt else whose.ticket_of_brief(inp.get("prompt") or "")
            named = [one] if one else []
        key, s = checklist.session_checklist(sid)
        if named and named[0] != key:
            key, s = named[0], (checklist.load(named[0]) if checklist.exists(named[0]) else None)
        cur = checklist.current(s) if s else None
        if tool == "Bash":
            m = STEP_CMD.search((event.get("tool_input") or {}).get("command") or "")
            if not m:
                return
            aid = str(event.get("agent_id") or "")
            # a subagent's step command marks the subagent's own tokens (its transcript), not the session's: the marks are diffed per session and agent
            af = whose._agent_file(event, aid) if aid else None
            u = telemetry.usage(str(af) if af else (event.get("transcript_path") or ""))
            if u:
                item = int(m.group(2)) if m.group(2) else (cur["id"] if cur else 0)
                if not aid:
                    telemetry.context(sid, transcript=event.get("transcript_path") or "")
                telemetry.emit("usage_mark", key=key, item=item, step=m.group(1), agent=aid, **{k: u.get(k) for k in telemetry.TOKEN_KEYS + ("turns", "model") if k in u},
                               **split_now(sid))
        elif tool in ("Agent", "Task"):
            res = event.get("tool_response")
            res = res if isinstance(res, dict) else {}
            if res.get("isAsync") or inp.get("run_in_background"):
                # a background agent returns at once: the run now waits on it until SubagentStop (its time and tokens come then, not here)
                import health
                health.wait(sid, "agent", inp.get("subagent_type") or "general-purpose", ref=str(res.get("agentId") or ""), work=named[0] if named else where(event)[0])
                return
            usage = res.get("usage") if isinstance(res.get("usage"), dict) else {}
            fields = {k: int(usage.get(k) or 0) for k in telemetry.TOKEN_KEYS if k in usage}
            telemetry.emit("subagent_end", key=key, item=cur["id"] if cur else 0, type=inp.get("subagent_type") or "general-purpose", work=named[0] if named else where(event)[0],
                           seconds=round((res.get("totalDurationMs") or 0) / 1000), total_tokens=int(res.get("totalTokens") or 0),
                           tool_uses=int(res.get("totalToolUseCount") or 0), error=bool(res.get("is_error") or res.get("error")),
                           response_fields="" if fields or res.get("totalTokens") else ",".join(sorted(res))[:200], **fields)
    except Exception:  # noqa: BLE001
        pass


def main() -> int:
    if os.environ.get("SHIPWRIGHT_REVIEWER"):
        return 0      # the reviewer the CLI starts is not a Shipwright run: no hints, no holds, no scope (the guard still applies)
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    if isinstance(event, dict):
        try:
            import health
            health.beat(event, str(event.get("tool_name") or "tool"), phase="post")    # the tool returned: no permission prompt is open
        except Exception:  # noqa: BLE001
            pass
        record(event)
        if event.get("tool_name") == "Bash":
            phase_mark(event)
    if isinstance(event, dict) and event.get("tool_name") in ("Agent", "Task"):
        return 0
    out = decide(event if isinstance(event, dict) else {})
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
