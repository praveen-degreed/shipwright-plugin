"""Task state shared by the CLI and the hooks. Stdlib only.

The state lives in `<worktree>/.shipwright/task.json`. Hooks read it; only `shipwright task` writes it, and gate results
are recorded from real exit codes, never from what a model claims."""

from __future__ import annotations

import fnmatch
import re
import json
import sys
from pathlib import Path

FILE = Path(".shipwright") / "task.json"


def find_task(start) -> tuple:
    """Walk up from `start`; return (root, data) or (None, None)."""
    p = Path(start or ".").resolve()
    for d in [p, *p.parents]:
        f = d / FILE
        if f.is_file():
            try:
                return d, json.loads(f.read_text())
            except (OSError, ValueError):
                return None, None
    return None, None


def save(root: Path, data: dict) -> None:
    f = Path(root) / FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=2))


def new_task(key: str, kind: str, scope: list, gates: dict, ui: bool = False, research_needed: bool = False, verify: str = "") -> dict:
    return {
        "ticket": key, "kind": kind, "status": "active", "scope": scope,
        "criteria": {"text": "", "approved_by": ""}, "required_gates": sorted(gates), "gate_cmds": gates,
        "gates": {}, "review": {}, "repro_test": "", "verify": verify or ("ui" if ui else ""), "access": {}, "criteria_checks": {}, "ux_review": {}, "blast_radius": {}, "surfaces": "", "plan_review": {}, "figma": "", "design_check": {}, "tier": "standard", "triage": "", "research": "", "fix_rounds": {}, "repro_exit": None, "research_needed": research_needed, "route": {},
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


def unmet(t: dict) -> list:
    """Reasons an active task may not be finished yet. Empty means done-able."""
    if t.get("status") != "active":
        return []
    out = []
    if t.get("kind") == "bug" and not t.get("triage"):
        out.append("a bug needs a triage proposal (shipwright task triage PROPOSAL.md)")
    if t.get("research_needed") and not t.get("research"):
        out.append("a feature needs a research report, or the human's recorded decision to skip (shipwright task research REPORT.json)")
    c = t.get("criteria") or {}
    if not (c.get("text") and c.get("approved_by")):
        out.append("the criteria have not been approved by a named person (shipwright task approve)")
    elif routed_small(t) and not safe_scope(t.get("scope") or []):
        out.append("the light route holds only for a test or docs only scope: escalate (shipwright task route --escalate standard --reason TEXT)")
    if t.get("kind") == "bug" and not t.get("repro_test"):
        out.append("a bug needs a failing test recorded first (shipwright task repro-test PATH)")
    for g in t.get("required_gates", []):
        r = (t.get("gates") or {}).get(g)
        if r is None:
            out.append("gate '%s' has not run (shipwright task gates)" % g)
        elif r.get("exit") != 0:
            out.append("gate '%s' failed (exit %s)" % (g, r.get("exit")))
    if verify_mode(t) and t.get("tier") != "small" and (t.get("plan_review") or {}).get("verdict") not in ("pass", "findings_addressed"):
        out.append("the plan has not been reviewed by a fresh-context plan-reviewer (shipwright task plan-review)")
    if verify_mode(t) and not t.get("surfaces"):
        out.append("no surface map recorded (shipwright:surface-map skill, then shipwright task surfaces)")
    if verify_mode(t):
        out += ui_unmet(t)
        if not (t.get("blast_radius") or {}).get("file"):
            out.append("no blast-radius analysis recorded (shipwright:blast-radius skill, then shipwright task blast-radius)")
    if (t.get("review") or {}).get("verdict") not in ("pass", "findings_addressed"):
        out.append("no independent review recorded (shipwright task review)")
    elif repo_review_missing(t):
        out.append("the repo's own review skill was not run or waived (%s, print-only; then shipwright task review --verdict ... --repo-review NAME, or --repo-review none --repo-review-why TEXT)"
                   % ", ".join(t["repo_review_skills"]))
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
    if t.get("kind") == "bug" and not t.get("triage"):
        return "triage phase: a bug is triaged before anything is edited (shipwright task triage PROPOSAL.md)"
    if verify_mode(t) and not t.get("surfaces") and not (t.get("kind") == "bug" and not t.get("triage")) and not (t.get("research_needed") and not t.get("research")):
        return "surface-map phase: map what the ticket changes (surfaces, work items, open questions) before the plan (shipwright task surfaces)"
    if t.get("research_needed") and not t.get("research"):
        return "research phase: a feature looks at what exists and at better options before it is planned (shipwright task research REPORT.json)"
    c = t.get("criteria") or {}
    if not (c.get("text") and c.get("approved_by")):
        return "plan phase: the criteria are not approved yet, so no files may be edited (shipwright task approve)"
    if verify_mode(t) and not (t.get("access") or {}).get("confirmed_by"):
        return "access phase: ask the human which environment and test user the verification will use before building (shipwright task access)"
    if t.get("kind") == "bug" and not t.get("repro_test") and not is_test_path(rel):
        return "bug: write and record the failing test first (shipwright task repro-test); only test files may be edited until then"
    return None


def phase(t: dict) -> tuple:
    """(phase, what to trigger next). The one place that says which skill, agent or command belongs to each level."""
    if t.get("status") == "done":
        return "handoff", "Summarise for the human. Open a draft PR only if they ask: `shipwright task pr --by NAME --title \"KEY: ...\"`."
    if t.get("status") != "active":
        return "closed", ""
    c = t.get("criteria") or {}
    if t.get("kind") == "bug" and not t.get("triage"):
        if ((t.get("route") or {}).get("steps") or {}).get("triage") == "light":
            return "triage", "Light triage (route %s): no rca or claim-verify. Run the failing test as the ticket describes it and write a short triage.json (verdict, summary, the reproduction with its evidence, confidence medium or low), `shipwright triage check`, then `shipwright task triage REPORT.json`. If it does not reproduce, escalate: `shipwright task route --escalate standard --reason TEXT`." % t["route"].get("class")
        return "triage", "Use the shipwright:triage skill (read main of the local repos, find the cause, recheck every claim, decide fix or reproduce first), then `shipwright task triage PROPOSAL.md`."
    if t.get("research_needed") and not t.get("research"):
        return "research", "Use the shipwright:research skill (researcher agent): what the code already offers, then open-source and paid options, validated; `shipwright research check`, then `shipwright task research REPORT.json`."
    if verify_mode(t) and not t.get("surfaces"):
        return "surface-map", "Use the shipwright:understand skill (repo knowledge pack) and the shipwright:surface-map skill: which FE, API, DB and test surfaces the ticket changes, existing versus new, work items with dependencies, and open questions answered from code or handed to the human in one batch; `shipwright surface check FILE`, then `shipwright task surfaces --file FILE`."
    if verify_mode(t) and t.get("tier") != "small" and (t.get("plan_review") or {}).get("verdict") not in ("pass", "findings_addressed") and not (c.get("text") and c.get("approved_by")):
        return "plan", "Use the shipwright:plan skill and write the plan to a file; spawn the shipwright:plan-reviewer agent (fresh context, sees only the plan and the code it cites); fix its blocking findings; `shipwright task plan-review --file PLAN.md --verdict pass|findings_addressed`. Only then present the plan to the human."
    if not (c.get("text") and c.get("approved_by")):
        return "plan", "Use the shipwright:plan skill; present the plan and criteria, stop for the human's approval, then `shipwright task approve --by NAME --criteria TEXT --scope GLOB`."
    if verify_mode(t) and not (t.get("access") or {}).get("confirmed_by"):
        return "access", "Run the shipwright:local-setup skill first (read-only machine checks, ask only for what is missing). Then ask the human, in one checkpoint (`shipwright checkpoint --kind access`), which environment (local, staging or a PR preview) and which test user the verification will use and whether the browser session is signed in. Never production. Record it with `shipwright task access --by NAME --env URL --profile NAME`."
    if t.get("kind") == "bug" and not t.get("repro_test"):
        return "test-first", "Use the shipwright:implement skill step 2: write the failing test, watch it fail, `shipwright task repro-test PATH`."
    gates = t.get("gates") or {}
    if any((gates.get(g) or {}).get("exit") != 0 for g in t.get("required_gates", [])):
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


def ui_unmet(t: dict) -> list:
    mode = verify_mode(t)
    out = []
    if not (t.get("access") or {}).get("confirmed_by"):
        out.append("verification access has not been arranged with the human (shipwright task access --by NAME --env URL ...)")
    env = ((t.get("access") or {}).get("env") or "").lower()
    if mode in ("api", "full-stack") and (t.get("access") or {}).get("confirmed_by") and not re.match(r"(https?://)?(localhost|127\.0\.0\.1|local)\b", env):
        out.append("a backend change is tested on the local stack before the PR; the verification environment is %r (shipwright:local-setup, then shipwright stack up, then record it with "
                   "shipwright task access --env local; only the person can waive this: shipwright task skip-verify --by NAME --reason TEXT)" % env[:40])
    how = "in the browser" if mode in ("ui", "full-stack") else "with a real API request"
    items = criteria_items((t.get("criteria") or {}).get("text", ""))
    checks = t.get("criteria_checks") or {}
    for n, item in enumerate(items, 1):
        c = checks.get(str(n))
        if not c:
            out.append("criterion %d has not been verified %s: %s (shipwright task criteria-check --ac %d ...)" % (n, how, item[:70], n))
        elif c.get("result") != "pass":
            out.append("criterion %d is %s %s: %s" % (n, c.get("result"), how, item[:70]))
        elif mode in ("api", "full-stack") and not re.match(r"(https?://)?(localhost|127\.0\.0\.1|local)\b", (c.get("env") or "").lower()):
            out.append("criterion %d passed on %r, not on the local stack: a local label alone is not evidence, record the check with the request made against the local stack" % (n, (c.get("env") or "")[:40]))
    if mode in ("ui", "full-stack") and t.get("figma") and not (t.get("design_check") or {}).get("file"):
        out.append("the ticket has a Figma design, and the match has not been verified (figma-verify, then shipwright task design-check)")
    if mode in ("ui", "full-stack") and (t.get("ux_review") or {}).get("verdict") not in ("pass", "findings_addressed"):
        out.append("no UX review recorded (ux-critic agent, then shipwright task ux-review)")
    return out
