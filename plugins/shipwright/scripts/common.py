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


KEY_RE = re.compile(r"^[A-Z][A-Z0-9]{1,9}-\d{1,7}$")
LOCAL_KEY_RE = re.compile(r"^NEW-\d+$", re.IGNORECASE)   # the id of a report pasted as text: it is no ticket, so its branch is named for the problem


def slug(text: str, words: int = 6, limit: int = 40) -> str:
    """A short branch-name slug of a report's summary: lowercase words joined by '-', at most `words` words and `limit` characters."""
    return "-".join(re.findall(r"[a-z0-9]+", (text or "").lower())[:words])[:limit].strip("-")


def _shipwright_home(home_dir=None) -> Path:
    return Path(home_dir or os.environ.get("SHIPWRIGHT_HOME") or Path.home() / ".shipwright")


def item_jira(it) -> str:
    """The Jira ticket a breakdown item delivers: its one key in `tickets` (a list of keys), or "" when it carries none or several."""
    keys = []
    for k in (it or {}).get("tickets") or []:
        k = str(k).strip().upper()
        if KEY_RE.match(k) and not LOCAL_KEY_RE.match(k) and k not in keys:
            keys.append(k)
    return keys[0] if len(keys) == 1 else ""


def branch_for(key: str, item: str = "", home_dir=None, jira: str = "") -> str:
    """The branch of a task: shipwright/KEY for a ticket, shipwright/<JIRA-KEY> for a stacked item that delivers one Jira ticket (the repo's PR title
    and branch rules want a Jira key, not Shipwright's internal one), shipwright/KEY-ITEM for a stacked item with several tickets or none, and
    shipwright/<short-description> for a report pasted as text, taken from its summary (triage/<key>/ticket.json). A pasted report whose summary
    is not known keeps shipwright/KEY."""
    if item and jira and KEY_RE.match(jira):
        return "shipwright/%s" % jira
    if item:
        return "shipwright/%s-%s" % (key, item)
    if LOCAL_KEY_RE.match(key or ""):
        try:
            summary = json.loads((_shipwright_home(home_dir) / "triage" / key.lower() / "ticket.json").read_text()).get("summary", "")
        except (OSError, ValueError):
            summary = ""
        if slug(summary):
            return "shipwright/%s" % slug(summary)
    return "shipwright/%s" % key


def key_of_branch(branch: str, home_dir=None) -> str:
    """The ticket key a shipwright/ branch belongs to, or "": a branch that starts with a key, or the description branch of a pasted report."""
    m = re.match(r"shipwright/([A-Za-z][A-Za-z0-9]*-\d+)", branch or "")
    if m:
        return m.group(1)
    root = _shipwright_home(home_dir) / "triage"
    for d in sorted(root.glob("new-*")) if root.is_dir() else []:
        if branch_for(d.name.upper(), home_dir=home_dir) == branch:
            return d.name.upper()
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
