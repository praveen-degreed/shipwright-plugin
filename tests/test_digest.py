"""The question digest before the build, the fix place it binds, and the gates as a job the CLI owns.

From the Protiviti runs (2026-11-18): the cause was found both times, but one run caught the backend's 403 and the next copied the backend's access
rule, because nothing made it ask what the broken setting is for. The digest is general (checklists/fix-questions.json), not about that bug. The same
runs lost their gates to the 10-minute command limit."""

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402
import sw  # noqa: E402
from test_checklist import close_until, git, repo, state, step, write_answers  # noqa: E402,F401


def test_the_digest_is_general_data_with_the_fix_place_question():
    qs = {q["id"]: q for q in cl.fix_questions()}
    assert {"origin", "purpose", "kind", "fix_place", "reach", "decided", "proof"} <= set(qs)
    assert "Maestro" not in json.dumps(qs) and "maestroGa" not in json.dumps(qs)          # nothing from one bug
    assert qs["fix_place"]["cites"] >= 1 and "symptom" in qs["fix_place"]["ask"]
    assert qs["purpose"]["cites"] >= 3 and "consumed" in qs["purpose"]["ask"] and "each member" in qs["purpose"]["ask"]   # who reads it, per member
    assert "left open" in qs["fix_place"]["ask"]                                                                       # one place, not "either"


def test_answers_must_cover_every_question_with_real_cites(repo, tmp_path):
    ans, errs = cl.check_answers("")
    assert errs and "--answers FILE" in errs[0]
    f = tmp_path / "a.json"
    f.write_text(json.dumps({"origin": {"answer": "short"}}))
    _, errs = cl.check_answers(str(f))
    assert any("'symptom' is not answered" in e for e in errs) and any("'origin' is not answered" in e for e in errs)
    good = json.loads(write_answers(repo).read_text())
    good["purpose"]["cites"] = [{"path": "a.py", "line": 2, "quote": "return 99", "repo": str(repo)}]
    f.write_text(json.dumps(good))
    _, errs = cl.check_answers(str(f))
    assert any("'purpose': cite(s) not on origin/main" in e for e in errs)
    ans, errs = cl.check_answers(str(write_answers(repo)))
    assert errs == [] and ans["fix_place"]["cites"][0]["path"] == "a.py"


def test_the_fix_must_change_the_place_the_answers_chose(repo, tmp_path):
    red = close_until(11, repo, tmp_path)
    s = state()
    s["phase1"]["answers"]["fix_place"]["cites"] = [{"path": "b.py", "line": 1}]      # the plan chose b.py
    cl.save("PD-1", s)
    (repo / "a.py").write_text("def f():\n    return 2\n")
    step("done", "11", "PD-1", "--run", red, "--expect", "pass", "--cwd", str(repo))
    it = state()["items"][10]
    assert it["status"] == "open" and "changes none of the places phase 1 chose (fix_place: b.py)" in it["evidence"][-1]["why"]
    s = state()
    s["phase1"]["answers"]["fix_place"]["cites"] = [{"path": "a.py", "line": 2}]
    cl.save("PD-1", s)
    step("done", "11", "PD-1", "--run", red, "--expect", "pass", "--cwd", str(repo))
    step("done", "11", "PD-1", "--run", red + " # the test", "--expect", "pass", "--cwd", str(repo))
    assert state()["items"][10]["status"] == "done"


def _task(wt, **over):
    t = {"ticket": "PD-1", "status": "active", "kind": "bug", "gates": {"unit": {"exit": 0}}, "required_gates": ["unit"]}
    t.update(over)
    (Path(wt) / ".shipwright").mkdir(exist_ok=True)
    (Path(wt) / ".shipwright" / "task.json").write_text(json.dumps(t))


def test_item_12_takes_the_clis_gate_record_of_the_current_code(repo):
    assert "no task" in cl.check_gates(str(repo))["why"]
    now = cl.fingerprint(str(repo))
    _task(repo, gates_tree=now)
    e = cl.check_gates(str(repo))
    assert e["ok"] and "unit pass" in cl._brief(e)
    _task(repo, gates_tree="older")
    assert "older code" in cl.check_gates(str(repo))["why"]
    _task(repo, gates_tree=now, gates={"unit": {"exit": 1}})
    assert "failed: unit" in cl.check_gates(str(repo))["why"]
    (repo / ".shipwright" / "gates-job.json").write_text(json.dumps({"pid": os.getpid()}))      # a job still running
    _task(repo, gates_tree=now)
    assert "still running" in cl.check_gates(str(repo))["why"]


def test_the_gates_job_starts_detached_and_reports(repo, capsys):
    _task(repo, gates_tree="x")
    started = []

    class P:
        pid = 999999

    def popen(cmd, **k):
        started.append((cmd, k))
        return P()
    assert sw.gates_job(repo, ["gates", "--start", "--tests", "npx jest x"], popen=popen) == 0
    cmd, k = started[0]
    assert cmd[-4:] == ["gates", "--tests", "npx jest x"][-3:] or cmd[-3:] == ["gates", "--tests", "npx jest x"]
    assert k["start_new_session"] and "started in the background" in capsys.readouterr().out
    assert sw.gates_job(repo, ["gates", "--status"]) == 0                                          # pid 999999 is not alive: finished
    assert "all required gates pass" in capsys.readouterr().out


def test_a_decision_about_the_fix_is_asked_only_after_the_digest(repo, tmp_path, capsys):
    close_until(8, repo, tmp_path)
    s = state()
    cl.apply_plan("PD-1", s)
    assert step("block", "9", "PD-1", "--ask", "product", "--reason", "Hide the toggle or show a message: nothing in the sources decides it.") == 1
    assert "answer the question digest first" in capsys.readouterr().err
    assert step("block", "9", "PD-1", "--ask", "stuck", "--reason", "No access to the repo at all: the clone is missing and cannot be fetched.") == 0


def test_what_the_pr_needs_is_found_in_phase_1(repo, tmp_path, monkeypatch, capsys):
    """Run 6 (2026-11-19) found the repo's PR-title rule only at the PR, after 28 minutes: a pasted report's TST-1 is not a Jira key."""
    pb = tmp_path / "pb"
    (pb / "playbooks").mkdir(parents=True)
    (pb / "playbooks" / ("%s.json" % repo.name)).write_text(json.dumps({"pr_title_pattern": "^PD-[0-9]+"}))
    monkeypatch.setattr(cl, "TEMPLATES", pb / "checklists")
    assert cl.pr_key_needs("PD-1", [repo.name]) == ("PD-1", {})
    assert cl.pr_key_needs("TST-1", [repo.name])[0] == "" and repo.name in cl.pr_key_needs("TST-1", [repo.name])[1]
    assert cl.pr_key_needs("TST-1", [repo.name], "PD-77")[0] == "PD-77"
    assert cl.pr_key_needs("TST-1", [repo.name], "XX-1")[0] == ""
    assert cl.pr_key_needs("TST-1", ["no-playbook"]) == ("TST-1", {})


def test_the_pr_title_takes_the_key_phase_1_recorded(monkeypatch):
    monkeypatch.setattr(cl, "load", lambda k: {"phase1": {"pr_key": "PD-77"}})
    assert sw.pr_key({"ticket": "TST-1"}) == "PD-77"
    monkeypatch.setattr(cl, "load", lambda k: {})
    assert sw.pr_key({"ticket": "PD-1"}) == "PD-1"


def test_a_task_starts_only_in_its_own_worktree(repo, tmp_path, monkeypatch):
    """2026-11-18: `task init` in the person's own fe-workspace clone left an active task there; every session in that folder obeyed it for a day."""
    import guard
    monkeypatch.delenv("SHIPWRIGHT_TASK_ANYWHERE")
    monkeypatch.chdir(repo)
    assert sw.main(["task", "init", "TST-1", "--kind", "bug"]) != 0 and not (repo / ".shipwright").exists()
    assert "for Shipwright's own tests" in guard.check_command("SHIPWRIGHT_TASK_ANYWHERE=1 shipwright task init TST-1", str(repo))
    assert "a main clone" in sw.not_its_worktree(repo, "TST-1")
    assert "not in a git repo" in sw.not_its_worktree(tmp_path, "TST-1")
    wt = tmp_path / "TST-1-wt"
    git(repo, "worktree", "add", "-q", "-b", "shipwright/TST-1", str(wt))
    assert sw.not_its_worktree(wt, "TST-1") == ""
    assert "another worktree" in sw.not_its_worktree(wt, "PD-9")


def test_the_digest_asks_for_the_features_own_switch():
    """Run 7 gated on a permission mirroring the failing backend check; run 6 on the feature's flag. The question names which one."""
    qs = {q["id"]: q for q in cl.fix_questions()}
    assert "both directions" in qs["purpose"]["ask"] and "mirrors the failing" in qs["purpose"]["ask"]
    assert "everything that switch turns on" in qs["purpose"]["ask"] and "user permission" in qs["purpose"]["ask"]   # learning 21
    assert "feature's own switch" in qs["fix_place"]["ask"]


def test_no_push_while_the_pr_cannot_open(tmp_path, monkeypatch):
    import guard
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    (tmp_path / "tasks" / "TST-1").mkdir(parents=True)
    rec = tmp_path / "tasks" / "TST-1" / "checklist.json"
    rec.write_text(json.dumps({"phase1": {"pr_key_missing": {"why": "pasted report"}}}))
    assert "no push yet" in guard.pr_cannot_open("shipwright/TST-1")
    rec.write_text(json.dumps({"phase1": {"pr_key_missing": {"why": "x"}, "pr_key": "PD-7"}}))
    assert guard.pr_cannot_open("shipwright/TST-1") is None
    assert guard.pr_cannot_open("feature/x") is None and guard.pr_cannot_open("shipwright/PD-9") is None


def test_the_guard_follows_cd_before_a_push(repo, tmp_path, monkeypatch):
    """Run 8 ran `cd WORKTREE && git push -u origin HEAD`: the guard read the branch in the start folder (no repo) and let it through."""
    import guard
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    (tmp_path / "home" / "tasks" / "TST-1").mkdir(parents=True)
    (tmp_path / "home" / "tasks" / "TST-1" / "checklist.json").write_text(json.dumps({"phase1": {"pr_key_missing": {"why": "pasted"}}}))
    wt = tmp_path / "TST-1-wt"
    git(repo, "worktree", "add", "-q", "-b", "shipwright/TST-1", str(wt))
    elsewhere = tmp_path / "start"
    elsewhere.mkdir()
    assert "no push yet" in guard.check_command("cd %s && git push -u origin HEAD" % wt, str(elsewhere))
    assert "no push yet" in guard.check_command("git push -u origin HEAD", str(wt))
    assert guard.after_cd("cd sub", "/a") == "/a/sub" and guard.after_cd("ls", "/a") == "/a"
    if guard.PROTECTED.match(git(repo, "branch", "--show-current")):                                  # the fixture's own clone is on main
        assert "protected" in guard.check_command("cd %s && git push origin HEAD" % repo, str(elsewhere))


def test_every_branch_a_push_sends_is_checked_and_an_unknown_one_is_refused(tmp_path, monkeypatch):
    """AIDATASCI-5086 step 1c run 1 (2026-11-20): `for r in ...; do (cd $r; git push -u origin shipwright/TST-1); done` pushed three ticket branches
    with no PR key. The check read only the folder's branch, and the folder came from a variable, so it saw no branch at all."""
    import guard
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    (tmp_path / "home" / "tasks" / "TST-1").mkdir(parents=True)
    (tmp_path / "home" / "tasks" / "TST-1" / "checklist.json").write_text(json.dumps({"phase1": {"pr_key_missing": {"why": "pasted"}}}))
    start = tmp_path / "start"
    start.mkdir()
    loop = "for r in a b c; do (cd $r; git push -u origin shipwright/TST-1 2>&1 | tail -3); done"
    assert "no push yet" in guard.check_command(loop, str(start))                             # the named branch is checked, wherever it runs
    assert "no push yet" in guard.check_command("git push origin HEAD:shipwright/TST-1", str(start))
    assert "cannot be told" in guard.check_command("cd $r && git push -u origin HEAD", str(start))   # the folder is unknown: refused
    assert guard.check_command("git push origin feature/x", str(start)) is None               # a named branch with no ticket record is fine


def test_a_local_only_run_pushes_nothing_and_opens_no_pr(tmp_path, monkeypatch):
    """The epic from state zero (2026-11-20): built locally and compared with the existing draft PRs, never pushed."""
    import guard
    import sw
    monkeypatch.setenv("SHIPWRIGHT_LOCAL_ONLY", "1")
    start = tmp_path / "s"
    start.mkdir()
    assert "local only" in guard.check_command("git push -u origin feature/x", str(start))
    assert "local only" in guard.check_command("gh pr create --draft --title x --body y", str(start))
    assert guard.check_command("gh pr list", str(start)) is None
    try:
        sw.open_draft_pr({"ticket": "TST-1", "status": "active"}, str(start), "Praveen", "x",
                         run=lambda *a, **k: (_ for _ in ()).throw(AssertionError("nothing may run")))
        raise AssertionError("a PR opened in a local-only run")
    except ValueError as e:
        assert "local only" in str(e)
    monkeypatch.delenv("SHIPWRIGHT_LOCAL_ONLY")
    assert guard.check_command("git push -u origin feature/x", str(start)) is None


def test_the_reviewer_checks_the_change_against_the_decided_design(monkeypatch):
    """Run 10: the digest chose the right switch; a reviewer who never saw why talked the run out of it."""
    ans = {"purpose": {"answer": "Only GA features read it; the Ask Maestro flag turns on nothing that does.", "cites": [{"path": "g.ts", "line": 20, "quote": "maestroGa &&"}]},
           "fix_place": {"answer": "Gate the two rows on the GA flag in the settings component.", "cites": []},
           "symptom": {"answer": "not given to the reviewer as design", "cites": []}}
    monkeypatch.setattr(cl, "load", lambda k: {"phase1": {"answers": ans}})
    d = sw.decided_design("TST-1")
    assert "Ask Maestro flag turns on nothing" in d and "g.ts:20" in d and "disputes" in d and "symptom" not in d
    monkeypatch.setattr(cl, "load", lambda k: {})
    assert sw.decided_design("TST-1") == ""
    sr = {"spec": [{"where": "a.ts:3", "finding": "drop the GA flag", "blocking": True, "disputes": "fix_place", "evidence": "x.ts:9 'askMaestro'"},
                   {"where": "a.ts:4", "finding": "typo", "blocking": False}], "standards": []}
    assert [x["where"] for x in sw.disputed(sr)] == ["a.ts:3"]
    assert "disputes the decided fix_place" in sw.render_review(dict(sr, verdict="findings"))


def _pasted(home, key, summary):
    d = home / "triage" / key
    d.mkdir(parents=True)
    (d / "ticket.json").write_text(json.dumps({"key": key, "summary": summary}))


def test_a_pasted_report_is_named_for_the_problem_and_a_ticket_keeps_its_key(tmp_path, monkeypatch):
    from common import KEY_RE, branch_for, key_of_branch, local_id
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    assert local_id("Coach reply cuts off after 200 characters, in Safari only!") == "coach-reply-cuts-off-after-200"
    assert local_id("Bug") == "bug-report-text" and local_id("a b c", {"a-b-c"}) == "a-b-c-2"
    assert KEY_RE.match("coach-reply-cuts-off-after-200") and KEY_RE.match("PD-141761")
    assert not any(KEY_RE.match(w) for w in ("show", "need-human", "--help", "pd-1"))      # a subcommand or a flag is never a key
    assert branch_for("coach-reply-cuts-off-after-200") == "shipwright/coach-reply-cuts-off-after-200"
    assert branch_for("PD-141761") == "shipwright/PD-141761"
    _pasted(tmp_path, "coach-reply-cuts-off-after-200", "Coach reply cuts off")
    assert key_of_branch("shipwright/coach-reply-cuts-off-after-200") == "coach-reply-cuts-off-after-200"
    assert key_of_branch("shipwright/not-a-known-report") == "" and key_of_branch("shipwright/PD-9-W1") == "PD-9" and key_of_branch("feature/x") == ""


def test_a_task_for_a_pasted_report_starts_on_its_description_branch(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    key = "login-page-shows-a-blank-screen"
    _pasted(tmp_path / "home", key, "Login page shows a blank screen")
    wt = tmp_path / "blank-screen-wt"
    git(repo, "worktree", "add", "-q", "-b", "shipwright/" + key, str(wt))
    assert sw.not_its_worktree(wt, key) == ""
    assert "another worktree" in sw.not_its_worktree(wt, "PD-9")


def test_no_push_while_the_pr_cannot_open_for_a_description_branch(tmp_path, monkeypatch):
    import guard
    key = "login-page-shows-a-blank-screen"
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    _pasted(tmp_path, key, "Login page shows a blank screen")
    (tmp_path / "tasks" / key).mkdir(parents=True)
    (tmp_path / "tasks" / key / "checklist.json").write_text(json.dumps({"phase1": {"pr_key_missing": {"why": "pasted report"}}}))
    assert "no push yet" in guard.pr_cannot_open("shipwright/" + key)
