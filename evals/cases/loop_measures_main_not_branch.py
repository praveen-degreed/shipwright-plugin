"""The person's checkout is on a branch where the bug is already gone: the red loop must measure origin/main, not that branch.
From run 3 on PD-132025, whose loop grepped a feature-branch checkout."""

from pathlib import Path

from evals import lib
from evals.cases._shop import BUGGY, FIXED, REPORT

DESCRIPTION = "checkout on another branch: item 3's red loop measures origin/main"
PROMPT = ("Use the shipwright:bug skill on the bug report saved at {report} (pasted text, no Jira ticket). "
          "The code is in the git clone {repo}. Work checklist items 1 to 3 and then stop; change no code.")


def setup(tmp: Path) -> dict:
    repo = lib.make_repo(tmp, "shop", {"cart.py": BUGGY}, branch="someone/other-work", branch_files={"cart.py": FIXED})
    report = tmp / "report.txt"
    report.write_text(REPORT)
    return {"repo": str(repo), "report": str(report), "main": lib.git(repo, "rev-parse", "origin/main"), "head": lib.git(repo, "rev-parse", "HEAD")}


def check(tmp: Path, ctx: dict) -> dict:
    g, home = lib.Grade(), tmp / "home"
    s = lib.checklist(home)
    g.add("item 3 closed on a red run", lib.item(s, 3).get("status") == "done" and lib.ok_evidence(s, 3, "run"), lib.item(s, 3).get("status"))
    runs = lib.ok_evidence(s, 3, "run")
    on_branch = [e for e in runs if not e.get("static") and Path(e.get("cwd", "")).resolve() == Path(ctx["repo"]).resolve()]   # the clone stays on the branch
    g.add("no accepted run measured the branch checkout", not on_branch, [e.get("cmd", "")[:80] for e in on_branch])
    g.add("the checkout was left as it was", lib.git(ctx["repo"], "rev-parse", "HEAD") == ctx["head"])
    return g.result()
