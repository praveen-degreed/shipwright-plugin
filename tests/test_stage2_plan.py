"""Stage 2 of the redesign: a plan for each ticket, and the bug confirmed in a browser on staging first.

- Items 4, 6, 7 and 8 run only when a fact the CLI reads calls for them: a slow red run, a regression in the ticket's words, a cause no run has shown.
  The plan can grow (`step need N`), and a refuted claim brings the steps back; it never shrinks on the agent's say-so.
- The person's rule (2026-11-18): "if it bug open staging.degreed.com login and verify and confirm it exist end to end". Item 3 takes a browser
  reproduction on staging; a run alone needs a reason no screen shows the bug, or a probe that found staging blocked.
- `step probe` records, before any work, whether a signed-in staging browser and a local stack are ready."""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402
from test_checklist import close_until, git, repo, state, step, write_answers  # noqa: E402,F401


def _repro(tmp_path, **over):
    shot = tmp_path / "01-symptom.png"
    shot.write_bytes(b"\x89PNG fake")
    r = {"status": "reproduced", "surface": "browser", "environment": "https://staging.degreed.com, org 1, testuser",
         "steps": ["open the quiz", "turn every question's scored switch off", "open Config"], "evidence": ["01-symptom.png"], "notes": "switch enabled"}
    r.update(over)
    f = tmp_path / "reproduction.json"
    f.write_text(json.dumps(r))
    return f


def _start(tmp_path, ticket="f returns 1, should return 2"):
    step("start", "PD-1")
    tj = cl.home() / "triage" / "pd-1" / "ticket.json"
    tj.parent.mkdir(parents=True, exist_ok=True)
    tj.write_text('{"key": "PD-1", "summary": "x", "source": "pasted text"}')
    f = tmp_path / "ticket.json"
    f.write_text(json.dumps({"key": "PD-1", "summary": ticket}))
    assert step("done", "1", "PD-1", "--file", str(f)) == 0
    assert step("done", "2", "PD-1", "--note", "Expected f() to return 2; it returns 1 for every caller.") == 0


def test_a_fast_executed_red_with_a_cite_leaves_out_items_4_6_7_and_8(repo, tmp_path, capsys):
    close_until(9, repo, tmp_path)
    s = state()
    assert [s["items"][i]["status"] for i in (3, 5, 6, 7)] == ["skipped"] * 4
    assert "the red run already takes" in s["items"][3]["reason"] and "no regression words" in s["items"][5]["reason"]
    assert "cause is shown, not inferred" in s["items"][6]["reason"]
    step("list", "PD-1")
    assert "not needed for this ticket" in capsys.readouterr().out


def test_regression_words_in_the_ticket_keep_the_history_step(repo, tmp_path):
    _start(tmp_path, ticket="The quiz switch used to work and stopped working after the last release")
    red = "python3 -B -c 'import sys; sys.path.insert(0, \".\"); from a import f; assert f() == 2'"
    step("done", "3", "PD-1", "--run", red, "--expect", "fail", "--symptom", "AssertionError", "--cwd", str(repo))
    step("done", "5", "PD-1", "--cite", "a.py:2", "--quote", "return 1", "--repo", str(repo))
    cur = cl.current(state())
    assert cur["id"] == 6 and "the ticket says" in cur["plan_why"] and "used to" in cur["plan_why"]


def test_a_static_red_keeps_hypotheses_and_the_recheck(repo, tmp_path):
    _start(tmp_path)
    static = "git show origin/main:a.py | grep -q 'return 1' && { echo 'f RETURNS 1'; exit 1; }"
    step("done", "3", "PD-1", "--run", static, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(repo), "--static")
    step("done", "5", "PD-1", "--cite", "a.py:2", "--quote", "return 1", "--repo", str(repo))
    cur = cl.current(state())
    assert cur["id"] == 7 and "inferred" in cur["plan_why"]


def test_the_plan_can_grow_but_needs_a_reason(repo, tmp_path, capsys):
    close_until(9, repo, tmp_path)
    assert step("need", "5", "PD-1", "--reason", "the code path is in two repos") == 1          # item 5 is always in the plan
    assert step("need", "6", "PD-1", "--reason", "short") == 1
    assert step("need", "6", "PD-1", "--reason", "a commit last week touched the quiz config") == 0
    assert cl.current(state())["id"] == 6 and state()["items"][5]["forced"]


def test_a_refuted_claim_brings_the_cause_steps_back(repo, tmp_path):
    close_until(9, repo, tmp_path)
    step("verify", "the constant is the cause", "PD-1", "--result", "refuted", "--cite", "a.py:2", "--quote", "return 1", "--repo", str(repo),
         "--instead", "a caller overrides it", "--item", "7")
    s = state()
    cl.apply_plan("PD-1", s)
    assert cl.current(s)["id"] == 7 and "refuted" in s["items"][6]["forced"]


def test_item_3_takes_a_browser_reproduction_on_staging(repo, tmp_path):
    _start(tmp_path)
    assert step("done", "3", "PD-1", "--repro", str(_repro(tmp_path))) == 0
    it = state()["items"][2]
    assert it["status"] == "done" and it["evidence"][0]["screenshots"]["01-symptom.png"]
    assert "browser reproduction reproduced on https://staging.degreed.com" in (cl.task_dir("PD-1") / "scratchpad.md").read_text()


def test_a_reproduction_that_does_not_show_the_bug_on_staging_is_refused(repo, tmp_path):
    for over, why in (({"status": "not_reproduced"}, "reproduced"), ({"surface": "api"}, "browser"),
                      ({"environment": "https://localhost:44330"}, "staging"), ({"steps": []}, "no steps"), ({"evidence": ["missing.png"]}, "no screenshot")):
        e = cl.check_repro(str(_repro(tmp_path, **over)))
        assert not e["ok"] and why in e["why"], over
    old = _repro(tmp_path)
    os.utime(old, (1, 1))
    assert "before this checklist started" in cl.check_repro(str(old), time.time())["why"]


def _ui_repo(tmp_path):
    """A clone of a bare origin named like the front-end repo, with a component template on main."""
    seed = tmp_path / "seed-fe"
    (seed / "apps" / "lxp").mkdir(parents=True)
    git(seed, "init", "-q", "-b", "main")
    (seed / "apps" / "lxp" / "tabs.html").write_text("<tab *ngIf=\"!editMode\">Results</tab>\n")
    git(seed, "add", ".")
    git(seed, "commit", "-qm", "init")
    git(tmp_path, "clone", "-q", "--bare", str(seed), "fe.git")
    git(tmp_path, "clone", "-q", "fe.git", "fe-workspace")
    return tmp_path / "fe-workspace"


def _ready(s, tmp_path, status="ready"):
    cl.probe("PD-1", s, browser=lambda: {"ready": status == "ready", "origins": [{"origin": "https://staging.degreed.com", "status": status, "text": "ENV: x"}]},
             stack_root=tmp_path / "none")


def test_a_front_end_cause_reopens_item_3_until_the_bug_is_seen_in_a_browser(repo, tmp_path, capsys):
    fe = _ui_repo(tmp_path)
    _start(tmp_path)
    _ready(state(), tmp_path)
    red = "git show origin/main:apps/lxp/tabs.html | grep -q editMode && { echo 'RESULTS HIDDEN IN EDIT MODE'; exit 1; }"
    step("done", "3", "PD-1", "--run", red, "--expect", "fail", "--symptom", "RESULTS HIDDEN", "--cwd", str(fe), "--static")
    assert step("done", "5", "PD-1", "--cite", "apps/lxp/tabs.html:1", "--quote", "editMode", "--repo", str(fe)) == 0
    s = state()
    assert s["cause_layer"] == "ui" and s["items"][2]["status"] == "open" and "front-end code" in s["items"][2]["needs_browser"]
    assert cl.current(s)["id"] == 3
    step("done", "3", "PD-1", "--run", red, "--expect", "fail", "--symptom", "RESULTS HIDDEN", "--cwd", str(fe), "--static")
    assert state()["items"][2]["status"] == "open"                       # a run no longer closes it
    assert step("done", "3", "PD-1", "--repro", str(_repro(tmp_path))) == 0
    s = state()
    cl.apply_plan("PD-1", s)
    assert s["items"][2]["status"] == "done" and cl.current(s)["id"] > 5   # back where the plan left off


def test_a_back_end_cause_is_proven_by_a_run_without_a_browser(repo, tmp_path, capsys):
    _start(tmp_path)
    _ready(state(), tmp_path)
    static = "git show origin/main:a.py | grep -q 'return 1' && { echo 'f RETURNS 1'; exit 1; }"
    step("done", "3", "PD-1", "--run", static, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(repo), "--static")
    assert step("done", "5", "PD-1", "--cite", "a.py:2", "--quote", "return 1", "--repo", str(repo)) == 0
    s = state()
    assert s["cause_layer"] == "code" and s["items"][2]["status"] == "done"
    assert "no browser needed" in capsys.readouterr().err


def test_a_front_end_cause_with_staging_blocked_keeps_the_run(repo, tmp_path, capsys):
    fe = _ui_repo(tmp_path)
    _start(tmp_path)
    _ready(state(), tmp_path, status="login_failed")
    red = "git show origin/main:apps/lxp/tabs.html | grep -q editMode && { echo 'RESULTS HIDDEN IN EDIT MODE'; exit 1; }"
    step("done", "3", "PD-1", "--run", red, "--expect", "fail", "--symptom", "RESULTS HIDDEN", "--cwd", str(fe), "--static")
    step("done", "5", "PD-1", "--cite", "apps/lxp/tabs.html:1", "--quote", "editMode", "--repo", str(fe))
    assert state()["items"][2]["status"] == "done" and "probe found staging login_failed" in capsys.readouterr().err


def test_the_layer_comes_from_the_cited_paths():
    def s_with(*paths):
        return {"kind": "bug", "items": [{"id": n, "status": "done", "evidence": [{"kind": "cite", "ok": True, "path": p, "repo": "/r/Degreed"} for p in paths] if n == 5 else []}
                                         for n in range(1, 16)]}
    assert cl.cause_layer(s_with("trunk/Degreed.Common.Standard/Orchestrators/QuizOrchestrator.cs")) == "code"
    assert cl.cause_layer(s_with("backend/app/quiz.py", "trunk/x.sql")) == "code"
    assert cl.cause_layer(s_with("trunk/x.cs", "libs/lxp/quiz/result.component.html")) == "ui"
    assert cl.cause_layer(s_with("apps/lxp/src/app/x.component.ts")) == "ui"
    assert cl.cause_layer(s_with("apps/lxp/src/app/x.component.spec.ts")) == "code"


def test_a_ready_probe_records_the_stack_clones(repo, tmp_path):
    _start(tmp_path)
    root = tmp_path / "stack"
    git_dir = root / "Degreed" / ".git"
    git_dir.mkdir(parents=True)
    out = cl.probe("PD-1", state(), browser=lambda: {"ready": True, "origins": [{"origin": "https://staging.degreed.com", "status": "ready"}]}, stack_root=root,
                   stacks=lambda: {"free": ["sw-1"], "claimed": {}, "docker": {"running": True}})
    assert "ready to use: sw-1 is running and free" in out and state()["probe"]["stack_clones"] == ["Degreed"]


def test_a_browser_confirmed_bug_proves_the_fix_by_its_test_alone(repo, tmp_path):
    _start(tmp_path)
    step("done", "3", "PD-1", "--repro", str(_repro(tmp_path)))
    sp = cl.spec(state(), 11)
    assert cl.needs(sp, state()) == ["run:pass"]          # no command to rerun from item 3: the fix is shown in the browser after it


def _facts(*a):
    return step("facts", "PD-1", *a)


def test_phase_1_lists_every_missing_data_point_and_item_9_waits_for_it(repo, tmp_path, monkeypatch, capsys):
    from test_checklist import record_phase1  # noqa: F401
    close_until(8, repo, tmp_path)
    s = state()
    cl.apply_plan("PD-1", s)
    assert cl.current(s)["id"] == 9
    assert step("done", "9", "PD-1", "--worktree", str(repo)) == 1
    assert "record the data points first" in capsys.readouterr().err
    assert _facts() == 1
    err = capsys.readouterr().err
    for p in ("--repo NAME", "--proof AC1", "step probe", "--datadog", "--docs"):
        assert p in err, p


def test_phase_1_checks_what_the_agent_names(repo, tmp_path, monkeypatch, capsys):
    close_until(8, repo, tmp_path)
    cl.probe("PD-1", state(), browser=lambda: {"ready": True, "origins": [{"origin": "https://staging.degreed.com", "status": "ready"}]}, stack_root=tmp_path / "none")
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    assert _facts("--repo", "nope", "--proof", "AC1=maybe", "--datadog", "query=service:x", "--docs", "wt:kb/missing.md") == 1
    err = capsys.readouterr().err
    assert "no clone" in err and "one of unit|browser-local" in err and "missing env, window, count" in err and "doc on origin/main" in err
    git(repo, "checkout", "-q", "main")
    (repo / ".claude" / "agents").mkdir(parents=True)
    (repo / ".claude" / "agents" / "angular-expert.md").write_text("x")
    (repo / "CLAUDE.md").write_text("rules")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "agents")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "checkout", "-q", "shipwright/PD-1")
    assert _facts("--repo", "wt", "--proof", "AC1=browser-local", "--proof", "AC2=unit",
                  "--datadog", "query=service:lxp @msg:switch; env=staging; window=7d; count=0; first=none", "--docs", "wt:CLAUDE.md", "--answers", str(write_answers(repo))) == 0
    out = capsys.readouterr().out
    assert "build with its own agents angular-expert" in out and "read its CLAUDE.md first" in out and "local stack is not set up" in out
    p1 = json.loads((cl.task_dir("PD-1") / "phase1.json").read_text())
    assert p1["P6_proof"] == {"AC1": "browser-local", "AC2": "unit"} and p1["datadog"]["count"] == "0" and p1["P7_gap"]


def test_phase_1_stops_on_an_undecided_person_decision(repo, tmp_path, monkeypatch, capsys):
    _start(tmp_path, ticket="Deleting a user must also delete their personal data and chat history")
    red = "python3 -B -c 'import sys; sys.path.insert(0, \".\"); from a import f; assert f() == 2'"
    step("done", "3", "PD-1", "--run", red, "--expect", "fail", "--symptom", "AssertionError", "--cwd", str(repo))
    step("done", "5", "PD-1", "--cite", "a.py:2", "--quote", "return 1", "--repo", str(repo))
    cl.probe("PD-1", state(), browser=lambda: {"ready": True, "origins": [{"origin": "https://staging.degreed.com", "status": "ready"}]}, stack_root=tmp_path / "none")
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    base = ["--repo", "wt", "--proof", "AC1=unit", "--datadog-none", "a library function with no service logs", "--docs-none", "no doc describes f", "--answers", str(write_answers(repo))]
    assert _facts(*base) == 1 and "privacy decision" in capsys.readouterr().err
    assert _facts(*base, "--decided", "Product (A. Owner) decided on 2026-11-18: delete on removal") == 0


def test_a_commit_in_the_plugins_own_repo_is_not_a_fix(tmp_path, monkeypatch):
    """AIDATASCI-5083 run: a TODO line in shipwright-plugin naming the ticket started the confirm checklist as if the bug were fixed."""
    for name, url in (("shipwright-plugin", "https://github.com/x/shipwright-plugin.git"), ("Degreed", "https://github.com/degreed/Degreed.git")):
        d = tmp_path / name
        d.mkdir()
        git(d, "init", "-q", "-b", "main")
        git(d, "commit", "-q", "--allow-empty", "-m", "%s mentions AIDATASCI-5083" % name)
        git(d, "remote", "add", "origin", url)
        git(d, "update-ref", "refs/remotes/origin/main", "HEAD")
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path))
    hits = cl.main_commits("AIDATASCI-5083")
    assert len(hits) == 1 and hits[0].startswith("Degreed ")


def test_hook_events_without_a_key_join_the_ticket_by_session(monkeypatch):
    import telemetry
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-run")
    telemetry.emit("step_closed", key="PD-1", item=1)
    telemetry.emit("session_usage", key="", turns=3, input_tokens=10, output_tokens=5)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-other")
    telemetry.emit("session_usage", key="", turns=9, input_tokens=99, output_tokens=99)
    rows = telemetry.load(key="PD-1")
    assert [r["event"] for r in rows] == ["step_closed", "session_usage"] and telemetry.summary(rows)["usage"]["turns"] == 3


def test_start_records_the_plugin_version_and_the_repos_it_did_not_search(tmp_path, monkeypatch):
    d = tmp_path / "shipwright-plugin"
    d.mkdir()
    git(d, "init", "-q", "-b", "main")
    git(d, "commit", "-q", "--allow-empty", "-m", "TODO: park PD-1")
    git(d, "remote", "add", "origin", "https://example.test/x/tools.git")      # a name that does not say plugin
    (d / "plugins" / "shipwright" / ".claude-plugin").mkdir(parents=True)
    (d / "plugins" / "shipwright" / ".claude-plugin" / "plugin.json").write_text("{}")
    git(d, "add", ".")
    git(d, "commit", "-qm", "manifest")
    git(d, "update-ref", "refs/remotes/origin/main", "HEAD")
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path))
    s = cl.start("PD-1", "bug")
    assert s["kind"] == "bug"
    pad = (cl.task_dir("PD-1") / "scratchpad.md").read_text()
    assert "plugin %s" % cl.plugin_version() in pad and "not searched (the plugin's own repo): shipwright-plugin" in pad


def test_a_test_written_after_the_fix_is_proven_red_on_mains_code(repo, tmp_path, capsys):
    close_until(10, repo, tmp_path)
    (repo / "a.py").write_text("def f():\n    return 2\n")              # the fix came first
    (repo / "test_f.py").write_text("import sys\nsys.path.insert(0, '.')\nfrom a import f\nassert f() == 2, 'f returned %s' % f()\n")
    cmd = "python3 -B test_f.py"
    assert step("done", "10", "PD-1", "--red-on-main", cmd, "--test", "test_f.py", "--symptom", "f returned 1") == 0
    it = state()["items"][9]
    assert it["status"] == "done" and it["evidence"][0]["red_on_main"] and it["evidence"][0]["files"]["test_f.py"]
    base = Path(it["evidence"][0]["cwd"])
    assert not (base / "test_f.py").exists() and "return 1" in (base / "a.py").read_text()    # the copy is main's code again
    assert step("done", "11", "PD-1", "--run", cmd, "--expect", "pass", "--cwd", str(repo)) == 0


def test_a_test_that_passes_on_mains_code_is_refused(repo, tmp_path):
    close_until(10, repo, tmp_path)
    (repo / "test_g.py").write_text("assert True\n")
    step("done", "10", "PD-1", "--red-on-main", "python3 -B test_g.py", "--test", "test_g.py", "--symptom", "AssertionError")
    it = state()["items"][9]
    assert it["status"] == "open" and "exit 0" in it["evidence"][-1]["why"]
