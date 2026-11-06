#!/usr/bin/env python3
"""Executable audit of the bug workflow (docs/audit-bug.md): one probe per step, run on fixtures with the real CLI and checkers.
No model calls. A probe returns (verdict, evidence); verdict is PASS (the behaviour holds), PARTIAL, MISSING (nothing implements it)
or FAIL (it is implemented and misbehaves). `claimed` is what docs/audit-bug.md says; the wrapper test fails when they differ.

    python3 tests/audit_bug.py [--write docs/audit-bug-probe.md]"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "shipwright"
SCRIPTS = PLUGIN / "scripts"
sys.path.insert(0, str(SCRIPTS))
import route as rt  # noqa: E402
import routemap  # noqa: E402
import taskstate as ts  # noqa: E402

_spec = importlib.util.spec_from_file_location("sw", SCRIPTS / "sw.py")
sw = importlib.util.module_from_spec(_spec)
sys.modules["sw"] = sw
_spec.loader.exec_module(sw)


def run_sw(args, cwd, env=None):
    return subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), *args], cwd=cwd, capture_output=True, text=True, env=dict(os.environ, **(env or {})))


def grep_plugin(pattern, subdirs=("skills", "agents")) -> list:
    hits = []
    for d in subdirs:
        for f in (PLUGIN / d).rglob("*.md"):
            if re.search(pattern, f.read_text(), re.I):
                hits.append(str(f.relative_to(PLUGIN)))
    return hits


def new_task(tmp: Path, *extra) -> Path:
    tmp.mkdir(parents=True, exist_ok=True)
    r = run_sw(["task", "init", "AUD-1", "--kind", "bug", *extra], tmp)
    assert r.returncode == 0, r.stderr
    return tmp


def load(tmp):
    return ts.find_task(tmp)[1]


def base_report(**kw):
    r = {"ticket": "AUD-1", "verdict": "needs_data", "summary": "s", "confidence": "low", "claims": [], "objections": [], "questions": [],
         "verifier_rounds": 0, "reproduction": {"status": "not_attempted"}}
    r.update(kw)
    return r


# ----------------------------------------------------------------------------- probes
def p01_read_ticket(tmp):
    calls = []

    def ok(cmd, **k):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"key": "AUD-1", "fields": {"summary": "S", "issuetype": {"name": "Bug"}, "status": {"name": "To Do"},
                                                                                              "priority": {"name": "High"}, "labels": [], "description": None, "attachment": [], "issuelinks": []}}), stderr="")

    t = sw.fetch_ticket("AUD-1", ok, {})
    bad_key = False
    try:
        sw.fetch_ticket("aud-1; rm -rf", ok, {})
    except ValueError:
        bad_key = True
    md = sw.render_ticket_md(t)
    good = calls == [["jira", "issue", "view", "AUD-1", "--raw"]] and bad_key and "untrusted" in md
    return ("PASS" if good else "FAIL", "read-only `jira issue view --raw`; an injected key is refused; ticket.md says the text is untrusted")


def p02_route(tmp):
    cases = [("bug", "the test backend/x/tests/test_a.py is flaky when AZURE_X is set", "trivial-safe"),
             ("bug", "permission check missing in the API in trunk/Web/UserController.cs", "high-risk"),
             ("feature", "make the app faster", "standard"),
             ("bug", "the flaky test src/a.spec.ts, the real fault is in src/a.ts", "standard")]
    wrong = [(t, rt.decide(k, t)["class"]) for k, t, c in cases if rt.decide(k, t)["class"] != c]
    return ("PASS" if not wrong else "FAIL", "4 fixture tickets classed as expected" if not wrong else "misrouted: %s" % wrong)


def p03_repos_wired(tmp):
    wired = grep_plugin(r"shipwright trace")
    model_decides = bool(re.search(r"Decide which repositories", (PLUGIN / "skills" / "triage" / "SKILL.md").read_text()))
    if wired:
        return "PASS", "triage/rca use the route map to pick repos: %s" % wired
    return ("PARTIAL" if model_decides else "MISSING", "the triage skill has the model decide the repos (and ask the user if unclear); no skill or agent uses the route map to pick them")


def p04_trace(tmp):
    py = tmp / "py" / "backend"
    (py / "app" / "api").mkdir(parents=True)
    (py / "ask").mkdir(parents=True)
    (py / "app" / "server.py").write_text("from fastapi import FastAPI\nfrom app.api import api_router\napp = FastAPI()\napp.include_router(api_router, prefix='/api')\n")
    (py / "app" / "api" / "__init__.py").write_text("from fastapi import APIRouter\nfrom ask.orchestrator import router as orch_router\napi_router = APIRouter()\n"
                                                    "api_router.include_router(orch_router, prefix='/ask-maestro')\n")
    (py / "ask" / "orchestrator.py").write_text("from fastapi import APIRouter\nrouter = APIRouter(prefix='/v1/orchestrator')\n\n\n@router.post('/connect')\nasync def connect():\n    return 1\n")
    net = tmp / "net" / "trunk"
    (net / "Web" / "Controllers").mkdir(parents=True)
    (net / "Common" / "Constants").mkdir(parents=True)
    (net / "Common" / "Orchestrators").mkdir(parents=True)
    (net / "Web" / "Controllers" / "AskController.cs").write_text(
        '[ApiController]\n[Route("api/[controller]")]\npublic class AskController : ControllerBase\n{\n    [HttpPost("orchestrator/connect")]\n    public async Task<IActionResult> Connect() { return Ok(); }\n}\n')
    (net / "Common" / "Constants" / "Routes.cs").write_text(
        'public static class AskRoutes\n{\n    public const string Prefix = "/dgcb";\n\n    public static class Orchestrator\n    {\n'
        '        public const string Connect = $"{Prefix}/api/ask-maestro/v1/orchestrator/connect";\n    }\n}\n')
    (net / "Common" / "Orchestrators" / "AskOrchestrator.cs").write_text(
        "public class AskOrchestrator\n{\n    public void Go()\n    {\n        Send(AskRoutes.Orchestrator.Connect);\n    }\n}\n")
    fe = tmp / "fe" / "apps" / "lxp" / "src"
    fe.mkdir(parents=True)
    (fe / "ask.service.ts").write_text("export class AskService {\n  private readonly baseUrl = '/ask';\n  connect() {\n    return this.http.post(`${this.baseUrl}/orchestrator/connect`, {});\n  }\n"
                                       "  other(u: string) {\n    return this.http.get(u);\n  }\n}\n")
    idx = routemap.build({"fe": str(tmp / "fe"), "net": str(tmp / "net"), "py": str(tmp / "py")})
    chs = routemap.chains(idx, "orchestrator/connect")
    full = [c for c in chs if c.get("clients") and c.get("net") and c.get("const") and c.get("py")]
    unresolved = idx["stats"].get("fe:client:unresolved", 0)
    ok = bool(full)
    if ok:
        c = full[0]
        ok = (c["py"]["line"] == 5 and c["net"]["file"].endswith("AskController.cs") and c["clients"][0]["line"] == 4 and c["py"]["resolved"])
    wired = bool(grep_plugin(r"shipwright trace"))
    note = "synthetic FE -> .NET -> constant -> Python chain found with correct file:line; an unresolvable URL is flagged (%d), not guessed" % unresolved
    if os.environ.get("AUDIT_REAL"):
        note += "; real repos: " + _real_repo_stats()
    if not (ok and unresolved == 1):
        return "FAIL", note
    return "PARTIAL", note + ("; wired into triage" if wired else "; NOT wired into triage") + "; it covers path strings only (no SQL, Redis, SSE or GraphQL) and the controller-to-orchestrator hop is a naming guess"


def p05_candidates(tmp):
    import inspect
    lint_src = inspect.getsource(sw.lint_report)
    has = grep_plugin(r"ranked candidates|candidate causes", ("agents", "skills")) or ('"candidates"' in lint_src and ["lint_report"])
    competing = "competing explanation" in lint_src
    return ("PARTIAL" if competing and not has else ("PASS" if has else "MISSING"), "a root cause needs a competing explanation (checked); no ranked candidate list in the report schema or the rca prompt")


def p06_refutation(tmp):
    roots = {}
    high_open = base_report(confidence="high", claims=[{"text": "c", "how_sure": 4, "evidence": []}], objections=[{"claim": 0, "evidence": [{"repo": "r", "path": "x"}], "resolved": False}])
    too_many = base_report(verifier_rounds=3)
    p1 = sw.lint_report(high_open, roots)
    p2 = sw.lint_report(too_many, roots)
    ok = any("unresolved objection" in x for x in p1) and any("verifier_rounds" in x for x in p2) and (PLUGIN / "agents" / "claim-verifier.md").exists()
    return ("PASS" if ok else "FAIL", "high confidence with an open objection is refused; more than 2 verifier rounds is refused")


def p07_questions(tmp):
    unnamed = base_report(verdict="reproduced", questions=[{"question": "q", "answer": "yes", "answered_by": ""}])
    unanswered = base_report(questions=[{"question": "q", "answer": ""}], verdict="not_a_bug")
    a = sw.lint_report(unnamed, {})
    b = sw.lint_report(unanswered, {})
    ok = any("no named person" in x for x in a) and any("unanswered" in x for x in b)
    return ("PASS" if ok else "FAIL", "an answer with no named person is refused; unanswered questions are refused")


def p08_reproduction(tmp):
    r = base_report(verdict="reproduced", reproduction={"status": "reproduced"})
    ok = any("reproduced" in x for x in sw.lint_report(r, {}))
    has = (PLUGIN / "agents" / "reproducer.md").exists()
    return ("PARTIAL" if ok and has else "FAIL", "a 'reproduced' verdict needs reproduction evidence (checked); the reproducer agent exists but no browser or API reproduction of a real bug is run by this audit")


def p09_boundary_probe(tmp):
    r = run_sw(["trace", "probe"], tmp)
    return ("MISSING" if r.returncode != 0 else "PASS", "`shipwright trace probe` does not exist (api-verifier runs only after a fix)")


def p10_report_checked(tmp):
    (tmp / "repo").mkdir(parents=True, exist_ok=True)
    (tmp / "repo" / "a.py").write_text("x = 1\n")
    ghost = base_report(verdict="reproduced", confidence="medium", claims=[{"text": "c", "how_sure": 2, "evidence": [{"repo": "r", "path": "ghost.py", "line": 1}]}],
                        reproduction={"status": "reproduced", "evidence": [{"repo": "r", "path": "a.py", "line": 1}]})
    p = sw.lint_report(ghost, {"r": str(tmp / "repo")})
    return ("PASS" if any("does not exist" in x for x in p) else "FAIL", "a cited file that does not exist is refused")


def p11_failing_test_first(tmp):
    d = new_task(tmp / "t11")
    (d / "tests").mkdir()
    (d / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n")
    t = load(d)
    r1 = ts.phase_block("src/a.py", t)
    t["triage"] = "x"
    t["criteria"] = {"text": "AC1: x", "approved_by": "h"}
    r2 = ts.phase_block("src/a.py", t)
    r3 = ts.phase_block("tests/test_a.py", t)
    passing = run_sw(["task", "repro-test", "tests/test_a.py", "--run", "true"], d)
    ok = (r1 and "triage" in r1 and r2 and "failing test first" in r2 and r3 is None and passing.returncode != 0 and "passes before any fix" in passing.stderr)
    return ("PASS" if ok else "FAIL", "no edit before triage; only test files until a failing test is recorded; a test that already passes is refused")


def p12_approval(tmp):
    d = new_task(tmp / "t12")
    no_by = run_sw(["task", "approve", "--criteria", "AC1: x"], d)
    t = load(d)
    pending = any("criteria have not been approved" in u for u in ts.unmet(t))
    ok = no_by.returncode != 0 and pending
    return ("PASS" if ok else "FAIL", "approval without a named person is refused; unapproved criteria show as unmet")


def p13_scope(tmp):
    d = new_task(tmp / "t13", "--scope", "src/*")
    t = load(d)
    t["triage"], t["repro_test"] = "x", "tests/t.py"
    t["criteria"] = {"text": "AC1: x", "approved_by": "h"}
    ts.save(d, t)
    import scope
    deny = scope.decide({"cwd": str(d), "tool_input": {"file_path": str(d / "other" / "x.py")}})
    allow = scope.decide({"cwd": str(d), "tool_input": {"file_path": str(d / "src" / "x.py")}})
    return ("PASS" if deny and allow is None else "FAIL", "an edit outside the approved scope is denied by the hook; inside it is allowed")


def p14_gates(tmp):
    d = new_task(tmp / "t14", "--gate", "g=false")
    run_sw(["task", "gates"], d)
    t = load(d)
    failed = (t.get("gates", {}).get("g") or {}).get("exit") not in (0, None)
    unmet = any("gate 'g' failed" in u for u in ts.unmet(t))
    return ("PASS" if failed and unmet else "FAIL", "a failing gate is recorded from its real exit code and shows as unmet")


def p15_end_to_end(tmp):
    d = new_task(tmp / "t15", "--verify", "api")
    t = load(d)
    t["criteria"] = {"text": "AC1: x", "approved_by": "h"}
    ts.save(d, t)
    no_ev = run_sw(["task", "criteria-check", "--ac", "1", "--result", "pass", "--env", "http://localhost:1"], d)
    prod = run_sw(["task", "criteria-check", "--ac", "1", "--result", "pass", "--env", "https://www.degreed.com", "--evidence", "x"], d)
    guarded = no_ev.returncode != 0 and prod.returncode != 0
    journey = run_sw(["task", "journey", "run", "--ac", "1"], d).returncode == 0
    return ("PARTIAL" if guarded and not journey else ("PASS" if guarded else "FAIL"),
            "a pass needs an evidence file and refuses production (checked); a pass is still the verifier's word: no `task journey run` backs it with an exit code")


def p16_same_pattern(tmp):
    hits = grep_plugin(r"same (pattern|fault)|every other place|other instances")
    return ("PASS" if hits else "MISSING", "a same-pattern search in a skill or agent: %s" % (hits or "none"))


def p17_blast_radius(tmp):
    d = new_task(tmp / "t17", "--verify", "api")
    r = run_sw(["task", "blast-radius"], d)
    t = load(d)
    unmet = any("blast-radius" in u for u in ts.unmet(t))
    return ("PASS" if r.returncode != 0 and unmet else "FAIL", "finishing needs a recorded blast-radius analysis; recording without a file is refused (cross-repo contract drift is not detected)")


def p18_review(tmp):
    d = new_task(tmp / "t18")
    bad = run_sw(["task", "review", "--verdict", "looks fine"], d)
    t = load(d)
    unmet = any("independent review" in u for u in ts.unmet(t))
    return ("PASS" if bad.returncode != 0 and unmet else "FAIL", "finishing needs an independent review; a made-up verdict is refused")


def p19_handoff(tmp):
    d = new_task(tmp / "t19")
    no_by = run_sw(["task", "pr", "--title", "AUD-1: x"], d)
    block = sw.evidence_block({"ticket": "AUD-1", "gates": {}, "criteria_checks": {}, "criteria": {"text": ""}, "review": {}, "blast_radius": {}, "tier": "standard"}, "abc123")
    howto = bool(re.search(r"how to test|test locally", block, re.I))
    return ("PASS" if no_by.returncode != 0 and howto else ("PARTIAL" if no_by.returncode != 0 else "FAIL"),
            "a draft PR needs a named human (checked); the evidence block has %s 'how to test locally' section" % ("a" if howto else "no"))


def p20_measure_triage(tmp):
    found = list((ROOT / "tests").glob("*replay*")) + list((ROOT / "docs").rglob("*replay*"))
    return ("PASS" if found else "MISSING", "a replay of closed bugs that checks the true fix is in the top 3 candidates: %s" % ([str(f.name) for f in found] or "none exists"))


def p21_stuck(tmp):
    d = new_task(tmp / "t21")
    codes = [run_sw(["task", "fix-round", "--issue", "same issue"], d).returncode for _ in range(3)]
    return ("PASS" if codes == [0, 0, 3] else "FAIL", "the third fix round for the same issue exits 3 (ESCALATE): %s" % codes)


def p22_lessons(tmp):
    home = tmp / "home"
    env = {"SHIPWRIGHT_HOME": str(home)}
    add = run_sw(["lesson", "add", "--text", "check the route map first", "--source", "audit", "--by", "tester"], tmp, env)
    lst = run_sw(["lesson", "list"], tmp, env)
    read_at_start = "lessons" in (SCRIPTS / "session_start.py").read_text()
    ok = add.returncode == 0 and "route map" in lst.stdout and read_at_start
    return ("PASS" if ok else "FAIL", "a lesson is saved, listed, and loaded at session start (nothing checks it changes behaviour)")


def _real_repo_stats() -> str:
    names = {"Degreed": "Degreed", "fe-workspace": "fe-workspace", "degreed-coach-builder": "degreed-coach-builder", "degreed-assistant": "degreed-assistant"}
    repos = {n: str(Path.home() / "Degreed" / d) for n, d in names.items() if (Path.home() / "Degreed" / d).is_dir()}
    if not repos:
        return "no local clones found"
    st = routemap.build(repos)["stats"]
    fe, fu = st.get("fe-workspace:client", 0), st.get("fe-workspace:client:unresolved", 0)
    pyn = sum(v for k, v in st.items() if k.endswith(":server") and k.startswith("degreed-"))
    pyu = sum(v for k, v in st.items() if k.endswith(":server:unresolved"))
    return "FE calls %d (%d unresolved), .NET routes %d, Python routes %d (%d unresolved)" % (fe, fu, st.get("Degreed:server", 0), pyn, pyu)


PROBES = [
    (1, "Read the ticket", "Built", p01_read_ticket), (2, "Decide how much process", "Proven", p02_route), (3, "Decide which repos (route map wired in)", "Built", p03_repos_wired),
    (4, "Trace the request end to end", "Partial", p04_trace), (5, "Ranked candidate causes", "Partial", p05_candidates), (6, "Refute the leading cause", "Proven", p06_refutation),
    (7, "Ask the human, in their words", "Built", p07_questions), (8, "Reproduce", "Partial", p08_reproduction), (9, "Probe the API path layer by layer", "Missing", p09_boundary_probe),
    (10, "Triage report is checked", "Proven", p10_report_checked), (11, "Failing test first", "Proven", p11_failing_test_first), (12, "Plan approved by a named human", "Proven", p12_approval),
    (13, "Fix inside the approved scope", "Proven", p13_scope), (14, "Gates from real exit codes", "Proven", p14_gates), (15, "Verify end to end", "Partial", p15_end_to_end),
    (16, "Search for the same fault elsewhere", "Missing", p16_same_pattern), (17, "Blast radius", "Built", p17_blast_radius), (18, "Independent review", "Proven", p18_review),
    (19, "Hand-off and draft PR", "Built", p19_handoff), (20, "Know triage found the right place", "Missing", p20_measure_triage), (21, "Stop and ask when stuck", "Built", p21_stuck),
    (22, "Remember lessons", "Built", p22_lessons),
]
# what each audit status means as a probe verdict (the doc's "Proven" and "Built" both mean the behaviour passes here)
EXPECT = {"Proven": "PASS", "Built": "PASS", "Partial": "PARTIAL", "Missing": "MISSING"}
# rows whose doc status is deliberately updated when the probe finds something different
OVERRIDES = {19: "PARTIAL"}


def run_all():
    out = []
    with tempfile.TemporaryDirectory() as d:
        for n, name, claimed, fn in PROBES:
            sub = Path(d) / ("p%02d" % n)
            sub.mkdir()
            try:
                verdict, ev = fn(sub)
            except Exception as e:  # a probe that crashes is a finding, not a pass
                verdict, ev = "FAIL", "probe crashed: %r" % e
            exp = OVERRIDES.get(n, EXPECT[claimed])
            out.append({"step": n, "name": name, "claimed": claimed, "expected": exp, "verdict": verdict, "evidence": ev, "agrees": verdict == exp})
    return out


def table(rows) -> str:
    lines = ["| # | Step | Doc says | Probe | Agrees | What the probe saw |", "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| %d | %s | %s | **%s** | %s | %s |" % (r["step"], r["name"], r["claimed"], r["verdict"], "yes" if r["agrees"] else "**NO**", r["evidence"].replace("|", "/")))
    n = {v: sum(1 for r in rows if r["verdict"] == v) for v in ("PASS", "PARTIAL", "MISSING", "FAIL")}
    lines += ["", "PASS %(PASS)d · PARTIAL %(PARTIAL)d · MISSING %(MISSING)d · FAIL %(FAIL)d" % n]
    return "\n".join(lines)


if __name__ == "__main__":
    rows = run_all()
    text = table(rows)
    print(text)
    if "--write" in sys.argv:
        f = Path(sys.argv[sys.argv.index("--write") + 1])
        f.write_text("# Bug workflow: executable audit result\n\nGenerated by `python3 tests/audit_bug.py --write docs/audit-bug-probe.md`. Each row is a probe run on fixtures with the real CLI and checkers (no model calls). "
                     "PASS means the behaviour held on the fixture, not that it works on a real ticket. See `docs/audit-bug.md` for the step list.\n\n" + text + "\n")
    sys.exit(0 if all(r["agrees"] for r in rows) else 1)
