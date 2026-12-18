#!/usr/bin/env python3
"""Run telemetry: one JSON line per event, written by the CLI and the hooks, never by the agent (the guard refuses writes to it).

    shipwright telemetry [KEY] [--month YYYY-MM] [--json]   what the runs cost and where they stalled: steps closed and rejected, gate results,
                                                           guard denials, Stop blocks, subagents, fix rounds, tokens
    shipwright telemetry report [KEY] [--since YYYY-MM-DD] [--json]
                                                           per run: how it ended, time, tokens and cost per checklist item, every refusal with
                                                           its reason, subagents, and how it reasoned; with no KEY, every run plus the rates
                                                           across them (refusals per item, tokens and time per item, how runs ended)

File: $SHIPWRIGHT_HOME/telemetry/events-YYYY-MM.jsonl, local only. Fields are names, counts, ids, code paths and reasons (redacted): no ticket text,
no code, no log values, no personal data. SHIPWRIGHT_TELEMETRY=off writes nothing. A failure to write is ignored: telemetry never stops a run.
Cost: tokens weighed by Anthropic's price ratios (output 5x input, cache write 1.25x, cache read 0.1x) as input-equivalent tokens, and dollars from
the model's list price per million tokens (PRICES, Anthropic list prices of 2026-11-03; SHIPWRIGHT_PRICES_FILE, a JSON file of the same shape, for
negotiated prices; SHIPWRIGHT_PRICE_INPUT_PER_MTOK, an input price with the ratios above, for a model not in the table).
Every event carries the plugin version (v) and, once known for its session, the model, the ticket kind and its size (work items), so runs compare
across versions and kinds. Standard library only."""

from __future__ import annotations

import datetime
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import home  # noqa: E402

MAX_STR = 500
TOKEN_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
WEIGHTS = {"input_tokens": 1.0, "output_tokens": 5.0, "cache_creation_input_tokens": 1.25, "cache_read_input_tokens": 0.1}
PHASES = (("triage", range(1, 9)), ("build", range(9, 13)), ("review and PR", range(13, 16)))
SAFE = re.compile(r"[^\w .:/@#=+,()<>'\"-]")
# $ per million tokens: (input, output, cache write, cache read). Anthropic list prices (cached 2026-11-03); the longest matching prefix wins.
# Haiku 5.5 costs 5x more on prompts over 100K tokens; the totals do not say which requests were, so it is priced at the lower rate.
PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 10.0, 0.20), "claude-mythos-5-2": (8.0, 40.0, 10.0, 0.20),
    "claude-fable-5-1": (10.0, 50.0, 12.5, 1.0), "claude-mythos-5-1": (10.0, 50.0, 12.5, 1.0), "claude-fable-5": (10.0, 50.0, 12.5, 1.0),
    "claude-opus-5-5": (4.0, 20.0, 5.0, 0.20), "claude-opus-5": (5.0, 25.0, 6.25, 0.50), "claude-opus-4": (5.0, 25.0, 6.25, 0.50),
    "claude-opus-4-0": (15.0, 75.0, 18.75, 1.50), "claude-opus-4-1": (15.0, 75.0, 18.75, 1.50), "claude-opus-4-2025": (15.0, 75.0, 18.75, 1.50),
    "claude-sonnet-5-5": (2.0, 10.0, 2.5, 0.10), "claude-sonnet-5": (2.0, 10.0, 2.5, 0.20), "claude-sonnet-4": (3.0, 15.0, 3.75, 0.30),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01), "claude-haiku-4": (1.0, 5.0, 1.25, 0.10),
}
STAMPS = ("model", "ticket_kind", "ticket_size")     # not "kind": evidence events already carry kind (pr, cite)
REMEMBERED = ("transcript",)                          # kept in the session's ctx file for readers (where its transcript is), never stamped on events


def path(month: str = "") -> Path:
    return home() / "telemetry" / ("events-%s.jsonl" % (month or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")))


def _clean(v):
    if isinstance(v, bool) or v is None or isinstance(v, (int, float)):
        return v
    try:
        import redact
        v = redact.text(str(v))
    except Exception:  # noqa: BLE001
        v = str(v)
    return SAFE.sub("", " ".join(v.split()))[:MAX_STR]


def emit(event: str, **fields) -> None:
    """Append one event. Never raises. SHIPWRIGHT_TELEMETRY=off writes nothing."""
    if os.environ.get("SHIPWRIGHT_TELEMETRY", "").strip().lower() in ("off", "0", "false", "no"):
        return
    try:
        rec = {"ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "event": event,
               "session": os.environ.get("CLAUDE_CODE_SESSION_ID", "")[:40]}
        rec.update({k: _clean(v) for k, v in fields.items()})
        rec.setdefault("v", version())
        for k, v in _context(rec.get("session", "")).items():
            if k in STAMPS and v not in (None, "") and rec.get(k) in (None, ""):
                rec[k] = v
        f = path()
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
    except Exception:  # noqa: BLE001
        pass


_VERSION = []


def version() -> str:
    """The plugin's version, from its plugin.json (read once)."""
    if not _VERSION:
        try:
            _VERSION.append(json.loads((Path(__file__).resolve().parents[1] / ".claude-plugin" / "plugin.json").read_text()).get("version", ""))
        except (OSError, ValueError):
            _VERSION.append("")
    return _VERSION[0]


def _ctx_file(sid: str) -> Path:
    return home() / "telemetry" / "ctx" / ("%s.json" % "".join(c for c in sid if c.isalnum() or c in "-_")[:80])


def remembered(sid: str, field: str) -> str:
    """A field the session's ctx file remembers (REMEMBERED), or ""."""
    return str(_context(sid).get(field) or "") if field in REMEMBERED else ""


def _context(sid: str) -> dict:
    if not sid:
        return {}
    try:
        return json.loads(_ctx_file(sid).read_text())
    except (OSError, ValueError):
        return {}


def context(sid: str, **fields) -> None:
    """What every later event of the session is stamped with: the model, the ticket kind, its size; and where its transcript is (remembered, not
    stamped). Empty values are ignored. Never raises."""
    try:
        fields = {k: v for k, v in fields.items() if k in STAMPS + REMEMBERED and v not in (None, "")}
        if not sid or not fields:
            return
        cur = _context(sid)
        if all(cur.get(k) == v for k, v in fields.items()):
            return
        cur.update(fields)
        f = _ctx_file(sid)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp%d" % os.getpid())
        tmp.write_text(json.dumps(cur))
        os.replace(tmp, f)
    except Exception:  # noqa: BLE001
        pass


def usage(transcript: str) -> dict:
    """Token totals and the assistant turn count from a Claude Code transcript (JSON lines). {} when it cannot be read."""
    tot = Counter()
    models = Counter()
    try:
        with open(transcript, errors="replace") as fh:
            for line in fh:
                if '"usage"' not in line:
                    continue
                try:
                    m = (json.loads(line).get("message") or {})
                except ValueError:
                    continue
                u = m.get("usage") or {}
                if not u:
                    continue
                tot["turns"] += 1
                for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
                    tot[k] += int(u.get(k) or 0)
                if m.get("model"):
                    models[m["model"]] += 1
    except OSError:
        return {}
    out = dict(tot)
    if models:
        out["model"] = models.most_common(1)[0][0]
    return out


def load(month: str = "", key: str = "") -> list:
    try:
        rows = [json.loads(l) for l in path(month).read_text().splitlines() if l.strip()]
    except (OSError, ValueError):
        return []
    if not key:
        return rows
    sessions = {r.get("session") for r in rows if r.get("key") == key and r.get("session")}   # hooks run before a task exists: join them by session
    return [r for r in rows if r.get("key") == key or (not r.get("key") and r.get("session") in sessions)]


def summary(rows: list) -> dict:
    s = {"events": len(rows), "by_event": dict(Counter(r["event"] for r in rows))}
    rej = Counter("%s item %s" % (r.get("key"), r.get("item")) for r in rows if r["event"] == "evidence_rejected")
    s["most_rejected"] = rej.most_common(5)
    s["gate_failures"] = dict(Counter(r.get("gate") for r in rows if r["event"] == "gate_result" and not r.get("pass")))
    s["guard_denials"] = dict(Counter(r.get("reason", "")[:60] for r in rows if r["event"] == "guard_denied").most_common(5))
    s["subagents"] = dict(Counter(r.get("type") for r in rows if r["event"] == "subagent_start"))
    last = {}
    for r in rows:
        if r["event"] == "session_usage":
            last[r.get("session")] = r                       # cumulative per session: keep the latest
    tok = defaultdict(int)
    for r in last.values():
        for k in ("turns", "input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            tok[k] += int(r.get(k) or 0)
    s["usage"] = dict(tok)
    s["sessions"] = len(last)
    return s


def cost_units(u: dict) -> float:
    """Input-equivalent tokens: the usage weighed by price ratios, so items compare by cost, not by raw token count."""
    return sum(WEIGHTS[k] * float(u.get(k) or 0) for k in TOKEN_KEYS)


def dollars(units: float):
    """Dollars for input-equivalent tokens at the stated input price (SHIPWRIGHT_PRICE_INPUT_PER_MTOK); None when no price is stated."""
    try:
        return round(units * float(os.environ.get("SHIPWRIGHT_PRICE_INPUT_PER_MTOK", "")) / 1e6, 4)
    except ValueError:
        return None


def _price_table() -> dict:
    f = os.environ.get("SHIPWRIGHT_PRICES_FILE", "")
    if f:
        try:
            extra = {str(k).lower(): tuple(float(x) for x in v) for k, v in json.loads(Path(f).read_text()).items() if len(v) == 4}
            return dict(PRICES, **extra)          # the file's models over the list prices; a model it leaves out keeps its list price
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    return PRICES


def price(model: str):
    """(input, output, cache write, cache read) $ per million tokens for a model, by its longest matching prefix; None when unknown."""
    m = (model or "").lower()
    hits = [k for k in _price_table() if m.startswith(k)]
    return _price_table()[max(hits, key=len)] if hits else None


def cost_usd(u: dict, model: str = ""):
    """Dollars for a usage dict at the model's price; the stated input price when the model is not in the table; None when neither is known."""
    p = price(model or u.get("model", ""))
    if p is None:
        return dollars(cost_units(u))
    return round(sum(p[i] * float(u.get(k) or 0) for i, k in enumerate(TOKEN_KEYS)) / 1e6, 4)


def _all_rows(since: str = "") -> list:
    rows = []
    for f in sorted((home() / "telemetry").glob("events-*.jsonl")):
        try:
            rows += [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        except (OSError, ValueError):
            continue
    return [r for r in rows if not since or r.get("ts", "") >= since]


KEY_IN_TEXT = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d{1,7}\b")


def _owners(rows: list) -> list:
    """The ticket of each row, in order. A row with no key (hooks write some before a task exists, and one session may work several tickets in
    turn) belongs to the ticket its text names, else the one the session was working on then (the last keyed row before it in the log, the
    log's own order breaking ties within a second), else the session's first ticket."""
    order = sorted(range(len(rows)), key=lambda i: (rows[i].get("ts", ""), i))
    keys, first = defaultdict(set), {}
    for i in order:
        r = rows[i]
        if r.get("session") and r.get("key"):
            keys[r["session"]].add(r["key"])
            first.setdefault(r["session"], r["key"])
    out, now = [""] * len(rows), {}
    for i in order:
        r, sid = rows[i], rows[i].get("session") or "?"
        if r.get("key"):
            out[i] = now[sid] = r["key"]
            continue
        named = [k for k in KEY_IN_TEXT.findall(" ".join(str(r.get(f) or "") for f in ("reason", "why"))) if k in keys.get(sid, ())]
        out[i] = named[0] if named else now.get(sid) or first.get(sid, "")
    return out


def _deltas(rows: list) -> None:
    """Each usage or cost mark's tokens since the mark before it of the same kind in the same session and agent, as r["_delta"]. A mark holds the
    session's cumulative tokens, so the difference must be taken along the session, not along one ticket's rows: with several tickets in one
    session, the first mark of each ticket held every token the session had spent on the others, and the same dollars were counted under each
    (2026-11-30, nine tickets in one session)."""
    prev = {}
    for i in sorted(range(len(rows)), key=lambda i: (rows[i].get("ts", ""), i)):
        r = rows[i]
        if r.get("event") not in ("usage_mark", "cost_mark"):
            continue
        k = (r["event"], r.get("session") or "?", r.get("agent") or "")
        cur = {t: int(r.get(t) or 0) for t in TOKEN_KEYS}
        p = prev.get(k, {})
        r["_delta"] = {t: max(0, cur[t] - p.get(t, 0)) for t in TOKEN_KEYS}
        prev[k] = cur


def runs(rows: list) -> list:
    """One record per run (a session working a ticket): how it ended, per-item time, tokens, cost, refusals and subagents, and how it reasoned."""
    _deltas(rows)
    by = defaultdict(list)
    for r, owner in zip(rows, _owners(rows)):
        by[(owner, r.get("session") or "?")].append(r)
    tickets_in = defaultdict(set)
    for key, sid in by:
        if key:
            tickets_in[sid].add(key)
    out = []
    for (key, sid), rs in by.items():
        if not key:
            continue
        rs.sort(key=lambda r: r.get("ts", ""))
        items = defaultdict(lambda: {"status": "", "seconds": 0, "units": 0.0, "tokens": 0, "rejected": [], "subagents": []})
        prev = {}
        for r in rs:
            ev, n = r["event"], r.get("item")
            if ev in ("step_closed", "step_skipped", "step_blocked", "step_planned_out") and n:
                it = items[n]
                it["status"] = {"step_closed": "done", "step_planned_out": "planned out"}.get(ev, ev[5:])
                it["seconds"] += int(r.get("seconds") or 0)
                if ev == "step_blocked":
                    it["reason"] = r.get("reason", "")
            elif ev == "evidence_rejected" and n:
                items[n]["rejected"].append(r.get("why", ""))
            elif ev == "usage_mark" and n:
                cur = {k: int(r.get(k) or 0) for k in TOKEN_KEYS}
                delta = r.get("_delta") or {k: max(0, cur[k] - prev.get(k, 0)) for k in TOKEN_KEYS}
                prev = cur
                items[n]["units"] += cost_units(delta)
                items[n]["tokens"] += sum(delta.values())
            elif ev == "subagent_end":
                items[n or 0]["subagents"].append({"type": r.get("type"), "seconds": r.get("seconds"), "tokens": r.get("total_tokens"),
                                                   "error": r.get("error")})
        bd = {"started": [], "done": {}, "blocked": {}, "dropped": {}, "verified": False, "round": {}}
        for r in rs:                                        # a breakdown's journey: the question round, then item by item to the whole-ticket check
            ev, wi = r["event"], r.get("item")
            if ev == "item_started" and wi not in bd["started"]:
                bd["started"].append(wi)
            elif ev == "item_done":
                bd["done"][wi] = {k: r.get(k) for k in ("passed", "unverified", "criteria", "stack", "minutes", "verified")}
            elif ev == "item_blocked":
                bd["blocked"][wi] = r.get("cls", "")
            elif ev == "item_dropped":
                bd["dropped"][wi] = r.get("reason", "")      # dropped on purpose by the person: neither blocked nor unfinished
            elif ev == "ticket_verified":
                bd["verified"] = True
            elif ev == "ticket_checked":
                bd["checked_unverified"] = True
            elif ev == "batch_opened":
                bd["round"].setdefault("questions", r.get("questions"))
            elif ev == "batch_closed":
                bd["round"].update({k: r.get(k) for k in ("questions", "answered", "defaults")}, closed=True)
        weak = _weak_parts(rs)
        state = next((r for r in reversed(rs) if r["event"] == "run_state"), {})
        usage = next((r for r in reversed(rs) if r["event"] == "session_usage"), {})
        started = next((r for r in rs if r["event"] == "checklist_started"), {})     # older runs: the checklist's kind and the plugin version
        stamp = {k: next((r.get(k) for r in reversed(rs) if r.get(k) not in (None, "") and r["event"] != "subagent_end"), "") for k in ("v",) + STAMPS}
        split = next(({k: int(r.get(k) or 0) for k in SPLIT} for r in reversed(rs) if r["event"] == "time_split"), {})
        reasoning = next((r for r in reversed(rs) if r["event"] == "phase1"), {})
        checks = [{"verdict": r.get("verdict"), "places": r.get("places"), "uncovered": r.get("uncovered")} for r in rs if r["event"] == "source_check"]
        total_units = cost_units(usage)
        phases = {name: {"seconds": sum(items[i]["seconds"] for i in rng if i in items), "units": round(sum(items[i]["units"] for i in rng if i in items))}
                  for name, rng in PHASES}
        work = work_costs(rs, usage.get("model") or stamp["model"])
        own = [r for r in rs if r.get("key") == key] or rs            # the run's own span: rows the hooks wrote for the session around it do not stretch it
        out.append({"key": key, "session": sid, "session_tickets": sorted(tickets_in[sid]), "start": own[0].get("ts"), "end": own[-1].get("ts"), "minutes": _minutes(own[0].get("ts"), own[-1].get("ts")),
                    "breakdown": bd if (bd["started"] or bd["round"] or bd["blocked"] or bd["dropped"]) else None,
                    "ended": {k: state.get(k) for k in ("furthest", "current", "blocked", "blocked_class", "pr", "closed", "items") if k in state},
                    "model": usage.get("model") or state.get("model", "") or stamp["model"], "turns": usage.get("turns"),
                    "v": stamp["v"] or started.get("version", ""), "kind": stamp["ticket_kind"] or started.get("kind", ""), "size": stamp["ticket_size"],
                    "units": round(total_units), "dollars": cost_usd(usage, usage.get("model") or stamp["model"]) if usage and len(tickets_in[sid]) == 1 else None,   # a session total is one ticket's only when it worked one
                    "work": work, "time_split": split,
                    "items": {n: dict(v, units=round(v["units"])) for n, v in sorted(items.items())},
                    "phases": phases,
                    "reasoning": {k: v for k, v in reasoning.items() if k not in ("ts", "event", "session", "key")},
                    "source_checks": checks,
                    "guard_denied": [r.get("reason", "") for r in rs if r["event"] == "guard_denied"],
                    "stop_blocked": sum(1 for r in rs if r["event"] == "stop_blocked"),
                    "weak": weak})
    return sorted(out, key=lambda x: x["start"] or "")


SPLIT = ("model_working", "tools", "agents", "waiting_on_you", "stalled")


def work_costs(rs: list, model: str = "") -> dict:
    """Tokens and dollars per piece of work (a task, or a breakdown's item, as "KEY W3") and per phase within it. A cost mark is the session's
    cumulative tokens when a phase or an item ended: the difference since the mark before goes to the work and phase the mark names. A subagent's
    tokens go to the work that started it, at its own model's price (0.20.9: the report had no cost per item for an epic)."""
    out = defaultdict(lambda: {"units": 0.0, "usd": 0.0, "tokens": 0, "phases": defaultdict(float), "agent_units": 0.0, "agents": 0, "unpriced": False})
    prev = {}
    for r in rs:
        if r["event"] == "cost_mark":
            cur = {k: int(r.get(k) or 0) for k in TOKEN_KEYS}
            delta = r.get("_delta") or {k: max(0, cur[k] - prev.get(k, 0)) for k in TOKEN_KEYS}
            prev = cur
            w = out[r.get("work") or "?"]
            u = cost_units(delta)
            w["units"] += u
            w["tokens"] += sum(delta.values())
            w["phases"][r.get("phase") or "?"] += u
            usd = cost_usd(delta, r.get("model") or model)
            w["usd"] += usd or 0.0
            w["unpriced"] = w["unpriced"] or (usd is None and u > 0)
        elif r["event"] == "subagent_end" and r.get("work"):
            w = out[r["work"]]
            u = cost_units(r) if any(r.get(k) for k in TOKEN_KEYS) else float(r.get("total_tokens") or 0)
            w["agent_units"] += u
            w["units"] += u
            w["agents"] += 1
            usd = cost_usd(r, r.get("model") or model) if any(r.get(k) for k in TOKEN_KEYS) else None
            w["usd"] += usd or 0.0
            w["unpriced"] = w["unpriced"] or (usd is None and u > 0)
    return {k: {"units": round(v["units"]), "usd": None if v["unpriced"] and not v["usd"] else round(v["usd"], 2), "tokens": v["tokens"],
                "agent_units": round(v["agent_units"]), "agents": v["agents"], "phases": {p: round(x) for p, x in v["phases"].items()}}
            for k, v in out.items()}


def _split_line(split: dict) -> str:
    tot = sum(split.values())
    if not tot:
        return ""
    names = {"model_working": "model working", "tools": "tools and gates", "agents": "background agents", "waiting_on_you": "waiting on you",
             "stalled": "stalled"}
    return "time went to (%.0f min): " % (tot / 60) + ", ".join("%s %.0f min (%d%%)" % (names[k], split[k] / 60, round(100 * split[k] / tot))
                                                               for k in SPLIT if split.get(k))


def _ts(r) -> float:
    try:
        return datetime.datetime.strptime(r.get("ts", ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp()
    except ValueError:
        return 0.0


def _stop_why(reason: str) -> str:
    m = re.search(r"\(phase: ([^)]+)\)", reason or "")
    if m:
        first = re.search(r"\):\s*-\s*([^\n(]{0,70})", reason)
        return "%s: %s" % (m.group(1), first.group(1).strip() if first else "")
    return (reason or "?").split(":")[0][:70] if re.match(r"^[A-Z]+-\d+:", reason or "") is None else re.sub(r"^[A-Z]+-\d+: ", "", reason)[:70]


def _f(v) -> float:
    """A recorded number, or 0 for a missing or malformed one: one bad line never takes a report down."""
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _weak_parts(rs: list) -> dict:
    """Where a run spent its time and where it fought the plugin: minutes per phase, gate seconds and failures, Stop-hook holds by reason, guard
    denials, background agents' time, the items' minutes and the share of criteria checked on the stack (0.20.8: the report never showed any of it)."""
    phase = defaultdict(float)
    last = {}
    for r in rs:
        if r["event"] == "phase_entered":
            k = r.get("item") or r.get("key")
            if k in last:
                phase[last[k][0]] += max(0.0, _ts(r) - last[k][1]) / 60
            last[k] = (r.get("phase") or "?", _ts(r))
    end = _ts(rs[-1]) if rs else 0
    for k, (ph, t0) in last.items():
        phase[ph] += max(0.0, end - t0) / 60
    gates = defaultdict(lambda: {"runs": 0, "fails": 0, "seconds": 0.0})
    for r in rs:
        if r["event"] == "gate_result":
            g = gates[r.get("gate") or "?"]
            g["runs"] += 1
            g["fails"] += 0 if r.get("pass") else 1
            g["seconds"] += float(r.get("seconds") or 0)
    agents = defaultdict(lambda: {"n": 0, "seconds": 0.0, "tokens": 0})
    for r in rs:
        if r["event"] == "subagent_end" and (r.get("seconds") or r.get("total_tokens")):
            a = agents[r.get("type") or "?"]
            a["n"] += 1
            a["seconds"] += float(r.get("seconds") or 0)
            a["tokens"] += int(r.get("total_tokens") or 0)
    last_done = {r.get("item"): r for r in rs if r["event"] == "item_done"}      # an item done again replaces its earlier result
    items = {k: _f(r.get("minutes")) for k, r in last_done.items()}
    crit = list(last_done.values())
    return {"phase_minutes": {k: round(v, 1) for k, v in phase.items()},
            "gates": {k: dict(v, seconds=round(v["seconds"])) for k, v in gates.items()},
            "stops": dict(Counter(_stop_why(r.get("reason", "")) for r in rs if r["event"] == "stop_blocked")),
            "denials": dict(Counter((r.get("reason") or "?")[:90] for r in rs if r["event"] == "guard_denied")),
            "agents": {k: dict(v, seconds=round(v["seconds"])) for k, v in agents.items()},
            "item_minutes": items,
            "criteria": {"passed": sum(int(_f(r.get("passed"))) for r in crit), "total": sum(int(_f(r.get("criteria"))) for r in crit)}}


def weakest(runs_: list, top: int = 3) -> list:
    """The weakest steps of one run or of many, as lines: what took longest, what held or refused most, what failed most."""
    ph, gates, stops, den, agents, items = Counter(), defaultdict(lambda: [0, 0, 0.0]), Counter(), Counter(), Counter(), Counter()
    passed = total = 0
    cost, split = Counter(), Counter()
    for r in runs_:
        for k, w in (r.get("work") or {}).items():
            cost["%s" % k if k.startswith(r["key"]) else "%s %s" % (r["key"], k)] += w.get("usd") or 0.0
        split.update(r.get("time_split") or {})
        w = r.get("weak") or {}
        ph.update({k: v for k, v in (w.get("phase_minutes") or {}).items()})
        for k, g in (w.get("gates") or {}).items():
            x = gates[k]
            x[0], x[1], x[2] = x[0] + g["runs"], x[1] + g["fails"], x[2] + g["seconds"]
        stops.update(w.get("stops") or {})
        den.update(w.get("denials") or {})
        agents.update({k: a["seconds"] for k, a in (w.get("agents") or {}).items()})
        items.update({"%s %s" % (r["key"], k): v for k, v in (w.get("item_minutes") or {}).items()})
        passed += (w.get("criteria") or {}).get("passed", 0)
        total += (w.get("criteria") or {}).get("total", 0)
    out = ["weakest steps:"]
    if ph:
        out.append("  slowest phases: " + ", ".join("%s %.0f min" % kv for kv in ph.most_common(top)))
    if items:
        out.append("  slowest items: " + ", ".join("%s %.0f min" % kv for kv in items.most_common(top)))
    slow = sorted(gates.items(), key=lambda kv: -kv[1][2])[:top]
    if slow and slow[0][1][2]:
        out.append("  slowest gates: " + ", ".join("%s %.1f min over %d runs" % (k, v[2] / 60, v[0]) for k, v in slow))
    bad = [kv for kv in sorted(gates.items(), key=lambda kv: -kv[1][1]) if kv[1][1]][:top]
    if bad:
        out.append("  failing gates: " + ", ".join("%s %d of %d" % (k, v[1], v[0]) for k, v in bad))
    if stops:
        out.append("  Stop-hook holds (%d): " % sum(stops.values()) + "; ".join("%s (%d)" % kv for kv in stops.most_common(top)))
    if den:
        out.append("  guard denials (%d): " % sum(den.values()) + "; ".join("%s (%d)" % kv for kv in den.most_common(top)))
    if agents:
        out.append("  background agents: " + ", ".join("%s %.0f min" % (k, v / 60) for k, v in agents.most_common(top)))
    if any(cost.values()):
        out.append("  costliest work: " + ", ".join("%s $%.2f" % kv for kv in cost.most_common(top) if kv[1]))
    if sum(split.values()):
        out.append("  " + _split_line(dict(split)))
    if total:
        out.append("  criteria checked on the stack: %d of %d (%d%%)" % (passed, total, round(100 * passed / total)))
    return out if len(out) > 1 else []


# ------------------------------------------------------------ findings: what a run achieved, where the plugin cost it, what waits on the person
PR_URL = re.compile(r"https://\S+?/pull/\d+")


def _money(v: float) -> str:
    return "$%.2f" % v if v < 10 else "$%.0f" % v


def _clip(s, n: int = 170) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n - 1] + "…"


def _titles(kind: str) -> dict:
    try:
        import checklist
        return {it["id"]: it["title"] for it in checklist.template(kind if kind in ("bug", "confirm") else "bug")["items"]}
    except Exception:  # noqa: BLE001
        return {}


def _item(n, titles: dict) -> str:
    return "item %s (%s)" % (n, titles[n]) if n in titles else "item %s" % n


def outcome(r: dict, task: dict = None) -> tuple:
    """(what the run achieved, in one sentence; what waits on the person, as lines). A draft PR waiting to be merged is a finish, not a block."""
    e, b, titles = r.get("ended") or {}, r.get("breakdown"), _titles(r.get("kind"))
    blk = e.get("blocked")
    reason = ((r.get("items") or {}).get(blk) or {}).get("reason", "") if blk else ""
    m = PR_URL.search(reason)
    pr = e.get("pr") or (m.group(0) if m else "") or (task or {}).get("pr", "")
    you, what = [], ""
    if b and b.get("started"):
        pass                                     # a breakdown's story is its items; its PRs come after
    elif e.get("blocked_class") == "merge" or (pr and not blk):
        what = "draft PR open: %s" % pr if pr else "draft PR open"
        you.append("review and merge the PR%s" % (" " + pr if pr else ""))
    elif blk:
        what = "stopped at %s: it needs you (%s)" % (_item(blk, titles), e.get("blocked_class") or "?")
        you.append(_clip(re.sub(r"^needs a person \([^)]*\):\s*", "", reason), 300) or "decide what %s needs" % _item(blk, titles))
    if b and b.get("started"):
        n, done = len(b["started"]), b.get("done") or {}
        checked = sum(1 for d in done.values() if _f((d or {}).get("passed")) > 0)
        what = "%d of %d items built, %d checked on a running app" % (len(done), n, checked)
        if b.get("verified") and checked:
            what += "; the whole ticket checked on the stack"
        if b.get("blocked"):
            what += "; blocked: %s" % ", ".join("%s (%s)" % kv for kv in b["blocked"].items())
            you.append("unblock %s" % ", ".join(b["blocked"]))
        if len(done) > checked:
            you.append("%d built item(s) were never checked on a running app: their criteria are unverified" % (len(done) - checked))
        n -= len([i for i in (b.get("dropped") or {}) if i in b["started"] and i not in done])      # an item dropped after it started is not unfinished work
        if b.get("dropped"):
            what += "; dropped on purpose: %s" % ", ".join(b["dropped"])
        if len(done) < n:
            you.append("%d item(s) not finished" % (n - len(done)))
        if pr:
            what += "; draft PR open: %s" % pr
            you.insert(0, "review and merge the PR %s" % pr)
    elif what:
        pass
    elif e.get("current"):
        what = "stopped at %s" % _item(e["current"], titles)
    else:
        what = "no outcome recorded"
    you += [_clip(x, 200) for x in (task or {}).get("needs") or []]
    return what, you


def findings(r: dict, task: dict = None, live: dict = None) -> list:
    """A run in plain sentences: what it achieved, where the time went, what got in the way, what waits on the person. Lines that would be
    empty are left out."""
    what, you = outcome(r, task)
    titles, w = _titles(r.get("kind")), r.get("weak") or {}
    try:       # time, models, tokens, cost, errors and activity from the session's transcripts: they hold all of it, older runs too
        import transcripts
        ts = transcripts.stats(r["session"], _ts({"ts": r.get("start")}), _ts({"ts": r.get("end")}), price=cost_usd, key=r["key"], known=r.get("session_tickets") or ())
    except Exception:  # noqa: BLE001
        ts = {}
    cost = ts.get("usd") if ts.get("usd") is not None else r.get("dollars")
    head = "%s (%s%s min%s): %s" % (r["key"], (r.get("kind") + ", ") if r.get("kind") else "", "%.0f" % r["minutes"] if r.get("minutes") is not None else "?",
                                    ", about %s" % _money(cost) if cost else "", what)
    if live:
        head += " [running now: %s]" % live.get("state")
    out = [head] + ["  " + x for x in transcripts.lines(ts)] if ts else [head]
    if not ts:
        out.append("  (no transcript of this session on this machine: time, tokens, cost and errors unknown)")
    items = w.get("item_minutes") or {}
    secs = {n: it["seconds"] for n, it in (r.get("items") or {}).items() if n and it.get("seconds")}
    if len(items) > 1:
        top = max(items, key=items.get)
        out.append("  longest: item %s, %.0f minutes" % (top, items[top]))
    elif len(secs) > 1 and max(secs.values()) >= 5 * 60:
        top = max(secs, key=secs.get)
        out.append("  longest: %s, %.0f minutes" % (_item(top, titles), secs[top] / 60))
    gw = []
    stops = w.get("stops") or {}
    for why, n in sorted(stops.items(), key=lambda kv: -kv[1])[:2]:
        if n >= 3:            # one hold is the Stop hook keeping the run going; the same hold again and again is a step it could not do
            gw.append("held %d times at %s" % (n, why))
    bad = sorted(((k, g) for k, g in (w.get("gates") or {}).items() if g.get("fails")), key=lambda kv: -kv[1]["fails"])
    if bad:
        gw.append("gate%s %s" % ("s" if len(bad) > 1 else "", ", ".join("%s failed %d of %d" % (k, g["fails"], g["runs"]) for k, g in bad[:3])))
    refused = [(n, x) for n, it in (r.get("items") or {}).items() for x in it.get("rejected") or []]
    if refused:
        n, x = refused[-1]
        gw.append("evidence refused %d time(s), last at %s: %s" % (len(refused), _item(n, titles), _clip(x, 140)))
    den = w.get("denials") or {}
    if den:
        why, n = max(den.items(), key=lambda kv: kv[1])
        gw.append("guard denied %d command(s), most: %s" % (sum(den.values()), _clip(why, 100)))
    out += ["  got in the way: " + x for x in gw]
    out += ["  waiting on you: " + x for x in you]
    return out


def plugin_costs(runs_: list, top: int = 3) -> list:
    """Across runs, the plugin steps that cost the most, worst first: what to fix next."""
    holds, refused, gates, slow, den = Counter(), Counter(), defaultdict(lambda: [0, 0]), defaultdict(list), Counter()
    why_refused = {}
    for r in runs_:
        w, titles = r.get("weak") or {}, _titles(r.get("kind"))
        holds.update(w.get("stops") or {})
        den.update(w.get("denials") or {})
        for k, g in (w.get("gates") or {}).items():
            gates[k][0] += g.get("fails", 0)
            gates[k][1] += g.get("runs", 0)
        for n, it in (r.get("items") or {}).items():
            if not n:
                continue
            for x in it.get("rejected") or []:
                refused[_item(n, titles)] += 1
                why_refused[_item(n, titles)] = x
            if it.get("seconds"):
                slow[_item(n, titles)].append(it["seconds"] / 60)
        for wi, mins in (w.get("item_minutes") or {}).items():
            slow["%s %s" % (r["key"], wi)].append(mins)
    out = []
    if holds:
        out.append("  Stop-hook holds: " + "; ".join("%s (%d)" % kv for kv in holds.most_common(top)))
    if refused:
        out.append("  refused evidence: " + "; ".join("%s %d time(s), e.g. %s" % (k, n, _clip(why_refused[k], 90)) for k, n in refused.most_common(top)))
    bad = sorted(((k, v) for k, v in gates.items() if v[0]), key=lambda kv: -kv[1][0])[:top]
    if bad:
        out.append("  failing gates: " + ", ".join("%s %d of %d runs" % (k, v[0], v[1]) for k, v in bad))
    if slow:
        worst = sorted(slow.items(), key=lambda kv: -sum(kv[1]))[:top]
        out.append("  slowest steps: " + ", ".join("%s %.0f min over %d run(s)" % (k, sum(v), len(v)) for k, v in worst))
    if den:
        out.append("  guard denials: " + "; ".join("%s (%d)" % (_clip(k, 80), n) for k, n in den.most_common(top)))
    return (["Where the plugin cost the most across %d run(s), worst first:" % len(runs_)] + out) if out else []


def task_snapshot(key: str) -> dict:
    try:
        return json.loads((home() / "tasks" / key / "state.json").read_text())
    except (OSError, ValueError):
        return {}


def findings_text(rs: list, live: dict = None) -> str:
    """The findings of runs, newest first, with the plugin's costliest steps across them first when there are several."""
    if live is None:
        try:
            import health
            live = {r.get("session"): r for r in health.runs() if r.get("turn") != "ended"}     # running now: its turn is open
        except Exception:  # noqa: BLE001
            live = {}
    parts = []
    if len(rs) > 1:
        parts.append("\n".join(plugin_costs(rs)))
    for r in reversed(rs):
        lv = live.get(r["session"])
        try:            # a session that works several tickets is "running now" only for the tickets with actions of their own lately
            import health
            lv = health.for_key(lv, r["key"])
        except Exception:  # noqa: BLE001
            pass
        parts.append("\n".join(findings(r, task_snapshot(r["key"]), lv)))
    return "\n\n".join(p for p in parts if p) + "\n"


def real_runs(rs: list) -> list:
    """Runs on real tickets: a project key the playbooks name (PD, AIDATASCI ...). Placeholder keys from tests and pasted reports (a short-description id, X-1) are
    left out; `--all` keeps them."""
    try:
        import prompt_hint
        known = prompt_hint.project_prefixes()
    except Exception:  # noqa: BLE001
        known = set()
    return [r for r in rs if not known or r["key"].split("-")[0] in known]


def _minutes(a, b):
    try:
        f = "%Y-%m-%dT%H:%M:%SZ"
        return round((datetime.datetime.strptime(b, f) - datetime.datetime.strptime(a, f)).total_seconds() / 60, 1)
    except (TypeError, ValueError):
        return None


def rates(rs: list) -> dict:
    """Across runs: how often each item was refused and why, its mean tokens and time, and how the runs ended."""
    per = defaultdict(lambda: {"runs": 0, "refused_runs": 0, "reasons": Counter(), "units": 0.0, "seconds": 0})
    ends = Counter()
    for r in rs:
        e = r["ended"]
        ends["pr" if e.get("pr") else ("blocked: %s" % (e.get("blocked_class") or "?") if e.get("blocked") else "stopped at item %s" % e.get("current", "?"))] += 1
        for n, it in r["items"].items():
            p = per[int(n)]
            p["runs"] += 1
            p["refused_runs"] += 1 if it["rejected"] else 0
            p["reasons"].update(x[:120] for x in it["rejected"])
            p["units"] += it["units"]
            p["seconds"] += it["seconds"]
    return {"runs": len(rs), "ended": dict(ends),
            "items": {n: {"refused_rate": round(p["refused_runs"] / p["runs"], 2), "top_reasons": p["reasons"].most_common(3),
                          "mean_units": round(p["units"] / p["runs"]), "mean_seconds": round(p["seconds"] / p["runs"])}
                      for n, p in sorted(per.items())}}


def _fmt_run(r: dict) -> list:
    e = r["ended"]
    how = ("PR " + e["pr"]) if e.get("pr") else ("blocked at item %s (%s)" % (e["blocked"], e.get("blocked_class") or "?") if e.get("blocked")
                                                  else "stopped at item %s" % (e.get("current") or "?"))
    lines = ["%s (session %s, %s): %s; furthest item %s; %s input-equivalent tokens%s; model %s" % (
        r["key"], r["session"][:8], r["start"], how, e.get("furthest", "?"), r["units"],
        " (~$%s)" % r["dollars"] if r["dollars"] is not None else "", r["model"] or "?")]
    if r.get("v") or r.get("kind"):
        lines.append("  plugin %s; %s%s" % (r.get("v") or "?", r.get("kind") or "kind ?", ", %s work item(s)" % r["size"] if r.get("size") else ""))
    if r.get("work"):
        lines.append("  cost per piece of work:")
        for k, w in sorted(r["work"].items()):
            lines.append("    %-16s %s, %s tokens(eq)%s; by phase: %s" % (
                k, "$%.2f" % w["usd"] if w.get("usd") is not None else "$?", w["units"],
                " (%d agent(s): %s)" % (w["agents"], w["agent_units"]) if w.get("agents") else "",
                ", ".join("%s %s" % kv for kv in sorted(w["phases"].items(), key=lambda kv: -kv[1])) or "-"))
    b = r.get("breakdown")
    if b:
        rd = b["round"]
        lines.append("  breakdown: %d item(s) started, %d done, %d blocked; whole ticket %s; question round: %s; %s min" % (
            len(b["started"]), len(b["done"]), len(b["blocked"]),
            "verified on the stack" if b["verified"] and (r.get("weak") or {}).get("criteria", {}).get("passed") else "not verified",
            ("%s questions, %s answered, %s defaults" % (rd.get("questions"), rd.get("answered"), rd.get("defaults"))) if rd.get("closed")
            else ("open (%s questions)" % rd.get("questions") if rd else "none"), r.get("minutes")))
        for wi, why in (b.get("dropped") or {}).items():
            lines.append("  dropped: %s (%s)" % (wi, why or "no reason recorded"))
        for wi in b["started"]:
            d = b["done"].get(wi)
            lines.append("    %-5s %s" % (wi, ("%s: %s of %s criteria passed on stack %s, %s unverified, %s min" % (
                "built, not verified" if d.get("verified") is False else "done", d.get("passed"), d.get("criteria"), d.get("stack") or "?", d.get("unverified"), d.get("minutes"))) if d
                else ("dropped on purpose" if wi in (b.get("dropped") or {}) else "blocked (%s)" % b["blocked"][wi] if wi in b["blocked"] else "in progress")))
    lines.append("  item  status        min   tokens(eq)  refusals")
    for n, it in r["items"].items():
        lines.append("  %4s  %-12s %5.1f  %10s  %d%s" % (n, it["status"] or "open", it["seconds"] / 60, it["units"], len(it["rejected"]),
                                                       "" if not it["subagents"] else "  subagents: " + ", ".join(
                                                           "%s %ss %s tok" % (x["type"], x["seconds"], x["tokens"]) for x in it["subagents"])))
        for why in it["rejected"]:
            lines.append("          refused: %s" % why)
        if it.get("reason"):
            lines.append("          blocked: %s" % it["reason"])
    rs = r["reasoning"]
    if rs:
        lines.append("  reasoning: %s; source %s; fix %s%s; doubts %s (cleared %s, confirmed %s, questions %s, change the fix %s)%s" % (
            rs.get("valid") or "?", rs.get("source_files") or "-", rs.get("fix_files") or "-",
            "; left for a %s decision" % rs["source_left"] if rs.get("source_left") else "", rs.get("doubts", 0), rs.get("doubts_cleared", 0),
            rs.get("doubts_confirmed", 0), rs.get("doubts_questions", 0), rs.get("doubts_change_fix", 0),
            "; CLI doubts: %s" % rs["doubts_auto"] if rs.get("doubts_auto") else ""))
    for c in r["source_checks"]:
        lines.append("  source recheck: %s (%s places, %s not covered)" % (c["verdict"], c["places"], c["uncovered"]))
    for g in r["guard_denied"]:
        lines.append("  guard denied: %s" % g)
    return lines


def report(a: list) -> int:
    def arg(flag, default=""):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default
    key = next((x for x in a if not x.startswith("--") and x != arg("--since")), "")
    rs = [r for r in runs(_all_rows(arg("--since"))) if not key or r["key"] == key]
    if not key and "--all" not in a:
        rs = real_runs(rs)
    if "--json" in a:
        print(json.dumps({"runs": [dict(r, findings=findings(r, task_snapshot(r["key"]))) for r in rs], "rates": rates(rs)}, indent=1, default=str))
        return 0
    if not rs:
        print("no runs%s in %s" % (" for " + key if key else "", home() / "telemetry"))
        return 0
    print(findings_text(rs))                  # first what each run achieved, where the plugin cost it, and what waits on the person
    if not key and "--detail" not in a:
        print("(`shipwright telemetry report KEY` or `--detail` gives each run's step-by-step detail; `--all` adds test and placeholder runs; `shipwright dashboard` shows it all on one local page)")
        return 0
    print("details:\n")
    if len(rs) > 1:
        print("\n".join(["across %d runs, " % len(rs) + x if i == 0 else x for i, x in enumerate(weakest(rs))]) + "\n")
    for r in rs:
        print("\n".join(weakest([r]) + _fmt_run(r)) + "\n")
    if len(rs) > 1:
        rt = rates(rs)
        print("across %d runs: %s" % (rt["runs"], ", ".join("%s %d" % kv for kv in rt["ended"].items())))
        for n, it in rt["items"].items():
            print("  item %s: refused in %d%% of runs, mean %s tokens(eq), %.1f min%s" % (
                n, it["refused_rate"] * 100, it["mean_units"], it["mean_seconds"] / 60,
                "; top: " + " | ".join("%s (%d)" % kv for kv in it["top_reasons"]) if it["top_reasons"] else ""))
    return 0


def main(a: list) -> int:
    if a and a[0] == "report":
        return report(a[1:])

    def arg(flag, default=""):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default
    key = next((x for x in a if not x.startswith("--") and x != arg("--month")), "")
    s = summary(load(arg("--month"), key))
    if "--json" in a:
        print(json.dumps(s, indent=1))
        return 0
    if not s["events"]:
        print("no telemetry%s in %s" % (" for " + key if key else "", path(arg("--month"))))
        return 0
    print("%s%d events, %d session(s)" % (key + ": " if key else "", s["events"], s["sessions"]))
    for k, v in sorted(s["by_event"].items()):
        print("  %-20s %d" % (k, v))
    if s["usage"]:
        print("  tokens: in %(input_tokens)s, out %(output_tokens)s, cache write %(cache_creation_input_tokens)s, cache read %(cache_read_input_tokens)s, turns %(turns)s" % defaultdict(int, s["usage"]))
    for title, k in (("most rejected evidence", "most_rejected"), ("gate failures", "gate_failures"), ("guard denials", "guard_denials"), ("subagents", "subagents")):
        if s[k]:
            print("  %s: %s" % (title, s[k]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
