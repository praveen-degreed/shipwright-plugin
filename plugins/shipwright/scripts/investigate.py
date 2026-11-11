"""Autonomous investigation support: read-only repo checkouts, lookups the agent would otherwise ask a human for, and a checker for the
final proposal (findings, bug proposal, solution proposal). Stdlib only, no model calls.

    shipwright checkout NAME [--asof DATE]    a checkout rewound to a date, for replaying an old ticket (nothing later exists in it)
    shipwright checkout NAME [--fresh]        a read-only worktree of your own clone at the fetched origin/main under $SHIPWRIGHT_HOME/checkouts (no copy; else a shallow `gh repo clone`)
    shipwright checkout search TERM           repos in the degreed org whose name or description matches (read-only)
    shipwright lookup suspects FILES [--days 60] [--terms a,b]   the recent changes to those files (most bugs are recent changes), terms ranked higher
    shipwright lookup commit COMMIT [--repo PATH]        why and by whom a commit was made, and the files it changed
    shipwright lookup release COMMIT [--repo PATH]       commit date, the first release tag that contains it, and what is NOT known (the deploy date)
    shipwright lookup history FILE [--repo PATH] [--since DATE]   the commits that touched a file
    shipwright lookup before COMMIT FILE [--repo PATH]   the file as it was before a commit (what the code did previously)
    shipwright proposal check FILE.json [--root repo=path ...]    verify a proposal; exit 1 lists what to fix; writes proposal.md

The proposal checker tests coverage, not just form: options, a failure-mode scan, evidence sources checked or not, dates labelled by kind."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ORG = "degreed"
REGISTRY = {  # what each known repo is for, so an investigation can pick where to look
    "Degreed": "the .NET monolith: web, APIs, jobs; stored procedures and tables are .sql files under trunk/Degreed.SqlDb",
    "fe-workspace": "the Angular front end (Nx monorepo)",
    "degreed-coach-builder": "Python (FastAPI) Maestro AI backend: coaches, role plays, voice, usage",
    "degreed-assistant": "Python assistant service (DGA) and dg_maestro",
    "degreed-dbt": "Snowflake dbt models for reports and BI (models/rpt, models/bi)",
    "degreed-data-science": "data science, ETL and infra",
}
SOURCES_REQUIRED = ("code", "git history", "release or deploy", "observability logs", "production data", "route trace")
CODE_REPOS = ("Degreed", "fe-workspace", "degreed-coach-builder", "degreed-assistant")  # every one is considered: read it, or say why not
DATE_KINDS = ("commit", "release", "deploy", "ticket")
CONFIDENCE = ("high", "medium", "low")
LAYERS = ("origin", "upstream", "downstream", "guard", "data")  # where an option changes things relative to where the wrong value/state is produced
CITE = re.compile(r"[\w./-]+\.\w{1,5}:\d+")


def home() -> Path:
    return Path(os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright"))


def _run(cmd, cwd=None, run=subprocess.run, timeout=600):
    return run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


# ---------------------------------------------------------------- checkouts
def _fresh_ref(src: Path, run=subprocess.run) -> tuple:
    """(ref, note): the clone's origin/main after a fetch; a failed fetch is said out loud, never hidden."""
    note = ""
    if _run(["git", "remote", "get-url", "origin"], cwd=src, run=run).returncode == 0:
        f = _run(["git", "fetch", "--quiet", "origin"], cwd=src, run=run, timeout=600)
        note = "" if f.returncode == 0 else " (the fetch failed: main may be stale)"
    ref = next((x for x in ("refs/remotes/origin/main", "refs/remotes/origin/master", "refs/heads/main", "HEAD")
                if _run(["git", "rev-parse", "--verify", "--quiet", x], cwd=src, run=run).returncode == 0), "HEAD")
    return ref, note


def checkout(name: str, base: Path = None, dest_root: Path = None, fresh: bool = False, run=subprocess.run, asof: str = "") -> dict:
    """A read-only detached worktree of the person's own clone at the freshly fetched origin/main: no copy of the repo, never stale, shared objects. The fetch only moves
    remote-tracking refs; the clone's own branch and files are not touched. With no local clone it falls back to a shallow GitHub clone with pushing disabled."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        raise ValueError("not a repo name: %r" % name)
    base = base or Path(os.environ.get("SHIPWRIGHT_REPOS_ROOT") or Path.home() / "Degreed")
    if asof and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", asof):
        raise ValueError("--asof needs a date like 2026-10-01")
    dest = (dest_root or home() / "checkouts") / (name + ("@" + asof if asof else ""))
    src = base / name
    if dest.exists() and fresh:
        import shutil
        if (dest / ".git").is_file() and (src / ".git").exists():       # a worktree of the clone: unregister it, then it can be re-made
            _run(["git", "-C", str(src), "worktree", "remove", "--force", str(dest)], run=run)
        shutil.rmtree(dest, ignore_errors=True)
    if not dest.exists() and asof:
        # a replay: only history up to the date is copied (no later commits, branches or tags exist in the checkout to be read)
        if not (src / ".git").exists():
            raise ValueError("--asof needs a local clone of %s to rewind (a GitHub-only clone is shallow)" % name)
        ref = next((x for x in ("refs/remotes/origin/main", "refs/remotes/origin/master", "refs/heads/main", "HEAD")
                    if _run(["git", "rev-parse", "--verify", "--quiet", x], cwd=src, run=run).returncode == 0), "HEAD")
        sha = _run(["git", "rev-list", "-1", "--before=%s 00:00:00" % asof, ref], cwd=src, run=run).stdout.strip()
        if not sha:
            raise ValueError("%s has no commit before %s" % (name, asof))
        dest.mkdir(parents=True, exist_ok=True)
        _run(["git", "init", "--quiet", "-b", "investigate-main"], cwd=dest, run=run)
        r = _run(["git", "fetch", "--quiet", "--no-tags", str(src), sha], cwd=dest, run=run, timeout=1800)
        if r.returncode:
            raise ValueError("could not copy history of %s up to %s: %s" % (name, asof, r.stderr.strip()[:200]))
        _run(["git", "checkout", "--quiet", "FETCH_HEAD"], cwd=dest, run=run)
        _run(["git", "checkout", "--quiet", "-B", "investigate-main"], cwd=dest, run=run)
        for t in _run(["git", "tag", "--merged", sha], cwd=src, run=run).stdout.split():
            tsha = _run(["git", "rev-list", "-1", t], cwd=src, run=run).stdout.strip()
            _run(["git", "tag", t, tsha], cwd=dest, run=run)
        source = "local clone %s rewound to %s (%s): nothing after that date is in this checkout" % (src, asof, sha[:9])
    elif not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        if (src / ".git").exists():
            ref, note = _fresh_ref(src, run)
            r = _run(["git", "-C", str(src), "worktree", "add", "--detach", "--quiet", str(dest), ref], run=run, timeout=1800)
            if r.returncode:
                raise ValueError("could not make a read-only worktree of %s: %s" % (src, r.stderr.strip()[:200]))
            source = "read-only worktree of your clone %s at %s%s" % (src, ref, note)
        else:
            r = _run(["gh", "repo", "clone", "%s/%s" % (ORG, name), str(dest), "--", "--depth", "1", "-q"], run=run)
            if r.returncode:
                raise ValueError("no local clone of %s and `gh repo clone %s/%s` failed: %s" % (name, ORG, name, (r.stderr or r.stdout).strip()[:200]))
            _run(["git", "remote", "set-url", "--push", "origin", "/dev/null"], cwd=dest, run=run)
            source = "gh repo clone %s/%s (shallow, read-only, push disabled)" % (ORG, name)
    elif (dest / ".git").is_file() and (src / ".git").exists():
        ref, note = _fresh_ref(src, run)                                  # an existing worktree is moved to the latest main, so it is never stale
        r = _run(["git", "-C", str(dest), "checkout", "--quiet", "--detach", ref], run=run)
        source = "existing worktree updated to %s%s" % (ref, note) if r.returncode == 0 else "existing worktree (could not move it to %s: %s)" % (ref, r.stderr.strip()[:120])
    else:
        source = "existing checkout"
    sha = _run(["git", "log", "-1", "--format=%h %cs"], cwd=dest, run=run).stdout.strip()
    return {"name": name, "path": str(dest), "head": sha, "source": source}


def search_org(term: str, run=subprocess.run) -> list:
    r = _run(["gh", "repo", "list", ORG, "--limit", "400", "--json", "name,description,pushedAt,isArchived"], run=run, timeout=120)
    if r.returncode:
        raise ValueError("`gh repo list` failed (is gh logged in?): %s" % (r.stderr or r.stdout).strip()[:200])
    t = term.lower()
    out = []
    for x in json.loads(r.stdout or "[]"):
        if t in (x["name"] + " " + (x.get("description") or "")).lower():
            out.append({"name": x["name"], "pushed": x["pushedAt"][:10], "archived": x["isArchived"], "description": x.get("description") or ""})
    return sorted(sorted(out, key=lambda x: x["pushed"], reverse=True), key=lambda x: x["archived"])  # active first, newest first


# ---------------------------------------------------------------- lookups
def release_info(repo: Path, commit: str, run=subprocess.run) -> dict:
    g = lambda *a: _run(["git", *a], cwd=repo, run=run).stdout.strip()  # noqa: E731
    c = g("log", "-1", "--format=%h|%cs|%s", commit)
    if not c:
        raise ValueError("no commit %s in %s" % (commit, repo))
    h, d, s = c.split("|", 2)
    tags = [t for t in g("tag", "--contains", commit).splitlines() if t]

    def key(t):
        return [int(x) if x.isdigit() else x for x in re.split(r"[.\-]", t.lstrip("vV"))]

    tags.sort(key=lambda t: [(0, x) if isinstance(x, int) else (1, x) for x in key(t)])
    first = tags[0] if tags else ""
    return {"commit": h, "subject": s[:100], "commit_date": d, "first_release_tag": first,
            "tag_date": g("log", "-1", "--format=%cs", first) if first else "", "tags_containing": len(tags),
            "deploy_date": None,
            "note": "A commit date is not a release date and a tag date is not a deploy date. The deploy date is unknown unless a release note or a deploy record says it: "
                    "label it kind=deploy only with that evidence, otherwise record the release/deploy source as not_checked with the reason."}


def commit_files(repo: Path, commit: str, run=subprocess.run) -> dict:
    """The files a commit changed: what a revert of it would touch, and where to look for what it replaced."""
    head = _run(["git", "log", "-1", "--format=%h|%cs|%s", commit], cwd=repo, run=run).stdout.strip()
    if not head:
        raise ValueError("no commit %s in %s" % (commit, repo))
    who = _run(["git", "log", "-1", "--format=%an", commit], cwd=repo, run=run).stdout.strip()
    body = _run(["git", "log", "-1", "--format=%b", commit], cwd=repo, run=run).stdout.strip()
    stat = _run(["git", "show", "--numstat", "--format=", commit], cwd=repo, run=run).stdout.splitlines()
    files = []
    for l in stat:
        parts = l.split("\t")
        if len(parts) == 3:
            files.append({"file": parts[2], "added": parts[0], "deleted": parts[1]})
    h, d, s = head.split("|", 2)
    return {"commit": h, "date": d, "subject": s[:100], "author": who, "body": body[:1500], "files": files}


def suspects(repo: Path, files: list, days: int = 60, terms: list = (), limit: int = 15, run=subprocess.run) -> list:
    """Recent changes to the files where the wrong value is produced or shown: most bugs are caused by a recent change, so look here first.
    The window ends at the checkout's HEAD (a rewound checkout ends at its as-of date). Commits whose diff added or removed a term rank higher."""
    import datetime
    ts = _run(["git", "log", "-1", "--format=%ct"], cwd=repo, run=run).stdout.strip()
    if not ts:
        return []
    since = datetime.datetime.fromtimestamp(int(ts) - days * 86400, datetime.timezone.utc).strftime("%Y-%m-%d")
    found = {}
    for f in files:
        for line in _run(["git", "log", "--since=%s" % since, "--format=%h|%cs|%an|%s", "--", f], cwd=repo, run=run).stdout.splitlines():
            h, d, a, s = line.split("|", 3)
            c = found.setdefault(h, {"commit": h, "date": d, "author": a, "subject": s[:100], "files": [], "terms": []})
            if f not in c["files"]:
                c["files"].append(f)
    for t in terms:
        for h in _run(["git", "log", "--since=%s" % since, "-S", t, "--format=%h", "--"] + list(files), cwd=repo, run=run).stdout.split():
            if h in found and t not in found[h]["terms"]:
                found[h]["terms"].append(t)
    ranked = sorted(found.values(), key=lambda c: (len(c["terms"]), len(c["files"]), c["date"]), reverse=True)[:limit]
    for c in ranked[:8]:
        tags = [t for t in _run(["git", "tag", "--contains", c["commit"]], cwd=repo, run=run).stdout.split() if t]
        c["first_tag"] = sorted(tags, key=lambda t: [int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", t.lstrip("vV"))])[0] if tags else ""
    return ranked


def history(repo: Path, file: str, since: str = "", limit: int = 15, run=subprocess.run) -> list:
    cmd = ["git", "log", "--follow", "--format=%h\t%cs\t%s", "-n", str(limit)] + (["--since=%s" % since] if since else []) + ["--", file]
    return [l.split("\t", 2) for l in _run(cmd, cwd=repo, run=run).stdout.splitlines() if l]


def before(repo: Path, commit: str, file: str, run=subprocess.run, max_lines: int = 400) -> str:
    r = _run(["git", "show", "%s^:%s" % (commit, file)], cwd=repo, run=run)
    if r.returncode:
        raise ValueError("%s did not exist before %s (or the commit has no parent): %s" % (file, commit, r.stderr.strip()[:120]))
    lines = r.stdout.splitlines()
    out = ["%5d  %s" % (i, l) for i, l in enumerate(lines[:max_lines], 1)]
    if len(lines) > max_lines:
        out.append("... %d more lines" % (len(lines) - max_lines))
    return "\n".join(out)


# ---------------------------------------------------------------- the proposal
def _refs(items, where, roots, check_ref) -> list:
    p = []
    for r in items or []:
        if not isinstance(r, dict):
            p.append("%s: a reference must be an object with repo, path and line" % where)
            continue
        p += check_ref(r, roots, where)
    return p


LIVE_STATUS = ("alive", "legacy", "unreachable", "unknown")


def lint_decision(bug: dict) -> list:
    """What happens after the cause: a high confidence cause goes straight to a worktree and a fix; anything less is reproduced on main first."""
    d = bug.get("decision")
    if not isinstance(d, dict):
        return ["bug.decision is missing: say what happens next, fix (the code proves the cause, high confidence) or reproduce (it does not: reproduce on main first)"]
    p = []
    if d.get("next") not in ("fix", "reproduce"):
        p.append("bug.decision.next must be fix or reproduce")
    if not (d.get("why") or "").strip():
        p.append("bug.decision.why: say why the code does, or does not, prove the cause")
    if d.get("next") == "fix" and bug.get("confidence") != "high":
        p.append("bug.decision.next is fix but the confidence is %s: only a high confidence cause goes straight to a worktree and a fix; otherwise reproduce on main first" % bug.get("confidence"))
    if d.get("next") == "reproduce":
        rp = d.get("reproduce") if isinstance(d.get("reproduce"), dict) else {}
        steps = rp.get("steps")
        if not (isinstance(steps, list) and steps and all(str(x).strip() for x in steps)):
            p.append("bug.decision.reproduce.steps: list the exact steps (request, screen, user, data) to reproduce it on main")
        if not (rp.get("expect") or "").strip():
            p.append("bug.decision.reproduce.expect: say what you expect to see if the cause is right (and what refutes it)")
    return p


def lint_liveness(bug: dict) -> list:
    """Code found is not code in use. For the origin and every place the bug is named, say whether it is really reached: statically (who calls it, which route, which
    screen, which flag) and at run time (traffic in an environment, or why it could not be checked). Legacy or unreachable code needs a note on why the bug still matters."""
    p, entries = [], bug.get("liveness")
    if not isinstance(entries, list) or not entries:
        return ["bug.liveness is missing: for the origin and each place in bug.where, say whether the code is really in use (static: callers, route, screen or flag; runtime: traffic in an "
                "environment or why it could not be checked): status alive|legacy|unreachable|unknown"]
    seen = {e.get("path") for e in entries if isinstance(e, dict)}
    for where in [(bug.get("origin") or {}).get("path")] + [w.get("path") for w in (bug.get("where") or []) if isinstance(w, dict)]:
        if where and where not in seen:
            p.append("bug.liveness has no entry for %s: is it really in use?" % where)
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            p.append("bug.liveness %d must be an object" % i)
            continue
        w = "bug.liveness %d (%s)" % (i, e.get("path", "?"))
        if e.get("status") not in LIVE_STATUS:
            p.append("%s: status must be %s" % (w, "|".join(LIVE_STATUS)))
        for k in ("static", "runtime"):
            if not (e.get(k) or "").strip():
                p.append("%s: say what you checked in %s (or why it could not be checked)" % (w, k))
        if e.get("status") in ("legacy", "unreachable") and not (e.get("note") or "").strip():
            p.append("%s: legacy or unreachable code needs a note on why the bug or the fix still matters" % w)
    return p


def lint_proposal(r: dict, roots: dict, check_ref) -> list:
    """Everything that stops a proposal from being handed to the human. Empty means it may go."""
    p = []
    if not isinstance(r, dict):
        return ["the proposal must be a JSON object"]
    for f in ("ticket", "summary"):
        if not r.get(f):
            p.append("missing %r" % f)
    findings = r.get("findings") or []
    if not findings:
        p.append("no findings")
    for i, f in enumerate(findings):
        hs = f.get("how_sure")
        if not isinstance(hs, int) or not 1 <= hs <= 5:
            p.append("finding %d: how_sure must be 1 to 5" % i)
            continue
        if not f.get("text"):
            p.append("finding %d has no text" % i)
        if hs >= 2 and not f.get("evidence"):
            p.append("finding %d claims more than 'said so' but cites no evidence" % i)
        p += _refs(f.get("evidence"), "finding %d" % i, roots, check_ref)
    # evidence sources: every kind of source named, checked or not, and a reason when not
    src = {s.get("name"): s for s in r.get("evidence_sources") or [] if isinstance(s, dict)}
    for need in SOURCES_REQUIRED:
        s = src.get(need)
        if not s:
            p.append("evidence_sources must say whether %r was checked" % need)
        elif s.get("status") not in ("checked", "not_checked") or not (s.get("note") or "").strip():
            p.append("evidence source %r needs status checked|not_checked and a note (for not_checked: why, and what was tried)" % need)
    # dates: commit, release and deploy are different things
    dates = r.get("dates") or []
    for d in dates:
        if d.get("kind") not in DATE_KINDS:
            p.append("date %r needs kind commit|release|deploy|ticket" % d.get("what"))
        if d.get("kind") == "deploy" and not (d.get("evidence") or "").strip():
            p.append("a deploy date needs the evidence it came from (a release note or a deploy record), not a commit or tag date")
    seen = {c.get("name"): c for c in r.get("repos_considered") or [] if isinstance(c, dict)}
    for name in CODE_REPOS:
        c = seen.get(name)
        if not c:
            p.append("repos_considered must say whether %s was read (the request often crosses UI, .NET and Python: shipwright trace shows which sides)" % name)
        elif c.get("status") not in ("read", "not_read") or not (c.get("note") or "").strip():
            p.append("repos_considered %s needs status read|not_read and a note (for not_read: why it cannot be on this path)" % name)
    bug = r.get("bug") or {}
    if not bug.get("what") or not bug.get("cause"):
        p.append("bug needs 'what' and 'cause'")
    if bug.get("confidence") not in CONFIDENCE:
        p.append("bug.confidence must be high, medium or low")
    if bug.get("confidence") == "high" and not any(isinstance(f.get("how_sure"), int) and f["how_sure"] >= 4 for f in findings):
        p.append("bug confidence is high but no finding is stronger than 'pointed at the line' plus reasoning (needs 'ran it' or 'reproduced')")
    if bug.get("cause") and not bug.get("competing_explanations"):
        p.append("a cause is claimed with no competing explanation considered")
    p += _refs(bug.get("where"), "bug.where", roots, check_ref)
    if not bug.get("where"):
        p.append("bug.where must name where the bug is (repo, path, line)")
    org = bug.get("origin") or {}
    if not org.get("path") or not (org.get("why") or "").strip():
        p.append("bug.origin must name the first place the wrong value or state is produced (repo, path, line, and why it is the first place): the code that calculates it, not where it shows up")
    else:
        p += _refs([org], "bug.origin", roots, check_ref)
    p += lint_liveness(bug)
    p += lint_decision(bug)
    reg = bug.get("regression") or {}
    if not isinstance(reg.get("is_regression"), bool):
        p.append("bug.regression.is_regression must be true or false: most bugs are caused by a recent change, so say whether one did (shipwright lookup suspects FILES shows the "
                 "last 60 days of changes to the origin files; the scout brief lists them too)")
    elif not reg["is_regression"] and not (reg.get("checked") or "").strip():
        p.append("not a regression? say what recent history you examined (window and commits) and why none of it explains the bug: bug.regression.checked")
    if reg.get("is_regression"):
        if not reg.get("commit") or not (reg.get("previous_behaviour") or "").strip() or not (reg.get("intent") or "").strip():
            p.append("a regression needs the culprit commit, what the code did before (shipwright lookup before COMMIT FILE) and what that commit was meant to fix: "
                     "read its message and body (shipwright lookup commit COMMIT), and fix without undoing that intent")
        has_release = any(d.get("kind") in ("release", "deploy") for d in dates) or (src.get("release or deploy") or {}).get("status") == "not_checked"
        if not has_release:
            p.append("a regression needs a release or deploy date, or the release/deploy source marked not_checked with why")
    # a scan of what else is wrong on the same code path
    fm = r.get("failure_modes") or []
    if not fm and not (r.get("failure_scan_note") or "").strip():
        p.append("no failure-mode scan: list what else can go wrong on this code path (errors, timeouts, lost writes), or say in failure_scan_note what was scanned and found clean")
    for i, f in enumerate(fm):
        if f.get("status") not in ("confirmed", "possible", "ruled_out") or not f.get("text"):
            p.append("failure mode %d needs text and status confirmed|possible|ruled_out" % i)
        p += _refs(f.get("evidence"), "failure mode %d" % i, roots, check_ref)
    # the solution: options, not one idea
    sol = r.get("solution") or {}
    opts = sol.get("options") or []
    if len(opts) < 2:
        p.append("a solution proposal needs at least two options with trade-offs")
    names = []
    for i, o in enumerate(opts):
        for f in ("name", "summary", "trade_offs", "risks", "first_test"):
            if not (o.get(f) or "").strip():
                p.append("option %d is missing %r" % (i, f))
        names.append(o.get("name"))
        p += _refs(o.get("where"), "option %d" % i, roots, check_ref)
    if opts and sol.get("recommended") not in names:
        p.append("solution.recommended must name one of the options")
    for o in opts:
        if o.get("layer") not in LAYERS:
            p.append("option %r needs layer %s: origin = changes the code that produces the wrong value or state; upstream = a producer before it; "
                     "downstream = a consumer or report compensating; guard = a check, clamp, retry or fallback that hides it; data = correcting stored data" % (o.get("name"), "|".join(LAYERS)))
    rec0 = next((o for o in opts if o.get("name") == sol.get("recommended")), None)
    if rec0 and rec0.get("layer") in ("downstream", "guard", "data") and not CITE.search((sol.get("why") or "") + " " + (rec0.get("why_layer") or "")):
        p.append("the recommended option changes the %s layer, not the origin: fix where the wrong value is produced, unless you cite file:line showing the origin cannot be changed or "
                 "that the state it would handle is legitimate (put the citation in solution.why or the option's why_layer)" % rec0.get("layer"))
    for i, o in enumerate(opts):
        if o.get("name") != sol.get("recommended") and not (o.get("why_not") or "").strip():
            p.append("option %r is not recommended: say why not (why_not), especially a restore option, so the human can see it was weighed" % o.get("name"))
    if reg.get("is_regression") and opts:
        restoring = [o for o in opts if o.get("restores_previous")]
        if not restoring:
            p.append("this is a regression: one option must restore the previous behaviour (restores_previous: true), so the human can compare it with a new design")
        for o in restoring:
            if not (o.get("reintroduces") or "").strip():
                p.append("option %r restores the previous behaviour: say in 'reintroduces' how it avoids bringing back what the culprit commit was meant to fix" % o.get("name"))
            if not re.search(r"\b[0-9a-f]{7,40}\b", o.get("restores") or ""):
                p.append("option %r says it restores the previous behaviour but its 'restores' text names no commit: say which earlier code it re-applies, by commit "
                         "(shipwright lookup before COMMIT FILE shows it). Adding a new mechanism is not restoring the old one" % o.get("name"))
    # burden of proof: do not recommend against putting back known-good behaviour on a hunch
    if reg.get("is_regression") and opts and sol.get("recommended") in names:
        rec = next((o for o in opts if o.get("name") == sol.get("recommended")), {})
        if not rec.get("restores_previous"):
            for o in opts:
                if o.get("restores_previous") and not re.search(r"[\w./-]+\.\w{1,5}:\d+", o.get("why_not") or ""):
                    p.append("this is a regression and you recommend something other than restoring the previous behaviour: the restore option %r must say why not with a "
                             "specific citation (file:line) of what would break, not a general risk" % o.get("name"))
    # what is left for the human: only what could not be found, and what was tried
    for i, q in enumerate(r.get("open_items") or []):
        if not (q.get("question") or "").strip() or not (q.get("needs") or "").strip():
            p.append("open item %d needs a question and who or what can answer it" % i)
        if not q.get("tried"):
            p.append("open item %d lists nothing that was tried: look it up first (checkout, history, release, logs), ask only what that could not answer" % i)
    return p


VERDICTS = ("already_delivered", "partial", "new", "inventory_only")
REQUEST_KINDS = ("feature", "task", "analysis")
CHANGE_SOURCES = ("code", "git history", "route trace")


def lint_change(r: dict, roots: dict, check_ref, lint_surfaces) -> list:
    """A developer's first proposal for a feature, task or 'what is available' check: what already exists, what depends on what, what to change, what to verify.
    Empty means it may go to the human. Surfaces and work items reuse the surface-map checker (paths and citations verified on disk)."""
    p = []
    if not isinstance(r, dict):
        return ["the proposal must be a JSON object"]
    for f in ("ticket", "summary"):
        if not r.get(f):
            p.append("missing %r" % f)
    if r.get("request_kind") not in REQUEST_KINDS:
        p.append("request_kind must be %s" % " | ".join(REQUEST_KINDS))
    v = r.get("verdict")
    if v not in VERDICTS:
        p.append("verdict must be %s: is what the request asks already there?" % " | ".join(VERDICTS))
    seen = {c.get("name"): c for c in r.get("repos_considered") or [] if isinstance(c, dict)}
    for name in CODE_REPOS:
        c = seen.get(name)
        if not c or c.get("status") not in ("read", "not_read") or not (c.get("note") or "").strip():
            p.append("repos_considered must say for %s: read, or not_read with why it is not on this request's path" % name)
    src = {s.get("name"): s for s in r.get("evidence_sources") or [] if isinstance(s, dict)}
    for need in CHANGE_SOURCES:
        s = src.get(need)
        if not s or s.get("status") not in ("checked", "not_checked") or not (s.get("note") or "").strip():
            p.append("evidence_sources must say whether %r was checked, with a note (for not_checked: why)" % need)
    avail = r.get("available") or []
    for i, a in enumerate(avail):
        if a.get("status") not in ("delivered", "partial") or not (a.get("what") or "").strip():
            p.append("available %d needs what and status delivered|partial" % i)
        p += check_ref(a, roots, "available %d" % i)
    gaps = [g for g in r.get("gaps") or [] if str(g).strip()]
    surfaces = r.get("surfaces") or []
    if v == "already_delivered":
        if not any(a.get("status") == "delivered" for a in avail):
            p.append("already_delivered needs at least one cited available entry with status delivered, in the repo that does the work")
        if gaps:
            p.append("already_delivered but gaps are listed: that is partial")
    elif v == "inventory_only":
        if not avail:
            p.append("inventory_only needs the available list: what exists, cited")
        if surfaces:
            p.append("inventory_only lists changes: if the request asks for changes the verdict is partial or new")
    elif v in ("partial", "new"):
        if v == "partial" and not avail:
            p.append("partial needs the available list: what already exists, cited")
        if v == "new" and not [t for t in r.get("searched") or [] if str(t).strip()]:
            p.append("new needs `searched`: the terms you looked for to be sure it does not already exist (shipwright scout shows what it searched)")
        if not gaps:
            p.append("%s needs gaps: what the request needs that is not there" % v)
        if not surfaces:
            p.append("%s needs the list of changes (surfaces): each file to modify or create, in which repo, and why" % v)
    # cross-layer: when the request spans UI and backend, the chief relays between the layers and records what each side needs and offers
    fe_read = (seen.get("fe-workspace") or {}).get("status") == "read"
    be_read = any((seen.get(n) or {}).get("status") == "read" for n in ("Degreed", "degreed-coach-builder", "degreed-assistant"))
    cross = fe_read and be_read
    contract = r.get("contract") or []
    for i, c in enumerate(contract):
        w = "contract %d" % i
        if not (c.get("need") or "").strip():
            p.append("%s needs `need`: what the UI (or consuming side) requires, in words and fields" % w)
        if c.get("verdict") not in ("exists", "missing", "mismatch"):
            p.append("%s: verdict must be exists | missing | mismatch" % w)
        if c.get("needed_by"):
            p += check_ref(c["needed_by"], roots, w + " needed_by")
        if c.get("verdict") in ("exists", "mismatch"):
            if not c.get("offered_by"):
                p.append("%s is %s: cite where the producing side offers it (offered_by)" % (w, c.get("verdict")))
            else:
                p += check_ref(c["offered_by"], roots, w + " offered_by")
        if c.get("verdict") in ("missing", "mismatch") and not (c.get("resolution") or "").strip():
            p.append("%s is %s: say how it is resolved (a surface number from the list of changes, or an open item)" % (w, c.get("verdict")))
    if cross and v in ("partial", "new", "already_delivered") and not contract:
        p.append("the request spans UI and backend: list each thing the UI needs and the backend offers in `contract`, with verdict exists | missing | mismatch")
    dlg = r.get("dialogue") or []
    for i, d in enumerate(dlg):
        w = "dialogue %d" % i
        if d.get("round") not in (1, 2):
            p.append("%s: round must be 1 or 2 (at most two rounds between the layers)" % w)
        if d.get("from") not in ("chief", "backend", "frontend") or d.get("to") not in ("chief", "backend", "frontend") or d.get("from") == d.get("to"):
            p.append("%s: from and to must be two different parties of chief | backend | frontend" % w)
        if d.get("kind") not in ("ask", "answer") or not (d.get("text") or "").strip():
            p.append("%s needs kind ask|answer and text" % w)
        if d.get("kind") == "answer":
            if not d.get("cites"):
                p.append("%s is an answer with no citation: a layer investigator answers from code, cited" % w)
            p += _refs(d.get("cites"), w, roots, check_ref)
        if (d.get("from") in ("backend", "frontend")) and d.get("to") in ("backend", "frontend"):
            p.append("%s goes straight between the layers: the chief relays (backend -> chief -> frontend)" % w)
    if cross and v in ("partial", "new", "already_delivered"):
        if not any(d.get("kind") == "ask" for d in dlg) or not any(d.get("kind") == "answer" for d in dlg):
            p.append("the chief must relay between the layers: ask the backend investigator what exists, give its answer to the frontend investigator, and record the exchange in `dialogue`")
    deps = r.get("dependencies") or []
    if not deps and not (r.get("dependencies_note") or "").strip():
        p.append("dependencies: list what this depends on and what depends on it (callers, consumers, settings, other repos), cited, or say in dependencies_note what you checked and found none")
    for i, d in enumerate(deps):
        if not (d.get("relation") or "").strip() or not (d.get("why") or "").strip():
            p.append("dependency %d needs relation and why" % i)
        p += check_ref(d, roots, "dependency %d" % i)
    if v in ("partial", "new") and not [a for a in r.get("verify_areas") or [] if (a.get("area") or "").strip() and (a.get("how") or "").strip()]:
        p.append("verify_areas: list what must be verified after the change (existing behaviour that could break, the new behaviour), each with how")
    if surfaces or r.get("work_items") or r.get("open_questions"):
        for msg in lint_surfaces(r, roots):
            if "no surfaces" in msg and v in ("already_delivered", "inventory_only"):
                continue
            p.append(msg)
    for i, q in enumerate(r.get("open_items") or []):
        if not (q.get("question") or "").strip() or not (q.get("needs") or "").strip():
            p.append("open item %d needs a question and who or what can answer it" % i)
        if not q.get("tried"):
            p.append("open item %d lists nothing that was tried: look it up first, ask only what that could not answer" % i)
    return p


def render_change(r: dict) -> str:
    def ref(x):
        return "%s:%s%s" % (x.get("repo"), x.get("path"), ":%s" % x["line"] if x.get("line") else "")

    L = ["# %s: change proposal (%s)" % (r.get("ticket"), r.get("verdict")), "", r.get("summary", ""), ""]
    L += ["## What is already there"] + (["- [%s] %s  (%s)%s" % (a.get("status"), a.get("what"), ref(a), " - " + a["note"] if a.get("note") else "") for a in r.get("available") or []] or ["- nothing found; searched: " + ", ".join(r.get("searched") or [])])
    if r.get("gaps"):
        L += ["", "## What the request needs that is not there"] + ["- %s" % g for g in r["gaps"]]
    L += ["", "## Dependencies (areas to verify before and after)"] + (["- %s %s: %s" % (d.get("relation"), ref(d), d.get("why")) for d in r.get("dependencies") or []] or ["- " + (r.get("dependencies_note") or "")])
    if r.get("contract"):
        L += ["", "## Cross-layer contract (what the UI needs against what the backend offers)"]
        for c in r["contract"]:
            L.append("- [%s] %s%s%s%s" % (c.get("verdict"), c.get("need"), "  needed at " + ref(c["needed_by"]) if c.get("needed_by") else "", "  offered at " + ref(c["offered_by"]) if c.get("offered_by") else "",
                                      "  -> " + c["resolution"] if c.get("resolution") else ""))
    if r.get("dialogue"):
        L += ["", "## Exchange between the layers (relayed by the chief)"]
        for d in r["dialogue"]:
            L.append("- round %s, %s to %s (%s): %s%s" % (d.get("round"), d.get("from"), d.get("to"), d.get("kind"), d.get("text"), "  [" + ", ".join(ref(c) for c in d.get("cites") or []) + "]" if d.get("cites") else ""))
    if r.get("surfaces"):
        L += ["", "## Proposed changes"]
        for i, s in enumerate(r["surfaces"]):
            L.append("%d. [%s] %s `%s` in %s: %s" % (i, s.get("layer"), s.get("change"), s.get("path"), s.get("repo"), s.get("why")))
    if r.get("work_items"):
        L += ["", "## Work items and order"] + ["- %s: %s (surfaces %s; after %s)" % (w.get("id"), w.get("title"), w.get("surfaces"), ", ".join(w.get("depends_on") or []) or "nothing") for w in r["work_items"]]
    if r.get("verify_areas"):
        L += ["", "## What to verify"] + ["- %s: %s" % (a.get("area"), a.get("how")) for a in r["verify_areas"]]
    qs = r.get("open_questions") or []
    if qs:
        L += ["", "## Open questions"] + ["- %s %s" % (q.get("question"), "(for you)" if q.get("ask_human") else "(answered from code: %s)" % q.get("answer")) for q in qs]
    L += ["", "## Open items (could not be found out without a person)"] + (["- %s (needs: %s; tried: %s)" % (q.get("question"), q.get("needs"), "; ".join(q.get("tried") or [])) for q in r.get("open_items") or []] or ["- none"])
    L += ["", "## Evidence sources"] + ["- %s: **%s**, %s" % (s.get("name"), s.get("status"), s.get("note")) for s in r.get("evidence_sources") or []]
    L += ["", "## Repos considered"] + ["- %s: **%s**, %s" % (c.get("name"), c.get("status"), c.get("note")) for c in r.get("repos_considered") or []]
    return "\n".join(L) + "\n"


def render(r: dict) -> str:
    L = ["# %s: findings, bug proposal and solution proposal" % r.get("ticket"), "", r.get("summary", ""), ""]
    L += ["## Findings"]
    sure = {1: "said so", 2: "pointed at the line", 3: "showed it", 4: "ran it", 5: "reproduced"}
    for f in r.get("findings") or []:
        ev = ", ".join("%s:%s%s" % (e.get("repo"), e.get("path"), ":%s" % e["line"] if e.get("line") else "") for e in f.get("evidence") or [])
        L.append("- (%s) %s%s" % (sure.get(f.get("how_sure"), "?"), f.get("text"), " [%s]" % ev if ev else ""))
    L += ["", "### Evidence sources"] + ["- %s: **%s**, %s" % (s.get("name"), s.get("status"), s.get("note")) for s in r.get("evidence_sources") or []]
    if r.get("repos_considered"):
        L += ["", "### Repos considered"] + ["- %s: **%s**, %s" % (c.get("name"), c.get("status"), c.get("note")) for c in r["repos_considered"]]
    if r.get("dates"):
        L += ["", "### Dates"] + ["- %s: %s (%s)%s" % (d.get("what"), d.get("date"), d.get("kind"), ", " + d["evidence"] if d.get("evidence") else "") for d in r["dates"]]
    b = r.get("bug") or {}
    L += ["", "## Bug proposal", "", "**What:** %s" % b.get("what"), "", "**Cause (%s confidence):** %s" % (b.get("confidence"), b.get("cause"))]
    dec = b.get("decision") or {}
    if dec.get("next") == "fix":
        L += ["", "**Next step:** fix. %s Create a worktree from the latest main, fix it, and stop with the local test." % dec.get("why", "")]
    elif dec.get("next") == "reproduce":
        rp = dec.get("reproduce") or {}
        L += ["", "**Next step:** reproduce on main first. %s" % dec.get("why", "")] + ["%d. %s" % (i, x) for i, x in enumerate(rp.get("steps") or [], 1)] + ["Expect: %s" % rp.get("expect", "")]
    L += ["", "**Where:**"] + ["- %s:%s%s %s" % (w.get("repo"), w.get("path"), ":%s" % w["line"] if w.get("line") else "", w.get("role", "")) for w in b.get("where") or []]
    if b.get("competing_explanations"):
        L += ["", "**Competing explanations:**"] + ["- %s" % c for c in b["competing_explanations"]]
    reg = b.get("regression") or {}
    if reg.get("is_regression"):
        L += ["", "**Regression** since `%s`. Before: %s" % (reg.get("commit"), reg.get("previous_behaviour"))]
    if b.get("impact"):
        L += ["", "**Impact:** %s" % b["impact"]]
    L += ["", "**Failure modes on the same path:**"] + (["- [%s] %s" % (f.get("status"), f.get("text")) for f in r.get("failure_modes") or []] or ["- " + (r.get("failure_scan_note") or "")])
    s = r.get("solution") or {}
    L += ["", "## Solution proposal", "", "Recommended: **%s**. %s" % (s.get("recommended"), s.get("why", ""))]
    for o in s.get("options") or []:
        L += ["", "### Option: %s%s" % (o.get("name"), " (restores the previous behaviour: %s)" % o.get("restores", "") if o.get("restores_previous") else ""), o.get("summary", ""),
              "- Trade-offs: %s" % o.get("trade_offs"), "- Risks: %s" % o.get("risks"), "- First test: %s" % o.get("first_test")]
        if o.get("why_not"):
            L.append("- Why not recommended: %s" % o["why_not"])
        for w in o.get("where") or []:
            L.append("- Where: %s:%s%s" % (w.get("repo"), w.get("path"), ":%s" % w["line"] if w.get("line") else ""))
    if s.get("decisions_for_human"):
        L += ["", "### Decisions for you"] + ["- %s" % d for d in s["decisions_for_human"]]
    L += ["", "## Open items (could not be found out without a person)"]
    L += ["- %s (needs: %s; tried: %s)" % (q.get("question"), q.get("needs"), "; ".join(q.get("tried") or [])) for q in r.get("open_items") or []] or ["- none"]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- command line
def main(a: list, check_ref, find_repos, lint_surfaces=None) -> int:
    def arg(flag, default=None):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default

    cmd = a[0]
    if cmd == "checkout":
        if len(a) >= 3 and a[1] == "search":
            for x in search_org(a[2]):
                print("%-34s %s%s  %s" % (x["name"], x["pushed"], " ARCHIVED" if x["archived"] else "", x["description"][:70]))
            return 0
        if len(a) < 2:
            print("usage: shipwright checkout NAME [--fresh] | checkout search TERM\nknown repos:\n" + "\n".join("  %-22s %s" % kv for kv in REGISTRY.items()), file=sys.stderr)
            return 1
        c = checkout(a[1], fresh="--fresh" in a, asof=arg("--asof", ""))
        print("%s  %s  (%s)\n  %s" % (c["name"], c["path"], c["head"], c["source"]))
        return 0
    if cmd == "lookup" and len(a) >= 3:
        repo = Path(arg("--repo", "."))
        if a[1] == "release":
            print(json.dumps(release_info(repo, a[2]), indent=1))
        elif a[1] == "commit":
            c = commit_files(repo, a[2])
            print("%s  %s  %s  (%s)\n%s\n%s" % (c["commit"], c["date"], c["subject"], c["author"], c["body"], "\n".join("  +%s -%s  %s" % (f["added"], f["deleted"], f["file"]) for f in c["files"])))
        elif a[1] == "suspects":
            fl = [x for x in (arg("--files", a[2]) or "").split(",") if x]
            for c in suspects(repo, fl, int(arg("--days", "60")), [t for t in (arg("--terms", "") or "").split(",") if t]):
                print("%s  %s  %-14s %s%s%s" % (c["commit"], c["date"], c["author"][:14], c["subject"][:70], "  [terms: %s]" % ",".join(c["terms"]) if c["terms"] else "",
                                                  "  [%s]" % c["first_tag"] if c.get("first_tag") else ""))
        elif a[1] == "history":
            for h, d, s in history(repo, a[2], arg("--since", "")):
                print("%s  %s  %s" % (h, d, s[:100]))
        elif a[1] == "before" and len(a) >= 4:
            print(before(repo, a[2], a[3]))
        else:
            print("usage: shipwright lookup release COMMIT | commit COMMIT | suspects FILE,FILE [--days 60] [--terms a,b] | history FILE [--since DATE] | before COMMIT FILE   [--repo PATH]", file=sys.stderr)
            return 1
        return 0
    if cmd == "proposal" and a[1:2] == ["check"] and len(a) >= 3:
        f = Path(a[2])
        try:
            r = json.loads(f.read_text())
        except (OSError, ValueError) as e:
            raise ValueError("not a readable proposal: %s" % e)
        roots = dict(x.split("=", 1) for i, x in enumerate(a) if i and a[i - 1] == "--root" and "=" in x)
        for d in (home() / "checkouts").glob("*") if (home() / "checkouts").is_dir() else []:
            roots.setdefault(d.name, str(d))
        for n, pth in find_repos().items():
            roots.setdefault(n, pth)
        if isinstance(r, dict) and r.get("kind") == "change":
            p = lint_change(r, roots, check_ref, lint_surfaces or (lambda *_: []))
        else:
            p = lint_proposal(r, roots, check_ref)
        if p:
            print("proposal not accepted:\n- " + "\n- ".join(p), file=sys.stderr)
            return 1
        out = f.with_suffix(".md")
        out.write_text(render_change(r) if r.get("kind") == "change" else render(r))
        print("proposal accepted; written %s" % out)
        return 0
    print("usage: shipwright checkout|lookup|proposal ...", file=sys.stderr)
    return 1
