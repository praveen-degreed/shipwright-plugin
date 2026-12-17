"""The guided checklist (`shipwright step`): items close in order, only on evidence the code checked, and fresh items reopen when the code changes."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins" / "shipwright" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import checklist as cl  # noqa: E402

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull}


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True, env={**os.environ, **GIT_ENV}).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    """A clone of a bare origin, on a branch cut from origin/main, with one source file."""
    seed = tmp_path / "seed"
    seed.mkdir()
    git(seed, "init", "-q", "-b", "main")
    (seed / "a.py").write_text("def f():\n    return 1\n")
    git(seed, "add", ".")
    git(seed, "commit", "-qm", "init")
    git(tmp_path, "clone", "-q", "--bare", str(seed), "origin.git")
    git(tmp_path, "clone", "-q", "origin.git", "wt")
    wt = tmp_path / "wt"
    git(wt, "checkout", "-qb", "shipwright/PD-1")
    return wt


def step(*a):
    return cl.main(list(a))


def state():
    return cl.load("PD-1")


def write_answers(wt, fix_path="a.py"):
    """The question digest answered for the fixture: f returns 1 at a.py:2, so the fix goes there."""
    cite = [{"path": "a.py", "line": 2, "quote": "return 1", "repo": str(wt)}]
    fix = [{"path": fix_path, "line": 2, "quote": "return 1", "repo": str(wt)}] if fix_path == "a.py" else [{"path": fix_path, "line": 1, "quote": "", "repo": str(wt)}]
    ans = {q["id"]: {"answer": "The answer to %s for the fixture: f returns 1 where 2 is expected." % q["id"], "cites": cite * q.get("cites", 0)}
           for q in cl.fix_questions()}
    ans["fix_place"]["cites"] = fix
    ans["valid"]["answer"] = "valid: f must return 2, as the fixture's own rule says; it returns 1."
    ans["else"]["source"] = fix[0] if fix_path == "a.py" else {"outside": "the fixture's wrong value is made by the test's own input"}
    f = Path(wt).parent / "answers.json"
    f.write_text(json.dumps(ans))
    return f


def record_phase1(wt, key="PD-1"):
    """Phase 1 the cheapest correct way: a probe (staging ready, no local stack) and the data points, with the fixture clone as the repo."""
    s = cl.load(key)
    cl.probe(key, s, browser=lambda: {"ready": True, "origins": [{"origin": "https://staging.degreed.com", "status": "ready"}]}, stack_root=Path(wt).parent / "no-stack")
    old = os.environ.get("SHIPWRIGHT_REPOS_ROOT")
    os.environ["SHIPWRIGHT_REPOS_ROOT"] = str(Path(wt).parent)
    try:
        assert step("facts", key, "--repo", Path(wt).name, "--proof", "AC1=unit", "--datadog-none", "a library function with no service logs",
                    "--docs-none", "no doc describes f", "--answers", str(write_answers(wt))) == 0
        s = cl.load(key)                       # the fresh source recheck, as a confirmed answer: f's `return 1` is the only place, and the fix covers it
        cl.store_source_check(key, s, {"verdict": "confirmed", "why": "f's constant is the only place that makes the value.",
                                       "producers": [{"repo": Path(wt).name, "path": "a.py", "line": 2, "quote": "return 1", "what": "returns the value",
                                                      "covered": True, "model_output": False}]})
    finally:
        if old is None:
            os.environ.pop("SHIPWRIGHT_REPOS_ROOT", None)
        else:
            os.environ["SHIPWRIGHT_REPOS_ROOT"] = old


def close_until(n, wt, tmp_path):
    """Close items 1..n-1 with real evidence (the cheapest form each accepts)."""
    if not cl.exists("PD-1"):
        step("start", "PD-1")
    tj = cl.home() / "triage" / "pd-1" / "ticket.json"   # a pasted report: no Jira discussion for item 2 to check
    if not tj.exists():
        tj.parent.mkdir(parents=True, exist_ok=True)
        tj.write_text('{"key": "PD-1", "summary": "f returns 1", "source": "pasted text", "comments_read": {"source": "jira-cli", "count": 0, "total": 0, "complete": true}}')
    f = tmp_path / "ticket.json"
    f.write_text('{"key": "PD-1", "summary": "f returns 1, should return 2"}')
    claims = tmp_path / "claims.md"
    claims.write_text("| claim | verdict |\n|---|---|\n| f returns 1 at a.py:2 | confirmed |\n")
    # -B: a.py is rewritten with the same size within one second, so a cached .pyc would still be "fresh" and stale
    red = "python3 -B -c 'import sys; sys.path.insert(0, \".\"); from a import f; assert f() == 2'"
    plan = {
        1: ["--file", str(f)],
        2: ["--note", "Expected f() to return 2; it returns 1 for every caller."],
        3: ["--run", red, "--expect", "fail", "--symptom", "AssertionError", "--cwd", str(wt)],
        4: ["--run", red, "--expect", "fail", "--symptom", "AssertionError", "--cwd", str(wt)],
        5: ["--cite", "a.py:2", "--quote", "return 1", "--repo", str(wt)],
        6: ["--note", "No commit in the last six months touches a.py; Datadog not connected."],
        7: ["--note", "1) the constant is wrong 2) a caller overrides it 3) a cache. 1 holds.", "--cite", "a.py:2", "--quote", "return 1", "--repo", str(wt)],
        8: ["--file", str(claims)],
        9: ["--worktree", str(wt)],
        10: ["--run", red + " # the test", "--expect", "fail", "--symptom", "AssertionError", "--cwd", str(wt)],
    }
    cur = cl.current(state())
    for i in range(cur["id"] if cur else n, n):       # resume from the current item
        s = state()
        cl.apply_plan("PD-1", s)
        if cl.item(s, i)["status"] == "skipped":         # an optional item this ticket's plan does not need
            continue
        if i == 9 and not s.get("phase1"):
            record_phase1(wt)
        assert step("done", str(i), "PD-1", *plan[i]) == 0, i
    if n == 9 and not state().get("phase1"):           # the worktree comes next: phase 1 is recorded before it
        record_phase1(wt)
    return red


def test_start_shows_the_first_item_and_items_close_in_order(repo, tmp_path, capsys):
    assert step("start", "PD-1", "--kind", "bug") == 0
    assert "NOW 1. Read the ticket" in capsys.readouterr().out
    assert step("done", "2", "PD-1", "--note", "x" * 30) == 1
    assert "item 1 is the current one" in capsys.readouterr().err
    assert len(state()["items"]) == 15


def test_evidence_of_a_kind_the_item_does_not_take_is_refused(repo, tmp_path, capsys):
    step("start", "PD-1")
    assert step("done", "1", "PD-1", "--note", "I read the ticket carefully today.") == 1
    assert "does not take note evidence" in capsys.readouterr().err


def test_a_note_must_say_something_and_a_file_must_exist(repo, tmp_path):
    step("start", "PD-1")
    step("done", "1", "PD-1", "--file", str(tmp_path / "missing.json"))
    assert state()["items"][0]["status"] == "open"
    assert state()["items"][0]["evidence"][0]["why"] == "no such file"
    f = tmp_path / "t.json"
    f.write_text('{"key": "PD-1", "summary": "a real summary here"}')
    step("done", "1", "PD-1", "--file", str(f))
    step("done", "2", "PD-1", "--note", "short")
    assert state()["items"][1]["status"] == "open"


def test_a_missing_command_is_not_a_red(repo, tmp_path):
    close = close_until(3, repo, tmp_path)
    step("done", "3", "PD-1", "--run", "no-such-command-xyz", "--expect", "fail", "--symptom", "x", "--cwd", str(repo))
    it = state()["items"][2]
    assert it["status"] == "open" and it["evidence"][0]["exit"] == 127 and "did not run" in it["evidence"][0]["why"]
    step("done", "3", "PD-1", "--run", close, "--expect", "fail", "--symptom", "AssertionError", "--cwd", str(repo))
    assert state()["items"][2]["status"] == "done"


def test_a_red_must_show_the_symptom_and_a_missing_test_runner_is_not_a_red(repo, tmp_path, capsys):
    close = close_until(3, repo, tmp_path)
    assert step("done", "3", "PD-1", "--run", close, "--expect", "fail", "--cwd", str(repo)) == 1
    assert "needs --symptom" in capsys.readouterr().err
    step("done", "3", "PD-1", "--run", close, "--expect", "fail", "--symptom", "KeyError", "--cwd", str(repo))
    assert "does not contain the symptom" in state()["items"][2]["evidence"][0]["why"]
    step("done", "3", "PD-1", "--run", "echo \"No module named pytest\" >&2; exit 1", "--expect", "fail", "--symptom", "pytest", "--cwd", str(repo))
    last = state()["items"][2]["evidence"][-1]
    assert not last["ok"] and "did not run" in last["why"]
    assert state()["items"][2]["status"] == "open"


WHOLE = ["npx jest -c apps/lxp/jest.config.dev.mts", "npx jest -c apps/lxp/jest.config.dev.mts --coverage=false", "cd x && npx nx test lxp", "node_modules/.bin/jest --config=jest.config.ts"]
SCOPED = ["npx jest -c apps/lxp/jest.config.dev.mts --coverage=false apps/lxp/src/app/a/b.facade.spec.ts", "npx jest -c cfg.mts a.spec.ts", "npx jest -c cfg.mts -t 'caps the topic'",
          "npx jest -c cfg.mts --testPathPattern=builder", "npx jest -c cfg.mts apps/lxp/src/app/maestro", "pytest tests/test_a.py", "dotnet test X.csproj --filter Name~A"]


def test_a_jest_command_that_names_no_spec_is_refused_before_it_runs(tmp_path):
    """PD-139786: an unscoped red ran the whole lxp suite (12 GB, 15 minutes), and item 11 then had to repeat it exactly."""
    for c in WHOLE:
        assert "whole suite" in cl.unscoped_jest(c), c
        with pytest.raises(cl.StepError, match="whole suite"):
            cl.check_run(c, "fail", cwd=str(tmp_path), symptom="x", run=lambda *a, **k: pytest.fail("the command must not run"))
    for c in SCOPED:
        assert cl.unscoped_jest(c) == "", c


def test_a_cite_must_quote_its_line_also_through_git(repo, tmp_path):
    close_until(5, repo, tmp_path)
    step("done", "5", "PD-1", "--cite", "a.py:2", "--quote", "return 2", "--repo", str(repo))
    assert state()["items"][4]["status"] == "open"
    step("done", "5", "PD-1", "--cite", "a.py:2", "--quote", "return 1", "--repo", str(repo), "--ref", "origin/main")
    assert state()["items"][4]["status"] == "done"


def test_the_worktree_must_be_a_branch_that_contains_origin_main(repo, tmp_path):
    close_until(9, repo, tmp_path)
    git(repo, "checkout", "-q", "main")
    step("done", "9", "PD-1", "--worktree", str(repo))
    assert state()["items"][8]["status"] == "open"
    git(repo, "checkout", "-q", "shipwright/PD-1")
    step("done", "9", "PD-1", "--worktree", str(repo))
    assert state()["items"][8]["status"] == "done"


def test_the_fix_needs_the_test_and_the_original_loop_and_reopens_when_the_code_changes(repo, tmp_path):
    red = close_until(11, repo, tmp_path)
    (repo / "a.py").write_text("def f():\n    return 2\n")
    step("done", "11", "PD-1", "--run", red, "--expect", "pass", "--cwd", str(repo))
    assert state()["items"][10]["status"] == "open"          # one of the two runs
    step("done", "11", "PD-1", "--run", red, "--expect", "pass", "--cwd", str(repo))
    assert state()["items"][10]["status"] == "open"          # the same command twice is not the test and the loop
    step("done", "11", "PD-1", "--run", red + " # the test", "--expect", "pass", "--cwd", str(repo))
    assert state()["items"][10]["status"] == "done"
    git(repo, "add", "a.py")
    git(repo, "commit", "-qm", "fix")                         # same content committed: still fresh
    cl.refresh("PD-1", state())
    assert state()["items"][10]["status"] == "done"
    (repo / "a.py").write_text("def f():\n    return 3\n")   # the code changed after the fix was proven
    assert cl.refresh("PD-1", state()) == [11]
    assert state()["items"][10]["status"] == "open"
    assert "reopened item(s) 11" in (cl.task_dir("PD-1") / "scratchpad.md").read_text()


def test_skipping_the_loop_is_allowed_with_a_reason_and_the_fix_then_needs_only_its_test(repo, tmp_path):
    close_until(3, repo, tmp_path)
    assert step("skip", "3", "PD-1", "--reason", "short") == 1
    assert step("skip", "3", "PD-1", "--reason", "staging signed out, local stack has no data, replay needs the org's config") == 0
    assert step("skip", "5", "PD-1", "--reason", "x" * 40) == 1   # not current
    sp = cl.spec(state(), 11)
    assert cl.needs(sp, state()) == ["run:pass"]


def test_only_marked_items_can_be_skipped_or_blocked(repo, tmp_path, capsys):
    step("start", "PD-1")
    assert step("skip", "1", "PD-1", "--reason", "the ticket is obvious enough to skip") == 1
    assert "not skippable" in capsys.readouterr().err


def test_verify_needs_evidence_and_a_refuted_claim_sends_the_flow_back(repo, tmp_path):
    close_until(9, repo, tmp_path)
    assert step("verify", "f returns 2", "PD-1", "--result", "confirmed", "--cite", "a.py:2", "--quote", "return 2", "--repo", str(repo)) == 1
    assert step("verify", "a cache causes it", "PD-1", "--result", "unconfirmed") == 1
    assert step("verify", "a cache causes it", "PD-1", "--result", "unconfirmed", "--missing", "a trace of the cache hit") == 0
    assert step("verify", "the constant is the cause", "PD-1", "--result", "refuted", "--cite", "a.py:2", "--quote", "return 1",
                "--repo", str(repo), "--instead", "a caller overrides it", "--item", "7") == 0
    s = state()
    assert [it["status"] for it in s["items"][:9]] == ["done", "done", "done", "skipped", "done", "skipped", "open", "open", "open"]   # 4 and 6 not needed by this plan
    assert cl.current(s)["id"] == 7
    pad = (cl.task_dir("PD-1") / "scratchpad.md").read_text()
    assert "[verify] refuted" in pad and "back to item 7" in pad


def test_clean_finds_a_tagged_debug_line_in_a_new_file_and_in_the_diff(repo):
    s = {"items": [{"id": 9, "status": "done", "evidence": [{"kind": "worktree", "ok": True, "path": str(repo)}]}]}
    assert cl.check_clean("DEBUG-", cl.worktree(s))["ok"]
    (repo / "new.py").write_text("print('[DEBUG-a4f2] x')\n")
    assert not cl.check_clean("DEBUG-", str(repo))["ok"]
    (repo / "new.py").unlink()
    (repo / "a.py").write_text("def f():\n    print('[DEBUG-a4f2]')\n    return 1\n")
    assert not cl.check_clean("DEBUG-", str(repo))["ok"]
    assert git(repo, "status", "--porcelain") == "M a.py"     # the index was not touched


def test_a_pr_a_person_marked_ready_closes_the_pr_item_and_one_opened_ready_does_not(repo):
    """PD-140255 (2026-12-04): the person marked the PR ready after the review round; item 14 refused it for not being a draft."""
    head, url = git(repo, "rev-parse", "HEAD"), "https://github.com/degreed/Degreed/pull/59432"

    def fake(cmd, **kw):
        if cmd[:2] == ["gh", "api"]:
            assert cmd[2] == "repos/degreed/Degreed/issues/59432/timeline"
            return subprocess.CompletedProcess(cmd, 0, fake.ready + "\n", "")
        if cmd[:3] == ["gh", "pr", "checks"]:
            return subprocess.CompletedProcess(cmd, 0, "[]", "")
        if cmd[0] == "gh":
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"state": "OPEN", "isDraft": False, "headRefOid": head}), "")
        return subprocess.run(cmd, **kw)
    fake.ready = "praveen-degreed"
    assert cl.check_pr(url, str(repo), fake)["ok"]
    fake.ready = ""
    assert "nobody marked it ready" in cl.check_pr(url, str(repo), fake)["why"]


def test_pr_must_be_an_open_draft_on_the_worktree_head(repo):
    head = git(repo, "rev-parse", "HEAD")

    def fake(cmd, **kw):
        if cmd[0] == "gh":
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"state": "OPEN", "isDraft": fake.draft, "headRefOid": fake.head}), "")
        return subprocess.run(cmd, **kw)
    fake.draft, fake.head = True, head
    assert cl.check_pr("https://x/pull/1", str(repo), fake)["ok"]
    fake.draft = False
    assert "not a draft" in cl.check_pr("https://x/pull/1", str(repo), fake)["why"]
    fake.draft, fake.head = True, "0" * 40
    assert "push the reviewed commit" in cl.check_pr("https://x/pull/1", str(repo), fake)["why"]


def test_task_done_and_the_stop_hook_follow_the_checklist(repo, tmp_path):
    import taskstate
    import finish_gate
    step("start", "PD-1")
    t = {"ticket": "PD-1", "kind": "bug", "status": "active"}
    assert any("checklist item 1 (Read the ticket) is open" in r for r in taskstate.unmet(t))
    assert not cl.is_blocked("PD-1")
    close_until(10, repo, tmp_path)
    step("block", "10", "PD-1", "--reason", "the only seam is a unit test that cannot replay the two-caller chain")
    assert cl.is_blocked("PD-1")
    assert any("is blocked" in r for r in taskstate.unmet(t))
    (repo / ".shipwright").mkdir(exist_ok=True)
    (repo / ".shipwright" / "task.json").write_text(json.dumps({**t, "triage": {"file": "p.md"}}))
    assert finish_gate.decide({"cwd": str(repo), "stop_hook_active": False}) is None   # a recorded block is a genuine stop


def test_every_step_lands_in_the_scratchpad(repo, tmp_path):
    close_until(4, repo, tmp_path)
    pad = (cl.task_dir("PD-1") / "scratchpad.md").read_text().splitlines()
    assert pad[0].endswith("started the bug checklist (15 items)")
    assert any("[3 A command that goes red on this bug] done:" in l and "exit 1 (expected fail, symptom 'AssertionError')" in l for l in pad)


def test_a_pasted_report_becomes_a_redacted_ticket_with_a_local_key(tmp_path, capsys):
    import sw
    src = tmp_path / "report.txt"
    src.write_text("Saving a pathway gives a 500\nSince Tuesday. Reported by jane.doe@example.com\nSteps to reproduce:\n1. open a pathway\n2. save\n")
    assert sw.main(["sw", "triage", "start", "--text", str(src), "--type", "Bug"]) == 0
    out = capsys.readouterr().out
    assert "NEW-1: Saving a pathway gives a 500" in out and "route: triage" in out
    t = json.loads((cl.home() / "triage" / "new-1" / "ticket.json").read_text())
    assert "[email]" in t["description"] and "jane.doe" not in t["description"]
    assert t["steps_to_reproduce"] and t["source"] == "pasted text"
    assert sw.next_local_key() == "NEW-2"
    # a branch of an earlier pasted run, local or pushed, holds its number too (the bench's fresh home restarted at NEW-1 on 2026-11-23)
    clone = Path(os.environ["SHIPWRIGHT_REPOS_ROOT"]) / "fe"
    (clone / ".git").mkdir(parents=True)
    seen = []
    def fake(cmd, **kw):
        seen.append(cmd)
        out = "abc\trefs/heads/shipwright/NEW-7-W12\n" if "ls-remote" in cmd else "refs/heads/shipwright/NEW-3\n"
        return subprocess.CompletedProcess(cmd, 0, out, "")
    assert sw.next_local_key(run=fake) == "NEW-8" and len(seen) == 2


def test_a_jira_ticket_closes_item_2_only_when_its_discussion_brief_checks(repo, tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path / "no-clones"))   # the quote format is checked; no clone to read it in
    close_until(2, repo, tmp_path)
    (cl.home() / "triage" / "pd-1" / "ticket.json").write_text('{"key": "PD-1", "summary": "f returns 1", "comments_read": {"source": "jira-cli", "count": 0, "total": 0, "complete": true}}')   # from Jira
    note = "Expected f() to return 2; it returns 1 for every caller."
    step("done", "2", "PD-1", "--note", note)
    assert state()["items"][1]["status"] == "open" and "no discussion brief" in state()["items"][1]["evidence"][-1]["why"]
    brief = cl.home() / "investigations" / "PD-1" / "discussion.md"
    brief.parent.mkdir(parents=True, exist_ok=True)
    brief.write_text("## Questions\n### Q1 (a, 2026-11-01): why?\nAlready answered on the ticket: no\nAnswer from code: TODO\n## Deviation\n| expectation | verdict |\n|---|---|\n## Conflicts\nnone found\n")
    step("done", "2", "PD-1", "--note", note)
    assert state()["items"][1]["status"] == "open" and "--check` fails" in state()["items"][1]["evidence"][-1]["why"]
    brief.write_text("## Questions\n### Q1 (a, 2026-11-01): why?\nAlready answered on the ticket: no\nAnswer from code: a.py:2 \"return 1\"\n## Deviation\n| expectation | verdict |\n|---|---|\n| f is 2 | deviates |\n## Conflicts\nnone found\n")
    step("done", "2", "PD-1", "--note", note)
    assert state()["items"][1]["status"] == "done"


def test_an_undecided_ask_class_fix_blocks_any_item_and_stops_the_run(repo, tmp_path, capsys):
    close_until(9, repo, tmp_path)
    assert step("block", "9", "PD-1", "--reason", "fix deletes personal data and nobody has decided") == 1   # item 9 is not blockable on its own
    assert step("block", "9", "PD-1", "--ask", "vibes", "--reason", "fix deletes personal data and nobody has decided") == 1
    assert "one of: auth" in capsys.readouterr().err
    assert step("block", "9", "PD-1", "--ask", "personal-data", "--reason", "The fix deletes personal data; options A or B; default A.") == 0
    it = state()["items"][8]
    assert it["status"] == "blocked" and it["ask"] == "privacy" and it["reason"].startswith("needs a person (privacy)")
    assert cl.is_blocked("PD-1")
    assert "needs a person (privacy)" in (cl.task_dir("PD-1") / "scratchpad.md").read_text()


def test_a_static_loop_is_recorded_as_static_and_the_bugs_test_must_execute(repo, tmp_path):
    close_until(3, repo, tmp_path)
    static = "! git show origin/main:a.py | grep -q 'return 2' && echo 'f RETURNS 1' && exit 1"
    step("done", "3", "PD-1", "--run", static, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(repo), "--static")
    it = state()["items"][2]
    assert it["status"] == "done" and it["evidence"][0]["static"]
    pad = (cl.task_dir("PD-1") / "scratchpad.md").read_text()
    assert "[static: reads the code, does not run it]" in pad and "symptom 'f RETURNS 1'" in pad and "git show origin/main:a.py" in pad
    close_until(10, repo, tmp_path)
    step("done", "10", "PD-1", "--run", static, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(repo), "--static")
    assert state()["items"][9]["status"] == "open" and "executes the code" in state()["items"][9]["evidence"][-1]["why"]


def test_resume_follows_the_checklist_not_an_older_next_line(repo, tmp_path):
    import resume
    d = cl.task_dir("PD-1")
    d.mkdir(parents=True, exist_ok=True)
    (d / "scratchpad.md").write_text("- 2026-11-16 NEXT: the person decides; then ship builds step 1\n")
    tj = cl.home() / "triage" / "pd-1" / "ticket.json"
    tj.parent.mkdir(parents=True, exist_ok=True)
    tj.write_text('{"key": "PD-1", "type": "Bug", "summary": "f returns 1", "source": "pasted text"}')
    out = resume.render_one(resume.describe("PD-1"))           # a bug with earlier triage and no checklist yet
    assert "next: start the bug checklist: `shipwright step start PD-1 --kind bug`" in out
    assert "earlier note (superseded by the checklist): 2026-11-16 NEXT" in out and "follow shipwright:bug" in out
    close_until(3, repo, tmp_path)
    out = resume.render_one(resume.describe("PD-1"))
    assert "next: checklist item 3 (A command that goes red on this bug)" in out and "checklist: 2/15 closed" in out
    close_until(9, repo, tmp_path)
    step("block", "9", "PD-1", "--ask", "personal-data", "--reason", "The fix deletes personal data and nobody has decided.")
    assert "is blocked: needs a person (privacy)" in resume.render_one(resume.describe("PD-1"))


def test_a_person_decision_unblocks_an_item_and_a_stale_claims_report_is_refused(repo, tmp_path):
    close_until(8, repo, tmp_path)
    old = tmp_path / "old-claims.md"
    old.write_text("| claim | verdict |\n|---|---|\n| f returns 1 | confirmed |\n")
    os.utime(old, (1, 1))                                        # written long before this checklist started
    assert step("need", "8", "PD-1", "--reason", "the cause needs a fresh recheck here") == 0   # the plan had passed it: added back
    step("done", "8", "PD-1", "--file", str(old))
    assert state()["items"][7]["status"] == "open" and "before this checklist started" in state()["items"][7]["evidence"][-1]["why"]
    close_until(9, repo, tmp_path)                               # a report written now closes it
    assert step("unblock", "9", "PD-1", "--decision", "a decision of twenty plus chars") == 1   # not blocked yet
    step("block", "9", "PD-1", "--ask", "personal-data", "--reason", "The fix deletes personal data and nobody has decided.")
    assert step("unblock", "9", "PD-1", "--decision", "ok") == 1
    assert step("unblock", "9", "PD-1", "--decision", "Delete on removal, decided by product (A. Owner) on 2026-11-18.") == 0
    it = state()["items"][8]
    assert it["status"] == "open" and it["decision"].startswith("Delete on removal") and not cl.is_blocked("PD-1")
    assert "[9 Worktree from the latest main] unblocked: Delete on removal" in (cl.task_dir("PD-1") / "scratchpad.md").read_text()
    step("done", "9", "PD-1", "--worktree", str(repo))
    assert state()["items"][8]["status"] == "done"


def test_the_loop_before_the_worktree_measures_origin_main(repo, tmp_path):
    """Run 3 on PD-132025 grepped the person's checkout, which was on another branch."""
    close_until(3, repo, tmp_path)
    tree_read = "grep -q 'return 1' a.py && echo 'f RETURNS 1' && exit 1"
    step("done", "3", "PD-1", "--run", tree_read, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(repo), "--static")
    assert "must read origin/main through git" in state()["items"][2]["evidence"][-1]["why"]
    (repo / "b.py").write_text("x = 1\n")
    git(repo, "add", "b.py")
    git(repo, "commit", "-qm", "someone's branch work")             # the checkout is now ahead of origin/main
    red = "python3 -B -c 'import sys; sys.path.insert(0, \".\"); from a import f; assert f() == 2'"
    step("done", "3", "PD-1", "--run", red, "--expect", "fail", "--symptom", "AssertionError", "--cwd", str(repo))
    last = state()["items"][2]["evidence"][-1]
    assert not last["ok"] and "not origin/main" in last["why"] and "shipwright/PD-1" in last["why"]
    git(repo, "reset", "-q", "--hard", "origin/main")
    step("done", "3", "PD-1", "--run", red, "--expect", "fail", "--symptom", "AssertionError", "--cwd", str(repo))
    assert state()["items"][2]["status"] == "done"


def test_status_lists_a_checklist_with_no_task_and_marks_it_blocked(repo, tmp_path):
    import status
    close_until(9, repo, tmp_path)
    step("block", "9", "PD-1", "--ask", "personal-data", "--reason", "The fix deletes personal data and nobody has decided.")
    row = next(r for r in status.collect() if r["ticket"] == "PD-1")
    assert row["status"] == "blocked" and row["phase"] == "checklist" and row["human_stops"] == 1
    assert row["checklist"] == {"kind": "bug", "closed": 8, "total": 15, "item": 9, "blocked": True,
                                "now": "item 9 blocked: Worktree from the latest main"}


def test_a_static_script_that_reads_origin_main_itself_is_accepted(repo, tmp_path):
    """Run 4 on PD-132025: red.sh ran `git show origin/main:...` inside; only the command line was read, so it was refused."""
    close_until(3, repo, tmp_path)
    tree = tmp_path / "tree.sh"                                       # a script that greps the working tree is still refused
    tree.write_text("#!/bin/sh\ngrep -q 'return 1' a.py && echo 'f RETURNS 1' && exit 1\n")
    step("done", "3", "PD-1", "--run", "sh %s" % tree, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(repo), "--static")
    assert "must read origin/main through git" in state()["items"][2]["evidence"][-1]["why"]
    script = tmp_path / "red.sh"
    script.write_text("#!/bin/sh\n! git show \"origin/main:a.py\" | grep -q 'return 2' && echo 'f RETURNS 1' && exit 1\n")
    step("done", "3", "PD-1", "--run", "sh %s" % script, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(repo), "--static")
    assert state()["items"][2]["status"] == "done"


def _done_task(key, pr="https://github.com/degreed/fe-workspace/pull/4649"):
    d = cl.task_dir(key)
    d.mkdir(parents=True, exist_ok=True)
    (d / "state.json").write_text(json.dumps({"ticket": key, "kind": "bug", "status": "done", "phase": "handoff", "pr": "", "updated": 1}))
    (d / "handoff.md").write_text("# %s handoff\n\n**Done.** Draft PR %s (branch shipwright/%s).\n" % (key, pr, key))
    (d / "scratchpad.md").write_text("- 2026-11-12 PR: draft %s opened\n" % pr)
    tj = cl.home() / "triage" / key.lower() / "ticket.json"
    tj.parent.mkdir(parents=True, exist_ok=True)
    tj.write_text(json.dumps({"key": key, "type": "Bug", "summary": "s", "source": "pasted text"}))


def test_a_finished_task_is_reported_with_its_pr_and_never_restarted(repo, tmp_path):
    """AIDATASCI-5116: done with draft PR #4649 on 2026-11-12, yet resume said 'start the bug checklist' and the run redid it."""
    import resume
    _done_task("PD-1")
    out = resume.render_one(resume.describe("PD-1"))
    assert "finished (done): https://github.com/degreed/fe-workspace/pull/4649" in out and "prove the fix works" in out and "start the bug checklist" not in out
    cl.start("PD-1", "bug", reopen=True)                                      # a stray bug checklist started on the finished task
    out = resume.render_one(resume.describe("PD-1"))
    assert "finished (done)" in out and "stopped before the build" in out


def test_the_prompt_hint_says_finished_instead_of_resume(repo, tmp_path, capsys, monkeypatch):
    import io
    import prompt_hint
    _done_task("PD-1")
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "lets do another one PD-1", "cwd": str(tmp_path)})))
    prompt_hint.main()
    out = capsys.readouterr().out
    assert "already finished PD-1" in out and "pull/4649" in out and "Resume it now" not in out


def test_a_ticket_handed_to_a_new_session_moves_to_it_and_leaves_the_old_sessions_batch(repo, tmp_path, monkeypatch):
    """PD-139786: restarted in the old terminal, then handed to a new one. It kept the old session id, so it still counted as a peer of that
    session's other tickets and the batch gate stopped item 9 in the new terminal too."""
    import batch
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-OLD")
    close = close_until(3, repo, tmp_path)
    s = state()
    assert s["sessions"] == ["sess-OLD"]
    other = {**s, "ticket": "PD-2", "sessions": ["sess-OLD"]}
    assert batch.same_session(s, other)                       # in the old terminal the two tickets are one batch
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-NEW")
    step("done", "3", "PD-1", "--run", close, "--expect", "fail", "--symptom", "KeyError", "--cwd", str(repo))
    s2 = state()
    assert s2["sessions"] == ["sess-NEW"]                     # taken over: it left the old session
    assert not batch.same_session(s2, other)                  # so the old session's other ticket is no peer in the new terminal
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-NEW")
    step("list", "PD-1")
    assert state()["sessions"] == ["sess-NEW"]                # looking changes nothing


def test_the_stop_hook_holds_this_sessions_open_checklist_before_any_task(repo, tmp_path, monkeypatch):
    """AIDATASCI-5116: the run ended at item 3 asking for staging write approval; no task existed yet, so nothing held it."""
    import finish_gate
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-A")
    close_until(3, repo, tmp_path)
    assert "sess-A" in state()["sessions"]
    ev = {"session_id": "sess-A", "cwd": str(tmp_path)}
    out = finish_gate.decide(ev)
    assert out and out["decision"] == "block" and "open at item 3" in out["reason"] and "step skip 3" in out["reason"]
    assert finish_gate.decide({"session_id": "sess-B", "cwd": str(tmp_path)}) is None          # another session is never held
    assert finish_gate.decide({**ev, "stop_hook_active": True}) is None                        # the loop guard
    step("skip", "3", "PD-1", "--reason", "Staging needs an admin change; local stack and served branch tried, neither shows it.")
    close_until(9, repo, tmp_path)
    assert finish_gate.decide(ev)["decision"] == "block"                                        # item 9 open: a delivery goes on
    step("block", "9", "PD-1", "--ask", "stuck", "--reason", "Jira is down and the ticket cannot be read again.")
    assert finish_gate.decide(ev) is None                                                       # a recorded block is a genuine stop


def test_a_cause_only_run_may_stop_after_item_8_and_not_before(repo, tmp_path, monkeypatch):
    import finish_gate
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-C")
    step("start", "PD-1", "--cause-only")
    assert state()["cause_only"] is True
    ev = {"session_id": "sess-C", "cwd": str(tmp_path)}
    close_until(5, repo, tmp_path)
    assert finish_gate.decide(ev)["decision"] == "block"
    close_until(9, repo, tmp_path)
    assert finish_gate.decide(ev) is None


def test_the_staging_write_rule_lives_in_item_3_and_the_reproducer_only():
    rule = "the TEST user's own learner actions are approved"
    plug = ROOT / "plugins" / "shipwright"
    where = sorted(str(f.relative_to(plug)) for f in list(plug.rglob("*.md")) + list(plug.rglob("*.json")) if rule in f.read_text())
    assert where == ["agents/reproducer.md", "checklists/bug.json"], where


def test_a_persons_decision_is_asked_at_item_9_not_before(repo, tmp_path):
    """PD-138395: the run blocked item 3 with --ask prompts before reproducing or finding the cause; the choice depended on the cause."""
    close_until(3, repo, tmp_path)
    assert step("block", "3", "PD-1", "--ask", "prompts", "--reason", "The fix is a guardrail change and nobody has decided which one.") == 1
    assert cl.current(state())["status"] == "open"
    assert step("block", "3", "PD-1", "--ask", "stuck", "--reason", "Release is down and no other surface runs this code path.") == 0


def test_an_early_ask_block_from_an_older_version_is_reopened(repo, tmp_path):
    close_until(3, repo, tmp_path)
    s = state()
    s["items"][2].update(status="blocked", ask="prompts", reason="needs a person (prompts): which guardrail")
    cl.save("PD-1", s)
    assert step("PD-1") == 0
    it = state()["items"][2]
    assert it["status"] == "open" and "ask" not in it and it["previous"][-1]["status"] == "blocked"


def test_item_3_approves_a_real_model_replay_with_dev_keys_only():
    do = cl.template("bug")["items"][2]["do"]
    assert "real model" in do and "dev keys only" in do and "never print" in do


def test_the_person_can_waive_the_failing_test_when_no_runnable_test_exists(repo, tmp_path):
    """PD-132025: no SQL Server and no SDK on the machine, so no test could go red; the person decided to go on, in their words."""
    close_until(10, repo, tmp_path)
    assert step("waive", "10", "PD-1", "--decision", "ok") == 1                                   # their words, who and when
    assert step("waive", "3", "PD-1", "--decision", "Praveen, 2026-12-15: open the PR without the test") == 1   # not waivable, not current
    assert step("waive", "10", "PD-1", "--decision", "Praveen, 2026-12-15: open the PR without the test") == 0
    s = state()
    it = s["items"][9]
    assert it["status"] == "skipped" and it["waived"] is True and it["decision"].startswith("Praveen, 2026-12-15")
    assert "waived the failing test" in it["reason"]
    assert cl.current(s)["id"] == 11
    assert cl.needs(cl.spec(s, 11), s) == ["run:pass"]                                              # the fix is proven by the loop alone
    assert "[10 The bug's test, red on main's code] waived: Praveen" in (cl.task_dir("PD-1") / "scratchpad.md").read_text()


def test_a_blocked_failing_test_can_be_waived_and_other_items_cannot(repo, tmp_path, capsys):
    close_until(10, repo, tmp_path)
    step("block", "10", "PD-1", "--reason", "No SQL Server and no .NET 8 SDK here, so no test can go red.")
    assert state()["items"][9]["status"] == "blocked"
    assert step("waive", "10", "PD-1", "--decision", "Praveen, 2026-12-15: open the PR without the test") == 0
    assert state()["items"][9]["status"] == "skipped" and state()["items"][9]["waived"]
    capsys.readouterr()
    assert step("waive", "9", "PD-1", "--decision", "Praveen, 2026-12-15: skip the worktree") == 1
    assert "cannot be waived" in capsys.readouterr().err
    assert state()["items"][8]["status"] == "done"


def test_a_waived_test_lifts_the_edit_guard_and_the_pr_says_it_has_no_failing_test(repo, tmp_path):
    import sw
    import taskstate as ts
    t = {"kind": "bug", "ticket": "PD-1", "status": "active", "repro_test": "", "criteria": {"text": "AC1: x", "approved_by": "p"}, "gates": {}, "review": {}}
    close_until(10, repo, tmp_path)
    assert not ts.test_waived(t)
    assert ts.phase_block("src/app.py", t)                                                        # no failing test recorded: only test files may be edited
    step("waive", "10", "PD-1", "--decision", "Praveen, 2026-12-15: open the PR without the test")
    assert ts.test_waived(t).startswith("Praveen, 2026-12-15")
    assert not ts.phase_block("src/app.py", t)
    body = sw.pr_body(t)
    assert "## No failing test" in body and "Praveen, 2026-12-15" in body
