#!/usr/bin/env python3
"""Jira listener for the Shipwright driver. Stdlib only; uses the Jira CLI (`jira`) you already use, so it needs no extra token.

    jira_listener.py poll --once | loop [--every 60]   start runs for labelled tickets, relay approver comments as answers
    jira_listener.py notify                            read one driver notification line on stdin, comment it on the run's ticket
        (set SHIPWRIGHT_NOTIFY_CMD="python3 /path/to/jira_listener.py notify")

Environment (fails closed: with no approvers it does nothing):
    SHIPWRIGHT_JIRA_APPROVERS   comma list "Display Name=ShortName": only these people can start a run (as reporter or assignee) or answer
    SHIPWRIGHT_JIRA_LABEL       label that asks for a run (default: shipwright)
    SHIPWRIGHT_JIRA_PROJECT     project key to watch (default: the first approved ticket's project is not guessed; required)
    SHIPWRIGHT_JIRA_CWD         working directory for started runs (default: current directory)

Trigger: an open ticket with the label, whose reporter or assignee is an approver. Checkpoint: posted as a comment starting with `[shipwright <run id>]`.
Answer: an approver's comment created AFTER the checkpoint comment and not starting with `[shipwright`, recorded verbatim under their short name."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "scripts"))
import swdriver as drv  # noqa: E402
import sw  # noqa: E402

MARK = "[shipwright %s]"
MAX_BODY = 6000


def approvers() -> dict:
    out = {}
    for part in os.environ.get("SHIPWRIGHT_JIRA_APPROVERS", "").split(","):
        name, _, short = part.strip().partition("=")
        if name and short:
            out[name.strip()] = short.strip()
    return out


def _state_file() -> Path:
    return drv.home() / "jira_state.json"


def _state() -> dict:
    return drv._read(_state_file(), {}) or {}


def _save(st: dict) -> None:
    _state_file().parent.mkdir(parents=True, exist_ok=True)
    _state_file().write_text(json.dumps(st))


def jira(args: list, run=subprocess.run, timeout: int = 60) -> str:
    r = run(["jira"] + args, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise ValueError("jira %s failed: %s" % (" ".join(args[:3]), (r.stderr or r.stdout).strip()[:200]))
    return r.stdout


def open_labelled(project: str, label: str, run=subprocess.run) -> list:
    out = jira(["issue", "list", "-p", project, "-q", 'labels = "%s" AND statusCategory != Done' % label, "--plain", "--no-headers", "--columns", "key"], run)
    return [l.strip() for l in out.splitlines() if sw.KEY_RE.match(l.strip())]


def view(key: str, run=subprocess.run) -> dict:
    return json.loads(jira(["issue", "view", key, "--raw"], run))


def _person(field) -> str:
    return ((field or {}).get("displayName") or "").strip()


def comment(key: str, text: str, run=subprocess.run) -> None:
    jira(["issue", "comment", "add", key, text[:MAX_BODY]], run)


def relay_checkpoint(run_meta: dict, run=subprocess.run) -> dict:
    j, cp = run_meta.get("jira") or {}, run_meta.get("checkpoint") or {}
    if not j or not cp:
        return run_meta
    text = "%s Needs you: %s (%s)\n\n%s\n\nReply with a comment in your own words. Your comment is recorded under your name." % (MARK % run_meta["id"], cp.get("title"), cp.get("kind"), cp.get("body", ""))
    comment(j["key"], text, run)
    run_meta["jira"]["awaiting_at"] = time.time()
    drv.save_meta(run_meta)
    return run_meta


def notify_line(line: str, run=subprocess.run) -> None:
    m = re.search(r"\] (\d{8}-\d{6}-[0-9a-f]{4}): (.*)$", line.strip())
    if not m:
        return
    meta = drv.load(m.group(1))
    if meta.get("jira"):
        if meta["status"] == "awaiting_human":
            relay_checkpoint(meta, run)
        else:
            comment(meta["jira"]["key"], "%s %s" % (MARK % meta["id"], m.group(2)), run)


def _iso(ts: str) -> float:
    from datetime import datetime

    return datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").timestamp() if ts else 0.0


def poll_once(run=subprocess.run, background: bool = True) -> list:
    who = approvers()
    project = os.environ.get("SHIPWRIGHT_JIRA_PROJECT", "")
    label = os.environ.get("SHIPWRIGHT_JIRA_LABEL", "shipwright")
    if not who or not project:
        return []  # fail closed
    acted, st = [], _state()
    started = st.setdefault("started", {})
    for key in open_labelled(project, label, run):
        if key in started:
            continue
        raw = view(key, run)
        f = raw.get("fields") or {}
        owner = [n for n in (_person(f.get("reporter")), _person(f.get("assignee"))) if n in who]
        if not owner:
            continue  # nobody approved is attached to this ticket: never start work from it
        meta = drv.start("Deliver %s (requested through Jira by %s). Follow the delivery flow for this ticket." % (key, who[owner[0]]),
                         os.environ.get("SHIPWRIGHT_JIRA_CWD") or os.getcwd(), foreground=not background, extra={"jira": {"key": key}})
        started[key] = meta["id"]
        comment(key, "%s Started. I will comment here when I need you." % (MARK % meta["id"]), run)
        acted.append("start %s %s" % (key, meta["id"]))
    _save(st)
    for f in sorted(drv.runs_dir().glob("*/meta.json")) if drv.runs_dir().exists() else []:
        meta = drv._read(f)
        if not meta or meta.get("status") != "awaiting_human" or not (meta.get("jira") or {}).get("awaiting_at"):
            continue
        j = meta["jira"]
        comments = ((view(j["key"], run).get("fields") or {}).get("comment") or {}).get("comments", [])
        for c in sorted(comments, key=lambda c: c.get("created", "")):
            name, body = _person(c.get("author")), sw.adf_to_text(c.get("body")).strip() if isinstance(c.get("body"), dict) else str(c.get("body") or "").strip()
            if _iso(c.get("created", "")) <= j["awaiting_at"] or name not in who or body.startswith("[shipwright"):
                continue
            os.environ["SHIPWRIGHT_APPROVERS"] = ",".join(who.values())
            drv.answer(meta["id"], who[name], body, foreground=not background)
            acted.append("answer %s by %s" % (meta["id"], who[name]))
            break
    return acted


def main(argv: list) -> int:
    a = argv[1:]
    try:
        if a[:1] == ["notify"]:
            notify_line(sys.stdin.read())
            return 0
        if a[:1] == ["poll"]:
            if "--once" in a:
                print("acted: %s" % (", ".join(poll_once()) or "nothing"))
                return 0
            every = int(a[a.index("--every") + 1]) if "--every" in a else 60
            while True:
                try:
                    poll_once()
                except (ValueError, OSError) as e:
                    print("poll failed: %s" % e, file=sys.stderr)
                time.sleep(every)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
