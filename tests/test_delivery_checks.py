"""Four standards a real delivery run missed, and the gate that dropped an item on purpose (2026-12-18). Each was advice in the lessons file only.

1. the repo's own review runs on the final commit and its findings are recorded; a claim about another system is checked in that system's code;
2. the branch merges cleanly with current main before the draft PR opens, and the PR body keeps one evidence block (the current commit's);
3. who owns the ticket, and which open PRs touch the same work, is read before anything is built;
4. a handoff or PR body never says CI will run a test: it reads the PR's checks and says which are skipped, and why;
5. an item the person dropped on purpose (`surface drop`) no longer holds the run."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins" / "shipwright" / "scripts"
SCRIPT = SCRIPTS / "sw.py"
sys.path.insert(0, str(SCRIPTS))

import journey  # noqa: E402
import sw  # noqa: E402
import taskstate  # noqa: E402
from test_sw import _ok_task  # noqa: E402


def _git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def _repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "feat/x")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "T")
    (tmp_path / "a.txt").write_text("a\n")
    _git(tmp_path, "add", "a.txt")
    _git(tmp_path, "commit", "-qm", "one")
    return tmp_path


def _cli(tmp_path, *a):
    return subprocess.run([sys.executable, str(SCRIPT), *a], cwd=tmp_path, capture_output=True, text=True)


def _reviewed_task(tmp_path):
    t = _ok_task()
    t["repo_review_skills"] = ["dg-wip-review"]
    t["review"] = {}
    taskstate.save(tmp_path, t)


# 1. the repo's review on the final commit, and claims about other systems -------------------------------------------------------------

def test_the_repo_review_needs_its_findings_recorded_and_the_commit_it_ran_on(tmp_path):
    _repo(tmp_path)
    _reviewed_task(tmp_path)
    r = _cli(tmp_path, "task", "review", "--verdict", "pass", "--repo-review", "dg-wip-review")
    assert r.returncode == 1 and "--repo-review-findings" in r.stderr                      # run, but nothing said about what it found
    r = _cli(tmp_path, "task", "review", "--verdict", "pass", "--repo-review", "dg-wip-review", "--repo-review-findings", "3 found: Lazy caches the startup exception; fixed in abc")
    assert r.returncode == 0, r.stderr
    rr = taskstate.find_task(tmp_path)[1]["review"]["repo_review"]
    assert rr["commit"] == _git(tmp_path, "rev-parse", "HEAD") and "Lazy" in rr["findings"]


def test_a_repo_review_of_an_older_commit_does_not_finish_the_task(tmp_path):
    _repo(tmp_path)
    _reviewed_task(tmp_path)
    assert _cli(tmp_path, "task", "system-claims", "--none", "--why", "no comment or PR text describes another system").returncode == 0
    assert _cli(tmp_path, "task", "review", "--verdict", "pass", "--repo-review", "dg-wip-review", "--repo-review-findings", "none found").returncode == 0
    assert _cli(tmp_path, "task", "done").returncode == 0                                  # reviewed on the final commit: done
    t = taskstate.find_task(tmp_path)[1]
    t["status"] = "active"
    taskstate.save(tmp_path, t)
    (tmp_path / "b.txt").write_text("b\n")
    _git(tmp_path, "add", "b.txt")
    _git(tmp_path, "commit", "-qm", "two")                                                 # a change after the review
    r = _cli(tmp_path, "task", "done")
    assert r.returncode == 1 and "older commit" in r.stderr and "dg-wip-review" in r.stderr
    assert taskstate.repo_review_stale(t, "0" * 40) and not taskstate.repo_review_stale(t, t["review"]["repo_review"]["commit"])
    t["review"]["repo_review"] = {"skill": "none", "why": "docs only"}
    assert not taskstate.repo_review_stale(t, "0" * 40)                                    # waived with a reason: nothing to be stale


def test_a_claim_about_another_system_is_checked_in_that_systems_code_or_none_is_said_and_why(tmp_path):
    _repo(tmp_path)
    _reviewed_task(tmp_path)
    _cli(tmp_path, "task", "review", "--verdict", "pass", "--repo-review", "dg-wip-review", "--repo-review-findings", "none found")
    t = taskstate.find_task(tmp_path)[1]
    assert any("another system" in x for x in taskstate.unmet(t))                          # nothing recorded yet
    assert _cli(tmp_path, "task", "system-claims", "--none").returncode == 1               # none needs a reason
    r = _cli(tmp_path, "task", "system-claims", "--checked", "the receiver logs the id | receiver/Log.cs:40 | it logs the hash, comment fixed")
    assert r.returncode == 0, r.stderr
    t = taskstate.find_task(tmp_path)[1]
    assert not any("another system" in x for x in taskstate.unmet(t)) and t["system_claims"]["checked"][0]["where"] == "receiver/Log.cs:40"
    assert _cli(tmp_path, "task", "system-claims", "--checked", "no place given").returncode == 1   # a claim needs the code that proves it


# 2. main merges cleanly; one evidence block ----------------------------------------------------------------------------------------

def _pr_fake(merge_tree_out, merge_tree_code=0, calls=None):
    def fake(cmd, **k):
        if calls is not None:
            calls.append(cmd)
        if cmd[:2] == ["git", "merge-tree"]:
            return subprocess.CompletedProcess(cmd, merge_tree_code, stdout=merge_tree_out, stderr="")
        out = "feat/x\n" if "rev-parse" in cmd else ("" if cmd[:3] == ["gh", "pr", "list"] else "https://pr/1")
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
    return fake


def test_the_draft_pr_is_refused_when_the_branch_conflicts_with_main(tmp_path):
    calls = []
    t = _ok_task()
    t["review"] = {}
    out = "d1e2f3\nCONFLICT (content): Merge conflict in src/Svc.cs\nAuto-merging src/Other.cs\nCONFLICT (add/add): Merge conflict in docs/a.md\n"
    with pytest.raises(ValueError, match=r"conflicts with origin/main.*src/Svc\.cs.*docs/a\.md"):
        sw.open_draft_pr(t, tmp_path, "Pat", "PD-1: x", run=_pr_fake(out, 1, calls))
    assert any(c[:2] == ["git", "merge-tree"] and "origin/main" in c for c in calls)
    assert not any(c[:3] == ["gh", "pr", "create"] or c[:2] == ["git", "push"] for c in calls)      # nothing was pushed
    calls.clear()
    assert sw.open_draft_pr(t, tmp_path, "Pat", "PD-1: x", run=_pr_fake("tree\n", 0, calls)) == "https://pr/1"
    assert any(c[:3] == ["gh", "pr", "create"] for c in calls)


def test_a_stacked_item_is_merge_tested_against_its_own_base(tmp_path):
    calls = []
    t = _ok_task()
    t["review"] = {}
    sw.open_draft_pr(t, tmp_path, "Pat", "PD-1: x", base="shipwright/PD-140", run=_pr_fake("tree\n", 0, calls))
    assert any(c[:2] == ["git", "merge-tree"] and "origin/shipwright/PD-140" in c for c in calls)


def test_the_evidence_block_is_replaced_never_appended_and_old_blocks_go():
    t = sw_done_task()
    old1, old2 = sw.evidence_block(t, "1111111111111111"), sw.evidence_block(t, "2222222222222222")
    body = "Ticket PD-1\n\n" + old1 + "\n\nreview notes\n\n" + old2 + "\n\nfooter text"
    new = sw.merge_evidence(body, sw.evidence_block(t, "3333333333333333"))
    assert new.count("shipwright:evidence start") == 1 and new.count("shipwright:evidence end") == 1
    assert "commit 3333333333" in new and "1111111111" not in new and "2222222222" not in new
    assert new.startswith("Ticket PD-1") and "review notes" in new and new.rstrip().endswith("footer text")
    stray = "text\n\n<!-- shipwright:evidence start sha=aaa -->\nold block with no end\n"
    assert sw.merge_evidence(stray, "BLOCK").count("BLOCK") == 1 and "old block" not in sw.merge_evidence(stray, "BLOCK")


def sw_done_task():
    from test_sw import _done_task
    return _done_task()


# 3. owner and open PRs before building ---------------------------------------------------------------------------------------------

def _gh(rows):
    def fake(cmd, **k):
        if cmd[:3] == ["gh", "pr", "list"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(rows), stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="[]", stderr="")
    return fake


THEIRS = {"number": 77, "title": "PD-9: the same thing", "url": "https://github.com/degreed/app/pull/77", "author": {"login": "dana"}, "isDraft": False,
          "headRefName": "dana/pd-9", "files": [{"path": "src/Svc.cs"}, {"path": "src/Other.cs"}]}


def test_someone_elses_ticket_or_open_pr_stops_the_build_with_a_plain_message(tmp_path):
    import owners
    me = ("pat",)
    saved = {"key": "PD-9", "assignee": "Dana Lee", "assignee_is_me": False}
    why = owners.check("PD-9", ["src/Svc.cs"], run=_gh([THEIRS]), saved=saved, me=me)
    assert any("assigned to Dana Lee" in x for x in why) and any("#77" in x and "dana" in x for x in why)
    assert owners.check("PD-9", ["src/Svc.cs"], run=_gh([]), saved={"assignee": "Pat", "assignee_is_me": True}, me=me) == []
    mine = dict(THEIRS, author={"login": "pat"})
    assert owners.check("PD-9", [], run=_gh([mine]), saved=None, me=me) == []                          # my own PR is not someone else's
    other_files = dict(THEIRS, title="PD-12: unrelated", headRefName="dana/pd-12", files=[{"path": "web/x.ts"}])
    assert owners.check("PD-9", ["src/Svc.cs"], run=_gh([other_files]), saved=None, me=me) == []        # neither names it nor touches its files
    touching = dict(THEIRS, title="PD-12: unrelated", headRefName="dana/pd-12", files=[{"path": "src/Svc.cs"}])
    assert any("same files" in x for x in owners.check("PD-9", ["src/Svc.cs"], run=_gh([touching]), saved=None, me=me))


def test_the_persons_recorded_answer_lets_the_build_go_on(tmp_path):
    import owners
    saved = {"assignee": "Dana Lee", "assignee_is_me": False}
    assert owners.check("PD-9", [], run=_gh([]), saved=saved, me=("pat",))
    owners.allow("PD-9", "Pat", "Dana is away; I take it")
    assert owners.check("PD-9", [], run=_gh([THEIRS]), saved=saved, me=("pat",)) == []
    with pytest.raises(ValueError):
        owners.allow("PD-9", "", "x")                                                                     # a person's words, not a default


def test_task_init_refuses_a_ticket_owned_by_someone_else_until_the_person_says_go_on(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    saved = tmp_path / "home" / "triage" / "pd-9"
    saved.mkdir(parents=True)
    (saved / "ticket.json").write_text(json.dumps({"key": "PD-9", "assignee": "Dana Lee", "assignee_is_me": False}))
    work = tmp_path / "work"
    work.mkdir()
    env = {**__import__("os").environ, "SHIPWRIGHT_HOME": str(tmp_path / "home"), "SHIPWRIGHT_TASK_ANYWHERE": "1", "SHIPWRIGHT_GH_ORG": ""}
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), *a], cwd=work, capture_output=True, text=True, env=env)  # noqa: E731
    r = run("task", "init", "PD-9", "--kind", "feature")
    assert r.returncode == 1 and "assigned to Dana Lee" in r.stderr and "owner allow" in r.stderr and not (work / ".shipwright" / "task.json").exists()
    assert run("owner", "allow", "PD-9", "--by", "Pat", "--words", "go on, Dana handed it over").returncode == 0
    assert run("task", "init", "PD-9", "--kind", "feature").returncode == 0


# 4. never promise CI ----------------------------------------------------------------------------------------------------------------

CHECKS = [{"name": "backend-tests", "bucket": "skipping", "state": "SKIPPED", "description": "skipped: pull request is a draft"},
          {"name": "lint", "bucket": "pass", "state": "SUCCESS", "description": ""},
          {"name": "sql-tests", "bucket": "skipping", "state": "SKIPPED", "description": ""}]


def _checks(rows, code=0):
    return lambda cmd, **k: subprocess.CompletedProcess(cmd, code, stdout=json.dumps(rows) if code == 0 else "", stderr="" if code == 0 else "no checks")


def test_the_ci_note_names_the_skipped_checks_and_why_instead_of_promising_them(tmp_path):
    note = sw.ci_note(tmp_path, "https://pr/1", run=_checks(CHECKS), draft=True)
    assert "backend-tests" in note and "sql-tests" in note and "pull request is a draft" in note and "lint" not in note.split("skipped")[0]
    assert "draft" in note and "will not run" in note.lower() and "will run in ci" not in note.lower()
    assert "no skipped" in sw.ci_note(tmp_path, "https://pr/1", run=_checks([CHECKS[1]]), draft=False).lower()
    unknown = sw.ci_note(tmp_path, "https://pr/1", run=_checks([], code=1), draft=True)
    assert "could not read" in unknown.lower() and "do not say" in unknown.lower()                     # no checks read: no promise either


def test_the_evidence_block_and_the_final_handoff_carry_the_ci_note():
    t = sw_done_task()
    note = "CI checks on the PR (read with `gh pr checks`): skipped: backend-tests (pull request is a draft)"
    assert note in sw.evidence_block(t, "abcdef1234567890", ci=note)
    assert note in sw.final_handoff(t, "2026-12-18", ci=note)
    assert "CI checks" not in sw.evidence_block(t, "abcdef1234567890")                                 # no PR read, nothing claimed


# 5. surface drop -------------------------------------------------------------------------------------------------------------------

def _breakdown(home, key="PD-50", session="s1"):
    (home / "surfaces").mkdir(parents=True, exist_ok=True)
    (home / "questions").mkdir(parents=True, exist_ok=True)
    (home / "surfaces" / ("%s.json" % key)).write_text(json.dumps({"ticket_kind": "story", "work_items": [
        {"id": "W1", "repo": "r", "criteria": ["a"]}, {"id": "W2", "repo": "r", "criteria": ["b"]}, {"id": "W3", "repo": "r", "depends_on": ["W2"], "criteria": ["c"]}]}))
    (home / "surfaces" / ("%s.progress.json" % key)).write_text(json.dumps({"session": session, "done": ["W1"], "review": {"verdict": "pass", "session": session}}))
    (home / "questions" / ("%s.json" % key)).write_text(json.dumps({"status": "closed"}))


def test_a_dropped_item_stops_holding_the_run_and_is_never_offered(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    _breakdown(tmp_path)
    assert "W2" in sw.surfaces_hold("s1")                                                              # ready: the Stop hook holds the run for it
    with pytest.raises(ValueError, match="--reason"):
        sw.surface_cmd(["surface", "drop", "PD-50", "W2", "--reason", "dup"])
    with pytest.raises(ValueError, match="already done"):
        sw.surface_cmd(["surface", "drop", "PD-50", "W1", "--reason", "a teammate already has a PR for this"])
    out = sw.surface_cmd(["surface", "drop", "PD-50", "W2", "--reason", "duplicates a teammate's open PR 59993"])
    assert "W2 dropped" in out
    prog = json.loads((tmp_path / "surfaces" / "PD-50.progress.json").read_text())
    assert prog["dropped"]["W2"]["reason"].startswith("duplicates") and "W2" not in prog["done"]
    why = sw.surfaces_hold("s1")
    assert "ready: W3" in why                                                                          # W3 only needed W2, which no longer stands in its way
    assert "W3" in sw.surface_cmd(["surface", "next", "PD-50"]) and "W2:" not in sw.surface_cmd(["surface", "next", "PD-50"])
    sw.surface_cmd(["surface", "drop", "PD-50", "W3", "--reason", "went with W2's PR, nothing left to build"])
    why = sw.surfaces_hold("s1")
    assert "W2" not in why and "W3" not in why and "whole-ticket check" in why                         # only the final check is left, as for any finished breakdown
    prog = json.loads((tmp_path / "surfaces" / "PD-50.progress.json").read_text())
    prog["final_check"] = {"verified": False}
    (tmp_path / "surfaces" / "PD-50.progress.json").write_text(json.dumps(prog))
    assert sw.surfaces_hold("s1") == ""                                                                # nothing holds the run any more


def test_surface_drop_is_a_cli_command_and_a_started_item_can_be_dropped_too(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    _breakdown(tmp_path)
    pf = tmp_path / "surfaces" / "PD-50.progress.json"
    prog = json.loads(pf.read_text())
    prog["items"] = {"W2": {"worktree": "/x", "repo": "r"}}                                            # started, then found to duplicate a teammate's PR
    pf.write_text(json.dumps(prog))
    assert journey.in_progress(prog) == ["W2"] and "W2" in sw.surfaces_hold("s1")
    r = subprocess.run([sys.executable, str(SCRIPT), "surface", "drop", "PD-50", "W2", "--reason", "duplicates a teammate's open PR 59993"],
                       capture_output=True, text=True, env={**__import__("os").environ, "SHIPWRIGHT_HOME": str(tmp_path)})
    assert r.returncode == 0 and "W2 dropped" in r.stdout and "worktree" in r.stdout, r.stderr
    prog = json.loads(pf.read_text())
    assert journey.in_progress(prog) == [] and "W2" not in sw.surfaces_hold("s1")


# the standards reach every session with an active task, not only the one whose person saved them as lessons ------------------------------

def test_the_four_standards_are_in_the_session_context_of_an_active_task(tmp_path, monkeypatch):
    import session_start
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))                                      # no lessons file at all
    t = taskstate.new_task("PD-1", "feature", [], {})
    taskstate.save(tmp_path, t)
    out = session_start.decide({"cwd": str(tmp_path)})["hookSpecificOutput"]["additionalContext"]
    for word in ("task system-claims", "merge-tests", "owner allow", "gh pr checks"):
        assert word in out, word


# what the human reviewers of the run's PR taught, in the agents that write and review the code ----------------------------------------

def test_the_agents_carry_what_human_reviewers_found_in_a_run_the_own_review_passed():
    a = ROOT / "plugins" / "shipwright" / "agents"
    writer = (a / "dotnet-expert.md").read_text()
    for word in ("PublicationOnly", "receiver's own rule", "fail loudly", "conditions that matter after the merge", "kept only so a test"):
        assert word in writer, word
    tests = (a / "test-author.md").read_text()
    for word in ("cannot fail", "from the input", "anchored"):
        assert word in tests, word
    reviewer = (a / "independent-reviewer.md").read_text()
    for word in ("cannot fail", "PublicationOnly", "another system"):
        assert word in reviewer, word


# dropped items show in the reports and the dashboard -----------------------------------------------------------------------------------

def test_a_dropped_item_is_in_the_run_report_and_the_dashboard_steps_and_never_a_blocker():
    import dashboard
    import telemetry
    from test_dashboard import ev, t
    rs = [ev("06:00", "item_started", item="W1"), ev("07:00", "item_done", item="W1", passed=1, criteria=1, unverified=0),
          ev("07:10", "item_dropped", item="W2", reason="duplicates a teammate's open PR"), ev("07:20", "ticket_verified")]
    run = telemetry.runs(rs)[0]
    assert run["breakdown"]["dropped"] == {"W2": "duplicates a teammate's open PR"}
    text = "\n".join(telemetry._fmt_run(run))
    assert "dropped: W2" in text and "duplicates a teammate's open PR" in text
    assert "unblock" not in " ".join(telemetry.weakest([run])) and "not finished" not in text                 # a dropped item is neither blocked nor unfinished
    steps = dashboard.steps(run, rs, t("08:00"))
    row = next(s for s in steps if s["id"] == "W2")
    assert row["status"] == "dropped" and "teammate" in row["title"]
    assert ".s-dropped" in (ROOT / "plugins" / "shipwright" / "scripts" / "dashboard.html").read_text()
