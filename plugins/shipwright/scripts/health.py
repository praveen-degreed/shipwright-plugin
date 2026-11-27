#!/usr/bin/env python3
"""Run health: is a Shipwright run working, waiting, or stalled? Standard library only.

    shipwright health [--json]     every recent run: working, waiting on you, waiting on its work (what, since when) or stalled
    shipwright health watch        the watcher: checks the runs every minute and sends one notification per stall (started by the SessionStart hook)

The hooks write a heartbeat per session to $SHIPWRIGHT_HOME/runs/<session>.json: the last tool call, whether the turn ended, and what the run waits
on (a background agent, the gates job, the person). A run is stalled only when its turn is still open, nothing happened for SHIPWRIGHT_STALL_MIN
minutes (default 20) and nothing it waits on is alive. A plugin cannot restart Claude, so the watcher tells the person, with the command to resume.
PD-135675 (2026-11-27): a session went idle mid-turn and nothing noticed; the person found it hours later. SHIPWRIGHT_WATCH=off starts no watcher.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import home  # noqa: E402

REVIEWERS = ("independent-reviewer", "interrogator", "plan-reviewer", "review")
AGENT_MAX_MIN = 120        # a background agent older than this is not alive any more, whatever was recorded
KEEP_HOURS = 24


def stall_min() -> int:
    try:
        return max(1, int(os.environ.get("SHIPWRIGHT_STALL_MIN") or 20))
    except ValueError:
        return 20


def runs_dir() -> Path:
    return home() / "runs"


def _file(sid: str) -> Path:
    return runs_dir() / ("%s.json" % "".join(c for c in sid if c.isalnum() or c in "-_")[:80])


def load(sid: str) -> dict:
    try:
        return json.loads(_file(sid).read_text())
    except (OSError, ValueError):
        return {}


def _save(sid: str, d: dict) -> None:
    f = _file(sid)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp%d" % os.getpid())
    tmp.write_text(json.dumps(d, indent=1))
    os.replace(tmp, f)


def _sid(event: dict) -> str:
    return str((event or {}).get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID") or "")


def beat(event: dict, what: str, now: float = None) -> None:
    """A sign of life from a hook: the turn is open and working. A prompt from the person also clears what waited on them. Never raises."""
    try:
        sid = _sid(event)
        if not sid:
            return
        d = load(sid)
        now = now or time.time()
        d.update({"session": sid, "cwd": (event or {}).get("cwd") or d.get("cwd") or os.getcwd(), "last_at": now, "last": what[:120], "turn": "open"})
        if what == "prompt":
            d["waits"] = [w for w in d.get("waits") or [] if w.get("kind") != "person"]
        _save(sid, d)
    except Exception:  # noqa: BLE001
        pass


def turn_ended(event: dict, now: float = None) -> None:
    """The Stop hook let the turn end: the run now waits for the person, or for background work it started."""
    try:
        sid = _sid(event)
        if not sid:
            return
        d = load(sid)
        d.update({"session": sid, "turn": "ended", "ended_at": now or time.time(), "last_at": now or time.time(), "last": "turn ended"})
        _save(sid, d)
    except Exception:  # noqa: BLE001
        pass


def wait(sid: str, kind: str, what: str, ref: str = "", pid: int = 0, now: float = None) -> None:
    """Record what the run waits on: kind agent (a background subagent), gates (the gates job's pid) or person."""
    if not sid:
        return
    d = load(sid)
    d.setdefault("session", sid)
    d.setdefault("waits", []).append({"kind": kind, "what": what[:120], "ref": str(ref or ""), "pid": int(pid or 0), "since": now or time.time()})
    _save(sid, d)


def done(sid: str, kind: str, ref: str = "", what: str = "") -> None:
    """The work ended: drop the matching wait (by its id, else the oldest of that kind and name, else the oldest of that kind)."""
    if not sid:
        return
    d = load(sid)
    ws = d.get("waits") or []
    pick = next((w for w in ws if w.get("kind") == kind and ref and w.get("ref") == str(ref)), None) \
        or next((w for w in ws if w.get("kind") == kind and what and w.get("what") == what), None) \
        or next((w for w in ws if w.get("kind") == kind), None)
    if pick:
        ws.remove(pick)
        d["waits"] = ws
        _save(sid, d)


def _alive(pid: int) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def live_waits(d: dict, now: float = None, alive=_alive) -> list:
    now = now or time.time()
    out = []
    for w in d.get("waits") or []:
        if w.get("kind") == "person":
            out.append(w)
        elif w.get("kind") == "agent" and now - float(w.get("since") or 0) < AGENT_MAX_MIN * 60:
            out.append(w)
        elif w.get("kind") == "gates" and alive(w.get("pid")):
            out.append(w)
    return out


def state(d: dict, now: float = None, alive=_alive) -> tuple:
    """(state, detail): working | waiting on you | waiting on its work | stalled."""
    now = now or time.time()
    live = live_waits(d, now, alive)
    work = [w for w in live if w.get("kind") != "person"]
    if any(w.get("kind") == "person" for w in live):
        return "waiting on you", next(w["what"] for w in live if w.get("kind") == "person")
    if d.get("turn") == "ended":
        if work:
            return "waiting on its work", _list(work, now)
        return "waiting on you", "the turn ended; the run goes on when you reply"
    idle = now - float(d.get("last_at") or 0)
    if idle < stall_min() * 60:
        return "working", "last: %s, %s ago" % (d.get("last", "?"), _ago(idle))
    if work:
        return "waiting on its work", _list(work, now)
    return "stalled", "nothing for %s mid-turn (last: %s) and nothing it waits on is alive; resume with `claude --resume %s`" % (
        _ago(idle), d.get("last", "?"), d.get("session", "?"))


def pending_review(sid: str, now: float = None) -> list:
    """Reviewer agents this session started in the background that have not ended: the Stop hook does not ask for their review meanwhile."""
    return [w for w in live_waits(load(sid), now) if w.get("kind") == "agent" and any(r in w.get("what", "") for r in REVIEWERS)]


def _list(ws: list, now: float) -> str:
    return "; ".join("%s %s (%s)" % (w["kind"], w["what"], _ago(now - float(w.get("since") or now))) for w in ws)


def _ago(s: float) -> str:
    s = int(max(0, s))
    return "%ds" % s if s < 90 else ("%dm" % (s // 60) if s < 5400 else "%.1fh" % (s / 3600))


def runs(now: float = None, alive=_alive) -> list:
    now = now or time.time()
    out = []
    for f in sorted(runs_dir().glob("*.json")):
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if now - float(d.get("last_at") or 0) > KEEP_HOURS * 3600:
            continue
        st, why = state(d, now, alive)
        out.append(dict(d, state=st, detail=why))
    return sorted(out, key=lambda r: r.get("last_at", 0), reverse=True)


def render(rs: list) -> str:
    if not rs:
        return "runs: none in the last %dh" % KEEP_HOURS
    return "\n".join(["runs:"] + ["  %-20s %s  (session %s, %s)" % (r["state"], r["detail"], r.get("session", "?")[:8], r.get("cwd", "")) for r in rs])


def notify(title: str, text: str, run=subprocess.run) -> None:
    """A desktop notification: macOS through osascript; elsewhere the line goes to stderr."""
    if sys.platform == "darwin":
        q = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')  # noqa: E731
        run(["osascript", "-e", 'display notification "%s" with title "%s"' % (q(text), q(title))], capture_output=True, timeout=10)
    else:
        print("%s: %s" % (title, text), file=sys.stderr)


def check_once(now: float = None, send=notify, alive=_alive) -> list:
    """One pass of the watcher: one notification per stall (a new stall after new activity notifies again)."""
    now = now or time.time()
    sent = []
    for r in runs(now, alive):
        if r["state"] != "stalled" or float(r.get("notified_for") or 0) == float(r.get("last_at") or 0):
            continue
        send("Shipwright run stalled", "%s: %s" % (Path(r.get("cwd", "")).name or "run", r["detail"]))
        d = load(r["session"])
        d["notified_for"] = r.get("last_at")
        _save(r["session"], d)
        sent.append(r["session"])
    return sent


def _pidfile() -> Path:
    return runs_dir() / "watcher.pid"


def ensure_watcher(popen=subprocess.Popen) -> bool:
    """Start the watcher once per machine (SessionStart). False when it runs already or is switched off."""
    if os.environ.get("SHIPWRIGHT_WATCH", "").lower() in ("off", "0", "no"):
        return False
    try:
        if _alive(int(_pidfile().read_text().strip() or 0)):
            return False
    except (OSError, ValueError):
        pass
    runs_dir().mkdir(parents=True, exist_ok=True)
    p = popen([sys.executable, str(Path(__file__).resolve()), "watch"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    _pidfile().write_text(str(p.pid))
    return True


def watch(interval: int = 60, idle_hours: float = 3.0) -> int:
    """Check every minute; exit when no run moved for idle_hours (the next session starts a new watcher)."""
    while True:
        check_once()
        rs = runs()
        if not rs or time.time() - max(float(r.get("last_at") or 0) for r in rs) > idle_hours * 3600:
            return 0
        time.sleep(interval)


def subagent_stop(event: dict, now: float = None) -> None:
    """SubagentStop hook: a subagent ended, so the run no longer waits on it. A background agent's time and tokens are recorded here: the tool call
    that started it returned at once, so telemetry had 0 seconds and 0 tokens for every reviewer and expert (PD-135675)."""
    try:
        sid, ref, typ = _sid(event), str(event.get("agent_id") or ""), str(event.get("agent_type") or "")
        w = next((x for x in load(sid).get("waits") or [] if x.get("kind") == "agent" and (ref and x.get("ref") == ref or typ and x.get("what") == typ)), None)
        done(sid, "agent", ref=ref, what=typ)
        if w:
            import telemetry
            u = telemetry.usage(str(event.get("agent_transcript_path") or ""))
            telemetry.emit("subagent_end", session=sid, type=w.get("what"), background=True, seconds=round((now or time.time()) - float(w.get("since") or 0)),
                           total_tokens=sum(int(u.get(k) or 0) for k in telemetry.TOKEN_KEYS), **{k: u[k] for k in telemetry.TOKEN_KEYS if k in u})
    except Exception:  # noqa: BLE001
        pass


def main(a: list) -> int:
    if a[:1] == ["watch"]:
        return watch()
    if a[:1] == ["subagent-stop"]:
        try:
            ev = json.load(sys.stdin)
        except ValueError:
            return 0
        subagent_stop(ev if isinstance(ev, dict) else {})
        return 0
    rs = runs()
    print(json.dumps(rs, indent=1) if "--json" in a else render(rs))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
