#!/usr/bin/env python3
"""The plugin's own CLI (stdlib only, Python 3.9+): ticket intake through the Jira CLI, the triage report checker, and
test-user profiles. No install step, no network except what the `jira` command itself does.

    shipwright triage start KEY [--out DIR]       read a ticket (read-only) into ticket.md / ticket.json
    shipwright triage check REPORT.json [--root repo=path ...]   verify a triage report; exit 1 lists what to fix
    shipwright profile add|list|use|remove ...    remember which test user/environment to use (never a secret)
    shipwright stack where|ls|status|up|down|rm       a full local environment through the ai_native `local-stack` tool (needs a named human; shared remote database)
    shipwright epic init|status|approve|next|set KEY   an epic's children, order and per-child state (the program view)
    shipwright task init [--ui] [--research]|needs-research|research|skip-research|triage|approve|repro-test|gates|review|pr-update|figma|design-check|plan-review|surfaces|blast-radius|mark-ui|access|skip-verify|criteria-check|ux-review|fix-round|handoff|done|pr|show   per-worktree task state the hooks enforce
    shipwright research check REPORT.json         verify a feature research report (sources, validation, recommendation)
    shipwright checkpoint --kind questions|plan|pr|blocked|access --title T --body-file F   hand a decision to the human (driver runs: the run stops here)
    shipwright pack check|status PACK.json         a cited repo knowledge pack (symbols verified near the cited line); status shows staleness
    shipwright surface check FILE.json            a ticket's surfaces, work items and open questions, citations verified
    shipwright conform [--base REF]               check the branch's added lines against the repo's cited rules (an automatic gate)
    shipwright design-compare --expected F --actual B   Figma values against browser-computed values within a stated tolerance
    shipwright playbook check|show                the repo's gates, experts and rules, each cited to a file and line
    shipwright lesson add|list                    short lessons from failures and corrections, read at session start
    shipwright delivery init|status|contract|done   one ticket across several repos, one repo task each
    shipwright route --kind K --text TICKET.md    the decision layer: which steps this ticket needs (also: task init --route FILE, task route --escalate CLASS --reason T)
    shipwright bench cases|score|run              judge the investigation on merged fixes it was not tuned on (cases and score are free; run costs money)
    shipwright capabilities [--match KEY|FILE] [--local]   the agents and skills each repo carries in its own .claude, found at run time, matched to a ticket
    shipwright scout KEY|--ticket FILE            a deterministic first pass over the checkouts: ranked files, lines, history, routes (no model calls)
    shipwright checkout NAME|search TERM, lookup release|history|before ..., proposal check FILE   autonomous investigation: read-only checkouts, lookups, the proposal checker
    shipwright trace routes|find ...              the hops a request takes across the repos (UI call, .NET action, route constant, Python route), found by path
    shipwright repos                              where the Degreed repos are on this machine

State lives in $SHIPWRIGHT_HOME (default ~/.shipwright)."""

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
MAX_COMMENTS, MAX_ATTACHMENTS, MAX_ATTACHMENT_BYTES = 40, 12, 10_000_000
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
MAX_VERIFIER_ROUNDS = 2
HOW_SURE = {1: "said so", 2: "pointed at the line", 3: "showed the bad case cannot happen", 4: "ran it", 5: "reproduced it in the running app"}
VERDICTS = ("reproduced", "not_reproduced", "cannot_reproduce", "not_a_bug", "needs_data")
REPRO_STATUS = ("reproduced", "not_reproduced", "blocked", "not_attempted")
CONFIDENCE = ("high", "medium", "low")
SECRET_WORDS = ("password", "passwd", "secret", "token", "apikey")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


def home() -> Path:
    return Path(os.environ.get("SHIPWRIGHT_HOME") or Path.home() / ".shipwright")


# ------------------------------------------------------------------ ticket intake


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
        return {"route": "program", "why": "an epic: read its children, check they are ready, order them, deliver each as its own task"}
    return {"route": "deliver", "why": "a %s: plan, build, verify, hand off (decompose it first if it is too big for one delivery)" % (kind or "task")}


def _blockers(raw: dict) -> list:
    """Keys of issues that block this one (Jira link 'is blocked by')."""
    out = []
    for link in (raw.get("fields") or {}).get("issuelinks") or []:
        if link.get("inwardIssue") and "blocked" in ((link.get("type") or {}).get("inward") or "").lower():
            out.append(link["inwardIssue"]["key"])
    return out


def fetch_children(key: str, run=subprocess.run) -> list:
    """The epic's children from the Jira CLI (read-only), each with the issues that block it."""
    project = key.split("-")[0]
    r = run(["jira", "issue", "list", "-p", project, "-q", "parent = %s" % key, "--plain", "--no-headers", "--columns", "key,type,status,summary"],
            capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise ValueError("the Jira CLI could not list the children of %s: %s" % (key, (r.stderr or r.stdout).strip()[:200]))
    kids = []
    for line in r.stdout.splitlines():
        cols = [c.strip() for c in line.split("\t") if c.strip()]
        if len(cols) >= 4 and KEY_RE.match(cols[0]):
            kids.append({"key": cols[0], "type": cols[1], "jira_status": cols[2], "summary": cols[3], "blocked_by": [], "state": "planned", "run_id": "", "pr": ""})
    for k in kids:
        rr = run(["jira", "issue", "view", k["key"], "--raw"], capture_output=True, text=True, timeout=60)
        try:
            k["blocked_by"] = _blockers(json.loads(rr.stdout))
        except ValueError:
            k["blocked_by"] = []
    return kids


def epics_dir() -> Path:
    return home() / "epics"


def epic_file(key: str) -> Path:
    return epics_dir() / key.lower() / "epic.json"


def epic_ready(epic: dict) -> list:
    """Approved children not yet started whose blockers inside the epic are done (blockers outside it are the human's concern)."""
    by = {c["key"]: c for c in epic["children"]}
    return [c["key"] for c in epic["children"]
            if c.get("approved") and c["state"] == "planned" and all(by[b]["state"] == "done" for b in c["blocked_by"] if b in by)]


def _epic_cmd(a: list) -> int:
    sub, key = (a[1] if len(a) > 1 else ""), (a[2] if len(a) > 2 else "")
    if not KEY_RE.match(key):
        raise ValueError("epic init|status|approve|next|set KEY ...")
    f = epic_file(key)
    if sub == "init":
        t = fetch_ticket(key)
        if t["type"].lower() != "epic":
            raise ValueError("%s is a %s, not an epic: deliver it directly" % (key, t["type"]))
        kids = fetch_children(key)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"key": key, "summary": t["summary"], "children": kids, "approved_by": ""}, indent=2))
        print("%s: %s\n%d children" % (key, t["summary"], len(kids)))
        sub = "status"
    if not f.is_file():
        print("no epic record: shipwright epic init %s" % key, file=sys.stderr)
        return 1
    epic = json.loads(f.read_text())
    if sub == "approve":
        by = _arg(a, "--by")
        inc = [x for x in (_arg(a, "--include", "") or "").split(",") if x]
        if not by or not inc:
            raise ValueError("approving scope is the human's call: --by NAME --include KEY,KEY,... (or --include all)")
        for c in epic["children"]:
            c["approved"] = inc == ["all"] or c["key"] in inc
        epic["approved_by"] = by
    elif sub == "set":
        child = a[3] if len(a) > 3 else ""
        c = next((x for x in epic["children"] if x["key"] == child), None)
        if not c:
            raise ValueError("%s is not a child of %s" % (child, key))
        st = _arg(a, "--state")
        if st:
            if st not in ("planned", "running", "awaiting_human", "done", "blocked", "skipped"):
                raise ValueError("--state planned|running|awaiting_human|done|blocked|skipped")
            c["state"] = st
        c["run_id"] = _arg(a, "--run", c["run_id"])
        c["pr"] = _arg(a, "--pr", c["pr"])
    elif sub == "next":
        print("\n".join(epic_ready(epic)) or "none ready")
        return 0
    elif sub != "status":
        raise ValueError("epic init|status|approve|next|set KEY ...")
    f.write_text(json.dumps(epic, indent=2))
    for c in epic["children"]:
        print("%-12s %-15s %s%s  %s" % (c["key"], c["state"], "approved " if c.get("approved") else "         ", ("after " + ",".join(c["blocked_by"])) if c["blocked_by"] else "", c["summary"][:70]))
    print("scope approved by: %s · ready now: %s" % (epic["approved_by"] or "nobody yet", ", ".join(epic_ready(epic)) or "none"))
    return 0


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


# ------------------------------------------------------------------ the triage report


def _safe_rel(path: str) -> bool:
    p = path.replace("\\", "/")
    return bool(p) and not p.startswith("/") and ".." not in p.split("/") and "\x00" not in p


def _check_ref(ref: dict, roots: dict, where: str) -> list:
    path, repo, line = ref.get("path", ""), ref.get("repo", ""), ref.get("line")
    label = "%s: %s%s%s" % (where, repo + ":" if repo else "", path, ":%s" % line if line else "")
    if not isinstance(path, str) or not _safe_rel(path):
        return ["%s is not a safe relative path" % label]
    root = roots.get(repo)
    if root is None:
        return ["%s: no checkout for repo %r to verify against" % (label, repo)]
    target = (Path(root) / path)
    try:
        inside = target.resolve().is_relative_to(Path(root).resolve()) if hasattr(Path, "is_relative_to") else str(target.resolve()).startswith(str(Path(root).resolve()))
    except OSError:
        inside = False
    if not inside or not target.is_file():
        return ["%s does not exist" % label]
    if line:
        try:
            n = len(target.read_text("utf8", "replace").splitlines())
        except OSError:
            return ["%s cannot be read" % label]
        if line > n:
            return ["%s is past the end of the file (%d lines)" % (label, n)]
    quote = ref.get("quote")
    if isinstance(quote, str) and quote.strip():              # optional: the exact words of the cited line; a line that does not say it is a wrong citation
        lines = target.read_text("utf8", "replace").splitlines()
        window = lines[max(0, (line or 1) - 4):(line or 0) + 3] if line else lines
        if " ".join(quote.split()) not in " ".join(" ".join(window).split()):
            return ["%s: the quote is not at the cited line (within 3 lines): \"%s\"" % (label, quote.strip()[:60])]
    return []


def lint_report(r: dict, roots: dict) -> list:
    """Everything that stops a triage report from being accepted. Empty means it may go to the human."""
    p = []
    if not isinstance(r, dict):
        return ["the report must be a JSON object"]
    for field in ("ticket", "verdict", "summary"):
        if not r.get(field):
            p.append("missing %r" % field)
    if r.get("verdict") not in VERDICTS:
        p.append("verdict must be one of %s" % ", ".join(VERDICTS))
    confidence = r.get("confidence", "low")
    if confidence not in CONFIDENCE:
        p.append("confidence must be high, medium or low")
    claims = r.get("claims") or []
    for i, c in enumerate(claims):
        hs = c.get("how_sure")
        if not isinstance(hs, int) or not 1 <= hs <= 5:
            p.append("claim %d: how_sure must be 1 to 5" % i)
            continue
        if not c.get("text"):
            p.append("claim %d has no text" % i)
        if hs >= 2 and not c.get("evidence"):
            p.append("claim %d says '%s' but cites no evidence" % (i, HOW_SURE[hs]))
        for ref in c.get("evidence") or []:
            p += _check_ref(ref, roots, "claim %d" % i)
    objections = r.get("objections") or []
    for j, o in enumerate(objections):
        if not isinstance(o.get("claim"), int) or o["claim"] >= len(claims) or o["claim"] < 0:
            p.append("objection %d refers to claim %s, which does not exist" % (j, o.get("claim")))
        for ref in o.get("evidence") or []:
            p += _check_ref(ref, roots, "objection %d" % j)
    rounds = r.get("verifier_rounds", 0)
    if not isinstance(rounds, int) or rounds < 0 or rounds > MAX_VERIFIER_ROUNDS:
        p.append("verifier_rounds must be 0 to %d" % MAX_VERIFIER_ROUNDS)
    open_objections = [o for o in objections if not o.get("resolved") and o.get("evidence")]
    if confidence == "high":
        if not claims or any(isinstance(c.get("how_sure"), int) and c["how_sure"] < 3 for c in claims):
            p.append("confidence is high but a claim is only 'said so' or 'pointed at the line', or there are none")
        if open_objections:
            p.append("confidence is high with an unresolved objection that has evidence")
    repro = r.get("reproduction") or {}
    status = repro.get("status", "not_attempted")
    if status not in REPRO_STATUS:
        p.append("reproduction.status must be one of %s" % ", ".join(REPRO_STATUS))
    verdict = r.get("verdict")
    if verdict == "reproduced" and (status != "reproduced" or not repro.get("evidence")):
        p.append("verdict is reproduced but the reproduction has no 'reproduced' status with evidence")
    if verdict == "not_reproduced" and status not in ("not_reproduced", "blocked"):
        p.append("verdict is not_reproduced but no reproduction attempt says so")
    if verdict not in ("not_a_bug", "needs_data") and r.get("root_cause") and not r.get("competing_explanations"):
        p.append("a root cause is claimed with no competing explanation considered")
    questions = r.get("questions") or []
    unanswered = [q for q in questions if not (q.get("answer") or "").strip()]
    if unanswered and verdict != "needs_data":
        p.append("%d question(s) are unanswered: record the answer, or 'I don't know'" % len(unanswered))
    if any((q.get("answer") or "").strip() and not q.get("answered_by") for q in questions):
        p.append("an answer has no named person: answers are the human's own, never the agent's")
    return p


KINDS = ("existing", "open_source", "paid", "build")


def lint_research(r: dict, roots: dict) -> list:
    """A feature research report: what the code already offers, outside options, how each was validated, a recommendation."""
    p = []
    if not isinstance(r, dict):
        return ["the report must be a JSON object"]
    for f in ("ticket", "summary"):
        if not r.get(f):
            p.append("missing %r" % f)
    current = r.get("current") or []
    if not current:
        p.append("'current' is empty: say what the code already offers, with file and line, before looking outside")
    for i, c in enumerate(current):
        if not c.get("what"):
            p.append("current %d has no 'what'" % i)
        p += _check_ref(c, roots, "current %d" % i)
    cands = r.get("candidates") or []
    names = set()
    if len(cands) < 2:
        p.append("compare at least two candidates (existing code, open source, paid, or build)")
    for i, c in enumerate(cands):
        where = "candidate %d" % i
        if not c.get("name"):
            p.append("%s has no name" % where)
        names.add(c.get("name"))
        if c.get("kind") not in KINDS:
            p.append("%s: kind must be one of %s" % (where, ", ".join(KINDS)))
        if c.get("kind") in ("open_source", "paid"):
            if not str(c.get("source", "")).startswith("https://"):
                p.append("%s: needs an https source (docs, registry or vendor page)" % where)
            if not c.get("license_or_price"):
                p.append("%s: needs the license (open source) or the price (paid), as the source states it" % where)
            if not c.get("version_or_release"):
                p.append("%s: needs the version or last release date" % where)
        for f in ("fit", "risks"):
            if not c.get(f):
                p.append("%s: missing %r" % (where, f))
        if c.get("notes") and not Path(os.path.expanduser(str(c["notes"]))).is_file():
            p.append("%s: notes file %s does not exist" % (where, c["notes"]))
        v = c.get("validation") or {}
        if v.get("method") not in ("docs", "spike", "trial", "code_read"):
            p.append("%s: validation.method must be docs, spike, trial or code_read" % where)
        if not isinstance(v.get("how_sure"), int) or not 1 <= v["how_sure"] <= 5:
            p.append("%s: validation.how_sure must be 1 to 5" % where)
        elif v["how_sure"] >= 3 and v.get("method") == "docs" and v["how_sure"] > 3:
            p.append("%s: reading docs alone cannot be above 3; run a spike or trial" % where)
    rec = r.get("recommendation") or {}
    if rec.get("choice") not in names:
        p.append("recommendation.choice must name one of the candidates")
    if not rec.get("reason"):
        p.append("recommendation has no reason")
    chosen = next((c for c in cands if c.get("name") == rec.get("choice")), {})
    if chosen.get("kind") in ("open_source", "paid") and rec.get("needs_human_approval") is not True:
        p.append("a new dependency or paid service must set recommendation.needs_human_approval to true")
    if chosen.get("kind") == "paid" and not rec.get("cost_note"):
        p.append("a paid option needs a cost_note (what it costs and who would pay)")
    if isinstance(chosen.get("validation", {}).get("how_sure"), int) and chosen["validation"]["how_sure"] < 3 and not rec.get("unvalidated_flag"):
        p.append("the recommended option is validated below level 3; validate it or set unvalidated_flag")
    if not r.get("not_checked"):
        p.append("list what was not checked (even if short)")
    return p


PLAYBOOK_LISTS = ("gates", "ci_only", "experts", "rules", "never")


def lint_playbook(pb: dict, root) -> list:
    """A repo playbook: gates, experts and rules, each tied to a real file and line in that repo."""
    p = []
    if not isinstance(pb, dict):
        return ["the playbook must be a JSON object"]
    repo = pb.get("repo")
    if not repo:
        return ["missing 'repo'"]
    if not pb.get("base_branch"):
        p.append("missing 'base_branch'")
    if pb.get("pr_title_pattern"):
        try:
            re.compile(pb["pr_title_pattern"])
        except re.error as e:
            p.append("pr_title_pattern is not a valid regex: %s" % e)
    roots = {repo: root}
    for kind in PLAYBOOK_LISTS:
        for i, item in enumerate(pb.get(kind) or []):
            where = "%s %d" % (kind, i)
            if kind == "gates":
                if not item.get("name") or not item.get("cmd"):
                    p.append("%s needs a name and a cmd" % where)
                elif re.search(r"(password|passwd|api_?key|token|secret)\s*[=:]|bearer\s+\S|://[^/\s]*:[^/\s@]*@", item["cmd"], re.IGNORECASE):
                    p.append("%s: a command must not carry credentials" % where)
                elif re.search(r"\b(push|publish|deploy|merge)\b", item["cmd"]):
                    p.append("%s: a gate must not push, publish, deploy or merge" % where)
            elif not (item.get("rule") or item.get("name")):
                p.append("%s has no text" % where)
            src = item.get("source") or {}
            if not src.get("path"):
                p.append("%s cites no source" % where)
            else:
                p += _check_ref({"repo": repo, "path": src["path"], "line": src.get("line")}, roots, where)
    for i, c in enumerate(pb.get("conformance") or []):
        w = "conformance %d" % i
        if not c.get("name") or not (c.get("forbid") or (c.get("trigger") and c.get("require"))):
            p.append("%s needs a name and either forbid, or trigger plus require" % w)
        for key in ("forbid", "trigger", "require"):
            if c.get(key):
                try:
                    re.compile(c[key])
                except re.error as e:
                    p.append("%s: %s is not a valid regex: %s" % (w, key, e))
        src = c.get("source") or {}
        if not src.get("path"):
            p.append("%s cites no source rule" % w)
        else:
            p += _check_ref({"repo": repo, "path": src["path"], "line": src.get("line")}, roots, w)
            if not src.get("quote"):
                p.append("%s: the cited rule needs a `quote` (a few words that appear at the cited line)" % w)
            elif src.get("line") and not _symbol_near(root, src["path"], src["line"], src["quote"], span=1):
                p.append("%s: the quote %r is not at %s:%s (the line moved, or the rule is not there)" % (w, src["quote"], src["path"], src["line"]))
    le = pb.get("local_env")
    if le is not None:
        for k in ("provider", "source", "up", "needs", "cautions"):
            if not le.get(k):
                p.append("local_env needs %r" % k)
        if le.get("source") and not str(le["source"]).startswith("https://"):
            p.append("local_env.source must start with an https URL")
        if any(w in json.dumps(le).lower() for w in ("ghp_", "xoxb-", "password=", "token=")):
            p.append("local_env must not carry a credential")
    for i, at in enumerate(pb.get("acceptance_tools") or []):
        if not (at.get("name") and at.get("use_when") and at.get("needs") and str(at.get("source", "")).startswith("https://")):
            p.append("acceptance_tools %d needs name, use_when, needs and an https source" % i)
    if not pb.get("gates"):
        p.append("no gates: a playbook with nothing to run locally is not useful (say why in ci_only)")
    bv = pb.get("browser_verify") or {}
    if bv.get("how") and (bv.get("source") or {}).get("path"):
        p += _check_ref({"repo": repo, "path": bv["source"]["path"], "line": bv["source"].get("line")}, roots, "browser_verify")
    return p


def playbook_warnings(pb: dict, root) -> list:
    """Soft check: a gate's command should appear within 3 lines of the line it cites. A miss is a warning, not a rejection
    (a command may be assembled from scripts), so a person looks at it."""
    out = []
    for i, g in enumerate(pb.get("gates") or []):
        src = g.get("source") or {}
        try:
            lines = (Path(root) / src["path"]).read_text("utf8", "replace").splitlines()
            near = " ".join(lines[max(0, src["line"] - 4): src["line"] + 3])
        except (OSError, KeyError, TypeError):
            continue
        words = (g.get("cmd") or "").split()[:2]
        if words and not all(w in near for w in words):
            out.append("gate %d (%s): %r is not near %s:%s" % (i, g.get("name"), " ".join(words), src.get("path"), src.get("line")))
    return out


def _symbol_near(root, path: str, line, symbol: str, span: int = 5) -> bool:
    try:
        lines = (Path(root) / path).read_text("utf8", "replace").splitlines()
        return symbol in " ".join(lines[max(0, int(line) - 1 - span): int(line) + span])
    except (OSError, TypeError, ValueError):
        return False


def lint_pack(pack: dict, root, roots_all: dict = None) -> list:
    """A repo knowledge pack: per area, public interface, invariants and side effects, each cited to file and line, with the
    symbol actually present near the line. Nothing inferred from file or directory names."""
    p = []
    if not isinstance(pack, dict):
        return ["the pack must be a JSON object"]
    repo = pack.get("repo")
    for f in ("repo", "commit", "area", "summary"):
        if not pack.get(f):
            p.append("missing %r" % f)
    roots = {repo: root}
    for i, c in enumerate(pack.get("contracts") or []):
        where = "contract %d (%s)" % (i, c.get("path", "?"))
        if not c.get("path"):
            p.append("%s has no path" % where)
        for kind in ("interface", "invariants", "side_effects"):
            items = c.get(kind)
            if not items:
                p.append("%s: %s is empty (write [{\"text\": \"None\"}] when the code has none)" % (where, kind))
                continue
            for j, it in enumerate(items):
                if it.get("text") == "None" and len(items) == 1:
                    # a "None" is a claim about the whole file: prove the whole file was read
                    try:
                        total = len((Path(root) / c.get("path", "")).read_text("utf8", "replace").splitlines())
                    except OSError:
                        total = None
                    if total is not None and (not isinstance(c.get("lines_read"), int) or c["lines_read"] < total):
                        p.append("%s: %s is None, but lines_read %s is less than the file's %d lines (read the whole file, then set lines_read)" % (where, kind, c.get("lines_read"), total))
                    continue
                cite = it.get("cite") or {}
                if not (it.get("symbol") or it.get("text")) or not cite.get("path"):
                    p.append("%s: %s %d needs a symbol or text and a cite" % (where, kind, j))
                    continue
                p += _check_ref({"repo": repo, "path": cite["path"], "line": cite.get("line")}, roots, "%s %s %d" % (where, kind, j))
                sym = it.get("symbol")
                if sym and cite.get("line") and not _symbol_near(root, cite["path"], cite["line"], sym):
                    p.append("%s: symbol %r is not near %s:%s" % (where, sym, cite["path"], cite["line"]))
                route = it.get("route")
                if route and cite.get("line"):
                    parts = str(route).split()
                    path_part = parts[-1] if parts else ""
                    if not path_part or not _symbol_near(root, cite["path"], cite["line"], path_part, span=6):
                        p.append("%s: route %r (its path %r) is not near %s:%s" % (where, route, path_part, cite["path"], cite["line"]))
    for i, x in enumerate(pack.get("cross_repo") or []):
        w = "cross_repo %d" % i
        cite = x.get("cite") or {}
        other = (roots_all or {}).get(x.get("repo"))
        if not x.get("repo") or not x.get("text") or not cite.get("path"):
            p.append("%s needs repo, text and a cite" % w)
        elif other is None:
            p.append("%s: no checkout for repo %r to verify against (say it was not read in not_read instead)" % (w, x.get("repo")))
        else:
            p += _check_ref({"repo": x["repo"], "path": cite["path"], "line": cite.get("line")}, {x["repo"]: other}, w)
    if not pack.get("contracts"):
        p.append("no contracts: map at least the area's public interface")
    return p


def pack_status(pack: dict, root, run=subprocess.run) -> list:
    """Cited files that changed since the commit the pack was made from: the pack is stale for those."""
    r = run(["git", "diff", "--name-only", "%s..HEAD" % pack.get("commit", "")], cwd=root, capture_output=True, text=True)
    if r.returncode != 0:
        return ["cannot compare with commit %s: %s" % (pack.get("commit"), (r.stderr or "").strip()[:100])]
    changed = set(r.stdout.split())
    cited = {c.get("path") for c in pack.get("contracts", [])}
    for c in pack.get("contracts", []):
        for kind in ("interface", "invariants", "side_effects"):
            cited |= {(it.get("cite") or {}).get("path") for it in c.get(kind, [])}
    return sorted(x for x in cited if x in changed)


SURFACE_LAYERS = ("fe", "api", "db", "test", "config", "docs", "infra")


def lint_surfaces(r: dict, roots: dict) -> list:
    """Ticket -> surfaces it changes, work items with dependencies, and open questions answered from code or handed to the human."""
    p = []
    if not isinstance(r, dict):
        return ["the file must be a JSON object"]
    for f in ("ticket", "summary"):
        if not r.get(f):
            p.append("missing %r" % f)
    surfaces = r.get("surfaces") or []
    if not surfaces:
        p.append("no surfaces: say what this ticket changes (or that it changes nothing in code)")
    for i, sf in enumerate(surfaces):
        w = "surface %d" % i
        if sf.get("layer") not in SURFACE_LAYERS:
            p.append("%s: layer must be one of %s" % (w, ", ".join(SURFACE_LAYERS)))
        if sf.get("change") not in ("modify", "create", "delete"):
            p.append("%s: change must be modify, create or delete" % w)
        root = roots.get(sf.get("repo"))
        if root is None or not _safe_rel(sf.get("path", "")):
            p.append("%s: needs a known repo and a safe relative path" % w)
            continue
        target = Path(root) / sf["path"]
        if sf.get("change") in ("modify", "delete") and not target.is_file():
            p.append("%s: %s %s does not exist (it is not an existing file: use create)" % (w, sf.get("change"), sf["path"]))
        if sf.get("change") == "create" and (target.exists() or not target.parent.exists()):
            p.append("%s: create %s, but it already exists or its folder does not" % (w, sf["path"]))
        if not sf.get("why"):
            p.append("%s has no reason" % w)
        if sf.get("change") != "create":
            p += _check_ref({"repo": sf.get("repo"), "path": (sf.get("cite") or {}).get("path", ""), "line": (sf.get("cite") or {}).get("line")}, roots, w + " cite")
    items = r.get("work_items") or []
    ids = [it.get("id") for it in items]
    if len(set(ids)) != len(ids) or not all(ids):
        p.append("work item ids must be present and unique")
    for it in items:
        for d in it.get("depends_on") or []:
            if d not in ids:
                p.append("work item %s depends on %s, which does not exist" % (it.get("id"), d))
        for n in it.get("surfaces") or []:
            if not isinstance(n, int) or not 0 <= n < len(surfaces):
                p.append("work item %s refers to surface %s, which does not exist" % (it.get("id"), n))
    state = {i: 0 for i in ids}

    def cyc(n):
        if state.get(n) == 1:
            return True
        if state.get(n) == 2 or n not in state:
            return False
        state[n] = 1
        dep = next((x for x in items if x.get("id") == n), {})
        if any(cyc(d) for d in dep.get("depends_on") or []):
            return True
        state[n] = 2
        return False

    if any(cyc(i) for i in ids):
        p.append("work items have a dependency cycle")
    for i, q in enumerate(r.get("open_questions") or []):
        w = "question %d" % i
        if not q.get("question"):
            p.append("%s has no text" % w)
        elif q.get("ask_human") is True:
            continue
        elif not (q.get("answer") and (q.get("cite") or {}).get("path")):
            p.append("%s is neither answered from code (answer plus cite) nor handed to the human (ask_human: true)" % w)
        else:
            p += _check_ref({"repo": q.get("repo"), "path": q["cite"]["path"], "line": q["cite"].get("line")}, roots, w + " cite")
    return p


def added_lines(root, base: str, run=subprocess.run) -> dict:
    """{file: {line_number: text}} for the lines this branch adds relative to `base` (git diff -U0)."""
    r = run(["git", "diff", "-U0", "--no-color", "%s...HEAD" % base], cwd=root, capture_output=True, text=True)
    out, cur, ln = {}, None, 0
    for line in r.stdout.splitlines():
        if line.startswith("+++ b/"):
            cur = line[6:]
            out.setdefault(cur, {})
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            ln = int(m.group(1)) if m else 0
        elif line.startswith("+") and not line.startswith("+++") and cur:
            out[cur][ln] = line[1:]
            ln += 1
    return out


def changed_files(root, base: str, run=subprocess.run) -> list:
    """Files this change touches: committed since `base`, modified in the working tree, and new but not yet added."""
    out = set()
    for cmd in (["git", "diff", "--name-only", "--diff-filter=d", "%s...HEAD" % base], ["git", "diff", "--name-only", "--diff-filter=d", "HEAD"],
                ["git", "ls-files", "--others", "--exclude-standard"]):
        r = run(cmd, cwd=root, capture_output=True, text=True)
        out.update(x for x in r.stdout.splitlines() if x and not x.startswith(".shipwright/"))
    return sorted(out)


def expand_changed(cmd: str, files: list):
    """Replace {changed:GLOB} with the changed files that match GLOB (shell-quoted). Returns (command, None) or (None, why) when a placeholder matches no file."""
    import fnmatch
    import shlex

    def one(m):
        pat = m.group(1).replace("**", "*")
        hit = [f for f in files if fnmatch.fnmatch(f, pat) or fnmatch.fnmatch(os.path.basename(f), pat)]
        if not hit:
            raise LookupError("no changed file matches %s" % m.group(1))
        return " ".join(shlex.quote(f) for f in hit)

    try:
        return re.sub(r"\{changed:([^}]+)\}", one, cmd), None
    except LookupError as e:
        return None, str(e)


def conformance_violations(pb: dict, root, base: str, run=subprocess.run) -> list:
    """Check the branch's added lines against the repo's cited, mechanical rules. Returns [(file, line, rule name, why, source)]."""
    found = []
    added = added_lines(root, base, run)
    for chk in pb.get("conformance") or []:
        marks, skip = chk.get("files") or [""], chk.get("exclude") or []
        for f, lines in added.items():
            if not any(m in f for m in marks) or any(x in f for x in skip):
                continue
            text = None
            for n, ln in lines.items():
                if chk.get("forbid") and re.search(chk["forbid"], ln):
                    found.append((f, n, chk["name"], chk.get("why", ""), chk.get("source")))
                if chk.get("trigger") and re.search(chk["trigger"], ln):
                    if text is None:
                        try:
                            text = (Path(root) / f).read_text("utf8", "replace").splitlines()
                        except OSError:
                            text = []
                    w = int(chk.get("window", 4))
                    span = text[max(0, n - 1 - (w if chk.get("look") != "after" else 0)): n + (w if chk.get("look") != "before" else 0)]
                    if chk.get("require") and not re.search(chk["require"], "\n".join(span)):
                        found.append((f, n, chk["name"], chk.get("why", ""), chk.get("source")))
    return found


def _num(v):
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*(px|rem|em|%)?\s*", str(v))
    return float(m.group(1)) if m else None


def _color(v):
    """A CSS color as (r, g, b, a) or None. Understands #rgb, #rrggbb, #rrggbbaa, rgb() and rgba()."""
    v = str(v).strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})", v)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), round(a, 3))
    m = re.fullmatch(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)", v)
    if m:
        a = m.group(4)
        a = (float(a[:-1]) / 100 if a.endswith("%") else float(a)) if a else 1.0
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)), round(a, 3))
    return None


def design_compare(expected: dict, actual: dict, tol_px: float = 1.0, tol_color: int = 0, tol_pixel_pct: float = None) -> dict:
    """Design (Figma values) against what the browser computed, per component and property, within a stated tolerance.
    This is the measurable meaning of 'matches the design': numbers and colours within tolerance, not a promise about every pixel."""
    results, missing = [], []
    got = {c.get("id"): c for c in (actual.get("components") or [])}
    for comp in expected.get("components") or []:
        cid = comp.get("id")
        act = got.get(cid)
        if act is None:
            missing.append(cid)
            continue
        for prop, want in (comp.get("props") or {}).items():
            have = (act.get("props") or {}).get(prop)
            row = {"component": cid, "property": prop, "expected": want, "actual": have, "tolerance": None}
            if have is None:
                row.update(ok=False, why="the browser reported no value for this property")
            elif _color(want) and _color(have):
                a, b = _color(want), _color(have)
                delta = max(abs(a[i] - b[i]) for i in range(3))
                row.update(tolerance=tol_color, delta=delta, ok=delta <= tol_color and abs(a[3] - b[3]) < 0.01)
            elif _num(want) is not None and _num(have) is not None:
                delta = abs(_num(want) - _num(have))
                row.update(tolerance=tol_px, delta=round(delta, 3), ok=delta <= tol_px)
            else:
                norm = lambda x: re.sub(r"\s+", " ", str(x).split(",")[0].strip().strip("\"'")).lower()  # noqa: E731
                row.update(ok=norm(want) == norm(have))
            results.append(row)
        if comp.get("max_pixel_diff_pct") is not None:
            have = act.get("pixel_diff_pct")
            ok = have is not None and have <= comp["max_pixel_diff_pct"]
            results.append({"component": cid, "property": "pixel_diff_pct", "expected": "<= %s" % comp["max_pixel_diff_pct"], "actual": have, "ok": ok})
    failed = [r for r in results if not r["ok"]]
    return {"tolerance": {"px": tol_px, "color_channel": tol_color}, "environment": actual.get("environment") or {}, "results": results,
            "missing_components": missing, "summary": {"checked": len(results), "failed": len(failed) + len(missing)}}


def playbook_for(repo_dir) -> dict:
    """The playbook shipped for the repo a directory belongs to (works from a worktree), or {}."""
    names = []
    try:
        url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=repo_dir, capture_output=True, text=True).stdout.strip()
        if url:
            names.append(url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git"))
        r = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=repo_dir, capture_output=True, text=True)
        common = Path(repo_dir, r.stdout.strip()).resolve()
        names.append(common.parent.name if common.name == ".git" else common.name.removesuffix(".git"))
    except (OSError, ValueError):
        pass
    for name in names:
        f = Path(__file__).resolve().parent.parent / "playbooks" / ("%s.json" % name)
        try:
            return json.loads(f.read_text())
        except (OSError, ValueError):
            continue
    return {}


def render_report_md(r: dict) -> str:
    def lst(items):
        return "\n".join("- " + i for i in items) or "- none"

    def refs(c):
        return "".join("\n    - `%s%s%s`" % (e.get("repo") + ":" if e.get("repo") else "", e.get("path", ""), ":%s" % e["line"] if e.get("line") else "") for e in c.get("evidence") or [])

    claims = "\n".join("- [%s] %s%s" % (HOW_SURE.get(c.get("how_sure"), "?"), c.get("text", ""), refs(c)) for c in r.get("claims") or []) or "- none"
    objs = "\n".join("- claim %s: %s (%s)" % (o.get("claim"), o.get("text", ""), "resolved" if o.get("resolved") else "OPEN") for o in r.get("objections") or []) or "- none"
    qa = "\n".join("- Q: %s\n  A (%s): %s" % (q.get("question", ""), q.get("answered_by") or "unanswered", q.get("answer") or "-") for q in r.get("questions") or []) or "- none"
    rp = r.get("reproduction") or {}
    return """# Triage: {ticket}

**Verdict:** {verdict} · **Confidence:** {conf}

{summary}

## Root cause
{root}

## Claims and how sure each is
{claims}

## Competing explanations
{comp}

## Independent verification ({rounds} round(s))
{objs}

## Questions asked, and the answers
{qa}

## Reproduction ({rs}, {surface})
Environment: {env}
{steps}
Evidence: {evidence}
{notes}

## Affected areas
{areas}

## Fix direction
{fix}

## Not checked
{nc}
""".format(
        ticket=r.get("ticket", ""), verdict=r.get("verdict", ""), conf=r.get("confidence", "low"), summary=r.get("summary", ""),
        root=r.get("root_cause") or "Not established.", claims=claims, comp=lst(r.get("competing_explanations") or []),
        rounds=r.get("verifier_rounds", 0), objs=objs, qa=qa, rs=rp.get("status", "not_attempted"), surface=rp.get("surface", "none"),
        env=rp.get("environment") or "n/a", steps=lst(rp.get("steps") or []), evidence=", ".join(rp.get("evidence") or []) or "none",
        notes=rp.get("notes", ""), areas=lst(r.get("affected_areas") or []), fix=r.get("fix_direction") or "Not proposed.",
        nc=lst(r.get("not_checked") or []),
    )


# ------------------------------------------------------------------ test-user profiles (who to sign in as, never a secret)


class ProfileError(Exception):
    pass


def _profiles_path() -> Path:
    return home() / "profiles.json"


def _read_profiles() -> dict:
    try:
        return json.loads(_profiles_path().read_text())
    except (OSError, ValueError):
        return {"default": None, "profiles": {}}


def _write_profiles(data: dict) -> None:
    _profiles_path().parent.mkdir(parents=True, exist_ok=True)
    _profiles_path().write_text(json.dumps(data, indent=2, sort_keys=True))


def add_profile(name, url, user, org="", session="", note="", make_default=False) -> None:
    if not NAME_RE.match(name):
        raise ProfileError("profile name must be lowercase letters, digits and dashes")
    if not url.startswith("https://"):
        raise ProfileError("the environment URL must be https")
    if not user.strip():
        raise ProfileError("a profile needs the user name to sign in as")
    if any(w in ("%s %s %s" % (user, note, session)).lower() for w in SECRET_WORDS):
        raise ProfileError("profiles hold no secrets: leave passwords and tokens out (sign in through the browser session)")
    if session and not re.match(r"^[A-Za-z0-9_-]+$", session):
        raise ProfileError("session names use letters, digits, dashes and underscores")
    data = _read_profiles()
    data["profiles"][name] = {"name": name, "url": url, "user": user, "org": org, "session": session, "note": note}
    if make_default or data.get("default") is None:
        data["default"] = name
    _write_profiles(data)


def list_profiles() -> list:
    data = _read_profiles()
    return [dict(v, default=(k == data.get("default"))) for k, v in sorted(data["profiles"].items())]


def use_profile(name) -> None:
    data = _read_profiles()
    if name not in data["profiles"]:
        raise ProfileError("no profile %r" % name)
    data["default"] = name
    _write_profiles(data)


def remove_profile(name) -> None:
    data = _read_profiles()
    if name not in data["profiles"]:
        raise ProfileError("no profile %r" % name)
    del data["profiles"][name]
    if data.get("default") == name:
        data["default"] = next(iter(sorted(data["profiles"])), None)
    _write_profiles(data)


# ------------------------------------------------------------------ repos on this machine

KNOWN_REPOS = ("fe-workspace", "Degreed", "degreed-coach-builder", "degreed-assistant")


def find_repos(root: Path = None) -> dict:
    base = root or Path(os.environ.get("SHIPWRIGHT_REPOS_ROOT") or Path.home() / "Degreed")
    return {n: str(base / n) for n in KNOWN_REPOS if (base / n / ".git").exists()}


# ------------------------------------------------------------------ command line


def _task_cmd(a: list) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import taskstate as ts
    import route as rt

    sub = a[1] if len(a) > 1 else ""
    if sub == "init" and (len(a) < 3 or not KEY_RE.match(a[2])):
        print("usage: shipwright task init KEY --kind bug|feature [--verify ui|api|full-stack|none] [--research] [--gate name=cmd ...]\n"
              "KEY is a ticket key like PD-12345 (a flag such as --help is not a key, and nothing was created)", file=sys.stderr)
        return 2 if len(a) >= 3 and a[2].startswith("-") else 1
    if sub == "init" and len(a) >= 3:
        kind = _arg(a, "--kind", "feature")
        if kind not in ("bug", "feature"):
            raise ValueError("--kind is bug or feature")
        scope = split_globs([x for i, x in enumerate(a) if i and a[i - 1] == "--scope"])
        gates = dict(x.split("=", 1) for i, x in enumerate(a) if i and a[i - 1] == "--gate" and "=" in x)
        pb = playbook_for(Path.cwd())
        if not gates and pb:
            gates = {g["name"]: g["cmd"] for g in pb.get("gates", []) if g.get("auto", "<" not in g["cmd"] and not g.get("affected_only"))}
        mode = _arg(a, "--verify") or ("ui" if "--ui" in a else (pb.get("verify_mode", "") if pb else ""))
        if mode not in ("", "ui", "api", "full-stack", "none"):
            raise ValueError("--verify ui|api|full-stack|none")
        if pb and pb.get("conformance") and "conformance" not in gates:
            gates["conformance"] = '"%s" "%s" conform' % (sys.executable, Path(__file__).resolve())
        rfile = _arg(a, "--route")
        route = None
        if rfile:
            route = rt.decide(kind, Path(rfile).read_text(), repos=[pb["repo"]] if pb else [])
            if route["class"] == "trivial-safe" and not _arg(a, "--verify") and "--ui" not in a:
                mode = "none"
        t = ts.new_task(a[2], kind, scope, gates, "--ui" in a, "--research" in a or bool(route and route["steps"]["research"]), mode)
        if route:
            t["route"] = route
            if route["tier"] == "small":
                t["tier"], t["tier_set_by"], t["tier_reason"] = "small", "router", "; ".join(route["reasons"])
            record_route_budget(a[2], route["budget_usd"])
            print(rt.summary(route))
        if pb:
            t["playbook"] = pb["repo"]
            t["pr_title_pattern"] = pb.get("pr_title_pattern", "")
        ts.save(Path.cwd(), t)
        print("task %s (%s) started in %s; scope %s; gates %s%s; end-to-end verification: %s" % (a[2], kind, Path.cwd(), scope or "any", sorted(gates) or "none", "; playbook %s" % pb["repo"] if pb else "; no playbook for this repo", ts.verify_mode(t) or "not required"))
        return 0
    root, t = ts.find_task(Path.cwd())
    if not t:
        print("no task here: shipwright task init KEY --kind bug|feature", file=sys.stderr)
        return 1
    if sub == "approve":
        by, text = _arg(a, "--by"), _arg(a, "--criteria")
        if not by or not text:
            raise ValueError("approve needs --by NAME (the human) and --criteria TEXT (their words)")
        if ts.verify_mode(t) and t.get("tier") != "small" and (t.get("plan_review") or {}).get("verdict") not in ("pass", "findings_addressed"):
            raise ValueError("the plan has not been through the plan-reviewer: run it before asking the human to approve")
        scope = split_globs([x for i, x in enumerate(a) if i and a[i - 1] == "--scope"])
        if ts.routed_small(t) and not ts.safe_scope(scope or t.get("scope") or []):
            raise ValueError("the router chose the light route because only test or docs files are involved: --scope must list only those paths. "
                             "If a production file must change, escalate: shipwright task route --escalate standard --reason TEXT")
        t["criteria"] = {"text": text, "approved_by": by}
        if scope:
            t["scope"] = scope
    elif sub == "research" and len(a) >= 3:
        try:
            rep = json.loads(Path(a[2]).read_text())
        except (OSError, ValueError) as e:
            raise ValueError("not a readable research report: %s" % e)
        if rep.get("ticket") != t["ticket"]:
            raise ValueError("the report is for %s, not this task (%s)" % (rep.get("ticket"), t["ticket"]))
        t["research"] = str(Path(a[2]).resolve())
    elif sub == "needs-research":
        t["research_needed"] = True
    elif sub == "skip-research":
        by, why = _arg(a, "--by"), _arg(a, "--reason")
        if not by or not why:
            raise ValueError("skipping research is the human's call: --by NAME --reason TEXT")
        t["research"] = "skipped by %s: %s" % (by, why)
    elif sub == "triage" and len(a) >= 3:
        try:
            rep = json.loads(Path(a[2]).read_text())
        except (OSError, ValueError) as e:
            raise ValueError("not a readable triage report: %s" % e)
        if rep.get("ticket") != t["ticket"] or not rep.get("verdict"):
            raise ValueError("the report is for %s with verdict %r, not this task (%s)" % (rep.get("ticket"), rep.get("verdict"), t["ticket"]))
        if rep["verdict"] == "needs_data":
            raise ValueError("verdict is needs_data: answer the open questions and reproduce first")
        t["triage"] = str(Path(a[2]).resolve())
    elif sub == "repro-test" and len(a) >= 3:
        if not (Path(root) / a[2]).exists():
            raise ValueError("no such test file: %s" % a[2])
        cmd = _arg(a, "--run")
        if cmd:
            r = subprocess.run(cmd, shell=True, cwd=root, capture_output=True, text=True)
            t["repro_exit"] = r.returncode
            if r.returncode == 0:
                ts.save(root, t)
                raise ValueError("the test passes before any fix, so it does not show the bug: the diagnosis or the test is wrong; back to triage")
        t["repro_test"] = a[2]
    elif sub == "fix-round":
        issue = _arg(a, "--issue")
        if not issue:
            raise ValueError("fix-round needs --issue TEXT")
        n = ts.next_fix_round(t, issue)
        ts.save(root, t)
        if n is None:
            print("ESCALATE: %r has used all %d fix rounds. Stop and report to the human what still fails and why." % (issue, ts.MAX_FIX_ROUNDS), file=sys.stderr)
            return 3
        print("fix round %d of %d for %r" % (n, ts.MAX_FIX_ROUNDS, issue))
        return 0
    elif sub == "handoff":
        note = _arg(a, "--note")
        if not note:
            raise ValueError("handoff needs --note TEXT")
        import datetime

        f = Path(root) / ".shipwright" / "handoff.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a") as fh:
            fh.write("- %s [%s] %s\n" % (datetime.date.today().isoformat(), ts.phase(t)[0], note))
        print("noted")
        return 0
    elif sub == "mark-ui":
        t["verify"] = "full-stack" if ts.verify_mode(t) == "api" else "ui"
    elif sub == "access":
        by, env_url = _arg(a, "--by"), _arg(a, "--env")
        if not by or not env_url:
            raise ValueError("access needs --by NAME (the human who arranged it) and --env URL (local or staging)")
        note = " ".join([_arg(a, "--profile", ""), _arg(a, "--note", ""), _arg(a, "--session", "")])
        if any(w in note.lower() for w in SECRET_WORDS) or re.search(r"(password|passwd|token|secret)\s*[=:]", note, re.IGNORECASE):
            raise ValueError("access records no credentials: name the profile or browser session, never a password or token")
        if "production" in env_url.lower() or re.search(r"(^|//)(www\.)?degreed\.com", env_url):
            raise ValueError("verification never runs against production")
        t["access"] = {"env": env_url, "profile": _arg(a, "--profile", ""), "session": _arg(a, "--session", ""), "confirmed_by": by, "note": _arg(a, "--note", "")}
    elif sub == "skip-verify":
        by, why = _arg(a, "--by"), _arg(a, "--reason")
        if not by or not why:
            raise ValueError("skipping end-to-end verification is the human's call: --by NAME --reason TEXT")
        t["verify"] = "skipped"
        t["verify_skipped"] = "%s: %s" % (by, why)
    elif sub == "figma":
        url = _arg(a, "--url", "")
        if not re.match(r"https://(www\.)?figma\.com/", url):
            raise ValueError("--url must be a figma.com link")
        t["figma"] = url
    elif sub == "design-check":
        f = _arg(a, "--file")
        try:
            rep = json.loads(Path(f).read_text())
        except (TypeError, OSError, ValueError):
            raise ValueError("--file must be the report written by `shipwright design-compare`")
        if rep.get("summary", {}).get("checked", 0) < 1:
            raise ValueError("the report checked nothing: measure at least one component against the design")
        if rep["summary"].get("failed", 1) != 0:
            raise ValueError("the design check has %s mismatch(es); fix them or have the human accept each difference" % rep["summary"]["failed"])
        env = rep.get("environment") or {}
        if not env.get("viewport") or not env.get("url"):
            raise ValueError("the report must record the environment: viewport and url the browser measured")
        if "production" in str(env["url"]).lower() or re.search(r"(^|//)(www\.)?degreed\.com", str(env["url"])):
            raise ValueError("verification never runs against production")
        t["design_check"] = {"file": f, "checked": rep["summary"]["checked"], "tolerance": rep.get("tolerance")}
    elif sub == "route":
        if not t.get("route"):
            raise ValueError("this task has no route: start it with --route TICKET.md")
        to, why = _arg(a, "--escalate"), _arg(a, "--reason")
        if to:
            if not why:
                raise ValueError("--escalate CLASS needs --reason TEXT")
            t["route"] = rt.escalate(t["route"], to, why)
            t["tier"], t["tier_set_by"], t["tier_reason"] = "standard", "router", "escalated: " + why
            if t["route"]["steps"]["triage"] == "full" and t.get("kind") == "bug":
                t["triage"] = ""
            if t.get("verify") == "none":
                t["verify"] = (playbook_for(root) or {}).get("verify_mode", "")
        record_route_budget(t["ticket"], t["route"]["budget_usd"])
        print(rt.summary(t["route"]))
    elif sub == "tier":
        by, tier, why = _arg(a, "--by"), _arg(a, "--tier"), _arg(a, "--reason")
        if tier not in ("standard", "small"):
            raise ValueError("--tier standard|small")
        if tier == "small" and (not by or not why):
            raise ValueError("a lighter tier is the human's call: --by NAME --reason TEXT (what makes this change small and low-risk)")
        t["tier"], t["tier_set_by"], t["tier_reason"] = tier, by or "", why or ""
    elif sub == "plan-review":
        f, v = _arg(a, "--file"), _arg(a, "--verdict")
        if not f or not (Path(root) / f).exists() and not Path(f).exists():
            raise ValueError("--file must be the plan that was reviewed")
        if v not in ("pass", "findings_addressed"):
            raise ValueError("--verdict pass|findings_addressed (a plan with open blocking findings is not reviewed)")
        t["plan_review"] = {"file": f, "verdict": v}
    elif sub == "surfaces":
        f = _arg(a, "--file")
        if not f or not Path(f).is_file():
            raise ValueError("--file must be the surfaces file (shipwright surface check passes first)")
        doc = json.loads(Path(f).read_text())
        if doc.get("ticket") != t["ticket"]:
            raise ValueError("the file is for %s, not this task (%s)" % (doc.get("ticket"), t["ticket"]))
        roots = dict(find_repos())
        for n in own_repo_names(root):
            roots[n] = str(root)  # this task's repo is checked against its own worktree, with or without a playbook
        own = (playbook_for(root) or {}).get("repo") or Path(root).name
        problems = lint_surfaces(doc, roots)
        if problems:
            raise ValueError("not ready: " + "; ".join(problems[:5]))
        t["surfaces"] = str(Path(f).resolve())
        mine = sorted({x["path"] for x in doc.get("surfaces", []) if x.get("repo") in own_repo_names(root) or x.get("repo") == own})
        if mine and not t.get("scope"):
            t["scope_suggested"] = mine[:50]
    elif sub == "blast-radius":
        f, lvl = _arg(a, "--file"), _arg(a, "--level")
        if not f or not (Path(root) / f).exists() and not Path(f).exists():
            raise ValueError("--file must be the blast-radius writeup (.shipwright/blast-radius.md)")
        if not lvl or not lvl.isdigit() or not 1 <= int(lvl) <= 5:
            raise ValueError("--level 1 to 5: how sure the safety fact is (1 said so, 2 pointed at the line, 3 walked the failure, 4 ran it, 5 reproduced in the app)")
        if int(lvl) < 3 and "--unproven" not in a:
            raise ValueError("a safety fact below level 3 is unproven: pass --unproven so it is handed to the human, not hidden")
        t["blast_radius"] = {"file": f, "level": int(lvl), "unproven": "--unproven" in a or int(lvl) < 3}
    elif sub == "criteria-check":
        ac, result = _arg(a, "--ac"), _arg(a, "--result")
        items = ts.criteria_items((t.get("criteria") or {}).get("text", ""))
        if not ac or not ac.isdigit() or not 1 <= int(ac) <= len(items):
            raise ValueError("--ac N must be one of the %d approved criteria (1 to %d)" % (len(items), len(items)))
        if result not in ("pass", "fail", "unverified"):
            raise ValueError("--result pass|fail|unverified")
        ev, env_url = _arg(a, "--evidence", ""), _arg(a, "--env", "")
        if result == "pass" and not (ev and ((Path(root) / ev).exists() or Path(ev).exists()) and env_url):
            raise ValueError("a pass needs --evidence FILE that exists (a screenshot or recording) and --env URL it was checked on")
        if "production" in env_url.lower() or re.search(r"(^|//)(www\.)?degreed\.com", env_url):
            raise ValueError("verification never runs against production")
        t.setdefault("criteria_checks", {})[ac] = {"criterion": items[int(ac) - 1], "result": result, "evidence": ev, "env": env_url, "at": int(__import__("time").time())}
    elif sub == "ux-review":
        v = _arg(a, "--verdict")
        if v not in ("pass", "findings_addressed"):
            raise ValueError("--verdict pass|findings_addressed (open blocking findings mean the review is not done)")
        t["ux_review"] = {"verdict": v, "file": _arg(a, "--file", "")}
    elif sub == "gates":
        import time

        base = "origin/%s" % ((playbook_for(root) or {}).get("base_branch") or "main")
        files = changed_files(root, base) if any("{changed:" in c for c in t.get("gate_cmds", {}).values()) else []
        for name, cmd in t.get("gate_cmds", {}).items():
            real, why = expand_changed(cmd, files) if "{changed:" in cmd else (cmd, None)
            if real is None:  # a change-scoped gate with nothing to check passes, and says so
                t["gates"][name] = {"cmd": cmd, "exit": 0, "at": int(time.time()), "tail": "skipped: " + why, "skipped": True}
                print("%s: pass (skipped: %s)" % (name, why))
                continue
            r = subprocess.run(real, shell=True, cwd=root, capture_output=True, text=True)
            t["gates"][name] = {"cmd": real, "exit": r.returncode, "at": int(time.time()), "tail": (r.stdout + r.stderr)[-400:]}
            print("%s: %s" % (name, "pass" if r.returncode == 0 else "FAIL (exit %d)" % r.returncode))
    elif sub == "review":
        v = _arg(a, "--verdict")
        if v not in ("pass", "findings_addressed"):
            raise ValueError("--verdict pass|findings_addressed (a review with open findings is not done)")
        t["review"] = {"verdict": v, "file": _arg(a, "--file", "")}
    elif sub == "pr-update":
        print(pr_update(t, root, _arg(a, "--by", ""), "--push" in a))
        return 0
    elif sub == "pr":
        print(open_draft_pr(t, root, _arg(a, "--by", ""), _arg(a, "--title", ""), _arg(a, "--base", "main")))
        return 0
    elif sub == "done":
        ui_files = [] if ts.verify_mode(t) in ("ui", "full-stack") else changed_ui_files(t, root)
        if ui_files:
            print("this branch changes UI files (%s%s) but the task is not a UI task, so nothing was verified in a browser.\n"
                  "Run `shipwright task mark-ui` (browser verification and UX review become required), or have the human record why it is not UI."
                  % (", ".join(ui_files[:3]), "..." if len(ui_files) > 3 else ""), file=sys.stderr)
            return 1
        left = ts.unmet(t)
        if left:
            print("not done:\n- " + "\n- ".join(left), file=sys.stderr)
            return 1
        t["status"] = "done"
    elif sub != "show":
        print(__doc__, file=sys.stderr)
        return 2
    ts.save(root, t)
    left = ts.unmet(t)
    ph, nxt = ts.phase(t)
    print("%s [%s] phase: %s" % (t["ticket"], t["status"], ph))
    if nxt:
        print("  next: " + nxt)
    for x in left:
        print("  - " + x)
    return 0


def changed_ui_files(t: dict, root, run=subprocess.run) -> list:
    """Files in this branch's diff that the repo's playbook says are UI. A UI change must not skip browser verification
    just because the task was started without --ui."""
    pb = playbook_for(root)
    marks = pb.get("ui_paths") or []
    if not marks:
        return []
    base = "origin/%s" % pb.get("base_branch", "main")
    r = run(["git", "diff", "--name-only", "%s...HEAD" % base], cwd=root, capture_output=True, text=True)
    return [f for f in r.stdout.splitlines() if any(m in f for m in marks)]


def pr_body(t: dict) -> str:
    c = t.get("criteria") or {}
    lines = ["Ticket: %s" % t["ticket"], "", "## Acceptance criteria (approved by %s)" % c.get("approved_by", "?"), c.get("text", ""), "", "## Gates"]
    lines += ["- %s: %s" % (n, "pass" if g.get("exit") == 0 else "FAIL") for n, g in sorted((t.get("gates") or {}).items())] or ["- none configured"]
    lines += ["", "## Review", "- independent review: %s" % (t.get("review") or {}).get("verdict", "none")]
    if t.get("repro_test"):
        lines += ["", "## Failing test first", "- %s" % t["repro_test"]]
    lines += ["", "🤖 Generated with [Claude Code](https://claude.com/claude-code)"]
    return "\n".join(lines)


EVIDENCE_START, EVIDENCE_END = "<!-- shipwright:evidence start sha=%s -->", "<!-- shipwright:evidence end -->"


def evidence_block(t: dict, sha: str) -> str:
    """The evidence section of the PR, bound to the commit it describes. Rebuilt from recorded facts only."""
    c = t.get("criteria") or {}
    lines = [EVIDENCE_START % sha, "## Shipwright evidence (commit %s)" % sha[:10], "", "**Acceptance criteria** (approved by %s)" % c.get("approved_by", "?")]
    lines += ["- AC%d: %s" % (n, x) for n, x in enumerate(criteria_items_safe(c.get("text", "")), 1)]
    checks = t.get("criteria_checks") or {}
    if checks:
        lines += ["", "**Verified end to end**"] + ["- AC%s: %s on %s (%s)" % (k, v.get("result"), v.get("env", ""), v.get("evidence", "")) for k, v in sorted(checks.items())]
    gates = t.get("gates") or {}
    if gates:
        lines += ["", "**Gates**"] + ["- %s: %s" % (n, "pass" if g.get("exit") == 0 else "FAIL") for n, g in sorted(gates.items())]
    br = t.get("blast_radius") or {}
    if br.get("file"):
        lines += ["", "**Blast radius:** safety fact proven to level %s%s" % (br.get("level"), " (UNPROVEN: needs a human look)" if br.get("unproven") else "")]
    if (t.get("design_check") or {}).get("file"):
        dc = t["design_check"]
        lines += ["", "**Design match:** %s properties checked against Figma, tolerance %s" % (dc.get("checked"), dc.get("tolerance"))]
    lines += ["", "**Reviews:** plan %s · code %s · UX %s" % ((t.get("plan_review") or {}).get("verdict", "n/a"), (t.get("review") or {}).get("verdict", "n/a"), (t.get("ux_review") or {}).get("verdict", "n/a")),
              EVIDENCE_END]
    return "\n".join(lines)


def criteria_items_safe(text: str) -> list:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import taskstate as ts

    return ts.criteria_items(text)


def merge_evidence(body: str, block: str) -> str:
    """Replace the previous evidence block in place (so a rerun never duplicates it), or append one."""
    pat = re.compile(r"<!-- shipwright:evidence start[^>]*-->.*?<!-- shipwright:evidence end -->", re.DOTALL)
    return pat.sub(lambda m: block, body) if pat.search(body) else (body.rstrip() + "\n\n" + block + "\n")


def pr_update(t: dict, root, by: str, push: bool = False, run=subprocess.run) -> str:
    """Refresh the evidence in an EXISTING PR for this branch. Never merges, never marks ready, never changes draft state."""
    if not by:
        raise ValueError("updating a PR needs --by NAME: the human who asked for it")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import taskstate as ts

    left = ts.unmet(t) if t.get("status") == "active" else []
    if left:
        raise ValueError("the task still has open items, so the PR evidence would overclaim: " + "; ".join(left[:3]))
    sha = run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    if branch in ("main", "master", "develop") or branch.startswith("release/"):
        raise ValueError("refusing to update from the protected branch %s" % branch)
    view = run(["gh", "pr", "view", "--json", "number,url,body,isDraft,headRefOid"], cwd=root, capture_output=True, text=True)
    if view.returncode != 0:
        raise ValueError("no open PR for this branch (open one with `task pr` first): %s" % (view.stderr or view.stdout).strip()[:200])
    pr = json.loads(view.stdout)
    if push:
        r = run(["git", "push", "origin", "HEAD"], cwd=root, capture_output=True, text=True)
        if r.returncode != 0:
            raise ValueError("push failed (never forced): %s" % (r.stderr or r.stdout).strip()[-200:])
    body = merge_evidence(pr.get("body") or "", evidence_block(t, sha))
    tmp = Path(root) / ".shipwright" / "pr-body.md"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(body)
    r = run(["gh", "pr", "edit", str(pr["number"]), "--body-file", str(tmp)], cwd=root, capture_output=True, text=True)
    if r.returncode != 0:
        raise ValueError("gh pr edit failed: %s" % (r.stderr or r.stdout).strip()[-200:])
    return "%s updated (%s)" % (pr["url"], "draft" if pr.get("isDraft") else "not a draft: left exactly as it was")


def open_draft_pr(t: dict, root, approved_by: str, title: str, base: str = "main", run=subprocess.run) -> str:
    """Draft PR only: the task must be done and a named human must have asked for it."""
    if not approved_by:
        raise ValueError("opening a PR needs --by NAME: the human who asked for it")
    if t.get("status") != "done":
        raise ValueError("the task is not done (shipwright task done)")
    if not title.startswith(t["ticket"]):
        raise ValueError("the title must start with the ticket key, e.g. '%s: ...'" % t["ticket"])
    pat = t.get("pr_title_pattern")
    if pat and not re.search(pat, title):
        raise ValueError("the title %r does not match this repo's PR title rule %s" % (title, pat))
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    if branch in ("main", "master", "develop") or branch.startswith("release/"):
        raise ValueError("refusing to open a PR from the protected branch %s" % branch)
    for cmd in (["git", "push", "-u", "origin", branch], ["gh", "pr", "create", "--draft", "--base", base, "--title", title, "--body", pr_body(t)]):
        r = run(cmd, cwd=root, capture_output=True, text=True)
        if r.returncode != 0:
            raise ValueError("%s failed: %s" % (cmd[0], (r.stderr or r.stdout).strip()[-300:]))
    return r.stdout.strip()


def _lessons_file() -> Path:
    return home() / "lessons.md"


def add_lesson(text: str, source: str, by: str = "") -> None:
    """A short lesson from a failure, a regression, a dismissed finding or a human correction. Never a secret."""
    import datetime

    text, source = " ".join(text.split()), " ".join(source.split())
    if not text or not source:
        raise ValueError("a lesson needs --text and --source (where it came from: a task, a PR, the human's correction)")
    if len(text) > 300:
        raise ValueError("keep a lesson under 300 characters: it is read at the start of every session")
    if any(w in (text + " " + source).lower() for w in SECRET_WORDS):
        raise ValueError("lessons hold no secrets or credentials")
    f = _lessons_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a") as fh:
        fh.write("- %s (%s%s) %s\n" % (datetime.date.today().isoformat(), source, ", told by " + by if by else "", text))


def read_lessons(limit: int = 15) -> list:
    try:
        return _lessons_file().read_text().splitlines()[-limit:]
    except OSError:
        return []


def own_repo_names(d) -> set:
    """Names a checkout goes by: its playbook name, its origin repo name, and its folder name. A task's own worktree is always a known repo."""
    names = set()
    top = _git_toplevel(d)
    if not top:
        return names
    pb = playbook_for(top) or {}
    if pb.get("repo"):
        names.add(pb["repo"])
    url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=top, capture_output=True, text=True).stdout.strip()
    if url:
        names.add(url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git"))
    names.add(top.name)
    return names


def _git_toplevel(d) -> Path:
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=d, capture_output=True, text=True)
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


STACK_LAYER = {"Degreed": "--dotnet", "fe-workspace": "--fe", "degreed-coach-builder": "--py"}


def local_stack_dir():
    """The ai_native checkout that holds tools/local-stack/stack.py: $SHIPWRIGHT_LOCAL_STACK, else a few usual places."""
    cands = [os.environ.get("SHIPWRIGHT_LOCAL_STACK")] if os.environ.get("SHIPWRIGHT_LOCAL_STACK") else [
        Path.home() / "Degreed" / "ai-native-stack", Path.home() / "ai-native-stack", Path.home() / "ai_native", Path.home() / "Degreed" / "ai_native"]
    for c in cands:
        if c and (Path(c) / "tools" / "local-stack" / "stack.py").is_file():
            return Path(c)
    return None


def _stack(stack_dir, args: list, run=subprocess.run, timeout=3600):
    return run([sys.executable, "-I", str(Path(stack_dir) / "tools" / "local-stack" / "stack.py")] + args, cwd=str(stack_dir), capture_output=True, text=True, timeout=timeout)


def stack_up(t: dict, root, name: str, by: str, db: str = "dev", ref_layer: str = "", run=subprocess.run, find=None) -> dict:
    """Bring up a full local stack with this task's repo on its own branch. The stack uses the human's credentials and the SHARED remote database,
    so a named human must allow it; the task's work must be committed locally first because the tool checks out refs."""
    if not by:
        raise ValueError("a local stack uses the developer's own credentials and the shared remote Dev or Staging database: pass --approved-by NAME (the human who allows it)")
    if db not in ("dev", "staging"):
        raise ValueError("--db dev|staging")
    sd = (find or local_stack_dir)()
    if not sd:
        raise ValueError("no local-stack checkout found: set SHIPWRIGHT_LOCAL_STACK to the ai_native checkout (see docs/local-stack-setup.md)")
    repo = (playbook_for(root) or {}).get("repo")
    layer = ref_layer or STACK_LAYER.get(repo or "")
    if not layer:
        raise ValueError("%s has no layer in local-stack (degreed-assistant is only an external URL there); start it yourself and pass its URL" % (repo or "this repo"))
    dirty = [l for l in run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True).stdout.splitlines() if ".shipwright/" not in l]
    if dirty:
        raise ValueError("the task has uncommitted changes, and a stack checks out refs: commit them on the task branch first (nothing is pushed). Not committed: %s" % ", ".join(l[3:] for l in dirty[:4]))
    primary = Path(sd) / repo
    if not (primary / ".git").exists():
        raise ValueError("%s is not a clone inside the local-stack checkout (link your clone there)" % primary)
    ref = "shipwright/%s" % t["ticket"].lower()
    f = run(["git", "-C", str(primary.resolve()), "fetch", "-q", str(Path(root).resolve()), "+HEAD:refs/heads/%s" % ref], capture_output=True, text=True)
    if f.returncode != 0:
        raise ValueError("could not hand the task commit to the stack's clone: %s" % (f.stderr or f.stdout).strip()[-200:])
    r = _stack(sd, ["up", name, layer, ref, "--db", db], run)
    tail = (r.stdout + r.stderr).strip()[-600:]
    if r.returncode not in (0, 2):  # 2 = the stack is up but python is degraded: reported, not hidden
        raise ValueError("stack up failed (exit %s): %s" % (r.returncode, tail))
    ls = _stack(sd, ["ls", "--json"], run, timeout=120)
    try:
        row = next(x for x in json.loads(ls.stdout) if x["name"] == name)
    except (ValueError, StopIteration):
        raise ValueError("the stack was created but `ls --json` does not list it: %s" % tail)
    t["stack"] = {"name": name, "url": row["url"], "db": row.get("db"), "layer": layer, "ref": ref, "dir": str(sd), "degraded": r.returncode == 2}
    t["access"] = {"env": row["url"], "profile": "local-stack:%s" % name, "session": "", "confirmed_by": by,
                   "note": "local full stack on the SHARED remote %s database; read-only unless the human allows writes; one browser session per stack (cookies are per host)" % db}
    return t["stack"]


def _stack_cmd(a: list) -> int:
    sub = a[1] if len(a) > 1 else ""
    sd = local_stack_dir()
    if sub == "where":
        print(sd or "no local-stack checkout found (set SHIPWRIGHT_LOCAL_STACK)")
        return 0 if sd else 1
    if not sd:
        raise ValueError("no local-stack checkout found: set SHIPWRIGHT_LOCAL_STACK to the ai_native checkout (see docs/local-stack-setup.md)")
    if sub in ("ls", "status"):
        r = _stack(sd, ["ls", "--json"] if sub == "ls" else ["status"] + a[2:], timeout=120)
        print(r.stdout.strip() or r.stderr.strip())
        return r.returncode
    if sub in ("down", "rm") and len(a) >= 3:
        if sub == "rm" and "--yes" not in a:
            raise ValueError("rm deletes the stack's worktrees: pass --yes (the tool still refuses over uncommitted or unpushed work)")
        r = _stack(sd, [sub, a[2]] + (["--force"] if "--force" in a else []), timeout=600)
        print((r.stdout + r.stderr).strip()[-800:])
        return r.returncode
    if sub == "up":
        from_dir = Path.cwd()
        root, t = _tk().find_task(from_dir)
        if not t:
            raise ValueError("no task here: run `shipwright stack up` inside the task's worktree")
        info = stack_up(t, root, _arg(a, "--name") or t["ticket"].lower(), _arg(a, "--approved-by", ""), _arg(a, "--db", "dev"))
        _tk().save(root, t)
        print("stack %s is up: %s (shared %s database%s)\nrecorded in the task as access: %s" % (info["name"], info["url"], info["db"], "; python layer DEGRADED, see `stack status`" if info["degraded"] else "", t["access"]["profile"]))
        return 0
    raise ValueError("stack where|ls|status|up --approved-by NAME [--name N] [--db dev|staging]|down NAME|rm NAME --yes")


def _tk():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import taskstate

    return taskstate


def _delivery_file(key: str) -> Path:
    return home() / "deliveries" / key.lower() / "delivery.json"


def delivery_status(d: dict, find=None) -> list:
    """One line per repo: its task phase (from the repo task's own state) and whether the delivery may finish."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import taskstate as ts

    find = find or ts.find_task
    rows = []
    for r in d["repos"]:
        _root, t = find(r["worktree"]) if r.get("worktree") else (None, None)
        r["phase"] = "no task yet" if not t else ("done" if t.get("status") == "done" else ts.phase(t)[0])
        rows.append(r)
    return rows


def delivery_ready_to_start(d: dict, rows: list) -> list:
    """Repos whose predecessors are all done and that are not done themselves, in the declared order."""
    done = {r["name"] for r in rows if r["phase"] == "done"}
    return [r["name"] for r in rows if r["name"] not in done and all(x in done for x in r.get("after", []))]


def _delivery_cmd(a: list) -> int:
    sub = a[1] if len(a) > 1 else ""
    if sub == "init" and len(a) >= 3:
        key = a[2]
        repos = []
        for i, x in enumerate(a):
            if i and a[i - 1] == "--repo":
                name, _, rest = x.partition("=")
                wt, _, after = rest.partition("@after:")
                repos.append({"name": name, "worktree": wt, "after": [y for y in after.split(",") if y]})
        if not repos:
            raise ValueError("delivery init KEY --kind bug|feature --repo name=WORKTREE[@after:other,...] ...")
        f = _delivery_file(key)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"ticket": key, "kind": _arg(a, "--kind", "feature"), "contract": "", "repos": repos}, indent=2))
        print("delivery %s: %s" % (key, ", ".join(r["name"] for r in repos)))
        return 0
    if len(a) < 3 or not _delivery_file(a[2]).is_file():
        print("no such delivery: shipwright delivery init KEY ...", file=sys.stderr)
        return 1
    f = _delivery_file(a[2])
    d = json.loads(f.read_text())
    if sub == "contract":
        d["contract"] = _arg(a, "--text", d.get("contract", ""))
        f.write_text(json.dumps(d, indent=2))
        print(d["contract"] or "(no contract recorded)")
        return 0
    rows = delivery_status(d)
    if sub == "status":
        for r in rows:
            print("%-22s %-14s %s" % (r["name"], r["phase"], "after " + ",".join(r["after"]) if r["after"] else ""))
        print("next to start: %s" % (", ".join(delivery_ready_to_start(d, rows)) or "none"))
        return 0
    if sub == "done":
        left = [r["name"] for r in rows if r["phase"] != "done"]
        if left:
            print("not done: %s" % ", ".join(left), file=sys.stderr)
            return 1
        print("every repo task is done")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


def record_route_budget(ticket: str, usd: float) -> None:
    """Under the driver, tell it what this ticket's route may spend (SHIPWRIGHT_RUN_DIR/budget.json, one entry per ticket; the driver sums them)."""
    d = os.environ.get("SHIPWRIGHT_RUN_DIR")
    if not d or not Path(d).is_dir():
        return
    f = Path(d) / "budget.json"
    try:
        data = json.loads(f.read_text())
    except (OSError, ValueError):
        data = {}
    data.setdefault("tickets", {})[ticket] = float(usd)
    f.write_text(json.dumps(data, indent=2))


def split_globs(values: list) -> list:
    """--scope takes one glob per argument, but a person or a model often writes a comma list ("a.py,b.py"): split it, keeping commas inside braces ("{a,b}")."""
    out = []
    for v in values:
        cur, depth = "", 0
        for ch in v:
            depth += ch == "{"
            depth -= ch == "}"
            if ch == "," and depth <= 0:
                out.append(cur.strip())
                cur = ""
            else:
                cur += ch
        out.append(cur.strip())
    return [x for x in out if x]


def _arg(args: list, flag: str, default=None):
    return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else default


def main(argv: list) -> int:
    a = argv[1:]
    try:
        if a[:2] == ["triage", "start"] and len(a) >= 3:
            ticket = fetch_ticket(a[2])
            out = Path(_arg(a, "--out") or home() / "triage" / ticket["key"].lower())
            out.mkdir(parents=True, exist_ok=True)
            download_attachments(ticket, out)
            (out / "ticket.json").write_text(json.dumps(ticket, indent=2))
            (out / "ticket.md").write_text(render_ticket_md(ticket))
            print("%s: %s" % (ticket["key"], ticket["summary"]))
            rt = route_for(ticket)
            print("  type %s · status %s" % (ticket["type"] or "?", ticket["status"]))
            print("  route: %s (%s)" % (rt["route"], rt["why"]))
            print("  steps to reproduce: %s" % ("found" if ticket["steps_to_reproduce"] else "none found in a field or the description"))
            print("  attachments: %d saved of %d · comments: %d · links: %d" % (sum(1 for x in ticket["attachments"] if x.get("saved")), len(ticket["attachments"]), len(ticket["comments"]), len(ticket["links"])))
            print("  written: %s" % (out / "ticket.md"))
            return 0
        if a[:2] == ["triage", "check"] and len(a) >= 3:
            report_path = Path(a[2])
            try:
                report = json.loads(report_path.read_text())
            except (OSError, ValueError) as e:
                print("not a valid triage report: %s" % e, file=sys.stderr)
                return 1
            roots = {k: v for k, v in (x.split("=", 1) for i, x in enumerate(a) if i and a[i - 1] == "--root" and "=" in x)}
            for name, path in find_repos().items():
                roots.setdefault(name, path)
            problems = lint_report(report, roots)
            if problems:
                print("the report is not ready:", file=sys.stderr)
                for x in problems:
                    print("  - " + x, file=sys.stderr)
                return 1
            md = report_path.with_suffix(".md")
            md.write_text(render_report_md(report))
            print("accepted: %s -> %s (%s confidence); written %s" % (report["ticket"], report["verdict"], report.get("confidence", "low"), md))
            return 0
        if a[:2] == ["research", "check"] and len(a) >= 3:
            rp = Path(a[2])
            try:
                rep = json.loads(rp.read_text())
            except (OSError, ValueError) as e:
                print("not a valid research report: %s" % e, file=sys.stderr)
                return 1
            roots = {k: v for k, v in (x.split("=", 1) for i, x in enumerate(a) if i and a[i - 1] == "--root" and "=" in x)}
            for name, path in find_repos().items():
                roots.setdefault(name, path)
            problems = lint_research(rep, roots)
            if problems:
                print("the research report is not ready:", file=sys.stderr)
                for x in problems:
                    print("  - " + x, file=sys.stderr)
                return 1
            print("accepted: %s -> recommends %s (%d candidates)" % (rep["ticket"], rep["recommendation"]["choice"], len(rep["candidates"])))
            return 0
        if a[:2] == ["profile", "add"] and len(a) >= 3:
            add_profile(a[2], _arg(a, "--url", ""), _arg(a, "--user", ""), _arg(a, "--org", ""), _arg(a, "--session", ""), _arg(a, "--note", ""), "--default" in a)
            print("saved profile %s" % a[2])
            return 0
        if a[:2] == ["profile", "list"]:
            rows = list_profiles()
            if not rows:
                print("no profiles yet: shipwright profile add NAME --url ... --user ...")
            for p in rows:
                print("%s %s: %s @ %s%s%s" % ("*" if p["default"] else " ", p["name"], p["user"], p["url"], " (org %s)" % p["org"] if p["org"] else "", " [session %s]" % p["session"] if p["session"] else ""))
            return 0
        if a[:2] == ["profile", "use"] and len(a) >= 3:
            use_profile(a[2])
            print("default profile: %s" % a[2])
            return 0
        if a[:2] == ["profile", "remove"] and len(a) >= 3:
            remove_profile(a[2])
            print("removed %s" % a[2])
            return 0
        if a[:1] == ["task"]:
            return _task_cmd(a)
        if a[:1] == ["epic"]:
            return _epic_cmd(a)
        if a[:1] == ["stack"]:
            return _stack_cmd(a)
        if a[:1] == ["checkpoint"]:
            kind, title = _arg(a, "--kind"), _arg(a, "--title")
            body_file = _arg(a, "--body-file")
            if kind not in ("questions", "plan", "pr", "blocked", "access", "proposal") or not title or not body_file:
                raise ValueError("checkpoint --kind questions|plan|pr|blocked|access|proposal --title TEXT --body-file FILE")
            body = Path(body_file).read_text()
            run_dir = os.environ.get("SHIPWRIGHT_RUN_DIR")
            if not run_dir:
                print(body)
                print("\n(no driver run: the checkpoint above is for the human in this session)")
                return 0
            Path(run_dir, "checkpoint.json").write_text(json.dumps({"kind": kind, "title": title, "body": body, "at": int(__import__("time").time())}, indent=2))
            print("checkpoint written; stop now and wait for the human")
            return 0
        if a[:2] in (["pack", "check"], ["pack", "status"], ["surface", "check"]) and len(a) >= 3:
            try:
                doc = json.loads(Path(a[2]).read_text())
            except (OSError, ValueError) as e:
                print("not readable: %s" % e, file=sys.stderr)
                return 1
            roots = {k: v for k, v in (x.split("=", 1) for i, x in enumerate(a) if i and a[i - 1] == "--root" and "=" in x)}
            here = _git_toplevel(Path.cwd())
            for n in own_repo_names(Path.cwd()):
                roots.setdefault(n, str(here))  # a task's own repo is checked against its own worktree, like `task surfaces`
            for name, path in find_repos().items():
                roots.setdefault(name, path)
            if a[0] == "pack":
                root = _arg(a, "--root") or roots.get(doc.get("repo", ""))
                if not root:
                    print("no checkout for repo %r: pass --root PATH" % doc.get("repo"), file=sys.stderr)
                    return 1
                if a[1] == "status":
                    stale = pack_status(doc, root)
                    print("stale for: %s" % ", ".join(stale) if stale else "fresh: no cited file changed since commit %s" % doc.get("commit"))
                    return 0
                problems = lint_pack(doc, root, roots)
            else:
                problems = lint_surfaces(doc, roots)
            if problems:
                print("not ready:", file=sys.stderr)
                for x in problems:
                    print("  - " + x, file=sys.stderr)
                return 1
            print("accepted: %s" % (doc.get("area") or doc.get("ticket")))
            return 0
        if a[:2] == ["playbook", "check"] and len(a) >= 3:
            try:
                pb = json.loads(Path(a[2]).read_text())
            except (OSError, ValueError) as e:
                print("not a readable playbook: %s" % e, file=sys.stderr)
                return 1
            root = _arg(a, "--root") or find_repos().get(pb.get("repo", ""))
            if not root:
                print("no checkout for repo %r: pass --root PATH" % pb.get("repo"), file=sys.stderr)
                return 1
            problems = lint_playbook(pb, root)
            if problems:
                print("the playbook is not ready:", file=sys.stderr)
                for x in problems:
                    print("  - " + x, file=sys.stderr)
                return 1
            print("accepted: %s (%d gates, %d experts, %d rules)" % (pb["repo"], len(pb["gates"]), len(pb.get("experts", [])), len(pb.get("rules", []))))
            for w in playbook_warnings(pb, root):
                print("  warning: " + w)
            return 0
        if a[:1] == ["design-compare"]:
            exp, act = _arg(a, "--expected"), _arg(a, "--actual")
            if not exp or not act:
                raise ValueError("design-compare --expected FIGMA.json --actual BROWSER.json [--tolerance-px N] [--tolerance-color N] [--out REPORT.json]")
            rep = design_compare(json.loads(Path(exp).read_text()), json.loads(Path(act).read_text()),
                                 float(_arg(a, "--tolerance-px", "1")), int(_arg(a, "--tolerance-color", "0")))
            out = Path(_arg(a, "--out") or "design-report.json")
            out.write_text(json.dumps(rep, indent=2))
            for r in rep["results"]:
                if not r["ok"]:
                    print("MISMATCH %s %s: design %s, browser %s" % (r["component"], r["property"], r["expected"], r["actual"]), file=sys.stderr)
            for m in rep["missing_components"]:
                print("MISSING %s: not measured in the browser" % m, file=sys.stderr)
            print("design check: %d properties, %d failed (tolerance %spx, colour %s); written %s" % (rep["summary"]["checked"], rep["summary"]["failed"], rep["tolerance"]["px"], rep["tolerance"]["color_channel"], out))
            return 1 if rep["summary"]["failed"] else 0
        if a[:1] == ["conform"]:
            d = Path(_arg(a, "--dir") or Path.cwd())
            pb = playbook_for(d)
            if not pb or not pb.get("conformance"):
                print("no conformance rules for this repo")
                return 0
            base = _arg(a, "--base") or "origin/%s" % pb.get("base_branch", "main")
            bad = conformance_violations(pb, d, base)
            for f, n, name, why, src in bad:
                print("%s:%d  %s%s  [rule: %s:%s]" % (f, n, name, (" - " + why) if why else "", (src or {}).get("path"), (src or {}).get("line")), file=sys.stderr)
            print("conformance: %s" % ("%d violation(s) against the repo's own rules" % len(bad) if bad else "no violations in the added lines (%d rules)" % len(pb["conformance"])))
            return 1 if bad else 0
        if a[:2] == ["playbook", "show"]:
            pb = playbook_for(Path(_arg(a, "--dir") or Path.cwd()))
            if not pb:
                print("no playbook for this repo", file=sys.stderr)
                return 1
            print("%s (base %s; PR title %s)" % (pb["repo"], pb["base_branch"], pb.get("pr_title_pattern") or "no rule"))
            for k in PLAYBOOK_LISTS + ("impact", "conformance", "acceptance_tools"):
                for it in pb.get(k, []):
                    print("  [%s] %s%s" % (k, it.get("name") or it.get("rule"), ": " + it["cmd"] if it.get("cmd") else (" - " + it["rule"] if it.get("name") and it.get("rule") else "")))
            return 0
        if a[:2] == ["lesson", "add"]:
            add_lesson(_arg(a, "--text", ""), _arg(a, "--source", ""), _arg(a, "--by", ""))
            print("lesson saved")
            return 0
        if a[:2] == ["lesson", "list"]:
            print("\n".join(read_lessons(int(_arg(a, "--limit", "15")))) or "no lessons yet")
            return 0
        if a[:1] == ["delivery"]:
            return _delivery_cmd(a)
        if a[:1] == ["bench"]:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import bench
            return bench.main(a, find_repos)
        if a[:2] == ["knowledge", "check"]:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import knowledge
            return knowledge.main(a[2:])
        if a[:1] == ["capabilities"]:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import capabilities
            return capabilities.main(a, Path(os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright")), find_repos)
        if a[:1] == ["scout"]:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import scout
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            return scout.main(a, Path(os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright")))
        if a[:1] in (["checkout"], ["lookup"]) or a[:2] == ["proposal", "check"]:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import investigate
            return investigate.main(a, _check_ref, find_repos, lint_surfaces)
        if a[:1] == ["trace"]:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import routemap
            return routemap.main(a, find_repos)
        if a[:1] == ["route"]:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import route as rt
            f = _arg(a, "--text")
            if not f:
                raise ValueError("usage: shipwright route --kind bug|feature --text TICKET.md [--json]")
            r = rt.decide(_arg(a, "--kind", "feature"), Path(f).read_text())
            print(json.dumps(r, indent=2) if "--json" in a else rt.summary(r))
            return 0
        if a[:1] == ["repos"]:
            for n, p in find_repos().items():
                print("%s\t%s" % (n, p))
            return 0
    except (ValueError, ProfileError) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
