"""Constants and helpers shared by the plugin CLI modules (sw.py, ticket.py, checks.py, profiles.py). Stdlib only."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path


JIRA_KEY_RE = re.compile(r"^[A-Z][A-Z0-9]{1,9}-\d{1,7}$")
# the id of a report pasted as text: it is no ticket, so it is named for the problem, a short lowercase description of at least three words
# (never a Jira-shaped key). Its branch is shipwright/<id> and its folders under the Shipwright home carry the same name.
LOCAL_KEY_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+){2,}$")
KEY_RE = re.compile(JIRA_KEY_RE.pattern[:-1] + "|" + LOCAL_KEY_RE.pattern[1:])


def is_local_key(key: str) -> bool:
    return bool(LOCAL_KEY_RE.match(key or ""))


def slug(text: str, words: int = 6, limit: int = 40) -> str:
    """A short branch-name slug of a report's summary: lowercase words joined by '-', at most `words` words and `limit` characters."""
    return "-".join(re.findall(r"[a-z0-9]+", (text or "").lower())[:words])[:limit].strip("-")


def local_id(summary: str, taken=()) -> str:
    """The id of a pasted report: the slug of its summary, padded to three words, and numbered (-2, -3 ...) when that id is already used."""
    parts = [w for w in slug(summary).split("-") if w] or ["pasted"]
    parts += ["report", "text"][:max(0, 3 - len(parts))]
    base = "-".join(parts)
    out, n = base, 1
    while out in taken:
        n += 1
        out = "%s-%d" % (base[:40 - len(str(n)) - 1].strip("-"), n)
    return out


def _shipwright_home(home_dir=None) -> Path:
    return Path(home_dir or os.environ.get("SHIPWRIGHT_HOME") or Path.home() / ".shipwright")


def item_jira(it) -> str:
    """The Jira ticket a breakdown item delivers: its one key in `tickets` (a list of keys), or "" when it carries none or several."""
    keys = []
    for k in (it or {}).get("tickets") or []:
        k = str(k).strip().upper()
        if JIRA_KEY_RE.match(k) and k not in keys:
            keys.append(k)
    return keys[0] if len(keys) == 1 else ""


def branch_for(key: str, item: str = "", home_dir=None, jira: str = "", title: str = "") -> str:
    """The branch of a task: shipwright/KEY for a Jira ticket; for a stacked breakdown item shipwright/<JIRA-KEY> when it delivers exactly one
    ticket (the repo's PR title and branch rules want a Jira key), else shipwright/<short-description> taken from its title; and
    shipwright/<id> for a report pasted as text, whose id is already a short description."""
    if item and jira and JIRA_KEY_RE.match(jira):
        return "shipwright/%s" % jira
    if item and slug(title):
        return "shipwright/%s" % slug(title)
    if item:
        return "shipwright/%s-%s" % (key, item)
    return "shipwright/%s" % key


def key_of_branch(branch: str, home_dir=None) -> str:
    """The key a shipwright/ branch belongs to, or "": a branch that starts with a Jira key, or the branch of a pasted report (named by its id)."""
    m = re.match(r"shipwright/([A-Za-z][A-Za-z0-9]*-\d+)", branch or "")
    if m:
        return m.group(1)
    name = (branch or "")[len("shipwright/"):] if (branch or "").startswith("shipwright/") else ""
    if is_local_key(name) and any((_shipwright_home(home_dir) / d / name).exists() for d in ("triage", "tasks", "investigations")):
        return name
    return ""


MAX_VERIFIER_ROUNDS = 2

# One list of the decisions a person keeps, for the checklist (`step block --ask`) and the task (`task default`/`need-human`). The checklist used
# personal-data/production and the task privacy/prod for the same two (audit 2026-11-18, defect 4): both spellings are accepted, one is stored.
ASK_CLASSES = ("auth", "schema", "prompts", "privacy", "prod", "deploy", "merge", "product")
ASK_ALIASES = {"personal-data": "privacy", "personal_data": "privacy", "pii": "privacy", "production": "prod"}


def ask_class(name: str) -> str:
    """The stored name of an ask class (an alias becomes its class); anything else comes back unchanged, for the caller to refuse."""
    n = (name or "").strip().lower()
    return ASK_ALIASES.get(n, n)


HOW_SURE = {1: "said so", 2: "pointed at the line", 3: "showed the bad case cannot happen", 4: "ran it", 5: "reproduced it in the running app"}


VERDICTS = ("reproduced", "not_reproduced", "cannot_reproduce", "not_a_bug", "needs_data")


REPRO_STATUS = ("reproduced", "not_reproduced", "blocked", "not_attempted")


CONFIDENCE = ("high", "medium", "low")


SECRET_WORDS = ("password", "passwd", "secret", "token", "apikey")


NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


def home() -> Path:
    return Path(os.environ.get("SHIPWRIGHT_HOME") or Path.home() / ".shipwright")
