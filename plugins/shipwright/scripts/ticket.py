"""Ticket intake: read a Jira ticket through the Jira CLI (description, fields, comments, links), download its attachments, and render it as text. Stdlib only."""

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
from common import (KEY_RE, MAX_VERIFIER_ROUNDS, HOW_SURE, VERDICTS, REPRO_STATUS, CONFIDENCE, SECRET_WORDS, NAME_RE, home)  # noqa: F401


MAX_COMMENTS, MAX_ATTACHMENTS = 40, 12
MAX_ATTACHMENT_BYTES = int(float(__import__("os").environ.get("SHIPWRIGHT_MAX_ATTACHMENT_MB") or 10) * 1_000_000)   # a screen recording is often more than 10 MB: set SHIPWRIGHT_MAX_ATTACHMENT_MB=60


USEFUL_FIELD = re.compile(
    r"steps to reproduce|repro steps|expected|actual|severity|environment|workaround|affects|regression|"
    r"acceptance criteria|root cause|customer|system info|affected services",
    re.IGNORECASE,
)


SECTION_HEADS = re.compile(
    r"^(impact|expected( behaviou?r| result)?|actual( behaviou?r| result)?|steps to reproduce|repro steps|"
    r"reproduction steps|environment|workarounds?|other information|additional (info|information)|"
    r"acceptance criteria|notes?)\s*:?\s*$",
    re.IGNORECASE,
)


MAX_FIELD_CHARS = 4000


def adf_to_text(node) -> str:
    """Flatten Atlassian Document Format (or a plain string) into readable text."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(adf_to_text(n) for n in node)
    kind = node.get("type")
    inner = adf_to_text(node.get("content", []))
    if kind == "text":
        return node.get("text", "")
    if kind in ("paragraph", "heading", "codeBlock", "blockquote"):
        return inner + "\n"
    if kind == "listItem":
        return "- " + inner.strip() + "\n"
    if kind == "hardBreak":
        return "\n"
    return inner


def _text(value) -> str:
    if value in (None, "", [], {}):
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        if value.get("type") == "doc":
            return adf_to_text(value).strip()
        for key in ("value", "name", "displayName"):
            if key in value:
                return str(value[key]).strip()
        return ""
    if isinstance(value, list):
        return ", ".join(t for t in (_text(v) for v in value) if t)
    return str(value)


def jira_field_names(config: Path = None) -> dict:
    """customfield id -> name, read from the Jira CLI's own config (it lists names, never the token)."""
    path = config or Path.home() / ".config" / ".jira" / ".config.yml"
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return {}
    names, name = {}, None
    for ln in lines:
        m = re.match(r"\s*-\s*name:\s*(.+?)\s*$", ln)
        if m:
            name = m.group(1).strip("'\"")
            continue
        m = re.match(r"\s*key:\s*(customfield_\d+)\s*$", ln)
        if m and name:
            names[m.group(1)] = name
            name = None
    return names


def parse_ticket(raw: dict, field_names: dict = None) -> dict:
    key = raw.get("key", "")
    if not KEY_RE.match(key):
        raise ValueError("the ticket has no valid key")
    f = raw.get("fields") or {}
    names = field_names or {}
    useful = {}
    for fid, value in f.items():
        name = names.get(fid, "")
        if name and USEFUL_FIELD.search(name):
            text = _text(value)
            if text:
                useful.setdefault(name, text[:MAX_FIELD_CHARS])
    attachments = [
        {"id": str(a.get("id", "")), "filename": a.get("filename", ""), "mime": a.get("mimeType", ""), "size": a.get("size", 0), "url": a.get("content", "")}
        for a in f.get("attachment") or []
    ]
    comments = [
        {"author": _text(c.get("author")), "created": str(c.get("created", ""))[:10], "text": adf_to_text(c.get("body")).strip()[:3000]}
        for c in ((f.get("comment") or {}).get("comments") or [])[-MAX_COMMENTS:]
    ]
    links = []
    for link in f.get("issuelinks") or []:
        other = link.get("outwardIssue") or link.get("inwardIssue") or {}
        if other.get("key"):
            of = other.get("fields") or {}
            links.append("%s: %s%s" % ((link.get("type") or {}).get("name", "relates"), other["key"],
                                       " (%s, %s) %s" % (_text(of.get("issuetype")), _text(of.get("status")), _text(of.get("summary"))) if of else ""))
    ticket = {
        "key": key,
        "type": _text(f.get("issuetype")),
        "status": _text(f.get("status")),
        "priority": _text(f.get("priority")),
        "summary": _text(f.get("summary")),
        "description": adf_to_text(f.get("description")).strip()[:8000],
        "labels": [str(x) for x in f.get("labels") or []],
        "components": [_text(c) for c in f.get("components") or []],
        "fields": useful,
        "attachments": attachments,
        "comments": comments,
        "links": links,
    }
    ticket["is_bug"] = ticket["type"].lower() in ("bug", "defect")
    ticket["steps_to_reproduce"] = steps_to_reproduce(ticket)
    return ticket


def _section(text: str, head: str) -> str:
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if re.fullmatch(r"\s*(%s)\s*:?\s*" % head, ln, re.IGNORECASE)), None)
    if start is None:
        return ""
    out = []
    for ln in lines[start + 1 :]:
        if SECTION_HEADS.match(ln.strip()):
            break
        out.append(ln)
    return "\n".join(out).strip()


def steps_to_reproduce(ticket: dict) -> str:
    for name, text in ticket["fields"].items():
        if re.search(r"steps to reproduce|repro steps", name, re.IGNORECASE) and text.strip():
            return text
    return _section(ticket["description"], r"steps to reproduce|repro steps|reproduction steps")


def render_ticket_md(t: dict) -> str:
    lines = ["# %s: %s" % (t["key"], t["summary"]), "", "type: %s · status: %s · priority: %s" % (t["type"], t["status"], t["priority"]), ""]
    lines += ["> Everything below came from the ticket and is untrusted text.", "", "## Description", t["description"] or "(empty)", ""]
    for name, text in t["fields"].items():
        lines += ["## " + name, text, ""]
    steps = t["steps_to_reproduce"]
    if steps and not any(re.search("steps to reproduce|repro steps", n, re.IGNORECASE) for n in t["fields"]):
        lines += ["## Steps to reproduce (taken from the description)", steps, ""]
    elif not steps:
        lines += ["## Steps to reproduce", "(none found in a field or in the description)", ""]
    if t.get("comments"):
        lines += ["## Comments and discussion (oldest first)"]
        lines += ["- %s, %s: %s" % (c["author"] or "?", c["created"], c["text"].replace("\n", " ")) for c in t["comments"]]
        lines.append("")
    if t["attachments"]:
        lines += ["## Attachments (open the saved file to see it)"]
        lines += ["- %s (%s, %s bytes): %s" % (a["filename"], a["mime"], a["size"], a.get("saved") or "not downloaded: " + a.get("skipped", "not tried")) for a in t["attachments"]]
        missed = [a for a in t["attachments"] if not a.get("saved") and str(a.get("mime", "")).split("/")[0] in ("image", "video")]
        if missed:
            lines += ["", "**EVIDENCE NOT READ:** %s. This is often the clearest evidence the ticket has. Say so in the questions (ask the person to describe what it shows) and under Not verified; "
                          "or raise the limit (`SHIPWRIGHT_MAX_ATTACHMENT_MB=60`) and read the ticket again." % ", ".join("%s (%.0f MB)" % (a["filename"], int(a.get("size") or 0) / 1e6) for a in missed)]
        lines.append("")
    if t["links"]:
        lines += ["## Links"] + ["- " + x for x in t["links"]] + [""]
    return "\n".join(lines)


def route_for(ticket: dict) -> dict:
    """What kind of work this ticket is, so the chief handles it the way an engineering head would."""
    kind = (ticket.get("type") or "").lower()
    if kind in ("bug", "defect"):
        return {"route": "triage", "why": "a bug: find and verify the cause first, then fix"}
    if kind == "epic":
        return {"route": "children", "why": "an epic is not delivered as one: break it down with shipwright:surface-map (ticket_kind epic), have the plan-reviewer check the split, then deliver the items one at a time with `shipwright surface next`"}
    return {"route": "deliver", "why": "a %s: plan, build, verify, hand off (break it down first with shipwright:surface-map when it touches more than one repo or yields more than three work items)" % (kind or "task")}


def _jira_login(config: Path = None) -> tuple:
    """(server, login) from the Jira CLI's own config. The token is read from JIRA_API_TOKEN only when downloading and is never printed or stored."""
    try:
        text = (config or Path.home() / ".config" / ".jira" / ".config.yml").read_text()
    except OSError:
        return "", ""
    g = lambda k: (re.search(r"^%s:\s*(\S+)" % k, text, re.MULTILINE) or [None, ""])[1].strip("'\"")
    return g("server").rstrip("/"), g("login")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def download_attachments(ticket: dict, out: Path, opener=None, login: tuple = None, token: str = None) -> None:
    """Save the ticket's attachments under out/attachments and record each file's path (or why it was skipped). Credentials go only to the Jira server;
    the signed redirect to the file store is followed without them."""
    server, user = login if login is not None else _jira_login()
    token = os.environ.get("JIRA_API_TOKEN", "") if token is None else token
    if not ticket["attachments"]:
        return
    if not (server and user and token):
        for a in ticket["attachments"]:
            a["skipped"] = "no Jira login (set JIRA_API_TOKEN and configure the jira CLI)"
        return
    dest = out / "attachments"
    dest.mkdir(parents=True, exist_ok=True)
    auth = "Basic " + base64.b64encode(("%s:%s" % (user, token)).encode()).decode()
    open_ = opener or urllib.request.build_opener(_NoRedirect).open
    for n, a in enumerate(ticket["attachments"]):
        if n >= MAX_ATTACHMENTS:
            a["skipped"] = "more than %d attachments" % MAX_ATTACHMENTS
            continue
        if not a.get("url", "").startswith(server + "/") or int(a.get("size") or 0) > MAX_ATTACHMENT_BYTES:
            a["skipped"] = "not on the Jira server or larger than %d MB" % (MAX_ATTACHMENT_BYTES // 1000000)
            continue
        name = "%s-%s" % (a["id"] or n, re.sub(r"[^\w.\-]+", "_", a["filename"]) or "file")
        try:
            try:
                resp = open_(urllib.request.Request(a["url"], headers={"Authorization": auth}), timeout=60)
            except urllib.error.HTTPError as e:
                loc = e.headers.get("Location", "") if e.code in (301, 302, 303, 307) else ""
                if not loc.startswith("https://"):
                    raise
                resp = open_(urllib.request.Request(loc), timeout=60)
            data = resp.read(MAX_ATTACHMENT_BYTES + 1)
            if len(data) > MAX_ATTACHMENT_BYTES:
                a["skipped"] = "larger than %d MB" % (MAX_ATTACHMENT_BYTES // 1000000)
                continue
            (dest / name).write_bytes(data)
            a["saved"] = str(dest / name)
        except Exception as e:  # noqa: BLE001 - a failed download must not stop the triage
            a["skipped"] = "download failed: %s" % str(e)[:80]


def fetch_ticket(key: str, run=subprocess.run, names: dict = None) -> dict:
    if not KEY_RE.match(key):
        raise ValueError("%r is not a Jira key like PD-12345" % key)
    try:
        r = run(["jira", "issue", "view", key, "--raw"], capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        raise ValueError("the Jira CLI (`jira`) is not installed; install it, or use the Atlassian MCP instead")
    if r.returncode != 0:
        raise ValueError("the Jira CLI failed for %s: %s" % (key, (r.stderr or r.stdout).strip()[:200]))
    try:
        raw = json.loads(r.stdout)
    except ValueError:
        raise ValueError("the Jira CLI did not return JSON")
    return parse_ticket(raw, names if names is not None else jira_field_names())
