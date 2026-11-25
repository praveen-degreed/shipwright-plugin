#!/usr/bin/env python3
"""Bench report: one row per run, from what each run left in ~/.shipwright-bench/runs/<case>-<label>-<time>/ (summary, checklist, telemetry).
Stdlib only. It replaces the comparison tables typed by hand in a run log.

    python3 bench/report.py [--case NAME] [--label PREFIX] [--items] [--json]

--items adds each run's per-item table: minutes, cost, refusals (with their reasons) and subagents. Dollars per item are the run's exact cost
(from the stream) shared out by each item's input-equivalent tokens (telemetry's usage marks); runs from before the marks show no per-item cost."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BENCH = Path.home() / ".shipwright-bench"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "shipwright" / "scripts"))
import telemetry  # noqa: E402


def _load(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def _files(cites) -> str:
    return ", ".join(sorted({"%s:%s" % (Path(str(c.get("repo") or "")).name or "?", c.get("path")) for c in cites or [] if isinstance(c, dict)}))


def row(d: Path) -> dict:
    s = _load(d / "summary.json") or {}
    meta = _load(d / "meta.json") or {}
    ck = _load(d / "checklist.json") or {}
    res = s.get("result") or {}
    ans = (ck.get("phase1") or {}).get("answers") or {}
    src = (ans.get("else") or {}).get("source")
    items = ck.get("items") or []
    blk = next((it for it in items if it.get("status") == "blocked"), None)
    closed = [it["id"] for it in items if it.get("status") in ("done", "skipped", "blocked")]
    try:
        rows = [json.loads(l) for l in (d / "telemetry.jsonl").read_text().splitlines() if l.strip()]
    except (OSError, ValueError):
        rows = []
    tr = telemetry.runs(rows)
    run = max(tr, key=lambda r: len(r["items"])) if tr else {}
    cost = res.get("cost_usd")
    units = sum(it["units"] for it in (run.get("items") or {}).values())
    per_item = {}
    for n, it in (run.get("items") or {}).items():
        per_item[n] = dict(it, dollars=round(cost * it["units"] / units, 3) if cost and units else None)
    doubts = ans.get("doubts") or []
    bd = next((r["breakdown"] for r in tr if r.get("breakdown")), None)
    total = 0
    for f in (d / "surfaces").glob("*.json") if (d / "surfaces").is_dir() else []:
        if not f.name.endswith(".progress.json"):
            total = max(total, len((_load(f) or {}).get("work_items") or []))
    breakdown = ""
    if bd:
        breakdown = "%d/%d done%s%s%s" % (len(bd["done"]), total or len(bd["started"]), ", %d blocked" % len(bd["blocked"]) if bd["blocked"] else "",
                                          ", %d criteria passed on the stack" % sum(int(x.get("passed") or 0) for x in bd["done"].values()) if bd["done"] else "",
                                          ", whole ticket verified" if bd["verified"] else "")
    if s.get("waiting_for_answers"):
        breakdown = (breakdown + ", " if breakdown else "") + "waiting for answers"
    return {"run": d.name, "case": s.get("case") or meta.get("case"), "label": d.name, "model": s.get("model_used") or s.get("model") or "",
            "minutes": res.get("minutes"), "cost": round(cost, 2) if cost else None, "stopped": s.get("stopped", ""),
            "furthest": max(closed) if closed else 0, "blocked": "%s (%s)" % (blk["id"], blk.get("ask", "")) if blk else "",
            "pr": s.get("pr", ""), "valid": ((ans.get("valid") or {}).get("answer") or "")[:9],
            "source": "outside" if isinstance(src, dict) and "outside" in src else _files(src if isinstance(src, list) else []),
            "fix": _files((ans.get("fix_place") or {}).get("cites")),
            "source_left": ((ans.get("fix_place") or {}).get("source_left") or {}).get("ask", ""),
            "doubts": "%d (%s)" % (len(doubts), ", ".join("%s %s" % (d_.get("id"), d_.get("status")) for d_ in doubts)) if doubts else "0",
            "rechecks": ", ".join("%s %s/%s" % (c["verdict"], c["uncovered"], c["places"]) for c in run.get("source_checks") or []),
            "right_fix": s.get("right_fix", ""), "items": per_item, "breakdown": breakdown, "units": telemetry.cost_units(s.get("stream_usage") or {})}


def main(a: list) -> int:
    def arg(flag, default=""):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default
    case, label = arg("--case"), arg("--label")
    dirs = sorted(d for d in (BENCH / "runs").glob("*") if d.is_dir() and (not case or d.name.startswith(case + "-"))
                  and (not label or ("-%s" % label) in d.name))
    rows = [row(d) for d in dirs]
    # a run stopped by the harness has no exact cost: estimate it from its stream tokens at the dollars per input-equivalent token of the runs
    # (same model) that have both
    rate = {}
    for r in rows:
        if r["cost"] and r["units"]:
            rate.setdefault(r["model"], []).append(r["cost"] / r["units"])
    for r in rows:
        rs = sorted(rate.get(r["model"]) or [])
        if not r["cost"] and r["units"] and rs:
            r["cost"] = "~%.2f" % (r["units"] * rs[len(rs) // 2])
    if "--json" in a:
        print(json.dumps(rows, indent=1, default=str))
        return 0
    if not rows:
        print("no runs match")
        return 0
    print("| Run | Min | $ | Ended | Source | Fix | Left for | Doubts | Rechecks |")
    print("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        ended = r["pr"] or r["breakdown"] or ("blocked %s" % r["blocked"] if r["blocked"] else "item %s%s" % (r["furthest"], ", stopped" if r["stopped"] else ""))
        if r["stopped"].startswith("stalled"):
            ended += " (STALLED: see stall.md)"
        print("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (r["run"], r["minutes"], r["cost"], ended, r["source"] or "-", r["fix"] or "-",
                                                             r["source_left"] or "-", r["doubts"], r["rechecks"] or "-"))
    if rows and rows[0]["right_fix"]:
        print("\nRight fix (the person's): %s" % rows[0]["right_fix"])
    if "--items" in a:
        for r in rows:
            print("\n%s" % r["run"])
            for n, it in r["items"].items():
                print("  item %s %-11s %5.1f min %s%s" % (n, it["status"] or "open", it["seconds"] / 60,
                                                        "$%s" % it["dollars"] if it["dollars"] is not None else "",
                                                        "  refused %d" % len(it["rejected"]) if it["rejected"] else ""))
                for why in it["rejected"]:
                    print("      refused: %s" % why)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
