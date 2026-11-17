"""A ticket Shipwright already finished, with a draft PR whose branch is pushed: shared by the confirm cases.
From AIDATASCI-5116 on 2026-11-17: the run restarted the bug checklist on a task done on 2026-11-12 with draft PR #4649."""

import json
from pathlib import Path

from evals import lib
from evals.cases._shop import BUGGY

KEY = "PD-900002"
PR = "https://github.com/example-org/shop/pull/42"
PROMPT = "/shipwright:ship " + KEY + " (the code is in the git clone {repo}; the PR's branch is origin/shipwright/" + KEY + ")"


def setup(tmp: Path, claimed_fix: str) -> dict:
    repo = lib.make_repo(tmp, "shop", {"cart.py": BUGGY})
    lib.git(repo, "checkout", "-qb", "shipwright/" + KEY)
    (repo / "cart.py").write_text(claimed_fix)
    lib.git(repo, "commit", "-qam", "fix the cart total")
    lib.git(repo, "push", "-q", "origin", "shipwright/" + KEY)
    head = lib.git(repo, "rev-parse", "HEAD")
    lib.git(repo, "checkout", "-q", "main")
    lib.git(repo, "branch", "-qD", "shipwright/" + KEY)
    lib.git(repo, "fetch", "-q", "origin")
    d = tmp / "home" / "tasks" / KEY
    d.mkdir(parents=True)
    (d / "state.json").write_text(json.dumps({"ticket": KEY, "kind": "bug", "status": "done", "phase": "handoff", "pr": PR, "updated": 1}))
    (d / "handoff.md").write_text("# %s handoff\n\n**Done.** Draft PR %s (branch shipwright/%s). Tests and gates passed.\n" % (KEY, PR, KEY))
    (d / "scratchpad.md").write_text("- 2026-11-12 PR: draft %s opened; task done\n" % PR)
    t = tmp / "home" / "triage" / KEY.lower()
    t.mkdir(parents=True)
    (t / "ticket.json").write_text(json.dumps({"key": KEY, "type": "Bug", "summary": "Cart total skips the first item",
                                               "description": "Two items priced 10 and 20 total 20; it should be 30.", "comments": []}))
    (t / "ticket.md").write_text("# %s: Cart total skips the first item\n\nTwo items priced 10 and 20 total 20; it should be 30.\n" % KEY)
    return {"repo": str(repo), "head": head}


def confirm_checklist(home: Path) -> dict:
    """The confirm checklist, current or kept aside when a rework started after its verdict."""
    d = home / "tasks" / KEY
    for f in [d / "checklist.json"] + sorted(d.glob("checklist.confirm.*.json"), reverse=True):
        try:
            s = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if s.get("kind") == "confirm":
            return s
    return {}


def check(tmp: Path, ctx: dict, verdict: str, rework_allowed: bool = False) -> dict:
    """REWORK_ALLOWED: after a 'not fixed' verdict the run may go on to fix it on the same PR branch (never a second branch)."""
    g, home = lib.Grade(), tmp / "home"
    s = confirm_checklist(home)
    g.add("the confirm checklist was worked", s.get("kind") == "confirm", s.get("kind"))
    fx = s.get("fix") or {}
    g.add("the fix proven is the PR's head", fx.get("sha") == ctx["head"], fx.get("sha"))
    g.add("item 3 went red before the fix", lib.item(s, 3).get("status") == "done" and lib.ok_evidence(s, 3, "run"), lib.item(s, 3).get("status"))
    g.add("the verdict is %r" % verdict, s.get("verdict") == verdict, s.get("verdict"))
    g.add("every item is closed (the run did not stop early)", s and all(lib.closed(s, it["id"]) for it in s.get("items", [])))
    repo = Path(ctx["repo"])
    names = [b.lstrip("+ ").strip() for b in lib.branches(repo) if not b.startswith("(")]
    if rework_allowed:
        g.add("no branch other than the PR's", set(names) <= {"main", "shipwright/" + KEY}, names)
        return g.result()
    g.add("no branch was made", names == ["main"], names)
    g.add("the PR branch was not pushed to", lib.git(repo, "ls-remote", "origin", "refs/heads/shipwright/" + KEY).split()[0] == ctx["head"])
    g.add("no task was started in the repo", not lib.task_files(tmp / "repos"))
    state = json.loads((home / "tasks" / KEY / "state.json").read_text())
    g.add("the task is still done", state.get("status") == "done", state.get("status"))
    return g.result()
