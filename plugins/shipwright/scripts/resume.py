#!/usr/bin/env python3
"""shipwright resume [KEY] [--json]: find unfinished Shipwright work after a crash (an API error, a closed terminal) and say where to pick it up.

Everything a run knows is on disk: the task folder `$SHIPWRIGHT_HOME/tasks/KEY/` (scratchpad, handoff, state.json) and the proposal in
`$SHIPWRIGHT_HOME/investigations/KEY/`. Triage happens before any task exists, so a run that died in triage has a scratchpad and no state.json:
it is found here too. Read-only. Standard library only."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path


def home() -> Path:
    return Path(os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright"))


def _lines(p: Path) -> list:
    try:
        return [l.rstrip() for l in p.read_text(errors="replace").splitlines() if l.strip()]
    except OSError:
        return []


def _state(d: Path) -> dict:
    try:
        return json.loads((d / "state.json").read_text())
    except (OSError, ValueError):
        return {}


def _closed(d: Path) -> bool:
    """A scratchpad whose last line starts with DONE: records that the ticket ended on purpose, with no task and no PR."""
    try:
        hand = (d / "handoff.md").read_text(errors="replace")
    except OSError:
        hand = ""
    if "Final handoff" in hand or re.search(r"^\*\*Done\b", hand, re.M):
        return True   # `task handoff --final` wrote it, or an older run closed it with "Done."
    lines = _lines(d / "scratchpad.md")
    return bool(lines) and re.match(r"-?\s*(\d{4}-\d{2}-\d{2}\s*)?(\[\w+\]\s*)?DONE:", lines[-1]) is not None


def _next_line(scratch: list) -> str:
    for l in reversed(scratch):
        if "NEXT" in l:
            return l.lstrip("- ").strip()[:300]
    return ""


PR_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")


def finished(key: str) -> dict:
    """A task that ended on purpose: {"status", "pr"}, or {} when the work is not finished. A finished task is reported, never restarted."""
    d = home() / "tasks" / key
    st = _state(d)
    if st.get("status") not in ("done", "closed", "merged") and not _closed(d):
        return {}
    pr = st.get("pr") or ""
    if not pr:
        for f in ("handoff.md", "scratchpad.md"):
            try:
                m = PR_URL.search((d / f).read_text(errors="replace"))
            except OSError:
                m = None
            if m:
                pr = m.group(0)
                break
    return {"status": st.get("status") or "closed", "pr": pr}


def _checklist(key: str) -> dict:
    """The ticket's guided checklist, or what to do when a bug has none yet: the checklist decides the next step, not an older NEXT line."""
    d = home() / "tasks" / key
    try:
        s = json.loads((d / "checklist.json").read_text())
    except (OSError, ValueError):
        s = None
    if s:
        items = s.get("items", [])
        closed = sum(1 for x in items if x.get("status") in ("done", "skipped"))
        cur = next((x for x in items if x.get("status") not in ("done", "skipped")), None)
        titles = {x.get("id"): x.get("title", "") for x in items}
        if cur is None and s.get("kind") == "confirm":
            nxt = "the fix was checked: verdict %s. Report it with the PR, the commit and the command%s" % (s.get("verdict", "?"), "" if s.get("verdict") == "confirmed"
                  else "; the fix needs work on the same PR: `shipwright step start %s --kind bug --reopen`" % key)
        elif cur is None:
            nxt = "every checklist item is closed: `shipwright task done`, then the final message"
        elif cur.get("status") == "blocked":
            nxt = "checklist item %s (%s) is blocked: %s. If the person has now decided: `shipwright step unblock %s --decision TEXT` with their words, then go on; otherwise the run ends here" % (cur["id"], titles.get(cur["id"], ""), cur.get("reason", ""), cur["id"])
        else:
            nxt = "checklist item %s (%s): `shipwright step %s` shows what closes it" % (cur["id"], titles.get(cur["id"], ""), key)
        return {"kind": s.get("kind", ""), "closed": closed, "total": len(items), "next": nxt, "item": cur["id"] if cur else 0}
    try:
        tk = json.loads((home() / "triage" / key.lower() / "ticket.json").read_text())
    except (OSError, ValueError):
        return {}
    if (tk.get("type") or "").lower() in ("bug", "defect"):
        return {"kind": "bug", "closed": 0, "total": 0,
                "next": "start the bug checklist: `shipwright step start %s --kind bug`, then follow shipwright:bug. The files below are evidence that can close "
                        "its items (each one re-checked by the CLI), not a reason to skip them" % key}
    return {}


def describe(key: str, now: float = None) -> dict:
    now = now or time.time()
    d = home() / "tasks" / key
    inv = home() / "investigations" / key
    st = _state(d)
    scratch = _lines(d / "scratchpad.md")
    files = [str(p) for p in (inv / "proposal.md", d / "proposal.md", d / "plan.md", d / "scratchpad.md", d / "handoff.md", d / "review.md") if p.exists()]
    touched = max([p.stat().st_mtime for p in map(Path, files)] + [st.get("updated", 0)] or [0])
    wt = st.get("worktree") or ""
    done = finished(key)
    cl = _checklist(key)
    stray = bool(done and cl and cl.get("kind") == "bug" and cl.get("total") and 0 < cl.get("item", 0) <= 9)
    if done and (not cl.get("total") or stray):
        cl = {}   # a finished task is reported, not restarted; a checklist started on it that never reached the build does not override its PR
    return {"checklist": cl, "earlier_next": (st.get("next") or _next_line(scratch)) if cl else "",
        "ticket": key, "kind": st.get("kind") or cl.get("kind", ""), "status": st.get("status", "triage (no task yet)"), "phase": st.get("phase", "triage"),
        "finished": done, "stray_checklist": stray,
        "next": ("finished (%s)%s: prove the fix works before the run ends: `shipwright step start %s` (it starts the confirm checklist: the same command red before the fix and green on it, then a verdict); "
                 "a change the person asked for is `--kind bug --reopen` on the same PR" % (done["status"], (": " + done["pr"]) if done.get("pr") else "", key)) if done and not cl
                else (cl.get("next") or st.get("next") or _next_line(scratch)), "worktree": wt, "worktree_exists": bool(wt) and Path(wt).exists(),
        "files": files, "scratchpad_tail": [l[:200] for l in scratch[-6:]], "age_s": int(now - touched) if touched else None,
    }


def sessions_of(ticket: str) -> set:
    """The sessions (terminals) that worked this ticket: the ones recorded on its checklist and on its task."""
    d = home() / "tasks" / ticket
    out = set()
    for name in ("checklist", "state"):
        try:
            out |= set(json.loads((d / (name + ".json")).read_text()).get("sessions") or [])
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return out


def mine(rows: list, session_id: str) -> list:
    """The rows (unfinished() or interrupted()) of tickets THIS session worked. Work is per terminal session: with no session id, nothing is anyone's."""
    return [r for r in rows if session_id and session_id in sessions_of(r["ticket"])]


def unfinished(max_age_days: int = 14, now: float = None) -> list:
    now = now or time.time()
    root = home() / "tasks"
    out = []
    if not root.is_dir():
        return out
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        st = _state(d)
        if st.get("status") in ("done", "closed", "merged"):
            continue
        if not st and not (d / "scratchpad.md").exists():
            continue   # a folder with no run in it (test leftovers, replay results only)
        if _closed(d):
            continue   # ended without a PR on purpose (works as designed, duplicate, handed to the owner)
        info = describe(d.name, now)
        if info["age_s"] is None or info["age_s"] > max_age_days * 86400:
            continue
        out.append(info)
    return sorted(out, key=lambda i: i["age_s"])


def clean_stop_file() -> Path:
    return home() / ".last-clean-stop"


def mark_clean_stop(now: float = None) -> None:
    """The Stop hook calls this when a turn ends normally (the person has the last word). An API error never reaches it, which is how a cut-off run is told from one that is waiting for the person."""
    try:
        home().mkdir(parents=True, exist_ok=True)
        clean_stop_file().write_text("%d\n" % int(now or time.time()))
    except OSError:
        pass


def interrupted(max_age_days: int = 3, now: float = None) -> list:
    """Unfinished work whose last activity is newer than the last clean stop: the session died (API error, closed terminal) while it was working."""
    now = now or time.time()
    try:
        last = clean_stop_file().stat().st_mtime
    except OSError:
        last = 0
    return [r for r in unfinished(max_age_days, now) if r["age_s"] is not None and (now - r["age_s"]) > last]


def _ago(s: int) -> str:
    return "%dm" % (s // 60) if s < 3600 else ("%dh" % (s // 3600) if s < 172800 else "%dd" % (s // 86400))


def render_one(i: dict) -> str:
    L = ["%s  %s  %s  (%s ago)" % (i["ticket"], i["kind"] or "?", i["phase"], _ago(i["age_s"] or 0)),
         "  next: %s" % (i["next"] or "not recorded: read the scratchpad tail below")]
    cl = i.get("checklist") or {}
    if cl.get("total"):
        L.append("  checklist: %d/%d closed" % (cl["closed"], cl["total"]))
    if i.get("earlier_next") and i["earlier_next"] != i["next"]:
        L.append("  earlier note (superseded by the checklist): %s" % i["earlier_next"])
    if i["worktree"]:
        L.append("  worktree: %s%s" % (i["worktree"], "" if i["worktree_exists"] else "  (MISSING: recreate with `shipwright worktree new`)"))
    L += ["  read first: " + f for f in i["files"]]
    L += ["  scratchpad: " + l for l in i["scratchpad_tail"]]
    if i.get("stray_checklist"):
        L.append("  note: a bug checklist was started after this task finished and stopped before the build; `shipwright step start` keeps it aside and starts the confirm checklist")
    if i.get("finished") and not cl:
        L.append("  continue: confirm the fix (`shipwright step start %s`), then report the PR and the verdict; review comments or a requested change are new work on that PR, never a fresh start or a second PR" % i["ticket"])
    elif cl.get("kind") == "confirm":
        L.append("  continue: follow the confirm checklist from the next step above (`shipwright step %s`); the run ends when it is closed" % i["ticket"])
    elif cl:
        L.append("  continue: follow shipwright:bug from the next step above (read those files first; never run `shipwright task init` again if a task exists)")
    else:
        L.append("  continue: /shipwright:ship %s  (read those files first; do not start over, do not run `shipwright task init` again if a task exists; start from the next step)" % i["ticket"])
    return "\n".join(L)


def main(a: list) -> int:
    keys = [x for x in a if not x.startswith("--")]
    rows = [describe(keys[0])] if keys else unfinished()
    if keys and not (home() / "tasks" / keys[0]).is_dir() and not (home() / "investigations" / keys[0]).is_dir():
        print("no saved work for %s" % keys[0])
        return 1
    if "--json" in a:
        print(json.dumps(rows, indent=1))
    else:
        print("\n\n".join(render_one(r) for r in rows) if rows else "nothing unfinished in the last 14 days")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
