"""Task state shared by the CLI and the hooks. Stdlib only.

The state lives in `<worktree>/.shipwright/task.json`. Hooks read it; only `shipwright task` writes it, and gate results
are recorded from real exit codes, never from what a model claims."""

from __future__ import annotations

import contextlib
import fnmatch
import os
import re
import json
import shutil
import sys
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows: no file locking; a single writer is assumed there
    fcntl = None

FILE = Path(".shipwright") / "task.json"
LOCK = Path(".shipwright") / "task.lock"


class TaskStateError(ValueError):
    """task.json exists but cannot be read. Silence would switch every hook off for that task, so callers must say so."""


def state_warning(err: Exception) -> str:
    return "Shipwright: %s This task is NOT being enforced until the file is fixed." % err


def find_task(start) -> tuple:
    """Walk up from `start`; return (root, data) or (None, None) when there is no task. Raises TaskStateError when task.json exists but is unreadable or not valid JSON."""
    p = Path(start or ".").resolve()
    for d in [p, *p.parents]:
        f = d / FILE
        if f.is_file():
            try:
                data = json.loads(f.read_text())
            except (OSError, ValueError) as e:
                bak = f.with_name(f.name + ".bak")
                raise TaskStateError("the task state %s cannot be read (%s: %s)." % (f, type(e).__name__, str(e)[:80]) +
                                     ((" The last good copy is %s: restore it with `cp %s %s`." % (bak, bak, f)) if bak.is_file() else " There is no .bak copy."))
            if not isinstance(data, dict):
                raise TaskStateError("the task state %s is not a JSON object." % f)
            return d, data
    return None, None


def _atomic_write(f: Path, text: str) -> None:
    """Write a file so that a crash leaves either the old or the new content, never half of one: a temp file in the same folder, then a rename."""
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name("%s.%d.tmp" % (f.name, os.getpid()))
    try:
        tmp.write_text(text)
        os.replace(tmp, f)
    finally:
        if tmp.exists():
            tmp.unlink()


def save(root: Path, data: dict) -> None:
    import os
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if sid and sid not in data.setdefault("sessions", []):
        data["sessions"] = (data["sessions"] + [sid])[-10:]   # the sessions that worked this task: the Stop hook holds only those, never a watcher's
    f = Path(root) / FILE
    if f.is_file():
        try:
            json.loads(f.read_text())
            shutil.copy2(f, f.with_name(f.name + ".bak"))      # keep the last good state; never overwrite it with a bad one
        except (OSError, ValueError):
            pass
    _atomic_write(f, json.dumps(data, indent=2))
    write_snapshot(root, data)


@contextlib.contextmanager
def locked(root):
    """Hold the task's lock around a load-modify-save so two `shipwright task` commands cannot lose each other's update. Blocks until the lock is free.
    macOS and Linux (fcntl.flock); on Windows it does nothing."""
    f = Path(root) / LOCK
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a") as fh:
        if fcntl:
            fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(fh, fcntl.LOCK_UN)


STEPS = ("triage", "plan", "test first", "build", "verify", "review", "pr")


def step_states(t: dict) -> list:
    """(name, state) per step of the delivery, state done | now | todo, for a progress display. Derived from what the task has recorded."""
    c = (t.get("criteria") or {}).get("text", "")
    checks = t.get("criteria_checks") or {}
    gates = t.get("gates") or {}
    need = t.get("required_gates") or []
    done = {
        "triage": bool(t.get("triage")) and bool(t.get("claim_check") or t.get("kind") != "bug"),
        "plan": bool(c) and bool((t.get("plan_review") or {}).get("verdict")),
        "test first": bool(t.get("repro_test")) or t.get("kind") != "bug" or bool(test_waived(t)),
        "build": bool(need) and all(gate_ok(gates.get(g)) for g in need),
        "verify": bool(checks) and len(checks) >= len(criteria_items(c)) and (t.get("blast_radius") or {}).get("file") is not None,
        "review": bool((t.get("review") or {}).get("verdict")),
        "pr": bool(t.get("pr_url")) or t.get("status") == "done",
    }
    out, now_set = [], False
    for n in STEPS:
        if done[n]:
            out.append((n, "done"))
        elif not now_set and t.get("status") == "active":
            out.append((n, "now"))
            now_set = True
        else:
            out.append((n, "todo"))
    return out


def gate_ok(r) -> bool:
    """A gate passes with exit 0, or when it failed only on tests that also fail on the base branch (recorded by `shipwright task gates`)."""
    r = r or {}
    return r.get("exit") == 0 or bool((r.get("baseline") or {}).get("ok")) or bool(r.get("env"))   # env: the tool is missing, listed as not verified


def snapshot(root, t: dict) -> dict:
    """What a display needs about a task, in one small document (written next to the task folder on every save)."""
    import time
    ph, nxt = phase(t)
    checks = t.get("criteria_checks") or {}
    items = criteria_items((t.get("criteria") or {}).get("text", ""))
    gates = t.get("gates") or {}
    rv = lambda k: (t.get(k) or {}).get("verdict", "")  # noqa: E731
    return {
        "ticket": t.get("ticket"), "kind": t.get("kind"), "status": t.get("status"), "phase": ph, "next": nxt[:300],
        "worktree": str(root), "repo": t.get("playbook") or "", "sessions": list(t.get("sessions") or []), "pr": t.get("pr_url") or "", "pr_head": t.get("pr_head") or "", "route": (t.get("route") or {}).get("class", ""),
        "route_why": ", ".join((t.get("route") or {}).get("reasons") or [])[:120], "updated": int(time.time()),
        "steps": [{"name": n, "state": st} for n, st in step_states(t)],
        "criteria": [{"n": i, "text": it[:110], "result": (checks.get(str(i)) or {}).get("result", "pending")} for i, it in enumerate(items, 1)],
        "gates": [{"name": g, "status": "pass" if gate_ok(gates.get(g)) else ("fail" if g in gates else "pending")} for g in t.get("required_gates") or []],
        "reviews": {"claims": (t.get("claim_check") or {}).get("verdict", ""), "plan": rv("plan_review"), "code": rv("review"), "ux": rv("ux_review"),
                    "blast radius": ("level %s" % t["blast_radius"].get("level")) if (t.get("blast_radius") or {}).get("file") else ""},
        "pr": t.get("pr_url") or "", "defaults": len(t.get("defaults") or []),
        "human_stops": len(t.get("need_human") or []), "needs_open": len(open_needs(t)),
        "needs": ["[%s] %s" % (n.get("class", "?"), str(n.get("question", ""))[:100]) for n in open_needs(t)][:5],
        "unverified": sum(1 for v in checks.values() if (v or {}).get("result") == "unverified") + sum(1 for v in (t.get("evals") or {}).values() if v.get("result") == "unverified"),
    }


def repo_slug(root, t: dict) -> str:
    """The name a worktree's copy goes under in the ticket's folder: its repo (the playbook), else the worktree folder's name."""
    import re
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(t.get("playbook") or Path(str(root)).name or "repo")).strip("_")[:60] or "repo"


def _ticket_dir(t: dict) -> Path:
    import os
    return Path(os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright")) / "tasks" / str(t.get("ticket"))


def write_snapshot(root, t: dict) -> None:
    """Best effort: a display must never break the task. A ticket may have a task in several repos' worktrees (one per repo): each writes its own
    copy under worktrees/<repo>.json, and state.json is the one just written plus every repo's line, so a task init in a second repo no longer
    replaces the first one's record (2026-11-30)."""
    try:
        d = _ticket_dir(t)
        (d / "worktrees").mkdir(parents=True, exist_ok=True)
        snap = snapshot(root, t)
        _atomic_write(d / "worktrees" / ("%s.json" % repo_slug(root, t)), json.dumps(snap, indent=1))
        snap["repos"] = repo_lines(d)
        if len(snap["repos"]) > 1 and any(r.get("status") == "active" for r in snap["repos"]):
            snap["status"] = "active"            # the ticket is active while any of its repos is
        _atomic_write(d / "state.json", json.dumps(snap, indent=1))
    except Exception:  # noqa: BLE001
        pass


def repo_lines(d: Path) -> list:
    """One line per repo worktree of a ticket: repo, worktree, status, phase, next step, PR, sessions, updated."""
    out = []
    for f in sorted((Path(d) / "worktrees").glob("*.json")):
        try:
            s = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        out.append({"repo": s.get("repo") or f.stem, "worktree": s.get("worktree", ""), "status": s.get("status"), "phase": s.get("phase"),
                    "next": (s.get("next") or "")[:200], "pr": s.get("pr") or "", "sessions": s.get("sessions") or [], "updated": s.get("updated", 0)})
    return out


def write_handoff_copy(root, t: dict, text: str) -> Path:
    """The final handoff kept in the ticket's folder: one section per repo worktree when the ticket has several, so a second repo's handoff no
    longer overwrites the first one's. Returns the combined file."""
    d = _ticket_dir(t)
    (d / "worktrees").mkdir(parents=True, exist_ok=True)
    (d / "worktrees" / ("%s.handoff.md" % repo_slug(root, t))).write_text(text)
    parts = sorted((d / "worktrees").glob("*.handoff.md"))
    if len(parts) == 1:
        body = parts[0].read_text()
    else:
        body = "\n".join("## %s\n\n%s" % (f.name[:-len(".handoff.md")], f.read_text().strip() + "\n") for f in parts)
    (d / "handoff.md").write_text(body)
    return d / "handoff.md"


# Decisions the person keeps: hard to undo, or something the code cannot make safe. Everything else is resolved by looking, then by a recorded default.
from common import ASK_CLASSES, ask_class  # noqa: E402,F401  (one list for the checklist and the task)
DECISION_CLASSES = ASK_CLASSES + ("other",)
NEED_CLASSES = ASK_CLASSES + ("stuck", "access-unrecoverable")
# Words that mark a question as belonging to an ask-class. A default for such a question cannot skip the evidence rule by leaving the class out.
ASK_HINTS = {
    "auth": r"\b(auth\w*|permissions?|tokens?|login|oauth|rbac|credentials?|sso)\b",
    "schema": r"\b(schema|migrations?|columns?|stored procs?|sql)\b",
    "prompts": r"\b(prompts?|guardrails?|system message|persona)\b",
    "privacy": r"\b(pii|personal data|privacy|consent|gdpr|retention|learner data)\b",
    "prod": r"\bproduction\b",
    "deploy": r"\bdeploy\w*\b",
    "merge": r"\bmerge\b",
}


def ask_class_hint(text: str) -> str:
    """The ask-class a question's wording points at, or ''."""
    import re
    low = (text or "").lower()
    return next((c for c, rx in ASK_HINTS.items() if re.search(rx, low)), "")


def open_needs(t: dict) -> list:
    """Questions the person must answer that are still open (recorded with `shipwright task need-human`)."""
    return [n for n in (t.get("need_human") or []) if n.get("status") == "open"]


def new_task(key: str, kind: str, scope: list, gates: dict, ui: bool = False, verify: str = "") -> dict:
    return {
        "ticket": key, "kind": kind, "status": "active", "scope": scope,
        "criteria": {"text": "", "approved_by": ""}, "required_gates": sorted(gates), "gate_cmds": gates,
        "gates": {}, "review": {}, "repro_test": "", "verify": verify or ("ui" if ui else ""), "access": {}, "criteria_checks": {}, "ux_review": {}, "blast_radius": {}, "surfaces": "", "plan_review": {}, "figma": "", "design_check": {}, "tier": "standard", "triage": "", "research": "", "fix_rounds": {}, "repro_exit": None, "route": {},
    }


def refresh_repo_review(t: dict, root) -> list:
    """Find the repo's own review skills now, in this task's worktree, so a skill committed (or removed) after the task started is picked up. The list kept in the task
    is only the latest answer; call this where a decision depends on it."""
    if not t.get("playbook"):
        return t.get("repo_review_skills") or []
    try:
        pb = json.loads((Path(__file__).resolve().parent.parent / "playbooks" / (t["playbook"] + ".json")).read_text())
    except (OSError, ValueError):
        pb = {"repo": t["playbook"]}
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import capabilities
    t["repo_review_skills"] = capabilities.repo_review_skills(pb, root)
    return t["repo_review_skills"]


def repo_review_missing(t: dict) -> bool:
    """The repo has its own review skill for a branch before a PR, and a review was recorded without running or waiving it."""
    return bool(t.get("repo_review_skills")) and t.get("tier") != "small" and not ((t.get("review") or {}).get("repo_review") or {}).get("skill")


def repo_review_evidence_missing(t: dict) -> list:
    """What the review record still lacks (2026-12-18: the run's own review passed, then people found an address never checked against its receiver, a `Lazy` caching a
    startup exception, assertions that cannot fail, and a comment about another system's behaviour nobody had opened): the repo's review skill's FINDINGS (what it found,
    or that it found nothing), and a check of every claim a comment or the PR body makes about another system. A waived repo review (`none` with a reason) needs no findings."""
    out = []
    if t.get("tier") == "small" or (t.get("review") or {}).get("verdict") not in ("pass", "findings_addressed"):
        return out
    rr = (t.get("review") or {}).get("repo_review") or {}
    if t.get("repo_review_skills") and rr.get("skill") and rr["skill"] != "none" and not (rr.get("findings") or "").strip():
        out.append("the repo's review %s ran but its findings are not recorded (shipwright task review --verdict ... --repo-review %s --repo-review-findings TEXT: what it found and what was done, or that it found nothing)"
                   % (rr["skill"], rr["skill"]))
    sc = t.get("system_claims") or {}
    if t.get("repo_review_skills") and not (sc.get("checked") or sc.get("none_why")):
        out.append("no check of what comments and the PR text say about another system (shipwright task system-claims --checked 'CLAIM | THAT SYSTEM'S FILE:LINE | RESULT', repeated, "
                   "or --none --why TEXT when nothing describes another system's behaviour)")
    return out


def repo_review_stale(t: dict, head: str) -> str:
    """The commit the repo's review ran on when it is not the branch's final commit, else "". A review of older code says nothing about what was added after it."""
    rr = (t.get("review") or {}).get("repo_review") or {}
    if not t.get("repo_review_skills") or not rr.get("skill") or rr["skill"] == "none" or not head:
        return ""
    return rr.get("commit") if rr.get("commit") and rr["commit"] != head else ""


def repo_review_stale_reason(t: dict, head: str) -> str:
    old = repo_review_stale(t, head)
    if not old:
        return ""
    return ("the repo's review %s ran on an older commit (%s), the branch is at %s: run it again on the final commit and record it (shipwright task review --verdict ... --repo-review %s --repo-review-findings TEXT)"
            % ((t.get("review") or {}).get("repo_review", {}).get("skill"), old[:10], head[:10], (t.get("review") or {}).get("repo_review", {}).get("skill")))


def bug_checklist(t: dict):
    """The bug checklist of this task's ticket, or None. When it exists it holds the order: the task keeps only what the checklist does not cover
    (the gates, the local stack and the acceptance of each criterion, blast radius), and its overlapping steps are proven by checklist items instead."""
    if t.get("kind") != "bug":
        return None
    try:
        import checklist
        if not checklist.exists(str(t.get("ticket") or "")):
            return None
        s = checklist.load(str(t["ticket"]))
    except Exception:  # noqa: BLE001
        return None
    return s if s.get("kind") == "bug" else None


def test_waived(t: dict) -> str:
    """The person's words when they waived the bug's failing test (checklist item 10: no runnable test in this environment); "" otherwise."""
    cl = bug_checklist(t)
    it = next((x for x in (cl or {}).get("items", []) if x["id"] == 10 and x.get("waived")), None)
    return (it or {}).get("decision", "")


def _closed(s, n: int) -> bool:
    return bool(s) and any(it["id"] == n and it["status"] in ("done", "skipped") for it in s.get("items", []))


def unmet(t: dict) -> list:
    """Reasons an active task may not be finished yet. Empty means done-able."""
    if t.get("status") != "active":
        return []
    out = []
    cl = bug_checklist(t)
    if cl is not None:
        pass                      # triage and its claim recheck are checklist items 1 to 8
    elif t.get("kind") == "bug" and not t.get("triage"):
        out.append("a bug needs a triage proposal (shipwright task triage PROPOSAL.md)")
    elif t.get("kind") == "bug" and ((t.get("route") or {}).get("steps") or {}).get("triage") != "light":
        cc = t.get("claim_check") or {}
        if not cc:
            out.append("the claims of the triage were not rechecked (run shipwright:claim-verify, then shipwright task claim-check --verdict stands|changed|not_established --file REPORT.md)")
        elif cc.get("verdict") == "not_established":
            out.append("the claim recheck did not establish the cause: back to triage")
    c = t.get("criteria") or {}
    if not (c.get("text") and c.get("approved_by")):
        out.append("the criteria have not been recorded (shipwright task approve --criteria ...)")
    elif routed_small(t) and not safe_scope(t.get("scope") or []):
        out.append("the light route holds only for a test or docs only scope: escalate (shipwright task route --escalate standard --reason TEXT)")
    if t.get("kind") == "bug" and not t.get("repro_test") and not _closed(cl, 10):
        out.append("a bug needs a failing test recorded first (shipwright task repro-test PATH)")
    for g in t.get("required_gates", []):
        r = (t.get("gates") or {}).get(g)
        if r is None:
            out.append("gate '%s' has not run (shipwright task gates)" % g)
        elif not gate_ok(r):
            out.append("gate '%s' failed (exit %s)" % (g, r.get("exit")))
    if cl is None and verify_mode(t) and t.get("tier") != "small" and (t.get("plan_review") or {}).get("verdict") not in ("pass", "findings_addressed"):
        out.append("the plan has not been reviewed by a fresh-context plan-reviewer (shipwright task plan-review)")
    if cl is None and verify_mode(t) and not t.get("surfaces"):
        out.append("no surface map recorded (shipwright:surface-map skill, then shipwright task surfaces)")
    if verify_mode(t):
        out += ui_unmet(t)
        if not (t.get("blast_radius") or {}).get("file"):
            out.append("no blast-radius analysis recorded (shipwright:blast-radius skill, then shipwright task blast-radius)")
    if cl is not None:
        pass                      # the review on both axes (the independent reviewer and the repo's own review) is checklist item 13
    elif (t.get("review") or {}).get("verdict") not in ("pass", "findings_addressed"):
        out.append("no independent review recorded (shipwright task review)")
    elif repo_review_missing(t):
        out.append("the repo's own review skill was not run or waived (%s, print-only; then shipwright task review --verdict ... --repo-review NAME, or --repo-review none --repo-review-why TEXT)"
                   % ", ".join(t["repo_review_skills"]))
    else:
        out += repo_review_evidence_missing(t)
    try:   # a ticket worked through `shipwright step` is finished only when its checklist is
        import checklist
        out += checklist.unmet(str(t.get("ticket") or ""))
    except ImportError:
        pass
    return out


def in_scope(rel: str, scope: list) -> bool:
    if not scope or rel.startswith(".shipwright/"):
        return True
    return any(fnmatch.fnmatch(rel, g) or rel.startswith(g.rstrip("*").rstrip("/") + "/") for g in scope)


TEST_PATH = ("test", "tests", "spec", "__tests__", ".spec.", ".test.", "_test.", "Tests/", ".Tests/")


def is_test_path(rel: str) -> bool:
    low = rel.lower()
    return any(m.lower() in low for m in TEST_PATH)


DOC_EXT = (".md", ".rst", ".txt")


def is_doc_path(rel: str) -> bool:
    low = rel.lower().replace("\\", "/")
    return low.endswith(DOC_EXT) or low.startswith("docs/") or "/docs/" in low


def safe_scope(scope: list) -> bool:
    """True when every scope entry is a test or docs path (a bare '*' or an empty scope is not)."""
    return bool(scope) and all(is_test_path(g) or is_doc_path(g) for g in scope)


def routed_small(t: dict) -> bool:
    """The router chose the lighter route: it holds only while the approved scope stays test or docs only."""
    return t.get("tier") == "small" and t.get("tier_set_by") == "router"


def phase_block(rel: str, t: dict):
    """The order of work, enforced: nothing is edited before the criteria are approved, and a bug's first edit is its failing test."""
    if rel.startswith(".shipwright/"):
        return None
    cl = bug_checklist(t)
    if cl is not None and not _closed(cl, 8):
        return "a bug is triaged before anything is edited: checklist items 1 to 8 (shipwright step %s)" % t.get("ticket")
    if cl is None and t.get("kind") == "bug" and not t.get("triage"):
        return "triage phase: a bug is triaged before anything is edited (shipwright task triage PROPOSAL.md)"
    if cl is None and verify_mode(t) and not t.get("surfaces") and not (t.get("kind") == "bug" and not t.get("triage")):
        return "surface-map phase: map what the ticket changes (surfaces, work items, open questions) before the plan (shipwright task surfaces)"
    c = t.get("criteria") or {}
    if not (c.get("text") and c.get("approved_by")):
        return "plan phase: the criteria are not approved yet, so no files may be edited (shipwright task approve)"
    if t.get("kind") == "bug" and not t.get("repro_test") and not _closed(cl, 10) and not is_test_path(rel):
        return "bug: write and record the failing test first (shipwright task repro-test); only test files may be edited until then"
    return None


def phase(t: dict) -> tuple:
    """(phase, what to trigger next). The one place that says which skill, agent or command belongs to each level."""
    if t.get("status") == "done":
        if not t.get("pr_url"):
            return "handoff", "Done: the work is recorded and no PR is open yet. Open the draft with `shipwright task pr --title \"KEY: ...\" --body-file FILE`, then give the link, led as in the Final message rule of `shipwright:ship`."
        return "handoff", "Done: the draft PR is open and the repo's review is fixed and pushed (shipwright:pr-review). Give the PR link, led as in the Final message rule of `shipwright:ship`."
    if t.get("status") != "active":
        return "closed", ""
    c = t.get("criteria") or {}
    cl = bug_checklist(t)
    if cl is not None:
        return _bug_phase(t, cl, c)
    if t.get("kind") == "bug" and not t.get("triage"):
        if ((t.get("route") or {}).get("steps") or {}).get("triage") == "light":
            return "triage", "Light triage (route %s): no claim-verify. Run the failing test as the ticket describes it and write a short triage.json (verdict, summary, the reproduction with its evidence, confidence medium or low), `shipwright triage check`, then `shipwright task triage REPORT.json`. If it does not reproduce, escalate: `shipwright task route --escalate standard --reason TEXT`." % t["route"].get("class")
        return "triage", "Use the shipwright:triage skill (read main of the local repos, find the cause, recheck every claim, decide fix or reproduce first), then `shipwright task triage PROPOSAL.md`."
    if verify_mode(t) and not t.get("surfaces"):
        return "surface-map", "Use the shipwright:surface-map skill: which FE, API, DB and test surfaces the ticket changes, existing versus new, work items with dependencies, and open questions answered from code or handed to the human in one batch; `shipwright surface check FILE`, then `shipwright task surfaces --file FILE`."
    if verify_mode(t) and t.get("tier") != "small" and (t.get("plan_review") or {}).get("verdict") not in ("pass", "findings_addressed") and not (c.get("text") and c.get("approved_by")):
        return "plan", "Use the shipwright:plan skill and write the plan to a file; spawn the shipwright:plan-reviewer agent (fresh context, sees only the plan and the code it cites); fix its blocking findings; `shipwright task plan-review --file PLAN.md --verdict pass|findings_addressed --review REVIEW.md` (REVIEW.md is the reviewer's report saved word for word, ending in its VERDICT line). Only then present the plan to the human."
    if not (c.get("text") and c.get("approved_by")):
        return "plan", "Use the shipwright:plan skill; write the plan and the numbered criteria and record them, then go on (no stop, no approval): `shipwright task approve --criteria TEXT --scope GLOB`."
    if t.get("kind") == "bug" and not t.get("repro_test"):
        return "test-first", "Use the shipwright:implement skill step 2: write the failing test, watch it fail, `shipwright task repro-test PATH`."
    gates = t.get("gates") or {}
    if any(not gate_ok(gates.get(g)) for g in t.get("required_gates", [])):
        return "implement", "Use the shipwright:implement skill and the repo's own experts; then `shipwright task gates` until every gate passes."
    if verify_mode(t) == "api" and any("API request" in x for x in ui_unmet(t)):
        return "verify-api", "Spawn the shipwright:api-verifier agent: each approved criterion checked with a real request against the running service (local or staging, never production), then `shipwright task criteria-check --ac N --result pass|fail|unverified --evidence FILE --env URL` per criterion. A fail goes back to the implementer as a fix brief."
    if verify_mode(t) in ("ui", "full-stack") and any("browser" in x for x in ui_unmet(t)):
        return "verify-ui", "Spawn the shipwright:acceptance-verifier agent: each approved criterion checked in a browser (local dev server or PR preview, read-only, a session the human signed in to), then `shipwright task criteria-check --ac N --result pass|fail|unverified --evidence FILE --env URL` per criterion. A fail goes back to the implementer as a fix brief."
    if verify_mode(t) in ("ui", "full-stack") and any("Figma design" in x for x in ui_unmet(t)):
        return "design-check", "Use the shipwright:figma-verify skill (design-verifier agent): Figma values from the Figma MCP against the values the browser computed, within the stated tolerance; `shipwright design-compare`, then `shipwright task design-check --file REPORT.json`. A mismatch goes back to the implementer as a fix brief."
    if verify_mode(t) in ("ui", "full-stack") and any("UX review" in x for x in ui_unmet(t)):
        return "ux-review", "Spawn the shipwright:ux-critic agent on the running UI; fix blocking findings; `shipwright task ux-review --verdict pass|findings_addressed --file NOTES`."
    if verify_mode(t) and not (t.get("blast_radius") or {}).get("file"):
        return "blast-radius", "Use the shipwright:blast-radius skill (what else could this break; the one safety fact proven by running code; a regression run) and the shipwright:drift-check skill (does the code match the approved plan?), then `shipwright task blast-radius --file .shipwright/blast-radius.md --level N [--unproven]`."
    if (t.get("review") or {}).get("verdict") not in ("pass", "findings_addressed") or repo_review_missing(t):
        light = ((t.get("route") or {}).get("steps") or {}).get("review") == "light"
        return "review", "Spawn the shipwright:independent-reviewer agent%s with the criteria and the diff, and run the repo's own review skill (see repo_review_skills in `shipwright task show`; print-only); fix findings; `shipwright task review --verdict pass|findings_addressed --repo-review NAME`." % (" with model: sonnet (route: light review; no interrogator)" if light else "")
    return "finish", "Run `shipwright task done`."


def _bug_phase(t: dict, cl: dict, c: dict) -> tuple:
    """The phase of a bug worked through its checklist: one order. The checklist's current item, except that the criteria are recorded before the
    failing test, and the acceptance of each criterion (local stack, browser or API) and blast radius come after the gates, before the review."""
    key = t.get("ticket")
    cur = next((it for it in cl.get("items", []) if it["status"] not in ("done", "skipped")), None)
    step = lambda it: ("checklist", "Checklist item %d (%s): `shipwright step %s` shows what closes it." % (it["id"], it["title"], key))  # noqa: E731
    if cur is not None and cur["id"] < 10:
        return step(cur)
    if not (c.get("text") and c.get("approved_by")):
        return "criteria", ("Record the criteria from checklist item 2 (what correct looks like), numbered, then go on: `shipwright task approve --criteria \"AC1: ...\" --scope GLOB` "
                            "(no plan document and no plan review for a bug: items 5 to 8 are its plan).")
    if cur is not None and cur["id"] < 13:
        return step(cur)
    verify = [x for x in ui_unmet(t) if "UX review" not in x]
    if verify_mode(t) == "api" and verify:
        return "verify-api", "Spawn the shipwright:api-verifier agent: each criterion checked with a real request against the running service (local stack first, never production), then `shipwright task criteria-check --ac N --result pass|fail|unverified --evidence FILE --env URL`."
    if verify_mode(t) in ("ui", "full-stack") and verify:
        return "verify-ui", ("Spawn the shipwright:acceptance-verifier agent: each criterion checked in a browser on the local stack first (`shipwright stack use`), then the served branch; "
                             "`shipwright task criteria-check --ac N --result pass|fail|unverified --evidence FILE --env URL`. A fail goes back to the implementer as a fix brief.")
    if verify_mode(t) and not (t.get("blast_radius") or {}).get("file"):
        return "blast-radius", "Use the shipwright:blast-radius skill (what else could this break, proven by running code), then `shipwright task blast-radius --file .shipwright/blast-radius.md --level N [--unproven]`."
    if cur is not None:
        return step(cur)
    return "finish", "Run `shipwright task done`."


MAX_FIX_ROUNDS = 2


def next_fix_round(t: dict, issue: str):
    """Bound the verify-and-fix loop. Returns the round number, or None when the issue has used all its rounds."""
    rounds = t.setdefault("fix_rounds", {})
    n = rounds.get(issue, 0)
    if n >= MAX_FIX_ROUNDS:
        return None
    rounds[issue] = n + 1
    return n + 1


def handoff_tail(root, lines: int = 12) -> str:
    f = Path(root) / ".shipwright" / "handoff.md"
    try:
        return "\n".join(f.read_text().splitlines()[-lines:])
    except OSError:
        return ""


AC_LINE = re.compile(r"^\s*(?:[-*]|\d+[.)]|AC\s*\d+[:.)]?)\s+(.*\S)")


def criteria_items(text: str) -> list:
    """The approved criteria as numbered checkable items. Bullet, numbered or 'AC1:' lines each count; free text is one item."""
    items = [m.group(1) for m in (AC_LINE.match(l) for l in (text or "").splitlines()) if m]
    if len(items) <= 1 and re.search(r"\bAC\s*\d+\s*[:.)]", text or ""):
        # criteria written inline on one line ("AC1: a. AC2: b."): split at each AC marker
        parts = re.split(r"\s*\bAC\s*\d+\s*[:.)]\s*", text or "")
        inline = [x.strip().rstrip(";") for x in parts if x.strip()]
        if len(inline) > 1:
            return inline
    return items or ([text.strip()] if (text or "").strip() else [])


def verify_mode(t: dict) -> str:
    """How this task's acceptance criteria are verified end to end: ui (browser), api (real requests), full-stack, or '' (not required)."""
    v = t.get("verify") or ""
    return "" if v in ("none", "skipped") else v


UNVERIFIED_REASONS = ("ENV:", "needs-keys:", "needs-deploy:", "external-service:", "needs-person-sign-in:")
UNVERIFIED_HELP = ("an allowed reason, one of: \"needs-keys: ...\" (the check needs keys this machine does not have, e.g. voice without LiveKit keys), "
                   "\"needs-deploy: ...\" (it only exists on a deployed environment), \"external-service: ...\" (a third-party service the stack "
                   "cannot reach), \"needs-person-sign-in: ...\" (a sign-in only a person can do), \"ENV: ...\" (the CLI found the origin blocked, or hardware)")


def unverified_ok(reason: str) -> bool:
    """An unverified criterion counts only for a reason the stack truly cannot get past, with what was tried; a free-text excuse does not (run 8 of
    PD-135675, 2026-11-21, finished seven items with every model criterion unverified while the person's dev keys and a running stack were there)."""
    r = (reason or "").strip()
    return (r.startswith(UNVERIFIED_REASONS) and len(r) > 20) or "[the CLI's browser ready:" in r


def ui_unmet(t: dict) -> list:
    mode = verify_mode(t)
    out = []
    how = "in the browser" if mode in ("ui", "full-stack") else "with a real API request"
    items = criteria_items((t.get("criteria") or {}).get("text", ""))
    checks = t.get("criteria_checks") or {}
    if mode and t.get("local_env") and not (t.get("access") or {}).get("env") and not (t.get("local_attempt") or {}).get("reason"):
        out.append("no local-stack attempt on record: `shipwright stack use` (it records the stack as the task's access) or `shipwright task access --by NAME --env URL`; "
                   "if the stack cannot start, `shipwright task local-attempt --reason \"what you tried and what stopped it\"`. This is a record, not a question; go on after it")
    for n, item in enumerate(items, 1):
        c = checks.get(str(n))
        if not c:
            out.append("criterion %d has not been verified %s: %s (shipwright task criteria-check --ac %d ...; when no browser can sign in on the "
                       "stack, record it --result unverified with \"needs-person-sign-in: what you tried\": that is not a stop)" % (n, how, item[:70], n))
        elif c.get("result") == "unverified" and unverified_ok(c.get("evidence") or ""):
            continue                  # a check the local stack truly cannot do, with an allowed reason: listed as not verified in the PR, not a block
        elif c.get("result") == "unverified":
            out.append("criterion %d is unverified without an allowed reason: check it on the local stack, or record %s" % (n, UNVERIFIED_HELP))
        elif c.get("result") != "pass":
            out.append("criterion %d is %s %s: %s" % (n, c.get("result"), how, item[:70]))
        elif mode in ("api", "full-stack") and re.match(r"unit", (c.get("env") or "").lower()) and (c.get("evidence") or "").strip():
            continue                  # a criterion proved by a unit test that runs the real code, when no live request is possible: allowed, and the PR says "unit tests only"
        elif mode in ("api", "full-stack") and not re.match(r"(https?://)?(localhost|127\.0\.0\.1|local)\b", (c.get("env") or "").lower()):
            out.append("criterion %d passed on %r, not on the local stack: a local label alone is not evidence, record the check with the request made against the local stack (or, for logic a unit test runs for real, `--env unit-test` with the test output as evidence)" % (n, (c.get("env") or "")[:40]))
    # no browser ran: no criterion passed against the local stack. Unit-test passes do not count as a browser, so a UI item whose criteria passed by
    # specs and whose browser check is unverified for an allowed reason needs no UX review in a browser nobody can open (W10 of the epic of
    # 2026-11-24 stopped as "access-unrecoverable" after the person said to leave browser testing: its specs passed, so the old test, "every
    # criterion unverified", failed and the UX review was still asked for)
    no_browser = mode in ("ui", "full-stack") and bool(checks) and not any(
        (c or {}).get("result") == "pass" and re.match(r"(https?://)?(localhost|127\.0\.0\.1|\[::1\])\b", (c.get("env") or "").lower())
        for c in checks.values())
    if mode in ("ui", "full-stack") and not no_browser and t.get("figma") and not (t.get("design_check") or {}).get("file"):
        out.append("the ticket has a Figma design, and the match has not been verified (figma-verify, then shipwright task design-check)")
    if mode in ("ui", "full-stack") and not no_browser and bug_checklist(t) is None and (t.get("ux_review") or {}).get("verdict") not in ("pass", "findings_addressed"):
        out.append("no UX review recorded (ux-critic agent, then shipwright task ux-review)")
    return out
