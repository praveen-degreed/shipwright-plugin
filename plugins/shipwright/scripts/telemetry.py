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
Cost: tokens weighed by Anthropic's price ratios (output 5x input, cache write 1.25x, cache read 0.1x) as input-equivalent tokens; dollars when
SHIPWRIGHT_PRICE_INPUT_PER_MTOK gives the model's input price per million tokens. Standard library only."""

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
        f = path()
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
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
    try:
        return round(units * float(os.environ.get("SHIPWRIGHT_PRICE_INPUT_PER_MTOK", "")) / 1e6, 4)
    except ValueError:
        return None


def _all_rows(since: str = "") -> list:
    rows = []
    for f in sorted((home() / "telemetry").glob("events-*.jsonl")):
        try:
            rows += [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        except (OSError, ValueError):
            continue
    return [r for r in rows if not since or r.get("ts", "") >= since]


def runs(rows: list) -> list:
    """One record per run (a session working a ticket): how it ended, per-item time, tokens, cost, refusals and subagents, and how it reasoned."""
    by = defaultdict(list)
    keyed = {}
    for r in rows:
        if r.get("session") and r.get("key"):
            keyed.setdefault(r["session"], r["key"])
    for r in rows:
        sid = r.get("session") or "?"
        by[(r.get("key") or keyed.get(sid, ""), sid)].append(r)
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
                delta = {k: max(0, cur[k] - prev.get(k, 0)) for k in TOKEN_KEYS}
                prev = cur
                items[n]["units"] += cost_units(delta)
                items[n]["tokens"] += sum(delta.values())
            elif ev == "subagent_end":
                items[n or 0]["subagents"].append({"type": r.get("type"), "seconds": r.get("seconds"), "tokens": r.get("total_tokens"),
                                                   "error": r.get("error")})
        bd = {"started": [], "done": {}, "blocked": {}, "verified": False, "round": {}}
        for r in rs:                                        # a breakdown's journey: the question round, then item by item to the whole-ticket check
            ev, wi = r["event"], r.get("item")
            if ev == "item_started" and wi not in bd["started"]:
                bd["started"].append(wi)
            elif ev == "item_done":
                bd["done"][wi] = {k: r.get(k) for k in ("passed", "unverified", "criteria", "stack", "minutes", "verified")}
            elif ev == "item_blocked":
                bd["blocked"][wi] = r.get("cls", "")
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
        reasoning = next((r for r in reversed(rs) if r["event"] == "phase1"), {})
        checks = [{"verdict": r.get("verdict"), "places": r.get("places"), "uncovered": r.get("uncovered")} for r in rs if r["event"] == "source_check"]
        total_units = cost_units(usage)
        phases = {name: {"seconds": sum(items[i]["seconds"] for i in rng if i in items), "units": round(sum(items[i]["units"] for i in rng if i in items))}
                  for name, rng in PHASES}
        out.append({"key": key, "session": sid, "start": rs[0].get("ts"), "end": rs[-1].get("ts"), "minutes": _minutes(rs[0].get("ts"), rs[-1].get("ts")),
                    "breakdown": bd if (bd["started"] or bd["round"] or bd["blocked"]) else None,
                    "ended": {k: state.get(k) for k in ("furthest", "current", "blocked", "blocked_class", "pr", "closed", "items") if k in state},
                    "model": usage.get("model") or state.get("model", ""), "turns": usage.get("turns"),
                    "units": round(total_units), "dollars": dollars(total_units),
                    "items": {n: dict(v, units=round(v["units"])) for n, v in sorted(items.items())},
                    "phases": phases,
                    "reasoning": {k: v for k, v in reasoning.items() if k not in ("ts", "event", "session", "key")},
                    "source_checks": checks,
                    "guard_denied": [r.get("reason", "") for r in rs if r["event"] == "guard_denied"],
                    "stop_blocked": sum(1 for r in rs if r["event"] == "stop_blocked"),
                    "weak": weak})
    return sorted(out, key=lambda x: x["start"] or "")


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
    items = {r.get("item"): float(r.get("minutes") or 0) for r in rs if r["event"] == "item_done"}
    crit = [r for r in rs if r["event"] == "item_done"]
    return {"phase_minutes": {k: round(v, 1) for k, v in phase.items()},
            "gates": {k: dict(v, seconds=round(v["seconds"])) for k, v in gates.items()},
            "stops": dict(Counter(_stop_why(r.get("reason", "")) for r in rs if r["event"] == "stop_blocked")),
            "denials": dict(Counter((r.get("reason") or "?")[:90] for r in rs if r["event"] == "guard_denied")),
            "agents": {k: dict(v, seconds=round(v["seconds"])) for k, v in agents.items()},
            "item_minutes": items,
            "criteria": {"passed": sum(int(r.get("passed") or 0) for r in crit), "total": sum(int(r.get("criteria") or 0) for r in crit)}}


def weakest(runs_: list, top: int = 3) -> list:
    """The weakest steps of one run or of many, as lines: what took longest, what held or refused most, what failed most."""
    ph, gates, stops, den, agents, items = Counter(), defaultdict(lambda: [0, 0, 0.0]), Counter(), Counter(), Counter(), Counter()
    passed = total = 0
    for r in runs_:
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
    if total:
        out.append("  criteria checked on the stack: %d of %d (%d%%)" % (passed, total, round(100 * passed / total)))
    return out if len(out) > 1 else []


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
    b = r.get("breakdown")
    if b:
        rd = b["round"]
        lines.append("  breakdown: %d item(s) started, %d done, %d blocked; whole ticket %s; question round: %s; %s min" % (
            len(b["started"]), len(b["done"]), len(b["blocked"]),
            "verified on the stack" if b["verified"] and (r.get("weak") or {}).get("criteria", {}).get("passed") else "not verified",
            ("%s questions, %s answered, %s defaults" % (rd.get("questions"), rd.get("answered"), rd.get("defaults"))) if rd.get("closed")
            else ("open (%s questions)" % rd.get("questions") if rd else "none"), r.get("minutes")))
        for wi in b["started"]:
            d = b["done"].get(wi)
            lines.append("    %-5s %s" % (wi, ("%s: %s of %s criteria passed on stack %s, %s unverified, %s min" % (
                "built, not verified" if d.get("verified") is False else "done", d.get("passed"), d.get("criteria"), d.get("stack") or "?", d.get("unverified"), d.get("minutes"))) if d
                else ("blocked (%s)" % b["blocked"][wi] if wi in b["blocked"] else "in progress")))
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
    if "--json" in a:
        print(json.dumps({"runs": rs, "rates": rates(rs)}, indent=1, default=str))
        return 0
    if not rs:
        print("no runs%s in %s" % (" for " + key if key else "", home() / "telemetry"))
        return 0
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
