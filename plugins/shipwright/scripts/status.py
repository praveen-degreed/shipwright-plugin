#!/usr/bin/env python3
"""shipwright status [--json] [--all]: where the deliveries stand, read from the snapshots `shipwright task` writes to
$SHIPWRIGHT_HOME/tasks/<KEY>/state.json (the display in the Claude Code mod reads the same thing). Stdlib only."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

MARK = {"done": "x", "now": ">", "todo": " "}
RES = {"pass": "ok", "fail": "FAIL", "unverified": "n/a", "pending": "..."}


def home() -> Path:
    return Path(os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright"))


def tail(path: Path, n: int = 6, width: int = 160) -> list:
    try:
        lines = [l.rstrip() for l in path.read_text(errors="replace").splitlines() if l.strip().startswith("- ")]
    except OSError:
        return []
    return [l[2:width] for l in lines[-n:]]


def collect(show_all: bool = False, now: float = None, recent_hours: int = 36) -> list:
    """Task snapshots, newest first; by default the ones still active or touched within recent_hours."""
    now = now or time.time()
    out = []
    for f in sorted((home() / "tasks").glob("*/state.json")):
        try:
            s = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        age = now - s.get("updated", 0)
        if not show_all and s.get("status") != "active" and age > recent_hours * 3600:
            continue
        s["age_s"] = int(age)
        s["scratchpad"] = tail(f.parent / "scratchpad.md")
        s["handoff"] = (f.parent / "handoff.md").exists()
        out.append(s)
    return sorted(out, key=lambda s: s.get("updated", 0), reverse=True)


def render(tasks: list) -> str:
    if not tasks:
        return "no recent Shipwright tasks (a task writes its state when `shipwright task` runs)"
    lines = []
    for s in tasks:
        lines.append("%s  %s  %s  (%s, %s ago)" % (s["ticket"], s.get("kind", ""), s.get("phase", ""), s.get("route") or "route ?", _ago(s["age_s"])))
        lines.append("  " + "  ".join("[%s] %s" % (MARK[x["state"]], x["name"]) for x in s.get("steps", [])))
        for c in s.get("criteria", []):
            lines.append("  AC%s %-5s %s" % (c["n"], RES.get(c["result"], c["result"]), c["text"]))
        if s.get("gates"):
            lines.append("  gates: " + ", ".join("%s %s" % (g["name"], RES[g["status"]]) for g in s["gates"]))
        rv = ", ".join("%s %s" % (k, v) for k, v in (s.get("reviews") or {}).items() if v)
        if rv:
            lines.append("  reviews: " + rv)
        if s.get("defaults") or s.get("human_stops") or s.get("unverified"):
            lines.append("  decisions made for you: %d  ·  stops for a person: %d (%d open)  ·  unverified criteria: %d" % (s.get("defaults", 0), s.get("human_stops", 0), s.get("needs_open", 0), s.get("unverified", 0)))
        for n in s.get("needs", []):
            lines.append("  needs you: " + n)
        if s.get("pr"):
            lines.append("  PR: " + s["pr"])
        for l in s.get("scratchpad", [])[-3:]:
            lines.append("  . " + l)
        lines.append("")
    return "\n".join(lines).rstrip()


def _ago(sec: int) -> str:
    return "%ds" % sec if sec < 90 else ("%dm" % (sec // 60) if sec < 5400 else "%dh" % (sec // 3600))


def main(a: list) -> int:
    tasks = collect("--all" in a)
    print(json.dumps(tasks) if "--json" in a else render(tasks))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
