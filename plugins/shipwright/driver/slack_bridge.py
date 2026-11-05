#!/usr/bin/env python3
"""Slack bridge for the Shipwright driver. Stdlib only; polls the Slack Web API (no websocket, no public URL needed).

    slack_bridge.py poll --once | loop [--every 15]   start runs from messages, relay replies as answers
    slack_bridge.py notify                            read one driver notification line on stdin, post it in the run's thread
        (set SHIPWRIGHT_NOTIFY_CMD="python3 /path/to/slack_bridge.py notify")

Environment (all required; with no approvers the bridge does nothing, so it fails closed):
    SLACK_BOT_TOKEN            bot token with chat:write and channels:history (groups:history for a private channel)
    SHIPWRIGHT_SLACK_CHANNEL   channel id to watch and post in
    SHIPWRIGHT_SLACK_APPROVERS comma list Uxxxx=Name; only these people can start a run or answer a checkpoint
    SHIPWRIGHT_SLACK_CWD       working directory for started runs (default: current directory)

Trigger: an approver's message that starts with `ship ` starts a run; that message becomes the run's thread (one thread per task).
Answer: an approver's reply in the thread, posted AFTER the checkpoint message, is recorded verbatim under their name and resumes the run."""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import swdriver as drv  # noqa: E402

MAX_BODY = 2800


def _http(url: str, data: bytes, token: str) -> dict:
    req = urllib.request.Request(url, data=data, headers={"Authorization": "Bearer " + token, "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def api(method: str, params: dict, http=None) -> dict:
    token = os.environ.get("SLACK_BOT_TOKEN", "")
    if not token:
        raise ValueError("SLACK_BOT_TOKEN is not set")
    out = (http or _http)("https://slack.com/api/" + method, urllib.parse.urlencode(params).encode(), token)
    if not out.get("ok"):
        raise ValueError("Slack %s failed: %s" % (method, out.get("error", "unknown")))
    return out


def approvers() -> dict:
    out = {}
    for part in os.environ.get("SHIPWRIGHT_SLACK_APPROVERS", "").split(","):
        uid, _, name = part.strip().partition("=")
        if uid and name:
            out[uid] = name
    return out


def _state_file() -> Path:
    return drv.home() / "slack_state.json"


def _state() -> dict:
    return drv._read(_state_file(), {}) or {}


def _save_state(st: dict) -> None:
    _state_file().parent.mkdir(parents=True, exist_ok=True)
    _state_file().write_text(json.dumps(st))


def post(channel: str, text: str, thread_ts: str = None, http=None) -> str:
    params = {"channel": channel, "text": text}
    if thread_ts:
        params["thread_ts"] = thread_ts
    return api("chat.postMessage", params, http)["ts"]


def relay_checkpoint(run: dict, http=None) -> dict:
    """Post a run's checkpoint in its thread and remember where, so only later replies count as the answer."""
    slack, cp = run.get("slack") or {}, run.get("checkpoint") or {}
    if not slack or not cp:
        return run
    body = (cp.get("body") or "")[:MAX_BODY]
    text = "*%s* needs you: _%s_ (%s)\n%s\n\nReply in this thread in your own words; your reply is recorded under your name." % (run["id"], cp.get("title"), cp.get("kind"), body)
    run["slack"]["awaiting_ts"] = post(slack["channel"], text, slack["thread_ts"], http)
    drv.save_meta(run)
    return run


def notify_line(line: str, http=None) -> None:
    m = re.search(r"\] (\d{8}-\d{6}-[0-9a-f]{4}): (.*)$", line.strip())
    if not m:
        return
    run = drv.load(m.group(1))
    if run.get("slack"):
        if run["status"] == "awaiting_human":
            relay_checkpoint(run, http)
        else:
            post(run["slack"]["channel"], "*%s* %s" % (run["id"], m.group(2)), run["slack"]["thread_ts"], http)


def poll_once(http=None, background: bool = True) -> list:
    chan, who = os.environ.get("SHIPWRIGHT_SLACK_CHANNEL", ""), approvers()
    if not chan or not who:
        return []  # fail closed: nobody is allowed
    acted = []
    st = _state()
    # 1. triggers: new messages from approvers that start with "ship "
    oldest = st.get("cursor") or str(time.time())
    hist = api("conversations.history", {"channel": chan, "oldest": oldest, "limit": 50}, http).get("messages", [])
    newest = oldest
    for msg in sorted(hist, key=lambda m: float(m["ts"])):
        newest = max(newest, msg["ts"], key=float)
        if msg.get("thread_ts") and msg["thread_ts"] != msg["ts"]:
            continue
        text = (msg.get("text") or "").strip()
        if msg.get("user") in who and text.lower().startswith("ship "):
            task = text[5:].strip()
            run = drv.start(task + "\n(Requested in Slack by %s.)" % who[msg["user"]], os.environ.get("SHIPWRIGHT_SLACK_CWD") or os.getcwd(),
                            foreground=not background, extra={"slack": {"channel": chan, "thread_ts": msg["ts"]}})
            post(chan, "Started run *%s*. I will post here when it needs you." % run["id"], msg["ts"], http)
            acted.append("start " + run["id"])
    st["cursor"] = newest
    _save_state(st)
    # 2. answers: replies in a waiting run's thread, newer than the checkpoint message
    for f in sorted(drv.runs_dir().glob("*/meta.json")) if drv.runs_dir().exists() else []:
        run = drv._read(f)
        if not run or run.get("status") != "awaiting_human" or not (run.get("slack") or {}).get("awaiting_ts"):
            continue
        sl = run["slack"]
        replies = api("conversations.replies", {"channel": sl["channel"], "ts": sl["thread_ts"], "oldest": sl["awaiting_ts"], "limit": 50}, http).get("messages", [])
        for msg in sorted(replies, key=lambda m: float(m["ts"])):
            if float(msg["ts"]) <= float(sl["awaiting_ts"]) or msg.get("user") not in who or msg.get("bot_id"):
                continue
            os.environ["SHIPWRIGHT_APPROVERS"] = ",".join(who.values())
            drv.answer(run["id"], who[msg["user"]], msg.get("text", ""), foreground=not background)
            acted.append("answer " + run["id"] + " by " + who[msg["user"]])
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
            every = int(a[a.index("--every") + 1]) if "--every" in a else 15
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
