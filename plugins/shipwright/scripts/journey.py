"""The journey: one question round before the work, then the ticket item by item, each verified on the local stack, to completion.

    shipwright ask open KEY                  gather every open question of the ticket into one batch and print it (ask the person once)
    shipwright ask answer KEY N --text TEXT  record the person's answer, in their words
    shipwright ask close KEY                 close the batch; after this no new question is asked (an unattended run takes the defaults)
    shipwright ask show KEY                  the batch and its answers
    shipwright ask person KEY --named NAME --account-id ID [--display NAME]   who a name written in the ticket text is in Jira (looked up read-only)
    shipwright ask draft KEY --template|--file F   the question for the ticket's author as a comment to review (the CLI never posts it)
    shipwright ask posted KEY --comment-id ID      record that the person-approved comment was posted (by Claude, through the Atlassian MCP)

A ticket's questions come from three places: a bug's question digest (`step facts --answers`, its `questions`), a breakdown's
`surface question`, and a task's `task need-human`. The person is asked all of them in one round, before anything is built (2026-11-21:
"before starting work the plugin asks any doubts and questions, but once it begins, the end is full work completion"). Eight epic runs
on PD-135675 recorded questions with defaults at different points and asked nobody; run 8 ended with 3 items blocked on questions a
person could have answered at the start. Stdlib only."""

from __future__ import annotations

import json
import subprocess
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import KEY_RE, home  # noqa: E402

ITEM_DONE_NEEDS = "the item's task passes `shipwright task done`, the task ran on the local stack, and each criterion passed there or is unverified for an allowed reason"


def unattended() -> bool:
    """A run nobody can answer (the bench, a scheduled run): the batch closes on the stated defaults."""
    return os.environ.get("SHIPWRIGHT_UNATTENDED", "").strip() == "1"


def _write(f: Path, data: dict) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name("." + f.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    os.replace(tmp, f)


def _read(f: Path) -> dict:
    try:
        return json.loads(f.read_text())
    except (OSError, ValueError):
        return {}


def _bfile(key: str) -> Path:
    if not KEY_RE.match(key or ""):
        raise ValueError("needs a ticket key such as PD-123")
    return home() / "questions" / ("%s.json" % key)


def load_batch(key: str) -> dict:
    return _read(_bfile(key))


def batch_closed(key: str) -> bool:
    try:
        return load_batch(key).get("status") == "closed"
    except ValueError:
        return False


def _progress_file(key: str) -> Path:
    return home() / "surfaces" / ("%s.progress.json" % key)


def _task_here():
    try:
        import taskstate as ts
        return ts.find_task(Path.cwd())
    except Exception:  # noqa: BLE001
        return None, None


def sources(key: str) -> list:
    """Every open question of the ticket, wherever it was recorded."""
    out = []
    for q in _read(_progress_file(key)).get("questions") or []:
        if q.get("status") == "open":
            out.append({"source": "breakdown", "ref": q.get("n"), "class": q.get("class", ""), "question": q.get("question", ""),
                        "default": q.get("default", ""), "evidence": q.get("evidence", ""), "changes_fix": False})
    try:
        import checklist
        if checklist.exists(key):
            ans = ((checklist.load(key).get("phase1") or {}).get("answers") or {})
            for i, q in enumerate(ans.get("questions") or []):
                if not q.get("answer"):
                    out.append({"source": "bug", "ref": i, "class": "clarify" if q.get("changes_fix") else "other", "question": q.get("question", ""),
                                "default": q.get("default", ""), "evidence": "", "changes_fix": bool(q.get("changes_fix"))})
    except Exception:  # noqa: BLE001
        pass
    root, t = _task_here()
    if t and t.get("ticket") == key:
        for q in t.get("need_human") or []:
            if q.get("status") == "open" and not q.get("epic") and q.get("class") not in ("stuck", "access-unrecoverable"):   # a stop, not a question
                out.append({"source": "task", "ref": q.get("n"), "class": q.get("class", ""), "question": q.get("question", ""),
                            "default": q.get("default", ""), "evidence": q.get("evidence", ""), "changes_fix": False})
    return out


SKIPPED = ("skip", "not now", "no", "default")


def _repos_of(key: str) -> list:
    doc = _read(home() / "surfaces" / ("%s.json" % key))
    repos = [w.get("repo") for w in doc.get("work_items") or [] if w.get("repo")]
    if not repos:
        _root, t = _task_here()
        if t and t.get("ticket") == key and t.get("playbook"):
            repos = [t["playbook"]]
    return list(dict.fromkeys(repos))


def private_endpoints(log_text: str) -> list:
    """The private-network services a running stack is configured to call, from its .NET log ("... endpoint http://10.66.37.200:50051")."""
    import re
    seen = []
    for host, port in re.findall(r"endpoint:? \[?https?://((?:10|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d+\.\d+(?:\.\d+)?):(\d+)", log_text or ""):
        if (host, int(port)) not in seen:
            seen.append((host, int(port)))
    return seen


def unreachable(endpoints: list, connect=None) -> list:
    import socket
    bad = []
    for host, port in endpoints:
        try:
            (connect or (lambda a: socket.create_connection(a, timeout=3).close()))((host, port))
        except OSError:
            bad.append("%s:%d" % (host, port))
    return bad


def _has_llm_evals(repo: str) -> bool:
    try:
        return bool(json.loads((Path(__file__).resolve().parent.parent / "playbooks" / ("%s.json" % repo)).read_text()).get("llm_evals"))
    except (OSError, ValueError):
        return False


def readiness(key: str, run=None, probe=None, stacks=None, check=None, connect=None, evals=None, prs=None) -> list:
    """What only the person can DO before the work, asked in the same round as what only they can decide: a sign-in on the running local
    stack (without it every criterion is unverified and "verify each item on the stack" verifies nothing) and a gate whose tool is missing in
    their environment. The story run of 2026-11-21 built both items and verified none, and stalled 45 minutes on pytest's --timeout with no
    pytest-timeout; both were knowable before the first line was written. Each entry is a step with the exact command."""
    import subprocess
    import sw
    run = run or subprocess.run
    out = []
    base = Path(os.environ.get("SHIPWRIGHT_REPOS_ROOT") or Path.home() / "Degreed")
    for repo in _repos_of(key):
        clone = base / repo
        if not (clone / ".git").exists():
            continue
        for gate, why in (probe or sw.gate_probe)(clone, run):
            out.append({"source": "ready", "ref": "gate:%s:%s" % (repo, gate), "class": "person-step",
                        "question": "%s's `%s` gate cannot start in your environment (%s). Fix it in your own clone's environment (for a missing "
                                    "pytest plugin: `%s/venv/bin/pip install <the plugin>`), then answer \"done\"." % (repo, gate, why, clone),
                        "default": "not fixed: the gate is listed as not verified (ENV) and the tests the change touches run by hand",
                        "evidence": why, "changes_fix": False})
    # live-model evals need dev keys, and only the person can mark an env file as dev keys only: a repo of the work with evals and no marked
    # file is asked about up front, like the sign-in. It covers missing keys only: a repo already marked is not asked about
    try:
        import profiles
        marked = profiles.dev_envs()
    except Exception:  # noqa: BLE001
        marked = {}
    needs = [r for r in _repos_of(key) if (base / r / ".git").exists() and r not in marked and (evals or _has_llm_evals)(r)]
    if needs:
        out.append({"source": "ready", "ref": "dev-keys:%s" % ",".join(needs), "class": "person-step",
                    "question": "%s carr%s live-model evals and no env file is marked dev keys only, so no prompt or agent change can be measured "
                                "against the real model. If you have a dev-only env file, mark it in your own terminal (the plugin never reads the "
                                "keys): %s; answer \"done\"." % (", ".join(needs), "ies" if len(needs) == 1 else "y",
                                                                 "; ".join("`shipwright profile dev-env --repo %s --file PATH --by NAME`" % r for r in needs)),
                    "default": "no dev keys: the evals are listed not run and every prompt change is built, not measured",
                    "evidence": "llm_evals in the playbook of %s; no dev_envs row" % ", ".join(needs), "changes_fix": False})
    # other people's open PRs for the ticket: PD-135675 (2026-11-27) found ten at its first PR, refused it as "the person's call" and stalled until
    # the person had the guard removed by hand. Whether ours goes alongside them is decided once, here, with the other questions
    try:
        import checklist
        theirs = (prs or checklist.open_prs)(key)
    except Exception:  # noqa: BLE001
        theirs = []
    if theirs:
        out.append({"source": "ready", "ref": "others-prs", "class": "product",
                    "question": "%d open PR(s) by other people already name %s:\n%s\nOpen this run's PRs alongside them?" % (len(theirs), key, checklist.pr_lines(theirs[:10])),
                    "default": "yes, alongside: each of our PRs lists theirs and says what it adds over them",
                    "evidence": "gh search prs %s (open)" % key, "changes_fix": False})
    only = os.environ.get("SHIPWRIGHT_STACK_ONLY", "")
    try:
        rows = (stacks or sw.running_stacks)(key)
    except Exception:  # noqa: BLE001
        rows = []
    rows = [r for r in rows if r.get("url") and (not only or str(r.get("name", "")).startswith(only))]
    if rows:
        url = rows[0]["url"].rstrip("/")
        log = Path(os.environ.get("SHIPWRIGHT_STACK_HOME") or Path.home() / ".ai-native") / "logs" / str(rows[0].get("name", "")) / "dotnet.log"
        try:
            # the endpoints are logged once, at startup, and the log grows for days after (12.8 MB on 2026-11-23, the line was line 4):
            # keep only the lines that name an endpoint, from the whole file, instead of its tail
            with log.open(errors="replace") as f:
                text = "".join(l for l in f if "endpoint" in l)
        except OSError:
            text = ""
        bad = unreachable(private_endpoints(text), connect)
        if bad:   # the story run of 2026-11-22: signed in, then every page waited 75 s on SpiceDB at a private address off the VPN
            out.append({"source": "ready", "ref": "network:%s" % ",".join(bad), "class": "person-step",
                        "question": "The local stack %s calls dev services on Degreed's private network that this machine cannot reach (%s), so "
                                    "every signed-in page hangs on them. Connect to the VPN, then answer \"done\"." % (rows[0].get("name", ""), ", ".join(bad)),
                        "default": "not connected: pages on the stack hang after sign-in, so criteria stay unverified",
                        "evidence": "no TCP connection to %s (from %s)" % (", ".join(bad), log), "changes_fix": False})
        # a signed-out stack is not a question: browser verification is env based. The check signs in by itself from the person's browser.env
        # (browser.autologin); with no entry the criteria that need the browser are recorded `unverified` (needs-person-sign-in) and the PR says
        # to make that file. Nobody is asked to sign in.
    return out


def unresolved(key: str) -> list:
    """The open questions while the batch is not closed: the work does not start on them."""
    return [] if batch_closed(key) else sources(key)


def _render(b: dict) -> str:
    lines = []
    for q in b.get("questions") or []:
        state = {"open": "", "answered": "  -> answered: %s" % q.get("answer", ""), "default": "  -> default taken"}.get(q.get("status"), "")
        lines.append("  %d [%s] %s\n     default: %s%s" % (q["n"], q.get("class") or "-", q["question"], q.get("default") or "-", state))
    return "\n".join(lines)


def reopen_round(key: str, why: str) -> int:
    """A closed round from earlier work on KEY (a restarted checklist, a batch planned after it) is asked again, not inherited: each answer
    becomes the question's default ("earlier answer: ..."), so the person confirms or changes it in the new round. Returns how many reopened."""
    f = _bfile(key)
    b = _read(f)
    if b.get("status") != "closed":
        return 0
    n = 0
    for q in b.get("questions") or []:
        if q.get("status") in ("answered", "default"):
            was = q.get("answer") if q.get("status") == "answered" else q.get("default")
            q["earlier"] = {"status": q["status"], "answer": was or "", "closed_at": b.get("closed_at")}
            q["default"] = "earlier answer: %s" % (was or "-")
            q["status"] = "open"
            q.pop("answer", None)
            n += 1
    b.setdefault("reopened", []).append({"at": int(time.time()), "why": why, "closed_at": b.get("closed_at")})
    b["status"] = "reopened"
    b.pop("closed_at", None)
    _write(f, b)
    _emit("batch_reopened", key=key, questions=n, why=why)
    return n


def ticket_head(key: str) -> str:
    """The first lines of a round: the ticket's status, owner and comment count. Refuses when the saved ticket's comments were not read; warns when no ticket was saved
    (nothing then records that the discussion was read) and when the ticket belongs to someone else."""
    import ticket as tk
    t = tk.saved_ticket(key)
    if t is None:
        return "WARNING: no saved ticket for %s (`shipwright triage start %s` has not run), so nothing records that its comments were read. Read it first: the comments often change the scope.\n" % (key, key)
    problem = tk.comments_problem(t)
    if problem:
        raise ValueError("%s: %s. %s" % (key, problem, tk.mcp_steps(key)))
    warn = tk.owner_warning(t)
    return tk.read_line(t) + "\n" + (("RAISE THIS FIRST: " + warn + "\n") if warn else "") + people_block(key, t)


def people_block(key: str, t: dict) -> str:
    """Who is who, for a question aimed at the ticket's author: the Jira reporter and creator (by accountId), the people the ticket tags, and every name the
    text only WRITES that was looked up (`ask person`). A name in prose is never taken for the reporter: when they differ, both are shown and the person is told."""
    import ticket as tk
    lines = tk.people_lines(t)
    named = (_read(_bfile(key)).get("people") or [])
    rep = ((t.get("people") or {}).get("reporter") or {})
    for p in named:
        same = bool(rep.get("accountId")) and rep.get("accountId") == p.get("accountId")
        lines.append("the text names \"%s\" = Jira user %s (accountId %s)%s" % (p["named"], p.get("displayName") or "?", p.get("accountId") or "?",
                     " (the reporter)" if same else (": NOT the reporter %s" % rep["displayName"]) if rep.get("displayName") else ""))
    if not lines:
        return ""
    out = "PEOPLE (tell the person who is who before asking anyone):\n" + "".join("  - %s\n" % ln for ln in lines)
    differs = [p for p in named if p.get("accountId") != rep.get("accountId")]
    if differs and rep:
        out += ("  The text names someone other than the reporter. Do not pick one from the prose: ask the reporter, and tag the named person too "
                "(`shipwright ask draft %s --template`).\n" % key)
    return out


def ask_person(key: str, named: str, account_id: str, display: str) -> str:
    """Record who a name written in the ticket text is in Jira (looked up read-only, e.g. the Atlassian MCP's user search), by accountId. Two Jira users can
    share a surname: the lookup, not the prose, decides, and the person is shown who is who."""
    if not (named.strip() and account_id.strip()):
        raise ValueError("ask person KEY --named \"NAME AS WRITTEN\" --account-id ID [--display \"JIRA DISPLAY NAME\"]")
    f = _bfile(key)
    b = _read(f)
    ppl = [p for p in b.get("people") or [] if p.get("named") != named.strip()]
    ppl.append({"named": named.strip(), "accountId": account_id.strip(), "displayName": (display or "").strip()})
    b["people"] = ppl
    _write(f, b)
    import ticket as tk
    t = tk.saved_ticket(key) or {}
    return "%s: \"%s\" is Jira user %s (accountId %s).\n%s" % (key, named.strip(), display or "?", account_id.strip(), people_block(key, t))


DROP_WORDS = re.compile(r"\b(drop(?:ped|ping)?|won'?t (?:do|build|implement)|not (?:going )?to (?:do|build|implement)|close (?:this|the) ticket|cancel(?:l?ed|l?ing)?|abandon\w*|scrap\w*)\b", re.IGNORECASE)
TIME_OF_DAY = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b")


def _draft_people(key: str, t: dict) -> list:
    rep = ((t.get("people") or {}).get("reporter") or {})
    out = [dict(rep, role="reporter")] if rep.get("accountId") else []
    seen = {p["accountId"] for p in out}
    for p in (_read(_bfile(key)).get("people") or []):
        if p.get("accountId") and p["accountId"] not in seen:
            seen.add(p["accountId"])
            out.append(dict(p, role="named in the ticket text"))
    return out


def draft_template(key: str) -> str:
    import ticket as tk
    t = tk.saved_ticket(key)
    if t is None:
        raise ValueError("no saved ticket for %s: `shipwright triage start %s` first" % (key, key))
    ppl = _draft_people(key, t)
    if not ppl:
        raise ValueError("%s has no reporter accountId saved: re-run `shipwright triage start %s` (the reporter is read from the ticket), then look up any name the text writes and record it with `shipwright ask person`" % (key, key))
    tags = " ".join("[~accountid:%s]" % p["accountId"] for p in ppl)
    return ("%s\n\n"
            "<ONE question, first: what do you want to know, in one sentence, ending in a question mark?>\n\n"
            "Why I am asking: <what the ticket's suggestion does not cover, in one or two sentences>\n\n"
            "Example:\n"
            "- 09:00 <something happens>\n"
            "- 09:30 <the next step>\n"
            "- 10:05 <what goes wrong, with the numbers>\n\n"
            "Cost of the safe version: <what it takes, as a number or a plain size>\n\n"
            "Options (reply with a number):\n"
            "1. <option, with what it costs>\n"
            "2. <option, with what it costs>\n"
            "3. <option, with what it costs>\n") % tags


def draft_problems(key: str, text: str, people: list) -> list:
    """What a question to the ticket's author must have before the person sees it; empty when it is ready to review."""
    bad = []
    body = text or ""
    for p in people:
        if "[~accountid:%s]" % p["accountId"] not in body:
            bad.append("tag %s (%s) with [~accountid:%s]" % (p.get("displayName") or "?", p["role"], p["accountId"]))
    if re.search(r"<[^<>\n]{12,}>", body):
        bad.append("fill in every <placeholder> of the template")
    paras = [x.strip() for x in re.split(r"\n\s*\n", re.sub(r"\[~accountid:[^\]]+\]", "", body)) if x.strip()]
    if not paras or not paras[0].rstrip().endswith("?"):
        bad.append("the question comes first: the first paragraph after the tags is one question ending in a question mark")
    if len(set(TIME_OF_DAY.findall(body))) < 2:
        bad.append("one concrete example as a timeline with at least two times (09:00, 09:30, ...)")
    if not re.search(r"(?im)^\W*cost\b", body):
        bad.append("a line starting \"Cost\" that states what the safe version costs")
    opts = [ln for ln in body.splitlines() if re.match(r"\s*\d+[.)]\s+\S", ln)]
    tail = [ln for ln in body.splitlines() if ln.strip()][-max(len(opts), 1) - 1:]
    if len(opts) < 2 or not (tail and re.match(r"\s*\d+[.)]\s+\S", tail[-1])):
        bad.append("end with at least two numbered options (1. 2. ...) so the author can answer with a number")
    if DROP_WORDS.search(body):
        bad.append("do not say the ticket is being dropped, cancelled or not done: the comment asks, it does not decide")
    return bad


def ask_posted(key: str, comment_id: str, again: bool = False) -> str:
    """Record the comment the person approved and Claude posted. The CLI writes nothing to Jira: this only notes that it happened and which comment."""
    if unattended():
        raise ValueError("an unattended run does not post: nobody is in the session to see or correct the comment. The draft is saved; list it as needing the person's post")
    if not (comment_id or "").strip():
        raise ValueError("ask posted KEY --comment-id ID: the id the Atlassian MCP returned for the posted comment")
    if not (home() / "triage" / key.lower() / "question-draft.md").is_file():
        raise ValueError("%s has no checked draft: `shipwright ask draft %s --file DRAFT.md` first" % (key, key))
    f = _bfile(key)
    b = _read(f)
    if b.get("asked") and not again:
        raise ValueError("%s already has a question comment posted (%s): a second one on the same ticket needs the person's word, then `--again`" % (key, b["asked"][-1]["comment_id"]))
    b.setdefault("asked", []).append({"comment_id": comment_id.strip(), "at": int(time.time())})
    _write(f, b)
    return "%s: question comment %s recorded. Do not wait for it: go on with what does not depend on the answer. When the person brings the author's reply, record it verbatim: `shipwright ask answer %s N --text \"their words\"`." % (key, comment_id.strip(), key)


def ask_draft(key: str, file: str = "", template: bool = False) -> str:
    """The question for the ticket's author, as a comment for the person to read. The CLI never writes to Jira; Claude posts that one verified comment."""
    import ticket as tk
    if template:
        return draft_template(key)
    t = tk.saved_ticket(key)
    if t is None or not file or not Path(file).is_file():
        raise ValueError("ask draft KEY --template prints the skeleton (the reporter and every named person already tagged); ask draft KEY --file DRAFT.md checks the filled one")
    text = Path(file).read_text()
    problems = draft_problems(key, text, _draft_people(key, t))
    if problems:
        raise ValueError("%s: the draft is not ready for the person:\n  - %s" % (key, "\n  - ".join(problems)))
    dest = home() / "triage" / key.lower() / "question-draft.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)
    if unattended():
        return ("%s: the draft is ready and saved at %s. This run is unattended, so it is NOT posted: list it in the final message as needing the person's post "
                "(they post it, or tell Claude to, when they are in the session).\n\n----\n%s\n----" % (key, dest, text.rstrip()))
    return ("%s: the draft is ready and saved at %s. It is NOT posted yet. Check it is clear (a fresh subagent); when it is, post it with "
            "the Atlassian MCP (one comment, nothing else), tell the person what was posted, then `shipwright ask posted %s --comment-id ID`.\n\n----\n%s\n----" % (key, dest, key, text.rstrip()))


def ask_open(key: str, from_batch: bool = False) -> str:
    f = _bfile(key)
    if not from_batch:
        import batch
        why = batch.round_refusal(key)       # several bug tickets in flight: one round for all of them, after their batch plan
        if why:
            raise ValueError(why)
    head = ticket_head(key)
    b = _read(f)
    if b.get("status") == "closed":
        raise ValueError("%s's questions were asked and the batch is closed: the work goes on with the answers and defaults (`shipwright ask show %s`)" % (key, key))
    qs = sources(key)
    try:
        qs += readiness(key)
    except Exception:  # noqa: BLE001
        pass
    seen = {(q["source"], q["ref"]) for q in b.get("questions") or []}
    for q in qs:
        if (q["source"], q["ref"]) not in seen:
            b.setdefault("questions", []).append(dict(q, n=len(b.get("questions") or []) + 1, status="open"))
    b.update({"key": key, "status": "open", "opened_at": b.get("opened_at") or int(time.time()), "session": os.environ.get("CLAUDE_CODE_SESSION_ID", "")})
    _write(f, b)
    _emit("batch_opened", key=key, questions=len(b.get("questions") or []))
    if not b.get("questions"):
        return head + ("%s: no open questions were recorded. If triage left nothing to ask, close it: `shipwright ask close %s`; otherwise record them first "
                "(`surface question`, the digest's `questions`, or `task need-human`) and open again" % (key, key))
    how = ("This run is unattended (SHIPWRIGHT_UNATTENDED=1): nobody can answer, so `shipwright ask close %s` takes each default; a question that "
           "changes a bug's fix still blocks it." % key) if unattended() else (
        "Ask the person ALL of these now, in one round: the AskUserQuestion tool (up to 4 questions per call, as many calls as it takes; "
        "the default as the first option), and wait for the answers. Record each with `shipwright ask answer %s N --text \"their words\"` "
        "(a person who says \"take the default\" has answered), then `shipwright ask close %s`. Nothing is built before the batch is closed, "
        "and nothing is asked after it." % (key, key))
    return head + "%s: %d question(s) for the person\n%s\n\n%s" % (key, len(b["questions"]), _render(b), how)


def ask_answer(key: str, n: int, text: str) -> str:
    f = _bfile(key)
    b = _read(f)
    if b.get("status") != "open":
        raise ValueError("no open question batch for %s (`shipwright ask open %s`)" % (key, key))
    q = next((x for x in b.get("questions") or [] if x.get("n") == n), None)
    text = (text or "").strip()
    if not q or not text:
        raise ValueError("ask answer KEY N --text TEXT: N is a question of the batch, the text is the person's answer in their words")
    q.update({"status": "answered", "answer": text, "answered_at": int(time.time())})
    _write(f, b)
    left = [x["n"] for x in b["questions"] if x.get("status") == "open"]
    return "%s: question %d answered%s" % (key, n, "; still open: %s" % ", ".join(map(str, left)) if left else "; all answered: `shipwright ask close %s`" % key)


def ask_close(key: str) -> str:
    f = _bfile(key)
    b = _read(f)
    if b.get("status") == "closed":
        return "%s: the batch is already closed" % key
    if b.get("status") == "reopened":
        raise ValueError("%s's earlier round was reopened (%s): ask it again first, `shipwright ask open %s`; each earlier answer is the default "
                         "the person confirms or changes" % (key, (b.get("reopened") or [{}])[-1].get("why", ""), key))
    if b.get("status") != "open":
        if sources(key):
            raise ValueError("%s has open questions and they were not asked: `shipwright ask open %s` first" % (key, key))
        b = {"key": key, "questions": [], "opened_at": int(time.time())}
    left = [q for q in b.get("questions") or [] if q.get("status") == "open"]
    if left and not unattended():
        raise ValueError("questions %s have no answer yet. Ask the person (AskUserQuestion) and record each with `shipwright ask answer %s N --text TEXT`; "
                         "\"take the default\" is an answer" % (", ".join(str(q["n"]) for q in left), key))
    for q in left:
        q["status"] = "default"
    b.update({"status": "closed", "closed_at": int(time.time())})
    _write(f, b)
    _write_back(key, b)
    answered = [q for q in b.get("questions") or [] if q.get("status") == "answered"]
    _emit("batch_closed", key=key, questions=len(b.get("questions") or []), answered=len(answered), defaults=len(left))
    return ("%s: batch closed (%d answered, %d on the default). From here the work runs to the end: no new question is asked; anything new takes a "
            "default and is listed in the PR. Apply each answer before the first item starts (criteria, switches, blocked items)." % (key, len(answered), len(left)))


def ask_show(key: str) -> str:
    b = load_batch(key)
    if not b:
        return "%s: no question batch" % key
    return "%s: batch %s\n%s" % (key, b.get("status"), _render(b))


def _write_back(key: str, b: dict) -> None:
    """The answers go back where the questions were recorded, so every later step reads them there."""
    pf = _progress_file(key)
    prog = _read(pf)
    bug_answers = {}
    for q in b.get("questions") or []:
        if q["source"] == "breakdown" and prog:
            for pq in prog.get("questions") or []:
                if pq.get("n") == q["ref"]:
                    pq["status"] = q["status"]
                    if q.get("answer"):
                        pq["answer"] = q["answer"]
        elif q["source"] == "bug" and q.get("answer"):
            bug_answers[q["ref"]] = q["answer"]
    if prog:
        _write(pf, prog)
    if bug_answers:
        try:
            import checklist
            s = checklist.load(key)
            qs = (((s.get("phase1") or {}).get("answers") or {}).get("questions") or [])
            for i, text in bug_answers.items():
                if i < len(qs):
                    qs[i]["answer"] = text
            checklist.save(key, s)
        except Exception:  # noqa: BLE001
            pass
    root, t = _task_here()
    if t and t.get("ticket") == key:
        changed = False
        for q in b.get("questions") or []:
            if q["source"] == "task":
                for nq in t.get("need_human") or []:
                    if nq.get("n") == q["ref"]:
                        nq["status"] = "answered" if q.get("answer") else "default"
                        if q.get("answer"):
                            nq["answer"] = q["answer"]
                        changed = True
        if changed:
            import taskstate as ts
            ts.save(root, t)


def waiting_for_person(session_id: str) -> bool:
    """An interactive session that opened a question batch and has not closed it is waiting for the person's answers."""
    if not session_id or unattended():
        return False
    for f in (home() / "questions").glob("*.json"):
        b = _read(f)
        if b.get("status") == "open" and b.get("session") == session_id and b.get("questions"):
            return True
    return False


def no_new_questions(key: str, what: str) -> None:
    """After the batch is closed nothing new is asked; only a stuck build or an access that cannot be had stops an item."""
    if key and batch_closed(key):
        raise ValueError("%s's questions were asked before the work began and the batch is closed, so %s is not asked now: take the default, record it "
                         "(`shipwright task default`), and list it in the PR. Only `stuck` (with what you tried) or `access-unrecoverable` stops an item." % (key, what))


# ---- items of a breakdown ------------------------------------------------------------------------------------------------------------------

def pr_strategy(doc: dict, repo: str) -> str:
    """stacked: each item its own branch cut from the previous item's branch in the repo, one PR each; whole: the repo's items on one branch, one PR."""
    s = (doc.get("pr_strategy") or {}).get(repo)
    if s in ("stacked", "whole"):
        return s
    return "stacked" if sum(1 for it in doc.get("work_items") or [] if it.get("repo") == repo) >= 3 else "whole"


def item_branch(key: str, item: str, strategy: str, jira: str = "", title: str = "") -> str:
    if strategy != "stacked":
        return "shipwright/%s" % key
    from common import branch_for
    return branch_for(key, item, jira=jira, title=title)


def item_named(key: str, item: str) -> dict:
    """What names an item's branch: the one Jira ticket it delivers (`jira`), else its title (`title`, for a short-description branch)."""
    from common import item_jira
    doc = _read(home() / "surfaces" / ("%s.json" % key))
    it = next((x for x in (doc or {}).get("work_items") or [] if x.get("id") == item), None)
    return {"jira": item_jira(it), "title": str((it or {}).get("title") or "")}


def item_jira_of(key: str, item: str) -> str:
    """The one Jira ticket the breakdown KEY's work item ITEM delivers, or "" (no breakdown, no such item, no ticket or several)."""
    return item_named(key, item)["jira"]


def in_progress(prog: dict) -> list:
    done, blocked, dropped = set(prog.get("done") or []), set(prog.get("blocked") or {}), set(prog.get("dropped") or {})
    return [i for i, r in (prog.get("items") or {}).items() if i not in done | blocked | dropped and r.get("worktree")]


def repo_items(doc: dict, prog: dict, repo: str) -> list:
    """The items of a repo that were started, in the order they started."""
    rows = [(r.get("started_at", 0), i, r) for i, r in (prog.get("items") or {}).items() if r.get("repo") == repo]
    return [(i, r) for _, i, r in sorted(rows, key=lambda x: (x[0], x[1]))]


def start_lines(key: str, doc: dict, prog: dict, it: dict) -> str:
    repo, strategy = it.get("repo") or "", pr_strategy(doc, it.get("repo") or "")
    started = repo_items(doc, prog, repo)
    init = "shipwright task init %s --kind feature --item %s" % (key, it["id"])
    if strategy == "whole" and started:
        wt = started[-1][1].get("worktree")
        return "start (whole PR for %s: same worktree and branch as %s): cd %s; %s" % (repo, started[-1][0], wt, init)
    base = started[-1][1].get("branch") if strategy == "stacked" and started else ""
    return "start (%s PR for %s): shipwright worktree new %s --repo %s%s%s; cd into it; %s" % (
        strategy, repo, key, repo, " --item %s" % it["id"] if strategy == "stacked" else "", " --base %s" % base if base else "", init)


def record_start(key: str, item: str, root, branch: str, repo: str) -> None:
    pf = _progress_file(key)
    prog = _read(pf) or {"done": [], "review": {}}
    rec = prog.setdefault("items", {}).setdefault(item, {})
    rec.update({"worktree": str(Path(root).resolve()), "branch": branch, "repo": repo})
    rec.setdefault("started_at", int(time.time()))
    _write(pf, prog)
    _emit("item_started", key=key, item=item, repo=repo)


def done_gate(key: str, item: str, prog: dict, stack_root=None) -> dict:
    """Why ITEM is not finished, or its summary. An item is done when its own task is done and it was checked on the running local stack."""
    import taskstate as ts
    rec = (prog.get("items") or {}).get(item) or {}
    wt = rec.get("worktree")
    if not wt:
        raise ValueError("%s %s was never started (`shipwright task init %s --item %s` in its worktree): nothing to finish" % (key, item, key, item))
    root, t = ts.find_task(Path(wt))
    if not t or t.get("item") != item:
        archived = Path(wt) / ".shipwright" / "items" / ("%s.json" % item)
        t = _read(archived) if archived.is_file() else None
        if not t:
            raise ValueError("no task for %s in %s" % (item, wt))
    problems = list(ts.unmet(t))
    try:   # the repo's own review must have run on the item's final commit
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=wt, capture_output=True, text=True).stdout.strip()
        stale = ts.repo_review_stale_reason(t, head)
        if stale:
            problems.append(stale)
    except OSError:
        pass
    if t.get("local_env"):
        acc = (t.get("access") or {}).get("profile", "")
        no_stack_here = stack_root is not None and not (Path(stack_root) / (t.get("playbook") or "")).exists()
        if not acc.startswith("local-stack:") and not (no_stack_here and (t.get("local_attempt") or {}).get("reason")):
            problems.append("the item was not run on the local stack: `shipwright stack use` in its worktree (it puts this branch and the breakdown's "
                            "finished branches of the other repos on the stack), then check each criterion against the stack URL")
    items = ts.criteria_items((t.get("criteria") or {}).get("text", ""))
    checks = t.get("criteria_checks") or {}
    import re
    on_stack = lambda c: bool(re.match(r"(https?://)?(localhost|127\.0\.0\.1|\[::1\])\b", str((c or {}).get("env", ""))))
    # a pass counts as verified only when it ran against the stack: the story run of 2026-11-22 marked every criterion pass with
    # `--env unit-test` and the breakdown showed "4 of 4 passed on the stack" while nobody could sign in there
    passed = sum(1 for n in range(1, len(items) + 1) if (checks.get(str(n)) or {}).get("result") == "pass" and on_stack(checks.get(str(n))))
    unit = sum(1 for n in range(1, len(items) + 1) if (checks.get(str(n)) or {}).get("result") == "pass" and not on_stack(checks.get(str(n))))
    unver = [n for n in range(1, len(items) + 1) if (checks.get(str(n)) or {}).get("result") == "unverified"]
    signin = [n for n in unver if str((checks.get(str(n)) or {}).get("reason", "")).startswith("needs-person-sign-in")]
    url = ((t.get("stack") or {}).get("url") or "").rstrip("/")
    if signin and url:
        try:
            import sw
            if sw.browser_check(host=url).get("signed_in"):
                problems.append("criteria %s were recorded needs-person-sign-in, but %s is signed in now: check them against it"
                                % (", ".join(map(str, signin)), url))
        except Exception:  # noqa: BLE001
            pass
    if problems:
        raise ValueError("%s %s is not finished:\n- %s" % (key, item, "\n- ".join(problems)))
    return {"passed": passed, "unit": unit, "unverified": len(unver), "criteria": len(items), "verified": passed > 0 or not items,
            "reasons": sorted({str((checks.get(str(n)) or {}).get("reason", "")).split(":")[0] for n in unver}), "stack": (t.get("stack") or {}).get("name", ""),
            "branch": rec.get("branch", ""), "started_at": rec.get("started_at", 0)}


def _emit(event: str, **fields) -> None:
    try:
        import telemetry
        telemetry.emit(event, **fields)
    except Exception:  # noqa: BLE001
        pass


def main(a: list) -> int:
    sub, key = (a[1] if len(a) > 1 else ""), (a[2] if len(a) > 2 else "")
    arg = lambda f: a[a.index(f) + 1] if f in a and a.index(f) + 1 < len(a) else ""
    try:
        if sub == "open":
            print(ask_open(key))
        elif sub == "answer":
            n = a[3] if len(a) > 3 else ""
            if not n.isdigit():
                raise ValueError("ask answer KEY N --text TEXT")
            print(ask_answer(key, int(n), arg("--text")))
        elif sub == "close":
            print(ask_close(key))
        elif sub == "show":
            print(ask_show(key))
        elif sub == "person":
            print(ask_person(key, arg("--named"), arg("--account-id"), arg("--display")))
        elif sub == "posted":
            print(ask_posted(key, arg("--comment-id"), "--again" in a))
        elif sub == "draft":
            print(ask_draft(key, arg("--file"), "--template" in a))
        else:
            print("usage: shipwright ask open|answer|close|show|person|draft|posted KEY [N --text TEXT]", file=sys.stderr)
            return 1
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    return 0
