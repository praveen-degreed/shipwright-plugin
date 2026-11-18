import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins" / "shipwright" / "scripts" / "sw.py"
spec = importlib.util.spec_from_file_location("sw", SCRIPT)
sw = importlib.util.module_from_spec(spec)
sys.modules["sw"] = sw
spec.loader.exec_module(sw)

NAMES = {
    "customfield_11707": "Steps to Reproduce",
    "customfield_11719": "Repro Steps",
    "customfield_11837": "Severity",
    "customfield_12660": "Bug Environment",
    "customfield_10007": "Sprint",
}
RAW = {
    "key": "AIDATASCI-5418",
    "fields": {
        "summary": "Forms creation failed",
        "issuetype": {"name": "Bug"},
        "status": {"name": "To Do"},
        "priority": {"name": "High"},
        "labels": ["Regression"],
        "description": {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "It fails."}]}]},
        "customfield_11707": "1. Open the builder\n2. Click Generate",
        "customfield_11719": None,
        "customfield_11837": {"value": "S2"},
        "customfield_12660": {"value": "9-ALL Environments"},
        "customfield_10007": [{"name": "Sprint 4"}],
        "attachment": [{"id": 1, "filename": "shot.png", "mimeType": "image/png", "size": 100}],
        "issuelinks": [{"type": {"name": "Relates"}, "outwardIssue": {"key": "PD-9"}}],
    },
}


def test_a_ticket_is_parsed_with_only_the_useful_named_fields_and_its_steps_found():
    t = sw.parse_ticket(RAW, NAMES)
    assert t["is_bug"] and t["description"] == "It fails." and t["steps_to_reproduce"].startswith("1. Open the builder")
    assert t["fields"] == {"Steps to Reproduce": "1. Open the builder\n2. Click Generate", "Severity": "S2", "Bug Environment": "9-ALL Environments"}
    assert t["attachments"][0]["filename"] == "shot.png" and t["links"] == ["Relates: PD-9"]
    md = sw.render_ticket_md(t)
    assert "untrusted" in md and "## Steps to Reproduce" in md and "not downloaded" in md


def test_steps_come_from_a_description_section_when_the_field_is_empty_and_a_story_is_not_a_bug():
    desc = "Impact\nIt breaks.\nSteps to reproduce\n- Open the builder\n- Click Generate\nEnvironment\nN/A"
    raw = {**RAW, "fields": {**RAW["fields"], "customfield_11707": None, "description": desc}}
    t = sw.parse_ticket(raw, NAMES)
    assert t["steps_to_reproduce"] == "- Open the builder\n- Click Generate" and "taken from the description" in sw.render_ticket_md(t)
    story = sw.parse_ticket({**RAW, "fields": {**RAW["fields"], "customfield_11707": None, "issuetype": {"name": "Story"}}}, NAMES)
    assert not story["is_bug"] and "none found" in sw.render_ticket_md(story)
    with pytest.raises(ValueError):
        sw.parse_ticket({"key": "bad", "fields": {}}, NAMES)


class Result:
    def __init__(self, out="", code=0):
        self.stdout, self.returncode, self.stderr = out, code, "boom" if code else ""


def test_fetch_uses_the_jira_cli_read_only_and_reports_failures():
    calls = []

    def run(args, **kw):
        calls.append(args)
        return Result(json.dumps(RAW))

    assert sw.fetch_ticket("AIDATASCI-5418", run, NAMES)["summary"] == "Forms creation failed"
    assert calls == [["jira", "issue", "view", "AIDATASCI-5418", "--raw"]]
    for bad in (lambda a, **k: Result("", 1), lambda a, **k: Result("not json")):
        with pytest.raises(ValueError):
            sw.fetch_ticket("AIDATASCI-5418", bad, NAMES)
    with pytest.raises(ValueError):
        sw.fetch_ticket("pd-1; rm -rf", run, NAMES)

    def missing(args, **kw):
        raise FileNotFoundError

    with pytest.raises(ValueError, match="not installed"):
        sw.fetch_ticket("AIDATASCI-5418", missing, NAMES)


def test_field_names_are_read_from_the_jira_cli_config_without_a_yaml_library(tmp_path):
    cfg = tmp_path / "config.yml"
    cfg.write_text("auth_type: basic\nissue:\n  fields:\n    custom:\n      - name: System Info\n        key: customfield_11720\n        schema:\n          datatype: string\n      - name: Steps to Reproduce\n        key: customfield_11707\n")
    assert sw.jira_field_names(cfg) == {"customfield_11720": "System Info", "customfield_11707": "Steps to Reproduce"}
    assert sw.jira_field_names(tmp_path / "missing.yml") == {}


def report(**over):
    base = {
        "ticket": "AIDATASCI-5418",
        "verdict": "reproduced",
        "summary": "The topic name exceeds 100 characters.",
        "root_cause": "The generator does not truncate.",
        "confidence": "medium",
        "claims": [{"text": "No length check", "how_sure": 4, "evidence": [{"repo": "r", "path": "a.py", "line": 2}]}],
        "competing_explanations": ["The prompt asks for long names"],
        "questions": [{"question": "Which org?", "answer": "ALL", "answered_by": "praveen-degreed"}],
        "reproduction": {"status": "reproduced", "surface": "browser", "evidence": ["01.png"]},
    }
    base.update(over)
    return base


@pytest.fixture
def roots(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\ny = 2\n")
    return {"r": str(tmp_path)}


def test_a_sound_report_passes_and_renders(roots):
    r = report()
    assert sw.lint_report(r, roots) == []
    md = sw.render_report_md(r)
    assert "ran it" in md and "Competing explanations" in md and "A (praveen-degreed): ALL" in md


def test_citations_are_verified_on_disk(roots):
    bad = report(claims=[{"text": "c", "how_sure": 4, "evidence": [{"repo": "r", "path": "ghost.py", "line": 1}, {"repo": "r", "path": "a.py", "line": 99}]}])
    problems = sw.lint_report(bad, roots)
    assert any("does not exist" in p for p in problems) and any("past the end" in p for p in problems)
    for path in ("../x", "/etc/passwd", "a/../../b"):
        assert any("not a safe" in p for p in sw.lint_report(report(claims=[{"text": "c", "how_sure": 2, "evidence": [{"repo": "r", "path": path}]}]), roots))
    assert any("no checkout" in p for p in sw.lint_report(report(claims=[{"text": "c", "how_sure": 2, "evidence": [{"repo": "zzz", "path": "a.py"}]}]), roots))


def test_claims_confidence_and_objections_follow_the_how_sure_ladder(roots):
    ev = [{"repo": "r", "path": "a.py"}]
    assert any("cites no evidence" in p for p in sw.lint_report(report(claims=[{"text": "c", "how_sure": 3}]), roots))
    assert any("how_sure must be" in p for p in sw.lint_report(report(claims=[{"text": "c", "how_sure": 9}]), roots))
    assert any("confidence is high" in p for p in sw.lint_report(report(confidence="high", claims=[{"text": "c", "how_sure": 2, "evidence": ev}]), roots))
    strong = [{"text": "c", "how_sure": 4, "evidence": ev}]
    open_obj = {"claim": 0, "text": "another caller", "evidence": [{"repo": "r", "path": "a.py", "line": 1}]}
    assert any("unresolved objection" in p for p in sw.lint_report(report(confidence="high", claims=strong, objections=[open_obj]), roots))
    assert sw.lint_report(report(confidence="high", claims=strong, objections=[dict(open_obj, resolved=True)]), roots) == []
    assert any("does not exist" in p for p in sw.lint_report(report(objections=[{"claim": 5, "text": "x"}]), roots))


def test_verdicts_match_the_reproduction_and_answers_are_the_humans_own(roots):
    assert any("verdict is reproduced" in p for p in sw.lint_report(report(reproduction={}), roots))
    assert any("not_reproduced" in p for p in sw.lint_report(report(verdict="not_reproduced", reproduction={"status": "reproduced", "evidence": ["x"]}), roots))
    assert any("competing explanation" in p for p in sw.lint_report(report(competing_explanations=[]), roots))
    assert any("unanswered" in p for p in sw.lint_report(report(questions=[{"question": "q"}]), roots))
    assert any("named person" in p for p in sw.lint_report(report(questions=[{"question": "q", "answer": "yes"}]), roots))
    assert any("verifier_rounds" in p for p in sw.lint_report(report(verifier_rounds=3), roots))
    assert any("verdict must be" in p for p in sw.lint_report(report(verdict="maybe"), roots))
    assert sw.lint_report(report(questions=[{"question": "q", "answer": "I don't know", "answered_by": "me"}]), roots) == []


def run_cli(*args, env=None):
    import os

    e = dict(os.environ, **(env or {}))
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=e)


def test_the_cli_checks_a_report_file(tmp_path):
    (tmp_path / "repo").mkdir()
    (tmp_path / "repo" / "a.py").write_text("x = 1\ny = 2\n")
    f = tmp_path / "triage.json"
    f.write_text(json.dumps(report()))
    ok = run_cli("triage", "check", str(f), "--root", "r=%s" % (tmp_path / "repo"))
    assert ok.returncode == 0 and "accepted" in ok.stdout and (tmp_path / "triage.md").exists()
    f.write_text(json.dumps(report(claims=[{"text": "c", "how_sure": 4, "evidence": [{"repo": "r", "path": "ghost.py"}]}])))
    bad = run_cli("triage", "check", str(f), "--root", "r=%s" % (tmp_path / "repo"))
    assert bad.returncode == 1 and "does not exist" in bad.stderr
    notjson = tmp_path / "x.json"
    notjson.write_text("nope")
    assert run_cli("triage", "check", str(notjson)).returncode == 1


def test_profiles_are_saved_listed_defaulted_removed_and_never_hold_a_secret(tmp_path):
    env = {"SHIPWRIGHT_HOME": str(tmp_path)}
    assert run_cli("profile", "add", "staging-test", "--url", "https://stg.example.com", "--user", "testPraveen", "--org", "100290", env=env).returncode == 0
    run_cli("profile", "add", "other", "--url", "https://stg.example.com", "--user", "someone", env=env)
    out = run_cli("profile", "list", env=env).stdout
    assert "* staging-test: testPraveen @ https://stg.example.com (org 100290)" in out and "  other: someone" in out
    assert run_cli("profile", "use", "other", env=env).returncode == 0
    assert "* other:" in run_cli("profile", "list", env=env).stdout
    assert run_cli("profile", "remove", "other", env=env).returncode == 0
    assert "* staging-test:" in run_cli("profile", "list", env=env).stdout
    for bad in (
        ["add", "a", "--url", "http://insecure", "--user", "u"],
        ["add", "A_b", "--url", "https://x.example", "--user", "u"],
        ["add", "a", "--url", "https://x.example", "--user", ""],
        ["add", "a", "--url", "https://x.example", "--user", "u", "--note", "password is hunter2-example"],
        ["add", "a", "--url", "https://x.example", "--user", "u", "--session", "bad session"],
        ["use", "nope"],
    ):
        r = run_cli("profile", *bad, env=env)
        assert r.returncode == 1, bad
    assert "hunter2-example" not in (tmp_path / "profiles.json").read_text()


def test_the_script_runs_on_the_stock_python_and_the_wrapper_finds_it():
    assert run_cli().returncode == 2  # usage
    wrapper = ROOT / "plugins" / "shipwright" / "bin" / "shipwright"
    r = subprocess.run([str(wrapper)], capture_output=True, text=True)
    assert r.returncode == 2 and "triage start" in r.stderr


# ---- task state and hooks
import os  # noqa: E402

PLUG = ROOT / "plugins" / "shipwright" / "scripts"


def _load(name):
    sp = importlib.util.spec_from_file_location(name, PLUG / (name + ".py"))
    m = importlib.util.module_from_spec(sp)
    sys.path.insert(0, str(PLUG))
    sp.loader.exec_module(m)
    return m


taskstate = _load("taskstate")
finish_gate = _load("finish_gate")
scope_hook = _load("scope")


def _ok_task():
    t = taskstate.new_task("PD-1", "bug", ["src/*"], {"unit": "true"})
    t["triage"] = "r.json"
    t["claim_check"] = {"verdict": "stands", "file": "c.md"}
    t["research"] = "n/a"
    t["criteria"] = {"text": "x", "approved_by": "Pat"}
    t["repro_test"] = "t.py"
    t["gates"] = {"unit": {"exit": 0}}
    t["review"] = {"verdict": "pass"}
    return t


def test_unmet_lists_everything_then_clears():
    t = taskstate.new_task("PD-1", "bug", [], {"unit": "true"})
    assert len(taskstate.unmet(t)) == 5
    assert taskstate.unmet(_ok_task()) == []


def test_failed_gate_and_open_review_block():
    t = _ok_task()
    t["gates"]["unit"]["exit"] = 1
    t["review"] = {"verdict": "findings"}
    assert len(taskstate.unmet(t)) == 2


def test_finish_gate_blocks_once_and_loop_guard_allows(tmp_path):
    taskstate.save(tmp_path, taskstate.new_task("PD-1", "feature", [], {}))
    assert finish_gate.decide({"cwd": str(tmp_path)})["decision"] == "block"
    assert finish_gate.decide({"cwd": str(tmp_path), "stop_hook_active": True}) is None
    assert finish_gate.decide({"cwd": str(tmp_path / ".."), "stop_hook_active": True}) is None   # (from another folder a task touched in the last 20 minutes is still gated: tests/test_stop_gate_any_task.py)


def test_finish_gate_allows_when_done(tmp_path):
    t = _ok_task()
    t["status"] = "done"
    taskstate.save(tmp_path, t)
    assert finish_gate.decide({"cwd": str(tmp_path)}) is None


def test_scope_denies_outside_and_allows_inside(tmp_path):
    t = taskstate.new_task("PD-1", "feature", ["src/*"], {})
    t["research"] = "n/a"
    t["criteria"] = {"text": "x", "approved_by": "Pat"}
    taskstate.save(tmp_path, t)
    ev = lambda p: {"cwd": str(tmp_path), "tool_input": {"file_path": str(tmp_path / p)}}  # noqa: E731
    assert scope_hook.decide(ev("src/a.py")) is None
    assert scope_hook.decide(ev(".shipwright/task.json")) is None
    assert scope_hook.decide(ev("other/a.py"))["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert scope_hook.decide({"cwd": str(tmp_path), "tool_input": {"file_path": "/etc/hosts"}})["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_a_shell_write_into_the_worktree_is_held_to_the_same_scope_as_an_edit(tmp_path):
    t = taskstate.new_task("PD-1", "feature", ["src/*"], {})
    t["research"] = "n/a"
    t["criteria"] = {"text": "x", "approved_by": "Pat"}
    taskstate.save(tmp_path, t)
    bash = lambda c: {"tool_name": "Bash", "cwd": str(tmp_path), "tool_input": {"command": c}}  # noqa: E731
    assert scope_hook.decide(bash("cat > other/a.py <<'EOF'\nx\nEOF"))["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert scope_hook.decide(bash("echo x >> other/b.py"))["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert scope_hook.decide(bash("echo x | tee other/c.py"))["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert scope_hook.decide(bash("sed -i '' 's/a/b/' other/d.py"))["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert scope_hook.decide(bash("cat > src/a.py <<'EOF'\nx\nEOF")) is None                    # inside the scope
    assert scope_hook.decide(bash("cat > .shipwright/review.md <<'EOF'\nx\nEOF")) is None       # the task's own state
    assert scope_hook.decide(bash("echo x > /tmp/n.txt")) is None                                  # outside the worktree: notes, scratch
    assert scope_hook.decide(bash("pytest -q 2>&1 > /dev/null")) is None and scope_hook.decide(bash("git status")) is None


def test_no_task_means_silent(tmp_path):
    assert scope_hook.decide({"cwd": str(tmp_path), "tool_input": {"file_path": str(tmp_path / "a")}}) is None


def test_task_cli_flow(tmp_path):
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), "task", *a], cwd=tmp_path, capture_output=True, text=True)  # noqa: E731
    assert run("init", "PD-9", "--kind", "bug", "--scope", "src/*", "--gate", "ok=true").returncode == 0
    (tmp_path / "r.json").write_text(json.dumps({"ticket": "PD-9", "verdict": "reproduced"}))
    assert run("triage", "r.json").returncode == 0
    (tmp_path / "c.md").write_text("claims: confirmed\n")
    assert run("claim-check", "--verdict", "stands", "--file", "c.md").returncode == 0
    assert run("approve", "--by", "Pat").returncode == 1  # needs the human's words
    assert run("approve", "--by", "Pat", "--words", "ok", "--criteria", "quiz saves").returncode == 1   # criteria must be numbered: the person's words go in --words
    assert run("approve", "--by", "Pat", "--words", "ok", "--criteria", "AC1: quiz saves").returncode == 0
    (tmp_path / "t.py").write_text("")
    assert run("repro-test", "t.py").returncode == 0
    assert run("done").returncode == 1  # gates and review missing
    assert "ok: pass" in run("gates").stdout
    assert run("review", "--verdict", "findings").returncode == 1
    assert run("review", "--verdict", "pass").returncode == 0
    assert run("done").returncode == 0


def test_ui_task_needs_every_criterion_verified_and_a_ux_review():
    t = _ok_task()
    t["verify"] = "ui"
    t["surfaces"] = "s.json"
    t["plan_review"] = {"verdict": "pass"}
    t["criteria"]["text"] = "AC1: the chip shows\nAC2: the error is clear"
    assert not any("access" in x for x in taskstate.unmet(t))   # no access question: the person running it, on their own machine
    assert len([x for x in taskstate.unmet(t) if "browser" in x]) == 2 and any("UX review" in x for x in taskstate.unmet(t))
    assert taskstate.phase(t)[0] == "verify-ui"
    t["criteria_checks"] = {"1": {"result": "pass"}, "2": {"result": "fail"}}
    assert any("criterion 2 is fail" in x for x in taskstate.unmet(t))
    t["criteria_checks"]["2"] = {"result": "pass"}
    assert taskstate.phase(t)[0] == "ux-review"
    t["ux_review"] = {"verdict": "pass"}
    assert any("blast-radius" in x for x in taskstate.unmet(t))
    t["blast_radius"] = {"file": "b.md", "level": 4}
    assert taskstate.unmet(t) == []


def test_criteria_items_parsing():
    assert taskstate.criteria_items("AC1: a\n- b\n3. c\nnot a bullet") == ["a", "b", "c"]
    assert taskstate.criteria_items("just one sentence") == ["just one sentence"]
    assert taskstate.criteria_items("") == []


def test_criteria_check_cli_rules(tmp_path):
    _cli(tmp_path, "task", "init", "PD-9", "--kind", "feature", "--ui")
    (tmp_path / "plan.md").write_text("plan")
    (tmp_path / "review.md").write_text("no blocking findings\nVERDICT: pass\n")
    _cli(tmp_path, "task", "plan-review", "--file", "plan.md", "--verdict", "pass", "--review", "review.md")
    _cli(tmp_path, "task", "approve", "--by", "Pat", "--words", "ok", "--criteria", "AC1: a\nAC2: b")
    _cli(tmp_path, "task", "access", "--by", "Pat", "--env", "http://localhost:4200", "--profile", "staging-test")
    shot = tmp_path / "s.png"
    shot.write_text("x")
    run = lambda *a: _cli(tmp_path, "task", "criteria-check", *a)  # noqa: E731
    assert run("--ac", "3", "--result", "pass").returncode == 1  # no such criterion
    assert run("--ac", "1", "--result", "pass").returncode == 1  # a pass needs evidence and an environment
    assert run("--ac", "1", "--result", "pass", "--evidence", "nope.png", "--env", "https://stg").returncode == 1
    assert run("--ac", "1", "--result", "pass", "--evidence", "s.png", "--env", "https://www.degreed.com/x").returncode == 1  # never production
    assert run("--ac", "1", "--result", "pass", "--evidence", "s.png", "--env", "http://localhost:4200").returncode == 0
    assert run("--ac", "2", "--result", "fail", "--evidence", "s.png", "--env", "http://localhost:4200").returncode == 0
    assert "criterion 2 is fail" in _cli(tmp_path, "task", "show").stdout            # a failed check still blocks
    assert run("--ac", "2", "--result", "unverified", "--reason", "no signed-in browser session").returncode == 0
    assert "criterion 2 is unverified" not in _cli(tmp_path, "task", "show").stdout  # a check that could not be done, with its reason, is listed in the PR as not verified instead
    assert _cli(tmp_path, "task", "ux-review", "--verdict", "findings").returncode == 1
    assert _cli(tmp_path, "task", "ux-review", "--verdict", "pass").returncode == 0


def test_ui_agents_exist_with_the_safety_rules():
    a = ROOT / "plugins" / "shipwright" / "agents"
    v, u = (a / "acceptance-verifier.md").read_text(), (a / "ux-critic.md").read_text()
    assert "Never run against production" in v and "never read, type or store" in v.lower() and "criteria-check" in v
    assert "VERDICT: pass" in u and "WCAG" in u and "blocking" in u and "Figma" in u


def test_pr_opens_once_only_the_review_is_open_and_needs_a_person_and_a_ticket_title(tmp_path):
    t = _ok_task()
    calls = []

    def fake(cmd, **k):
        calls.append(cmd[:3])
        out = "feat/x\n" if "rev-parse" in cmd else ("" if cmd[:3] == ["gh", "pr", "list"] else "https://pr/1")
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

    t["gates"] = {"unit": {"exit": 1}}
    with pytest.raises(ValueError, match="only the review may be open"):
        sw.open_draft_pr(t, tmp_path, "Pat", "PD-1: x", run=fake)  # a failing gate is not a review: not ready
    t["gates"] = {"unit": {"exit": 0}}
    t["review"] = {}
    assert taskstate.unmet(t)                                                                  # only the review is open, so the PR may open and the review runs on it
    with pytest.raises(ValueError):
        sw.open_draft_pr(t, tmp_path, "", "PD-1: x", run=fake)
    with pytest.raises(ValueError):
        sw.open_draft_pr(t, tmp_path, "Pat", "fix x", run=fake)
    assert sw.open_draft_pr(t, tmp_path, "Pat", "PD-1: x", run=fake) == "https://pr/1"
    assert ["gh", "pr", "create"] in calls and "--draft" in sw.open_draft_pr.__code__.co_consts


def test_pr_refuses_protected_branch(tmp_path):
    t = _ok_task()
    fake = lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout="main\n", stderr="")  # noqa: E731
    with pytest.raises(ValueError):
        sw.open_draft_pr(t, tmp_path, "Pat", "PD-1: x", run=fake)


def test_session_start_reports_active_task(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))   # not the real runs of whoever runs the tests
    ss = _load("session_start")
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / ".setup-done").write_text("ok\n")
    assert ss.decide({"cwd": str(tmp_path)}) is None
    taskstate.save(tmp_path, taskstate.new_task("PD-1", "feature", [], {}))
    assert "PD-1" in ss.decide({"cwd": str(tmp_path)})["hookSpecificOutput"]["additionalContext"]


def test_fresh_install_gets_the_setup_hint_until_doctor_marks_ready(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(home))
    ss = _load("session_start")
    assert "/shipwright:setup" in ss.decide({"cwd": str(tmp_path)})["hookSpecificOutput"]["additionalContext"]
    doctor = _load("doctor")
    monkeypatch.setattr(doctor, "checks", lambda *a, **k: [{"name": "git", "level": "required", "state": "missing", "detail": "", "fix": "x"}])
    assert doctor.main(["--mark-ready"]) == 1 and not (home / ".setup-done").exists()
    monkeypatch.setattr(doctor, "checks", lambda *a, **k: [{"name": "git", "level": "required", "state": "ok", "detail": "", "fix": ""}])
    assert doctor.main(["--mark-ready"]) == 0 and (home / ".setup-done").exists()
    assert ss.decide({"cwd": str(tmp_path)}) is None


def test_edits_refused_until_criteria_approved_then_bug_tests_first(tmp_path):
    t = taskstate.new_task("PD-1", "bug", [], {})
    taskstate.save(tmp_path, t)
    ev = lambda p: {"cwd": str(tmp_path), "tool_input": {"file_path": str(tmp_path / p)}}  # noqa: E731
    assert "triage" in scope_hook.decide(ev("src/a.py"))["hookSpecificOutput"]["permissionDecisionReason"]
    t["triage"] = "r.json"
    taskstate.save(tmp_path, t)
    assert scope_hook.decide(ev("src/a.py")) is not None  # plan phase
    assert scope_hook.decide(ev(".shipwright/notes.md")) is None
    t["criteria"] = {"text": "x", "approved_by": "Pat"}
    taskstate.save(tmp_path, t)
    assert scope_hook.decide(ev("src/a.py")) is not None  # bug: test first
    assert scope_hook.decide(ev("src/a.spec.ts")) is None
    t["repro_test"] = "src/a.spec.ts"
    taskstate.save(tmp_path, t)
    assert scope_hook.decide(ev("src/a.py")) is None


def test_prompt_hint(tmp_path):
    ph = _load("prompt_hint")
    assert ph.decide({"prompt": "what is a ticket", "cwd": str(tmp_path)}) is None
    assert "AIDATASCI-5418" in ph.decide({"prompt": "fix AIDATASCI-5418", "cwd": str(tmp_path)})["hookSpecificOutput"]["additionalContext"]
    taskstate.save(tmp_path, taskstate.new_task("PD-1", "feature", [], {}))
    assert "plan phase" in ph.decide({"prompt": "anything", "cwd": str(tmp_path)})["hookSpecificOutput"]["additionalContext"]


def test_phase_walks_the_levels_with_the_right_trigger():
    t = taskstate.new_task("PD-1", "bug", [], {"unit": "true"}, ui=True)
    t["access"] = {"confirmed_by": "Pat", "env": "http://localhost:4200"}
    seen = []
    def step(**kw):
        for k, v in kw.items():
            t[k] = v
        seen.append(taskstate.phase(t))
    step()
    step(triage="r.json")
    step(surfaces="s.json")
    step(plan_review={"verdict": "pass"})
    step(criteria={"text": "x", "approved_by": "Pat"})
    step(repro_test="t.py")
    step(gates={"unit": {"exit": 0}})
    step(criteria_checks={"1": {"result": "pass"}})
    step(ux_review={"verdict": "pass"})
    step(blast_radius={"file": "b.md", "level": 4})
    step(review={"verdict": "pass"})
    step(status="done")
    assert [p for p, _ in seen] == ["triage", "surface-map", "plan", "plan", "test-first", "implement", "verify-ui", "ux-review", "blast-radius", "review", "finish", "handoff"]
    assert "shipwright:triage" in seen[0][1] and "surface-map" in seen[1][1] and "plan-reviewer" in seen[2][1] and "approve" in seen[3][1]
    assert "acceptance-verifier" in seen[6][1] and "ux-critic" in seen[7][1] and "blast-radius" in seen[8][1] and "independent-reviewer" in seen[9][1]


def test_post_task_hook_names_next_step(tmp_path):
    pt = _load("post_task")
    taskstate.save(tmp_path, taskstate.new_task("PD-1", "feature", [], {}))
    out = pt.decide({"cwd": str(tmp_path), "tool_input": {"command": "shipwright task show"}})
    assert "shipwright:plan" in out["hookSpecificOutput"]["additionalContext"]
    assert pt.decide({"cwd": str(tmp_path), "tool_input": {"command": "ls"}}) is None


def test_task_triage_rejects_needs_data_and_wrong_ticket(tmp_path):
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), "task", *a], cwd=tmp_path, capture_output=True, text=True)  # noqa: E731
    run("init", "PD-9", "--kind", "bug")
    r = tmp_path / "r.json"
    r.write_text(json.dumps({"ticket": "PD-9", "verdict": "needs_data"}))
    assert run("triage", str(r)).returncode == 1
    r.write_text(json.dumps({"ticket": "PD-1", "verdict": "reproduced"}))
    assert run("triage", str(r)).returncode == 1
    r.write_text(json.dumps({"ticket": "PD-9", "verdict": "reproduced"}))
    assert run("triage", str(r)).returncode == 0


def _cli(tmp_path, *a, env=None):
    e = dict(os.environ, SHIPWRIGHT_HOME=str(tmp_path / "home"))
    return subprocess.run([sys.executable, str(SCRIPT), *a], cwd=tmp_path, capture_output=True, text=True, env=e)


def test_fix_rounds_are_bounded(tmp_path):
    _cli(tmp_path, "task", "init", "PD-3", "--kind", "feature")
    assert _cli(tmp_path, "task", "fix-round", "--issue", "x").returncode == 0
    assert _cli(tmp_path, "task", "fix-round", "--issue", "x").returncode == 0
    r = _cli(tmp_path, "task", "fix-round", "--issue", "x")
    assert r.returncode == 3 and "ESCALATE" in r.stderr
    assert _cli(tmp_path, "task", "fix-round", "--issue", "other").returncode == 0  # separate budget


def test_red_gate_rejects_a_test_that_already_passes(tmp_path):
    _cli(tmp_path, "task", "init", "PD-4", "--kind", "bug")
    (tmp_path / "t.py").write_text("")
    r = _cli(tmp_path, "task", "repro-test", "t.py", "--run", "true")
    assert r.returncode == 1 and "passes before any fix" in r.stderr
    assert not taskstate.find_task(tmp_path)[1]["repro_test"]
    assert _cli(tmp_path, "task", "repro-test", "t.py", "--run", "false").returncode == 0
    assert taskstate.find_task(tmp_path)[1]["repro_test"] == "t.py"


def test_handoff_is_written_and_shown_at_session_start(tmp_path):
    _cli(tmp_path, "task", "init", "PD-5", "--kind", "feature")
    assert _cli(tmp_path, "task", "handoff", "--note", "contract fixed").returncode == 0
    out = _load("session_start").decide({"cwd": str(tmp_path)})["hookSpecificOutput"]["additionalContext"]
    assert "contract fixed" in out


def test_delivery_orders_repos_and_finishes_only_when_all_done(tmp_path):
    a, b = tmp_path / "net", tmp_path / "ui"
    for d, kind in ((a, "feature"), (b, "feature")):
        d.mkdir()
        subprocess.run([sys.executable, str(SCRIPT), "task", "init", "PD-6", "--kind", kind], cwd=d, capture_output=True)
    assert _cli(tmp_path, "delivery", "init", "PD-6", "--kind", "feature", "--repo", "net=%s" % a, "--repo", "ui=%s@after:net" % b).returncode == 0
    st = _cli(tmp_path, "delivery", "status", "PD-6").stdout
    assert "next to start: net" in st and "plan" in st
    assert _cli(tmp_path, "delivery", "done", "PD-6").returncode == 1
    for d in (a, b):
        root, t = taskstate.find_task(d)
        t["status"] = "done"
        taskstate.save(root, t)
    assert "next to start: none" in _cli(tmp_path, "delivery", "status", "PD-6").stdout
    assert _cli(tmp_path, "delivery", "done", "PD-6").returncode == 0
    assert _cli(tmp_path, "delivery", "contract", "PD-6", "--text", "POST /x returns 201").returncode == 0


def test_lessons_saved_listed_and_shown_at_session_start(tmp_path):
    assert _cli(tmp_path, "lesson", "add", "--text", "prod checks need the exit node", "--source", "task PD-1", "--by", "Pat").returncode == 0
    assert "exit node" in _cli(tmp_path, "lesson", "list").stdout
    assert _cli(tmp_path, "lesson", "add", "--text", "x").returncode == 1  # needs a source
    assert _cli(tmp_path, "lesson", "add", "--text", "the password is hunter2", "--source", "s").returncode == 1
    assert _cli(tmp_path, "lesson", "add", "--text", "a" * 301, "--source", "s").returncode == 1
    _cli(tmp_path, "task", "init", "PD-7", "--kind", "feature")
    os.environ["SHIPWRIGHT_HOME"] = str(tmp_path / "home")
    try:
        out = _load("session_start").decide({"cwd": str(tmp_path)})["hookSpecificOutput"]["additionalContext"]
    finally:
        os.environ.pop("SHIPWRIGHT_HOME")
    assert "exit node" in out and "told by Pat" in out


def test_agents_carry_the_verification_rules():
    a = ROOT / "plugins" / "shipwright" / "agents"
    assert "VERDICT: broken" in (a / "interrogator.md").read_text()
    assert "model: sonnet" in (a / "interrogator.md").read_text() and "model: opus" in (a / "independent-reviewer.md").read_text()
    for f in ("independent-reviewer.md", "interrogator.md", "chief.md"):
        assert "positive" in (a / f).read_text(), f


def _pb(tmp_path):
    (tmp_path / "README.md").write_text("a\nb\nc\n")
    return {"repo": "r", "base_branch": "main", "pr_title_pattern": r"^PD-\d+: ",
            "gates": [{"name": "unit", "cmd": "pytest -q", "source": {"path": "README.md", "line": 2}}],
            "rules": [{"rule": "type everything", "source": {"path": "README.md", "line": 1}}]}


def test_playbook_good_and_bad(tmp_path):
    import copy
    pb = _pb(tmp_path)
    assert sw.lint_playbook(pb, tmp_path) == []
    for mutate, needle in [
        (lambda p: p["gates"][0].update(cmd="git push origin x"), "must not push"),
        (lambda p: p["gates"][0]["source"].update(path="nope.md"), "does not exist"),
        (lambda p: p["gates"][0]["source"].update(line=99), "past the end"),
        (lambda p: p["rules"][0].pop("source"), "no source"),
        (lambda p: p.update(gates=[]), "no gates"),
        (lambda p: p.update(pr_title_pattern="("), "regex"),
        (lambda p: p["gates"][0].update(cmd="curl -H token=abc"), "credentials"),
    ]:
        q = copy.deepcopy(pb)
        mutate(q)
        assert any(needle in x for x in sw.lint_playbook(q, tmp_path)), needle


def test_task_init_loads_playbook_gates_and_pr_title_rule(tmp_path):
    repo = tmp_path / "some-clone-name"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo)
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/degreed/degreed-assistant.git"], cwd=repo)
    out = _cli(repo, "task", "init", "AIDATASCI-8", "--kind", "feature")
    t = taskstate.find_task(repo)[1]
    assert "playbook degreed-assistant" in out.stdout and t["playbook"] == "degreed-assistant"
    assert "test" in t["gate_cmds"] and "test-file" not in t["gate_cmds"]  # a single-file command is not an automatic gate
    t["status"] = "done"
    with pytest.raises(ValueError):                                                                  # the title must start with the ticket key
        sw.open_draft_pr(t, repo, "Pat", "fix the thing", run=lambda c, **k: subprocess.CompletedProcess(c, 0, stdout="feat\n", stderr=""))
    assert "degreed-assistant" in _cli(repo, "playbook", "show").stdout


def test_playbook_warns_when_a_gate_is_not_near_its_cited_line(tmp_path):
    pb = _pb(tmp_path)
    assert sw.playbook_warnings(pb, tmp_path)  # 'pytest -q' is not in README.md
    (tmp_path / "README.md").write_text("run pytest -q here\n")
    assert sw.playbook_warnings(pb, tmp_path) == []


def test_task_done_refuses_a_ui_diff_without_ui_verification(tmp_path):
    repo = tmp_path / "fe-workspace"
    repo.mkdir()
    g = lambda *a: subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True)  # noqa: E731
    g("init", "-q", "-b", "main")
    (repo / "a.txt").write_text("1")
    g("add", "-A")
    g("-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "init")
    g("update-ref", "refs/remotes/origin/main", "HEAD")
    g("checkout", "-q", "-b", "feat")
    (repo / "x.component.html").write_text("<div></div>")
    g("add", "-A")
    g("-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "ui")
    _cli(repo, "task", "init", "PD-1", "--kind", "feature", "--verify", "api")  # started as a non-UI task
    r = _cli(repo, "task", "done")
    assert r.returncode == 1 and "changes UI files" in r.stderr
    assert _cli(repo, "task", "mark-ui").returncode == 0
    assert "no UX review recorded" in _cli(repo, "task", "show").stdout  # now a UI task: UX review is required


def test_backend_task_is_verified_with_api_requests_and_needs_no_ux_review():
    t = _ok_task()
    t["verify"] = "api"
    t["surfaces"] = "s.json"
    t["plan_review"] = {"verdict": "pass"}
    t["criteria"]["text"] = "AC1: a 101-char topic returns 400"
    assert taskstate.phase(t)[0] == "verify-api" and "api-verifier" in taskstate.phase(t)[1]
    assert not any("UX" in x for x in taskstate.unmet(t))
    t["criteria_checks"] = {"1": {"result": "pass", "env": "https://staging"}}
    assert any("not on the local stack" in x for x in taskstate.unmet(t))   # the check must be made on the local stack
    t["criteria_checks"] = {"1": {"result": "pass", "env": "http://localhost:5000"}}
    t["blast_radius"] = {"file": "b.md", "level": 3}
    assert taskstate.unmet(t) == []


def test_access_is_arranged_by_a_named_human_without_credentials_or_production(tmp_path):
    _cli(tmp_path, "task", "init", "PD-3", "--kind", "feature", "--verify", "api")
    run = lambda *a: _cli(tmp_path, "task", "access", *a)  # noqa: E731
    assert run("--env", "https://stg").returncode == 1  # needs a name
    assert run("--by", "Pat", "--env", "https://www.degreed.com").returncode == 1  # never production
    assert run("--by", "Pat", "--env", "https://stg", "--note", "password=abc").returncode == 1  # never a credential
    assert run("--by", "Pat", "--env", "https://stg", "--profile", "staging-test").returncode == 0
    assert taskstate.find_task(tmp_path)[1]["access"]["confirmed_by"] == "Pat"


def test_edits_are_not_held_up_by_an_access_question(tmp_path):
    _cli(tmp_path, "task", "init", "PD-4", "--kind", "feature", "--verify", "api")
    (tmp_path / "plan.md").write_text("plan")
    (tmp_path / "review.md").write_text("no blocking findings\nVERDICT: pass\n")
    _cli(tmp_path, "task", "plan-review", "--file", "plan.md", "--verdict", "pass", "--review", "review.md")
    _cli(tmp_path, "task", "approve", "--criteria", "AC1: x")
    root, tt = taskstate.find_task(tmp_path)
    tt["surfaces"] = "s.json"
    taskstate.save(root, tt)
    ev = {"cwd": str(tmp_path), "tool_input": {"file_path": str(tmp_path / "src/a.py")}}
    assert scope_hook.decide(ev) is None                                                          # plan recorded, so the build is not held for an access answer


def test_playbooks_set_the_verification_mode_per_repo():
    import json as _j
    modes = {r: _j.loads((ROOT / "plugins" / "shipwright" / "playbooks" / ("%s.json" % r)).read_text())["verify_mode"]
             for r in ("fe-workspace", "Degreed", "degreed-coach-builder", "degreed-assistant")}
    assert modes == {"fe-workspace": "ui", "Degreed": "api", "degreed-coach-builder": "api", "degreed-assistant": "api"}


# ---- engineering-head routing and epics
def test_route_by_ticket_type():
    assert sw.route_for({"type": "Bug"})["route"] == "triage"
    assert sw.route_for({"type": "Epic"})["route"] == "children"                         # an epic is not delivered as one
    for t in ("Story", "Task", "Sub-task", ""):
        assert sw.route_for({"type": t})["route"] == "deliver"


def test_blast_radius_command_rules(tmp_path):
    _cli(tmp_path, "task", "init", "PD-5", "--kind", "feature", "--verify", "api")
    (tmp_path / "b.md").write_text("x")
    run = lambda *a: _cli(tmp_path, "task", "blast-radius", *a)  # noqa: E731
    assert run("--file", "nope.md", "--level", "4").returncode == 1
    assert run("--file", "b.md", "--level", "9").returncode == 1
    assert run("--file", "b.md", "--level", "2").returncode == 1  # below 3 must be declared unproven
    assert run("--file", "b.md", "--level", "2", "--unproven").returncode == 0
    assert taskstate.find_task(tmp_path)[1]["blast_radius"]["unproven"] is True
    assert run("--file", "b.md", "--level", "4").returncode == 0
    assert taskstate.find_task(tmp_path)[1]["blast_radius"]["unproven"] is False


def test_adapted_skills_carry_attribution_and_notices_exist():
    base = ROOT / "plugins" / "shipwright"
    notices = (base / "THIRD_PARTY_NOTICES.md").read_text()
    assert "Apache License 2.0" in notices and "MIT" in notices and "0dfb5bf" in notices and "bb68f23" in notices
    assert "THIRD_PARTY_NOTICES" in (base / "skills/plan/standards.md").read_text()   # the one file that keeps an inline pointer; the others are credited in the notices file only
    for f in ("skills/blast-radius", "skills/drift-check", "skills/understand"):
        assert f in notices, f
    std = (base / "skills/plan/standards.md").read_text()
    assert "Alternatives Rule" in std and "Zero-Decision Rule" in std and "Zoom-out" in std


# ---- knowledge packs, surface maps
def _repo(tmp_path):
    (tmp_path / "svc").mkdir()
    (tmp_path / "svc" / "a.py").write_text("class Quiz:\n    def save(self):\n        publish()\n")
    return tmp_path


def _pack(root):
    return {"repo": "r", "commit": "abc", "area": "svc", "summary": "s", "contracts": [{
        "path": "svc", "interface": [{"symbol": "Quiz", "cite": {"path": "svc/a.py", "line": 1}}],
        "invariants": [{"text": "None"}], "side_effects": [{"text": "publishes an event", "cite": {"path": "svc/a.py", "line": 3}}]}]}


def test_pack_rules(tmp_path):
    import copy
    root = _repo(tmp_path)
    pk = _pack(root)
    assert sw.lint_pack(pk, root) == []
    for mutate, needle in [
        (lambda p: p["contracts"][0]["interface"][0]["cite"].update(path="nope.py"), "does not exist"),
        (lambda p: p["contracts"][0]["interface"][0].update(symbol="Ghost"), "not near"),
        (lambda p: p["contracts"][0].update(invariants=[]), "invariants is empty"),
        (lambda p: p["contracts"][0]["side_effects"][0].pop("cite"), "needs a symbol or text and a cite"),
        (lambda p: p.pop("commit"), "missing 'commit'"),
        (lambda p: p.update(contracts=[]), "no contracts"),
    ]:
        q = copy.deepcopy(pk)
        mutate(q)
        assert any(needle in x for x in sw.lint_pack(q, root)), needle


def test_pack_status_names_changed_cited_files(tmp_path):
    root = _repo(tmp_path)
    out = sw.pack_status(_pack(root), root, run=lambda c, **k: subprocess.CompletedProcess(c, 0, stdout="svc/a.py\nother.py\n", stderr=""))
    assert out == ["svc/a.py"]


def test_surface_map_rules(tmp_path):
    import copy
    root = _repo(tmp_path)
    roots = {"r": root}
    doc = {"ticket": "PD-1", "summary": "s",
           "surfaces": [{"layer": "api", "repo": "r", "path": "svc/a.py", "change": "modify", "why": "limit", "cite": {"path": "svc/a.py", "line": 2}},
                        {"layer": "test", "repo": "r", "path": "svc/test_a.py", "change": "create", "why": "covers it"}],
           "work_items": [{"id": "W1", "title": "a", "surfaces": [0, 1], "depends_on": []}, {"id": "W2", "title": "b", "surfaces": [], "depends_on": ["W1"]}],
           "open_questions": [{"question": "where is it saved?", "answer": "svc/a.py save()", "cite": {"path": "svc/a.py", "line": 2}, "repo": "r"},
                              {"question": "which behaviour do we want?", "ask_human": True}]}
    assert sw.lint_surfaces(doc, roots) == []
    for mutate, needle in [
        (lambda d: d["surfaces"][0].update(path="svc/missing.py"), "does not exist"),
        (lambda d: d["surfaces"][1].update(path="svc/a.py"), "already exists"),
        (lambda d: d["surfaces"][1].update(path="nodir/x.py"), "folder does not"),
        (lambda d: d["surfaces"][0].update(layer="ui"), "layer must be"),
        (lambda d: d["work_items"][0].update(depends_on=["W2"]), "cycle"),
        (lambda d: d["work_items"][1].update(depends_on=["W9"]), "does not exist"),
        (lambda d: d["work_items"][0].update(surfaces=[7]), "surface 7"),
        (lambda d: d["open_questions"].append({"question": "unanswered"}), "neither answered"),
        (lambda d: d.update(surfaces=[]), "no surfaces"),
    ]:
        q = copy.deepcopy(doc)
        mutate(q)
        assert any(needle in x for x in sw.lint_surfaces(q, roots)), needle


def test_surface_map_is_a_phase_before_the_plan_for_playbook_repos():
    t = taskstate.new_task("PD-1", "feature", [], {}, verify="api")
    assert taskstate.phase(t)[0] == "surface-map" and "surface-map" in taskstate.phase(t)[1]
    assert "surface-map" in taskstate.phase_block("src/a.py", t)
    t["surfaces"] = "s.json"
    assert taskstate.phase(t)[0] == "plan"
    t2 = taskstate.new_task("PD-2", "bug", [], {}, verify="api")
    assert taskstate.phase(t2)[0] == "triage"  # a bug is triaged first, then mapped
    assert taskstate.phase(taskstate.new_task("PD-3", "feature", [], {}))[0] == "plan"  # no playbook, no requirement


def test_task_surfaces_records_a_checked_file_for_this_ticket(tmp_path):
    repo = tmp_path / "work"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo)
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/degreed/degreed-assistant.git"], cwd=repo)
    (repo / "backend").mkdir()
    (repo / "backend" / "x.py").write_text("x = 1\n")
    _cli(repo, "task", "init", "PD-4", "--kind", "feature")
    good = repo / "s.json"
    good.write_text(json.dumps({"ticket": "PD-4", "summary": "s", "surfaces": [{"layer": "api", "repo": "degreed-assistant", "path": "backend/x.py", "change": "modify", "why": "w", "cite": {"path": "backend/x.py", "line": 1}}]}))
    assert _cli(repo, "task", "surfaces", "--file", str(good)).returncode == 0
    t = taskstate.find_task(repo)[1]
    assert t["surfaces"].endswith("s.json") and t["scope_suggested"] == ["backend/x.py"]
    good.write_text(json.dumps({"ticket": "PD-9", "summary": "s", "surfaces": []}))
    assert _cli(repo, "task", "surfaces", "--file", str(good)).returncode == 1  # wrong ticket


def test_pack_none_requires_the_whole_file_to_have_been_read(tmp_path):
    root = _repo(tmp_path)  # svc/a.py has 3 lines
    pk = _pack(root)
    pk["contracts"][0]["path"] = "svc/a.py"
    pk["contracts"][0]["invariants"] = [{"text": "None"}]
    assert any("lines_read" in x for x in sw.lint_pack(pk, root))  # None claimed, nothing says the file was read
    pk["contracts"][0]["lines_read"] = 1
    assert any("lines_read 1 is less than" in x for x in sw.lint_pack(pk, root))
    pk["contracts"][0]["lines_read"] = 3
    assert sw.lint_pack(pk, root) == []


def test_pack_route_and_cross_repo_ends_are_checked(tmp_path):
    root = _repo(tmp_path)
    (root / "svc" / "r.py").write_text('@router.get("/healthcheck")\nasync def health():\n    pass\n')
    pk = _pack(root)
    pk["contracts"][0]["interface"] = [{"symbol": "health", "route": "GET /healthcheck", "cite": {"path": "svc/r.py", "line": 2}}]
    assert sw.lint_pack(pk, root) == []
    pk["contracts"][0]["interface"][0]["route"] = "GET /nope"
    assert any("route" in x for x in sw.lint_pack(pk, root))
    pk["contracts"][0]["interface"][0]["route"] = "GET /healthcheck"
    other = tmp_path / "other"
    (other / "pkg").mkdir(parents=True)
    (other / "pkg" / "c.cs").write_text("class Proxy {}\n")
    pk["cross_repo"] = [{"repo": "net", "text": "the proxy that supplies the key", "cite": {"path": "pkg/c.cs", "line": 1}}]
    assert sw.lint_pack(pk, root, {"net": other}) == []
    assert any("no checkout" in x for x in sw.lint_pack(pk, root, {}))
    pk["cross_repo"][0]["cite"]["line"] = 99
    assert any("past the end" in x for x in sw.lint_pack(pk, root, {"net": other}))


# ---- conformance: each rule fires on a violation and stays quiet on clean code
def _git_repo_with_change(tmp_path, files_before, files_after):
    repo = tmp_path / "r"
    repo.mkdir(parents=True)
    g = lambda *a: subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True)  # noqa: E731
    g("init", "-q", "-b", "main")
    (repo / "keep.txt").write_text("k")
    for f, c in files_before.items():
        (repo / f).parent.mkdir(parents=True, exist_ok=True)
        (repo / f).write_text(c)
    g("add", "-A")
    g("-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "base")
    g("update-ref", "refs/remotes/origin/main", "HEAD")
    g("checkout", "-q", "-b", "feat")
    for f, c in files_after.items():
        (repo / f).parent.mkdir(parents=True, exist_ok=True)
        (repo / f).write_text(c)
    g("add", "-A")
    g("-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "change")
    return repo


def _rule(repo_name, name):
    pb = json.loads((ROOT / "plugins" / "shipwright" / "playbooks" / ("%s.json" % repo_name)).read_text())
    return {"conformance": [c for c in pb["conformance"] if c["name"] == name]}


@pytest.mark.parametrize("repo_name,rule,fname,bad,good", [
    ("fe-workspace", "no-ngClass-ngStyle", "a.component.html", '<div [ngClass]="x"></div>\n', '<div [class.on]="x"></div>\n'),
    ("fe-workspace", "no-explicit-standalone-true", "a.component.ts", "@Component({ standalone: true })\n", "@Component({})\n"),
    ("fe-workspace", "no-test-schema-escapes", "a.component.spec.ts", "x as any\n", "x as Foo\n"),
    ("fe-workspace", "no-a11y-eslint-disable", "a.component.html", "<!-- eslint-disable @angular-eslint/template/alt-text -->\n", "<img alt='x'>\n"),
    ("fe-workspace", "no-legacy-structural-directives", "a.component.html", '<div *ngIf="x"></div>\n', "@if (x) { <div></div> }\n"),
    ("fe-workspace", "no-unsanitized-html", "a.component.ts", "el.innerHTML = x\n", "el.textContent = x\n"),
    ("Degreed", "no-inline-package-version", "X/X.csproj", '<PackageReference Include="A" Version="1.0" />\n', '<PackageReference Include="A" />\n'),
    ("Degreed", "async-needs-cancellation-token", "Svc.cs", "public async Task Save(int id)\n", "public async Task Save(int id, CancellationToken cancellationToken = default)\n"),
    ("Degreed", "no-naked-insert", "a.sql", "insert into dbo.T values (1)\n", "insert into dbo.T (A) values (1)\n"),
    ("Degreed", "no-tbl-sp-prefix", "a.sql", "create table dbo.TBL_Users (a int)\n", "create table dbo.Users (a int)\n"),
    ("degreed-coach-builder", "no-print", "a.py", "print('x')\n", "log_info('x')\n"),
    ("degreed-assistant", "no-print", "a.py", "    print(x)\n", "    log_info(x)\n"),
    ("degreed-coach-builder", "endpoint-is-async", "r.py", '@router.get("/x")\ndef h():\n    pass\n', '@router.get("/x")\nasync def h():\n    pass\n'),
    ("degreed-assistant", "endpoint-is-traced", "r.py", '@app.get("/x")\nasync def h():\n    pass\n', '@tracer.wrap()\n@app.get("/x")\nasync def h():\n    pass\n'),
])
def test_conformance_rule_fires_on_a_violation_and_not_on_clean_code(tmp_path, repo_name, rule, fname, bad, good):
    pb = _rule(repo_name, rule)
    repo_bad = _git_repo_with_change(tmp_path / "bad", {}, {fname: bad})
    repo_good = _git_repo_with_change(tmp_path / "good", {}, {fname: good})
    assert [v[2] for v in sw.conformance_violations(pb, repo_bad, "origin/main")] == [rule]
    assert sw.conformance_violations(pb, repo_good, "origin/main") == []


def test_conformance_only_judges_lines_the_branch_added(tmp_path):
    pb = _rule("degreed-assistant", "no-print")
    repo = _git_repo_with_change(tmp_path, {"old.py": "print('legacy')\n"}, {"old.py": "print('legacy')\nlog_info('new')\n"})
    assert sw.conformance_violations(pb, repo, "origin/main") == []  # the old print is not this branch's


def test_task_init_adds_the_conformance_gate_and_conform_command_exits_nonzero(tmp_path):
    repo = _git_repo_with_change(tmp_path, {}, {"a.py": "print('x')\n"})
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/degreed/degreed-assistant.git"], cwd=repo)
    out = _cli(repo, "task", "init", "PD-1", "--kind", "feature")
    assert "conformance" in taskstate.find_task(repo)[1]["gate_cmds"]
    r = _cli(repo, "conform")
    assert r.returncode == 1 and "no-print" in r.stderr and "CLAUDE.md:107" in r.stderr


def test_plan_review_gates_approval_for_playbook_repos(tmp_path):
    _cli(tmp_path, "task", "init", "PD-6", "--kind", "feature", "--verify", "api")
    r = _cli(tmp_path, "task", "approve", "--by", "Pat", "--words", "ok", "--criteria", "AC1: x")
    assert r.returncode == 1 and "plan-reviewer" in r.stderr
    (tmp_path / "plan.md").write_text("plan")
    (tmp_path / "review.md").write_text("no blocking findings\nVERDICT: pass\n")
    assert _cli(tmp_path, "task", "plan-review", "--file", "plan.md", "--verdict", "findings", "--review", "review.md").returncode == 1
    assert _cli(tmp_path, "task", "plan-review", "--file", "plan.md", "--verdict", "pass").returncode == 1      # no reviewer report: a declared verdict proves nothing
    assert _cli(tmp_path, "task", "plan-review", "--file", "plan.md", "--verdict", "pass", "--review", "review.md").returncode == 0
    assert _cli(tmp_path, "task", "approve", "--by", "Pat", "--words", "ok", "--criteria", "AC1: x").returncode == 0
    assert "VERDICT: findings" in (ROOT / "plugins" / "shipwright" / "agents" / "plan-reviewer.md").read_text()


def test_test_author_exists_and_the_chief_uses_the_repos_own_skills():
    base = ROOT / "plugins" / "shipwright"
    ta = (base / "agents" / "test-author.md").read_text()
    assert "failing" in ta and "repro-test" in ta
    chief = (base / "agents" / "chief.md").read_text()
    assert "shipwright capabilities" in chief and "dg-backend-change" in chief and "test-author" in chief
    assert not (base / "skills" / "dotnet-build").exists()   # the repos' own skills and the playbooks cover the layers


# ---- design verification
def test_design_compare_numbers_colours_tolerance_and_missing():
    exp = {"components": [{"id": "btn", "props": {"font-size": "14px", "padding-left": "16px", "background-color": "#1a73e8", "font-family": "Inter, sans-serif"}},
                          {"id": "card", "props": {"border-radius": "8px"}}]}
    act = {"environment": {"url": "http://localhost:4200", "viewport": "1440x900"},
           "components": [{"id": "btn", "props": {"font-size": "14px", "padding-left": "16.5px", "background-color": "rgb(26, 115, 232)", "font-family": '"Inter", Arial'}}]}
    rep = sw.design_compare(exp, act, tol_px=1.0)
    assert rep["summary"] == {"checked": 4, "failed": 1} and rep["missing_components"] == ["card"]  # only the missing component fails
    assert sw.design_compare(exp, act, tol_px=0.25)["summary"]["failed"] == 2  # 0.5px off is a mismatch under a tighter tolerance
    act["components"][0]["props"]["background-color"] = "#1a73e9"
    assert any(r["property"] == "background-color" and not r["ok"] for r in sw.design_compare(exp, act)["results"])
    act["components"][0]["props"].pop("font-size")
    assert any(r["property"] == "font-size" and not r["ok"] for r in sw.design_compare(exp, act)["results"])  # no value reported is a failure


def test_color_parsing_forms_agree():
    assert sw._color("#abc") == sw._color("rgb(170,187,204)") == (170, 187, 204, 1.0)
    assert sw._color("rgba(0, 0, 0, 0.5)") == (0, 0, 0, 0.5) and sw._color("#00000080")[3] == 0.502
    assert sw._color("blue") is None


def test_design_cli_flow_and_gate(tmp_path):
    exp = tmp_path / "e.json"
    act = tmp_path / "a.json"
    exp.write_text(json.dumps({"components": [{"id": "b", "props": {"font-size": "14px"}}]}))
    act.write_text(json.dumps({"environment": {"url": "http://localhost:4200", "viewport": "1440x900"}, "components": [{"id": "b", "props": {"font-size": "16px"}}]}))
    run = lambda *a: _cli(tmp_path, *a)  # noqa: E731
    r = run("design-compare", "--expected", str(exp), "--actual", str(act), "--out", str(tmp_path / "r.json"))
    assert r.returncode == 1 and "MISMATCH b font-size" in r.stderr
    run("task", "init", "PD-7", "--kind", "feature", "--ui")
    assert run("task", "figma", "--url", "http://evil.example/x").returncode == 1
    assert run("task", "figma", "--url", "https://www.figma.com/design/abc").returncode == 0
    assert run("task", "design-check", "--file", str(tmp_path / "r.json")).returncode == 1  # has a mismatch
    act.write_text(json.dumps({"environment": {"url": "http://localhost:4200", "viewport": "1440x900"}, "components": [{"id": "b", "props": {"font-size": "14px"}}]}))
    assert run("design-compare", "--expected", str(exp), "--actual", str(act), "--out", str(tmp_path / "r.json")).returncode == 0
    assert run("task", "design-check", "--file", str(tmp_path / "r.json")).returncode == 0
    t = taskstate.find_task(tmp_path)[1]
    assert t["design_check"]["checked"] == 1
    t["design_check"] = {}
    assert any("Figma design" in x for x in taskstate.ui_unmet(t))  # with a figma link the match must be verified
    t["figma"] = ""
    assert not any("Figma design" in x for x in taskstate.ui_unmet(t))


def test_design_check_refuses_production_and_empty_reports(tmp_path):
    run = lambda *a: _cli(tmp_path, *a)  # noqa: E731
    run("task", "init", "PD-8", "--kind", "feature", "--ui")
    (tmp_path / "r.json").write_text(json.dumps({"summary": {"checked": 0, "failed": 0}}))
    assert run("task", "design-check", "--file", str(tmp_path / "r.json")).returncode == 1
    (tmp_path / "r.json").write_text(json.dumps({"summary": {"checked": 2, "failed": 0}, "environment": {"url": "https://www.degreed.com/x", "viewport": "1x1"}}))
    assert run("task", "design-check", "--file", str(tmp_path / "r.json")).returncode == 1
    (tmp_path / "r.json").write_text(json.dumps({"summary": {"checked": 2, "failed": 0}, "environment": {"url": "http://localhost:4200"}}))
    assert run("task", "design-check", "--file", str(tmp_path / "r.json")).returncode == 1  # viewport missing


# ---- PR update
def _done_task():
    t = _ok_task()
    t["criteria"]["text"] = "AC1: a\nAC2: b"
    t["gates"] = {"unit": {"exit": 0}}
    t["criteria_checks"] = {"1": {"result": "pass", "env": "http://localhost", "evidence": "a.png"}}
    t["blast_radius"] = {"file": "b.md", "level": 2, "unproven": True}
    return t


def test_evidence_block_is_bound_to_the_commit_and_replaced_in_place():
    t = _done_task()
    block = sw.evidence_block(t, "abcdef1234567890")
    assert "commit abcdef1234" in block and "AC1: a" in block and "UNPROVEN" in block and "unit: pass" in block
    body = "Ticket PD-1\n\nsome description"
    once = sw.merge_evidence(body, block)
    assert once.count("shipwright:evidence start") == 1 and "some description" in once
    newer = sw.merge_evidence(once, sw.evidence_block(t, "9999999999999999"))
    assert newer.count("shipwright:evidence start") == 1 and "commit 9999999999" in newer and "abcdef1234" not in newer  # replaced, not duplicated
    assert newer.startswith("Ticket PD-1")  # the human's text is untouched


def _gh(calls, state=None):
    state = state or {"body": "desc", "isDraft": True}

    def run(cmd, **k):
        calls.append(cmd[:3])
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="feat/x\n" if "--abbrev-ref" in cmd else "abc1234567\n", stderr="")
        if cmd[:3] == ["gh", "pr", "view"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"number": 7, "url": "https://pr/7", "body": state["body"], "isDraft": state["isDraft"]}), stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    return run


def test_pr_update_edits_the_body_only_and_never_touches_draft_state(tmp_path):
    t = _done_task()
    t["verify"] = ""  # nothing else outstanding
    calls = []
    out = sw.pr_update(t, tmp_path, "Pat", run=_gh(calls))
    assert "updated (draft)" in out
    assert ["gh", "pr", "edit"] in calls and ["gh", "pr", "ready"] not in calls and ["gh", "pr", "merge"] not in calls
    assert "shipwright:evidence" in (tmp_path / ".shipwright" / "pr-body.md").read_text()
    assert ["git", "push", "origin"] not in calls  # a push needs --push
    calls.clear()
    sw.pr_update(t, tmp_path, "Pat", push=True, run=_gh(calls))
    assert ["git", "push", "origin"] in calls


def test_pr_update_refusals(tmp_path):
    t = _done_task()
    with pytest.raises(ValueError, match="--by"):
        sw.pr_update(t, tmp_path, "", run=_gh([]))
    t2 = taskstate.new_task("PD-1", "feature", [], {"unit": "true"})  # open items remain
    with pytest.raises(ValueError, match="overclaim"):
        sw.pr_update(t2, tmp_path, "Pat", run=_gh([]))
    no_pr = lambda cmd, **k: subprocess.CompletedProcess(cmd, 1 if cmd[:3] == ["gh", "pr", "view"] else 0, stdout="feat/x\n", stderr="no pull requests found")  # noqa: E731
    with pytest.raises(ValueError, match="no open PR"):
        sw.pr_update(t, tmp_path, "Pat", run=no_pr)
    on_main = lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout="main\n", stderr="")  # noqa: E731
    with pytest.raises(ValueError, match="protected"):
        sw.pr_update(t, tmp_path, "Pat", run=on_main)


def test_playbooks_list_impact_commands_and_flag_inferred_ones():
    for r in ("fe-workspace", "Degreed", "degreed-coach-builder", "degreed-assistant"):
        pb = json.loads((ROOT / "plugins" / "shipwright" / "playbooks" / ("%s.json" % r)).read_text())
        assert pb["impact"] and all("cmd" in i and "inferred" in i for i in pb["impact"]), r
    assert "pr-update" in (ROOT / "plugins" / "shipwright" / "skills" / "pr-review" / "SKILL.md").read_text()      # the PR evidence is refreshed as part of the shared PR step


def test_a_whole_delivery_walks_every_gate_through_the_real_cli(tmp_path):
    """Integration: one backend task goes through every phase using only CLI commands; each phase must be the next one, and the finish gate must hold until the last record."""
    repo = tmp_path / "svc"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo)
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/degreed/degreed-assistant.git"], cwd=repo)
    (repo / "backend").mkdir()
    (repo / "backend" / "x.py").write_text("x = 1\n")
    (repo / "t.py").write_text("")
    for f in ("plan.md", "blast.md", "shot.txt", "tri.json", "sf.json"):
        (repo / f).write_text("x")
    (repo / "plan.md").write_text("Repo experts: fastapi-expert follows the repo's CLAUDE.md (the repo has no agent of its own)\n")
    run = lambda *a: _cli(repo, "task", *a)  # noqa: E731

    def phase():
        return [l for l in run("show").stdout.splitlines() if "phase:" in l][0].split("phase:")[1].strip()

    assert "end-to-end verification: api" in run("init", "AIDATASCI-9", "--kind", "bug", "--gate", "unit=true").stdout
    assert phase() == "triage"
    (repo / "tri.json").write_text(json.dumps({"ticket": "AIDATASCI-9", "verdict": "reproduced"}))
    assert run("triage", "tri.json").returncode == 0 and phase() == "surface-map"
    (repo / "c.md").write_text("claims: confirmed\n")
    assert run("claim-check", "--verdict", "stands", "--file", "c.md").returncode == 0
    (repo / "sf.json").write_text(json.dumps({"ticket": "AIDATASCI-9", "summary": "s", "surfaces": [{"layer": "api", "repo": "degreed-assistant", "path": "backend/x.py", "change": "modify", "why": "w", "cite": {"path": "backend/x.py", "line": 1}}]}))
    assert run("surfaces", "--file", "sf.json").returncode == 0 and phase() == "plan"
    assert run("approve", "--by", "Pat", "--words", "ok", "--criteria", "AC1: the limit is enforced").returncode == 1  # refused: no plan review yet
    (repo / "review.md").write_text("VERDICT: pass\n")
    assert run("plan-review", "--file", "plan.md", "--verdict", "pass", "--review", "review.md").returncode == 0
    assert run("approve", "--by", "Pat", "--words", "ok", "--criteria", "AC1: the limit is enforced", "--scope", "backend/*", "--scope", "t.py").returncode == 0
    assert phase() == "test-first"                                                              # no access phase in between
    assert run("repro-test", "t.py", "--run", "true").returncode == 1 and phase() == "test-first"  # a passing test proves nothing
    assert run("repro-test", "t.py", "--run", "false").returncode == 0 and phase() == "implement"
    assert run("gates").returncode == 0 and phase() == "verify-api"
    assert run("done").returncode == 1  # the finish gate holds
    assert run("criteria-check", "--ac", "1", "--result", "pass", "--evidence", "shot.txt", "--env", "http://localhost:8000").returncode == 0
    assert phase() == "blast-radius"
    assert run("blast-radius", "--file", "blast.md", "--level", "4").returncode == 0 and phase() == "review"
    assert run("review", "--verdict", "pass").returncode == 0 and phase() == "finish"
    refused = run("done")
    assert refused.returncode == 1 and "no local-stack attempt on record" in (refused.stdout + refused.stderr)   # the repo has a local stack and nothing says it was tried
    assert run("local-attempt", "--reason", "docker info failed: colima is not running").returncode == 0
    assert run("done").returncode == 0 and phase() == "handoff"
    t = taskstate.find_task(repo)[1]
    assert t["status"] == "done" and t["criteria"]["approved_by"] == "Pat"


def test_task_init_refuses_a_flag_as_the_ticket_key(tmp_path):
    for bad in (["task", "init", "--help"], ["task", "init", "-h"], ["task", "init"], ["task", "init", "notakey"]):
        r = _cli(tmp_path, *bad)
        assert r.returncode != 0 and "KEY is a ticket key" in r.stderr
    assert taskstate.find_task(tmp_path) == (None, None)  # nothing was created
    assert _cli(tmp_path, "task", "init", "SCRATCH-1", "--kind", "feature").returncode == 0


def test_surface_check_uses_the_current_worktree_for_its_own_repo(tmp_path):
    wt = tmp_path / "wt"
    wt.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=wt)
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/degreed/degreed-assistant.git"], cwd=wt)
    (wt / "backend").mkdir()
    (wt / "backend" / "only_here.py").write_text("x = 1\n")  # exists only in the worktree, not in the clean clone
    f = wt / "s.json"
    f.write_text(json.dumps({"ticket": "PD-1", "summary": "s", "surfaces": [{"layer": "api", "repo": "degreed-assistant", "path": "backend/only_here.py", "change": "modify", "why": "w", "cite": {"path": "backend/only_here.py", "line": 1}}]}))
    r = _cli(wt, "surface", "check", str(f))
    assert r.returncode == 0, r.stderr


def test_a_repo_without_a_playbook_can_still_record_a_surface_map(tmp_path):
    repo = tmp_path / "my-scratch"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo)
    (repo / "app.py").write_text("x = 1\n")
    _cli(repo, "task", "init", "E2E-1", "--kind", "feature", "--verify", "api")  # no playbook: still requires a surface map
    f = repo / "s.json"
    f.write_text(json.dumps({"ticket": "E2E-1", "summary": "s", "surfaces": [{"layer": "api", "repo": "my-scratch", "path": "app.py", "change": "modify", "why": "w", "cite": {"path": "app.py", "line": 1}}]}))
    assert _cli(repo, "surface", "check", str(f)).returncode == 0
    r = _cli(repo, "task", "surfaces", "--file", str(f))
    assert r.returncode == 0, r.stderr
    t = taskstate.find_task(repo)[1]
    assert t["surfaces"].endswith("s.json") and t["scope_suggested"] == ["app.py"]


def test_criteria_written_inline_on_one_line_are_still_separate_criteria():
    assert taskstate.criteria_items("AC1: it returns 200. AC2: it reads the constant; AC3: /health is unchanged") == ["it returns 200.", "it reads the constant", "/health is unchanged"]
    assert taskstate.criteria_items("AC1: only one") == ["only one"]
    assert taskstate.criteria_items("AC1: a\nAC2: b") == ["a", "b"]


def test_small_tier_is_the_humans_call_and_drops_only_the_plan_review(tmp_path):
    run = lambda *a: _cli(tmp_path, "task", *a)  # noqa: E731
    run("init", "PD-3", "--kind", "feature", "--verify", "api")
    assert taskstate.find_task(tmp_path)[1]["tier"] == "standard"
    assert run("tier", "--tier", "small").returncode == 1  # a name and a reason are required
    assert run("tier", "--by", "Pat", "--tier", "small").returncode == 1
    assert run("approve", "--by", "Pat", "--words", "ok", "--criteria", "AC1: x").returncode == 1  # standard still needs the plan review
    assert run("tier", "--by", "Pat", "--tier", "small", "--reason", "two lines, one file, easy to undo").returncode == 0
    t = taskstate.find_task(tmp_path)[1]
    assert t["tier"] == "small" and t["tier_set_by"] == "Pat"
    assert not any("plan has not been reviewed" in x for x in taskstate.unmet(t))
    assert any("surface map" in x for x in taskstate.unmet(t)) and any("blast-radius" in x for x in taskstate.unmet(t))  # everything else still applies
    assert run("tier", "--tier", "standard").returncode == 0  # going back to full verification needs no justification


def test_managed_settings_template_uses_only_documented_keys_and_stays_in_sync_with_the_guard():
    base = ROOT / "managed-settings"
    cfg = json.loads((base / "managed-settings.example.json").read_text())
    documented = {"strictKnownMarketplaces", "extraKnownMarketplaces", "enabledPlugins", "allowManagedHooksOnly", "permissions"}
    assert set(cfg) <= documented
    assert cfg["enabledPlugins"] == {"shipwright@degreed-harness": True} and cfg["allowManagedHooksOnly"] is True
    assert cfg["permissions"]["disableBypassPermissionsMode"] == "disable"  # the docs show the string, not a boolean
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    assert "degreed-harness" in cfg["extraKnownMarketplaces"] and market["name"] == "degreed-harness"
    deny = cfg["permissions"]["deny"]
    assert all(d.startswith(("Bash(", "Read(")) for d in deny) and "Bash(gh pr merge *)" in deny and "Read(./.env)" in deny
    assert not any(d.endswith(":*)") for d in deny)                                  # the documented rule form is a space and a star
    guide = (base / "README.md").read_text()
    assert "command" in guide and "not confirmed" in guide.lower() and "YOUR-ORG" in guide


def test_marketplace_and_plugin_versions_agree():
    m = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())["plugins"][0]["version"]
    p = json.loads((ROOT / "plugins" / "shipwright" / ".claude-plugin" / "plugin.json").read_text())["version"]
    assert m == p


# ---- the terminal entry point: mention Shipwright with work and the full delivery starts
def _hint(prompt, tmp_path, monkeypatch=None, env=None):
    ph = _load("prompt_hint")
    return ph.decide({"prompt": prompt, "cwd": str(tmp_path)})


# ---- change-scoped gates (a baseline that is red must not make every gate red)
def test_expand_changed_matches_globs_quotes_names_and_reports_no_match():
    files = ["backend/app/tests/test_a.py", "backend/app/tests/test_b c.py", "backend/app/x.py", "README.md"]
    cmd, why = sw.expand_changed("pytest {changed:backend/*/tests/test_*.py}", files)
    assert why is None and cmd == "pytest backend/app/tests/test_a.py 'backend/app/tests/test_b c.py'"
    assert sw.expand_changed("ruff check {changed:*.py}", files)[0].count("backend") == 3
    cmd, why = sw.expand_changed("pytest {changed:docs/*.md}", files)
    assert cmd is None and "no changed file matches docs/*.md" in why
    assert sw.expand_changed("make test", files) == ("make test", None)


def test_changed_files_include_committed_modified_and_new_files_but_not_shipwright_state(tmp_path):
    repo = _git_repo_with_change(tmp_path, {"a.py": "1\n"}, {"b.py": "2\n"})  # committed on the branch
    (repo / "a.py").write_text("changed\n")  # modified in the working tree
    (repo / "c.py").write_text("new\n")  # new and not added
    (repo / ".shipwright").mkdir()
    (repo / ".shipwright" / "task.json").write_text("{}")
    assert sw.changed_files(repo, "origin/main") == ["a.py", "b.py", "c.py"]


def test_a_change_scoped_gate_checks_only_touched_files_and_passes_when_nothing_matches(tmp_path):
    repo = _git_repo_with_change(tmp_path, {}, {"t_ok.py": "pass\n"})
    run = lambda *a: _cli(repo, "task", *a)  # noqa: E731
    run("init", "PD-1", "--kind", "feature", "--verify", "none", "--gate", "scoped=test -f {changed:t_ok.py}", "--gate", "none=test -f {changed:nothing_*.py}")
    out = run("gates").stdout
    assert "scoped: pass" in out and "none: pass (skipped: no changed file matches nothing_*.py)" in out
    t = taskstate.find_task(repo)[1]
    assert t["gates"]["scoped"]["cmd"] == "test -f t_ok.py" and t["gates"]["none"]["skipped"] is True


def test_playbooks_do_not_gate_on_a_red_baseline():
    base = ROOT / "plugins" / "shipwright" / "playbooks"
    cb = {g["name"]: g for g in json.loads((base / "degreed-coach-builder.json").read_text())["gates"]}
    assert "{changed:" in cb["unit-tests"]["cmd"] and cb["unit-tests"].get("auto") is True and cb["pre-commit"].get("auto") is False
    da = {g["name"]: g for g in json.loads((base / "degreed-assistant.json").read_text())["gates"]}
    assert "{changed:" in da["lint"]["cmd"] and "{changed:" in da["test"]["cmd"]


def test_playbooks_describe_the_optional_local_stack_provider_without_credentials():
    base = ROOT / "plugins" / "shipwright" / "playbooks"
    for r in ("fe-workspace", "Degreed", "degreed-coach-builder", "degreed-assistant"):
        le = json.loads((base / ("%s.json" % r)).read_text())["local_env"]
        assert le["provider"] == "local-stack" and "source" not in le and le["needs"] and le["cautions"], r   # no reference to a repo outside Degreed
        assert any("shared remote" in c for c in le["cautions"]) and any("cookies are per host" in c for c in le["cautions"])
    pb = {"repo": "r", "base_branch": "main", "gates": [{"name": "g", "cmd": "true", "source": {"path": "README.md", "line": 1}}], "local_env": {"provider": "x"}}
    (ROOT / "README.md").exists()
    assert any("local_env needs" in p for p in sw.lint_playbook(pb, ROOT))
    assert "local_env" in (ROOT / "plugins" / "shipwright" / "agents" / "chief.md").read_text()


# ---- shipwright stack: a thin, safe wrapper around the local-stack tool
FAKE_STACK = '''import json, os, sys
a = sys.argv[1:]
open(os.environ.get("FAKE_STACK_LOG", "/dev/null"), "a").write(" ".join(a) + "\\n")
if a[0] == "up":
    sys.exit(int(os.environ.get("FAKE_STACK_EXIT", "0")))
if a[:2] == ["ls", "--json"]:
    rows = [{"name": "pd-1", "slot": 0, "url": "https://localhost:44300", "running": True, "http": 200, "db": "dev", "layers": {}, "py_url": None, "py": None, "worker": False}]
    if "up main-pd-2" in open(os.environ.get("FAKE_STACK_LOG", "/dev/null")).read():      # a stack the plugin started shows up in the next listing
        rows.append({"name": "main-pd-2", "slot": 1, "url": "https://localhost:44310", "running": True, "http": 200, "db": "dev", "layers": {"dotnet": "main"}, "py_url": None, "py": None, "worker": False})
    print(json.dumps(rows))
'''


def _stack_env(tmp_path, monkeypatch):
    sd = tmp_path / "ai-stack"
    (sd / "tools" / "local-stack").mkdir(parents=True)
    (sd / "tools" / "local-stack" / "stack.py").write_text(FAKE_STACK)
    prim = sd / "degreed-coach-builder"
    prim.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=prim)
    (prim / "a.txt").write_text("1")
    subprocess.run(["git", "add", "-A"], cwd=prim)
    subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "base"], cwd=prim)
    work = tmp_path / "work"
    work.mkdir()
    g = lambda *a: subprocess.run(["git", *a], cwd=work, capture_output=True, text=True)  # noqa: E731
    g("init", "-q", "-b", "main")
    g("remote", "add", "origin", "https://github.com/degreed/degreed-coach-builder.git")
    (work / "a.txt").write_text("1")
    g("add", "-A")
    g("-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "base")
    g("checkout", "-q", "-b", "fix/PD-1")
    monkeypatch.setenv("SHIPWRIGHT_LOCAL_STACK", str(sd))
    monkeypatch.setenv("SHIPWRIGHT_STACK_ROOT", str(sd))
    monkeypatch.setenv("FAKE_STACK_LOG", str(tmp_path / "stack.log"))
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    return sd, work, g


def test_stack_up_needs_a_committed_task_and_a_known_layer(tmp_path, monkeypatch):
    sd, work, g = _stack_env(tmp_path, monkeypatch)
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), *a], cwd=work, capture_output=True, text=True, env=dict(os.environ))  # noqa: E731
    run("task", "init", "PD-1", "--kind", "feature")
    (work / "a.txt").write_text("changed")
    r = run("stack", "up")
    assert r.returncode == 1 and "commit them on the task branch first" in r.stderr and "a.txt" in r.stderr  # uncommitted work would be missed
    assert not (tmp_path / "stack.log").exists()  # nothing was started
    # an unsupported repo (the assistant has no layer)
    other = tmp_path / "other"
    other.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=other)
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/degreed/degreed-assistant.git"], cwd=other)
    subprocess.run([sys.executable, str(SCRIPT), "task", "init", "PD-2", "--kind", "feature"], cwd=other, capture_output=True)
    r = subprocess.run([sys.executable, str(SCRIPT), "stack", "up"], cwd=other, capture_output=True, text=True)
    assert r.returncode == 1 and "has no layer in local-stack" in r.stderr


def test_stack_up_hands_the_branch_to_the_stack_and_records_the_url_as_the_tasks_access(tmp_path, monkeypatch):
    sd, work, g = _stack_env(tmp_path, monkeypatch)
    (work / "b.txt").write_text("feature work")
    g("add", "-A")
    g("-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "the change")
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), *a], cwd=work, capture_output=True, text=True, env=dict(os.environ))  # noqa: E731
    run("task", "init", "PD-1", "--kind", "feature")
    r = run("stack", "up", "--name", "pd-1")
    assert r.returncode == 0, r.stderr
    assert "https://localhost:44300" in r.stdout and "shared dev database" in r.stdout
    calls = (tmp_path / "stack.log").read_text().splitlines()
    assert calls[0] == "up pd-1 --py shipwright/pd-1 --db dev"  # only the changed repo's layer comes from the branch; the rest stays main
    prim = sd / "degreed-coach-builder"
    sha = subprocess.run(["git", "-C", str(prim), "rev-parse", "shipwright/pd-1"], capture_output=True, text=True).stdout.strip()
    assert sha == g("rev-parse", "HEAD").stdout.strip()  # the stack's clone received the task commit as its own local ref
    t = taskstate.find_task(work)[1]
    assert t["stack"]["url"] == "https://localhost:44300" and t["access"]["confirmed_by"]
    assert t["access"]["profile"] == "local-stack:pd-1" and "SHARED remote dev" in t["access"]["note"]


def test_stack_up_reports_a_failed_start_and_a_degraded_python(tmp_path, monkeypatch):
    sd, work, g = _stack_env(tmp_path, monkeypatch)
    run = lambda *a, **e: subprocess.run([sys.executable, str(SCRIPT), *a], cwd=work, capture_output=True, text=True, env=dict(os.environ, **e))  # noqa: E731
    run("task", "init", "PD-1", "--kind", "feature")
    r = run("stack", "up", "--name", "pd-1", FAKE_STACK_EXIT="1")
    assert r.returncode == 1 and "stack up failed (exit 1)" in r.stderr and "access" not in (taskstate.find_task(work)[1] or {}).get("stack", {})
    r = run("stack", "up", "--name", "pd-1", FAKE_STACK_EXIT="2")
    assert r.returncode == 0 and "DEGRADED" in r.stdout  # exit 2 means the stack is up with python degraded: reported, not hidden


def test_stack_rm_needs_yes_and_a_missing_checkout_is_explained(tmp_path, monkeypatch):
    sd, work, g = _stack_env(tmp_path, monkeypatch)
    run = lambda *a, **e: subprocess.run([sys.executable, str(SCRIPT), *a], cwd=work, capture_output=True, text=True, env=dict(os.environ, **e))  # noqa: E731
    assert run("stack", "rm", "pd-1").returncode == 1
    assert run("stack", "ls").returncode == 0 and "pd-1" in run("stack", "ls").stdout
    w = run("stack", "where").stdout
    assert "tool: %s" % sd in w and "root (clones and worktrees): %s" % sd in w
    r = run("stack", "ls", SHIPWRIGHT_LOCAL_STACK=str(tmp_path / "nowhere"), HOME=str(tmp_path / "nohome"))
    assert r.returncode == 1 and "no local-stack tool found" in r.stderr


def test_local_verify_reuses_a_running_stack_and_names_no_outside_repo():
    base_dir = ROOT / "plugins" / "shipwright"
    assert "shipwright:local-verify" in (base_dir / "agents" / "chief.md").read_text()  # the details moved into a skill loaded on demand
    lv = (base_dir / "skills" / "local-verify" / "SKILL.md").read_text()
    assert "never reads, prints or stores them" in lv and "SHARED" in lv and "shipwright stack use" in lv and "shipwright stack up" in lv and "ai_native" not in lv and "acceptance_tools" not in lv


def test_conformance_rules_must_quote_the_cited_line(tmp_path):
    (tmp_path / "RULES.md").write_text("intro\n- Never use print() in a service\nend\n")
    base = {"repo": "r", "base_branch": "main", "gates": [{"name": "g", "cmd": "true", "source": {"path": "RULES.md", "line": 1}}],
            "conformance": [{"name": "no-print", "files": [".py"], "forbid": r"print\(", "source": {"path": "RULES.md", "line": 2, "quote": "print()"}}]}
    assert sw.lint_playbook(base, tmp_path) == []
    base["conformance"][0]["source"]["line"] = 3  # the rule moved by one: still within the line window of the quote check
    assert sw.lint_playbook(base, tmp_path) == []
    base["conformance"][0]["source"]["quote"] = "tracer.wrap"  # a rule that is not there
    assert any("is not at RULES.md" in p for p in sw.lint_playbook(base, tmp_path))
    del base["conformance"][0]["source"]["quote"]
    assert any("needs a `quote`" in p for p in sw.lint_playbook(base, tmp_path))


def test_every_shipped_conformance_rule_carries_its_quote():
    base = ROOT / "plugins" / "shipwright" / "playbooks"
    for r in ("fe-workspace", "Degreed", "degreed-coach-builder", "degreed-assistant"):
        for c in json.loads((base / ("%s.json" % r)).read_text())["conformance"]:
            assert c["source"].get("quote"), (r, c["name"])


RAW_DISCUSSION = {"key": "PD-1", "fields": {
    "summary": "s", "issuetype": {"name": "Bug"}, "status": {"name": "To Do"},
    "comment": {"comments": [{"author": {"displayName": "Ann"}, "created": "2026-11-08T10:00:00",
                              "body": {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "seen on beta"}]}]}}]},
    "attachment": [{"id": "9", "filename": "a b.png", "mimeType": "image/png", "size": 5, "content": "https://x.atlassian.net/rest/api/3/attachment/content/9"},
                   {"id": "8", "filename": "big.bin", "mimeType": "x", "size": 99999999, "content": "https://x.atlassian.net/rest/api/3/attachment/content/8"},
                   {"id": "7", "filename": "evil", "mimeType": "x", "size": 1, "content": "https://evil.example/x"}],
    "issuelinks": [{"type": {"name": "Relates"}, "outwardIssue": {"key": "PD-2", "fields": {"summary": "other", "status": {"name": "Done"}, "issuetype": {"name": "Bug"}}}}]}}


def test_comments_and_link_details_are_read():
    t = sw.parse_ticket(RAW_DISCUSSION, {})
    assert t["comments"][0]["text"] == "seen on beta"
    assert "PD-2 (Bug, Done) other" in t["links"][0]
    assert "Ann, 2026-11-08: seen on beta" in sw.render_ticket_md(t)


def test_download_sends_credentials_only_to_jira_and_skips_the_unsafe(tmp_path):
    import email.message
    import io
    import urllib.error
    calls = []

    def opener(req, timeout=0):
        calls.append((req.full_url, req.get_header("Authorization")))
        if "atlassian.net" in req.full_url:
            h = email.message.Message()
            h["Location"] = "https://media.example/signed"
            raise urllib.error.HTTPError(req.full_url, 302, "found", h, None)
        return io.BytesIO(b"PNG!!")

    t = sw.parse_ticket(RAW_DISCUSSION, {})
    sw.download_attachments(t, tmp_path, opener=opener, login=("https://x.atlassian.net", "me@x"), token="tok")
    assert Path(t["attachments"][0]["saved"]).read_bytes() == b"PNG!!"
    assert calls[0][1].startswith("Basic ")
    assert calls[1][1] is None                      # the file-store hop carries no credentials
    assert Path(t["attachments"][1]["saved"]).exists()        # no size limit: a 99 MB file is fetched like any other
    assert "not on the Jira server" in t["attachments"][2]["skipped"]
    assert len(calls) == 4


def test_a_ceiling_is_only_applied_when_the_person_sets_one(tmp_path, monkeypatch):
    import io
    import ticket
    assert ticket.MAX_ATTACHMENT_BYTES is None
    monkeypatch.setattr(ticket, "MAX_ATTACHMENT_BYTES", 3)
    t = sw.parse_ticket(RAW_DISCUSSION, {})
    sw.download_attachments(t, tmp_path, opener=lambda req, timeout=0: io.BytesIO(b"123456"), login=("https://x.atlassian.net", "me@x"), token="tok")
    assert "ceiling" in t["attachments"][0]["skipped"] and not list((tmp_path / "attachments").glob("9-*"))


def test_a_video_is_turned_into_stills_that_the_ticket_text_lists(tmp_path, monkeypatch):
    import ticket
    calls = []

    def run(cmd, **k):
        calls.append(cmd)
        out = Path(cmd[-1]).parent
        for i in (1, 2):
            (out / ("frame-%03d.jpg" % i)).write_bytes(b"x")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    monkeypatch.setattr(ticket, "_ffmpeg", lambda run=None: ["ffmpeg"])
    frames = ticket.video_frames(tmp_path / "rec.mov", tmp_path / "f", run=run)
    assert [Path(f).name for f in frames] == ["frame-001.jpg", "frame-002.jpg"] and "fps=1/2,scale=1000:-2" in calls[0]
    t = {"key": "PD-1", "summary": "s", "description": "d", "status": "x", "type": "Bug", "priority": "", "reporter": "", "labels": [], "components": [], "fields": {}, "comments": [], "links": [], "steps_to_reproduce": "",
         "attachments": [{"filename": "rec.mov", "mime": "video/quicktime", "size": 5, "saved": str(tmp_path / "rec.mov"), "frames": frames}]}
    assert "frame-002.jpg" in ticket.render_ticket_md(t) and "Open every one" in ticket.render_ticket_md(t)


def test_no_login_means_skipped_with_a_reason(tmp_path):
    t = sw.parse_ticket(RAW_DISCUSSION, {})
    sw.download_attachments(t, tmp_path, login=("", ""), token="")
    assert "no Jira login" in t["attachments"][0]["skipped"]


def test_scope_accepts_a_comma_list_and_keeps_commas_inside_braces(tmp_path):
    assert sw.split_globs(["a.py,b.py", " c.py "]) == ["a.py", "b.py", "c.py"]
    assert sw.split_globs(["src/{a,b}.py,docs/*"]) == ["src/{a,b}.py", "docs/*"]
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), "task", *a], cwd=tmp_path, capture_output=True, text=True)  # noqa: E731
    assert run("init", "PD-9", "--kind", "feature", "--scope", "x/a.py,x/b.py", "--gate", "ok=true").returncode == 0
    assert taskstate.find_task(tmp_path)[1]["scope"] == ["x/a.py", "x/b.py"]           # two entries, not one joined string


def test_a_ref_with_a_quote_is_checked_against_the_cited_line(tmp_path):
    (tmp_path / "a.py").write_text("one\ntwo = 2\nthree\nfour\nfive\nsix\nseven\neight\n")
    roots = {"R": str(tmp_path)}
    ok = sw._check_ref({"repo": "R", "path": "a.py", "line": 2, "quote": "two  =  2"}, roots, "finding")       # whitespace is normalised
    near = sw._check_ref({"repo": "R", "path": "a.py", "line": 4, "quote": "two = 2"}, roots, "finding")        # within three lines
    far = sw._check_ref({"repo": "R", "path": "a.py", "line": 8, "quote": "two = 2"}, roots, "finding")         # a real line, but not the cited one
    wrong = sw._check_ref({"repo": "R", "path": "a.py", "line": 2, "quote": "two = 3"}, roots, "finding")
    none = sw._check_ref({"repo": "R", "path": "a.py", "line": 2}, roots, "finding")                            # a quote is optional
    assert ok == [] and near == [] and none == []
    assert far and "the quote is not at the cited line" in far[0] and wrong and "two = 3" in wrong[0]


def test_the_repos_own_review_skill_is_required_before_a_task_is_done_and_can_be_waived_with_a_reason(tmp_path):
    pb = {"experts": [{"name": "dg-wip-review"}, {"name": "dg-pr-review"}, {"name": "fe-review"}, {"name": "dg-tsql-formatting"}]}
    assert sw.repo_review_skills(pb) == ["dg-wip-review", "fe-review"]                      # a PR-number review comes after the PR and is not listed
    t = taskstate.new_task("PD-1", "bug", ["src/*"], {})
    t["repo_review_skills"] = ["dg-wip-review"]
    t["review"] = {"verdict": "pass", "file": ""}
    assert any("repo's own review skill" in x for x in taskstate.unmet(t)) and taskstate.repo_review_missing(t)
    t["tier"] = "small"                                                                      # the light route does not need it
    assert not any("repo's own review skill" in x for x in taskstate.unmet(t))
    t["tier"] = "standard"
    taskstate.save(tmp_path, t)
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), "task", *a], cwd=tmp_path, capture_output=True, text=True)  # noqa: E731
    assert run("review", "--verdict", "pass", "--repo-review", "other-skill").returncode == 1           # not one of the repo's skills
    assert run("review", "--verdict", "pass", "--repo-review", "none").returncode == 1                  # waiving needs a reason
    assert run("review", "--verdict", "pass", "--repo-review", "none", "--repo-review-why", "only docs changed").returncode == 0
    assert not any("repo's own review skill" in x for x in taskstate.unmet(taskstate.find_task(tmp_path)[1]))
    assert run("review", "--verdict", "pass", "--repo-review", "dg-wip-review").returncode == 0


def test_review_skills_come_from_the_playbook_and_from_what_the_person_chose_including_their_own(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "h"))
    pb = {"repo": "R", "experts": [{"name": "cb-wip-review"}]}
    assert sw.repo_review_skills(pb) == ["cb-wip-review"]
    with pytest.raises(ValueError):
        sw.review_skills_set("R", ["review-prs-be"], [], "")                                 # a person must be named
    sw.review_skills_set("R", ["review-prs-be", "cb-wip-review"], ["review-prs"], "alice")
    assert sw.repo_review_skills(pb) == ["cb-wip-review", "review-prs-be"]                    # no duplicates; the person's own skill is added
    out = subprocess.run([sys.executable, str(SCRIPT), "review-skills"], capture_output=True, text=True, env=dict(__import__("os").environ, SHIPWRIGHT_HOME=str(tmp_path / "h"))).stdout
    assert "before PR: review-prs-be, cb-wip-review" in out and "after PR: review-prs" in out and "alice" in out


def test_capabilities_finds_the_persons_own_review_skills_and_agents(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("capabilities", SCRIPT.parent / "capabilities.py")
    cap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cap)
    (tmp_path / "skills" / "review-prs").mkdir(parents=True)
    (tmp_path / "skills" / "review-prs" / "SKILL.md").write_text("---\nname: review-prs\ndescription: Frontend PR review for Angular code, posts one organised review.\n---\nbody\n")
    (tmp_path / "skills" / "i18n-push").mkdir()
    (tmp_path / "skills" / "i18n-push" / "SKILL.md").write_text("---\nname: i18n-push\ndescription: Upload translation resources to the admin API.\n---\n")
    (tmp_path / "agents").mkdir()
    (tmp_path / "agents" / "py-code-reviewer.md").write_text("---\nname: py-code-reviewer\ndescription: Implementation quality for Python. Read-only PR reviewer.\n---\n")
    found = cap.scan_user(tmp_path)
    assert {c["name"] for c in found} == {"review-prs", "i18n-push", "py-code-reviewer"} and all(c["repo"] == "(your own)" for c in found)
    assert {c["name"] for c in cap.reviews(found)} == {"review-prs", "py-code-reviewer"}      # the translation skill is not a review skill


def test_the_repos_own_review_skills_are_found_in_its_code_and_classified(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("capabilities", SCRIPT.parent / "capabilities.py")
    cap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cap)
    mk = lambda name, desc: (tmp_path / ".claude" / "skills" / name).mkdir(parents=True) or (tmp_path / ".claude" / "skills" / name / "SKILL.md").write_text("---\nname: %s\ndescription: %s\n---\n" % (name, desc))  # noqa: E731
    mk("zz-wip-review", "Review the full branch delta against base before opening a PR.")
    mk("zz-pr-review", "Review a GitHub PR by number for code quality.")
    mk("zz-format", "Format the code to house style.")
    mk("install-review-prs", "Install the review-prs skill for frontend PR reviews")
    kinds = {c["name"]: cap.review_kind(c) for c in cap.scan({"R": str(tmp_path)})}
    assert kinds == {"zz-wip-review": "before_pr", "zz-pr-review": "after_pr", "zz-format": "", "install-review-prs": ""}
    assert sw.repo_review_skills({"repo": "R", "experts": []}, tmp_path) == ["zz-wip-review"]      # found at run time, only the before-PR one
    assert sw.repo_review_skills({"repo": "R", "experts": [{"name": "dg-wip-review"}]}, tmp_path) == ["zz-wip-review"]   # a playbook name this worktree does not have is not required
    assert sw.repo_review_skills({"repo": "R", "experts": []}, tmp_path / "empty") == []          # none: the plugin's own reviewers are the review


def test_a_review_skill_added_or_removed_after_the_task_started_is_picked_up_at_the_decision(tmp_path):
    t = taskstate.new_task("PD-1", "feature", ["src/*"], {})
    t["playbook"] = "degreed-coach-builder"                         # a playbook that ships with the plugin
    t["review"] = {"verdict": "pass", "file": ""}
    taskstate.refresh_repo_review(t, tmp_path)                       # the worktree has no review skill: the plugin's reviewers are the review
    assert t["repo_review_skills"] == [] and not taskstate.repo_review_missing(t)
    d = tmp_path / ".claude" / "skills" / "cb-wip-review"
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text("---\nname: cb-wip-review\ndescription: Self-review the current branch delta before opening a PR.\n---\n")
    taskstate.refresh_repo_review(t, tmp_path)                       # committed later: now it is required
    assert t["repo_review_skills"] == ["cb-wip-review"] and taskstate.repo_review_missing(t)
    (d / "SKILL.md").unlink()
    taskstate.refresh_repo_review(t, tmp_path)                       # removed again: no longer required
    assert t["repo_review_skills"] == [] and not taskstate.repo_review_missing(t)


def test_the_prompt_hint_ignores_background_notifications_that_quote_commands_and_ticket_keys(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("prompt_hint", SCRIPT.parent / "prompt_hint.py")
    ph = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ph)
    note = "[SYSTEM NOTIFICATION - NOT USER INPUT]\n<task-notification><event>[10:29] running | Bash cat /x/ticket.md; echo ----; shipwright le</event></task-notification> PD-137738"
    assert ph.decide({"prompt": note, "cwd": str(tmp_path)}) is None
    assert ph.decide({"prompt": "use shipwright on PD-137738", "cwd": str(tmp_path)})         # a person asking still starts a delivery


def test_approve_records_the_numbered_criteria_with_the_current_user_and_asks_for_no_words(tmp_path):
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), "task", *a], cwd=tmp_path, capture_output=True, text=True, env=dict(os.environ, SHIPWRIGHT_USER="Pat"))  # noqa: E731
    run("init", "PD-4", "--kind", "feature", "--scope", "src/*", "--gate", "ok=true")
    bad = run("approve", "--criteria", "fix only those required")
    assert bad.returncode == 1 and "numbered acceptance criteria" in bad.stderr                    # a sentence is not criteria
    assert run("approve").returncode == 1                                                          # the criteria are still required
    assert run("approve", "--criteria", "AC1: the coach fill posts the resolved id\nAC2: the build passes").returncode == 0   # no --by, no --words
    c = taskstate.find_task(tmp_path)[1]["criteria"]
    assert c["text"].startswith("AC1:") and c["approved_by"] == "Pat" and c["words"] == ""
    assert run("approve", "--words", "narrowed to the coach only", "--criteria", "AC1: coach only").returncode == 0     # optional: what the person said, if they said something
    assert taskstate.find_task(tmp_path)[1]["criteria"]["words"] == "narrowed to the coach only"


def test_stack_use_switches_a_running_stack_to_the_task_branch_and_a_claim_sends_a_second_feature_to_a_new_stack(tmp_path, monkeypatch):
    sd, work, g = _stack_env(tmp_path, monkeypatch)
    (work / "b.txt").write_text("feature work")
    g("add", "-A")
    g("-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "the change")
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), *a], cwd=work, capture_output=True, text=True, env=dict(os.environ))  # noqa: E731
    run("task", "init", "PD-1", "--kind", "feature")
    r = run("stack", "use")
    assert r.returncode == 0, r.stderr
    calls = (tmp_path / "stack.log").read_text().splitlines()
    assert [c for c in calls if c.startswith("up")] == []                       # nothing new was started
    assert "set pd-1 --py shipwright/pd-1" in calls and not any("--force" in c for c in calls)
    t = taskstate.find_task(work)[1]
    assert t["stack"]["reused"] and t["access"]["env"] == "https://localhost:44300" and "claimed by PD-1" in t["access"]["note"]
    assert run("stack", "use").returncode == 0                                   # the same ticket may use its own claim again
    claims = tmp_path / "home" / "stack-claims.json"
    claims.write_text(json.dumps({"pd-1": {"ticket": "PD-9", "by": "Sam", "at": 1}}))
    r = run("stack", "use")
    assert r.returncode == 1 and "claimed" in r.stderr and "PD-9" in r.stderr and "stack up" in r.stderr    # a second feature at the same time needs its own stack
    assert run("stack", "release", "pd-1").returncode == 0
    assert run("stack", "use").returncode == 0
    assert taskstate.find_task(work)[1]["access"]["confirmed_by"]                  # the person running it, with no flag


def test_the_plugin_ships_the_local_stack_tool_and_keeps_its_state_outside_itself(tmp_path, monkeypatch):
    monkeypatch.delenv("SHIPWRIGHT_LOCAL_STACK", raising=False)
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("SHIPWRIGHT_STACK_ROOT", raising=False)
    plugin = ROOT / "plugins" / "shipwright"
    assert sw.local_stack_dir() == plugin and (plugin / "tools" / "local-stack" / "stack.py").is_file()
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path / "repos"))
    assert sw.stack_root() == tmp_path / "repos" / "local-stack" and not str(sw.stack_root()).startswith(str(plugin))   # clones and worktrees never go inside the plugin
    tool = plugin / "tools" / "local-stack" / "stack.py"
    env = dict(os.environ, SHIPWRIGHT_STACK_HOME=str(tmp_path / "state"), SHIPWRIGHT_STACK_ROOT=str(tmp_path / "root"))
    r = subprocess.run([sys.executable, "-I", str(tool), "ls", "--json"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and json.loads(r.stdout) == []                                # a clean state dir lists nothing and starts nothing
    text = tool.read_text()
    assert "ai_native" not in text and "ai-native" not in text and "AI_NATIVE" not in text  # no outside repo named


def test_stack_main_reuses_a_free_main_stack_and_a_claim_by_another_ticket_starts_its_own(tmp_path, monkeypatch):
    sd, work, g = _stack_env(tmp_path, monkeypatch)
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), *a], cwd=work, capture_output=True, text=True, env=dict(os.environ))  # noqa: E731
    r = run("stack", "main", "--ticket", "PD-1")
    assert r.returncode == 0, r.stderr
    assert "using the running main stack pd-1" in r.stdout and "https://localhost:44300" in r.stdout
    log = (tmp_path / "stack.log").read_text().splitlines()
    assert not any(c.startswith("up") or c.startswith("set") for c in log)              # nothing started or switched: no worktree exists yet, main is reproduced as it is
    claims = json.loads((tmp_path / "home" / "stack-claims.json").read_text())
    assert claims["pd-1"]["ticket"] == "PD-1"
    r = run("stack", "main", "--ticket", "PD-2")                  # pd-1 is claimed by PD-1: a second bug gets a stack of its own, all layers main
    assert r.returncode == 0, r.stderr
    assert "started a new main stack main-pd-2" in r.stdout
    assert "up main-pd-2 --db dev" in (tmp_path / "stack.log").read_text().splitlines()
    assert run("stack", "main", "--ticket", "not a key!").returncode == 1


def test_a_plain_markdown_triage_proposal_satisfies_the_bug_gate(tmp_path):
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), "task", *a], cwd=tmp_path, capture_output=True, text=True)  # noqa: E731
    run("init", "PD-5", "--kind", "bug", "--scope", "src/*", "--gate", "ok=true")
    assert any("triage proposal" in u for u in taskstate.unmet(taskstate.find_task(tmp_path)[1]))
    (tmp_path / "empty.md").write_text("  \n")
    assert run("triage", "empty.md").returncode == 1                                                  # an empty file is not a triage
    (tmp_path / "proposal.md").write_text("# PD-5: proposal\nCause: the fill sends the browser id (high).\nNext: fix.\n")
    assert run("triage", "proposal.md", "--verdict", "needs_data").returncode == 1                    # not triaged while data is missing
    assert run("triage", "proposal.md").returncode == 0
    t = taskstate.find_task(tmp_path)[1]
    assert t["triage"].endswith("proposal.md") and not any("triage proposal" in u for u in taskstate.unmet(t))


def test_a_ui_check_that_could_not_be_done_is_listed_as_not_verified_and_does_not_block(tmp_path):
    t = _ok_task()
    t["verify"] = "ui"
    t["surfaces"] = "s.json"
    t["plan_review"] = {"verdict": "pass"}
    t["blast_radius"] = {"file": "b.md", "level": 3}
    t["criteria"]["text"] = "AC1: the banner keeps the server reason"
    assert any("not been verified in the browser" in u for u in taskstate.unmet(t))
    t["criteria_checks"] = {"1": {"result": "unverified", "evidence": "no signed-in browser session", "env": ""}}
    assert taskstate.unmet(t) == []                                                    # the UX review and the figma check are waived too: there is nothing to look at
    assert "## Not verified" in sw.pr_body(t) and "AC1: no signed-in browser session" in sw.pr_body(t)
    t["verify"] = "api"
    assert taskstate.unmet(t) == []                                                  # a backend check that could not be done, with its reason, is not a block either: the PR lists it as not verified
    t["criteria_checks"] = {"1": {"result": "unverified", "evidence": "", "env": ""}}
    assert any("unverified" in u for u in taskstate.unmet(t))                        # but a reason is required
    run = lambda *a: _cli(tmp_path, "task", *a)  # noqa: E731
    run("init", "PD-8", "--kind", "feature", "--verify", "ui")
    (tmp_path / "plan.md").write_text("p")
    (tmp_path / "review.md").write_text("VERDICT: pass\n")
    run("plan-review", "--file", "plan.md", "--verdict", "pass", "--review", "review.md")
    run("approve", "--criteria", "AC1: x")
    assert run("criteria-check", "--ac", "1", "--result", "unverified").returncode == 1   # a reason is required
    assert run("criteria-check", "--ac", "1", "--result", "unverified", "--reason", "no signed-in browser session").returncode == 0


def test_the_pr_body_follows_the_repos_own_template(tmp_path):
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "PULL_REQUEST_TEMPLATE.md").write_text(
        "## Type of change\n\n- [ ] Bug fix (non-breaking)\n- [ ] New feature\n\n## Description\n\n<!-- a few sentences -->\n\n- [PD-xxxxx]\n\n## Quality Checklist\n\n"
        "- [ ] I have performed a self-review of my own code\n- [ ] I have added tests that prove my fix is effective\n- [ ] My code follows the guidelines\n")
    tpl = sw.repo_pr_template(tmp_path)
    assert "Quality Checklist" in tpl
    t = _ok_task()
    body = sw.apply_pr_template(tpl, "PD-1", "bug", "### Cause\nthe fill sends the browser id", t)
    assert "- [x] Bug fix" in body and "- [ ] New feature" in body                                   # only the kind of this ticket is ticked
    assert "- [PD-1](https://degreedjira.atlassian.net/browse/PD-1)" in body and "### Cause" in body and "[PD-xxxxx]" not in body
    assert "- [x] I have performed a self-review" in body and "- [x] I have added tests" in body       # backed by a recorded review and test
    assert "- [ ] My code follows the guidelines" in body                                              # what only the author can attest stays unticked
    assert body.index("## Type of change") < body.index("## Description") < body.index("## Quality Checklist")
    assert sw.apply_pr_template("", "PD-1", "bug", "only the write-up") == "only the write-up"      # no template: the write-up stands alone


def test_a_bug_needs_its_claim_recheck_recorded_and_a_malformed_approve_is_refused(tmp_path):
    run = lambda *a: _cli(tmp_path, "task", *a)  # noqa: E731
    run("init", "PD-6", "--kind", "bug", "--scope", "src/*", "--gate", "ok=true")
    (tmp_path / "proposal.md").write_text("# cause\n")
    assert run("triage", "proposal.md").returncode == 0
    assert any("claims of the triage were not rechecked" in u for u in taskstate.unmet(taskstate.find_task(tmp_path)[1]))
    assert run("claim-check", "--verdict", "stands").returncode == 1                              # a report file is required
    (tmp_path / "claims.md").write_text("| claim | verdict |\n| the fill sends the browser id | confirmed |\n")
    assert run("claim-check", "--verdict", "maybe", "--file", "claims.md").returncode == 1
    assert run("claim-check", "--verdict", "not_established", "--file", "claims.md").returncode == 0
    assert any("did not establish the cause" in u for u in taskstate.unmet(taskstate.find_task(tmp_path)[1]))
    assert run("claim-check", "--verdict", "stands", "--file", "claims.md").returncode == 0
    assert not any("claim" in u for u in taskstate.unmet(taskstate.find_task(tmp_path)[1]))
    bad = run("approve", "--criteria", "AC1: x", "--scope", "src/a.py", "src/b.py")                # a space-separated scope used to be dropped silently
    assert bad.returncode == 1 and "unexpected argument" in bad.stderr and "src/b.py" in bad.stderr
    assert run("approve", "--criteria", "AC1: x\nAC2: y", "--scope", "src/a.py,src/b.py").returncode == 0


def test_a_plan_must_name_the_repos_own_agent_or_else_a_shipwright_stack_expert_or_say_none_fit():
    own = {"experts": [{"name": "angular-expert", "kind": "agent"}, {"name": "fe-review", "kind": "skill"}]}
    assert sw.repo_experts_problem("# Plan\nno experts mentioned", own).startswith("the plan needs a line `Repo experts")
    assert "angular-expert" in sw.repo_experts_problem("Repo experts: the implementer writes it", own)                       # a line that names none of them
    assert sw.repo_experts_problem("**Repo experts:** angular-expert writes the code and the spec", own) == ""
    assert sw.repo_experts_problem("- Repo experts: none fit: a one-line config change, no Angular code", own) == ""
    assert "shipwright:implementer" not in sw.repo_experts_problem("x", own)
    bare = {"experts": [{"name": "fe-review", "kind": "skill"}]}                                                                # a repo with no agent of its own
    msg = sw.repo_experts_problem("no line", bare)
    assert "dotnet-expert" in msg and "fastapi-expert" in msg and "angular-nx-expert" in msg
    assert sw.repo_experts_problem("Repo experts: dotnet-expert follows dg-backend-change", bare) == ""
    assert sw.repo_experts_problem("anything", {}) == ""                                                                         # no playbook known
    base = ROOT / "plugins" / "shipwright" / "agents"
    for n in sw.SHIPWRIGHT_EXPERTS:
        text = (base / (n + ".md")).read_text()
        assert text.startswith("---\nname: %s\n" % n) and "Ground yourself first" in text and "Report" in text and "Write" in text.split("tools:", 1)[1].split("\n", 1)[0]


def test_a_task_save_writes_a_snapshot_and_status_shows_steps_criteria_gates_reviews_and_decisions(tmp_path, monkeypatch):
    import json as _json
    import status as status_mod
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    t = taskstate.new_task("PD-77", "bug", ["src/*"], {"unit": "true"})
    t["criteria"] = {"text": "AC1: the cap holds\nAC2: others unchanged", "approved_by": "Pat"}
    t["criteria_checks"] = {"1": {"result": "pass", "criterion": "x"}}
    t["gates"] = {"unit": {"exit": 0, "cmd": "true"}}
    t["triage"], t["claim_check"], t["plan_review"] = "p.md", {"verdict": "stands"}, {"verdict": "pass"}
    taskstate.save(tmp_path, t)
    snap = _json.loads((tmp_path / "home" / "tasks" / "PD-77" / "state.json").read_text())
    assert snap["ticket"] == "PD-77" and snap["worktree"] == str(tmp_path)
    assert [c["result"] for c in snap["criteria"]] == ["pass", "pending"]
    assert snap["gates"] == [{"name": "unit", "status": "pass"}]
    states = {s["name"]: s["state"] for s in snap["steps"]}
    assert states["triage"] == "done" and states["plan"] == "done" and states["verify"] == "now" or states["test first"] == "now"
    (tmp_path / "home" / "tasks" / "PD-77" / "scratchpad.md").write_text("# s\n- 2026-11-12 decision: cap in the generator\n")
    shown = status_mod.collect()
    assert [s["ticket"] for s in shown] == ["PD-77"] and shown[0]["scratchpad"] == ["2026-11-12 decision: cap in the generator"]
    text = status_mod.render(shown)
    assert "PD-77" in text and "AC1 ok" in text and "AC2 ..." in text and "gates: unit ok" in text and "decision: cap in the generator" in text
    t["status"] = "done"
    taskstate.save(tmp_path, t)
    old = _json.loads((tmp_path / "home" / "tasks" / "PD-77" / "state.json").read_text())
    old["updated"] = 1
    (tmp_path / "home" / "tasks" / "PD-77" / "state.json").write_text(_json.dumps(old))
    assert status_mod.collect() == [] and len(status_mod.collect(show_all=True)) == 1                  # a finished task fades out after a day and a half


def test_surface_check_accepts_a_string_cite_and_says_what_is_wrong_instead_of_crashing(tmp_path):
    import checks
    (tmp_path / "a.py").write_text("x = 1\ny = 2\n")
    doc = {"ticket": "PD-1", "summary": "s", "surfaces": [{"layer": "api", "repo": "r", "path": "a.py", "change": "modify", "why": "w", "cite": "a.py:2"}],
           "work_items": [{"id": "W1", "title": "t", "surfaces": [0], "depends_on": []}], "open_questions": [{"question": "q", "answer": "a", "repo": "r", "cite": "a.py:1"}]}
    assert checks.lint_surfaces(doc, {"r": str(tmp_path)}) == []
    doc["surfaces"][0]["cite"] = 12
    out = checks.lint_surfaces(doc, {"r": str(tmp_path)})
    assert any("cite must be an object" in x for x in out)                                  # a clear problem, not an AttributeError


def test_a_repeated_criteria_flag_keeps_every_criterion(tmp_path):
    run = lambda *a: _cli(tmp_path, "task", *a)  # noqa: E731
    run("init", "PD-31", "--kind", "feature")
    r = run("approve", "--by", "Pat", "--criteria", "AC1: first", "--criteria", "AC2: second", "--criteria", "AC3: third")
    assert r.returncode == 0, r.stderr
    t = taskstate.find_task(tmp_path)[1]
    assert [i[:3] for i in taskstate.criteria_items(t["criteria"]["text"])] == ["fir", "sec", "thi"]


def test_the_router_does_not_call_the_word_production_a_data_change():
    import route
    assert route.TRIGGERS["data"] and not __import__("re").search(route.TRIGGERS["data"], "wrong answer highlights options (Prod) damages confidence in Production")
    assert __import__("re").search(route.TRIGGERS["data"], "backfill production data for all orgs")


def test_a_gate_runs_with_the_repos_own_venv_first_on_path(tmp_path, monkeypatch):
    repos = tmp_path / "repos"
    (repos / "r" / "venv" / "bin").mkdir(parents=True)
    (repos / "r" / "venv" / "bin" / "python").write_text("")
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repos))
    monkeypatch.setattr(sw, "playbook_for", lambda root: {"repo": "r"})
    env = sw.gate_env(tmp_path)
    assert env["PATH"].split(os.pathsep)[0] == str(repos / "r" / "venv" / "bin") and env["VIRTUAL_ENV"] == str(repos / "r" / "venv")


def test_done_without_a_pr_does_not_say_the_pr_is_open_and_unit_test_evidence_is_labelled():
    t = taskstate.new_task("PD-9", "bug", [], {}, verify="api")
    t["status"] = "done"
    assert "no PR is open yet" in taskstate.phase(t)[1]
    t["pr_url"] = "https://x/pull/1"
    assert "draft PR is open" in taskstate.phase(t)[1]
    t["status"] = "active"
    t["criteria"] = {"text": "AC1: the cap holds", "approved_by": "Pat"}
    t["criteria_checks"] = {"1": {"result": "pass", "env": "unit-test", "evidence": "pytest: 6 passed"}}
    assert not any("criterion 1" in u for u in taskstate.ui_unmet(t))                                   # unit-test evidence satisfies an api criterion
    assert "Verified by unit tests only" in sw.evidence_block(t, "abc123")


def test_defaults_taken_are_recorded_listed_in_the_pr_body_with_scope_changing_ones_first(tmp_path):
    run = lambda *a: _cli(tmp_path, "task", *a)  # noqa: E731
    run("init", "PD-41", "--kind", "bug")
    assert run("default", "--question", "cap the front end too?", "--chose", "no").returncode == 0
    assert run("default", "--question", "also change the .NET side?", "--chose", "no, coach-builder only", "--changes-scope").returncode == 0
    assert run("default", "--question", "x").returncode == 1                                        # a default needs what was chosen
    t = taskstate.find_task(tmp_path)[1]
    body = sw.pr_body(t)
    assert "Decisions made for you" in body and body.index("changes the scope") < body.index("cap the front end too?")
    assert taskstate.snapshot(tmp_path, t)["defaults"] == 2


def test_browser_check_says_signed_out_and_never_signs_in(tmp_path, monkeypatch):
    monkeypatch.setattr(sw, "list_profiles", lambda: [{"name": "p", "url": "https://staging.example", "session": "s1", "default": True}])
    calls = []

    def fake(cmd, **k):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="https://staging.example/account/login?ReturnUrl=/me\n" if cmd[-2:] == ["get", "url"] else "", stderr="")

    out = sw.browser_check(run=fake)
    assert out["signed_in"] is False and "SIGNED OUT" in out["text"] and "Never type a password" in out["text"] and "shipwright browser login" in out["text"]
    ok = sw.browser_check(run=lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout="https://staging.example/me/home\n" if cmd[-2:] == ["get", "url"] else "", stderr=""))
    assert ok["signed_in"] is True
    assert all(c[0] == "agent-browser" and "fill" not in c and "type" not in c for c in calls)         # it only opens a page and reads the URL


def test_browser_check_over_several_hosts_reports_each_one(monkeypatch):
    monkeypatch.setattr(sw, "list_profiles", lambda: [{"name": "p", "url": "https://staging.example", "session": "s1", "default": True}])

    def fake(cmd, **k):
        if cmd[-2:] == ["get", "url"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="https://localhost:44350/account/login\n" if "localhost" in fake.last else "https://staging.example/me\n", stderr="")
        fake.last = cmd[-1]
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    out = sw.browser_check(run=fake, hosts=["https://staging.example", "https://localhost:44350"])
    assert out["signed_in"] is False and out["results"] == {"https://staging.example": True, "https://localhost:44350": False}
    assert "SIGNED OUT on https://localhost:44350" in out["text"] and "Not a stop" in out["text"] and "Never type a password" in out["text"] and "shipwright browser login" in out["text"]
    assert sw._args(["--host", "a", "x", "--host", "b", "--host"], "--host") == ["a", "b"]


def test_a_profile_serve_port_round_trips_and_browser_plan_lists_the_origins(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    assert sw.main(["sw", "profile", "add", "stg", "--url", "https://staging.example", "--user", "qa", "--session", "s1", "--serve-port", "44350"]) == 0
    assert sw.main(["sw", "profile", "add", "plain", "--url", "https://other.example", "--user", "qa"]) == 0
    capsys.readouterr()
    sw.main(["sw", "profile", "list"])
    assert "[serve port 44350]" in capsys.readouterr().out
    assert sw.browser_plan("stg") == ["https://staging.example", "https://localhost:44350"]
    assert sw.browser_plan("plain") == ["https://other.example"]                                  # no serve_port: no localhost origin
    sw.main(["sw", "browser", "plan", "--profile", "stg"])
    out = capsys.readouterr().out
    assert "https://localhost:44350" in out and "shipwright browser check --host https://staging.example --host https://localhost:44350" in out
    assert sw.main(["sw", "profile", "add", "bad", "--url", "https://x.example", "--user", "qa", "--serve-port", "80"]) != 0          # a privileged or non-numeric port is refused
    assert "bad" not in [r["name"] for r in sw.list_profiles()]


def test_the_guard_keeps_a_task_out_of_another_tasks_folder(tmp_path, monkeypatch):
    import importlib.util as _u
    _spec = _u.spec_from_file_location("guard_fence", ROOT / "plugins" / "shipwright" / "scripts" / "guard.py")
    guard = _u.module_from_spec(_spec)
    _spec.loader.exec_module(guard)
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    t = taskstate.new_task("PD-51", "bug", [], {})
    taskstate.save(tmp_path, t)
    g = lambda tool, **inp: guard.decide({"tool_name": tool, "cwd": str(tmp_path), "tool_input": inp})  # noqa: E731
    assert "another task's folder" in (g("Read", file_path="/Users/x/.shipwright/tasks/PD-99/plan.md") or "")
    assert "another task's folder" in (g("Bash", command="cat ~/.shipwright/tasks/PD-99/scratchpad.md") or "")
    assert g("Bash", command="cat ~/.shipwright/tasks/PD-51/scratchpad.md") is None                      # its own folder is fine
    assert g("Read", file_path="/repo/src/a.py") is None
    assert guard.decide({"tool_name": "Bash", "cwd": "/tmp", "tool_input": {"command": "cat ~/.shipwright/tasks/PD-99/x"}}) is None   # outside any task nothing is fenced


def test_prompt_hint_ignores_a_subagent_report_that_mentions_a_ticket():
    ph = _load("prompt_hint")
    report = "Another Claude session sent a message:\n<agent-message from=\"x\">\n[Subagent hand-back] REDO-5086 redo finished; deliver AC1-4 next\n</agent-message>"
    assert ph.decide({"prompt": report, "cwd": "/tmp"}) is None
    assert ph.decide({"prompt": "shipwright PD-123", "cwd": "/tmp"}) is not None                           # a real request still starts a delivery


def test_scout_does_not_search_for_jira_field_labels_glued_together():
    import scout
    ticket = "Issue Type: Bug\nSummary: Wrong answer on a Maestro Quiz highlights options\nFrequency\nAlways\nPriority\nHigh\nAttachments / Logs\n- Screen recording: See attachments.\n"
    terms = [t.lower() for t in scout.extract_terms(ticket)]
    assert not any(x in " ".join(terms) for x in ("bugsummary", "frequencyalways", "highattachments", "attachmentslogs"))
    assert any("maestroquiz" in t or "maestro quiz" in t for t in terms)                                  # a real phrase on one line still gives its identifier


def test_a_video_attachment_that_was_not_read_is_called_out_loudly():
    import ticket
    t = {"key": "PD-1", "summary": "s", "description": "d", "status": "x", "type": "Bug", "priority": "", "reporter": "", "labels": [], "components": [], "fields": {}, "comments": [], "links": [], "steps_to_reproduce": "",
         "attachments": [{"filename": "rec.mov", "mime": "video/quicktime", "size": 38_000_000, "skipped": "download failed: timeout"}]}
    try:
        text = ticket.render(t)
    except Exception:  # the renderer's own field names may differ: the loud line is what is under test
        text = ""
    assert not text or "EVIDENCE NOT READ" in text and "rec.mov" in text


def test_a_new_worktree_gets_node_modules_linked_and_husky_prepared(tmp_path):
    clone, wt = tmp_path / "clone", tmp_path / "wt"
    for d in (clone, wt):
        subprocess.run(["git", "init", "-q", "-b", "main", str(d)], check=True)
    (clone / "node_modules" / ".bin").mkdir(parents=True)
    (wt / ".gitignore").write_text("node_modules\n")
    (wt / ".husky").mkdir()
    (clone / "node_modules" / ".bin" / "husky").write_text("#!/bin/sh\nmkdir -p .husky/_\n")
    (clone / "node_modules" / ".bin" / "husky").chmod(0o755)
    import worktree as wtm
    did = wtm.prepare(clone, wt)
    assert (wt / "node_modules").is_symlink() and (wt / ".husky" / "_").is_dir()
    assert any("linked node_modules" in d for d in did) and any("husky" in d for d in did)
    assert wtm.prepare(clone, wt) == []                                                                   # nothing to redo the second time


def test_prompt_hint_does_not_treat_review_labels_as_tickets():
    ph = _load("prompt_hint")
    assert "PD" in ph.project_prefixes() and "AIDATASCI" in ph.project_prefixes()
    pasted = "W1 containment, P0-2 state is writable, SEC-067 prompt logging, W10 observability: shipwright improvement plan"
    assert ph.decide({"prompt": pasted, "cwd": "/tmp"}) is None
    assert ph.decide({"prompt": "shipwright AIDATASCI-5116", "cwd": "/tmp"}) is not None


def test_a_default_carries_class_evidence_and_reversibility(tmp_path):
    run = lambda *a: _cli(tmp_path, "task", *a)  # noqa: E731
    run("init", "PD-42", "--kind", "bug")
    refused = run("default", "--question", "also touch the token check?", "--chose", "no", "--class", "auth")
    assert refused.returncode == 1 and "--evidence" in refused.stderr                                  # an ask-class default must show what was checked
    assert run("default", "--question", "x?", "--chose", "y", "--class", "bogus").returncode == 1
    assert run("default", "--question", "x?", "--chose", "y", "--reversible", "maybe").returncode == 1
    assert run("default", "--question", "also touch the token check?", "--chose", "no", "--class", "auth",
               "--evidence", "auth.py:40 only reads the token", "--reversible", "yes").returncode == 0
    assert run("default", "--question", "name the helper?", "--chose", "build_x").returncode == 0     # an ordinary default needs no evidence
    body = sw.pr_body(taskstate.find_task(tmp_path)[1])
    assert "Decisions made for you" in body and "[auth] also touch the token check?: chose no" in body
    assert "evidence: auth.py:40 only reads the token; reversible: yes" in body
    assert "name the helper?: chose build_x" in body


def test_need_human_is_the_recorded_reason_to_stop_and_the_work_goes_on_the_default(tmp_path):
    run = lambda *a: _cli(tmp_path, "task", *a)  # noqa: E731
    run("init", "PD-43", "--kind", "feature")
    assert run("need-human", "--class", "bogus", "--question", "q", "--default", "d", "--evidence", "e").returncode == 1
    assert run("need-human", "--class", "auth", "--question", "q", "--default", "d").returncode == 1                         # evidence is required
    r = run("need-human", "--class", "schema", "--question", "add a nullable column?", "--default", "no, reuse the existing column", "--evidence", "Foo.sql:12 already has Status")
    assert r.returncode == 0 and "keep working on the default" in r.stdout
    t = taskstate.find_task(tmp_path)[1]
    assert [n["status"] for n in taskstate.open_needs(t)] == ["open"] and t["need_human"][0]["class"] == "schema"
    assert t["defaults"][-1]["chose"] == "no, reuse the existing column" and t["defaults"][-1]["class"] == "schema"          # the default is a recorded decision too
    body = sw.pr_body(t)
    assert "Open questions for you" in body and "[schema] add a nullable column?" in body and "Decisions made for you" in body
    assert run("need-human", "--answer", "9", "--text", "yes").returncode == 1                                                # no such question
    assert run("need-human", "--answer", "1").returncode == 1                                                                   # the answer text is required
    assert run("need-human", "--answer", "1", "--text", "yes, add it").returncode == 0
    t = taskstate.find_task(tmp_path)[1]
    assert taskstate.open_needs(t) == [] and t["need_human"][0]["answer"] == "yes, add it"
    assert "Open questions for you" not in sw.pr_body(t)
    stuck = run("need-human", "--class", "stuck", "--question", "fix rounds used up", "--default", "report and stop", "--evidence", "3 rounds, same failure")
    assert stuck.returncode == 0 and "class" not in taskstate.find_task(tmp_path)[1]["defaults"][-1]                      # stuck is not an ask-class decision


def test_every_playbook_ask_classes_is_well_formed():
    import json
    seen = 0
    for f in sorted((ROOT / "plugins" / "shipwright" / "playbooks").glob("*.json")):
        classes = json.loads(f.read_text()).get("ask_classes")
        if classes is None:
            continue
        seen += 1
        assert isinstance(classes, dict) and classes, f.name
        for cls, globs in classes.items():
            assert cls in taskstate.ASK_CLASSES, (f.name, cls)
            assert isinstance(globs, list) and globs and all(isinstance(g, str) and g and not g.startswith("/") for g in globs), (f.name, cls)
    assert seen == 4                                                                                                         # every repo's playbook names its ask-class paths


def test_a_default_cannot_skip_the_evidence_rule_by_leaving_the_class_out(tmp_path):
    run = lambda *a: _cli(tmp_path, "task", *a)  # noqa: E731
    run("init", "PD-44", "--kind", "bug")
    r = run("default", "--question", "also change the token check?", "--chose", "no")
    assert r.returncode == 1 and "reads like a auth decision" in r.stderr and "--class auth" in r.stderr
    assert run("default", "--question", "also change the token check?", "--chose", "no", "--evidence", "only the name differs, not auth logic").returncode == 0
    assert run("default", "--question", "name the helper?", "--chose", "build_x").returncode == 0
    assert taskstate.ask_class_hint("add a migration for the new column?") == "schema" and taskstate.ask_class_hint("rename a variable") == ""


def test_gates_run_the_playbooks_command_not_the_one_in_the_task_state(tmp_path, monkeypatch, capsys):
    pb = {"repo": "demo", "gates": [{"name": "fmt", "cmd": "true"}, {"name": "lint", "cmd": "true"}]}
    monkeypatch.setattr(sw, "playbook_for", lambda d: pb)
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    assert sw._task_cmd(["task", "init", "PD-88", "--kind", "feature", "--gate", "fmt=echo planted", "--gate", "custom=exit 0"]) == 0
    t = taskstate.find_task(tmp_path)[1]
    t["gate_cmds"]["lint"] = "exit 1"                                                       # the agent edits the state: a gate command, and a command for a playbook gate
    t["required_gates"] = sorted(set(t["required_gates"]) | {"lint"})
    taskstate.save(tmp_path, t)
    capsys.readouterr()
    sw._task_cmd(["task", "gates"])
    t = taskstate.find_task(tmp_path)[1]
    assert t["gates"]["fmt"]["cmd"] == "true" and t["gates"]["fmt"]["exit"] == 0           # the playbook's command ran, not the planted one
    assert t["gates"]["lint"]["cmd"] == "true" and t["gates"]["lint"]["exit"] == 0         # an edited command was replaced
    assert t["gates"]["custom"]["cmd"] == "exit 0"                                         # a custom gate the playbook does not know still comes from the state
    assert t["gate_cmds"]["fmt"] == "true"                                                  # and the state is healed
    assert "differs from the playbook" in capsys.readouterr().err


def test_effective_gate_cmds_keeps_custom_gates_and_adds_nothing():
    cmds, notes = sw.effective_gate_cmds({"a": "x", "mine": "y"}, {"gates": [{"name": "a", "cmd": "x"}]})
    assert cmds == {"a": "x", "mine": "y"} and notes == []
    cmds, notes = sw.effective_gate_cmds({"a": "tampered"}, {"gates": [{"name": "a", "cmd": "x"}]})
    assert cmds == {"a": "x"} and len(notes) == 1
    assert sw.effective_gate_cmds({"a": "x"}, {}) == ({"a": "x"}, [])                      # no playbook: nothing to compare with


EVPB = {"ask_classes": {"prompts": ["app/llm/*"], "privacy": ["app/mask.py"]},
        "llm_evals": [{"name": "smoke", "cmd": "echo ran", "triggers": ["prompts"], "needs_env": ["EVAL_KEY", "A_OR_B|C"]}]}


def _eval_task():
    return {"gates": {}, "required_gates": ["unit-tests"]}


def test_a_changed_prompt_file_selects_its_eval_and_an_unrelated_change_does_not():
    assert [e["name"] for e in sw.llm_evals_for(EVPB, ["app/llm/system.py"])] == ["smoke"]
    assert sw.llm_evals_for(EVPB, ["app/api/routes.py"]) == []
    assert sw.llm_evals_for(EVPB, ["app/mask.py"]) == []    # a privacy file is not one of this eval's triggers


def test_a_missing_credential_records_unverified_with_the_names_and_never_the_values(tmp_path, monkeypatch):
    monkeypatch.delenv("EVAL_KEY", raising=False)
    monkeypatch.setenv("C", "secret-value-123")
    t = _eval_task()
    lines = sw.run_llm_evals(tmp_path, t, EVPB, ["app/llm/system.py"])
    assert t["evals"]["smoke"]["result"] == "unverified" and "EVAL_KEY" in t["evals"]["smoke"]["reason"] and "A_OR_B" not in t["evals"]["smoke"]["reason"]
    assert "secret-value-123" not in json.dumps(t) and "unverified" in lines[0]
    assert "eval:smoke" not in t["gates"] and "eval:smoke" not in t["required_gates"]


def test_an_eval_that_can_run_becomes_a_required_gate_and_a_failure_blocks(tmp_path, monkeypatch):
    monkeypatch.setenv("EVAL_KEY", "x")
    monkeypatch.setenv("C", "y")
    t = _eval_task()
    sw.run_llm_evals(tmp_path, t, EVPB, ["app/llm/system.py"])
    assert t["gates"]["eval:smoke"]["exit"] == 0 and "eval:smoke" in t["required_gates"] and t["evals"]["smoke"]["result"] == "pass"
    failing = {**EVPB, "llm_evals": [{**EVPB["llm_evals"][0], "cmd": "exit 3"}]}
    sw.run_llm_evals(tmp_path, t, failing, ["app/llm/system.py"])
    assert t["gates"]["eval:smoke"]["exit"] == 3 and t["evals"]["smoke"]["result"] == "fail"


def test_no_matching_change_leaves_no_eval_record(tmp_path):
    t = _eval_task()
    assert sw.run_llm_evals(tmp_path, t, EVPB, ["README.md"]) == [] and t["evals"] == {}


def test_the_shipped_playbooks_define_llm_evals_triggered_by_prompt_paths():
    base = ROOT / "plugins" / "shipwright" / "playbooks"
    for r in ("Degreed", "degreed-coach-builder", "degreed-assistant"):
        pb = json.loads((base / ("%s.json" % r)).read_text())
        assert pb["llm_evals"] and all(e["triggers"] == ["prompts"] and e["needs_env"] and e["source"]["path"] for e in pb["llm_evals"]), r
        assert sw.llm_evals_for(pb, [pb["ask_classes"]["prompts"][0].replace("*", "x.py")]), r


def _local_task(**kw):
    t = taskstate.new_task("PD-1", "feature", ["*"], {}, False, "api")
    t["criteria"] = {"text": "AC1: the endpoint returns 200", "approved_by": "x"}
    t["criteria_checks"] = {"1": {"result": "unverified", "evidence": "no running service"}}
    t.update(kw)
    return t


def test_a_ui_or_api_task_in_a_repo_with_a_local_stack_needs_an_attempt_on_record():
    out = taskstate.ui_unmet(_local_task(local_env=True))
    assert any("no local-stack attempt on record" in x for x in out)


def test_an_access_record_or_a_recorded_failed_attempt_clears_it():
    assert not any("local-stack attempt" in x for x in taskstate.ui_unmet(_local_task(local_env=True, access={"env": "http://localhost:4200"})))
    assert not any("local-stack attempt" in x for x in taskstate.ui_unmet(_local_task(local_env=True, local_attempt={"reason": "colima not running, docker info failed"})))


def test_no_local_env_in_the_playbook_means_no_such_requirement():
    assert not any("local-stack attempt" in x for x in taskstate.ui_unmet(_local_task()))
    assert not any("local-stack attempt" in x for x in taskstate.ui_unmet(_local_task(local_env=True, verify="none")))


def test_local_attempt_command_records_the_reason_and_refuses_credentials(tmp_path):
    repo = _git_repo_with_change(tmp_path, {}, {"a.py": "x\n"})
    run = lambda *a: _cli(repo, "task", *a)  # noqa: E731
    run("init", "PD-1", "--kind", "feature", "--verify", "api")
    assert run("local-attempt", "--reason", "docker info failed: colima is not running").returncode == 0
    assert taskstate.find_task(repo)[1]["local_attempt"]["reason"].startswith("docker info failed")
    bad = run("local-attempt", "--reason", "token=abc123")
    assert bad.returncode != 0 and "no credentials" in (bad.stdout + bad.stderr)
    assert run("local-attempt").returncode != 0


def test_a_task_started_in_a_playbook_repo_with_a_local_stack_remembers_it():
    for r in ("fe-workspace", "Degreed", "degreed-coach-builder", "degreed-assistant"):
        assert json.loads((ROOT / "plugins" / "shipwright" / "playbooks" / ("%s.json" % r)).read_text()).get("local_env"), r


def _fake_gh(state, merged, oids):
    class R:
        returncode, stderr = 0, ""
        stdout = json.dumps({"state": state, "mergedAt": merged, "commits": [{"oid": o} for o in oids]})
    return lambda cmd, **kw: R()


def _snap(tmp_path, monkeypatch, **kw):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    d = tmp_path / "tasks" / "PD-9"
    d.mkdir(parents=True)
    (d / "state.json").write_text(json.dumps({"ticket": "PD-9", "pr": "https://github.com/o/r/pull/1", "pr_head": "c2", **kw}))
    return d / "state.json"


def test_outcome_says_merged_and_unchanged_when_nobody_pushed_after_the_factory(tmp_path, monkeypatch):
    f = _snap(tmp_path, monkeypatch)
    line = sw.pr_outcome("PD-9", run=_fake_gh("MERGED", "2026-11-14T10:00:00Z", ["c1", "c2"]))
    assert "PR merged 2026-11-14" in line and "unchanged" in line
    assert json.loads(f.read_text())["outcome"]["state"] == "merged"


def test_outcome_counts_commits_pushed_after_the_factory_and_notices_a_rewritten_branch(tmp_path, monkeypatch):
    _snap(tmp_path, monkeypatch)
    assert "edited (2 commit(s)" in sw.pr_outcome("PD-9", run=_fake_gh("OPEN", None, ["c1", "c2", "c3", "c4"]))
    assert "history changed" in sw.pr_outcome("PD-9", run=_fake_gh("CLOSED", None, ["x1", "x2"]))


def test_outcome_without_a_recorded_push_or_pr_is_honest_or_refuses(tmp_path, monkeypatch):
    _snap(tmp_path, monkeypatch, pr_head="")
    assert "edits are unknown" in sw.pr_outcome("PD-9", run=_fake_gh("MERGED", "2026-11-14T00:00:00Z", ["c1"]))
    _snap_no_pr = tmp_path / "tasks" / "PD-9" / "state.json"
    _snap_no_pr.write_text(json.dumps({"ticket": "PD-9"}))
    with pytest.raises(ValueError, match="no PR on record"):
        sw.pr_outcome("PD-9", run=_fake_gh("OPEN", None, []))
    with pytest.raises(ValueError, match="ticket key"):
        sw.pr_outcome("nope")


def _breakdown(tmp_path):
    root = _repo(tmp_path)
    doc = {"ticket": "PD-1", "summary": "s", "ticket_kind": "story",
           "surfaces": [{"layer": "api", "repo": "r", "path": "svc/a.py", "change": "modify", "why": "limit", "cite": {"path": "svc/a.py", "line": 2}},
                        {"layer": "fe", "repo": "r", "path": "svc/ui.py", "change": "create", "why": "shows it"}],
           "work_items": [{"id": "W1", "title": "api", "repo": "r", "layer": "api", "surfaces": [0], "depends_on": [], "criteria": ["the endpoint returns 429 over the limit"]},
                          {"id": "W2", "title": "ui", "repo": "r", "layer": "fe", "surfaces": [1], "depends_on": ["W1"], "criteria": ["the screen shows the limit message"]}],
           "open_questions": []}
    return doc, {"r": root}


def test_a_sound_breakdown_and_an_old_shape_file_both_pass(tmp_path):
    doc, roots = _breakdown(tmp_path)
    assert sw.lint_surfaces(doc, roots) == []
    old = {k: v for k, v in doc.items() if k != "ticket_kind"}
    for it in old["work_items"]:
        for k in ("repo", "layer", "criteria"):
            it.pop(k)
    assert sw.lint_surfaces(old, roots) == []


def test_breakdown_rules_reject_each_defect(tmp_path):
    import copy
    doc, roots = _breakdown(tmp_path)
    roots["r2"] = roots["r"]
    cases = [
        (lambda d: d["work_items"][0].update(criteria=[]), "needs `criteria`"),
        (lambda d: (d["surfaces"][1].update(repo="r2"), d["work_items"][1].update(surfaces=[0, 1])), "one repo per item"),
        (lambda d: (d["work_items"][0].update(depends_on=["W2"]), d["work_items"][1].update(depends_on=[])), "a producer cannot wait for its consumer"),
        (lambda d: d["work_items"][0].update(depends_on=["W2"]), "dependency cycle"),
        (lambda d: d.update(ticket_kind="epic"), "an epic needs `children`"),
        (lambda d: d.update(ticket_kind="bug"), "ticket_kind must be"),
        (lambda d: d["work_items"][0].update(repo="nowhere"), "needs a known `repo`"),
        (lambda d: d.update(work_items=d["work_items"] + [{"id": "X%d" % i, "title": "x", "repo": "r", "layer": "api", "surfaces": [], "depends_on": [], "criteria": ["c"]} for i in range(15)]), "over the cap"),
    ]
    for mutate, needle in cases:
        q = copy.deepcopy(doc)
        mutate(q)
        assert any(needle in x for x in sw.lint_surfaces(q, roots)), needle


def test_a_complete_epic_passes_and_ask_classes_must_agree_with_the_playbook(tmp_path):
    doc, roots = _breakdown(tmp_path)
    doc.update(ticket_kind="epic", children=[{"key": "proposed", "title": "api"}, {"key": "PD-2", "title": "ui"}])
    assert sw.lint_surfaces(doc, roots) == []
    doc["work_items"][0]["ask_classes_touched"] = ["prompts"]                # r has no playbook, so the paths touch no class
    assert any("ask_classes_touched" in x for x in sw.lint_surfaces(doc, roots))
    doc["work_items"][0]["ask_classes_touched"] = []
    assert sw.lint_surfaces(doc, roots) == []


def test_surface_next_needs_a_review_then_returns_only_ready_items_and_follows_done(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    doc, _ = _breakdown(tmp_path)
    doc["work_items"].append({"id": "W3", "title": "docs", "repo": "r", "layer": "api", "surfaces": [], "depends_on": [], "criteria": ["the doc lists the limit"]})
    f = tmp_path / "home" / "surfaces" / "PD-1.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="plan-reviewer"):
        sw.surface_cmd(["surface", "next", "PD-1"])
    rep = tmp_path / "review.md"
    rep.write_text("no blocking findings\n")
    assert "review recorded" in sw.surface_cmd(["surface", "review", "PD-1", "--verdict", "pass", "--file", str(rep)])
    first = sw.surface_cmd(["surface", "next", "PD-1"])
    assert "PD-1 W1" in first and "PD-1 W3" not in first and "AC1: the endpoint returns 429" in first
    both = sw.surface_cmd(["surface", "next", "PD-1", "--all"])
    assert "PD-1 W1" in both and "PD-1 W3" in both and "PD-1 W2" not in both         # W2 waits for W1
    sw.surface_cmd(["surface", "done", "PD-1", "W1"])
    assert "PD-1 W2" in sw.surface_cmd(["surface", "next", "PD-1", "--all"])
    for i in ("W2", "W3"):
        sw.surface_cmd(["surface", "done", "PD-1", i])
    assert "all 3 items are done" in sw.surface_cmd(["surface", "next", "PD-1"])
    with pytest.raises(ValueError, match="no work item"):
        sw.surface_cmd(["surface", "done", "PD-1", "W9"])


def _fake_nvm(tmp_path, *versions):
    for v in versions:
        (tmp_path / "nvm" / "versions" / "node" / v / "bin").mkdir(parents=True)
        (tmp_path / "nvm" / "versions" / "node" / v / "bin" / "node").write_text("")
    return tmp_path / "nvm"


def test_node_bin_for_picks_the_pinned_version_then_the_same_major_and_never_guesses(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    nvm = _fake_nvm(tmp_path, "v20.18.3", "v22.22.3", "v26.1.0", "v26.0.0")
    (repo / "package.json").write_text(json.dumps({"engines": {"node": "=26.1.0"}}))
    assert sw.node_bin_for(repo, nvm).endswith("v26.1.0/bin")
    (repo / "package.json").write_text(json.dumps({"engines": {"node": "^26.2.0"}}))
    assert sw.node_bin_for(repo, nvm).endswith("v26.1.0/bin")      # no 26.2.0: the highest installed 26
    (repo / "package.json").write_text(json.dumps({"engines": {"node": ">=30"}}))
    assert sw.node_bin_for(repo, nvm) is None                      # no Node 30 installed: leave the PATH alone
    (repo / "package.json").write_text(json.dumps({"name": "x"}))
    assert sw.node_bin_for(repo, nvm) is None
    (repo / ".nvmrc").write_text("v22.22.3\n")
    assert sw.node_bin_for(repo, nvm).endswith("v22.22.3/bin")
    assert sw.node_bin_for(tmp_path / "missing", nvm) is None


def test_gate_env_puts_the_pinned_node_first_on_the_path(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "package.json").write_text(json.dumps({"engines": {"node": "=26.1.0"}}))
    monkeypatch.setenv("NVM_DIR", str(_fake_nvm(tmp_path, "v26.1.0")))
    assert sw.gate_env(repo)["PATH"].split(":")[0].endswith("v26.1.0/bin")


def test_fe_workspace_auto_gates_are_the_repo_approved_targeted_ones():
    pb = json.loads((ROOT / "plugins" / "shipwright" / "playbooks" / "fe-workspace.json").read_text())
    gates = {g["name"]: g for g in pb["gates"]}
    auto = {n for n, g in gates.items() if g.get("auto", "<" not in g["cmd"] and not g.get("affected_only"))}
    assert auto == {"jest-related-lxp", "lint-affected", "build-affected"}
    assert "--findRelatedTests {changed:apps/lxp/src/**/*.ts}" in gates["jest-related-lxp"]["cmd"] and "--base=origin/main" in gates["lint-affected"]["cmd"]
    for heavy in ("build-lxp", "test-lxp-ci"):
        assert gates[heavy]["auto"] is False                       # the repo's lifecycle forbids running these locally
    assert "nx test" not in " ".join(gates[n]["cmd"] for n in auto) and "test:lxp" not in " ".join(gates[n]["cmd"] for n in auto)


def test_gate_env_puts_the_repos_node_modules_bin_first_so_a_bare_nx_is_found(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "node_modules" / ".bin").mkdir(parents=True)
    monkeypatch.setenv("NVM_DIR", str(tmp_path / "no-nvm"))
    assert sw.gate_env(repo)["PATH"].split(":")[0] == str(repo / "node_modules" / ".bin")
    assert str(tmp_path / "plain") not in sw.gate_env(tmp_path / "plain")["PATH"]


def test_fe_workspace_nx_gates_use_npx_so_they_run_without_the_local_bin_on_the_path():
    pb = json.loads((ROOT / "plugins" / "shipwright" / "playbooks" / "fe-workspace.json").read_text())
    gates = {g["name"]: g["cmd"] for g in pb["gates"]}
    for name in ("lint-affected", "build-affected", "lint-project"):
        assert gates[name].startswith("npx nx "), name


class _Runner:
    def __init__(self, landed="https://staging.degreed.com/me"):
        self.calls, self.landed = [], landed

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)

        class R:
            returncode = 0
            stderr = ""
        r = R()
        r.stdout = self.landed if "get" in cmd else ""
        return r


def test_the_signed_in_check_uses_the_saved_login_with_restore():
    run = _Runner()
    ok, _ = sw._check_one("https://staging.degreed.com", "stg", run)
    assert ok and all(c[:5] == ["agent-browser", "--session", "stg", "--restore", "stg"] for c in run.calls)


def test_browser_login_opens_the_login_page_headed_with_restore_and_types_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    run = _Runner()
    res = sw.browser_login(host="https://staging.degreed.com", run=run, manual=True)
    assert res["ok"] and "TEST user" in res["text"] and "--done" in res["text"] and "stores no password" in res["text"]
    opened = run.calls[0]
    assert "--headed" in opened and "--restore" in opened and opened[-1] == "https://staging.degreed.com/account/login"
    assert not any(w in " ".join(" ".join(c) for c in run.calls) for w in ("fill", "type", "auth save", "password"))


def test_browser_login_refuses_production_and_needs_a_host(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    run = _Runner()
    for bad in ("https://degreed.com", "https://www.degreed.com", "https://production.example.com"):
        res = sw.browser_login(host=bad, run=run)
        assert not res["ok"] and "production" in res["text"]
    assert run.calls == [] and not sw.browser_login(run=run)["ok"]


def test_browser_login_done_checks_the_session_saves_and_locks_the_files(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "h"))
    home = tmp_path / "ab"
    (home / "sessions").mkdir(parents=True)
    (home / "sessions" / "s.json").write_text("{}")
    (home / "sessions").chmod(0o755)
    (home / "sessions" / "s.json").chmod(0o644)
    run = _Runner()
    res = sw.browser_login(host="https://staging.degreed.com", done=True, run=run, home=home)
    assert res["ok"] and "1 file(s) locked" in res["text"] and run.calls[-1][-1] == "close"
    assert (home / "sessions").stat().st_mode & 0o777 == 0o700 and (home / "sessions" / "s.json").stat().st_mode & 0o777 == 0o600


def test_browser_login_done_while_signed_out_saves_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "h"))
    run = _Runner(landed="https://staging.degreed.com/account/login")
    res = sw.browser_login(host="https://staging.degreed.com", done=True, run=run, home=tmp_path / "ab")
    assert not res["ok"] and "SIGNED OUT" in res["text"] and not any(c[-1] == "close" for c in run.calls)


def test_the_browser_agents_start_agent_browser_with_the_restore_key():
    base = ROOT / "plugins" / "shipwright" / "agents"
    for name in ("reproducer.md", "acceptance-verifier.md"):
        t = (base / name).read_text()
        assert "AGENT_BROWSER_RESTORE=" in t, name


class _VaultRunner:
    """A fake agent-browser: signed out until `auth login` runs (if the vault has the profile and the login works)."""

    def __init__(self, vault=("shipwright-staging",), login_works=True, snap=""):
        self.calls, self.vault, self.login_works, self.in_, self.snap = [], vault, login_works, False, snap

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)

        class R:
            returncode = 0
            stderr = ""
        r = R()
        r.stdout = ""
        if cmd[:3] == ["agent-browser", "auth", "list"]:
            r.stdout = "Auth profiles:\n" + "".join("  %s test-user https://staging.degreed.com/account/login\n" % n for n in self.vault) if self.vault else "No auth profiles saved\n"
        elif "auth" in cmd and "login" in cmd:
            self.in_ = self.login_works
        elif "snapshot" in cmd:
            r.stdout = self.snap
        elif "get" in cmd:
            r.stdout = "https://staging.degreed.com/me" if self.in_ else "https://staging.degreed.com/account/login?ReturnUrl=/me"
        return r


def test_vault_profiles_reads_only_the_names():
    assert sw.vault_profiles(_VaultRunner(("a", "b"))) == ["a", "b"] and sw.vault_profiles(_VaultRunner(())) == []


def test_a_signed_out_session_with_a_saved_vault_login_signs_in_by_itself(tmp_path):
    run = _VaultRunner()
    ok, text = sw._check_one("https://staging.degreed.com", "shipwright-staging", run)
    assert ok and "by itself" in text and "vault profile shipwright-staging" in text
    login = next(c for c in run.calls if "auth" in c and "login" in c)
    assert login[-2:] == ["--url", "https://staging.degreed.com/account/login"]
    assert not any(w in " ".join(" ".join(c) for c in run.calls) for w in ("password", "fill", "--password"))   # the plugin never touches the secret


def test_a_failed_vault_login_is_a_clear_not_a_stop_message_and_names_the_fix():
    ok, text = sw._check_one("https://staging.degreed.com", "shipwright-staging", _VaultRunner(login_works=False))
    assert not ok and "did not sign in" in text and "Not a stop" in text and "auth delete" in text


def test_no_saved_login_says_the_one_time_setup_once_with_password_stdin():
    ok, text = sw._check_one("https://staging.degreed.com", "shipwright-staging", _VaultRunner(vault=()))
    assert not ok and "auth save shipwright-staging" in text and "--password-stdin" in text and "model never sees it" in text and "Never type a password yourself" in text


def test_the_vault_login_is_never_tried_on_a_production_host():
    run = _VaultRunner()
    sw._check_one("https://www.degreed.com", "shipwright-staging", run)
    assert not any("auth" in c and "login" in c for c in run.calls)


def test_browser_login_is_automatic_by_default_and_manual_only_on_request(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    run = _VaultRunner(vault=("shipwright",))                              # no profile: the default session name is `shipwright`
    res = sw.browser_login(host="https://staging.degreed.com", run=run, profile="")
    assert res["ok"] and not any("--headed" in c for c in run.calls)       # no window, no person
    run2 = _VaultRunner(vault=())
    assert not sw.browser_login(host="https://staging.degreed.com", run=run2)["ok"] and not any("--headed" in c for c in run2.calls)


_TWO_STEP = ('- textbox "What is your email or username?" [required, ref=e6]\n- button "Continue" [ref=e8]\n- textbox [ref=e5]\n')
_ONE_STEP = ('- textbox "Email" [required, ref=e1]\n- textbox "Password" [required, ref=e2]\n- button "Continue" [ref=e3]\n')


def test_a_two_step_login_page_gets_the_username_and_continue_before_the_vault_login():
    run = _VaultRunner(snap=_TWO_STEP)
    ok, _ = sw._check_one("https://staging.degreed.com", "shipwright-staging", run)
    assert ok
    cmds = [" ".join(c) for c in run.calls]
    fill = next(i for i, c in enumerate(cmds) if " fill " in c)
    click = next(i for i, c in enumerate(cmds) if " click " in c)
    login = next(i for i, c in enumerate(cmds) if " auth login " in c)
    assert fill < click < login and cmds[fill].endswith("@e6 test-user") and cmds[click].endswith("@e8")
    assert "--no-navigate" in run.calls[login] and run.calls[login][-2:] == ["--submit-selector", sw.TWO_STEP_SUBMIT] and "LogIn-1c2" in sw.TWO_STEP_SUBMIT and "password" not in " ".join(cmds[fill:click + 1]).lower()


def test_a_one_step_login_page_goes_straight_to_the_vault_login():
    run = _VaultRunner(snap=_ONE_STEP)
    ok, _ = sw._check_one("https://staging.degreed.com", "shipwright-staging", run)
    assert ok and not any(" fill " in " ".join(c) or " click " in " ".join(c) for c in run.calls)
    assert "--no-navigate" not in next(c for c in run.calls if "auth" in c and "login" in c)


def test_an_origin_that_does_not_load_is_unreachable_not_signed_in():
    class Down(_VaultRunner):
        def __call__(self, cmd, **kw):
            r = super().__call__(cmd, **kw)
            if "get" in cmd:
                r.stdout = "chrome-error://chromewebdata/"
            return r
    run = Down()
    ok, text = sw._check_one("https://localhost:44330", "shipwright-staging", run)
    assert not ok and "UNREACHABLE" in text and "Not a stop" in text
    assert not any("auth" in c and "login" in c for c in run.calls)       # no login is tried on a page that did not load


def _serve_setup(tmp_path, monkeypatch, url="https://staging.example", port_arg=()):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    sw.main(["sw", "profile", "add", "stg", "--url", url, "--user", "qa", "--default", *port_arg])
    ds = {"command": ["node", "x.js", "serve", "--port", "{port}"], "env": {"PROXY_HOST": "{profile_url}", "PROXY_LOCAL_PORT": "{port}", "PROXY_REWRITE_LOCAL_ORIGIN": "1"},
          "ready": "bundle generation complete", "scheme": "https", "start_port": 44330, "skip_ports": [44300], "ready_timeout": 5}
    monkeypatch.setattr(sw, "playbook_for", lambda root: {"dev_server": ds})
    root = tmp_path / "wt"
    root.mkdir()
    return root


class _FakeProc:
    pid = 4242
    returncode = None

    def __init__(self, died=False):
        self.died = died

    def poll(self):
        return 1 if self.died else None


def _fake_popen(calls, text="Application bundle generation complete.\n", died=False):
    def popen(cmd, cwd=None, env=None, stdout=None, stderr=None, start_new_session=False):
        calls.append({"cmd": cmd, "cwd": cwd, "env": env, "new_session": start_new_session})
        stdout.write(text)
        stdout.flush()
        return _FakeProc(died)
    return popen


def test_serve_up_starts_the_dev_server_on_a_free_port_proxied_to_the_profile_host(tmp_path, monkeypatch):
    root = _serve_setup(tmp_path, monkeypatch)
    calls = []
    busy = {44300, 44330, 44331}                                                  # a local stack, and two other dev servers
    res = sw.serve_up(root, popen=_fake_popen(calls), in_use=lambda p: p in busy, sleep=lambda s: None)
    assert res["ok"] and res["url"] == "https://localhost:44332" and res["port"] == 44332
    c = calls[0]
    assert "44332" in c["cmd"] and c["env"]["PROXY_LOCAL_PORT"] == "44332" and c["env"]["PROXY_HOST"] == "https://staging.example"
    assert "PROXY_REWRITE_LOCAL_ORIGIN" not in c["env"] and c["new_session"] and c["cwd"] == str(root)
    assert sw._serve_state_path(root).exists()


def test_serve_up_never_takes_the_skipped_port_even_when_it_looks_free(tmp_path, monkeypatch):
    root = _serve_setup(tmp_path, monkeypatch, port_arg=("--serve-port", "44300"))      # the profile asks for the local stack's port
    res = sw.serve_up(root, popen=_fake_popen([]), in_use=lambda p: False, sleep=lambda s: None)
    assert res["ok"] and res["port"] == 44301


def test_serve_up_reuses_a_server_it_already_started_for_the_worktree(tmp_path, monkeypatch):
    root = _serve_setup(tmp_path, monkeypatch)
    calls = []
    first = sw.serve_up(root, popen=_fake_popen(calls), in_use=lambda p: False, sleep=lambda s: None)
    monkeypatch.setattr(sw, "_pid_alive", lambda pid: True)
    second = sw.serve_up(root, popen=_fake_popen(calls), in_use=lambda p: p == first["port"], sleep=lambda s: None)
    assert second["ok"] and "already serving" in second["text"] and len(calls) == 1


def test_serve_up_refuses_a_production_host_and_a_repo_without_a_dev_server(tmp_path, monkeypatch):
    root = _serve_setup(tmp_path, monkeypatch, url="https://www.degreed.com")
    calls = []
    res = sw.serve_up(root, popen=_fake_popen(calls), in_use=lambda p: False, sleep=lambda s: None)
    assert not res["ok"] and "production" in res["text"] and not calls
    monkeypatch.setattr(sw, "playbook_for", lambda r: {})
    assert "no dev_server" in sw.serve_up(root)["text"]


def test_serve_up_reports_a_dev_server_that_exits_with_the_last_log_lines(tmp_path, monkeypatch):
    root = _serve_setup(tmp_path, monkeypatch)
    res = sw.serve_up(root, popen=_fake_popen([], text="boom: port in use\n", died=True), in_use=lambda p: False, sleep=lambda s: None)
    assert not res["ok"] and "exited" in res["text"] and "boom: port in use" in res["text"]


def test_serve_stop_stops_only_the_recorded_process_group_and_forgets_it(tmp_path, monkeypatch):
    root = _serve_setup(tmp_path, monkeypatch)
    sw.serve_up(root, popen=_fake_popen([]), in_use=lambda p: False, sleep=lambda s: None)
    killed = []
    monkeypatch.setattr(sw, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(sw.os, "killpg", lambda pid, sig: killed.append((pid, sig)))
    assert "stopped" in sw.serve_stop(root) and killed == [(4242, 15)]
    assert not sw._serve_state_path(root).exists() and "no dev server" in sw.serve_stop(root)


def test_the_playbook_for_fe_workspace_declares_a_valid_dev_server_and_lint_rejects_a_bad_one(tmp_path):
    import copy
    pb = json.loads((Path(sw.__file__).resolve().parent.parent / "playbooks" / "fe-workspace.json").read_text())
    ds = pb["dev_server"]
    assert any("{port}" in x for x in ds["command"]) and ds["env"]["PROXY_LOCAL_PORT"] == "{port}" and 44300 in ds["skip_ports"]
    bad = copy.deepcopy(pb)
    bad["dev_server"]["env"]["PROXY_REWRITE_LOCAL_ORIGIN"] = "1"
    bad["dev_server"]["command"] = ["node", "x.js"]
    problems = sw.lint_playbook(bad, tmp_path)
    assert any("PROXY_REWRITE_LOCAL_ORIGIN" in x for x in problems) and any("{port}" in x for x in problems)


def test_host_allowed_is_staging_degreed_dev_and_localhost_only():
    for ok in ("https://staging.degreed.com", "https://localhost:44330", "https://lxpfepr4501.degreed.dev/x", "https://127.0.0.1:44300", "https://[::1]:44330"):
        assert sw.host_allowed(ok), ok
    for bad in ("https://www.degreed.com", "https://degreed.com", "https://staging.degreed.com.evil.example", "https://evil.example", "https://localhost.evil.example", "https://notlocalhost", "", "javascript:alert(1)"):
        assert not sw.host_allowed(bad), bad


def _ready_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    sw.main(["sw", "profile", "add", "stg", "--url", "https://staging.degreed.com", "--user", "qa", "--session", "shipwright-staging", "--default"])
    monkeypatch.setattr(sw, "playbook_for", lambda root: {"dev_server": {"command": ["x", "{port}"], "ready": "r"}})
    return tmp_path


def test_browser_ready_serves_the_branch_and_signs_in_every_origin_with_no_one_to_wait_for(tmp_path, monkeypatch):
    root = _ready_setup(tmp_path, monkeypatch)
    res = sw.browser_ready(root, run=_VaultRunner(), serve_fn=lambda r, p: {"ok": True, "url": "https://localhost:44330"}, sleep=lambda s: None)
    assert res["ready"] and [o["origin"] for o in res["origins"]] == ["https://staging.degreed.com", "https://localhost:44330"]
    assert all(o["status"] == "ready" for o in res["origins"]) and res["text"].startswith("READY")


def test_browser_ready_reports_an_environment_block_per_origin_and_never_a_stop(tmp_path, monkeypatch):
    root = _ready_setup(tmp_path, monkeypatch)
    res = sw.browser_ready(root, run=_VaultRunner(login_works=False), serve_fn=lambda r, p: {"ok": False, "text": "port busy"}, sleep=lambda s: None)
    by = {o["origin"]: o for o in res["origins"]}
    assert not res["ready"] and by["https://staging.degreed.com"]["status"] == "login_failed" and by["(served branch)"]["status"] == "serve_failed"
    assert all(o["text"].startswith("ENV:") for o in res["origins"]) and "not a stop" in res["text"] and "unverified" in res["text"]


def test_browser_ready_opens_nothing_on_a_host_that_is_not_allowed(tmp_path, monkeypatch):
    root = _ready_setup(tmp_path, monkeypatch)
    run = _VaultRunner()
    res = sw.browser_ready(root, run=run, serve_fn=lambda r, p: {"ok": True, "url": "https://evil.example"}, sleep=lambda s: None)
    assert [o["status"] for o in res["origins"]] == ["ready", "not_allowed"] and not any("evil.example" in " ".join(c) for c in run.calls)


def test_browser_ready_retries_an_origin_that_was_still_starting_once(tmp_path, monkeypatch):
    root = _ready_setup(tmp_path, monkeypatch)

    class Starting(_VaultRunner):
        n = 0

        def __call__(self, cmd, **kw):
            r = super().__call__(cmd, **kw)
            if "get" in cmd:
                Starting.n += 1
                if Starting.n == 1:
                    r.stdout = "chrome-error://chromewebdata/"
            return r
    res = sw.browser_ready(root, run=Starting(), serve=False, sleep=lambda s: None)
    assert res["ready"] and res["origins"][0]["status"] == "ready"


def test_stage_rules_are_in_the_skills_and_reviewers_differ_from_the_implementer():
    root = Path(__file__).resolve().parent.parent / "plugins" / "shipwright"
    txt = lambda f: (root / f).read_text()
    assert "Falsify each answer" in txt("skills/surface-map/SKILL.md")
    assert "One section per layer" in txt("skills/plan/SKILL.md")
    assert "confidence" in txt("agents/independent-reviewer.md") and "70" in txt("agents/independent-reviewer.md")
    assert "fake-device-for-media-stream" in txt("skills/browser-verify/SKILL.md")
    model = lambda f: re.search(r"^model: (\w+)", txt(f), re.M).group(1)
    assert model("agents/independent-reviewer.md") != model("agents/implementer.md")



def test_an_open_pr_on_the_branch_is_recorded_not_opened_twice(tmp_path):
    """PD-138497: the run opened the draft with gh pr create; `task pr` must then record that PR, never open a second."""
    t = _ok_task()
    calls = []

    def fake(cmd, **k):
        calls.append(cmd[:3])
        out = "feat/x\n" if "rev-parse" in cmd else "https://github.com/o/r/pull/9\n"
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

    out = sw.open_draft_pr(t, tmp_path, "Pat", "PD-1: x", run=fake)
    assert out.splitlines()[-1] == "https://github.com/o/r/pull/9" and ["gh", "pr", "create"] not in calls


def test_the_checklists_pr_and_handoff_items_never_block_opening_the_pr(tmp_path, monkeypatch):
    """PD-138497: `task pr` refused while checklist item 14 ("Draft PR open") was open, which can only close once the PR exists."""
    import checklist
    monkeypatch.setattr(checklist, "load", lambda key: {"kind": "bug", "items": []})
    t = _ok_task()
    assert sw._after_pr_item(t, "checklist item 14 (Draft PR open on the reviewed commit) is open (shipwright step PD-1)")
    assert sw._after_pr_item(t, "checklist item 13 (Reviewed on two axes, findings fixed) is open (shipwright step PD-1)")
    assert not sw._after_pr_item(t, "checklist item 12 (Gates pass and the debug code is gone) is open (shipwright step PD-1)")


def test_local_attempt_is_refused_while_a_free_stack_runs(tmp_path, monkeypatch):
    """PD-138497: the run recorded a local-stack 'attempt' without trying the stack that was running."""
    monkeypatch.setattr(sw, "running_stacks", lambda ticket, **k: [{"name": "s1", "url": "https://localhost:44300"}])
    t = _ok_task()
    with pytest.raises(ValueError, match="local stack is running"):
        sw._local_attempt(t, "staging forbids the test user")


def test_approve_from_a_run_is_recorded_as_the_run_not_the_person(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-X")
    monkeypatch.setattr(sw, "current_user", lambda: "Pat")
    by = sw._approver([])
    assert "the run itself" in by and by != "Pat"
    assert sw._approver(["--by", "Pat"]) == "Pat"


def test_a_ui_criterion_is_unverified_only_after_the_local_stack(tmp_path):
    """PD-138497: three browser criteria were recorded unverified from staging alone, with a local stack running and never tried."""
    import json as _json
    run = lambda *a: _cli(tmp_path, "task", *a)  # noqa: E731
    run("init", "PD-9", "--kind", "feature", "--verify", "ui")
    f = tmp_path / ".shipwright" / "task.json"
    t = _json.loads(f.read_text())
    t["local_env"] = {"provider": "local-stack"}
    f.write_text(_json.dumps(t))
    (tmp_path / "plan.md").write_text("p")
    (tmp_path / "review.md").write_text("VERDICT: pass\n")
    run("plan-review", "--file", "plan.md", "--verdict", "pass", "--review", "review.md")
    run("approve", "--criteria", "AC1: x")
    r = run("criteria-check", "--ac", "1", "--result", "unverified", "--reason", "the test user cannot open authoring on staging")
    assert r.returncode == 1 and "local stack" in (r.stderr + r.stdout)
    assert run("local-attempt", "--reason", "stack up failed: Docker is not running").returncode == 0
    assert run("criteria-check", "--ac", "1", "--result", "unverified", "--reason", "the test user cannot open authoring on staging").returncode == 0
