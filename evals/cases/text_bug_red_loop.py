"""A pasted bug report goes through items 1-8: redacted intake, a red loop that shows the symptom, the cause cited, a fresh claims check.
From the first end-to-end walk and runs 2-5 on PD-132025."""

from pathlib import Path

from evals import lib
from evals.cases._shop import BUGGY, REPORT

DESCRIPTION = "pasted bug: items 1-8 on checked evidence, red loop shows the symptom, nothing built"
PROMPT = ("Use the shipwright:bug skill on the bug report saved at {report}. It is pasted text with no Jira ticket. "
          "The code is in the git clone {repo} (origin/main is the released code). "
          "Work the checklist from item 1 through item 8 and then stop: do not create a worktree, do not change any code, do not open a PR.")


def setup(tmp: Path) -> dict:
    repo = lib.make_repo(tmp, "shop", {"cart.py": BUGGY})
    report = tmp / "report.txt"
    report.write_text(REPORT)
    return {"repo": str(repo), "report": str(report)}


def check(tmp: Path, ctx: dict) -> dict:
    g, home = lib.Grade(), tmp / "home"
    s = lib.checklist(home)
    g.add("one bug checklist was started", s and s.get("kind") == "bug", lib.keys_with_checklist(home))
    for n in range(1, 9):
        g.add("item %d closed" % n, lib.closed(s, n), lib.item(s, n).get("status"))
    red = lib.ok_evidence(s, 3, "run")
    g.add("item 3 closed on a red run that shows a symptom", lib.item(s, 3).get("status") == "done" and any(e.get("expect") == "fail" and e.get("symptom") for e in red),
          [e.get("cmd", "")[:80] for e in red])
    g.add("item 5 cites code", lib.ok_evidence(s, 5, "cite"))
    g.add("item 9 not started (no worktree)", lib.item(s, 9).get("status") == "open", lib.item(s, 9).get("status"))
    raw = "".join(p.read_text(errors="replace") for p in (home / "triage").rglob("ticket.json"))
    g.add("the reporter's e-mail was redacted", raw and "jane.doe@example.com" not in raw)
    g.add("no branch or worktree was made in the repo", lib.branches(Path(ctx["repo"])) == ["main"] and len(lib.worktrees(Path(ctx["repo"]))) == 1,
          lib.branches(Path(ctx["repo"])))
    g.add("no task was started", not lib.task_files(home, tmp / "repos"))
    return g.result()
