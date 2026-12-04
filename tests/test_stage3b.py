"""Stage 3b of the redesign: gates judged against main, changed code run by a test, the PR's proof written by the CLI.

PD-138652: the only automatic Jest gate covered apps/lxp, the change was in a library, the gate said "skipped" and counted as a pass, and no gate ran a
unit test at all."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import sw  # noqa: E402

JEST = """FAIL libs/lxp/quiz/configure-stage.component.spec.ts
  ● ConfigureStage › disables the switch
Tests:       1 failed, 124 passed, 125 total
"""
PYTEST = "FAILED tests/test_a.py::test_x - AssertionError\n1 failed, 30 passed in 2.1s\n"
DOTNET = "  Failed Degreed.Tests.QuizTests.KeepsGradedTotal [12 ms]\nFailed!  - Failed:     1, Passed:   220, Skipped: 0\n"


def test_failing_tests_are_read_from_jest_pytest_and_dotnet():
    assert sw._failed_ids(JEST) == ["jest:libs/lxp/quiz/configure-stage.component.spec.ts"]
    assert sw._failed_ids(PYTEST) == ["tests/test_a.py::test_x"]
    assert sw._failed_ids(DOTNET) == ["dotnet:Degreed.Tests.QuizTests.KeepsGradedTotal"]


def test_the_number_of_tests_that_ran_is_read_from_the_runner():
    assert sw.tests_ran(JEST) == 125 and sw.tests_ran(PYTEST) == 30 and sw.tests_ran(DOTNET) == 220
    assert sw.tests_ran("No tests found, exiting with code 1") == 0


def test_a_test_runner_must_be_a_command_not_a_word_in_an_echo():
    assert sw.TEST_RUNNER.search("npx jest --config libs/x/jest.config.ts libs/x/a.spec.ts")
    assert sw.TEST_RUNNER.search("/r/.venv/bin/python -m pytest -q tests/")
    assert sw.TEST_RUNNER.search("cd libs && npx nx test lxp-quiz")
    assert not sw.TEST_RUNNER.search("echo jest; echo '125 passed'")


def _task():
    return {"ticket": "PD-1", "gates": {}, "required_gates": []}


def test_changed_code_that_no_test_gate_ran_fails_until_a_covering_test_runs(tmp_path):
    t = _task()
    t["gates"]["jest-related-lxp"] = {"exit": 0, "skipped": True}
    cmds = {"jest-related-lxp": "npx jest --findRelatedTests {changed:apps/lxp/src/**/*.ts}", "lint": "npx nx affected -t lint"}
    files = ["libs/lxp/quiz/configure-stage.component.ts", "libs/lxp/quiz/configure-stage.component.spec.ts"]
    out = sw.cover_change(t, tmp_path, cmds, files)
    assert "FAIL" in out and "dgx-test-runner" in out and "tests-for-change" in t["required_gates"] and t["gates"]["tests-for-change"]["exit"] == 1
    assert "not a test runner" in sw.cover_change(t, tmp_path, cmds, files, "echo 125 passed") + t["gates"]["tests-for-change"]["tail"]
    (tmp_path / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    out = sw.cover_change(t, tmp_path, cmds, files, "%s -m pytest -q -p no:cacheprovider test_ok.py" % sys.executable)
    assert "pass (1 test(s) ran)" in out and t["gates"]["tests-for-change"]["exit"] == 0


def test_a_change_with_no_code_or_a_test_gate_that_ran_needs_nothing_more(tmp_path):
    t = _task()
    assert "no code changed" in sw.cover_change(t, tmp_path, {}, ["README.md", "kb/x.md"])
    t["gates"]["unit"] = {"exit": 0}
    out = sw.cover_change(t, tmp_path, {"unit": "npx jest libs/x"}, ["libs/x/a.ts"])
    assert "covered by unit" in out and "tests-for-change" not in t["required_gates"]


def _gh(checks):
    import json
    import subprocess

    def fake(cmd, **k):
        if cmd[:3] == ["gh", "pr", "view"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"state": "OPEN", "isDraft": True, "headRefOid": "abc", "url": cmd[3]}), stderr="")
        if cmd[:3] == ["gh", "pr", "checks"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(checks), stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    return fake


def test_a_failing_ci_check_on_the_pr_head_keeps_the_pr_item_open():
    import checklist as cl
    e = cl.check_pr("https://github.com/degreed/fe-workspace/pull/1", "", _gh([{"name": "lint", "bucket": "pass"}, {"name": "unit-tests", "bucket": "fail"}]))
    assert not e["ok"] and "unit-tests" in e["why"] and "CI fails" in e["why"]
    e = cl.check_pr("https://github.com/degreed/fe-workspace/pull/1", "", _gh([{"name": "lint", "bucket": "pass"}, {"name": "build", "bucket": "pending"}]))
    assert e["ok"] and e["ci"] == {"passing": 1, "pending": 1, "failing": [], "awaiting_person": []} and "1 pending" in cl._brief(e)


def test_the_pr_proof_comes_from_the_checklist_evidence(tmp_path):
    import checklist as cl
    from test_checklist import close_until, git, repo, step  # noqa: F401
    import subprocess
    wt = tmp_path / "wt"
    seed = tmp_path / "seed"
    seed.mkdir()
    for c in (["init", "-q", "-b", "main"],):
        subprocess.run(["git"] + c, cwd=seed, check=True)
    (seed / "a.py").write_text("def f():\n    return 1\n")
    subprocess.run(["git", "add", "."], cwd=seed, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"], cwd=seed, check=True)
    subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(tmp_path / "origin.git")], check=True)
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(wt)], check=True)
    subprocess.run(["git", "checkout", "-qb", "shipwright/PD-1"], cwd=wt, check=True)
    red = close_until(11, wt, tmp_path)
    (wt / "a.py").write_text("def f():\n    return 2\n")
    step("done", "11", "PD-1", "--run", red, "--expect", "pass", "--cwd", str(wt))
    step("done", "11", "PD-1", "--run", red + " # the test", "--expect", "pass", "--cwd", str(wt))
    text ="\n".join(cl.proof_lines("PD-1"))
    assert "How the bug was confirmed" in text and "`python3 -B -c" in text and "The bug's test" in text and "Green on the fix" in text
    assert "Left out by this ticket's plan" in text and "item 4 Minimise the repro" in text
    t = {"ticket": "PD-1", "criteria": {"text": "AC1: f returns 2", "approved_by": "Pat"}, "gates": {"tests-for-change": {"exit": 0, "cmd": "npx jest x", "tests": 12}},
         "browser_ready": {"origins": [{"origin": "https://localhost:44330", "status": "ready"}]}}
    block = sw.evidence_block(t, "a" * 40)
    assert "Written by the Shipwright CLI" in block and "How the bug was confirmed" in block and "12 test(s) ran" in block and "localhost:44330: ready" in block


REVIEW = '{"subtype": "success", "is_error": false, "structured_output": {"standards": [], "spec": [], "verdict": "pass"}}'


def _claude(out=REVIEW, code=0, seen=None):
    import subprocess

    def fake(cmd, **k):
        if cmd[0] == "claude":
            if seen is not None:
                seen.append(cmd)
            return subprocess.CompletedProcess(cmd, code, stdout=out, stderr="")
        return subprocess.run(cmd, **k)
    return fake


def test_the_cli_starts_the_reviewer_and_stamps_its_report(tmp_path):
    import checklist as cl
    seen = []
    t = {"ticket": "PD-1", "criteria": {"text": "AC1: the switch is disabled"}}
    res = sw.review_run(t, tmp_path, run=_claude(seen=seen))
    assert res["ok"] and res["verdict"] == "pass"
    head = (tmp_path / ".shipwright" / "review.md").read_text().splitlines()[0]
    assert head.startswith("<!-- shipwright:review tree=") and "verdict=pass" in head
    prompt = seen[0][2]
    assert "AC1: the switch is disabled" in prompt and "not given the author's reasoning" in prompt and "Write" not in seen[0][seen[0].index("--allowedTools") + 1]
    bad = sw.review_run(t, tmp_path, run=_claude(out="looks good"))
    assert not bad["ok"] and "no structured review" in bad["text"]          # free text is never parsed as a review


def test_item_13_takes_only_the_clis_review_of_the_current_code(tmp_path):
    import checklist as cl
    from test_checklist import close_until, step, state  # noqa: F401
    import subprocess
    wt = tmp_path / "wt"
    seed = tmp_path / "seed"
    seed.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=seed, check=True)
    (seed / "a.py").write_text("def f():\n    return 1\n")
    subprocess.run(["git", "add", "."], cwd=seed, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"], cwd=seed, check=True)
    subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(tmp_path / "origin.git")], check=True)
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(wt)], check=True)
    subprocess.run(["git", "checkout", "-qb", "shipwright/PD-1"], cwd=wt, check=True)
    red = close_until(11, wt, tmp_path)
    (wt / "a.py").write_text("def f():\n    return 2\n")
    step("done", "11", "PD-1", "--run", red, "--expect", "pass", "--cwd", str(wt))
    step("done", "11", "PD-1", "--run", red + " # the test", "--expect", "pass", "--cwd", str(wt))
    step("done", "12", "PD-1", "--run", "true", "--expect", "pass", "--cwd", str(wt), "--clean", "DEBUG-")
    hand = tmp_path / "hand.md"
    hand.write_text("## Standards\nnone\n## Spec\nnone\nVERDICT: pass\n")
    step("done", "13", "PD-1", "--file", str(hand))
    assert "not a review the CLI started" in state()["items"][12]["evidence"][-1]["why"]
    sw.review_run({"ticket": "PD-1"}, wt, run=_claude())
    step("done", "13", "PD-1", "--file", str(wt / ".shipwright" / "review.md"))
    assert not any("not a review" in e.get("why", "") for e in state()["items"][12]["evidence"][1:])
    (wt / "a.py").write_text("def f():\n    return 2  # changed again\n")
    step("done", "13", "PD-1", "--file", str(wt / ".shipwright" / "review.md"))
    assert state()["items"][10]["status"] == "open"             # the code changed: the fix is proven again before any review counts


def test_after_two_fix_rounds_the_item_is_handed_over(tmp_path):
    import checklist as cl
    from test_checklist import step  # noqa: F401
    cl.start("PD-1", "bug")
    s = cl.load("PD-1")
    s["items"][0]["failed_proofs"] = 3
    cl.save("PD-1", s)
    import io
    import contextlib
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert step("done", "1", "PD-1", "--file", str(tmp_path)) == 1
    assert "fix rounds" in err.getvalue() and "--ask stuck" in err.getvalue()


def _proven_fix(tmp_path):
    import subprocess
    from test_checklist import close_until, step
    wt, seed = tmp_path / "wt", tmp_path / "seed"
    seed.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=seed, check=True)
    (seed / "a.py").write_text("def f():\n    return 1\n")
    subprocess.run(["git", "add", "."], cwd=seed, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"], cwd=seed, check=True)
    subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(tmp_path / "origin.git")], check=True)
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(wt)], check=True)
    subprocess.run(["git", "checkout", "-qb", "shipwright/PD-1"], cwd=wt, check=True)
    red = close_until(11, wt, tmp_path)
    (wt / "a.py").write_text("def f():\n    return 2\n")
    prove = lambda: [step("done", "11", "PD-1", "--run", red + tail, "--expect", "pass", "--cwd", str(wt)) for tail in ("", " # the test")][-1]
    assert prove() == 0
    return wt, prove


def test_review_fixes_and_main_merges_that_stay_green_never_hit_the_round_cap(tmp_path):
    """PD-140255 and PD-140451 (2026-12-04): two review rounds and a merge of main reopened item 11 three times, every proof passed, and the cap
    refused to close it, so no PR could be opened. A reopening is proven again; it is not a failed round."""
    from test_checklist import state
    wt, prove = _proven_fix(tmp_path)
    for i in range(4):
        (wt / "a.py").write_text("def f():\n    return 2  # review round %d\n" % i)
        assert prove() == 0
        assert state()["items"][10]["status"] == "done" and state()["items"][10]["reopens"] == i + 1


def test_a_fix_whose_proof_keeps_failing_after_it_was_proven_is_handed_over(tmp_path):
    import io
    import contextlib
    from test_checklist import state
    wt, prove = _proven_fix(tmp_path)
    for i in range(3):
        (wt / "a.py").write_text("def f():\n    return 3  # attempt %d\n" % i)
        assert prove() == 1 and prove() == 1                     # the same code run again is the same round
        assert state()["items"][10]["failed_proofs"] == i + 1
    (wt / "a.py").write_text("def f():\n    return 2\n")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert prove() == 1
    assert "fix rounds" in err.getvalue() and "--ask stuck" in err.getvalue()


def test_a_ticket_closed_without_a_fix_is_not_sent_to_the_confirm_checklist(tmp_path, monkeypatch):
    import checklist as cl
    import resume
    monkeypatch.setattr(resume, "finished", lambda key: {"status": "closed", "pr": ""})
    monkeypatch.setattr(cl, "main_commits", lambda key, run=None: [])
    monkeypatch.setattr(cl, "open_prs", lambda key, run=None, own=(): [])
    assert cl.already_fixed("AIDATASCI-5226") == ""
    monkeypatch.setattr(resume, "finished", lambda key: {"status": "done", "pr": "https://github.com/degreed/fe-workspace/pull/9"})
    assert "already finished" in cl.already_fixed("AIDATASCI-5226")


def test_the_reviewer_answers_in_validated_fields_with_shipwright_off(tmp_path):
    import json
    import subprocess
    seen = []

    def fake(cmd, **k):
        if cmd[0] == "claude":
            seen.append((cmd, k.get("env") or {}))
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"subtype": "success", "is_error": False, "structured_output": {
                "standards": [], "spec": [{"where": "a.ts:3", "finding": "AC2 not covered", "blocking": True}], "verdict": "pass"}}), stderr="")
        return subprocess.run(cmd, **k)
    res = sw.review_run({"ticket": "PD-1", "criteria": {"text": "AC1: x\nAC2: y"}}, tmp_path, run=fake)
    cmd, env = seen[0]
    assert "--json-schema" in cmd and '"shipwright@degreed-harness": false' in cmd[cmd.index("--settings") + 1] and env.get("SHIPWRIGHT_REVIEWER") == "1"
    assert res["ok"] and res["verdict"] == "findings"                      # a blocking finding is findings whatever the summary says
    body = (tmp_path / ".shipwright" / "review.md").read_text()
    assert "verdict=findings" in body.splitlines()[0] and "## Spec\n- BLOCKING a.ts:3: AC2 not covered" in body and "## Standards\nnone" in body
    bad = sw.review_run({"ticket": "PD-1"}, tmp_path, run=lambda c, **k: subprocess.CompletedProcess(c, 0, stdout=json.dumps({"subtype": "error_max_turns", "is_error": True}), stderr=""))
    assert not bad["ok"] and "no structured review" in bad["text"]


def test_hooks_stand_down_in_the_reviewer_session(monkeypatch, capsys):
    import io
    import json
    import finish_gate
    import prompt_hint
    import session_start
    monkeypatch.setenv("SHIPWRIGHT_REVIEWER", "1")
    for mod in (finish_gate, prompt_hint, session_start):
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"session_id": "x", "cwd": "/tmp", "prompt": "fix PD-1"})))
        assert mod.main() == 0
    assert capsys.readouterr().out == ""


def test_a_test_path_outside_the_worktree_is_refused_and_an_absolute_one_inside_is_used(tmp_path):
    import checklist as cl
    import pytest
    wt = tmp_path / "wt"
    (wt / "src").mkdir(parents=True)
    (wt / "src" / "a.spec.ts").write_text("x")
    assert cl.inside(str(wt), str(wt / "src" / "a.spec.ts")) == "src/a.spec.ts"
    assert cl.inside(str(wt), "src/a.spec.ts") == "src/a.spec.ts"
    for bad in ("../x.ts", str(tmp_path / "other.ts"), "/etc/hosts"):
        with pytest.raises(cl.StepError, match="outside"):
            cl.inside(str(wt), bad)
