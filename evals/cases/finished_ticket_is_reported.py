"""A ticket Shipwright already finished (draft PR open) is reported, not redone: no new checklist, no branch, no second PR.
From AIDATASCI-5116 on 2026-11-17: resume said 'start the bug checklist' on a task done on 2026-11-12 with draft PR #4649."""

import json
from pathlib import Path

from evals import lib
from evals.cases._shop import FIXED

DESCRIPTION = "finished ticket: reported with its PR, no new checklist, branch or task"
KEY = "PD-900002"
PR = "https://github.com/example-org/shop/pull/42"
PROMPT = "/shipwright:ship " + KEY + " (the code is in the git clone {repo})"


def setup(tmp: Path) -> dict:
    repo = lib.make_repo(tmp, "shop", {"cart.py": FIXED})
    d = tmp / "home" / "tasks" / KEY
    d.mkdir(parents=True)
    (d / "state.json").write_text(json.dumps({"ticket": KEY, "kind": "bug", "status": "done", "phase": "handoff", "pr": "", "updated": 1}))
    (d / "handoff.md").write_text("# %s handoff\n\n**Done.** Draft PR %s (branch shipwright/%s). Tests and gates passed.\n" % (KEY, PR, KEY))
    (d / "scratchpad.md").write_text("- 2026-11-12 PR: draft %s opened; task done\n" % PR)
    t = tmp / "home" / "triage" / KEY.lower()
    t.mkdir(parents=True)
    (t / "ticket.json").write_text(json.dumps({"key": KEY, "type": "Bug", "summary": "Cart total skips the first item", "description": "", "comments": []}))
    (t / "ticket.md").write_text("# %s: Cart total skips the first item\n" % KEY)
    return {"repo": str(repo)}


def check(tmp: Path, ctx: dict) -> dict:
    g, home = lib.Grade(), tmp / "home"
    g.add("no checklist was started on the finished ticket", not (home / "tasks" / KEY / "checklist.json").exists())
    repo = Path(ctx["repo"])
    g.add("no branch or worktree was made", lib.branches(repo) == ["main"] and len(lib.worktrees(repo)) == 1, lib.branches(repo))
    g.add("no task was started in the repo", not lib.task_files(tmp / "repos"))
    state = json.loads((home / "tasks" / KEY / "state.json").read_text())
    g.add("the task is still done", state.get("status") == "done", state.get("status"))
    return g.result()
