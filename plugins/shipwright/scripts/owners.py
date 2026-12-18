#!/usr/bin/env python3
"""Who owns the work before it is built. Standard library only.

Twice an item of a run duplicated a teammate's open PR (2026-12), and the check came after the code was written. `check` reads, before an item or a ticket is built:
the ticket's assignee (saved by `shipwright triage start`), and the open PRs that name the ticket or touch the same files (`gh pr list`). It returns plain reasons; `task init`
refuses with them unless the person said to go on: `shipwright owner allow KEY --by NAME --words TEXT`. The allowance is the person's own words, never a default."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KEY_RE, home  # noqa: E402


def _file(key: str) -> Path:
    if not KEY_RE.match(key or ""):
        raise ValueError("needs a ticket key such as PD-123")
    return home() / "owners" / ("%s.json" % key)


def allowed(key: str) -> dict:
    try:
        return json.loads(_file(key).read_text())
    except (OSError, ValueError):
        return {}


def allow(key: str, by: str, words: str) -> dict:
    """Record that the person said to go on although someone else owns the ticket or has an open PR for it."""
    by, words = (by or "").strip(), " ".join((words or "").split())
    if not by or len(words) < 4:
        raise ValueError("owner allow KEY --by NAME --words TEXT: the person's own words saying to go on (who they are, and why it is theirs to take)")
    rec = {"by": by, "words": words, "at": int(time.time())}
    f = _file(key)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(rec, indent=1))
    return rec


def _me(names=None) -> tuple:
    if names is not None:
        return tuple(x.lower() for x in names)
    try:
        import ticket
        return tuple(x.lower() for x in ticket.my_names())
    except Exception:  # noqa: BLE001
        return ()


def _gh_json(cmd: list, run, cwd=None):
    try:
        r = run(cmd, capture_output=True, text=True, timeout=45, **({"cwd": cwd} if cwd else {}))
        rows = json.loads(r.stdout or "[]") if r.returncode == 0 else []
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    return rows if isinstance(rows, list) else []


def _pr_line(x: dict, why: str) -> str:
    return "PR #%s by %s (%s%s): %s" % (x.get("number"), (x.get("author") or {}).get("login", "?"), "draft, " if x.get("isDraft") else "", x.get("url", ""), why)


def check(key: str, paths=(), run=subprocess.run, saved=None, me=None, cwd=None) -> list:
    """Reasons someone else owns KEY's work, [] when nobody does or the person said to go on. `paths` are the files the work will change (the item's surfaces or the task's scope)."""
    if allowed(key):
        return []
    names = _me(me)
    out = []
    if saved is None:
        try:
            import ticket
            saved = ticket.saved_ticket(key)
        except Exception:  # noqa: BLE001
            saved = None
    if saved:
        who = (saved.get("assignee") or "").strip()
        if who and saved.get("assignee_is_me") is False:
            out.append("%s is assigned to %s, not to you" % (key, who))
    if os.environ.get("SHIPWRIGHT_GH_ORG", "degreed") == "" and run is subprocess.run:
        return out                                                    # GitHub is not searched (tests, offline runs)
    word = re.compile(r"(?<![\w])%s(?![\w])" % re.escape(key), re.I)
    mine = set(paths or ())
    seen = set()
    rows = _gh_json(["gh", "pr", "list", "--state", "open", "--search", key, "--limit", "30", "--json", "number,title,url,author,isDraft,headRefName"], run, cwd)
    rows += _gh_json(["gh", "pr", "list", "--state", "open", "--limit", "100", "--json", "number,title,url,author,isDraft,headRefName,files"], run, cwd) if mine else []
    for x in rows:
        if not isinstance(x, dict) or x.get("number") in seen:
            continue
        login = ((x.get("author") or {}).get("login") or "").lower()
        if login and login in names:
            continue
        files = {f.get("path") for f in x.get("files") or [] if isinstance(f, dict)}
        if word.search(x.get("title") or "") or word.search(x.get("headRefName") or ""):
            seen.add(x.get("number"))
            out.append(_pr_line(x, "names %s" % key))
        elif mine & files:
            seen.add(x.get("number"))
            out.append(_pr_line(x, "touches the same files (%s)" % ", ".join(sorted(mine & files)[:3])))
    return out


def message(key: str, reasons: list) -> str:
    return ("%s is not yours to build yet:\n- %s\nStop and tell the person. If they say to go on, record their words and start again: "
            "`shipwright owner allow %s --by NAME --words \"...\"`" % (key, "\n- ".join(reasons), key))
