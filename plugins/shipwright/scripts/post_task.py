#!/usr/bin/env python3
"""PostToolUse hook on Bash, Agent and Task. After a `shipwright task ...` command, tell Claude which skill or agent comes next. Records telemetry:
a usage mark after each `shipwright step` command (tokens per item) and each subagent's end (tokens and time)."""

from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402


def decide(event: dict):
    cmd = (event.get("tool_input") or {}).get("command") or ""
    if "shipwright" not in cmd or " task " not in cmd + " ":
        return None
    try:
        _root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    except taskstate.TaskStateError as e:
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": taskstate.state_warning(e)}}
    if not t:
        return None
    ph, nxt = taskstate.phase(t)
    phase_mark(event, t, ph)
    if not nxt:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "Phase is now %s. Next: %s" % (ph, nxt)}}


def phase_mark(event: dict, t: dict, ph: str) -> None:
    """Telemetry `phase_entered` when a task's phase changes, so the report can say how long each phase took (it showed 0.0 minutes everywhere)."""
    try:
        import health
        import telemetry
        sid = str(event.get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID") or "")
        if not sid:
            return
        tag = "%s %s" % (t.get("ticket", ""), t.get("item") or "")
        with health._locked(sid):
            d = health.load(sid)
            if (d.get("phases") or {}).get(tag) == ph:
                return
            d.setdefault("phases", {})[tag] = ph
            d.setdefault("session", sid)
            d["shipwright"] = True
            health._save(sid, d)
        telemetry.emit("phase_entered", session=sid, key=t.get("breakdown") or t.get("ticket", ""), item=tag.strip(), phase=ph)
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
        key, s = checklist.session_checklist(sid)
        cur = checklist.current(s) if s else None
        tool = event.get("tool_name") or ""
        if tool == "Bash":
            m = STEP_CMD.search((event.get("tool_input") or {}).get("command") or "")
            if not m:
                return
            u = telemetry.usage(event.get("transcript_path") or "")
            if u:
                item = int(m.group(2)) if m.group(2) else (cur["id"] if cur else 0)
                telemetry.emit("usage_mark", key=key, item=item, step=m.group(1), **{k: u.get(k) for k in telemetry.TOKEN_KEYS + ("turns", "model") if k in u})
        elif tool in ("Agent", "Task"):
            inp, res = event.get("tool_input") or {}, event.get("tool_response")
            res = res if isinstance(res, dict) else {}
            if res.get("isAsync") or inp.get("run_in_background"):
                # a background agent returns at once: the run now waits on it until SubagentStop (its time and tokens come then, not here)
                import health
                health.wait(sid, "agent", inp.get("subagent_type") or "general-purpose", ref=str(res.get("agentId") or ""))
                return
            usage = res.get("usage") if isinstance(res.get("usage"), dict) else {}
            fields = {k: int(usage.get(k) or 0) for k in telemetry.TOKEN_KEYS if k in usage}
            telemetry.emit("subagent_end", key=key, item=cur["id"] if cur else 0, type=inp.get("subagent_type") or "general-purpose",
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
    if isinstance(event, dict) and event.get("tool_name") in ("Agent", "Task"):
        return 0
    out = decide(event if isinstance(event, dict) else {})
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
