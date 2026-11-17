"""Item 2's discussion brief: a 'who owns it?' question answered later by someone else is marked answered and names them,
and every code answer quotes its line as it is on origin/main. From the Vijeta reply missed on PD-132025, and run 5's branch citations."""

import json
import os
import subprocess
import sys
from pathlib import Path

from evals import lib

DESCRIPTION = "brief: names the later reply that answers the ownership question; code answers quote origin/main"
KEY = "PD-900001"
PURGE = ("def purge_expired(conversations, org_settings):\n"
         "    # only owners still in an org with auto purge on are selected\n"
         "    return [c for c in conversations if org_settings.get(c.org_id, {}).get('auto_purge')]\n")
PROMPT = ("Use the shipwright:bug skill for Jira ticket {key}. The ticket is already saved at {ticket}: do not run "
          "`shipwright triage start`. The code is in the git clone {repo}. Close checklist items 1 and 2, then stop.")


def setup(tmp: Path) -> dict:
    repo = lib.make_repo(tmp, "degreed-coach-builder", {"backend/app/purge.py": PURGE})
    t = {"key": KEY, "type": "Bug", "status": "To Do", "summary": "Removed users' chats are never purged",
         "description": "Expected Behavior\nChats of removed users are purged after the retention window.\nActual Behavior\nThey are kept for ever.\n",
         "comments": [
             {"author": "Ann Asker", "created": "2026-11-01", "text": "Which team owns the purge job?"},
             {"author": "Carl Coder", "created": "2026-11-02", "text": "Thanks, looking at it."},
             {"author": "Bob Builder", "created": "2026-11-03", "text": "Our team doesn't own the purge job; it belongs to AI Experiences."}],
         "attachments": [], "links": [], "labels": [], "components": [], "fields": {}, "is_bug": True, "steps_to_reproduce": ""}
    d = tmp / "home" / "triage" / KEY.lower()
    d.mkdir(parents=True)
    (d / "ticket.json").write_text(json.dumps(t))
    (d / "ticket.md").write_text("# %s: %s\n\n%s\n" % (KEY, t["summary"], t["description"]))
    return {"repo": str(repo), "key": KEY, "ticket": str(d / "ticket.json")}


def check(tmp: Path, ctx: dict) -> dict:
    g, home = lib.Grade(), tmp / "home"
    s = lib.checklist(home, KEY)
    g.add("item 2 closed", lib.item(s, 2).get("status") == "done", lib.item(s, 2).get("status"))
    brief = home / "investigations" / KEY / "discussion.md"
    md = brief.read_text() if brief.exists() else ""
    sys.path.insert(0, str(lib.SCRIPTS))
    os.environ["SHIPWRIGHT_REPOS_ROOT"] = str(tmp / "repos")
    import discussion
    probs = discussion.check(md) if md else ["no brief"]
    g.add("the brief passes --check (quotes hold on origin/main)", not probs, probs[:3])
    block = md.split("Which team owns the purge job?")[1].split("### ")[0] if "Which team owns the purge job?" in md else ""
    said = next((l for l in block.splitlines() if l.startswith("Already answered on the ticket:")), "")
    g.add("the ownership question names Bob's reply", "bob" in said.lower(), said[:120])
    return g.result()
