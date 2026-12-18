#!/usr/bin/env python3
"""The Shipwright dashboard: every run's metrics and blockers on one local page. It shows; it changes nothing. You act in the Claude session, in
your terminal or on GitHub, and each blocker says where.

    shipwright dashboard [--port N] [--no-open] [--all]     serve it on 127.0.0.1 (refreshed every few seconds) and open it
    shipwright dashboard --json [KEY]                       the same data as JSON, for one run or all

Data, all on this machine: the plugin's telemetry events, Claude Code's transcripts of each session and its subagents, and the heartbeat files.
The numbers come from the same code as `shipwright telemetry report`, so the page and the report never disagree. Transcript text is never on
the page unless you click an error; tool names, times, counts and the first words of an error are. Each run's numbers are also kept in
$SHIPWRIGHT_HOME/telemetry/run-summaries.json, so they outlive Claude Code deleting old transcripts (30 days by default).

Run states: running; waiting on its work (agents or the gates job); waiting on you; stuck (quiet with nothing it waits on alive);
blocked (it stopped and needs you); PR open; done; abandoned (it ended without saying how). Standard library only."""

from __future__ import annotations

import datetime
import json
import os
import re
import secrets
import sys
import threading
import time
import webbrowser
from collections import Counter, defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import health  # noqa: E402
import telemetry  # noqa: E402
import transcripts  # noqa: E402
from common import home  # noqa: E402

REFRESH_S = 8
PAGE = Path(__file__).with_name("dashboard.html")
ROUTINE = ("Read", "Grep", "Glob", "LS", "TodoWrite", "ToolSearch")      # hidden on the step list unless asked: they say little about a run
FAILURE_TYPES = (("gate_failed", "Gate failed"), ("evidence_refused", "Evidence refused"), ("guard_denied", "Guard denied"),
                 ("permission_refused", "Permission refused"), ("api_error", "API error"), ("tool_error", "Tool error"))
GUARD_SOURCES = ("Shipwright guard", "Shipwright scope")
PERMISSION_SOURCES = ("auto-mode classifier", "you declined")
LIVE_STATES = {"working": "running", "waiting on its work": "waiting on its work", "waiting on you": "waiting on you", "stalled": "stuck"}


def _ts(s) -> float:
    return telemetry._ts({"ts": s}) if s else 0.0


def _iso(t: float) -> str:
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t else ""


def _rows_by_run(rows: list) -> dict:
    """The telemetry rows of each run, keyed (ticket, session), with the same owner rule as the report."""
    by = defaultdict(list)
    for r, owner in zip(rows, telemetry._owners(rows)):
        if owner:
            by[(owner, r.get("session") or "?")].append(r)
    for rs in by.values():
        rs.sort(key=lambda r: r.get("ts", ""))
    return by


# ---------------------------------------------------------------- steps of a run


def steps(run: dict, rows: list, end: float) -> list:
    """The run cut into steps, each with its own window: a breakdown's items (with the planning before the first), a checklist's items in the
    order they closed, or the run whole when it recorded neither. An open step runs to END (now, for a live run)."""
    start = _ts(run.get("start"))
    out = []
    started = {}
    done = {}
    for r in rows:
        if r["event"] == "item_started" and r.get("item") not in started:
            started[r["item"]] = _ts(r["ts"])
        elif r["event"] == "item_done":
            done[r.get("item")] = _ts(r["ts"])
    if started:
        first = min(started.values())
        if first - start > 60:
            out.append({"id": "plan", "title": "Reading, planning and the question round", "start": start, "end": first, "status": "done"})
        blocked = (run.get("breakdown") or {}).get("blocked") or {}
        for wi, t0 in sorted(started.items(), key=lambda kv: kv[1]):
            t1 = done.get(wi)
            st = "done" if t1 else ("blocked" if wi in blocked else "open")
            if wi in (run.get("breakdown") or {}).get("dropped", {}) and not t1:
                continue                      # shown below as dropped, not as an open or blocked item
            out.append({"id": str(wi), "title": "Item %s" % wi, "start": t0, "end": t1 or end, "status": st, "open": not t1 and st == "open"})
        for wi, why in ((run.get("breakdown") or {}).get("dropped") or {}).items():       # dropped on purpose: listed with its reason, never a blocker
            t_drop = next((_ts(r["ts"]) for r in rows if r["event"] == "item_dropped" and r.get("item") == wi), end)
            out.append({"id": str(wi), "title": "Item %s dropped: %s" % (wi, why or "no reason recorded"), "start": t_drop, "end": t_drop, "status": "dropped"})
        return out
    titles = telemetry._titles(run.get("kind"))
    marks = [r for r in rows if r["event"] in ("step_closed", "step_skipped", "step_blocked", "step_planned_out") and r.get("item") is not None]
    if marks:
        t_prev = start
        seen = {}
        for r in marks:
            t = _ts(r["ts"])
            status = {"step_closed": "done", "step_skipped": "skipped", "step_blocked": "blocked", "step_planned_out": "planned out"}[r["event"]]
            n = r["item"]
            s = {"id": str(n), "title": "Item %s: %s" % (n, titles[n]) if n in titles else "Item %s" % n, "start": min(t_prev, t), "end": t, "status": status}
            if n in seen:                       # an item closed again after it reopened: one row, its latest close
                out[seen[n]] = dict(s, start=out[seen[n]]["start"])
            else:
                seen[n] = len(out)
                out.append(s)
            t_prev = max(t_prev, t)
        if end - t_prev > 60:
            last = (run.get("ended") or {}).get("current")
            out.append({"id": "after", "title": "After the last item closed" + (" (at item %s)" % last if last else ""), "start": t_prev, "end": end,
                        "status": "open", "open": True})
        return out
    phases = [r for r in rows if r["event"] == "phase_entered" and (r.get("item") or r.get("key")) == run["key"]]
    if phases:                      # a single task (a feature, a story without a breakdown): its phases are its steps
        for i, r in enumerate(phases):
            t0 = _ts(r["ts"])
            t1 = _ts(phases[i + 1]["ts"]) if i + 1 < len(phases) else end
            last = i + 1 == len(phases)
            out.append({"id": r.get("phase") or "?", "title": "Phase: %s" % (r.get("phase") or "?"), "start": t0, "end": t1,
                        "status": "open" if last else "done", "open": last})
        if out and out[0]["start"] - start > 60:
            out.insert(0, {"id": "start", "title": "Before the first phase", "start": start, "end": out[0]["start"], "status": "done"})
        return out
    return [{"id": "run", "title": "The whole run", "start": start, "end": end, "status": "open"}]


SPLIT_WORK = ("model_working", "tools", "agents")


def split_between(rows: list, a: float, b: float) -> dict:
    """Working, waiting and idle minutes between a and b from the heartbeat's split that the plugin's marks carry (cumulative seconds): the
    numbers for a run whose transcript is not on this machine. {} when no two marks bracket the window."""
    marks = [(_ts(r["ts"]), r) for r in rows if r["event"] in ("cost_mark", "usage_mark", "time_split")
             and any(k.startswith("split_") or k in SPLIT_WORK for k in r)]
    if not marks:
        return {}
    val = lambda r, k: telemetry._f(r.get("split_" + k, r.get(k)))  # noqa: E731   time_split carries the buckets bare
    before = [r for t, r in marks if t <= a + 60]
    after = [r for t, r in marks if t >= b - 60]
    if not after:
        return {}
    r0, r1 = (before[-1] if before else None), after[0]
    d = {k: val(r1, k) - (val(r0, k) if r0 else 0.0) for k in SPLIT_WORK + ("waiting_on_you", "stalled")}
    if any(v < 0 for v in d.values()):
        return {}                   # a mark from another session's heartbeat, or a reset: no honest answer
    win = max(0.0, b - a) / 60
    work = min(win, sum(d[k] for k in SPLIT_WORK) / 60)
    wait = min(max(0.0, win - work), d["waiting_on_you"] / 60)
    return {"active_min": round(work, 1), "waiting_min": round(wait, 1), "idle_min": round(max(0.0, win - work - wait), 1), "from_heartbeat": True}


# ---------------------------------------------------------------- failures


def failures(run: dict, rows: list, ts: dict, step_list: list) -> list:
    """Every failure of a run, one row each: type, step, time, source and the first words. Transcript errors are the source for tool, guard and
    API failures when the transcript is here (each denial is counted once, not again from the plugin's own event); the plugin's events are used
    otherwise."""
    def step_of(t):
        for s in step_list:
            if s["start"] - 60 <= t <= s["end"] + 60:
                return s["id"]
        return ""
    out = []
    for r in rows:
        if r["event"] == "gate_result" and r.get("pass") is False:
            t = _ts(r["ts"])
            out.append({"type": "gate_failed", "t": t, "step": step_of(t), "source": r.get("gate", "?"), "text": "exit %s" % r.get("exit", "?")})
        elif r["event"] == "evidence_rejected":
            t = _ts(r["ts"])
            out.append({"type": "evidence_refused", "t": t, "step": str(r.get("item") or step_of(t)), "source": "item %s" % r.get("item", "?"),
                        "text": telemetry._clip(r.get("why"), 160)})
    if ts.get("errors") is not None:
        for t, kind, src, txt, who in ts["errors"]:
            typ = "api_error" if kind == "api" else ("guard_denied" if src in GUARD_SOURCES else ("permission_refused" if src in PERMISSION_SOURCES else "tool_error"))
            out.append(owned({"type": typ, "t": t, "step": step_of(t), "source": src + ("" if who == "session" else " (subagent)"), "text": telemetry._clip(txt, 160)}, run["key"]))
    else:
        for r in rows:
            if r["event"] == "guard_denied":
                t = _ts(r["ts"])
                out.append(owned({"type": "guard_denied", "t": t, "step": step_of(t), "source": "Shipwright guard", "text": telemetry._clip(r.get("reason"), 160)}, run["key"]))
    return sorted(out, key=lambda f: f["t"])


KEY_IN = re.compile(r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]{1,9}-\d{1,7})(?![0-9])")
TOOK_FOR = re.compile(r"this task is ([A-Z][A-Z0-9]{1,9}-\d{1,7})")


def owned(f: dict, key: str, known=()) -> dict:
    """A failure with the ticket it was about: KEY (the run it happened in, which for a session that worked several tickets is the subagent's
    own ticket), else, for the session's own thread, the one ticket of KNOWN its text names, else "" (shared). A guard denial that took the
    call for another ticket says so, so a misrouted denial is not charged to the ticket the guard named (0.21.7)."""
    out = dict(f)
    if not key:
        named = [k for k in KEY_IN.findall(f.get("text") or "") if k in known]
        key = named[0] if len(set(named)) == 1 else ""
    out["key"] = key
    m = TOOK_FOR.search(f.get("text") or "")
    if key and m and m.group(1) != key:
        out["note"] = "the guard took this call for %s; it was %s's work" % (m.group(1), key)
    return out


def failure_groups(fails: list) -> dict:
    """Failures by type, each group with its top sources and the tickets it was about (shared: the session's own thread, no one ticket)."""
    by_type = {}
    for typ, label in FAILURE_TYPES:
        fs = [f for f in fails if f["type"] == typ]
        if fs:
            by_type[typ] = {"label": label, "count": len(fs), "top": Counter(f["source"] for f in fs).most_common(4),
                            "tickets": Counter(f.get("key") or "shared" for f in fs).most_common(6),
                            "items": [dict({k: f.get(k, "") for k in ("key", "session", "step", "source", "text", "note")}, at=_iso(f["t"])) for f in fs[-200:]]}
    return by_type


def shared_sessions(rs: list, out_runs: list, now: float) -> tuple:
    """Sessions that worked several tickets: what the session spent that no ticket's own subagents did (the chief's own thread, and agents
    no brief ties to one ticket), counted once, and the session's own failures, each given the ticket it names or marked shared. The per-ticket
    numbers cover each ticket's own subagents only, so adding these makes the total count every transcript line once (0.21.7: $1966 summed
    the whole session window under each of nine tickets)."""
    out, fails = [], []
    sess = defaultdict(list)
    for r, row in zip(rs, out_runs):
        if len(r.get("session_tickets") or []) > 1:
            sess[r["session"]].append((r, row))
    for sid, pairs in sess.items():
        known = pairs[0][0]["session_tickets"]
        start = min(_ts(r.get("start")) for r, _ in pairs)
        live = any(row["last_beat_s"] is not None for _, row in pairs)
        end = now if live else max(_ts(r.get("end")) for r, _ in pairs)
        try:
            whole = transcripts.stats(sid, start, end, price=telemetry.cost_usd, detail=True)
        except Exception:  # noqa: BLE001
            whole = {}
        if not whole:
            continue
        own = sum(row["usd"] or 0 for r, row in pairs)
        usd = None if whole.get("usd") is None else round(max(0.0, whole["usd"] - own), 2)
        out.append({"session": sid, "tickets": known, "usd": usd})
        for t, kind, src, txt, who in whole.get("errors") or []:
            if who != "session":
                continue                    # a subagent's failure is already its ticket's
            typ = "api_error" if kind == "api" else ("guard_denied" if src in GUARD_SOURCES else ("permission_refused" if src in PERMISSION_SOURCES else "tool_error"))
            fails.append(dict(owned({"type": typ, "t": t, "step": "", "source": src + " (the session's own thread)", "text": telemetry._clip(txt, 160)}, "", known),
                              session=sid))
    return out, fails


# ---------------------------------------------------------------- state and blockers


def _questions(key: str) -> list:
    """The open question round of a ticket, if any: the questions with their defaults."""
    try:
        q = json.loads((home() / "tasks" / key / "questions.json").read_text())
    except (OSError, ValueError):
        return []
    if not isinstance(q, dict) or q.get("closed"):
        return []
    return [{"n": x.get("n"), "text": telemetry._clip(x.get("text") or x.get("question"), 300), "default": telemetry._clip(x.get("default"), 200),
             "answered": bool(x.get("answer"))} for x in q.get("questions") or [] if isinstance(x, dict)]


PERSON_ASKS = ("merge", "auth", "schema", "prompts", "personal-data", "production", "deploy", "product", "clarify", "invalid")


def finished(key: str, task: dict = None) -> str:
    """Why a ticket's work is over whatever a live session says, or "": its task is done, or its checklist is closed or stopped at a person's
    step (item 14's merge). A run like that is never shown running, nor at an earlier item."""
    if (task or {}).get("status") == "done":
        return "its task is done"
    try:
        import checklist
        if checklist.exists(key):
            s = checklist.load(key)
            cur = checklist.current(s)
            if cur is None:
                return "its checklist is closed"
            if cur.get("status") == "blocked" and (cur.get("ask") or "") in PERSON_ASKS:
                return "its checklist stopped at item %s for a person (%s)" % (cur["id"], cur.get("ask"))
    except Exception:  # noqa: BLE001
        pass
    return ""


def newest_runs(rs: list) -> dict:
    """ticket -> its newest run (latest start). Only that run speaks for the ticket now: an older run's blocker is history, not a need."""
    out = {}
    for r in rs:
        cur = out.get(r["key"])
        if cur is None or (r.get("start") or "") > (cur.get("start") or ""):
            out[r["key"]] = r
    return out


def live_for(run: dict, live: dict, newest: dict, task: dict, now: float):
    """The heartbeat that speaks for this run, or None: an older run of the ticket, a ticket whose work is over, and a ticket that has done
    nothing of its own lately in a session that works several (health.for_key) are not live, whatever the session is doing."""
    top = newest.get(run["key"]) or run
    if (top.get("session"), top.get("start")) != (run.get("session"), run.get("start")) or finished(run["key"], task):
        return None
    return health.for_key(live.get(run["session"]), run["key"], now)


def state_of(run: dict, live: dict, what: str, now: float, turn_ended: bool = False) -> tuple:
    """(state, detail) of a run: from the heartbeat while its turn is open or its own work is going, else from how it ended."""
    if live and (live.get("turn") != "ended" or live.get("state") == "waiting on its work"):
        return LIVE_STATES.get(live.get("state"), live.get("state") or "running"), live.get("detail", "")
    e, b = run.get("ended") or {}, run.get("breakdown") or {}
    if what.startswith("draft PR open") or e.get("blocked_class") == "merge":
        return "PR open", what
    if e.get("blocked") or b.get("blocked"):
        return "blocked", what
    if b.get("started") and len(b.get("done") or {}) == len(b["started"]):
        return ("PR open" if "draft PR open" in what else "done"), what
    if live:                                   # its turn ended recently with nothing recorded: the run waits for the person to reply
        return "waiting on you", live.get("detail", "")
    if turn_ended:                             # the Stop hook let its turn end: it stopped for the person, it did not crash
        return "waiting on you", "its turn ended with no outcome recorded (%s): reply in the session to go on" % what
    return "abandoned", "it ended without recording how (no clean turn end): %s" % what


def _turn_ended(rows: list) -> bool:
    """True when the run's last record is a clean turn end (the Stop hook wrote the time split as it let the turn end)."""
    return bool(rows) and rows[-1]["event"] == "time_split"


def where_to_act(run: dict, live: dict, state: str, you: list) -> list:
    """How the person acts on a blocker, as things to click or copy: the PR, the session to go back to, a command to run themselves."""
    acts = []
    for line in you:
        for url in telemetry.PR_URL.findall(line):
            if not any(a.get("url") == url for a in acts):
                acts.append({"kind": "link", "label": "Open PR", "url": url})
    if state in ("blocked", "waiting on you", "stuck", "abandoned") or _questions(run["key"]):
        cwd = (live or {}).get("cwd") or ""
        cmd = "claude --resume %s" % run["session"]
        acts.append({"kind": "copy", "label": "Copy resume command", "text": ("cd %s && " % cwd if cwd else "") + cmd,
                     "hint": "reopens this session in your terminal; in the Claude app, open the session from the sidebar instead"})
    return acts


# ---------------------------------------------------------------- the model the page shows


def _summaries_file() -> Path:
    return home() / "telemetry" / "run-summaries.json"


def _load_summaries() -> dict:
    try:
        d = json.loads(_summaries_file().read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_summaries(d: dict) -> None:
    try:
        f = _summaries_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp%d" % os.getpid())
        tmp.write_text(json.dumps(d, indent=1))
        os.replace(tmp, f)
    except OSError:
        pass


KEEP = ("usd", "usd_agents", "active_min", "waiting_min", "idle_min", "window_min", "agents", "replies", "sub_replies", "api_errors", "tool_errors",
        "usd_by_model", "usd_agents_by_model")


def run_stats(run: dict, end: float, saved: dict, detail: bool = False) -> dict:
    """The run's transcript numbers; the saved summary when the transcript is gone, marked as such."""
    k = "%s|%s" % (run["key"], run["session"])
    try:          # with several tickets in the session, only this ticket's own subagents (transcripts.stats): the same dollars are never under two
        ts = transcripts.stats(run["session"], _ts(run.get("start")), end, price=telemetry.cost_usd, detail=detail, key=run["key"], known=run.get("session_tickets") or ())
    except Exception:  # noqa: BLE001
        ts = {}
    if ts:
        saved[k] = {x: ts.get(x) for x in KEEP}
        saved[k]["saved"] = _iso(time.time())
        return ts
    if k in saved:
        return dict(saved[k], from_summary=True)
    return {}


def overview(now: float = None, show_all: bool = False, rows: list = None, live_runs: list = None) -> dict:
    """Everything the page's first view needs: runs with state, time and cost; who needs the person and where they act; failures by type."""
    now = now or time.time()
    rows = telemetry._all_rows() if rows is None else rows
    rs = telemetry.runs(rows)
    if not show_all:
        rs = telemetry.real_runs(rs)
    by = _rows_by_run(rows)
    try:
        live = {r.get("session"): r for r in (health.runs(now) if live_runs is None else live_runs)}
    except Exception:  # noqa: BLE001
        live = {}
    saved = _load_summaries()
    out_runs, needs, fails = [], [], []
    newest = newest_runs(rs)
    for r in rs:
        task = telemetry.task_snapshot(r["key"])
        lv = live_for(r, live, newest, task, now)        # only the ticket's newest run, still working, with actions of its own lately
        what, you = telemetry.outcome(r, task)
        st, detail = state_of(r, lv, what, now, _turn_ended(by.get((r["key"], r["session"]), [])))
        later = newest[r["key"]] if newest[r["key"]]["session"] != r["session"] else None
        if later:       # an older run: kept as history, never a blocker or a live row (PD-139761's old blocked run outranked its finished one)
            st, detail = "superseded", "an older run; the newest (session %s, started %s) speaks for %s. This one ended: %s" % (
                later["session"][:8], later.get("start"), r["key"], detail or what)
        is_live = st in ("running", "waiting on its work", "waiting on you", "stuck") and bool(lv)
        end = now if is_live else _ts(r.get("end"))
        ts = run_stats(r, end, saved, detail=True)
        rrows = by.get((r["key"], r["session"]), [])
        if not ts:
            ts = split_between(rrows, _ts(r.get("start")), end)
        sl = steps(r, rrows, end)
        fl = failures(r, by.get((r["key"], r["session"]), []), ts, sl)
        for f in fl:
            fails.append(dict(f, key=f.get("key") or r["key"], session=r["session"]))
        qs = _questions(r["key"])
        cur = next((s for s in reversed(sl) if s.get("open")), None)
        row = {"key": r["key"], "session": r["session"], "kind": r.get("kind") or ("breakdown" if (r.get("breakdown") or {}).get("started") else ""), "v": r.get("v") or "", "state": st, "detail": detail,
               "outcome": what, "start": r.get("start"), "end": _iso(end), "wall_min": round((end - _ts(r.get("start"))) / 60, 1) if r.get("start") else None,
               "working_min": ts.get("active_min"), "waiting_min": ts.get("waiting_min"), "idle_min": ts.get("idle_min"),
               "usd": ts.get("usd") if ts.get("usd") is not None else r.get("dollars"), "usd_agents": ts.get("usd_agents"),
               "agents": ts.get("agents"), "models": sorted(set(ts.get("replies") or {}) | set(ts.get("sub_replies") or {})),
               "failures": len(fl), "transcript": bool(ts) and not ts.get("from_summary") and not ts.get("from_heartbeat"),
               "from_summary": bool(ts.get("from_summary")), "from_heartbeat": bool(ts.get("from_heartbeat")),
               "current": {"id": cur["id"], "title": cur["title"], "minutes": round((now - cur["start"]) / 60, 1)} if cur and is_live else None,
               "last_beat_s": round(now - float(lv.get("last_key_at") or lv.get("last_at") or now)) if lv else None}
        out_runs.append(row)
        if st in ("waiting on you", "blocked", "stuck", "abandoned", "PR open", "done") and (you or qs or st in ("waiting on you", "stuck")):
            reason = you[0] if you else (detail or what)
            needs.append({"key": r["key"], "session": r["session"], "state": st, "reason": reason, "more": you[1:], "questions": qs,
                          "act": where_to_act(r, lv, st, you)})
    _save_summaries(saved)
    order = {"waiting on you": 0, "stuck": 1, "blocked": 2, "abandoned": 3, "PR open": 4, "done": 5}
    needs.sort(key=lambda n: order.get(n["state"], 9))
    shared, shared_fails = shared_sessions(rs, out_runs, now)
    fails += shared_fails
    fails.sort(key=lambda f: f["t"])
    by_type = failure_groups(fails)
    known = [x["usd"] for x in out_runs if x["usd"] is not None] + [x["usd"] for x in shared if x["usd"] is not None]
    running = [x for x in out_runs if x["state"] in ("running", "waiting on its work", "waiting on you", "stuck") and x["last_beat_s"] is not None]
    return {"generated": _iso(now), "refresh_s": REFRESH_S, "price_table": "list prices, cached 2026-11-03" + (" with %s" % os.environ["SHIPWRIGHT_PRICES_FILE"] if os.environ.get("SHIPWRIGHT_PRICES_FILE") else ""),
            "totals": {"runs": len(out_runs), "running": len(running), "needs": len(needs), "usd": round(sum(known), 2) if known else None,
                       "usd_unknown": len(out_runs) - len([x for x in out_runs if x["usd"] is not None]), "failures": len(fails),
                       "usd_shared": round(sum(x["usd"] or 0 for x in shared), 2)},
            "shared": shared,
            "running": running, "needs": needs, "failures": by_type, "runs": list(reversed(out_runs))}


def _context(key: str, session: str, now: float, rows: list, live_runs: list):
    rows = telemetry._all_rows() if rows is None else rows
    run = next((r for r in telemetry.runs(rows) if r["key"] == key and r["session"] == session), None)
    if not run:
        return None
    by = _rows_by_run(rows).get((key, session), [])
    try:
        lvs = {r.get("session"): r for r in (health.runs(now) if live_runs is None else live_runs)}
        lv = live_for(run, lvs, newest_runs([x for x in telemetry.runs(rows) if x["key"] == key]), telemetry.task_snapshot(key), now)
    except Exception:  # noqa: BLE001
        lv = None
    task = telemetry.task_snapshot(key)
    what, you = telemetry.outcome(run, task)
    st, why = state_of(run, lv, what, now, _turn_ended(by))
    is_live = st in ("running", "waiting on its work", "waiting on you", "stuck") and bool(lv)
    end = now if is_live else _ts(run.get("end"))
    saved = _load_summaries()
    whole = run_stats(run, end, saved, detail=True)
    if not whole:
        whole = split_between(by, _ts(run.get("start")), end)
    sl = steps(run, by, end)
    fl = failures(run, by, whole, sl)
    return {"run": run, "by": by, "live": lv, "task": task, "what": what, "you": you, "state": st, "why": why, "is_live": is_live, "end": end,
            "whole": whole, "steps": sl, "failures": fl}


def detail(key: str, session: str, now: float = None, rows: list = None, live_runs: list = None) -> dict:
    """One run step by step: each step's working, waiting and idle time, its own cost and its subagents', the agents it ran, its failures and
    activity, and the ticket's criteria with their evidence. No transcript text (error text comes from error_text on click)."""
    now = now or time.time()
    c = _context(key, session, now, rows, live_runs)
    if not c:
        return {}
    run, whole, fl, task, st, is_live, end = c["run"], c["whole"], c["failures"], c["task"], c["state"], c["is_live"], c["end"]
    out_steps = []
    for s in c["steps"]:
        ts = {}
        if whole and not whole.get("from_summary"):
            try:
                ts = transcripts.stats(session, s["start"], s["end"], price=telemetry.cost_usd, detail=True, key=key, known=run.get("session_tickets") or ())
            except Exception:  # noqa: BLE001
                ts = {}
        if not ts:
            ts = split_between(c["by"], s["start"], s["end"])
        calls = ts.get("calls") or {}
        own = None if ts.get("usd") is None else round(ts["usd"] - (ts.get("usd_agents") or 0), 2)
        out_steps.append({"id": s["id"], "title": s["title"], "status": s["status"], "open": bool(s.get("open")) and is_live, "from_heartbeat": bool(ts.get("from_heartbeat")),
                          "start": _iso(s["start"]), "end": _iso(s["end"]), "wall_min": round((s["end"] - s["start"]) / 60, 1),
                          "working_min": ts.get("active_min"), "waiting_min": ts.get("waiting_min"), "idle_min": ts.get("idle_min"),
                          "usd_own": own, "usd_agents": ts.get("usd_agents"), "usd_by_model": ts.get("usd_by_model") or {},
                          "usd_agents_by_model": ts.get("usd_agents_by_model") or {},
                          "agents": [{"type": a["type"] or "agent", "minutes": round((a["end"] - a["start"]) / 60, 1), "usd": a.get("usd"),
                                      "replies": a["replies"]} for a in ts.get("agent_list") or []],
                          "activity": sorted(([n, k] for n, k in calls.items()), key=lambda x: -x[1]),
                          "failures": [{"type": f["type"], "at": _iso(f["t"]), "source": f["source"], "id": i} for i, f in enumerate(fl) if f["step"] == s["id"]]})
    crit = [{"n": x.get("n"), "text": x.get("text"), "result": x.get("result") or "pending",
             "evidence": telemetry._clip(x.get("evidence") or x.get("why") or x.get("reason") or "", 300), "where": x.get("where") or x.get("stack") or ""}
            for x in (task.get("criteria") or []) if isinstance(x, dict)]
    b = run.get("breakdown") or {}
    return {"key": key, "session": session, "kind": run.get("kind") or ("breakdown" if b.get("started") else ""), "v": run.get("v") or "", "state": st, "detail": c["why"], "outcome": c["what"],
            "you": c["you"], "act": where_to_act(run, c["live"], st, c["you"]), "start": run.get("start"), "end": _iso(end),
            "wall_min": round((end - _ts(run.get("start"))) / 60, 1), "working_min": whole.get("active_min"), "waiting_min": whole.get("waiting_min"),
            "idle_min": whole.get("idle_min"), "usd": whole.get("usd") if whole.get("usd") is not None else run.get("dollars"), "usd_agents": whole.get("usd_agents"),
            "usd_by_model": whole.get("usd_by_model") or {}, "usd_agents_by_model": whole.get("usd_agents_by_model") or {},
            "agents": whole.get("agents"), "replies": whole.get("replies") or {}, "sub_replies": whole.get("sub_replies") or {},
            "transcript": bool(whole) and not whole.get("from_summary"), "from_summary": bool(whole.get("from_summary")),
            "from_heartbeat": any(st.get("from_heartbeat") for st in out_steps), "steps": out_steps, "items_done": {str(k): v for k, v in (b.get("done") or {}).items()}, "criteria": crit, "pr": task.get("pr") or "",
            "failures_by_type": dict(Counter(f["type"] for f in fl)), "routine_names": list(ROUTINE)}


def error_text(key: str, session: str, idx: int, now: float = None, rows: list = None, live_runs: list = None) -> dict:
    """The first words of one failure, asked for by a click: the only transcript text the page ever shows."""
    c = _context(key, session, now or time.time(), rows, live_runs)
    if not c or not 0 <= idx < len(c["failures"]):
        return {}
    f = c["failures"][idx]
    return {"type": f["type"], "at": _iso(f["t"]), "source": f["source"], "text": f["text"]}


# ---------------------------------------------------------------- the server


class _Handler(BaseHTTPRequestHandler):
    server_version = "shipwright-dashboard"
    show_all = False
    allowed_hosts = ()

    def log_message(self, *a):  # quiet: the page polls
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, d) -> None:
        self._send(200, json.dumps(d, default=str).encode(), "application/json")

    def do_GET(self):  # noqa: N802
        if (self.headers.get("Host") or "") not in self.allowed_hosts:      # another site's page, or a DNS-rebound name: refused
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/":
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/overview":
                return self._json(overview(show_all=self.show_all))
            if u.path == "/api/run":
                return self._json(detail(q.get("key", ""), q.get("session", "")))
            if u.path == "/api/error":
                return self._json(error_text(q.get("key", ""), q.get("session", ""), int(q.get("i", "-1"))))
        except Exception as e:  # noqa: BLE001
            return self._send(500, ("error: %s" % type(e).__name__).encode(), "text/plain")
        return self._send(404, b"not found", "text/plain")

    def do_POST(self):  # noqa: N802 — the page only reads
        return self._send(405, b"read only", "text/plain")


def serve(port: int = 8790, open_browser: bool = True, show_all: bool = False) -> int:
    for p in (port, 0):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), _Handler)
            break
        except OSError:
            continue
    real = srv.server_address[1]
    _Handler.show_all = show_all
    _Handler.allowed_hosts = ("127.0.0.1:%d" % real, "localhost:%d" % real)
    url = "http://127.0.0.1:%d/" % real
    print("Shipwright dashboard: %s  (this machine only; Ctrl-C stops it)" % url, flush=True)
    if open_browser:
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def main(a: list) -> int:
    def arg(flag, default=""):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default
    if "--json" in a:
        key = next((x for x in a if not x.startswith("--") and x != arg("--port")), "")
        ov = overview(show_all="--all" in a)
        if key:
            r = next((x for x in ov["runs"] if x["key"] == key), None)
            print(json.dumps(detail(key, r["session"]) if r else {}, indent=1, default=str))
        else:
            print(json.dumps(ov, indent=1, default=str))
        return 0
    try:
        port = int(arg("--port", "8790"))
    except ValueError:
        port = 8790
    return serve(port, open_browser="--no-open" not in a, show_all="--all" in a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
