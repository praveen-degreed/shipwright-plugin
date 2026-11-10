"""A standing authorization: the person says once, in their own words, what Shipwright may do without asking each time. Stdlib only.

    shipwright authorize set --by NAME --text "their words" [--classes bug,feature] [--repos A,B|all] [--actions approve-plan,draft-pr]
    shipwright authorize show | revoke --by NAME

Scope is explicit and narrow: which kinds of task, which repos, which actions. It never covers merging, deploying, pushing to a protected branch, or a task that
raises a stop condition (see `allows`). It is stored with who said it, when, and their exact words, and can be revoked at any time."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from common import home

KINDS = ("bug", "feature")                     # a ticket of type task or story is a feature here; epics are never covered
ACTIONS = ("approve-plan", "draft-pr", "approve-review")
DEFAULT_ACTIONS = ("approve-plan", "draft-pr")   # approving a review is only ever given by naming it: --actions approve-review
NEVER = "merge, deploy and push to a protected branch are never covered"


def _file() -> Path:
    return home() / "standing-authorization.json"


def load() -> dict:
    try:
        return json.loads(_file().read_text())
    except (OSError, ValueError):
        return {}


def set_auth(by: str, text: str, classes: list = None, repos: list = None, actions: list = None) -> dict:
    classes, actions = classes or ["bug"], actions or list(DEFAULT_ACTIONS)
    repos = repos or ["all"]
    if not by.strip() or not text.strip():
        raise ValueError("a standing authorization needs --by NAME (the person) and --text (their own words)")
    if any(c not in KINDS for c in classes):
        raise ValueError("--classes: %s" % ", ".join(KINDS))
    if any(a not in ACTIONS for a in actions):
        raise ValueError("--actions: %s (%s)" % (", ".join(ACTIONS), NEVER))
    if any(r != "all" and not re.fullmatch(r"[A-Za-z0-9._-]+", r) for r in repos):
        raise ValueError("--repos: repo names, or all")
    auth = {"by": by, "text": text, "at": int(time.time()), "classes": classes, "repos": repos, "actions": actions, "never": NEVER}
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(auth, indent=2))
    return auth


def revoke(by: str) -> bool:
    if not by.strip():
        raise ValueError("revoke needs --by NAME")
    f = _file()
    if not f.exists():
        return False
    f.unlink()
    return True


def allows(action: str, kind: str, repo: str, route_class: str = "", blocking: int = 0, confidence: str = "") -> tuple:
    """(ok, reason). A stop condition always hands back to the person, whatever the authorization says."""
    a = load()
    if not a:
        return False, "no standing authorization (the person has not given one: shipwright authorize set)"
    if action not in a.get("actions", []):
        return False, "the standing authorization does not cover %s" % action
    if kind not in a.get("classes", []):
        return False, "the standing authorization covers %s, not a %s" % (", ".join(a.get("classes", [])) or "nothing", kind)
    if "all" not in a.get("repos", []) and repo not in a.get("repos", []):
        return False, "the standing authorization does not cover the repo %s" % repo
    if blocking:
        return False, "the plan has %d blocking question(s) only a person can answer (a product, privacy or authorization decision, or something the code cannot show)" % blocking
    if route_class == "high-risk":
        return False, "the route is high-risk (a security, privacy or contract signal): a person approves it"
    if confidence == "low":
        return False, "the cause is only low confidence: a person decides how to go on"
    return True, "%s, under the standing authorization of %s" % (action, a["by"])


def allows_review_approval(repo: str) -> bool:
    """True when the person named `approve-review` in their standing authorization and the repo is in its scope."""
    a = load()
    return "approve-review" in a.get("actions", []) and ("all" in a.get("repos", []) or repo in a.get("repos", []))


def who(action: str = "") -> str:
    a = load()
    return "%s (standing authorization, %s)" % (a.get("by", "?"), time.strftime("%Y-%m-%d", time.localtime(a.get("at", 0)))) if a else ""
