"""A ticket that is already fixed is proven, not assumed: the confirm checklist.

From AIDATASCI-5116 on 2026-11-17: the task finished on 2026-11-12 with draft PR #4649, the prompt hint never reached a headless run, and the run
started the bug checklist again. A finished task (or a commit on main naming the ticket) now starts the confirm checklist, whose verdict follows
from a red before the fix and a green on it, so a PR that does not fix the bug (a false positive) is reported as not fixed."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull}
KEY = "PD-7"
RED = "python3 -B -c 'import sys; sys.path.insert(0, \".\"); from a import f; assert f() == 2, \"f RETURNS %s\" % f()'"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True, env={**os.environ, **GIT_ENV}).stdout.strip()


def make(tmp, fixed: str, msg="fix f", merge=False):
    """A clone under SHIPWRIGHT_REPOS_ROOT whose main has the bug (f returns 1) and a pushed branch with the claimed fix."""
    seed = tmp / "seed"
    seed.mkdir()
    git(seed, "init", "-q", "-b", "main")
    (seed / "a.py").write_text("def f():\n    return 1\n")
    git(seed, "add", ".")
    git(seed, "commit", "-qm", "init")
    git(tmp, "clone", "-q", "--bare", str(seed), "origin.git")
    clone = tmp / "repos" / "app"
    git(tmp, "clone", "-q", str(tmp / "origin.git"), str(clone))
    git(clone, "checkout", "-qb", "shipwright/" + KEY)
    (clone / "a.py").write_text(fixed)
    git(clone, "commit", "-qam", msg)
    git(clone, "push", "-q", "origin", "shipwright/" + KEY)
    if merge:
        git(clone, "checkout", "-q", "main")
        git(clone, "merge", "-q", "--ff-only", "shipwright/" + KEY)
        git(clone, "push", "-q", "origin", "main")
    git(clone, "checkout", "-q", "main")
    git(clone, "fetch", "-q", "origin")
    return clone


@pytest.fixture
def env(tmp_path, monkeypatch):
    tmp = tmp_path.resolve()
    (tmp / "repos").mkdir()
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp / "repos"))
    return tmp


def done_task(pr="https://github.com/example/app/pull/42"):
    d = cl.task_dir(KEY)
    d.mkdir(parents=True, exist_ok=True)
    (d / "state.json").write_text(json.dumps({"ticket": KEY, "kind": "bug", "status": "done", "phase": "handoff", "pr": pr, "updated": 1}))
    (d / "handoff.md").write_text("**Done.** Draft PR %s\n" % pr)


def step(*a):
    return cl.main(list(a))


def st():
    return cl.load(KEY)


def checkout(clone, sha, name):
    d = clone.parent.parent / name
    git(clone, "worktree", "add", "-q", "--detach", str(d), sha)
    return d


def through_2(tmp, clone, capsys=None):
    t = tmp / "ticket.json"
    t.write_text('{"key": "%s", "summary": "f returns 1, should return 2"}' % KEY)
    assert step("done", "1", KEY, "--file", str(t)) == 0
    assert step("done", "2", KEY, "--fix", "origin/shipwright/" + KEY, "--repo", str(clone), "--note", "PR 42 makes f return 2 instead of 1.") == 0
    return st()["fix"]


def test_a_finished_task_starts_the_confirm_checklist_not_the_bug_one(env, capsys):
    done_task()
    cl.start(KEY, "bug", reopen=True)                       # a stray bug checklist from an earlier run
    assert step("start", KEY, "--kind", "bug") == 0
    out = capsys.readouterr().out
    assert st()["kind"] == "confirm" and "already finished %s" % KEY in out and "pull/42" in out and "--reopen" in out
    assert list(cl.task_dir(KEY).glob("checklist.bug.*.json"))   # the stray one is kept aside, never deleted
    import resume
    assert "confirm checklist" in resume.render_one(resume.describe(KEY))


def test_reopen_starts_the_bug_checklist_on_a_finished_task(env):
    done_task()
    assert step("start", KEY, "--kind", "bug", "--reopen") == 0 and st()["kind"] == "bug"


def test_resume_on_a_finished_task_says_to_prove_it(env):
    import resume
    done_task()
    out = resume.render_one(resume.describe(KEY))
    assert "prove the fix works" in out and "shipwright step start %s" % KEY in out and "nothing to do" not in out


def test_a_commit_on_main_naming_the_ticket_starts_the_confirm_checklist(env, capsys):
    make(env, "def f():\n    return 2\n", msg="%s: f returns 2" % KEY, merge=True)
    assert step("start", KEY) == 0
    assert st()["kind"] == "confirm" and "origin/main already has commits naming %s" % KEY in capsys.readouterr().out
    assert not cl.main_commits("PD-77")                      # PD-7 does not match PD-77, nor the reverse


def test_a_real_fix_is_confirmed_red_before_green_after(env):
    done_task()
    clone = make(env, "def f():\n    return 2\n")
    step("start", KEY)
    fx = through_2(env, clone)
    assert fx["before"] == git(clone, "rev-parse", "origin/main") and not fx["merged"]
    before, fix = checkout(clone, fx["before"], "at-before"), checkout(clone, fx["sha"], "at-fix")
    step("done", "3", KEY, "--run", RED, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(before))
    assert st()["items"][2]["status"] == "done"
    step("done", "4", KEY, "--run", "python3 -B -c 'from a import f; print(f())'", "--expect", "pass", "--cwd", str(fix))
    assert st()["items"][3]["status"] == "open" and "same command" in st()["items"][3]["evidence"][-1]["why"]               # a different, easier command
    plain = env / "plain"                                                             # the fixed file copied somewhere: nothing shows which code ran
    plain.mkdir()
    (plain / "a.py").write_text("def f():\n    return 2\n")
    step("done", "4", KEY, "--run", RED, "--expect", "pass", "--cwd", str(plain))
    assert st()["items"][3]["status"] == "open" and "outside a git checkout" in st()["items"][3]["evidence"][-1]["why"]
    step("done", "4", KEY, "--run", RED, "--expect", "pass", "--cwd", str(before / ".."  / "at-before"))
    assert st()["items"][3]["status"] == "open"                                       # green is never measured before the fix (it is red there anyway)
    step("done", "4", KEY, "--run", RED, "--expect", "pass", "--cwd", str(fix))
    assert st()["items"][3]["status"] == "done"
    step("skip", "5", KEY, "--reason", "The fix adds no test; the change is one constant in a.py.")
    step("skip", "6", KEY, "--reason", "Not deployed to staging yet: the PR is an open draft.")
    step("done", "7", KEY, "--note", "unconfirmed: to be safe")
    assert st()["items"][6]["status"] == "open"                                                                              # the evidence says confirmed
    step("done", "7", KEY, "--note", "confirmed: origin/shipwright/PD-7 turns the f() assertion from red to green; no test in the fix.")
    assert st()["verdict"] == "confirmed" and cl.current(st()) is None


def test_a_static_read_must_name_the_commit(env):
    done_task()
    clone = make(env, "def f():\n    return 2\n")
    step("start", KEY)
    fx = through_2(env, clone)
    static = "git show %s:a.py | grep -q 'return 2' || { echo 'f RETURNS 1'; exit 1; }"
    step("done", "3", KEY, "--run", static % "origin/main", "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(clone), "--static")
    assert st()["items"][2]["status"] == "done"                                       # origin/main is the commit before this unmerged fix
    step("done", "4", KEY, "--run", static % "origin/main", "--expect", "pass", "--cwd", str(clone), "--static")
    assert st()["items"][3]["status"] == "open"                                       # still reading main, not the fix
    step("done", "4", KEY, "--run", static % fx["sha"][:10], "--expect", "pass", "--cwd", str(clone), "--static")
    assert st()["items"][3]["status"] == "done"


def test_a_fix_that_does_not_fix_is_reported_not_fixed(env):
    """The false positive: a PR exists and the task says done, but the claimed fix leaves the bug in place."""
    done_task()
    clone = make(env, "def f():\n    # tidied\n    return 1\n")
    step("start", KEY)
    fx = through_2(env, clone)
    before, fix = checkout(clone, fx["before"], "at-before"), checkout(clone, fx["sha"], "at-fix")
    step("done", "3", KEY, "--run", RED, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(before))
    step("done", "4", KEY, "--run", RED, "--expect", "pass", "--cwd", str(fix))
    assert st()["items"][3]["status"] == "open"                                       # it stays red on the fix
    step("skip", "4", KEY, "--reason", "On the fix the same assertion still fails with f RETURNS 1.")
    step("skip", "5", KEY, "--reason", "The fix adds no test, so nothing else covers it.")
    step("skip", "6", KEY, "--reason", "Not deployed to staging yet: the PR is an open draft.")
    step("done", "7", KEY, "--note", "confirmed: the PR is open and the task is done")
    assert st()["items"][6]["status"] == "open"
    step("done", "7", KEY, "--note", "not fixed: on the fix commit the f() assertion still fails with f RETURNS 1.")
    assert st()["verdict"] == "not fixed"
    assert "--reopen" in cl.show(KEY, st())


def test_a_bug_that_never_went_red_cannot_be_confirmed(env):
    done_task()
    clone = make(env, "def f():\n    return 2\n")
    step("start", KEY)
    fx = through_2(env, clone)
    fix = checkout(clone, fx["sha"], "at-fix")
    step("skip", "3", KEY, "--reason", "Tried the unit, the local stack and staging: none shows f returning 1.")
    step("done", "4", KEY, "--run", RED, "--expect", "pass", "--cwd", str(fix))
    step("skip", "5", KEY, "--reason", "The fix adds no test; the change is one constant in a.py.")
    step("skip", "6", KEY, "--reason", "Not deployed to staging yet: the PR is an open draft.")
    step("done", "7", KEY, "--note", "confirmed: it passes on the fix")
    assert st()["items"][6]["status"] == "open"                                       # a green with no red proves nothing
    step("done", "7", KEY, "--note", "unconfirmed: the bug never went red, so the green on the fix proves nothing.")
    assert st()["verdict"] == "unconfirmed"


def test_the_stop_hook_holds_an_open_confirm_checklist(env, monkeypatch):
    import finish_gate
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-Z")
    done_task()
    step("start", KEY)
    out = finish_gate.decide({"session_id": "sess-Z", "cwd": str(env)})
    assert out and out["decision"] == "block" and "open at item 1" in out["reason"]


def test_reopen_waits_for_the_verdict(env):
    """From the false-fix eval: the run saw the fix stay red and ran --reopen at once, so the confirm checklist was put aside with no verdict."""
    done_task()
    clone = make(env, "def f():\n    # tidied\n    return 1\n")
    step("start", KEY)
    through_2(env, clone)
    assert step("start", KEY, "--kind", "bug", "--reopen") == 1 and st()["kind"] == "confirm"
    before = checkout(clone, st()["fix"]["before"], "at-before")
    step("done", "3", KEY, "--run", RED, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(before))
    for n, why in ((4, "On the fix the same assertion still fails with f RETURNS 1."), (5, "The fix adds no test, so nothing else covers it."),
                   (6, "Not deployed to staging yet: the PR is an open draft.")):
        step("skip", str(n), KEY, "--reason", why)
    step("done", "7", KEY, "--note", "not fixed: on the fix commit the f() assertion still fails with f RETURNS 1.")
    assert step("start", KEY, "--kind", "bug", "--reopen") == 0 and st()["kind"] == "bug"
    kept = json.loads(sorted(cl.task_dir(KEY).glob("checklist.confirm.*.json"))[-1].read_text())
    assert kept["verdict"] == "not fixed"


def test_a_ui_fix_cannot_skip_the_browser(env):
    """AIDATASCI-5116 run e: the run skipped the browser item as 'not deployed'; a UI fix is served locally instead."""
    done_task()
    clone = make(env, "def f():\n    return 2\n")
    (clone / "q.component.html").write_text("<p>x</p>\n")
    git(clone, "checkout", "-q", "shipwright/" + KEY)
    (clone / "q.component.html").write_text("<p>x</p>\n")
    git(clone, "add", ".")
    git(clone, "commit", "-qm", "ui")
    git(clone, "push", "-q", "origin", "shipwright/" + KEY)
    git(clone, "checkout", "-q", "main")
    step("start", KEY)
    fx = through_2(env, clone)
    assert fx["ui"] is True
    before, fix = checkout(clone, fx["before"], "at-before"), checkout(clone, fx["sha"], "at-fix")
    step("done", "3", KEY, "--run", RED, "--expect", "fail", "--symptom", "f RETURNS 1", "--cwd", str(before))
    step("done", "4", KEY, "--run", RED, "--expect", "pass", "--cwd", str(fix))
    step("skip", "5", KEY, "--reason", "The fix adds no test; the change is one constant in a.py.")
    assert step("skip", "6", KEY, "--reason", "Not deployed to staging yet: the PR is an open draft.") == 1 and cl.current(st())["id"] == 6
    shot = env / "shot.png"
    shot.write_bytes(b"\x89PNG" + b"\0" * 4096)
    step("done", "6", KEY, "--run", RED, "--expect", "pass", "--cwd", str(fix), "--file", str(shot))
    assert st()["items"][5]["status"] == "done", st()["items"][5]["evidence"]
    step("done", "7", KEY, "--note", "confirmed: red before, green on the fix, and checked in a browser on the served fix.")
    assert st()["verdict"] == "confirmed"


def test_a_session_that_reads_an_open_checklist_is_held(env, monkeypatch):
    """AIDATASCI-5116 run f: the run only ran `shipwright step KEY`, decided it had been done twice, and stopped at item 1 unheld."""
    import finish_gate
    done_task()
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    step("start", KEY)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-R")
    assert finish_gate.decide({"session_id": "sess-R", "cwd": str(env)}) is None
    step(KEY)
    out = finish_gate.decide({"session_id": "sess-R", "cwd": str(env)})
    assert out and out["decision"] == "block" and "open at item 1" in out["reason"]


def test_the_hold_says_to_run_subagents_in_the_foreground(env, monkeypatch):
    """PD-138395 run k: the reproducer agent ran in the background; the run could not wait and ended at item 3."""
    import finish_gate
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-F")
    done_task()
    step("start", KEY)
    reason = finish_gate.decide({"session_id": "sess-F", "cwd": str(env)})["reason"]
    assert "background agent" in reason and "foreground" in reason
    assert "never in the background" in (ROOT / "plugins/shipwright/skills/bug/SKILL.md").read_text()
