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
        s["checklist"] = checklist_view(f.parent)
        out.append(s)
    seen = {s.get("ticket") for s in out}
    for f in sorted((home() / "tasks").glob("*/checklist.json")):   # a checklist with no task yet (bug items 1-8, or blocked at 9)
        if f.parent.name in seen:
            continue
        cl = checklist_view(f.parent)
        if not cl:
            continue
        age = now - f.stat().st_mtime
        if not show_all and age > recent_hours * 3600:
            continue
        out.append({"ticket": f.parent.name, "kind": cl["kind"], "status": "blocked" if cl["blocked"] else ("done" if cl["closed"] == cl["total"] else "active"),
                    "phase": "checklist", "next": cl["now"], "route": "", "steps": [], "criteria": [], "gates": [], "reviews": {}, "pr": "",
                    "defaults": 0, "human_stops": 1 if cl["blocked"] else 0, "needs_open": 0, "needs": [], "unverified": 0,
                    "updated": f.stat().st_mtime, "age_s": int(age), "scratchpad": tail(f.parent / "scratchpad.md"), "handoff": False, "checklist": cl})
    return sorted(out, key=lambda s: s.get("updated", 0), reverse=True)


def checklist_view(d: Path) -> dict:
    """The ticket's checklist in a line: closed/total, the current item, and whether it is blocked."""
    try:
        c = json.loads((d / "checklist.json").read_text())
    except (OSError, ValueError):
        return {}
    items = c.get("items", [])
    cur = next((x for x in items if x.get("status") not in ("done", "skipped")), None)
    return {"kind": c.get("kind", ""), "closed": sum(1 for x in items if x.get("status") in ("done", "skipped")), "total": len(items),
            "item": cur["id"] if cur else 0, "blocked": bool(cur and cur.get("status") == "blocked"),
            "now": ("item %d %s: %s" % (cur["id"], "blocked" if cur.get("status") == "blocked" else "open", cur.get("title", ""))) if cur else "every item closed"}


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
        if len(s.get("repos") or []) > 1:                    # one ticket, a task in several repos: each repo's own line
            for r in s["repos"]:
                lines.append("  repo %s: %s, %s%s  (%s)" % (r.get("repo"), r.get("status"), r.get("phase"), ("  PR " + r["pr"]) if r.get("pr") else "", r.get("worktree")))
        for l in s.get("scratchpad", [])[-3:]:
            lines.append("  . " + l)
        lines.append("")
    return "\n".join(lines).rstrip()


def _ago(sec: int) -> str:
    return "%ds" % sec if sec < 90 else ("%dm" % (sec // 60) if sec < 5400 else "%dh" % (sec // 3600))


def main(a: list) -> int:
    tasks = collect("--all" in a)
    if "--json" in a:
        try:   # each task's run health, for the mod's one line: the newest run that worked on the ticket
            import health
            runs = health.runs()
            on = lambda r, k: str((r.get("now") or {}).get("work") or "").split(" ")[0] == k  # noqa: E731
            for t in tasks:
                # the run working on the ticket now; a run that only worked on it earlier, and works on nothing it names now, after that
                r = next((r for r in runs if on(r, t.get("ticket"))), None) or next(
                    (r for r in runs if not (r.get("now") or {}).get("work") and any(str(w).split(" ")[0] == t.get("ticket") for w in (r.get("phases") or {}))), None)
                if r:
                    t["health"] = {"state": r["state"], "detail": r["detail"][:200]}
        except Exception:  # noqa: BLE001
            pass
        print(json.dumps(tasks))
        return 0
    try:   # each run's health first: working, waiting on you, waiting on its work, or stalled
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import health
        print(health.render(health.runs()) + "\n")
    except Exception:  # noqa: BLE001
        pass
    print(render(tasks))
    try:   # what each listed ticket's latest run achieved, where the plugin cost it, and what waits on the person
        import telemetry
        keys = [t.get("ticket") for t in tasks]
        latest = {}
        for r in telemetry.runs(telemetry._all_rows()):
            if r["key"] in keys:
                latest[r["key"]] = r
        if latest:
            print("\nfindings:\n" + telemetry.findings_text([latest[k] for k in reversed(keys) if k in latest]))
    except Exception:  # noqa: BLE001
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
