#!/usr/bin/env python3
"""shipwright step: one ordered checklist per ticket, worked one item at a time, each item closed only on evidence the code has checked.

    shipwright step start KEY [--kind bug|confirm] [--force] [--cause-only] [--reopen]   begin the checklist for a ticket (--cause-only: the person asked only for the cause; the run may stop after item 8)
        a ticket that is already fixed (a finished Shipwright task, or commits on origin/main naming it) gets the confirm checklist instead of the
        bug one: the fix is proven red-before, green-after, never assumed. --reopen: a requested change on that fix (or a fix proven not to work).
    shipwright step [KEY]                                the current item: what to do and what closes it
    shipwright step list [KEY]                           every item with its state
    shipwright step done N [KEY] EVIDENCE...             add evidence to the current item; it closes when its needs are met
    shipwright step verify "CLAIM" --result confirmed|refuted|unconfirmed EVIDENCE... [--instead T] [--missing T] [--item N] [KEY]
    shipwright step skip N --reason TEXT [KEY]           only items marked skippable
    shipwright step probe [KEY]                          before any work: is a signed-in browser on staging ready, and is the local stack set up?
                                                         The CLI records what it found (item 3 and the browser checks read it)
    shipwright step facts [KEY] --repo NAME... --proof ACn=unit|browser-local|api-local|eval|none... --datadog "query=..; env=..; window=..; count=N" | --datadog-none TEXT
                         --docs REPO:PATH... | --docs-none TEXT [--reuse TEXT] [--decided TEXT]
                                                         phase 1: every data point the build needs, checked; item 9 refuses without it
    shipwright step questions                            the question digest every bug answers before the build (checklists/fix-questions.json)
    shipwright step need N --reason TEXT [KEY]           add an optional item to this ticket's plan (items 4, 6, 7, 8 run only when a recorded
                                                         fact calls for them: a slow red run, a regression, a cause not shown by a run)
    shipwright step block N --reason TEXT [KEY]          only items marked blockable: the flow stops here, the reason goes to the person
    shipwright step unblock N --decision TEXT [KEY]      the person decided: record it and reopen the blocked item
    shipwright step block N --ask CLASS --reason TEXT    any item: the next step needs a decision only a person may take
                                                         (CLASS: auth, schema, prompts, personal-data, production, deploy, merge, product)

EVIDENCE (repeatable, combined freely):
    --cite PATH:LINE --quote TEXT [--repo DIR] [--ref REF]   the quote must be on that line (+/-2); REF reads through git; before the worktree exists it defaults to origin/main
    --run CMD --expect fail|pass [--symptom TEXT] [--cwd DIR] [--timeout S] [--static]
                                                             --static: the command reads the code instead of running it
                                                             (recorded, and refused where an item says it must execute)
                                                             runs it; a fail must show the symptom in its output, and a missing
                                                             command, a missing test runner or a timeout is never a valid fail
    --red-on-main CMD --test PATH... --symptom TEXT          item 10: the test files are copied into a copy of main's code and CMD must fail
                                                             there with the symptom (the test may be written after the fix)
    --file PATH                                              exists, has content, has the item's sections
    --gates                                                  item 12: the gates the CLI ran (or its background job) all pass, on the code as it is now
    --repro FILE                                             a browser reproduction on staging: reproduction.json with status reproduced,
                                                             surface browser, a staging URL, steps and screenshots that exist (hashed)
    --worktree PATH                                          a branch (not main) that contains origin/main
    --commit                                                 the worktree has no uncommitted changes and HEAD is on a remote branch
    --pr URL                                                 an open draft PR whose head is the worktree's HEAD
    --clean PATTERN                                          no added line in the change contains it
    --note TEXT                                              text, accepted only where an item needs a note

State: $SHIPWRIGHT_HOME/tasks/KEY/checklist.json. Every closing, skip, block, stale item and verification is appended to
$SHIPWRIGHT_HOME/tasks/KEY/scratchpad.md with the date and its evidence, so the journey is written even when nobody writes it.
Items marked `fresh` are reopened when the worktree's content changes after they closed. Standard library only.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ASK_CLASSES as COMMON_ASK, KEY_RE, ask_class, home  # noqa: E402
import redact  # noqa: E402
import telemetry  # noqa: E402

TEMPLATES = Path(__file__).resolve().parent.parent / "checklists"
RUN_TIMEOUT = 900
NOT_A_RED = (124, 126, 127)            # timeout, not executable, not found: the command never ran the bug's path
DID_NOT_RUN = re.compile(r"No module named '?(pytest|jest|unittest|nose)|can't open file|command not found|No such file or directory: '[^']*(pytest|jest|npm|npx|dotnet)"
                         r"|no tests ran|No tests found|ERROR: file or directory not found|Unknown command|is not recognized as an internal", re.IGNORECASE)
CLOSED = ("done", "skipped")
MAX_ROUNDS = 2                         # research 2026-11-18: retries pay off in the first two rounds; after that the run hands over
ASK_CLASSES = COMMON_ASK + ("duplicate", "stuck")   # the person's decisions (one list with the task) plus duplicate (another PR) and stuck: a real dead end (no access, a service down), with what was tried


class StepError(ValueError):
    pass


# ---------------------------------------------------------------- state

def task_dir(key: str) -> Path:
    return home() / "tasks" / key


def state_path(key: str) -> Path:
    return task_dir(key) / "checklist.json"


def template(kind: str) -> dict:
    f = TEMPLATES / ("%s.json" % kind)
    if not f.is_file():
        raise StepError("no checklist for kind %r (have: %s)" % (kind, ", ".join(sorted(p.stem for p in TEMPLATES.glob("*.json")))))
    return json.loads(f.read_text())


def load(key: str) -> dict:
    f = state_path(key)
    if not f.is_file():
        raise StepError("no checklist for %s: shipwright step start %s --kind bug" % (key, key))
    try:
        s = json.loads(f.read_text())
    except ValueError as e:
        raise StepError("%s cannot be read (%s)" % (f, e))
    if not isinstance(s, dict) or not isinstance(s.get("items"), list):
        raise StepError("%s is not a checklist" % f)
    return s


def save(key: str, s: dict) -> None:
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if sid and sid not in s.setdefault("sessions", []):
        s["sessions"] = (s["sessions"] + [sid])[-10:]   # the sessions that worked this checklist: the Stop hook holds only those, never an unrelated one
    f = state_path(key)
    f.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(f.parent), prefix=".checklist.")
    with os.fdopen(fd, "w") as fh:
        fh.write(json.dumps(s, indent=1))
    os.replace(tmp, f)


def exists(key: str) -> bool:
    return bool(key) and state_path(key).is_file()


def repos_root() -> Path:
    return Path(os.environ.get("SHIPWRIGHT_REPOS_ROOT") or Path.home() / "Degreed")


SKIPPED: list = []          # repos main_commits did not search (the plugin's own), for the start line


def plugin_version() -> str:
    try:
        return json.loads((TEMPLATES.parent / ".claude-plugin" / "plugin.json").read_text()).get("version", "?")
    except (OSError, ValueError):
        return "?"


def _own_repo() -> str:
    """The git common dir of the repo this plugin runs from (a checkout of shipwright-plugin), or ""."""
    try:
        r = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=str(Path(__file__).resolve().parent), capture_output=True, text=True, timeout=10)
        return str((Path(__file__).resolve().parent / r.stdout.strip()).resolve()) if r.returncode == 0 and r.stdout.strip() else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def main_commits(key: str, run=subprocess.run, days: int = 365) -> list:
    """Commits on origin/main in the person's clones whose message names KEY: someone may already have fixed it. ["repo sha subject", ...]"""
    out, seen = [], set()
    SKIPPED.clear()
    root = repos_root()
    try:
        dirs = sorted(d for d in root.iterdir() if (d / ".git").exists())
    except OSError:
        return out
    word = re.compile(r"(?<![\w-])%s(?![\w])" % re.escape(key), re.I)
    for d in dirs:
        try:
            common = _git(["rev-parse", "--git-common-dir"], str(d), run).stdout.strip()
            common = str((d / common).resolve()) if common else str(d)
            if common in seen:
                continue                    # a second worktree of a clone already searched
            seen.add(common)
            url = _git(["remote", "get-url", "origin"], str(d), run).stdout.strip().lower()
            plugin = _git(["cat-file", "-e", "origin/main:plugins/shipwright/.claude-plugin/plugin.json"], str(d), run).returncode == 0
            if common == _own_repo() or plugin or re.search(r"shipwright|claude-plugins|degreed-harness", url):
                SKIPPED.append(d.name)
                continue                    # the plugin's own repo: a TODO naming a ticket is not a fix (AIDATASCI-5083 run, 2026-11-18)
            r = run(["git", "log", "origin/main", "-i", "--grep", key, "--since=%d.days" % days, "--format=%h %s", "-n", "5"],
                    cwd=str(d), capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            continue
        out += ["%s %s" % (d.name, l) for l in (r.stdout or "").splitlines() if word.search(l)]
    return out


def open_prs(key: str, run=subprocess.run, own=()) -> list:
    """Open PRs in the GitHub org whose title names KEY: someone may already be fixing it (PD-135540 had two, and a run proposed the same changes as a
    third). One search for the whole org, so repos with no clone count too. [{"repo", "number", "title", "url", "author", "draft"}]; PRs in `own` are left out."""
    org = os.environ.get("SHIPWRIGHT_GH_ORG", "degreed")
    if not org:
        return []
    try:
        r = run(["gh", "search", "prs", key, "--owner", org, "--state", "open", "--limit", "20", "--json", "number,title,url,author,repository,isDraft"],
                capture_output=True, text=True, timeout=30)
        rows = json.loads(r.stdout or "[]") if r.returncode == 0 else []
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    word = re.compile(r"(?<![\w])%s(?![\w])" % re.escape(key), re.I)
    out = []
    for x in rows if isinstance(rows, list) else []:
        if isinstance(x, dict) and x.get("url") not in own and word.search(x.get("title") or ""):
            out.append({"repo": (x.get("repository") or {}).get("name", ""), "number": x.get("number"), "title": x.get("title") or "", "url": x.get("url") or "",
                        "author": (x.get("author") or {}).get("login", ""), "draft": bool(x.get("isDraft"))})
    return out


def pr_lines(prs: list) -> str:
    return "\n".join("  %s#%s %s (%s%s) %s" % (x["repo"], x["number"], x["title"][:70], x["author"], ", draft" if x["draft"] else "", x["url"]) for x in prs)


def already_fixed(key: str, run=subprocess.run) -> str:
    """Why KEY looks fixed already (a finished Shipwright task with its PR, or commits on origin/main naming it), or "". Looking fixed is a claim to prove, not a result."""
    try:
        import resume
        f = resume.finished(key)
    except Exception:  # noqa: BLE001
        f = {}
    if f and f.get("pr"):                        # finished with no PR (works as designed, nothing to change) has no fix to prove
        return "Shipwright already finished %s (%s, %s)" % (key, f.get("status", "done"), f["pr"])
    hits = main_commits(key, run)
    if hits:
        return "origin/main already has commits naming %s: %s" % (key, "; ".join(hits[:3]))
    try:
        own = (json.loads((task_dir(key) / "state.json").read_text()).get("pr"),)   # this ticket's own Shipwright PR is not someone else's
    except (OSError, ValueError, AttributeError):
        own = ()
    prs = open_prs(key, run, own=own)
    if prs:
        return ("%d open PR(s) already name %s, not merged:\n%s\nProve the fix on that PR's head (item 2: `git -C CLONE fetch origin pull/N/head:pr-N`, then "
                "`--fix pr-N --repo CLONE`); with several, the most recently updated one first, and say in item 2 why that one" % (len(prs), key, pr_lines(prs)))
    return ""


def start(key: str, kind: str = "", force: bool = False, cause_only: bool = False, reopen: bool = False, run=subprocess.run) -> dict:
    """Begin KEY's checklist. A bug that looks fixed gets the confirm checklist instead (the note on the returned state says why), unless --reopen."""
    if not KEY_RE.match(key or ""):
        raise StepError("%r is not a ticket key like PD-12345 (pasted text gets one from `shipwright triage start --text FILE`)" % key)
    kind, note = kind or "bug", ""
    if kind == "bug" and not reopen and not cause_only:
        why = already_fixed(key, run)
        if why:
            kind = "confirm"
            note = ("%s. Looking fixed is a claim, not a result: started the confirm checklist instead, and the run ends only when it is closed "
                    "(red before the fix, green on it, a verdict). A change the person asked for on that fix, or a fix proven not to work: "
                    "`shipwright step start %s --kind bug --reopen`, as work on the same PR." % (why, key))
            if "open PR(s)" in why:
                note += (" These PRs are other people's work in progress: the verdict goes to the person with the PR links, and a PR of this run's own "
                         "for the same ticket opens only when the person asks for one (`shipwright task pr` refuses until then).")
    if exists(key):
        old = load(key)
        if old.get("kind") == kind and not force:
            raise StepError("%s already has a %s checklist (shipwright step %s shows where it stands; --force starts over)" % (key, kind, key))
        if old.get("kind") == "confirm" and current(old) is not None and not force:
            raise StepError("the confirm checklist of %s has no verdict yet (item %d is open): close it first (`shipwright step %s`); its verdict, "
                            "not a guess, decides whether the fix needs more work. A fix that stays red on item 4 is skipped there with the output, "
                            "and the verdict is 'not fixed'" % (key, current(old)["id"], key))
        keep = task_dir(key) / ("checklist.%s.%s.json" % (old.get("kind", "old"), time.strftime("%Y%m%d%H%M%S")))
        state_path(key).rename(keep)        # kept, never deleted: its evidence may close items of the new one
        journal(key, "[checklist] the earlier %s checklist was kept as %s" % (old.get("kind", ""), keep.name))
    tpl = template(kind)
    s = {"ticket": key, "kind": kind, "started": _today(), "started_ts": time.time(), "items": [
        {"id": it["id"], "title": it["title"], "status": "open", "evidence": []} for it in tpl["items"]], "verifications": [],
         **({"cause_only": True} if cause_only else {})}
    save(key, s)
    telemetry.emit("checklist_started", key=key, kind=kind, items=len(s["items"]), version=plugin_version())
    journal(key, "[checklist] started the %s checklist (%d items)%s" % (kind, len(s["items"]), ": " + note.split(". Looking")[0] if note else ""))
    journal(key, "[checklist] plugin %s; looked for earlier fixes in %s%s" % (plugin_version(), repos_root(),
                                                                           "; not searched (the plugin's own repo): " + ", ".join(SKIPPED) if SKIPPED else ""))
    if note:
        s["note"] = note
    return s


def spec(s: dict, n: int) -> dict:
    for it in template(s["kind"])["items"]:
        if it["id"] == n:
            return it
    raise StepError("the %s checklist has no item %s" % (s["kind"], n))


def item(s: dict, n: int) -> dict:
    for it in s["items"]:
        if it["id"] == n:
            return it
    raise StepError("no item %s" % n)


def current(s: dict):
    """The first item that is not closed (a blocked item stays current: the flow stops there)."""
    return next((it for it in s["items"] if it["status"] not in CLOSED), None)


def blocked(s: dict):
    it = current(s)
    return it if it and it["status"] == "blocked" else None


def worktree(s: dict) -> str:
    for it in s["items"]:
        for e in it.get("evidence", []):
            if e.get("kind") == "worktree" and e.get("ok"):
                return e["path"]
    return ""


# ---------------------------------------------------------------- journal (the scratchpad)

def _today() -> str:
    return datetime.date.today().isoformat()


def journal(key: str, line: str) -> None:
    d = task_dir(key)
    d.mkdir(parents=True, exist_ok=True)
    with (d / "scratchpad.md").open("a") as fh:
        fh.write("- %s %s\n" % (_today(), redact.text(line).replace("\n", " ")))


def _brief(e: dict) -> str:
    k = e["kind"]
    if k == "cite":
        return "%s:%s \"%s\"%s" % (e["path"], e["line"], e["quote"][:80], " @" + e["ref"] if e.get("ref") else "")
    if k == "run":
        cmd = e["cmd"] if len(e["cmd"]) <= 240 else e["cmd"][:120] + " ... " + e["cmd"][-110:]
        return "`%s` exit %s (expected %s%s)%s" % (cmd, e["exit"], e["expect"], ", symptom %r" % e["symptom"][:80] if e.get("symptom") else "",
                                                   " [static: reads the code, does not run it]" if e.get("static") else "")
    if k == "file":
        return e["path"]
    if k == "gates":
        return "gates run by the CLI: %s" % ", ".join("%s %s" % (g, "pass" if x == 0 else "exit %s" % x) for g, x in (e.get("gates") or {}).items())
    if k == "repro":
        return "browser reproduction %s on %s, %d screenshot(s)" % (e.get("status") or "?", e.get("env") or "?", len(e.get("screenshots") or {}))
    if k == "worktree":
        return "%s on %s, base %s" % (e["path"], e.get("branch", "?"), e.get("base", "?")[:9])
    if k == "commit":
        return "commit %s pushed" % e.get("head", "?")[:9]
    if k == "pr":
        ci = e.get("ci") or {}
        return e.get("url", "") + (" (CI: %d passing, %d pending, %d failing)" % (ci.get("passing", 0), ci.get("pending", 0), len(ci.get("failing") or [])) if ci and not ci.get("unknown") else "")
    if k == "clean":
        return "no added line contains %r" % e["pattern"]
    if k == "fix":
        return "fix %s (%s) in %s, before it %s%s%s" % (e.get("sha", "?")[:9], e.get("ref", ""), e.get("repo", ""), e.get("before", "?")[:9],
                                                  ", merged" if e.get("merged") else "", ", changes the UI: item 6 checks it in a browser" if e.get("ui") else "")
    return e.get("text", "")[:160]


# ---------------------------------------------------------------- evidence checks

def _git(args, cwd, run=subprocess.run, env=None):
    return run(["git"] + args, cwd=cwd, capture_output=True, text=True, env=env)


def fingerprint(wt: str, run=subprocess.run) -> str:
    """The content of the worktree as a git tree id, the same before and after a commit of the same files; `.shipwright/` is left out."""
    if not wt or not Path(wt).is_dir():
        return ""
    fd, idx = tempfile.mkstemp(prefix="sw-index.")
    os.close(fd)
    os.unlink(idx)
    env = dict(os.environ, GIT_INDEX_FILE=idx)
    try:
        if _git(["read-tree", "HEAD"], wt, run, env).returncode != 0:
            return ""
        _git(["add", "-A", "--", ".", ":(exclude).shipwright"], wt, run, env)
        r = _git(["write-tree"], wt, run, env)
        return r.stdout.strip() if r.returncode == 0 else ""
    finally:
        if os.path.exists(idx):
            os.unlink(idx)


def cite_default_ref(spec_: str, repo: str = "", run=subprocess.run) -> str:
    """Before the worktree exists a cite is a claim about main, so it reads origin/main through git when the folder is a clone that has it.
    PD-138652 rerun: the person's clone had another branch out, and a correct cite read from main was refused against that branch's file."""
    m = re.match(r"^(.+):(\d+)$", spec_ or "")
    path = m.group(1) if m else ""
    base = repo or (os.path.dirname(path) if os.path.isabs(path) else "") or os.getcwd()
    try:
        return "origin/main" if _git(["rev-parse", "--verify", "--quiet", "origin/main"], base, run).returncode == 0 else ""
    except OSError:
        return ""


def check_cite(spec_: str, quote: str, repo: str = "", ref: str = "", run=subprocess.run) -> dict:
    m = re.match(r"^(.+):(\d+)$", spec_ or "")
    if not m or not (quote or "").strip():
        raise StepError("--cite needs PATH:LINE and --quote TEXT (a few words that are on that line)")
    path, line = m.group(1), int(m.group(2))
    base = repo or os.getcwd()
    e = {"kind": "cite", "path": path, "line": line, "quote": quote, "repo": base, "ref": ref, "ok": False}
    if ref:
        if os.path.isabs(path):                     # git show wants the path inside the repo
            top = _git(["rev-parse", "--show-toplevel"], os.path.dirname(path), run).stdout.strip()
            if top:
                base, path = top, os.path.relpath(os.path.realpath(path), os.path.realpath(top))
        r = _git(["show", "%s:%s" % (ref, path)], base, run)
        if r.returncode != 0:
            e["why"] = "git show %s:%s failed: %s" % (ref, path, (r.stderr or "").strip()[:120])
            return e
        text = r.stdout
    else:
        f = Path(path) if os.path.isabs(path) else Path(base) / path
        if not f.is_file():
            e["why"] = "no such file: %s" % f
            return e
        text = f.read_text(errors="replace")
    lines = text.splitlines()
    norm = lambda s: " ".join(s.split())  # noqa: E731
    window = lines[max(0, line - 3): line + 2]
    e["ok"] = any(norm(quote) in norm(x) for x in window)
    if not e["ok"]:
        e["why"] = "the quote is not on line %d (+/-2); line %d is: %s" % (line, line, norm(lines[line - 1])[:120] if 0 < line <= len(lines) else "(past the end)")
    return e


def check_run(cmd: str, expect: str, cwd: str = "", timeout: int = RUN_TIMEOUT, run=subprocess.run, wt: str = "", symptom: str = "") -> dict:
    if expect not in ("fail", "pass"):
        raise StepError("--run needs --expect fail or --expect pass")
    if expect == "fail" and not (symptom or "").strip():
        raise StepError("a run expected to fail needs --symptom TEXT: words of the reported symptom its output must contain (the error text, the wrong value), "
                        "so a red for another reason (a missing tool, a typo) is not taken for the bug")
    cwd = cwd or os.getcwd()
    e = {"kind": "run", "cmd": cmd, "expect": expect, "cwd": cwd, "ok": False, **({"symptom": symptom} if symptom else {})}
    t0 = datetime.datetime.now()
    try:
        r = run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        code, out = r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        code, out = 124, "timed out after %ss" % timeout
    e["exit"] = code
    e["seconds"] = round((datetime.datetime.now() - t0).total_seconds(), 1)
    e["tail"] = redact.text("\n".join(out.strip().splitlines()[-25:]))
    if expect == "pass":
        e["ok"] = code == 0
    else:
        norm = lambda x: " ".join(x.split())  # noqa: E731
        miss = DID_NOT_RUN.search(out)
        e["ok"] = code != 0 and code not in NOT_A_RED and not miss and norm(symptom) in norm(out)
        if code in NOT_A_RED:
            e["why"] = "exit %s means the command did not run (not found, not executable or timed out), so it is not a red on the bug" % code
        elif miss:
            e["why"] = "the output says the command itself did not run (%r), so it is not a red on the bug" % miss.group(0)
        elif code != 0 and norm(symptom) not in norm(out):
            e["why"] = "it failed, but its output does not contain the symptom %r: it may be failing for another reason" % symptom[:80]
    if not e["ok"] and "why" not in e:
        e["why"] = "exit %s, expected %s" % (code, expect)
    if wt and str(Path(cwd).resolve()).startswith(str(Path(wt).resolve())):
        e["fingerprint"] = fingerprint(wt, run)
    files = named_files(cmd, cwd)
    if files:
        e["files"] = files
    return e


NAMED = re.compile(r"(?:^|[\s'\"=])((?:/|\./|~/)?[\w@./~-]+\.(?:sh|bash|py|ts|tsx|js|mjs|cjs|cs))(?=$|[\s'\";:])")


def named_files(cmd: str, cwd: str) -> dict:
    """{path as written: sha256} for each script or test file the command names that exists: what a later run must still run to be the same loop."""
    out = {}
    for tok in NAMED.findall(cmd or ""):
        f = Path(os.path.expanduser(tok))
        f = f if f.is_absolute() else Path(cwd or os.getcwd()) / f
        try:
            out[tok] = hashlib.sha256(f.read_bytes()).hexdigest()
        except OSError:
            pass
    return out


STAGING = re.compile(r"https?://(staging\.degreed\.com|[\w-]+\.staging\.degreed\.dev)\b", re.IGNORECASE)
IMAGE = re.compile(r"\.(png|jpe?g|webp|gif|webm|mp4)$", re.IGNORECASE)


def check_repro(path: str, started_ts: float = 0) -> dict:
    """A browser reproduction on staging (reproduction.json from the reproducer, `shipwright:browser-verify` step 5): status reproduced, a staging URL,
    the steps, and screenshots that exist (hashed, so they cannot be swapped later). Written in this run."""
    f = Path(path).expanduser()
    e = {"kind": "repro", "path": str(f), "ok": False}
    try:
        r = json.loads(f.read_text())
    except (OSError, ValueError) as x:
        e["why"] = "cannot read %s as JSON (%s)" % (f, str(x)[:80])
        return e
    if started_ts and f.stat().st_mtime < started_ts:
        e["why"] = "the reproduction was written before this checklist started: confirm the bug again in this run"
        return e
    env = " ".join(str(r.get(k) or "") for k in ("environment", "url"))
    shots = [x for x in (r.get("evidence") or r.get("screenshots") or []) if isinstance(x, str) and IMAGE.search(x)]
    found = {}
    for x in shots:
        p = Path(x).expanduser()
        p = p if p.is_absolute() else f.parent / p
        if p.is_file():
            found[x] = hashlib.sha256(p.read_bytes()).hexdigest()
    e.update(status=r.get("status"), surface=r.get("surface"), env=STAGING.search(env).group(0) if STAGING.search(env) else "", screenshots=found)
    if r.get("status") != "reproduced":
        e["why"] = "status is %r: the bug is confirmed only when the reported symptom appeared (reproduced)" % r.get("status")
    elif r.get("surface") != "browser":
        e["why"] = "surface is %r: this proof is the bug seen in a browser" % r.get("surface")
    elif not e["env"]:
        e["why"] = "the environment names no staging URL (https://staging.degreed.com): a bug is confirmed on staging, which runs main"
    elif not (r.get("steps") or []):
        e["why"] = "no steps: say what was clicked, in order, so a person can do it again"
    elif not found:
        e["why"] = "no screenshot that exists next to the file: the symptom on screen is the evidence"
    else:
        e["ok"] = True
    return e


def base_copy(wt: str, run=subprocess.run) -> Path:
    """A detached copy of the worktree's base (its merge base with origin/main), made once and reused: the code as it was before the fix."""
    mb = _git(["merge-base", "origin/main", "HEAD"], wt, run).stdout.strip()
    if not mb:
        raise StepError("origin/main does not resolve in %s: fetch it" % wt)
    d = home() / "base-copies" / ("%s-%s" % (Path(wt).name, mb[:10]))
    if not (d / ".git").exists():
        d.parent.mkdir(parents=True, exist_ok=True)
        r = _git(["worktree", "add", "-q", "--detach", str(d), mb], wt, run)
        if r.returncode:
            raise StepError("could not make a copy of the base: %s" % (r.stderr or r.stdout).strip()[:160])
        try:
            import worktree
            common = Path(wt) / _git(["rev-parse", "--git-common-dir"], wt, run).stdout.strip()
            worktree.prepare(common.resolve().parent, d, run=run)     # node_modules from the person's clone, as for the worktree
        except Exception:  # noqa: BLE001
            pass
    return d


def inside(root: str, path: str) -> str:
    """PATH (absolute, or relative to ROOT) as a path relative to ROOT, refused when it resolves outside ROOT (`..`, another folder, a symlink out).
    A run gave an absolute --test path; joined onto the copy it named the worktree's own file, and the clean-up deleted it (AIDATASCI bench run)."""
    r = Path(root).resolve()
    p = Path(path) if os.path.isabs(path) else r / path
    try:
        return str(p.resolve().relative_to(r))
    except ValueError:
        raise StepError("%s is outside %s: give a path inside the worktree" % (path, root))


def check_red_on_main(cmd: str, tests: list, symptom: str, wt: str, timeout: int = RUN_TIMEOUT, run=subprocess.run) -> dict:
    """The bug's test is red on main's code, whenever it was written: the test files are copied from the worktree into a copy of the base and the command
    runs there. The copy is put back afterwards, so the base stays main's code."""
    if not wt:
        raise StepError("--red-on-main needs the worktree from item 9")
    if not tests:
        raise StepError("--red-on-main needs --test PATH for each test file the command runs (relative to the worktree)")
    base = base_copy(wt, run)
    rels = [inside(wt, t) for t in tests]                 # every path, absolute or relative, is resolved to one inside the worktree first
    copied = []
    for t in rels:
        src, dst = Path(wt) / t, base / t
        if not src.is_file():
            raise StepError("--test %s: no such file in the worktree" % t)
        inside(str(base), str(dst))                       # and its target inside the copy, never anywhere else
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
        copied.append(t)
    try:
        e = check_run(cmd, "fail", str(base), timeout, run, "", symptom)
    finally:
        for t in copied:                         # back to main's code: a tracked file is restored, a new one removed
            if _git(["checkout", "--", t], str(base), run).returncode != 0:
                try:
                    (Path(base) / inside(str(base), str(base / t))).unlink()   # only a file inside the copy is ever removed
                except (OSError, StepError):
                    pass
    e["red_on_main"] = True
    e["cwd"] = str(base)
    e["files"] = {t: hashlib.sha256((Path(wt) / t).read_bytes()).hexdigest() for t in copied}
    return e


def check_gates(wt: str, run=subprocess.run) -> dict:
    """The gates the CLI ran (`shipwright task gates`, or its background job): every required gate passes, no job is still running, and the results
    describe the worktree as it is now (the content they ran on is recorded with them)."""
    e = {"kind": "gates", "ok": False}
    if not wt:
        e["why"] = "no worktree yet (item 9)"
        return e
    try:
        t = json.loads((Path(wt) / ".shipwright" / "task.json").read_text())
    except (OSError, ValueError):
        e["why"] = "no task in the worktree: `shipwright task init` first"
        return e
    job = Path(wt) / ".shipwright" / "gates-job.json"
    if job.is_file():
        try:
            os.kill(int(json.loads(job.read_text()).get("pid")), 0)
            e["why"] = "the gates are still running: `shipwright task gates --status`"
            return e
        except (OSError, ValueError, TypeError):
            pass
    import taskstate
    gates = t.get("gates") or {}
    req = t.get("required_gates") or []
    failed = [g for g in req if not taskstate.gate_ok(gates.get(g))]
    now = fingerprint(wt, run)
    e.update(gates={g: (gates.get(g) or {}).get("exit") for g in req}, tree=t.get("gates_tree", ""))
    if not req or not gates:
        e["why"] = "no gate results: run `shipwright task gates` (or `--start` for a long run)"
    elif failed:
        e["why"] = "gate(s) failed: %s" % ", ".join(failed)
    elif not t.get("gates_tree") or t["gates_tree"] != now:
        e["why"] = "the gate results describe older code (the worktree changed since): run the gates again"
    else:
        e["ok"] = True
    return e


def check_file(path: str, sections=()) -> dict:
    f = Path(path).expanduser()
    e = {"kind": "file", "path": str(f), "ok": False}
    if not f.is_file():
        e["why"] = "no such file"
        return e
    text = f.read_text(errors="replace")
    if len("".join(text.split())) < 20:
        e["why"] = "the file is (nearly) empty"
        return e
    low = text.lower()
    missing = [s for s in sections if s.lower() not in low]
    e["ok"] = not missing
    if missing:
        e["why"] = "missing section(s): %s" % ", ".join(missing)
    return e


def check_worktree(path: str, run=subprocess.run) -> dict:
    p = str(Path(path).expanduser().resolve())
    e = {"kind": "worktree", "path": p, "ok": False}
    br = _git(["rev-parse", "--abbrev-ref", "HEAD"], p, run)
    if br.returncode != 0:
        e["why"] = "not a git checkout"
        return e
    e["branch"] = br.stdout.strip()
    if e["branch"] in ("main", "master", "HEAD"):
        e["why"] = "on %s: the work goes on its own branch (shipwright worktree new)" % e["branch"]
        return e
    base = _git(["rev-parse", "origin/main"], p, run)
    if base.returncode != 0:
        e["why"] = "origin/main does not resolve here (fetch it): the base cannot be checked"
        return e
    e["base"] = base.stdout.strip()
    if _git(["merge-base", "--is-ancestor", "origin/main", "HEAD"], p, run).returncode != 0:
        e["why"] = "the branch does not contain origin/main: cut it from the latest main"
        return e
    e["ok"] = True
    return e


def check_commit(wt: str, run=subprocess.run) -> dict:
    e = {"kind": "commit", "ok": False}
    if not wt:
        e["why"] = "no worktree recorded yet (item with --worktree)"
        return e
    dirty = [l for l in _git(["status", "--porcelain"], wt, run).stdout.splitlines() if l.strip() and not l[3:].startswith(".shipwright")]
    head = _git(["rev-parse", "HEAD"], wt, run).stdout.strip()
    e["head"] = head
    if dirty:
        e["why"] = "uncommitted changes: %s" % ", ".join(l[3:] for l in dirty[:4])
        return e
    remote = _git(["branch", "-r", "--contains", head], wt, run)
    if remote.returncode != 0 or not remote.stdout.strip():
        e["why"] = "HEAD %s is not on any remote branch: push it" % head[:9]
        return e
    e["ok"] = True
    return e


def check_pr(url: str, wt: str, run=subprocess.run) -> dict:
    e = {"kind": "pr", "url": url, "ok": False}
    try:
        r = run(["gh", "pr", "view", url, "--json", "state,isDraft,headRefOid,url"], capture_output=True, text=True, timeout=60)
    except (FileNotFoundError, subprocess.TimeoutExpired) as x:
        e["why"] = "gh could not be run: %s" % type(x).__name__
        return e
    if r.returncode != 0:
        e["why"] = "gh pr view failed: %s" % (r.stderr or "").strip()[:120]
        return e
    try:
        d = json.loads(r.stdout)
    except ValueError:
        e["why"] = "gh did not return JSON"
        return e
    head = _git(["rev-parse", "HEAD"], wt, run).stdout.strip() if wt else ""
    e.update({"state": d.get("state"), "draft": d.get("isDraft"), "head": d.get("headRefOid")})
    if d.get("state") != "OPEN":
        e["why"] = "the PR is %s, not open" % d.get("state")
    elif not d.get("isDraft"):
        e["why"] = "the PR is not a draft (marking ready stays with the person)"
    elif head and d.get("headRefOid") != head:
        e["why"] = "the PR head %s is not the worktree HEAD %s: push the reviewed commit" % (str(d.get("headRefOid"))[:9], head[:9])
    else:
        e["ok"] = True
        ci = ci_state(url, run)
        e["ci"] = ci
        if ci.get("failing"):
            e["ok"], e["why"] = False, ("CI fails on the PR head: %s. Fix it on the same branch (the fix and gate items reopen when the code changes), push, "
                                        "and record the PR again" % ", ".join(ci["failing"][:5]))
    return e


def ci_state(url: str, run=subprocess.run) -> dict:
    """The repo's own CI on the PR head: {passing: n, pending: n, failing: [names]}. A check still running is not a failure; one that failed is."""
    try:
        r = run(["gh", "pr", "checks", url, "--json", "name,bucket"], capture_output=True, text=True, timeout=60)
        rows = json.loads(r.stdout or "[]") if r.stdout.strip().startswith("[") else []
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"unknown": True}
    return {"passing": sum(1 for x in rows if x.get("bucket") == "pass"), "pending": sum(1 for x in rows if x.get("bucket") == "pending"),
            "failing": [x.get("name", "?") for x in rows if x.get("bucket") == "fail"]}


def check_clean(pattern: str, wt: str, run=subprocess.run) -> dict:
    e = {"kind": "clean", "pattern": pattern, "ok": False}
    if not wt:
        e["why"] = "no worktree recorded yet"
        return e
    mb = _git(["merge-base", "origin/main", "HEAD"], wt, run)
    if mb.returncode != 0:
        e["why"] = "origin/main does not resolve: the change cannot be read"
        return e
    d = _git(["diff", mb.stdout.strip(), "--", ".", ":(exclude).shipwright"], wt, run)
    if d.returncode != 0:
        e["why"] = "git diff failed"
        return e
    hits = [l[1:].strip() for l in d.stdout.splitlines() if l.startswith("+") and not l.startswith("+++") and pattern in l]
    for rel in _git(["ls-files", "--others", "--exclude-standard", "--", ".", ":(exclude).shipwright"], wt, run).stdout.splitlines():
        try:   # new files are not in the diff until added; read them without touching the index
            hits += [l.strip() for l in (Path(wt) / rel).read_text(errors="replace").splitlines() if pattern in l]
        except OSError:
            continue
    e["ok"] = not hits
    if hits:
        e["why"] = "%d added line(s) still contain it, e.g. %s" % (len(hits), hits[0][:100])
    return e


def _rev(ref: str, cwd: str, run=subprocess.run) -> str:
    r = _git(["rev-parse", "--verify", "-q", ref + "^{commit}"], cwd, run)
    return r.stdout.strip() if r.returncode == 0 else ""


def check_fix(ref: str, repo: str, before: str = "", run=subprocess.run) -> dict:
    """The commit that claims to fix the ticket, and the commit before it: the merge base with origin/main for an unmerged branch, the parent for a commit on main."""
    repo = str(Path(os.path.expanduser(repo or os.getcwd())).resolve())
    e = {"kind": "fix", "ref": ref, "repo": repo, "ok": False}
    sha = _rev(ref, repo, run)
    if not sha:
        e["why"] = "%s is not a commit in %s (fetch it first: git -C %s fetch origin pull/N/head, or origin BRANCH)" % (ref, repo, repo)
        return e
    merged = _git(["merge-base", "--is-ancestor", sha, "origin/main"], repo, run).returncode == 0
    if before:
        b = _rev(before, repo, run)
    elif merged:
        b = _rev(sha + "^", repo, run)
    else:
        b = _git(["merge-base", sha, "origin/main"], repo, run).stdout.strip()
    if not b or b == sha:
        e["why"] = "no commit before the fix could be found (pass --before REF)"
        return e
    files = _git(["diff", "--name-only", b, sha], repo, run).stdout.split()
    e.update(sha=sha, before=b, merged=merged, ok=True, ui=any(UI_FILE.search(f) for f in files))

    return e


UI_FILE = re.compile(r"\.(html|scss|css|less|tsx|jsx|vue|svelte)$|\.component\.ts$")   # a fix touching these changes what a person sees: it is checked in a browser


REFISH = re.compile(r"(?<![\w/.-])([0-9a-f]{7,40}|(?:origin|refs|upstream)/[\w./-]+)(?![\w/-])")
SHOW_REF = re.compile(r"git\s+(?:-C\s+\S+\s+)?(?:show|grep\s+.*?|ls-tree\s+(?:-r\s+)?(?:--name-only\s+)?|diff\s+)([^\s:'\"]+)(?::|\s|$)")


def _refs_in(cmd: str) -> list:
    return list(dict.fromkeys(REFISH.findall(cmd) + SHOW_REF.findall(cmd)))


def off_ref(e: dict, sha: str, repo: str, run=subprocess.run) -> str:
    """Why a run did not measure commit SHA, or "": a static read must name SHA (or a ref at it) through git; a run must be in a checkout whose HEAD is SHA."""
    if e.get("static"):
        if any(_rev(r, repo, run) == sha for r in _refs_in(e["cmd"])):
            return ""
        return "a static read must read that commit through git (git show %s:PATH), and none of the refs in the command is %s" % (sha[:9], sha[:9])
    cwd = e.get("cwd") or os.getcwd()
    if _git(["rev-parse", "--show-toplevel"], cwd, run).returncode != 0:
        return "it ran outside a git checkout, so nothing shows which code it measured: run it in a checkout at %s (git -C REPO worktree add --detach DIR %s)" % (sha[:9], sha[:9])
    head = _git(["rev-parse", "HEAD"], cwd, run).stdout.strip()
    if head != sha:
        return "it ran on %s, not %s: run it in a checkout at that commit (git -C REPO worktree add --detach DIR %s)" % (head[:9] or "?", sha[:9], sha[:9])
    return ""


def same_command(a: str, b: str, shas: tuple, repo: str, run=subprocess.run) -> bool:
    """The two commands are one command apart from the commit they read."""
    def norm(c):
        for r in _refs_in(c):
            if _rev(r, repo, run) in shas:
                c = c.replace(r, "<COMMIT>")
        return " ".join(c.split())
    return norm(a) == norm(b)


VERDICTS = ("confirmed", "not fixed", "unconfirmed")


def repeats(green: dict, red: dict) -> bool:
    """The green run is the red run again: the same command, and each script or test file both name has the same content."""
    if " ".join(green["cmd"].split()) != " ".join(red["cmd"].split()):
        return False
    a, b = green.get("files") or {}, red.get("files") or {}
    return all(a[k] == b[k] for k in a.keys() & b.keys())


def verdict_for(s: dict) -> str:
    """The verdict the confirm checklist's evidence supports: red before and green after confirms; red before and still red is not fixed; never red proves nothing."""
    st = {it["id"]: it["status"] for it in s["items"]}
    if st.get(3) == "done" and st.get(4) == "done":
        return "unconfirmed" if (s.get("fix") or {}).get("ui") and st.get(6) != "done" else "confirmed"
    if st.get(3) == "done" and st.get(4) == "skipped":
        return "not fixed"
    return "unconfirmed"


def check_note(text: str) -> dict:
    t = (text or "").strip()
    return {"kind": "note", "text": redact.text(t), "ok": len(t) >= 20, **({} if len(t) >= 20 else {"why": "a note needs at least a sentence"})}


# ---------------------------------------------------------------- argument parsing

def _vals(a: list, flag: str) -> list:
    return [a[i + 1] for i, x in enumerate(a) if x == flag and i + 1 < len(a)]


def _val(a: list, flag: str, default=""):
    v = _vals(a, flag)
    return v[0] if v else default


def gather(a: list, s: dict, sections=(), run=subprocess.run) -> list:
    """Every piece of evidence named on the command line, each checked."""
    wt = worktree(s)
    out = []
    cites, quotes = _vals(a, "--cite"), _vals(a, "--quote")
    if len(cites) != len(quotes):
        raise StepError("each --cite needs its own --quote")
    for c, q in zip(cites, quotes):
        out.append(check_cite(c, q, _val(a, "--repo"), _val(a, "--ref") or ("" if wt else cite_default_ref(c, _val(a, "--repo"), run)), run))
    runs, expects = _vals(a, "--run"), _vals(a, "--expect")
    if len(runs) != len(expects):
        raise StepError("each --run needs its own --expect fail|pass")
    cwds, symptoms = _vals(a, "--cwd"), _vals(a, "--symptom")
    fails = [i for i, x in enumerate(expects) if x == "fail"]
    for i, (c, x) in enumerate(zip(runs, expects)):
        sym = symptoms[fails.index(i)] if x == "fail" and fails.index(i) < len(symptoms) else ""
        e = check_run(c, x, cwds[i] if i < len(cwds) else (cwds[-1] if cwds else wt), int(_val(a, "--timeout", RUN_TIMEOUT)), run, wt, sym)
        if "--static" in a:
            e["static"] = True
        out.append(e)
    for c in _vals(a, "--red-on-main"):
        out.append(check_red_on_main(c, _vals(a, "--test"), _val(a, "--symptom"), wt, int(_val(a, "--timeout", RUN_TIMEOUT)), run))
    out += [check_file(p, sections) for p in _vals(a, "--file")]
    out += [check_repro(p, s.get("started_ts", 0)) for p in _vals(a, "--repro")]
    if "--gates" in a:
        out.append(check_gates(wt, run))
    out += [check_worktree(p, run) for p in _vals(a, "--worktree")]
    if "--commit" in a:
        out.append(check_commit(wt, run))
    out += [check_pr(u, wt, run) for u in _vals(a, "--pr")]
    out += [check_clean(p, wt, run) for p in _vals(a, "--clean")]
    out += [check_fix(r, _val(a, "--repo"), _val(a, "--before"), run) for r in _vals(a, "--fix")]
    out += [check_note(t) for t in _vals(a, "--note")]
    return out


def _meets(req: str, e: dict) -> bool:
    if "|" in req:                                   # alternatives: any one of them
        return any(_meets(r, e) for r in req.split("|"))
    kind, _, sub = req.partition(":")
    return e["kind"] == kind and (not sub or e.get("expect") == sub)


def needs(sp: dict, s: dict = None) -> list:
    """An item's needs; `need_if_skipped` replaces them when a named earlier item was skipped (no loop: the fix is proven by its test alone)."""
    for n, alt in (sp.get("need_if_skipped") or {}).items():
        if s and any(x["id"] == int(n) and (x["status"] == "skipped" or (x["status"] == "done" and not any(
                e.get("ok") and e["kind"] == "run" for e in x["evidence"]))) for x in s["items"]):
            return list(alt)                         # skipped, or closed by a browser reproduction: no command to rerun, the fix is shown in the browser after it
    return list(sp.get("need", []))


def unmet_needs(sp: dict, evidence: list, s: dict = None) -> list:
    """The needs no recorded evidence covers yet; each piece of evidence covers one need."""
    pool = [e for e in evidence if e.get("ok")]
    left, used_cmds = [], set()
    for req in needs(sp, s):
        hit = next((e for e in pool if _meets(req, e) and not (e["kind"] == "run" and e["cmd"].strip() in used_cmds)), None)
        if hit is None:
            left.append(req)
        else:
            pool.remove(hit)
            if hit["kind"] == "run":
                used_cmds.add(hit["cmd"].strip())   # two runs an item needs are two different commands (the test and the loop), not one run twice
    return left


# ---------------------------------------------------------------- freshness

def refresh(key: str, s: dict, run=subprocess.run) -> list:
    """Reopen every fresh item whose evidence was taken on different worktree content. Returns the ids reopened."""
    wt = worktree(s)
    if not wt:
        return []
    now = fingerprint(wt, run)
    if not now:
        return []
    reopened = []
    for it in s["items"]:
        if it["status"] != "done" or not spec(s, it["id"]).get("fresh"):
            continue
        if it.get("fingerprint") and it["fingerprint"] != now:
            it["rounds"] = it.get("rounds", 0) + 1         # a fix round: the code changed after this item was proven
            it.setdefault("previous", []).append({"closed": it.get("closed"), "evidence": it["evidence"]})
            it["evidence"], it["status"], it["fingerprint"] = [], "open", ""
            reopened.append(it["id"])
    if reopened:
        save(key, s)
        for i in reopened:
            telemetry.emit("step_reopened", key=key, item=i, why="worktree changed")
        journal(key, "[checklist] reopened item(s) %s: the worktree changed after they closed, so their evidence no longer describes it" % ", ".join(map(str, reopened)))
    return reopened


# ---------------------------------------------------------------- commands

def show(key: str, s: dict) -> str:
    it = current(s)
    done = sum(1 for x in s["items"] if x["status"] in CLOSED)
    head = "%s · %s checklist · %d/%d closed" % (key, s["kind"], done, len(s["items"]))
    if it is None:
        if s.get("kind") == "confirm":
            return head + "\nAll items are closed: verdict %s. Report it with the commit and the command; %s" % (
                s.get("verdict") or verdict_for(s), "nothing else to do." if (s.get("verdict") or verdict_for(s)) == "confirmed"
                else "the fix needs work on the same PR: `shipwright step start %s --kind bug --reopen`." % key)
        return head + "\nAll items are closed. Finish with `shipwright task done`."
    sp = spec(s, it["id"])
    lines = [head, "", "%s %d. %s" % ("BLOCKED" if it["status"] == "blocked" else "NOW", it["id"], it["title"]), "  do: " + sp["do"]]
    if it["status"] == "blocked":
        lines.append("  blocked: %s (the flow stops here; this goes to the person in the final message)" % it.get("reason", ""))
        lines.append("  once the person decides: shipwright step unblock %d --decision \"WHAT, WHO, WHEN\"" % it["id"])
        return "\n".join(lines)
    if sp.get("optional") and it.get("plan_why"):
        lines.append("  in this ticket's plan because %s" % it["plan_why"])
    left = unmet_needs(sp, it["evidence"], s)
    lines.append("  closes with: %s%s" % (", ".join(needs(sp, s)), ("  (still needed: %s)" % ", ".join(left)) if it["evidence"] else ""))
    if sp.get("sections"):
        lines.append("  the file must name: %s" % ", ".join(sp["sections"]))
    if sp.get("hint"):
        lines.append("  e.g. shipwright step done %d %s" % (it["id"], sp["hint"]))
    extra = [w for w, f in (("skip", "skippable"), ("block", "blockable")) if sp.get(f)]
    if extra:
        lines.append("  or: shipwright step %s %d --reason TEXT" % ("|".join(extra), it["id"]))
    lines.append("  needs a person's decision (%s)? shipwright step block %d --ask CLASS --reason TEXT" % ("/".join(ASK_CLASSES), it["id"]))
    lines.append("  unclear? shipwright step verify \"CLAIM\" --result confirmed|refuted|unconfirmed --cite PATH:LINE --quote T | --run CMD --expect E")
    for e in it["evidence"]:
        lines.append("  %s %s%s" % ("ok " if e.get("ok") else "no ", _brief(e), "" if e.get("ok") else "  (%s)" % e.get("why", "")))
    return "\n".join(lines)


def listing(s: dict) -> str:
    mark = {"done": "[x]", "skipped": "[-]", "blocked": "[!]", "open": "[ ]"}
    cur = current(s)
    return "\n".join("%s %2d. %s%s%s" % (mark.get(it["status"], "[ ]"), it["id"], it["title"], "   <- now" if cur is it else "",
                                         ("   (%s)" % it.get("reason", "")) if it["status"] in ("skipped", "blocked") else "") for it in s["items"])


def done(key: str, s: dict, n: int, a: list, run=subprocess.run) -> str:
    cur = current(s)
    if cur is None:
        raise StepError("every item is already closed")
    if cur["id"] != n:
        raise StepError("item %d is the current one (%s); items close in order, one at a time" % (cur["id"], cur["title"]))
    if cur["status"] == "blocked":
        raise StepError("item %d is blocked (%s); it cannot be closed" % (n, cur.get("reason", "")))
    sp = spec(s, n)
    if cur.get("rounds", 0) > MAX_ROUNDS:
        raise StepError("item %d was reopened %d times by code changes (the cap is %d fix rounds): stop changing it; block it with "
                        "`shipwright step block %d --ask stuck --reason TEXT` naming what still fails, what was tried and the next step for a person"
                        % (n, cur["rounds"], MAX_ROUNDS, n))
    if sp.get("needs_phase1") and not s.get("phase1"):
        raise StepError("record the data points first: `shipwright step facts --repo NAME --proof AC1=browser-local|unit|api-local|eval|none "
                        "--datadog \"query=...; env=...; window=...; count=N\" | --datadog-none TEXT --docs REPO:PATH | --docs-none TEXT` "
                        "(after `shipwright step probe`): nothing is discovered after the build starts")
    new = gather(a, s, sp.get("sections", ()), run)
    if not new:
        raise StepError("no evidence given; item %d closes with: %s" % (n, ", ".join(sp["need"])))
    allowed = {alt.partition(":")[0] for r in sp["need"] for alt in r.split("|")}
    stray = [e["kind"] for e in new if e["kind"] not in allowed]
    if stray:
        raise StepError("item %d does not take %s evidence (it needs: %s)" % (n, ", ".join(sorted(set(stray))), ", ".join(sp["need"])))
    if sp.get("this_run") and s.get("started_ts"):
        for e in new:
            if e["kind"] == "file" and e.get("ok") and Path(e["path"]).stat().st_mtime < s["started_ts"]:
                e["ok"], e["why"] = False, "the file was written before this checklist started; this item is redone on today's code, not reused"
    if sp.get("on_main"):
        for e in new:
            if e["kind"] == "run" and e.get("ok"):
                why = off_main(e, run)
                if why:
                    e["ok"], e["why"] = False, why
    if sp.get("cli_review"):                      # G6: the review the CLI started, of the code as it is now; never one written by hand
        now = fingerprint(worktree(s), run) if worktree(s) else ""
        for e in new:
            if e["kind"] == "file" and e.get("ok"):
                head = Path(e["path"]).read_text(errors="replace").splitlines()[:1]
                m = re.match(r"<!-- shipwright:review tree=(\w*) verdict=(\w+) -->", head[0] if head else "")
                if not m:
                    e["ok"], e["why"] = False, "not a review the CLI started: run `shipwright task review-run` in the worktree (it writes .shipwright/review.md)"
                elif now and m.group(1) != now:
                    e["ok"], e["why"] = False, "the review is of older code (the worktree changed since): run `shipwright task review-run` again"
                elif m.group(2) != "pass":
                    e["ok"], e["why"] = False, "the reviewer's verdict is findings: fix what holds, commit, run `shipwright task review-run` again"
    if cur.get("needs_browser"):                 # the cause is in front-end code and staging is ready: only the browser confirms it
        for e in new:
            if e["kind"] == "run" and e.get("ok"):
                e["ok"], e["why"] = False, cur["needs_browser"]
    fx = s.get("fix") or {}
    if sp.get("at"):
        for e in new:
            if e["kind"] == "run" and e.get("ok"):
                if not fx:
                    e["ok"], e["why"] = False, "no fix commit is recorded yet (item 2)"
                    continue
                why = off_ref(e, fx["before" if sp["at"] == "before" else "sha"], fx["repo"], run)
                if why:
                    e["ok"], e["why"] = False, why
    if sp.get("same_as") and fx:
        ref_runs = [e for e in item(s, sp["same_as"])["evidence"] if e["kind"] == "run" and e.get("ok")]
        for e in new:
            if e["kind"] == "run" and e.get("ok") and ref_runs and not any(same_command(e["cmd"], r["cmd"], (fx["sha"], fx["before"]), fx["repo"], run) for r in ref_runs):
                e["ok"], e["why"] = False, "this must be the same command item %d ran red (only the commit may differ), or a green proves nothing about that red" % sp["same_as"]
    if sp.get("at_fix_place") and fix_places(s) and worktree(s):
        changed = changed_paths(worktree(s), run)
        if not set(fix_places(s)) & set(changed):
            for e in new:
                if e.get("ok"):
                    e["ok"], e["why"] = False, ("the fix changes none of the places phase 1 chose (fix_place: %s); it changes %s. Fix where the answer "
                                                "says, or record the reason with new answers (`shipwright step facts --answers FILE`)"
                                                % (", ".join(fix_places(s)), ", ".join(changed[:6]) or "nothing"))
    srcs = [x for x in sp.get("repeats", []) if item(s, x)["status"] != "skipped"]
    reds = [r for x in srcs for r in item(s, x)["evidence"] if r["kind"] == "run" and r.get("ok") and r.get("expect") == "fail"]
    if reds:                                      # item 11: the fix is proven by the very test (item 10) and loop (item 3) that went red, not by any passing command
        for e in new:
            if e["kind"] == "run" and e.get("ok") and e.get("expect") == "pass" and not any(repeats(e, r) for r in reds):
                e["ok"], e["why"] = False, ("not a command that went red in item %s: run %s unchanged (only --cwd may differ), with every script and test "
                                            "file it names unchanged (a test copied into the worktree as it is); a renamed test, a new filter or an edited "
                                            "file proves a different loop" % (" or ".join(map(str, srcs)), " / ".join(" ".join(r["cmd"].split())[:120] for r in reds[:2])))
    if sp.get("verdict"):
        want = verdict_for(s)
        for e in new:
            if e["kind"] == "note" and e.get("ok"):
                said = next((v for v in VERDICTS if e["text"].lower().lstrip("*_ ").startswith(v)), "")
                if said != want:
                    e["ok"], e["why"] = False, ("the note must start with the verdict the evidence supports: %r (%s)" % (want, {
                        "confirmed": "item 3 went red before the fix and item 4 green on it%s" % (", and item 6 checked it in a browser" if fx.get("ui") else ""),
                        "not fixed": "item 3 went red and item 4 was skipped: the fix does not turn it green",
                        "unconfirmed": ("the fix changes the UI and item 6 did not check it in a browser" if fx.get("ui") and verdict_for({**s, "fix": {}}) == "confirmed"
                                        else "item 3 never went red, so a green on the fix proves nothing")}[want]))
    if sp.get("executes"):
        for e in new:
            if e["kind"] == "run" and e.get("static") and e.get("ok"):
                e["ok"], e["why"] = False, "this item needs a command that executes the code; a static read of it does not prove behaviour"
    cur["evidence"] += new
    left = unmet_needs(sp, cur["evidence"], s)
    if not left and sp.get("brief_check"):
        why = brief_problem(key)
        if why:
            left = ["brief"]
            cur["evidence"].append({"kind": "brief", "ok": False, "why": why})
            journal(key, "[%d %s] not closed: %s" % (n, cur["title"], why))
    if not left:
        for e in new:
            if e["kind"] == "fix" and e.get("ok"):
                s["fix"] = {k: e.get(k) for k in ("repo", "ref", "sha", "before", "merged", "ui")}
        if sp.get("verdict"):
            s["verdict"] = verdict_for(s)
        cur["status"], cur["closed"] = "done", _today()
        if sp.get("fresh"):
            cur["fingerprint"] = fingerprint(worktree(s), run)
        if sp.get("ui_cause_check"):
            print("plan: " + decide_browser(key, s), file=sys.stderr)
        telemetry.emit("step_closed", key=key, item=n, evidence=",".join(sorted({e["kind"] for e in cur["evidence"] if e.get("ok")})))
        journal(key, "[%d %s] done: %s" % (n, cur["title"], "; ".join(_brief(e) for e in cur["evidence"] if e.get("ok"))))
    for e in new:
        if not e.get("ok"):
            telemetry.emit("evidence_rejected", key=key, item=n, kind=e.get("kind"), why=(e.get("why") or "")[:80])
            journal(key, "[%d %s] evidence rejected: %s (%s)" % (n, cur["title"], _brief(e), e.get("why", "")))
    save(key, s)
    return show(key, s)


# what a red run outside a checkout must call to show anything about the code (audit 2026-11-18, defect 3: `echo SYMPTOM; exit 1` closed items 3 and 4)
DRIVES = re.compile(r"\b(curl|wget|https?://|playwright|playwright-cli|puppeteer|npx|npm|pnpm|yarn|node|python3?|pytest|jest|nx|dotnet|go|java|mvn|gradle|psql|sqlcmd|"
                    r"sqlite3|shipwright|git|docker|kubectl|az|gh|promptfoo|uv|poetry|ruby|cargo)\b")


HARD_CD = re.compile(r"(?:^|[;&|(]\s*|\n\s*)(?:cd|pushd)\s+[\"']?(?:/|~|\$\{?(?:HOME|PWD))")


def _with_scripts(e: dict) -> str:
    """The command plus the text of each script it runs (a .sh, .bash or .py file it names), so a check reads what the run really does."""
    text = e["cmd"]
    for tok in re.findall(r"(?:^|\s)((?:/|\./|~/)?[\w./~-]+\.(?:sh|bash|py))\b", e["cmd"]):
        f = Path(os.path.expanduser(tok))
        f = f if f.is_absolute() else Path(e.get("cwd") or os.getcwd()) / f
        try:
            text += "\n" + f.read_text(errors="replace")[:20000]
        except OSError:
            pass
    return text


# ---------------------------------------------------------------- the plan for this ticket
# Items marked `optional` in the template run only when a fact the CLI reads says this ticket needs them (research 2026-11-18: one fixed route
# for every ticket made every run walk steps that did not fit it). The facts come from evidence already recorded, never from the agent's say-so.
# `shipwright step need N --reason TEXT` adds an optional item back (the plan can grow); a triggered item cannot be dropped.
REGRESSION = re.compile(r"\b(regress\w*|used to|worked (before|fine|until)|was working|stopped working|no longer|since (the|last) (release|deploy|update)|"
                        r"after (the|last) (release|deploy|update|upgrade)|broke|broken since)\b", re.IGNORECASE)


def _reds(s: dict, n: int) -> list:
    return [e for e in item(s, n)["evidence"] if e.get("ok") and ((e["kind"] == "run" and e.get("expect") == "fail") or e["kind"] == "repro")]


def _ticket_text(s: dict) -> str:
    text = []
    for e in item(s, 1)["evidence"] + item(s, 2)["evidence"]:
        if e.get("ok") and e["kind"] == "file":
            try:
                text.append(Path(e["path"]).read_text(errors="replace")[:50000])
            except OSError:
                pass
        if e.get("ok") and e["kind"] == "note":
            text.append(e.get("text", ""))
    return "\n".join(text)


def needed(s: dict, n: int) -> tuple:
    """(True, why) when this ticket needs optional item n, else (False, why it does not). Read from recorded evidence only."""
    rule = spec(s, n).get("optional", "")
    it = item(s, n)
    if it.get("forced"):
        return True, "added to the plan: %s" % it["forced"]
    reds = _reds(s, 3)
    if rule == "slow_red":
        if not reds:
            return False, "item 3 has no red run to minimise"
        slow = [e for e in reds if (e.get("seconds") or 0) > 60]
        return (True, "the red run takes %ss" % slow[0]["seconds"]) if slow else (False, "the red run already takes %ss" % max(e.get("seconds") or 0 for e in reds))
    if rule == "regression":
        m = REGRESSION.search(_ticket_text(s))
        return (True, "the ticket says %r" % m.group(0)) if m else (False, "the ticket does not say it used to work (no regression words in items 1 and 2)")
    if rule == "cause_unproven":
        executed = [e for e in reds if not e.get("static")]
        if not executed:
            return True, "no run on main executed the code red (item 3 skipped or static), so the cause is inferred, not shown"
        if not any(e.get("ok") for e in item(s, 5)["evidence"]):
            return True, "item 5 cites no line yet"
        return False, "item 3 ran the code red and item 5 cites the path: the cause is shown, not inferred"
    return True, ""


def apply_plan(key: str, s: dict) -> list:
    """Close each optional item that comes up and is not needed, with the reason; stop at the first item that is. Returns the ids closed."""
    passed = []
    while True:
        cur = current(s)
        if cur is None or cur["status"] != "open" or cur["evidence"] or not spec(s, cur["id"]).get("optional"):
            break
        need, why = needed(s, cur["id"])
        if need:
            if cur.get("plan_why") != why:
                cur["plan_why"] = why
                save(key, s)
            break
        cur.update(status="skipped", reason="not needed for this ticket: " + why, closed=_today(), plan=True)
        telemetry.emit("step_planned_out", key=key, item=cur["id"], why=why[:80])
        journal(key, "[%d %s] not needed for this ticket: %s" % (cur["id"], cur["title"], why))
        passed.append(cur["id"])
    if passed:
        save(key, s)
    return passed


def probe(key: str, s: dict, browser=None, stack_root=None) -> str:
    """Check, before any work, what the proof steps will need: a signed-in browser on staging (`browser ready --no-serve`) and a local stack with its
    clones. The CLI records the real result; a blocked staging is what later lets a run alone confirm the bug, never a sentence the agent writes."""
    if browser is None:
        import sw
        browser = lambda: sw.browser_ready(Path.cwd(), serve=False)      # noqa: E731
    if stack_root is None:
        import sw
        stack_root = sw.stack_root()
    try:
        r = browser()
    except Exception as x:  # noqa: BLE001
        r = {"ready": False, "origins": [], "text": "ENV: browser check failed: %s" % str(x)[:120]}
    o = next(iter(r.get("origins") or []), {})
    clones = sorted(p.name for p in Path(stack_root).iterdir() if (p / ".git").exists()) if Path(stack_root).is_dir() else []
    s["probe"] = {"at": int(time.time()), "staging": o.get("status") or ("ready" if r.get("ready") else "unreachable"), "staging_origin": o.get("origin", ""),
                  "staging_text": redact.text(str(o.get("text") or r.get("text") or ""))[:240], "local_stack": bool(clones), "stack_clones": clones,
                  "stack_root": str(stack_root)}
    pr = s["probe"]
    telemetry.emit("probe", key=key, staging=pr["staging"], local_stack=pr["local_stack"])
    journal(key, "[probe] staging %s; local stack %s" % (pr["staging"], "has %s" % ", ".join(clones) if clones else "has no clones in %s" % stack_root))
    save(key, s)
    lines = ["probe for %s:" % key,
             "  staging browser: %s %s" % (pr["staging"], pr["staging_text"] if pr["staging"] != "ready" else pr["staging_origin"]),
             "  local stack: %s" % ("ready to use (%s)" % ", ".join(clones) if clones else
                                    "not set up (%s has no clones): a fix in .NET or Python cannot be checked locally until a person sets it up "
                                    "(docs/local-stack-setup.md); a frontend fix can be served with `shipwright serve up`" % stack_root)]
    if pr["staging"] != "ready":
        lines.append("  the bug cannot be confirmed in a browser now: item 3 accepts a run alone, and the PR says why")
    return "\n".join(lines)


PROOFS = ("unit", "browser-local", "api-local", "eval", "none")
DATADOG_FIELDS = ("query", "env", "window", "count")


def _origin_main_has(clone: Path, path: str, run=subprocess.run) -> bool:
    return _git(["cat-file", "-e", "origin/main:%s" % path], str(clone), run).returncode == 0


def _repo_owners(clone: Path, run=subprocess.run) -> dict:
    """What the repo itself carries on origin/main for a change: its CLAUDE.md, its agents and its skills (P9). The build uses these, not copies."""
    names = _git(["ls-tree", "-r", "--name-only", "origin/main", "--", ".claude/agents", ".claude/skills", "CLAUDE.md"], str(clone), run).stdout.split()
    return {"claude_md": "CLAUDE.md" in names,
            "agents": sorted({Path(n).stem for n in names if n.startswith(".claude/agents/") and n.endswith(".md")}),
            "skills": sorted({n.split("/")[2] for n in names if n.startswith(".claude/skills/") and n.count("/") >= 3})}


def fix_questions() -> list:
    return json.loads((TEMPLATES / "fix-questions.json").read_text())["questions"]


def check_answers(path: str, run=subprocess.run) -> tuple:
    """The question digest (checklists/fix-questions.json), answered in a JSON file: {"<id>": {"answer": TEXT, "cites": [{"path", "line", "quote",
    "repo"}]}}. Every question needs an answer of a sentence or more and the cites it asks for; each cite's quote must be on its line on origin/main.
    Returns (answers as recorded, errors)."""
    qs = fix_questions()
    how = ("--answers FILE: a JSON file answering the questions in checklists/fix-questions.json (`shipwright step questions` prints them), "
           "{\"<id>\": {\"answer\": TEXT, \"cites\": [{\"path\": P, \"line\": N, \"quote\": Q, \"repo\": CLONE}]}}")
    if not path:
        return {}, [how]
    try:
        data = json.loads(Path(path).expanduser().read_text())
    except (OSError, ValueError) as x:
        return {}, ["%s cannot be read as JSON (%s). %s" % (path, str(x)[:80], how)]
    out, errs = {}, []
    for q in qs:
        a = data.get(q["id"]) or {}
        text = " ".join(str(a.get("answer") or "").split())
        if len(text) < 20:
            errs.append("question %r is not answered: %s" % (q["id"], q["ask"]))
            continue
        cites, bad = [], []
        for c in a.get("cites") or []:
            spec_ = "%s:%s" % (c.get("path"), c.get("line"))
            repo = str(Path(os.path.expanduser(str(c.get("repo") or ""))))
            e = check_cite(spec_, str(c.get("quote") or ""), repo if c.get("repo") else "", "origin/main", run) if c.get("quote") else {"ok": False, "why": "no quote"}
            (cites if e.get("ok") else bad).append({"path": c.get("path"), "line": c.get("line"), "quote": c.get("quote"), "repo": c.get("repo"),
                                                   **({} if e.get("ok") else {"why": e.get("why", "")})})
        if bad:
            errs.append("question %r: cite(s) not on origin/main: %s" % (q["id"], "; ".join("%s:%s (%s)" % (b["path"], b["line"], b["why"][:80]) for b in bad)))
        if len(cites) < q.get("cites", 0):
            errs.append("question %r needs %d cite(s) of code on origin/main (PATH:LINE and a quote on that line)" % (q["id"], q["cites"]))
        out[q["id"]] = {"answer": text, "cites": cites}
    return out, errs


def changed_paths(wt: str, run=subprocess.run) -> list:
    """Files the worktree changes against its base: committed since the merge base with origin/main, plus uncommitted and new files."""
    mb = _git(["merge-base", "origin/main", "HEAD"], wt, run).stdout.strip()
    out = set(_git(["diff", "--name-only", mb], wt, run).stdout.split()) if mb else set()
    out |= {l[3:].strip() for l in _git(["status", "--porcelain"], wt, run).stdout.splitlines() if l[3:].strip() and not l[3:].startswith(".shipwright")}
    return sorted(out)


def fix_places(s: dict) -> list:
    """The files the answer to `fix_place` cites: where the plan says the fix goes."""
    return sorted({c["path"] for c in ((s.get("phase1") or {}).get("answers") or {}).get("fix_place", {}).get("cites", [])})


def facts(key: str, s: dict, a: list, run=subprocess.run) -> str:
    """Phase 1: every data point the build needs, recorded before the worktree (item 9 refuses without it). The CLI reads what it can itself (the
    ticket, open work, the red proof, the cite, the probe, the repos' own agents and standards, ask-class words) and checks what the agent names
    (repos exist, docs exist on origin/main, a proof for each criterion, a Datadog lookup or why not)."""
    if s.get("phase1") and _val(a, "--pr-key") and not _vals(a, "--repo"):       # the key a person gave after phase 1: only that is updated
        p1 = s["phase1"]
        k, rules = pr_key_needs(key, [r["repo"] for r in p1.get("P4_repos", [])], _val(a, "--pr-key"))
        if not k or k == key and rules:
            raise StepError("--pr-key %s does not match the PR title rule of %s" % (_val(a, "--pr-key"), ", ".join(rules) or "the repos"))
        p1["pr_key"] = k
        p1.pop("pr_key_missing", None)
        save(key, s)
        (task_dir(key) / "phase1.json").write_text(json.dumps(p1, indent=1))
        journal(key, "[phase 1] PR key %s recorded" % k)
        return "PR key %s recorded: the draft PR's title starts with it" % k
    errs, p1 = [], {}
    done1 = item(s, 1)["status"] == "done" and item(s, 2)["status"] == "done"
    p1["P1_ticket"] = {"ok": done1, "expected_actual": next((e.get("text") for e in item(s, 2)["evidence"] if e.get("ok") and e["kind"] == "note"), "")}
    p1["P2_existing_work"] = s.get("note", "")[:300] or "no finished task, commit on main or open PR names this ticket"
    reds = _reds(s, 3)
    p1["P3_main"] = {"red": [_brief(e) for e in reds], "cause_layer": s.get("cause_layer", ""),
                     "cites": [_brief(e) for e in item(s, 5)["evidence"] if e.get("ok") and e["kind"] == "cite"]}
    if item(s, 3)["status"] == "skipped":
        p1["P3_main"]["not_reproduced"] = item(s, 3).get("reason", "")      # every surface tried; the PR's first lines say so
    if item(s, 3)["status"] not in CLOSED or item(s, 5)["status"] != "done":
        errs.append("items 3 and 5 first: the bug confirmed on main (or every surface tried) and the code on its path cited")
    repos = _vals(a, "--repo")
    if not repos:
        errs.append("--repo NAME for each repo the fix touches (P4), in the order their PRs go")
    p1["P4_repos"] = []
    for r in repos:
        clone = repos_root() / r
        if not (clone / ".git").exists():
            errs.append("--repo %s: no clone at %s" % (r, clone))
            continue
        p1["P4_repos"].append({"repo": r, "owners": _repo_owners(clone, run)})
    p1["P5_reuse"] = _val(a, "--reuse")
    pr_key, rules = pr_key_needs(key, [r["repo"] for r in p1["P4_repos"]], _val(a, "--pr-key"))
    if rules and not pr_key:
        if len(" ".join(_val(a, "--pr-key-none").split())) >= 20:
            p1["pr_key_missing"] = {"why": _val(a, "--pr-key-none"), "rules": rules}
        else:
            errs.append("--pr-key KEY or --pr-key-none \"why\": the PR title must match %s, and %s does not. Give the ticket key this work ships "
                        "under, or say why there is none: the build goes on, and the draft PR waits for a person's key (ask now, not at the PR)"
                        % ("; ".join("%s %s" % kv for kv in rules.items()), key))
    elif pr_key:
        p1["pr_key"] = pr_key
    if _val(a, "--pr-key") and not pr_key:
        errs.append("--pr-key %s does not match the PR title rule of %s" % (_val(a, "--pr-key"), ", ".join(rules) or "the repos"))
    proofs = {}
    for x in _vals(a, "--proof"):
        ac, _, how = x.partition("=")
        if how not in PROOFS:
            errs.append("--proof %s: the way is one of %s" % (x, "|".join(PROOFS)))
        proofs[ac.strip()] = how
    if not proofs:
        errs.append("--proof AC1=browser-local (one per criterion: %s): how each criterion will be shown after the fix (P6)" % "|".join(PROOFS))
    p1["P6_proof"] = proofs
    pr = s.get("probe")
    if not pr:
        errs.append("`shipwright step probe` first: whether the staging browser and the local stack are ready (P7)")
    p1["P7_prerequisites"] = pr or {}
    if pr and not pr.get("local_stack") and any(v in ("browser-local", "api-local") for v in proofs.values()):
        p1["P7_gap"] = ("the local stack is not set up, so %s cannot run as planned: the PR lists those criteria as not verified locally unless a person "
                        "sets it up (docs/local-stack-setup.md); a frontend-only fix can still be served with `shipwright serve up`"
                        % ", ".join(k for k, v in proofs.items() if v in ("browser-local", "api-local")))
    p1["P8_baseline"] = "recorded by the gates on main (stage 3)"
    p1["P9_owners"] = {r["repo"]: r["owners"] for r in p1["P4_repos"]}
    try:
        import taskstate
        words = " ".join([_ticket_text(s)] + list(proofs))
        hint = taskstate.ask_class_hint(words)
    except Exception:  # noqa: BLE001
        hint = ""
    decided = _val(a, "--decided")
    p1["P10_decisions"] = {"hint": hint, "decided": decided}
    if hint and not decided and not any(x.get("ask") for x in s["items"]):
        errs.append("the ticket reads like a %s decision: either `--decided \"who decided what, when\"` or block item 9 with `--ask %s` (P10)" % (hint, hint))
    dd = _val(a, "--datadog")
    if dd:
        fields = dict((k.strip(), v.strip()) for k, _, v in (x.partition("=") for x in dd.split(";")) if k.strip())
        missing = [f for f in DATADOG_FIELDS if not fields.get(f)]
        if missing:
            errs.append("--datadog \"query=...; env=...; window=...; count=N; first=...\" is missing %s" % ", ".join(missing))
        p1["datadog"] = fields
    elif len(" ".join(_val(a, "--datadog-none").split())) >= 20:
        p1["datadog"] = {"none": _val(a, "--datadog-none")}
    else:
        errs.append("--datadog \"query=...; env=...; window=...; count=N; first=...\" (what the logs show for this symptom) or --datadog-none \"why not\" (20+ characters)")
    docs = _vals(a, "--docs")
    p1["docs"] = docs or [_val(a, "--docs-none") or ""]
    for d in docs:
        repo, _, path = d.partition(":")
        if not path or not (repos_root() / repo / ".git").exists() or not _origin_main_has(repos_root() / repo, path, run):
            errs.append("--docs %s: give REPO:PATH of a doc on origin/main that this change makes stale (it is updated in the same PR)" % d)
    if not docs and len(_val(a, "--docs-none")) < 10:
        errs.append("--docs REPO:PATH for each doc this change makes stale (for example fe-workspace kb/ feature pages), or --docs-none \"why none\"")
    answers, aerrs = check_answers(_val(a, "--answers"), run)
    errs += aerrs
    p1["answers"] = answers
    if errs:
        raise StepError("the data points are not complete:\n- " + "\n- ".join(errs))
    p1["at"] = int(time.time())
    s["phase1"] = p1
    (task_dir(key) / "phase1.json").write_text(json.dumps(p1, indent=1))
    journal(key, "[phase 1] data points recorded: repos %s; proofs %s%s" % (", ".join(repos), ", ".join("%s=%s" % kv for kv in proofs.items()),
                                                                          "; gap: " + p1["P7_gap"][:120] if p1.get("P7_gap") else ""))
    telemetry.emit("phase1", key=key, repos=len(repos), proofs=len(proofs), gap=bool(p1.get("P7_gap")))
    save(key, s)
    out = ["phase 1 recorded for %s (%s):" % (key, task_dir(key) / "phase1.json")]
    for r in p1["P4_repos"]:
        o = r["owners"]
        out.append("  %s: build with its own agents %s and skills %s%s" % (r["repo"], ", ".join(o["agents"]) or "(none)", ", ".join(o["skills"][:8]) or "(none)",
                                                                    "; read its CLAUDE.md first" if o["claude_md"] else ""))
    if p1.get("P7_gap"):
        out.append("  gap: " + p1["P7_gap"])
    if p1.get("pr_key_missing"):
        out.append("  PR: the draft PR needs a ticket key a person gives (%s). Ask for it now in your report and build on: item 14 waits for "
                   "`shipwright step facts ... --pr-key KEY`" % "; ".join(p1["pr_key_missing"]["rules"]))
    return "\n".join(out)


def pr_key_needs(key: str, repos: list, given: str = "") -> tuple:
    """What the repos' PRs need for a title (their playbooks' pr_title_pattern), found in phase 1, not at the PR. Returns (the key the PR title
    starts with, or "" when there is none that every repo accepts; {repo: rule} for the repos whose rule the ticket key does not meet)."""
    rules = {}
    for r in repos:
        try:
            pat = json.loads((TEMPLATES.parent / "playbooks" / ("%s.json" % r)).read_text()).get("pr_title_pattern", "")
        except (OSError, ValueError):
            continue
        if pat and not re.search(pat, "%s: x" % key):
            rules[r] = pat
    if not rules:
        return key, {}
    if given and all(re.search(p, "%s: x" % given) for p in rules.values()):
        return given, rules
    return "", rules


def proof_lines(key: str) -> list:
    """The bug's proof for the PR body, read from the evidence the CLI checked: how the bug was confirmed, the test red on main's code, the same
    commands green on the fix, and which steps this ticket's plan left out and why. Nothing here comes from the agent's own words."""
    if not exists(key):
        return []
    s = load(key)
    if s.get("kind") != "bug":
        return []
    ok = lambda n: [e for e in item(s, n)["evidence"] if e.get("ok")]  # noqa: E731
    lines = ["", "**How the bug was confirmed (before the fix)**"]
    three = item(s, 3)
    if three["status"] == "skipped":
        lines.append("- not reproduced: %s" % three.get("reason", ""))
    for e in ok(3):
        if e["kind"] == "repro":
            lines.append("- seen in a browser on %s: %d screenshot(s) (sha256 %s)" % (e.get("env"), len(e.get("screenshots") or {}),
                                                                                 ", ".join(h[:12] for h in (e.get("screenshots") or {}).values())))
        else:
            lines.append("- `%s` failed with %r%s" % (" ".join(e["cmd"].split())[:160], (e.get("symptom") or "")[:80], " (a read of main, not a run)" if e.get("static") else ""))
    if s.get("cause_layer"):
        lines.append("- cause in %s code (item 5 cites %s)" % ("front-end" if s["cause_layer"] == "ui" else "back-end",
                                                             ", ".join("%s:%s" % (e["path"], e["line"]) for e in ok(5) if e["kind"] == "cite")[:200]))
    tens = ok(10)
    if tens:
        lines += ["", "**The bug's test**"] + ["- `%s` fails %s with %r" % (" ".join(e["cmd"].split())[:160], "on a copy of main's code" if e.get("red_on_main") else "before the fix",
                                                                         (e.get("symptom") or "")[:80]) for e in tens]
    elevens = ok(11)
    if elevens:
        lines += ["", "**Green on the fix**"] + ["- `%s` passes%s" % (" ".join(e["cmd"].split())[:160], " (tree %s)" % e["fingerprint"][:12] if e.get("fingerprint") else "") for e in elevens]
    planned = [it for it in s["items"] if it.get("plan")]
    if planned:
        lines += ["", "**Left out by this ticket's plan**"] + ["- item %d %s: %s" % (it["id"], it["title"], it.get("reason", "").replace("not needed for this ticket: ", "")) for it in planned]
    return lines


def need(key: str, s: dict, n: int, reason: str) -> str:
    """Add optional item n to the plan (it reopens when the plan had passed it): the plan can grow, never shrink."""
    if not spec(s, n).get("optional"):
        raise StepError("item %d is always in the plan" % n)
    if len(" ".join((reason or "").split())) < 15:
        raise StepError("--reason TEXT: why this ticket needs item %d" % n)
    it = item(s, n)
    it["forced"] = reason
    if it.get("plan"):
        it.update(status="open", evidence=[], reason="", plan=False)
    journal(key, "[%d %s] added to the plan: %s" % (n, it["title"], reason))
    telemetry.emit("step_planned_in", key=key, item=n)
    save(key, s)
    return show(key, s)


FRONT_END = re.compile(r"\.(html|scss|css|less|tsx|jsx|vue)$|^(apps|libs)/.+\.ts$")


def cause_layer(s: dict) -> str:
    """Where item 5 says the wrong value comes from: "ui" when any cited line is front-end code (a template, style or component in apps/ or
    libs/ of a front-end repo), else "code". Read from the cites, not from the agent's words."""
    for e in item(s, 5)["evidence"]:
        if e.get("ok") and e["kind"] == "cite":
            path = e.get("path", "")
            rel = path.split("/fe-workspace/", 1)[-1] if "/fe-workspace/" in path else path
            if FRONT_END.search(rel) and not rel.endswith(".spec.ts") or "fe-workspace" in str(e.get("repo", "")):
                return "ui"
    return "code"


def decide_browser(key: str, s: dict) -> str:
    """After item 5: a bug whose cause is front-end code is confirmed the way a person sees it, in a browser on staging, when staging is ready.
    Item 3 reopens until a browser reproduction closes it (or it is skipped listing every attempt). A cause in .NET, Python or SQL is proven by a
    run, and item 10's test must execute the real code. Returns what was decided, for the output."""
    layer = s["cause_layer"] = cause_layer(s)
    three = item(s, 3)
    has_repro = any(e.get("ok") and e["kind"] == "repro" for e in three["evidence"])
    probe = s.get("probe") or {}
    if layer != "ui" or has_repro or three["status"] == "skipped":
        msg = ("the cause is in %s code: a run proves it, no browser needed%s" % ("front-end" if layer == "ui" else "back-end",
               " (item 10's test runs the real code)" if layer == "code" else "")) if not has_repro else "confirmed in a browser"
        journal(key, "[plan] %s" % msg)
        return msg
    if probe and probe.get("staging") != "ready":
        msg = "the cause is in front-end code, but the probe found staging %s: a run confirms it and the PR says it was not seen in a browser" % probe.get("staging")
        journal(key, "[plan] " + msg)
        return msg
    why = ("the cause is in front-end code (item 5 cites %s), so the bug is confirmed the way a person sees it: signed in on https://staging.degreed.com, "
           "the ticket's steps end to end, then `--repro reproduction.json` (`shipwright browser ready --no-serve` and the reproducer agent). "
           "If staging cannot show it, skip item 3 listing every attempt%s"
           % (next((e["path"] for e in item(s, 5)["evidence"] if e.get("ok") and e["kind"] == "cite"), "?"),
              "" if probe else "; run `shipwright step probe` first if staging may be blocked"))
    three.setdefault("previous", []).append({"closed": three.get("closed"), "evidence": three["evidence"]})
    three.update(status="open", evidence=[], needs_browser=why)
    telemetry.emit("step_reopened", key=key, item=3, why="front-end cause needs a browser reproduction")
    journal(key, "[3 %s] reopened: %s" % (three["title"], why))
    return why


def off_main(e: dict, run=subprocess.run) -> str:
    """Why a run before the worktree exists may not be measuring origin/main, or "": a static read must name a ref; a run from a git checkout must be on origin/main."""
    text = _with_scripts(e)
    if HARD_CD.search(text):
        return ("the loop sets its own folder with `cd`: drop the cd and give the folder with --cwd, so item 11 can run this same command in the worktree "
                "(PD-138652 rerun: a loop that cd'd into the base copy had to be edited to run on the fix)")
    if e.get("static"):
        if not re.search(r"git\s+(-C\s+\S+\s+)?(show|grep|log|diff|cat-file)\b.*(origin/|refs/remotes/|@\{u\})", text):
            return "a static read before the worktree must read origin/main through git (git show origin/main:PATH, git grep PATTERN origin/main): a working tree may be on another branch"
        return ""
    top = _git(["rev-parse", "--show-toplevel"], e.get("cwd") or os.getcwd(), run)
    if top.returncode != 0:                         # not in a git checkout: a curl, a browser script, a test run from a script that enters the clone
        if not DRIVES.search(text):
            return ("it runs outside a git checkout and drives nothing (no test runner, request, browser or program): a command that only prints "
                    "the symptom proves nothing about main. Run the loop from a clone at origin/main, or let it call the service or test that shows the bug")
        return ""
    head = _git(["rev-parse", "HEAD"], e["cwd"], run).stdout.strip()
    main = _git(["rev-parse", "origin/main"], e["cwd"], run).stdout.strip()
    if head and main and head != main:
        branch = _git(["branch", "--show-current"], e["cwd"], run).stdout.strip() or head[:9]
        return "it ran in %s on %s, not origin/main: run the loop on main (a clone at origin/main, `shipwright checkout NAME`), never on someone's branch" % (top.stdout.strip(), branch)
    return ""


def brief_problem(key: str) -> str:
    """Why a Jira ticket's discussion brief does not pass `triage brief KEY --check`, or "" (a pasted report has no discussion)."""
    tj = home() / "triage" / key.lower() / "ticket.json"
    try:
        if json.loads(tj.read_text()).get("source") == "pasted text":
            return ""
    except (OSError, ValueError):
        pass
    brief = home() / "investigations" / key / "discussion.md"
    if not brief.exists():
        return "no discussion brief: run `shipwright triage brief %s`, answer it, and `--check` it" % key
    import discussion
    problems = discussion.check(brief.read_text())
    return ("`shipwright triage brief %s --check` fails: %s" % (key, "; ".join(problems[:3]))) if problems else ""


def verify(key: str, s: dict, claim: str, a: list, run=subprocess.run) -> str:
    result = _val(a, "--result")
    if result not in ("confirmed", "refuted", "unconfirmed"):
        raise StepError("--result is confirmed, refuted or unconfirmed")
    if not (claim or "").strip():
        raise StepError("verify needs the claim in quotes")
    ev = gather(a, s, (), run) if result != "unconfirmed" else []
    if result == "confirmed" and not any(e.get("ok") and e["kind"] in ("cite", "run") for e in ev):
        raise StepError("confirmed needs a cite whose quote is on the line, or a run that gives the expected exit: %s"
                        % ("; ".join(e.get("why", "") for e in ev) or "none given"))
    if result == "refuted":
        if not any(e.get("ok") and e["kind"] in ("cite", "run") for e in ev):
            raise StepError("refuted needs a cite or a run that shows what is true instead")
        if not _val(a, "--instead"):
            raise StepError("refuted needs --instead TEXT: what is true instead")
    if result == "unconfirmed" and not _val(a, "--missing"):
        raise StepError("unconfirmed needs --missing TEXT: what would settle it")
    rec = {"claim": redact.text(claim), "result": result, "date": _today(), "evidence": ev,
           "instead": redact.text(_val(a, "--instead")), "missing": redact.text(_val(a, "--missing"))}
    s["verifications"].append(rec)
    note = rec["instead"] and " instead: " + rec["instead"] or rec["missing"] and " missing: " + rec["missing"] or ""
    journal(key, "[verify] %s: %s%s%s" % (result, rec["claim"][:160], (" (%s)" % "; ".join(_brief(e) for e in ev if e.get("ok"))) if ev else "", note))
    target = _val(a, "--item")
    if result == "refuted" and target:
        n = int(target)
        it = item(s, n)
        later = [x for x in s["items"] if x["id"] >= n and x["status"] in CLOSED + ("blocked",)]
        for x in later:
            x.setdefault("previous", []).append({"closed": x.get("closed"), "evidence": x["evidence"]})
            x["evidence"], x["status"] = [], "open"
            if spec(s, x["id"]).get("optional"):       # a refuted claim means the cause was not shown after all: these steps are now needed
                x.update(forced="a claim was refuted: %s" % rec["claim"][:100], plan=False, reason="")
        journal(key, "[checklist] back to item %d (%s): its claim was refuted; item(s) %s reopened" % (n, it["title"], ", ".join(str(x["id"]) for x in later) or "none"))
    save(key, s)
    return show(key, s)


def close_without(key: str, s: dict, n: int, how: str, reason: str, ask: str = "") -> str:
    cur = current(s)
    if cur is None or cur["id"] != n:
        raise StepError("only the current item can be %s" % ("skipped" if how == "skip" else "blocked"))
    sp = spec(s, n)
    flag = "skippable" if how == "skip" else "blockable"
    ask = ask_class(ask) if ask else ask
    if ask and (how != "block" or ask not in ASK_CLASSES):
        raise StepError("--ask goes with block, and its class is one of: %s" % ", ".join(ASK_CLASSES))
    if ask and ask not in ("stuck", "duplicate") and sp.get("needs_phase1") and not ((s.get("phase1") or {}).get("answers")):
        # a decision about the fix is asked only after the thinking: the digest's `purpose` and `decided` answers often settle it, and when they do not,
        # the person gets the question with the evidence (Protiviti rerun, 2026-11-19: the run asked "message or hide?" before asking what the setting is for)
        raise StepError("answer the question digest first (`shipwright step questions`, then `shipwright step facts ... --answers FILE`): what the broken "
                        "thing is for, where the fix belongs and what is already decided often settle this; if a decision is still needed, block after that")
    if not ask and not sp.get(flag):
        raise StepError("item %d is not %s: it closes only on evidence (%s)" % (n, flag, ", ".join(sp["need"])))
    if how == "skip" and sp.get("browser") and (s.get("fix") or {}).get("ui"):
        raise StepError("the fix changes the UI, so item %d is not skipped: it needs no deployment. Serve the fix checkout locally against staging "
                        "(the repo's playbook: `shipwright playbook`), sign in as the staging TEST user (`shipwright browser check --host URL`), and drive the "
                        "ticket's steps; earlier screenshots are not evidence for this run. A real dead end (the dev server will not start, the browser "
                        "cannot reach staging) is `shipwright step block %d --ask stuck --reason TEXT` with every attempt" % (n, n))
    if len((reason or "").strip()) < 20:
        raise StepError("--reason must say why, in a sentence (what was tried, what stopped it)")
    if ask and ask != "stuck" and s.get("kind") == "bug" and n < 9:
        raise StepError("a decision for a person is asked at item 9, once the cause is reproduced and rechecked (items 3 to 8 change nothing, so they run first): "
                        "the choice depends on the cause. Do item %d; a real dead end here is `--ask stuck` with every attempt" % n)
    if ask:   # the decision and the default you would take go to the person; nothing past this item is built
        reason = "needs a person (%s): %s" % (ask, reason.strip())
        cur["ask"] = ask
    cur["status"], cur["reason"], cur["closed"] = ("skipped" if how == "skip" else "blocked"), redact.text(reason.strip()), _today()
    telemetry.emit("step_" + cur["status"], key=key, item=n, ask=ask or "")
    journal(key, "[%d %s] %s: %s" % (n, cur["title"], cur["status"], cur["reason"]))
    save(key, s)
    return show(key, s)


def reopen_early_asks(key: str, s: dict) -> str:
    """A bug blocked for a person's decision before item 9 (allowed before 0.14.9) is reopened: the cause comes first. "" when there is none."""
    if s.get("kind") != "bug":
        return ""
    it = blocked(s)
    if not it or it["id"] >= 9 or it.get("ask", "stuck") == "stuck":
        return ""
    it.setdefault("previous", []).append({"closed": it.get("closed"), "reason": it.get("reason", ""), "status": "blocked"})
    it["status"] = "open"
    it.pop("reason", None)
    msg = ("item %d was blocked for a person's decision (%s) before the cause was proven; reopened: items 3 to 8 run first, and the "
           "decision is asked at item 9 with the cause and its evidence" % (it["id"], it.pop("ask")))
    journal(key, "[%d %s] %s" % (it["id"], it["title"], msg))
    save(key, s)
    return msg


def unblock(key: str, s: dict, n: int, decision: str) -> str:
    it = item(s, n)
    if it["status"] != "blocked":
        raise StepError("item %d is not blocked" % n)
    if len((decision or "").strip()) < 20:
        raise StepError("--decision must say what the person decided, who and when, in a sentence")
    it.setdefault("previous", []).append({"closed": it.get("closed"), "reason": it.get("reason", ""), "status": "blocked"})
    it["status"], it["decision"] = "open", redact.text(decision.strip())
    it.pop("reason", None)
    journal(key, "[%d %s] unblocked: %s" % (n, it["title"], it["decision"]))
    save(key, s)
    return show(key, s)


# ---------------------------------------------------------------- for the task state and the Stop hook

def unmet(key: str) -> list:
    """Reasons the ticket is not finished by its checklist; empty when there is no checklist or every item is closed."""
    if not exists(key):
        return []
    try:
        s = load(key)
        refresh(key, s)
    except (StepError, OSError) as e:
        return ["the checklist cannot be read: %s" % e]
    out = []
    for it in s["items"]:
        if it["status"] == "blocked":
            out.append("checklist item %d (%s) is blocked: %s" % (it["id"], it["title"], it.get("reason", "")))
        elif it["status"] not in CLOSED:
            out.append("checklist item %d (%s) is open (shipwright step %s)" % (it["id"], it["title"], key))
    return out


def session_hold(session_id: str) -> str:
    """Why this session may not stop yet: an open item on a checklist this session worked on, before any task exists to hold it. "" when it may stop."""
    if not session_id:
        return ""
    for f in sorted((home() / "tasks").glob("*/checklist.json")):
        try:
            s = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if session_id not in s.get("sessions", []):
            continue
        cur = current(s)
        if cur is None or cur["status"] == "blocked" or (s.get("cause_only") and cur["id"] >= 9):
            continue
        key = s.get("ticket") or f.parent.name
        sp = spec(s, cur["id"])
        out = ["Shipwright checklist %s is open at item %d (%s); a run does not end on an open item." % (key, cur["id"], cur["title"]),
               "Never end a turn to wait for a background job or a background agent: in a headless run that ends the run. Run the check in the foreground through "
               "`shipwright step done %d %s --run CMD ...` (it runs it, up to 15 minutes); a slow check is narrowed (one test file with the runner itself), not backgrounded. "
               "A subagent (the reproducer, claim-verify) is started in the foreground (never run_in_background) so its result comes back in this turn; "
               "one already running in the background is waited for, or its files are read, never left." % (cur["id"], key)]
        if sp.get("skippable"):
            out.append("Not reproduced, or blocked on access or a write, is not a stop: try the other surfaces, then `shipwright step skip %d %s --reason TEXT` listing every attempt, and go on." % (cur["id"], key))
        out.append("A decision only a person may take, or a real dead end: `shipwright step block %d %s --ask CLASS --reason TEXT` (classes: %s); the reason goes in the final message." % (cur["id"], key, ", ".join(ASK_CLASSES)))
        out.append("Otherwise do the item (`shipwright step %s`). A run asked only for the cause starts with `shipwright step start KEY --cause-only` and may stop after item 8." % key)
        return "\n".join(out)
    return ""


def is_blocked(key: str) -> bool:
    try:
        return exists(key) and blocked(load(key)) is not None
    except (StepError, OSError):
        return False


# ---------------------------------------------------------------- CLI

def _key(a: list) -> str:
    """The ticket: a KEY argument, else the task in this folder, else the most recently touched open checklist."""
    for x in a:
        if KEY_RE.match(x):
            return x
    try:
        import taskstate
        _root, t = taskstate.find_task(os.getcwd())
        if t and t.get("ticket"):
            return t["ticket"]
    except Exception:  # noqa: BLE001
        pass
    cands = []
    for f in (home() / "tasks").glob("*/checklist.json"):
        try:
            s = json.loads(f.read_text())
            if current(s) is not None:
                cands.append((f.stat().st_mtime, f.parent.name))
        except (OSError, ValueError):
            continue
    if not cands:
        raise StepError("no open checklist found: shipwright step start KEY --kind bug")
    return max(cands)[1]


def main(a: list, run=subprocess.run) -> int:
    """a: the arguments after `step`."""
    try:
        sub = a[0] if a and not KEY_RE.match(a[0]) and not a[0].startswith("--") else "show"
        rest = a[1:] if sub != "show" or (a and a[0] == "show") else a
        if sub == "start":
            key = next((x for x in rest if KEY_RE.match(x)), "")
            s = start(key, _val(rest, "--kind", ""), "--force" in rest, "--cause-only" in rest, "--reopen" in rest, run)
            if s.get("note"):
                print(s["note"] + "\n")
            print(show(key, s))
            return 0
        if sub == "verify":
            if not rest:
                raise StepError("usage: shipwright step verify \"CLAIM\" --result ... EVIDENCE")
            key = _key(rest[1:])
            s = load(key)
            print(verify(key, s, rest[0], rest[1:], run))
            return 0
        if sub == "questions":
            print("\n".join("%s (%s cite%s): %s" % (q["id"], q.get("cites", 0) or "no", "" if q.get("cites", 0) == 1 else "s", q["ask"]) for q in fix_questions()))
            return 0
        key = _key(rest)
        s = load(key)
        early = reopen_early_asks(key, s)
        if early:
            print(early + "\n", file=sys.stderr)
        again = refresh(key, s, run)
        if again:
            print("reopened item(s) %s: the worktree changed after they closed, so they are proven again on the code as it is now"
                  % ", ".join(map(str, again)), file=sys.stderr)
        if sub not in ("need", "probe", "facts", "questions"):
            planned = apply_plan(key, s)
            if planned:
                print("not needed for this ticket: item(s) %s (`shipwright step list` says why; `shipwright step need N --reason TEXT` adds one back)"
                      % ", ".join(map(str, planned)), file=sys.stderr)
        if sub in ("show", "list") and current(s) is not None and os.environ.get("CLAUDE_CODE_SESSION_ID", "") not in s.get("sessions", [""]):
            save(key, s)        # a session that looked at an open checklist owns it: the Stop hook holds it until the checklist is closed
        if sub == "show":
            print(show(key, s))
        elif sub == "list":
            print(listing(s))
        elif sub == "facts":
            print(facts(key, s, rest, run))
        elif sub == "probe":
            print(probe(key, s))
        elif sub == "need":
            if not rest or not rest[0].isdigit():
                raise StepError("usage: shipwright step need N --reason TEXT")
            print(need(key, s, int(rest[0]), _val(rest, "--reason")))
        elif sub == "unblock":
            if not rest or not rest[0].isdigit():
                raise StepError("usage: shipwright step unblock N --decision TEXT")
            print(unblock(key, s, int(rest[0]), _val(rest, "--decision")))
        elif sub in ("done", "skip", "block"):
            if not rest or not rest[0].isdigit():
                raise StepError("usage: shipwright step %s N ..." % sub)
            n = int(rest[0])
            if sub == "done":
                out = done(key, s, n, rest[1:], run)
                if apply_plan(key, s):
                    out = show(key, s)
                print(out)
            else:
                print(close_without(key, s, n, sub, _val(rest, "--reason"), _val(rest, "--ask") if sub == "block" else ""))
        else:
            print(__doc__, file=sys.stderr)
            return 2
        return 0
    except StepError as e:
        print("step: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
