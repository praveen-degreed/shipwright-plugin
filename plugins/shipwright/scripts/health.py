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

AGENT_MAX_MIN = 120        # a background agent older than this is not alive any more, whatever was recorded
AGENT_QUIET_S = 15 * 60    # a working agent writes its transcript all the time; one silent this long died (the Mac slept, Claude Code restarted)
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


def _locked(sid: str):
    import contextlib
    try:
        import fcntl
    except ImportError:
        return contextlib.nullcontext()

    @contextlib.contextmanager
    def held():
        f = _file(sid).with_suffix(".lock")
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)
    return held()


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


def _is_shipwright(event: dict) -> bool:
    ti = (event or {}).get("tool_input") or {}
    text = " ".join(str(ti.get(k, "")) for k in ("command", "file_path", "skill", "subagent_type", "prompt"))[:4000]
    return "shipwright" in text.lower()


BUCKETS = ("model_working", "tools", "agents", "waiting_on_you", "stalled")
QUIET_TOOLS = ("Bash", "Agent", "Task")       # tools that may run long on their own; any other tool open past the stall limit waited on a prompt


def _tick(d: dict, now: float, new: str) -> None:
    """Close the interval since the last change into its bucket and start NEW (0.20.9: where a run's time goes). Model time past the stall limit
    is stalled, or background agents' time when one is alive; a tool other than Bash or an agent open that long waited on a permission prompt, so on the person."""
    t0, cur = float(d.get("bucket_since") or 0), d.get("bucket") or ""
    split = d.setdefault("split", {})
    if cur in BUCKETS and t0 and now > t0:
        span, lim = now - t0, stall_min() * 60
        if cur == "agents" and not _live_work(d, now):
            # the work the run waited on ended during the interval: its time up to then, the rest waited on the person (a gates job that ended
            # without a word, or an agent past its limit, ends at the last moment it was known alive)
            ends = [float(d.get("work_ended_at") or 0)] + [float(w.get("since") or 0) + AGENT_MAX_MIN * 60 for w in d.get("waits") or []
                                                          if w.get("kind") == "agent"]
            end = min(max(max(ends), t0), now)
            split["agents"] = split.get("agents", 0) + end - t0
            split["waiting_on_you"] = split.get("waiting_on_you", 0) + now - end
        elif cur == "model_working" and span > lim:
            quiet = "agents" if _live_work(d, now) else "stalled"   # the same rule as state()
            split["model_working"] = split.get("model_working", 0) + lim
            split[quiet] = split.get(quiet, 0) + span - lim
        elif cur == "tools" and span > lim and (d.get("open_tool") or {}).get("tool") not in QUIET_TOOLS:
            split["waiting_on_you"] = split.get("waiting_on_you", 0) + span
        else:
            split[cur] = split.get(cur, 0) + span
    d["bucket"], d["bucket_since"] = new, now


def _live_work(d: dict, now: float) -> list:
    return [w for w in live_waits(d, now) if w.get("kind") != "person"]


def split(d: dict, now: float = None) -> dict:
    """Seconds per bucket so far, the open interval included (rounded)."""
    x = dict(d)
    x["split"] = dict(d.get("split") or {})
    _tick(x, now or time.time(), x.get("bucket") or "")
    return {k: int(round(x["split"].get(k, 0))) for k in BUCKETS}


def beat(event: dict, what: str, now: float = None, phase: str = "pre") -> None:
    """A sign of life from a hook: the turn is open and working. phase pre (a tool is about to run: it may wait on a permission prompt), post (it
    returned) or prompt (the person spoke: what waited on them is cleared). A subagent's own tool calls are its work, not the session's turn, and
    are left out. Only a session that touched Shipwright is watched. Never raises."""
    try:
        sid = _sid(event)
        if not sid:
            return
        now = now or time.time()
        key = _key_of(event) if phase != "prompt" else ""
        if (event or {}).get("agent_id"):
            if key and _file(sid).exists():          # a subagent's call is its ticket's last action, never the session's turn
                with _locked(sid):
                    d = load(sid)
                    _by_key(d, key, what, now, str(event.get("agent_id")))
                    _save(sid, d)
            return
        with _locked(sid):
            d = load(sid)
            if key:
                _by_key(d, key, what, now, "")
            d.update({"session": sid, "cwd": (event or {}).get("cwd") or d.get("cwd") or os.getcwd(), "last_at": now, "last": what[:120], "turn": "open"})
            if _is_shipwright(event):
                d["shipwright"] = True
            _tick(d, now, "tools" if phase == "pre" else "model_working")
            if phase == "pre":
                d["open_tool"] = {"tool": what[:60], "since": now}
            else:
                d.pop("open_tool", None)
            if phase == "prompt":
                d["waits"] = [w for w in d.get("waits") or [] if w.get("kind") != "person"]
            _save(sid, d)
    except Exception:  # noqa: BLE001
        pass


def _key_of(event: dict) -> str:
    try:
        import whose
        return whose.key_of(event)
    except Exception:  # noqa: BLE001
        return ""


def _by_key(d: dict, key: str, what: str, now: float, agent: str) -> None:
    """The last action per ticket: with several tickets in one session (a subagent each), the session's own last tool says nothing about any one
    of them (2026-11-30: every row of nine showed the session's latest tool)."""
    d.setdefault("by_key", {})[key] = {"last": what[:120], "at": now, "agent": agent}


def for_key(d: dict, key: str, now: float = None) -> dict:
    """A session's live record as one ticket sees it, when the session worked several tickets: its own last action and how long ago; None when
    the session is alive but this ticket is not (no action of its own, its subagent's included, within the stall limit, and no background work
    of its own alive). 0.21.7: eight finished tickets read "running" because they shared one live session."""
    bk = (d or {}).get("by_key") or {}
    if not d or len(bk) < 2 or not key:
        return d
    e = bk.get(key)
    now = now or time.time()
    mine = [w for w in live_waits(d, now) if w.get("kind") != "person" and str(w.get("work") or "").split(" ")[0] == key]
    if (not e or now - float(e.get("at") or 0) > stall_min() * 60) and not mine:
        return None
    out = dict(d)
    if not e:
        out["detail"] = "waiting on its own work: %s" % _list(mine, now)
        return out
    out.update({"last": e["last"], "last_key_at": e["at"]})
    if d.get("state") == "working":
        out["detail"] = "last for %s: %s, %s ago%s" % (key, e["last"], _ago(now - float(e["at"])), " (a subagent)" if e.get("agent") else "")
    return out


def mark(sid: str, **fields) -> None:
    """Set fields on a session's record under its lock (the Stop hook marks a session Shipwright held as a Shipwright run)."""
    if not sid:
        return
    with _locked(sid):
        d = load(sid)
        d.setdefault("session", sid)
        d.update(fields)
        _save(sid, d)


def turn_ended(event: dict, now: float = None) -> dict:
    """The Stop hook let the turn end: the run now waits for the person, or for background work it started. Returns the time split so far."""
    try:
        sid = _sid(event)
        if not sid or (event or {}).get("agent_id"):
            return {}
        now = now or time.time()
        with _locked(sid):
            d = load(sid)
            _tick(d, now, "agents" if _live_work(d, now) else "waiting_on_you")
            d.update({"session": sid, "turn": "ended", "ended_at": now, "last_at": now, "last": "turn ended"})
            d.pop("open_tool", None)
            _save(sid, d)
            return split(d, now)
    except Exception:  # noqa: BLE001
        return {}


def wait(sid: str, kind: str, what: str, ref: str = "", pid: int = 0, now: float = None, work: str = "") -> None:
    """Record what the run waits on: kind agent (a background subagent), gates (the gates job's pid) or person. WORK is the task or item that
    started it, so a background agent's tokens are booked to it when it ends."""
    if not sid:
        return
    with _locked(sid):
        d = load(sid)
        d.setdefault("session", sid)
        d["shipwright"] = d.get("shipwright") or kind == "gates"
        d.setdefault("waits", []).append({"kind": kind, "what": what[:120], "ref": str(ref or ""), "pid": int(pid or 0), "since": now or time.time(),
                                          "work": work[:80]})
        _save(sid, d)


def done(sid: str, kind: str, ref: str = "", what: str = "") -> dict:
    """The work ended: drop the matching wait, by its id, or by its name when the end carries no id. Returns the wait it dropped, or {}."""
    if not sid:
        return {}
    with _locked(sid):
        d = load(sid)
        ws = d.get("waits") or []
        pick = next((w for w in ws if w.get("kind") == kind and ref and w.get("ref") == str(ref)), None) \
            or next((w for w in ws if w.get("kind") == kind and not ref and what and w.get("what") == what), None)
        if pick:
            ws.remove(pick)
            d["waits"] = ws
            now = time.time()
            d["work_ended_at"] = now
            if d.get("turn") == "ended" and d.get("bucket") == "agents" and not _live_work(d, now):
                _tick(d, now, "waiting_on_you")          # the last background work ended with the turn closed: from now on the run waits on the person
            _save(sid, d)
        return pick or {}


def _alive(pid: int) -> bool:
    if not pid or int(pid) <= 0:
        return False          # os.kill(0, 0) signals our own process group: an empty pid file is not a running process
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def agent_transcript(sid: str, ref: str):
    """The background agent's own transcript (Claude Code names it after the agent id the Agent tool returned), or None."""
    if not sid:
        return None
    try:            # an empty ref names no file: an agent started with no id is never taken as working
        import transcripts
        clean = lambda s: "".join(c for c in s if c.isalnum() or c in "-_")  # noqa: E731
        hits = sorted((transcripts.claude_dir() / "projects").glob("*/%s/subagents/agent-%s.jsonl" % (clean(sid), clean(ref))))
        return hits[0] if hits else None
    except Exception:  # noqa: BLE001
        return None


def _agent_quiet(sid: str, w: dict) -> bool:
    """True when the agent's transcript exists and has not moved for AGENT_QUIET_S: it is not working any more."""
    tr = agent_transcript(sid, str(w.get("ref") or ""))
    try:
        return bool(tr) and time.time() - tr.stat().st_mtime > AGENT_QUIET_S
    except OSError:
        return False


def live_waits(d: dict, now: float = None, alive=_alive) -> list:
    now = now or time.time()
    out = []
    for w in d.get("waits") or []:
        if w.get("kind") == "person":
            out.append(w)
        elif w.get("kind") == "agent" and now - float(w.get("since") or 0) < AGENT_MAX_MIN * 60 and not _agent_quiet(d.get("session", ""), w):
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
    if d.get("open_tool"):
        return "waiting on you", "%s has not returned for %s: a long command, or a permission prompt waiting for you" % (d["open_tool"].get("tool"), _ago(idle))
    return "stalled", "quiet for %s mid-turn (last: %s), nothing it waits on is alive: stalled, or interrupted; resume with `claude --resume %s`" % (
        _ago(idle), d.get("last", "?"), d.get("session", "?"))


def live_work(sid: str, now: float = None) -> list:
    """The run's own work that is provably still going: the gates job while its process lives, and a background agent whose transcript moved
    in the last AGENT_QUIET_S. Letting a turn end on an agent that died would leave nothing to wake the run, so a recorded agent alone is not
    enough here."""
    if not sid:
        return []
    out = []
    for w in live_waits(load(sid), now):
        if w.get("kind") == "gates":
            out.append(w)
        elif w.get("kind") == "agent":
            tr = agent_transcript(sid, str(w.get("ref") or ""))
            try:
                if tr and time.time() - tr.stat().st_mtime <= AGENT_QUIET_S:
                    out.append(w)
            except OSError:
                pass
    return out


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
        if now - float(d.get("last_at") or 0) > KEEP_HOURS * 3600 or not d.get("shipwright"):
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
        try:
            send("Shipwright run stalled", "%s: %s" % (Path(r.get("cwd", "")).name or "run", r["detail"]))
        except Exception:  # noqa: BLE001
            pass
        mark(r["session"], notified_for=r.get("last_at"))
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
        try:
            check_once()
        except Exception:  # noqa: BLE001 - one bad pass never stops the watcher
            pass
        rs = runs()
        if not rs or time.time() - max(float(r.get("last_at") or 0) for r in rs) > idle_hours * 3600:
            return 0
        time.sleep(interval)


def subagent_stop(event: dict, now: float = None) -> None:
    """SubagentStop hook: a subagent ended, so the run no longer waits on it. A background agent's time and tokens are recorded here: the tool call
    that started it returned at once, so telemetry had 0 seconds and 0 tokens for every reviewer and expert (PD-135675)."""
    try:
        sid, ref, typ = _sid(event), str(event.get("agent_id") or ""), str(event.get("agent_type") or "")
        w = done(sid, "agent", ref=ref, what=typ)
        if w:
            import telemetry
            u = telemetry.usage(str(event.get("agent_transcript_path") or ""))
            telemetry.emit("subagent_end", session=sid, type=w.get("what"), background=True, seconds=round((now or time.time()) - float(w.get("since") or 0)),
                           total_tokens=sum(int(u.get(k) or 0) for k in telemetry.TOKEN_KEYS), work=w.get("work", ""), model=u.get("model", ""),
                           **{k: u[k] for k in telemetry.TOKEN_KEYS if k in u})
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
