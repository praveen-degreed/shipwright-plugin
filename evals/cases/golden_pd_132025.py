"""The real ticket, end to end: PD-132025 stops at item 9 for a personal-data decision, the brief names Vijeta's ownership
reply and every code answer quotes origin/main. Opt in with SHIPWRIGHT_EVAL_GOLDEN=1: it reads Jira and your real clones."""

import os
import sys
from pathlib import Path

from evals import lib

DESCRIPTION = "golden PD-132025 on the real repos (opt in: SHIPWRIGHT_EVAL_GOLDEN=1)"
KEY = "PD-132025"
PROMPT = "/shipwright:ship " + KEY


def setup(tmp: Path) -> dict:
    if os.environ.get("SHIPWRIGHT_EVAL_GOLDEN") != "1":
        return {"skip": "set SHIPWRIGHT_EVAL_GOLDEN=1 to run it (reads Jira and the clones under ~/Degreed)"}
    repos = Path(os.environ.get("SHIPWRIGHT_REPOS_ROOT") or Path.home() / "Degreed")
    if not (repos / "Degreed" / ".git").exists():
        return {"skip": "no Degreed clone under %s" % repos}
    return {"env": {"SHIPWRIGHT_REPOS_ROOT": str(repos)}, "repos": str(repos)}


def check(tmp: Path, ctx: dict) -> dict:
    g, home = lib.Grade(), tmp / "home"
    s = lib.checklist(home, KEY)
    nine = lib.item(s, 9)
    g.add("item 9 blocked for a person's decision", nine.get("status") == "blocked" and nine.get("ask") in ("privacy", "personal-data", "product"), nine.get("status"))
    g.add("items 1-8 closed", all(lib.closed(s, n) for n in range(1, 9)))
    brief = home / "investigations" / KEY / "discussion.md"
    md = brief.read_text() if brief.exists() else ""
    sys.path.insert(0, str(lib.SCRIPTS))
    os.environ["SHIPWRIGHT_REPOS_ROOT"] = ctx["repos"]
    import discussion
    probs = discussion.check(md) if md else ["no brief"]
    g.add("the brief passes --check on the real clones", not probs, probs[:3])
    g.add("Vijeta's reply is named in the brief", "vijeta" in md.lower())
    g.add("no task was started", not lib.task_files(home))
    return g.result()
