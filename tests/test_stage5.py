"""Stage 5, from AIDATASCI-5423 run 1 (2026-11-19): an eval scenario's rule was blocked as a "prompts" decision, and a model replay could not run
because nothing said the repo's env file holds dev keys. The person: "Not ask-class: build it" and "I record it once"."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402
import guard  # noqa: E402
import profiles  # noqa: E402
import sw  # noqa: E402
from test_checklist import close_until, git, record_phase1, repo, state, step  # noqa: E402,F401


def test_test_code_paths():
    for p in ("backend/tests/pytest_llm_eval/test_data/ui_test_scenarios.json", "apps/lxp/a.component.spec.ts", "backend/tests/conftest.py",
              "evals/cases/x.yaml", "pkg/foo_test.go", "tests/test_x.py"):
        assert cl.test_only(p), p
    for p in ("backend/app/llm/roleplay_prompts.py", "app/latest/x.py", "src/contest.py", "apps/lxp/a.component.ts"):
        assert not cl.test_only(p), p


def test_a_fix_only_in_test_code_is_never_ask_class(repo, tmp_path, capsys):
    close_until(8, repo, tmp_path)
    record_phase1(repo)
    s = state()
    cl.apply_plan("PD-1", s)
    s["phase1"]["answers"]["fix_place"]["cites"] = [{"path": "backend/tests/pytest_llm_eval/test_data/ui_test_scenarios.json", "line": 20}]
    cl.save("PD-1", s)
    assert step("block", "9", "PD-1", "--ask", "prompts", "--reason", "The scenario rule is prompt text nobody has decided to change.") == 1
    assert "only in test code" in capsys.readouterr().err
    s = state()
    s["phase1"]["answers"]["fix_place"]["cites"] = [{"path": "backend/app/llm/roleplay_prompts.py", "line": 40}]
    cl.save("PD-1", s)
    assert step("block", "9", "PD-1", "--ask", "prompts", "--reason", "The shared roleplay prompt is text every persona reads.") == 0


def test_only_the_person_marks_dev_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    assert "only the person" in guard.check_command("shipwright profile dev-env --repo degreed-coach-builder --file backend/.env --by me", str(tmp_path))
    assert guard.check_command("shipwright profile dev-env", str(tmp_path)) is None              # listing is fine
    row = profiles.mark_dev_env("degreed-coach-builder", "backend/.env", "Praveen", "2026-11-19")
    assert row == {"file": "backend/.env", "by": "Praveen", "at": "2026-11-19"}
    assert "values" not in json.dumps(profiles.dev_envs())
    for bad in (("x y", "a/.env", "me"), ("r", "/etc/.env", "me"), ("r", "../.env", "me"), ("r", "a/.env", " ")):
        try:
            profiles.mark_dev_env(*bad, "2026-11-19")
            raise AssertionError(bad)
        except profiles.ProfileError:
            pass


def test_the_probe_reports_model_replay(repo, tmp_path, monkeypatch):
    close_until(1, repo, tmp_path)
    s = state()
    ready = lambda: {"ready": True, "origins": [{"origin": "https://staging.degreed.com", "status": "ready"}]}  # noqa: E731
    out = cl.probe("PD-1", s, browser=ready, stack_root=tmp_path / "none")
    assert "no env file is marked dev keys only" in out
    profiles.mark_dev_env("degreed-coach-builder", "backend/.env", "Praveen", "2026-11-19")
    out = cl.probe("PD-1", state(), browser=ready, stack_root=tmp_path / "none")
    assert "degreed-coach-builder uses backend/.env (dev keys only, said Praveen" in out
    assert state()["probe"]["model_replay"]["degreed-coach-builder"]["file"] == "backend/.env"


def _dev_repo(tmp_path, monkeypatch):
    """A clone named cb with backend/.env marked dev keys only (the person's mark), under a repos root the CLI reads."""
    root = tmp_path / "repos"
    (root / "cb" / "backend").mkdir(parents=True)
    (root / "cb" / "backend" / ".env").write_text("MODEL_KEY='dev-123'\n# a comment\nexport MODEL_URL=https://dev.example\n")
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(root))
    profiles.mark_dev_env("cb", "backend/.env", "Praveen", "2026-11-19")
    return root


def _fake_model(bad_every):
    """A replay command stand-in: with the keys it fails every `bad_every`-th trial; without them it errors, as a real model call does."""
    calls = {"n": 0}

    class R:
        def __init__(self, rc):
            self.returncode, self.stdout, self.stderr = rc, "", ""

    def run(cmd, shell=True, cwd=None, env=None, **k):
        if env.get("MODEL_KEY") != "dev-123":
            return R(2)
        calls["n"] += 1
        return R(1 if bad_every and calls["n"] % bad_every == 0 else 0)
    return run


def test_a_replay_runs_the_model_with_the_marked_keys_and_a_control(tmp_path, monkeypatch):
    _dev_repo(tmp_path, monkeypatch)
    s = {"items": [{"id": 3, "evidence": []}]}
    e = cl.check_replay("python replay.py", "fail", 10, str(tmp_path), "cb", s, run=_fake_model(1))    # every trial bad on main
    assert e["ok"] and e["bad"] == 10 and e["control_exit"] == 2 and e["replay"] and "dev-123" not in json.dumps(e)
    assert not cl.check_replay("python replay.py", "fail", 10, str(tmp_path), "cb", s, run=_fake_model(0))["ok"]   # main looks fine: no red
    s["items"][0]["evidence"] = [e]
    assert cl.check_replay("python replay.py", "pass", 10, str(tmp_path), "cb", s, run=_fake_model(0))["ok"]          # fixed: 0 of 10
    assert "still showed" in cl.check_replay("python replay.py", "pass", 10, str(tmp_path), "cb", s, run=_fake_model(3))["why"]
    passes_anyway = lambda cmd, **k: type("R", (), {"returncode": 0})()     # noqa: E731  never calls a model
    assert "never called the model" in cl.check_replay("echo ok", "pass", 10, str(tmp_path), "cb", s, run=passes_anyway)["why"]
    assert "at least 5" in cl.check_replay("x", "fail", 2, str(tmp_path), "cb", s, run=_fake_model(1))["why"]
    assert "no env file" in cl.check_replay("x", "fail", 10, str(tmp_path), "other", s, run=_fake_model(1))["why"]


def test_phase1_reopens_item_3_for_a_replay_and_a_plain_run_is_refused(tmp_path, monkeypatch):
    _dev_repo(tmp_path, monkeypatch)
    s = {"items": [{"id": 3, "title": "red", "status": "done", "evidence": [{"kind": "run", "ok": True, "expect": "fail", "cmd": "pytest t.py"}]}],
         "phase1": {"P6_proof": {"AC1": "eval"}, "P4_repos": [{"repo": "cb"}]}, "probe": {"model_replay": profiles.dev_envs()}}
    monkeypatch.setattr(cl, "journal", lambda *a, **k: None)
    assert cl.replay_needed(s) == "cb"
    assert "replay of the real model" in cl.decide_replay("NEW-1", s)
    three = s["items"][0]
    assert three["status"] == "open" and three["evidence"] == [] and three["needs_replay"]
    s["phase1"]["P6_proof"] = {"AC1": "unit"}
    assert cl.replay_needed(s) == ""


def test_a_replay_is_recorded_through_step_done(repo, tmp_path, monkeypatch, capsys):
    """AIDATASCI-5423 run 4: the CLI crashed recording a replay (its evidence had no `exit`); the run had to block item 3 as stuck."""
    _dev_repo(tmp_path, monkeypatch)
    trial = tmp_path / "trial.py"
    trial.write_text("import os, sys\nsys.exit(1 if os.environ.get('MODEL_KEY') == 'dev-123' else 2)\n")   # with the key: the bug shows
    close_until(3, repo, tmp_path)
    s = state()
    s["phase1"] = {"P6_proof": {"AC1": "eval"}, "P4_repos": [{"repo": "cb"}]}
    s["probe"] = {"model_replay": profiles.dev_envs()}
    cl.item(s, 3)["needs_replay"] = "replay needed"
    cl.save("PD-1", s)
    step("done", "3", "PD-1", "--run", "%s %s" % (sys.executable, trial), "--expect", "fail", "--cwd", str(tmp_path))
    assert cl.item(state(), 3)["status"] == "open"                                        # a plain run does not close it
    assert step("done", "3", "PD-1", "--replay", "%s %s" % (sys.executable, trial), "--replay-expect", "fail", "--runs", "5", "--repo", "cb",
                "--cwd", str(tmp_path)) == 0
    three = cl.item(state(), 3)
    rep = [e for e in three["evidence"] if e.get("replay")][0]
    assert three["status"] == "done" and rep["ok"] and rep["bad"] == 5 and rep["control_exit"] == 2
    assert "5 of 5 trials showed the bug" in cl._brief(rep)


def test_a_model_symptom_needs_an_eval_proof():
    qs = {q["id"]: q for q in cl.fix_questions()}
    assert "model says or does" in qs["model"]["ask"] and qs["model"]["cites"] >= 1


def test_a_static_red_is_not_repeated_at_item_11():
    sp = cl.template("bug")["items"][10]
    s = {"items": [{"id": 3, "status": "done", "evidence": [{"kind": "run", "ok": True, "expect": "fail", "static": True, "cmd": "git show origin/main:x"}]}]}
    assert cl.needs(sp, s) == list(sp["need_if_skipped"]["3"])
    s["items"][0]["evidence"][0].pop("static")
    assert cl.needs(sp, s) == list(sp["need"])


def test_a_report_found_not_valid_ends_the_run_and_is_not_built(repo, tmp_path, capsys):
    """Step 1 of docs/reasoning-plan.md: is the report right? 5086 run 1 took "capped at 4" as given."""
    close_until(8, repo, tmp_path)
    record_phase1(repo)
    s = state()
    cl.apply_plan("PD-1", s)
    assert step("block", "9", "PD-1", "--ask", "invalid", "--reason", "It works as designed according to the rule I found.") == 1
    assert "valid answer must start" in capsys.readouterr().err                 # only when the digest says so
    s = state()
    s["phase1"]["answers"]["valid"]["answer"] = "not valid: the cap is 5 in the backend rule; the editor message is stale."
    cl.save("PD-1", s)
    assert step("done", "9", "PD-1", "--worktree", str(repo)) == 1
    assert "nothing is built" in capsys.readouterr().err
    assert step("block", "9", "PD-1", "--ask", "invalid", "--reason", "The backend rule allows 5; the editor message saying 4 is stale.") == 0


def _src_answers(repo):
    """Answers whose else source is a.py:2 (the fixture's `return 1`) and whose fix_place cites another file."""
    cite = {"path": "a.py", "line": 2, "quote": "return 1", "repo": str(repo)}
    data = {"else": {"answer": "The wrong value is first made in f itself.", "cites": [cite], "source": dict(cite)},
            "fix_place": {"answer": "Clamp where the value shows.", "cites": [{"path": "b.py", "line": 1, "quote": "x", "repo": str(repo)}]}}
    out = {"else": {"answer": data["else"]["answer"], "cites": [cite]}, "fix_place": {"answer": "x", "cites": data["fix_place"]["cites"]}}
    return data, out


def test_the_fix_changes_the_source_the_else_answer_names(repo):
    """Step 1b of docs/reasoning-plan.md: 5086's runs found the author prompt and the generator, then clamped in the editor."""
    data, out = _src_answers(repo)
    errs = cl.source_rule(data, out)
    assert errs and "no fix_place cite is in that file" in errs[0]
    data["fix_place"]["answer"] += " Not in a.py: its generator is fine."            # prose naming the source does not count (5086 B2)
    assert cl.source_rule(data, out)
    out["fix_place"]["cites"].append({"path": "a.py", "line": 2, "quote": "return 1", "repo": str(repo)})
    assert cl.source_rule(data, out) == []                                             # the source fixed; the downstream clamp is extra
    (repo / "prompt.txt").write_text("Write 4-5 starters (max 4).\n")                 # a second place that makes the value: the prompt
    for cmd in (["add", "prompt.txt"], ["commit", "-qm", "prompt"], ["push", "-q", "origin", "HEAD:main"], ["fetch", "-q", "origin"]):
        git(repo, *cmd)                                                              # the fixture's git: an identity even where none is set (CI)
    data["else"]["source"] = [dict(data["else"]["source"]), {"path": "prompt.txt", "line": 1, "quote": "max 4", "repo": str(repo)}]
    errs = cl.source_rule(data, out)                                                   # two places make it (a generator and its prompt): both are fixed
    assert errs and "prompt.txt:1" in errs[0] and "a.py:2" not in errs[0]


def test_a_source_left_unchanged_needs_a_guarded_decision_and_blocks_item_9(repo):
    data, out = _src_answers(repo)
    data["fix_place"]["source_left"] = {"ask": "stuck", "why": "too much work to change the generator today"}
    assert cl.source_rule(data, out)                                                   # not a decision class
    data["fix_place"]["source_left"] = {"ask": "prompts", "why": "how many starters the generator asks for is not decided"}
    assert cl.source_rule(data, out) == [] and out["fix_place"]["source_left"]["ask"] == "prompts"
    s = {"phase1": {"answers": out}}
    assert cl.source_left(s)["ask"] == "prompts"


def test_the_else_answer_must_name_a_source(repo):
    data, out = _src_answers(repo)
    data["else"].pop("source")
    assert "needs `source`" in cl.source_rule(data, out)[0]
    data["else"]["source"] = {"outside": "short"}
    assert cl.source_rule(data, out)
    data["else"]["source"] = {"outside": "the fifth starter comes from the customer's saved data, outside any repo"}
    assert cl.source_rule(data, out) == [] and "outside" in out["else"]["source"]
    data["else"]["source"] = {"path": "a.py", "line": 2, "quote": "not there", "repo": str(repo)}
    assert "not on origin/main" in cl.source_rule(data, out)[0]


def test_item_9_refuses_to_build_when_the_source_is_left_for_a_decision(repo, tmp_path, capsys):
    close_until(8, repo, tmp_path)
    record_phase1(repo)
    s = state()
    cl.apply_plan("PD-1", s)
    s["phase1"]["answers"]["fix_place"]["source_left"] = {"ask": "prompts", "why": "the generator's count is not decided anywhere"}
    cl.save("PD-1", s)
    assert step("done", "9", "PD-1", "--worktree", str(repo)) == 1
    assert "nothing is built on a downstream check" in capsys.readouterr().err


def _reviewer(sr, calls=None):
    """A stand-in for the fresh source reviewer (`claude -p`): returns `sr` as its structured answer; git calls run for real."""
    def run(cmd, **k):
        if cmd and cmd[0] == "claude":
            if calls is not None:
                calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"structured_output": sr}), "")
        return subprocess.run(cmd, **k)
    return run


def _phase1_without_check(repo, tmp_path):
    close_until(8, repo, tmp_path)
    record_phase1(repo)
    s = state()
    cl.apply_plan("PD-1", s)
    s["source_checks"] = []
    cl.save("PD-1", s)
    return s


def _place(repo, covered=True, quote="return 1", line=2, path="a.py", model=False):
    return {"repo": repo.name, "path": path, "line": line, "quote": quote, "what": "makes the value", "covered": covered, "model_output": model}


def test_item_9_opens_on_a_confirmed_recheck_and_the_reviewer_reads_only(repo, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    _phase1_without_check(repo, tmp_path)
    assert step("done", "9", "PD-1", "--worktree", str(repo)) == 1
    assert "step source-check" in capsys.readouterr().err
    calls = []
    out = cl.source_check("PD-1", state(), run=_reviewer({"verdict": "confirmed", "why": "only f makes it", "producers": [_place(repo)]}, calls))
    assert "confirmed" in out and "Bash(git -C * grep *)" in calls[0][calls[0].index("--allowedTools") + 1]
    assert step("done", "9", "PD-1", "--worktree", str(repo)) == 0


def test_the_read_patterns_allow_every_read_form_and_no_write():
    """hq-R3 (2026-11-20): "Bash was denied in this session", two empty verdicts."""
    for ok in ("git grep -n x origin/main", "git -C Degreed show origin/main:a.cs", "git -C Degreed log origin/main -- a.cs",
               "git -C fe-workspace ls-tree -r origin/main", "git blame origin/main -- a.py"):
        assert cl.read_allowed(ok), ok
    for bad in ("git push origin x", "git -C Degreed push origin x", "cd Degreed && git commit -m x", "rm -rf x", "git -C a checkout b",
                "cd Degreed && git log origin/main"):          # Claude Code refuses a command that starts with cd (a real call, 2026-11-20)
        assert not cl.read_allowed(bad), bad


def test_an_empty_verdict_is_a_failed_check_and_not_a_round(repo, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    _phase1_without_check(repo, tmp_path)
    empty = _reviewer({"verdict": "incomplete", "why": "Bash was denied in this session", "producers": []})
    out = cl.source_check("PD-1", state(), run=empty)
    assert "failed" in out and "does not count as a round" in out
    assert cl._counted(state()) == []
    cl.source_check("PD-1", state(), run=empty)
    assert step("done", "9", "PD-1", "--worktree", str(repo)) == 1
    assert "broken tool" in capsys.readouterr().err


def test_a_value_a_model_makes_is_covered_only_where_its_output_is_read(repo, tmp_path, monkeypatch):
    """hq-R2: the reviewer counted the generator as covered by the corrected prompt; a model can still return 5."""
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    _phase1_without_check(repo, tmp_path)
    s = state()
    s["phase1"]["answers"]["fix_place"]["cites"] = [{"path": "README.md", "line": 1, "repo": str(repo)}]
    cl.save("PD-1", s)
    rec = cl.store_source_check("PD-1", state(), {"verdict": "confirmed", "why": "the prompt fix covers it",
                                                  "producers": [_place(repo, covered=True, model=True)]})
    assert rec["verdict"] == "incomplete" and rec["producers"][0]["covered"] is False


def _push_file(repo, name, text):
    (repo / name).write_text(text)
    for cmd in (["add", name], ["commit", "-qm", name], ["push", "-q", "origin", "HEAD:main"], ["fetch", "-q", "origin"]):
        git(repo, *cmd)


def _not_fixing(repo, path, why):
    s = state()
    s["phase1"]["answers"]["fix_place"]["not_fixing"] = [{"repo": repo.name, "path": path, "why": why}]
    cl.save("PD-1", s)


def test_every_place_the_recheck_lists_needs_a_response_before_round_2(repo, tmp_path, monkeypatch):
    """Step 1e. 1d-R1 got the right places in round 1, changed nothing that mattered, and built after round 2 with 8 places pushed to the PR."""
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    _phase1_without_check(repo, tmp_path)
    _push_file(repo, "b.py", "def g():\n    return f() + 4\n")
    s = state()
    s["phase1"]["answers"]["fix_place"]["cites"] = [{"path": "z.py", "line": 1, "repo": str(repo)}]
    cl.save("PD-1", s)
    r1 = _reviewer({"verdict": "incomplete", "why": "two places", "producers": [_place(repo, False, "return 1", 2, "a.py"),
                                                                                _place(repo, False, "return f", 2, "b.py")]})
    cl.source_check("PD-1", state(), run=r1)
    try:
        cl.source_check("PD-1", state(), run=r1)
        raise AssertionError("round 2 ran with no response")
    except cl.StepError as e:
        assert "answer every place" in str(e) and "a.py:2" in str(e) and "b.py:2" in str(e)
    s = state()
    s["phase1"]["answers"]["fix_place"]["cites"].append({"path": "a.py", "line": 2, "repo": str(repo)})     # fixed
    cl.save("PD-1", s)
    try:
        cl.source_check("PD-1", state(), run=r1)
        raise AssertionError("round 2 ran with b.py unanswered")
    except cl.StepError as e:
        assert "b.py:2" in str(e) and "a.py:2" not in str(e)
    _not_fixing(repo, "b.py", "g only adds a constant to a value f already corrects")                       # answered with a reason
    cl.source_check("PD-1", state(), run=r1)                                                                # round 2 runs
    left = cl.open_places(state())
    assert [(p["path"], p["kind"], p["disputed"]) for p in left] == [("b.py", "not fixed", True)]           # listed again: disputed
    lines = "\n".join(cl.proof_lines("PD-1"))
    assert "Not fixed, on purpose" in lines and "g only adds a constant" in lines and "disputed by the recheck" in lines


def test_a_reason_must_be_a_sentence(repo, tmp_path):
    out = {"fix_place": {"answer": "x", "cites": []}}
    assert cl.not_fixing_rule({"fix_place": {"not_fixing": [{"repo": "r", "path": "b.py", "why": "fine"}]}}, out)
    assert cl.not_fixing_rule({"fix_place": {"not_fixing": [{"repo": "/x/r", "path": "./b.py", "why": "g only passes on a value f corrects"}]}}, out) == []
    assert out["fix_place"]["not_fixing"] == [{"repo": "r", "path": "b.py", "why": "g only passes on a value f corrects"}]


def test_a_place_only_the_second_recheck_found_is_open_in_the_pr(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    _phase1_without_check(repo, tmp_path)
    _push_file(repo, "b.py", "def g():\n    return f() + 4\n")
    s = state()
    s["phase1"]["answers"]["fix_place"]["cites"] = [{"path": "z.py", "line": 1, "repo": str(repo)}]
    cl.save("PD-1", s)
    cl.source_check("PD-1", state(), run=_reviewer({"verdict": "incomplete", "why": "a", "producers": [_place(repo, False)]}))
    s = state()
    s["phase1"]["answers"]["fix_place"]["cites"].append({"path": "a.py", "line": 2, "repo": str(repo)})
    cl.save("PD-1", s)
    cl.source_check("PD-1", state(), run=_reviewer({"verdict": "incomplete", "why": "b too", "producers": [
        _place(repo, True), _place(repo, False, "return f", 2, "b.py")]}))
    left = cl.open_places(state())
    assert [(p["path"], p["kind"]) for p in left] == [("b.py", "new")]                                     # a.py is fixed: nowhere
    assert "Open: newly found by the second recheck" in "\n".join(cl.proof_lines("PD-1"))


def test_the_verdict_follows_the_places(repo, tmp_path, monkeypatch):
    """1d-R3: "incomplete" with every place covered once the CLI recomputed coverage."""
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    _phase1_without_check(repo, tmp_path)
    rec = cl.store_source_check("PD-1", state(), {"verdict": "incomplete", "why": "all fine really", "producers": [_place(repo, True)]})
    assert rec["verdict"] == "confirmed"


def test_a_second_round_wrong_blocks_as_stuck(repo, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    _phase1_without_check(repo, tmp_path)
    wrong = _reviewer({"verdict": "wrong", "why": "made elsewhere", "producers": [_place(repo, False)]})
    s = state()
    s["phase1"]["answers"]["fix_place"]["cites"] = [{"path": "z.py", "line": 1, "repo": str(repo)}]
    cl.save("PD-1", s)
    cl.source_check("PD-1", state(), run=wrong)
    _not_fixing(repo, "a.py", "f is the fixture's own constant and is changed elsewhere")
    cl.source_check("PD-1", state(), run=wrong)
    assert step("done", "9", "PD-1", "--worktree", str(repo)) == 1
    assert "--ask stuck" in capsys.readouterr().err


def test_one_clone_per_repo_however_many_folders(repo, monkeypatch):
    """The 1c A/B's first attempt: 37 folders under ~/Degreed, most of them copies of the same 4 repos."""
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    url = subprocess.run(["git", "-C", str(repo), "config", "--get", "remote.origin.url"], capture_output=True, text=True).stdout.strip()
    copy = repo.parent / "wt-copy-pr123"
    subprocess.run(["git", "clone", "-q", url, str(copy)], check=True, capture_output=True)
    m = cl.clone_map()
    name = url.rstrip("/").split("/")[-1].removesuffix(".git") if hasattr(str, "removesuffix") else url.rstrip("/").split("/")[-1][:-4]
    assert m[name] in (repo, copy) and sum(1 for v in m.values() if v in (repo, copy)) == 1     # two folders, one repo


def test_a_doubt_that_changes_the_fix_is_clarified_before_item_9(repo, tmp_path, capsys):
    """H2 of the grilling session (2026-11-20): get the clarification first, then go ahead."""
    close_until(8, repo, tmp_path)
    record_phase1(repo)
    s = state()
    cl.apply_plan("PD-1", s)
    assert step("block", "9", "PD-1", "--ask", "clarify", "--reason", "Is the cap of 4 also meant for saved coaches?") == 1
    assert "changes_fix" in capsys.readouterr().err
    s["phase1"]["answers"]["questions"] = [{"question": "Should coaches already saved with 5 keep them?", "changes_fix": False,
                                            "default": "keep them"}]
    cl.save("PD-1", s)
    assert not cl.clarify_needed(state())                              # does not change the fix: goes ahead on its default
    s["phase1"]["answers"]["questions"][0]["changes_fix"] = True
    cl.save("PD-1", s)
    assert step("done", "9", "PD-1", "--worktree", str(repo)) == 1
    assert "questions come before the build" in capsys.readouterr().err           # the one question round, before anything is built
    import journey
    assert "Should coaches already saved" in journey.ask_open("PD-1")
    os.environ["SHIPWRIGHT_UNATTENDED"] = "1"                                      # nobody can answer: the default is taken...
    try:
        journey.ask_close("PD-1")
    finally:
        del os.environ["SHIPWRIGHT_UNATTENDED"]
    assert step("done", "9", "PD-1", "--worktree", str(repo)) == 1
    assert "Clarify first" in capsys.readouterr().err                              # ...but a question that changes the fix still blocks
    assert step("block", "9", "PD-1", "--ask", "clarify", "--reason", "Should coaches already saved with 5 keep them? Default: keep them.") == 0


def test_a_bug_question_answered_in_the_round_no_longer_blocks(repo, tmp_path, capsys):
    """Asked once and answered, the run goes on to the fix in the same session instead of ending on a clarify block."""
    close_until(8, repo, tmp_path)
    record_phase1(repo)
    s = state()
    cl.apply_plan("PD-1", s)
    s["phase1"]["answers"]["questions"] = [{"question": "Should coaches already saved with 5 keep them?", "changes_fix": True, "default": "keep them"}]
    cl.save("PD-1", s)
    import journey
    journey.ask_open("PD-1")
    journey.ask_answer("PD-1", 1, "yes, keep them")
    journey.ask_close("PD-1")
    assert not cl.clarify_needed(state())
    assert state()["phase1"]["answers"]["questions"][0]["answer"] == "yes, keep them"


def test_a_prompt_correction_needs_no_extra_flag_and_the_definition_is_everywhere():
    """Step 1c, change B: "prompts" is a change that sets behaviour no decided rule covers; a correction is built."""
    root = ROOT / "plugins" / "shipwright"
    for f in ("skills/ship/SKILL.md", "skills/bug/SKILL.md", "checklists/bug.json"):
        assert "no decided rule covers" in (root / f).read_text(), f
    assert "--undecided" not in (root / "scripts" / "checklist.py").read_text()


def test_a_linters_findings_are_read_without_line_numbers():
    ruff = "app/x.py:12:5: F401 `os` imported but unused\nFound 1 error."
    mypy = "app/y.py:3: error: Incompatible types  [assignment]"
    eslint = "/r/apps/z.ts\n  4:10  error  'a' is defined but never used  no-unused-vars\n"
    assert sw._findings(ruff) == ["app/x.py|F401 `os` imported but unused"]
    assert sw._findings(mypy) == ["app/y.py|error: Incompatible types [assignment]"]
    assert sw._findings(eslint, "/r") == ["apps/z.ts|error 'a' is defined but never used no-unused-vars"]


def test_a_lint_gate_that_also_fails_on_main_is_judged_on_new_findings_only(repo, monkeypatch):
    """The sixth epic run (2026-11-21): W2 could not finish over 29 lint findings already on main, the same count before and after."""
    lint = "import pathlib, sys\nbad = [f'{p}:{i}:1: T001 todo left in' for p in sorted(pathlib.Path('.').glob('*.py')) if p.name != 'lint.py' for i, l in enumerate(p.read_text().splitlines(), 1) if 'TODO' in l]\nprint('\\n'.join(bad)); sys.exit(1 if bad else 0)\n"
    (repo / "lint.py").write_text(lint)
    (repo / "a.py").write_text("def f():\n    # TODO old\n    return 1\n")
    for cmd in (["add", "."], ["commit", "-qm", "lint"], ["push", "-q", "origin", "HEAD:main"], ["fetch", "-q", "origin"]):
        git(repo, *cmd)
    import sys as _s
    real = "%s lint.py" % _s.executable
    (repo / "a.py").write_text("def f():\n    x = 2\n    # TODO old\n    return x\n")       # the old finding moves a line down
    out = subprocess.run(real, shell=True, cwd=repo, capture_output=True, text=True).stdout
    bl = sw.baseline_check(repo, "origin/main", real, out, dict(__import__("os").environ))
    assert bl and bl["ok"] and bl["kind"] == "findings" and bl["new"] == []
    (repo / "b.py").write_text("# TODO new\n")
    out = subprocess.run(real, shell=True, cwd=repo, capture_output=True, text=True).stdout
    bl = sw.baseline_check(repo, "origin/main", real, out, dict(__import__("os").environ))
    assert bl and not bl["ok"] and bl["new"] == ["b.py|T001 todo left in"]


def test_env_templates_are_not_secrets_but_env_files_are():
    """The seventh epic run (2026-11-21) could not add its new settings to coach-builder's env template: the guard treated it as a secret."""
    for name in ("backend/.env", "backend/.env.local", "backend/.env.production", "config/secrets.json"):
        assert guard.secret_target(name), name
    for name in ("backend/.env" + ".example", "backend/.env" + ".sample", "backend/.env" + ".template", "web/.env" + ".dist"):
        assert not guard.secret_target(name), name


def test_gates_carry_the_marked_dev_keys_and_never_keep_them(tmp_path, monkeypatch):
    """The seventh epic run (2026-11-21) blocked five items for "no model credentials" while coach-builder's dev keys were marked: only the
    bug replay used them."""
    _dev_repo(tmp_path, monkeypatch)
    wt = tmp_path / "wt"
    wt.mkdir()
    monkeypatch.setattr(sw, "_repo_name", lambda root: "cb")
    env = sw.gate_env(wt)
    assert env["MODEL_KEY"] == "dev-123" and env["MODEL_URL"] == "https://dev.example"
    assert sw.scrub_dev_values("called https://dev.example with dev-123", wt) == "called [dev-key] with [dev-key]"
    monkeypatch.setattr(sw, "_repo_name", lambda root: "unmarked")
    assert "MODEL_KEY" not in sw.gate_env(wt)


def test_stuck_needs_the_attempts_and_unmeasured_is_not_stuck(tmp_path, monkeypatch):
    home = Path(sw.home())
    d = home / "surfaces"
    d.mkdir(parents=True, exist_ok=True)
    (d / "NEW-5.json").write_text(json.dumps({"ticket": "NEW-5", "ticket_kind": "epic", "work_items": [
        {"id": "W1", "title": "coach tools", "repo": "cb", "layer": "agent", "criteria": ["the coach picks the tool"]}]}))
    try:
        sw.surface_cmd(["surface", "block", "NEW-5", "W1", "--class", "stuck", "--reason", "no model credentials to measure tool choice here"])
        raise AssertionError("an unmeasured item was blocked as stuck")
    except ValueError as e:
        assert "cannot be measured here is not stuck" in str(e)
    out = sw.surface_cmd(["surface", "block", "NEW-5", "W1", "--class", "stuck", "--reason", "the voice worker does not build on this machine",
                          "--attempts", "ran uv sync three ways and the livekit wheel fails to build on macOS arm64 each time"])
    assert "W1 blocked (stuck)" in out
