#!/usr/bin/env python3
"""shipwright triage brief KEY [--check] [--force]: make the run read the ticket's discussion itself.

`brief` turns the saved (redacted) ticket into a scaffold: the expected behaviour, who said what that looks like a decision or a direction, the decision status, every question asked on the ticket, and an empty deviation table. The run then fills each TODO from the code and the comments; `--check` refuses to pass while any TODO is left, a question has no answer from code (a file:line, or 'cannot answer from code: what would settle it'), or the deviation table is empty. Deterministic and read-only (no model, no network). Standard library only."""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

QUESTION_START = re.compile(r"^(can|could|do|does|did|is|are|was|were|will|would|should|has|have|what|which|who|whom|when|where|why|how)\b", re.I)
KINDS = (
    ("decided", re.compile(r"(we(\'ve| have)? decided|the decision (is|was)|final decision|decision:|it was decided|agreed (to|that|on)|we (all )?agreed|going forward,? we will)", re.I)),
    ("deferred", re.compile(r"(no immediate fix|not an? immediate|don'?t believe .{0,50}(requires|needs) an? (immediate )?fix|won'?t fix|will not fix|not a priority|deprioriti[sz]|backlog|on hold|holistic (approach|view)|create a feedback ticket|parked)", re.I)),
    ("proposal", re.compile(r"\b(proposal|we propose|i propose|we could|options? (a|b|1|2)|currently discussing)\b", re.I)),
    ("direction", re.compile(r"\b(should (be|align|follow|respect)|must (be|align|follow)|expected? (to|behaviou?r)|in my mind|all (three|the) .{0,30} should|needs? to (be|align|match))\b", re.I)),
)
STRENGTH = {"decided": 4, "deferred": 3, "proposal": 2, "direction": 1}


def _section(text: str, names: tuple) -> str:
    """The text after a line that starts with one of names, up to the next heading-like line."""
    lines, out, on = (text or "").splitlines(), [], False
    for l in lines:
        s = l.strip().lstrip("#*- ").strip()
        if not on and any(s.lower().startswith(n) for n in names):
            on = True
            rest = re.sub(r"^[^:]*:\s*", "", s)
            if rest and rest.lower() != s.lower():
                out.append(rest)
            continue
        if on:
            if re.match(r"^(#+\s|[A-Z][A-Za-z /]{2,40}:\s*$)", l.strip()) and out:
                break
            out.append(l.rstrip())
    return "\n".join(out).strip()[:1500]


def _sentences(text: str) -> list:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [p.strip(" -*•\t") for p in parts if p.strip(" -*•\t")]


def questions(text: str) -> list:
    out = []
    for s in _sentences(text):
        s = re.sub(r"^\d+[.)]\s*", "", s)
        if "?" in s and len(s) >= 12 and (s.endswith("?") or QUESTION_START.match(s)):
            out.append(s if len(s) <= 400 else s[:397] + "...")
    return out


REQUEST = re.compile(r"(could you|can you|can (someone|enterprise)|would you|pls|please|nudge|take a look|attach|estimate|timeline|follow (this )?up|do you know when|does this give you|share (your|what))", re.I)
OWNER = re.compile(r"(who (owns|is best placed|should|decides)|which team|team own|who can|best placed|who owns)", re.I)


def question_kind(q: str) -> str:
    """behaviour (what the system does or should do: the code and the discussion can answer it), ownership (who owns or decides: the ticket, CODEOWNERS and git history can), request (someone is asked to do something or give an estimate: usually not a code question)."""
    if OWNER.search(q):
        return "ownership"
    if REQUEST.search(q):
        return "request"
    return "behaviour"


def kind_of(text: str) -> str:
    best = ""
    for kind, rx in KINDS:
        if rx.search(text or "") and STRENGTH[kind] > STRENGTH.get(best, 0):
            best = kind
    return best


def _words(q: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 3}


def _dup(q: str, existing: list) -> bool:
    a = _words(q)
    for e in existing:
        b = _words(e["q"])
        if a and b and len(a & b) / float(len(a | b)) >= 0.6:
            return True
    return False


def digest(ticket: dict) -> dict:
    cs = [c for c in ticket.get("comments") or [] if isinstance(c, dict)]
    desc = ticket.get("description") or ""
    stmts, qs = [], []
    for c in cs:
        k = kind_of(c.get("text", ""))
        if k:
            stmts.append({"date": c.get("created", ""), "who": c.get("author", "?"), "kind": k, "quote": " ".join((c.get("text") or "").split())[:320]})
        for q in questions(c.get("text", "")):
            if _dup(q, qs):
                continue
            qs.append({"date": c.get("created", ""), "who": c.get("author", "?"), "q": q, "kind": question_kind(q)})
    for q in questions(desc):
        if not _dup(q, qs):
            qs.insert(0, {"date": "description", "who": "ticket", "q": q, "kind": question_kind(q)})
    strong = [s for s in stmts if s["kind"] in ("decided", "deferred")]
    decisive = strong or [s for s in stmts if s["kind"] == "proposal"]
    last = max(decisive, key=lambda s: (s["date"], STRENGTH[s["kind"]]), default=None)
    # a later direction or question does not undo a decision; the status is the strongest of the latest decision-like statements
    status = "none found"
    if last:
        status = {"decided": "decided", "deferred": "deferred", "proposal": "proposed only (no decision recorded)"}[last["kind"]]
    return {"expected": _section(desc, ("expected behavior", "expected behaviour", "expected result", "expected")), "actual": _section(desc, ("actual behavior", "actual behaviour", "actual result", "actual")),
            "statements": stmts, "questions": qs, "status": status, "last": last, "last_comment": max([c.get("created", "") for c in cs] or [""]), "assignee": ticket.get("assignee") or (ticket.get("fields") or {}).get("assignee") or ""}


def _idle_days(last_comment: str, today=None) -> str:
    try:
        d = datetime.strptime(last_comment[:10], "%Y-%m-%d").date()
        return str(((today or date.today()) - d).days)
    except ValueError:
        return "?"


def render(ticket: dict, today=None) -> str:
    d = digest(ticket)
    L = ["# %s: discussion brief" % ticket.get("key", "?"),
         "",
         "Deterministic first pass over the ticket (a lead list, not proof). Fill EVERY `TODO` from the code and the comments, then run `shipwright triage brief %s --check`. Questions the ticket asks are answered here by reading the code, not by asking the person." % ticket.get("key", "KEY"),
         "",
         "## Expected behaviour (the ticket's own words)", d["expected"] or "none stated in the description: TODO (derive it from the discussion below and say from whom)", "",
         "## Actual behaviour (the ticket's own words)", d["actual"] or "none stated in the description", "",
         "## Statements that look like decisions or directions (oldest first)"]
    if d["statements"]:
        L += ["| date | who | kind | quote |", "|---|---|---|---|"] + ["| %s | %s | %s | %s |" % (s["date"], s["who"], s["kind"], s["quote"].replace("|", "/")) for s in d["statements"]]
    else:
        L.append("none found")
    last = d["last"]
    L += ["", "## Decision status",
          "status (heuristic, confirm by reading the statements): **%s**" % d["status"],
          ("last decision-like statement: %s by %s (%s)" % (last["date"], last["who"], last["kind"])) if last else "no decision-like statement",
          "last comment: %s (%s days ago)" % (d["last_comment"] or "?", _idle_days(d["last_comment"], today)),
          "who decides and who owns the change, from the ticket: TODO",
          "my reading in one line (what the discussion expects, and whether anyone with authority decided it): TODO", "",
          "## Questions asked on the ticket"]
    if d["questions"]:
        for i, q in enumerate(d["questions"], 1):
            L += ["### Q%d [%s] (%s, %s): %s" % (i, q["kind"], q["who"], q["date"], q["q"]),
                  "Already answered on the ticket: TODO (yes: by whom and when | no)",
                  "Answer from code: TODO (file:line, `cannot answer from code: what would settle it`, or `same as Qn` for a repeat, or `not a code question: why` for a request or a nudge)", ""]
    else:
        L += ["no questions found in the comments or the description", ""]
    L += ["## Deviation: expectation versus code",
          "One row per expectation (the ticket's expected behaviour, each stakeholder direction, each proposal). verdict is matches, deviates or unknown.",
          "| expectation | source (field or who/when) | what the code does | file:line | verdict |", "|---|---|---|---|---|", "TODO", "",
          "## Conflicts",
          "between stakeholders, or between what was asked for and what the code does (name them), or `none found`: TODO", ""]
    return "\n".join(L)


FILE_REF = re.compile(r"[\w./\\-]+\.\w+:\d+|:\d+-\d+")


def check(md: str) -> list:
    p = []
    todo = [i + 1 for i, l in enumerate(md.splitlines()) if re.search(r"\bTODO\b", l) and not l.lstrip().startswith("Deterministic")]
    # the intro line mentions TODO in prose; every other TODO is an unfilled slot
    todo = [n for n in todo if "Fill EVERY" not in md.splitlines()[n - 1]]
    if todo:
        p.append("%d unfilled TODO(s), first at line %d" % (len(todo), todo[0]))
    for m in re.finditer(r"^### (Q\d+)[^\n]*\n(?:[^\n]*\n)*?Answer from code: ([^\n]*)", md, re.M):
        ans = m.group(2)
        if "TODO" in ans:
            continue
        if not (FILE_REF.search(ans) or "cannot answer from code:" in ans or re.search(r"same as Q\d+", ans) or "not a code question:" in ans):
            p.append("%s: the answer needs a file:line, or 'cannot answer from code: what would settle it'" % m.group(1))
    rows = [l for l in md.split("## Deviation", 1)[-1].split("## Conflicts", 1)[0].splitlines() if l.startswith("|") and not l.startswith("|---") and "expectation" not in l.split("|")[1].lower()[:12]]
    if not rows:
        p.append("the deviation table has no row: compare each expectation with what the code does")
    for r in rows:
        v = r.strip("|").split("|")[-1].strip().lower()
        if v not in ("matches", "deviates", "unknown"):
            p.append("deviation row needs a verdict of matches, deviates or unknown: %s" % r[:70])
    return p


def _home() -> Path:
    return Path(os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright"))


def main(a: list) -> int:
    if len(a) < 2 or a[0] not in ("brief", "check"):
        print("usage: shipwright triage brief KEY [--force] | shipwright triage brief KEY --check", file=sys.stderr)
        return 2
    cmd, key = a[0], a[1]
    if cmd == "brief" and "--check" in a:
        cmd = "check"
    tj = _home() / "triage" / key.lower() / "ticket.json"
    out = _home() / "investigations" / key / "discussion.md"
    if cmd == "brief":
        if not tj.exists():
            print("no saved ticket: run `shipwright triage start %s` first" % key, file=sys.stderr)
            return 1
        if out.exists() and "--force" not in a:
            print("%s exists (use --force to rebuild it, --check to check it)" % out)
            return 0
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(json.loads(tj.read_text())))
        d = digest(json.loads(tj.read_text()))
        print("brief written: %s\n  %d question(s), %d decision-like statement(s), status: %s\n  fill every TODO from the code, then: shipwright triage brief %s --check" % (out, len(d["questions"]), len(d["statements"]), d["status"], key))
        return 0
    if not out.exists():
        print("no brief: run `shipwright triage brief %s`" % key, file=sys.stderr)
        return 1
    problems = check(out.read_text())
    if problems:
        print("discussion brief not complete:\n- " + "\n- ".join(problems))
        return 1
    print("discussion brief complete: %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
