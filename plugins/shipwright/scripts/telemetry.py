#!/usr/bin/env python3
"""Run telemetry: one JSON line per event, written by the CLI and the hooks, never by the agent (the guard refuses writes to it).

    shipwright telemetry [KEY] [--month YYYY-MM] [--json]   what the runs cost and where they stalled: steps closed and rejected, gate results,
                                                           guard denials, Stop blocks, subagents, fix rounds, tokens

File: $SHIPWRIGHT_HOME/telemetry/events-YYYY-MM.jsonl. Fields are names, counts, ids and short fixed reasons: no ticket text, no log values,
no personal data. A failure to write is ignored: telemetry never stops a run. Standard library only."""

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

MAX_STR = 120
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
    """Append one event. Never raises."""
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


def main(a: list) -> int:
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
