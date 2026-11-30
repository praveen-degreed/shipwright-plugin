"""0.21.4: several tickets in one session, a subagent each (2026-11-30, nine Maestro character-limit bugs, PD-139759 to PD-139821).

Each test pins one rule the run broke: a keyless `step` picked whichever checklist was touched last, the hooks read the task from the session's
folder, a moved base could not be recorded, the review and the integrity gate measured from the wrong point, a required human approval read as
failing CI, a second repo's task replaced the first one's record, the browser commands crashed, hung or misreported, and one session's last action
and dollars were shown under every ticket."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import browser  # noqa: E402
import checklist as cl  # noqa: E402
import guard  # noqa: E402
import health  # noqa: E402
import integrity  # noqa: E402
import scope  # noqa: E402
import sw  # noqa: E402
import taskstate  # noqa: E402
import telemetry  # noqa: E402
import transcripts  # noqa: E402
import whose  # noqa: E402
from test_checklist import close_until, git, repo  # noqa: E402,F401


def _task(root: Path, key: str, **extra) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    t = taskstate.new_task(key, "bug", [], {}, False, "")
    t.update(extra)
    taskstate.save(root, t)
    return t


# ---------------------------------------------------------------- 1. keyless step commands

def test_a_keyless_step_command_is_refused_when_several_checklists_are_open(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cl.main(["start", "PD-1"]) == 0
    assert cl.main(["list"]) == 0                       # one open: the key may be left out
    assert cl.main(["start", "PD-2"]) == 0
    capsys.readouterr()
    assert cl.main(["list"]) == 1
    err = capsys.readouterr().err
    assert "2 checklists are open (PD-1, PD-2)" in err and "name the ticket" in err
    assert cl.main(["list", "PD-1"]) == 0               # named: fine


def test_step_verify_reads_a_ticket_key_in_the_claim_slot_as_the_key(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    cl.main(["start", "PD-1"])
    cl.main(["start", "PD-2"])
    seen = []
    monkeypatch.setattr(cl, "verify", lambda key, s, claim, a, run=None: seen.append((key, claim)) or "ok")
    assert cl.main(["verify", "PD-2", "f returns 1 at a.py:2", "--result", "confirmed"]) == 0
    assert seen == [("PD-2", "f returns 1 at a.py:2")]  # the key is the ticket, the sentence is the claim
    capsys.readouterr()
    assert cl.main(["verify", "PD-2", "PD-1", "--result", "confirmed"]) == 1
    assert "the claim is a sentence, not a ticket key" in capsys.readouterr().err
    assert cl.main(["verify", "f returns 1", "--result", "confirmed"]) == 1    # keyless with two open: refused, nothing recorded
    assert len(seen) == 1


# ---------------------------------------------------------------- 2. the task is the call's own, not the session folder's

def _agent_transcript(tmp_path: Path, sid: str, agent: str, brief: str, parent: str = "") -> Path:
    main = tmp_path / "claude" / "projects" / "proj" / ("%s.jsonl" % sid)
    sub = main.with_suffix("") / "subagents"
    sub.mkdir(parents=True, exist_ok=True)
    main.write_text("")
    (sub / ("agent-%s.jsonl" % agent)).write_text(json.dumps({"type": "user", "message": {"role": "user", "content": brief},
                                                              "timestamp": "2026-11-30T05:00:00Z"}) + "\n")
    (sub / ("agent-%s.meta.json" % agent)).write_text(json.dumps({"agentType": "shipwright:implementer", "parentAgentId": parent}))
    return main


def test_a_subagent_edits_its_own_worktree_while_the_session_sits_in_another(tmp_path):
    a, b = tmp_path / "wt-a", tmp_path / "wt-b"
    ready = {"kind": "feature", "criteria": {"text": "AC1: x", "approved_by": "Pat"}}          # past the plan: edits are allowed in scope
    _task(a, "PD-1", **ready)
    _task(b, "PD-2", scope=["src/**"], **ready)
    ev = {"tool_name": "Write", "cwd": str(a), "tool_input": {"file_path": str(b / "src" / "x.py")}}
    assert scope.decide(ev) is None                         # was: "outside the task's worktree" (PD-1's)
    out = scope.decide(dict(ev, tool_input={"file_path": str(b / "other.py")}))
    assert "outside the approved scope" in json.dumps(out)  # PD-2's own scope applies to PD-2's files
    out = scope.decide(dict(ev, tool_input={"file_path": "/opt/another-clone/y.py"}))    # not temp, not notes: another repo
    assert "outside the task's worktree" in json.dumps(out)  # a file in no task stays the folder's task's rule


def test_the_guard_takes_a_subagents_ticket_from_its_brief_and_a_command_from_its_paths(tmp_path):
    a, b = tmp_path / "wt-a", tmp_path / "wt-b"
    _task(a, "PD-1")
    _task(b, "PD-2")
    notes = "cat ~/.shipwright/tasks/PD-2/scratchpad.md"
    main_thread = {"tool_name": "Bash", "cwd": str(a), "tool_input": {"command": notes}}
    assert "another task's folder" in guard.other_task_folder(main_thread)          # the rule itself stands
    assert guard.other_task_folder(dict(main_thread, tool_input={"command": "cd %s && %s" % (b, notes)})) is None
    tp = _agent_transcript(tmp_path, "sess-12345678", "abc123", "Work only in %s on PD-2. Never push." % b)
    sub = dict(main_thread, agent_id="abc123", transcript_path=str(tp))
    assert guard.other_task_folder(sub) is None                                     # the subagent works on PD-2
    assert whose.key_of(sub) == "PD-2" and whose.key_of(main_thread) == "PD-1"


def test_a_nested_subagent_takes_its_parents_ticket(tmp_path):
    b = tmp_path / "wt-b"
    _task(b, "PD-2")
    tp = _agent_transcript(tmp_path, "sess-12345678", "parent1", "Fix PD-2 in %s." % b)
    _agent_transcript(tmp_path, "sess-12345678", "child1", "Read the brief file and do what it says.", parent="parent1")
    assert whose.key_of({"tool_name": "Read", "cwd": str(tmp_path), "agent_id": "child1", "transcript_path": str(tp), "tool_input": {}}) == "PD-2"


# ---------------------------------------------------------------- 3. a task can move: re-base, and item 9 records a new worktree

def _env():
    return {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
            "GIT_CONFIG_GLOBAL": os.devnull}


def _g(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True, env=_env()).stdout.strip()


def _commit(cwd, path, text, msg):
    p = Path(cwd) / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    _g(cwd, "add", path)
    _g(cwd, "commit", "-qm", msg)


@pytest.fixture
def stacked(tmp_path, monkeypatch):
    """origin with main; item W1's branch off main; W2's worktree stacked on W1 (base.json says W1); then main moves on."""
    for k, v in _env().items():
        if k.startswith("GIT_"):
            monkeypatch.setenv(k, v)
    seed = tmp_path / "seed"
    seed.mkdir()
    _g(seed, "init", "-q", "-b", "main")
    _commit(seed, "tests/test_old.py", "def test_a():\n    assert 1\n    assert 2\n", "init")
    _g(tmp_path, "clone", "-q", "--bare", str(seed), "origin.git")
    _g(tmp_path, "clone", "-q", "origin.git", "wt")
    wt = tmp_path / "wt"
    _g(wt, "checkout", "-qb", "shipwright/PD-1-W1")
    _commit(wt, "w1.py", "x = 1\n", "w1")
    _g(wt, "push", "-q", "origin", "shipwright/PD-1-W1")
    _g(wt, "checkout", "-qb", "shipwright/PD-1-W2")
    _commit(wt, "w2.py", "y = 2\n", "w2")
    (wt / ".shipwright").mkdir()
    (wt / ".shipwright" / "base.json").write_text(json.dumps({"base_ref": "shipwright/PD-1-W1", "base_sha": _g(wt, "rev-parse", "shipwright/PD-1-W1")}))
    _commit(seed, "tests/test_old.py", "def test_a():\n    assert 1\n", "main drops an assertion")   # main's own change, not this item's
    _commit(seed, "m.py", "z = 3\n", "main moves on")
    _g(seed, "push", "-q", str(tmp_path / "origin.git"), "main")
    _g(wt, "fetch", "-q", "origin")
    return wt


def test_task_rebase_merges_the_new_base_and_records_it(stacked):
    t = {"ticket": "PD-1"}
    out = sw.task_rebase(stacked, t, "origin/main")
    assert "based on origin/main" in out and "no force push" in out
    rec = json.loads((stacked / ".shipwright" / "base.json").read_text())
    assert rec["base_ref"] == "origin/main" and rec["previous"]["base_ref"] == "shipwright/PD-1-W1" and t["base"] == rec
    assert subprocess.run(["git", "merge-base", "--is-ancestor", "origin/main", "HEAD"], cwd=stacked).returncode == 0
    assert sw.diff_base(stacked) == "origin/main"
    assert "already contains it" in sw.task_rebase(stacked, t, "origin/main")


def test_task_rebase_aborts_a_conflict_and_changes_nothing(stacked, tmp_path):
    _commit(tmp_path / "seed", "w2.py", "y = 99\n", "main writes w2 too")
    _g(tmp_path / "seed", "push", "-q", str(tmp_path / "origin.git"), "main")
    _g(stacked, "fetch", "-q", "origin")
    head = _g(stacked, "rev-parse", "HEAD")
    with pytest.raises(ValueError, match="conflicts in w2.py"):
        sw.task_rebase(stacked, {"ticket": "PD-1"}, "origin/main")
    assert _g(stacked, "rev-parse", "HEAD") == head and not _g(stacked, "status", "--porcelain", "--untracked-files=no")
    assert json.loads((stacked / ".shipwright" / "base.json").read_text())["base_ref"] == "shipwright/PD-1-W1"


def test_item_9_records_a_new_worktree_after_it_closed(repo, tmp_path):
    close_until(10, repo, tmp_path)
    assert cl.worktree(cl.load("PD-1")) == str(repo.resolve())
    moved = tmp_path / "wt2"
    git(repo, "worktree", "add", "-q", "-b", "shipwright/PD-1-again", str(moved), "origin/main")
    with pytest.raises(cl.StepError, match="--reason"):
        cl.move_worktree("PD-1", cl.load("PD-1"), str(moved), "")
    out = cl.move_worktree("PD-1", cl.load("PD-1"), str(moved), "the stacked base moved; recut from main")
    assert "worktree is now %s" % moved.resolve() in out
    assert cl.worktree(cl.load("PD-1")) == str(moved.resolve())


def test_a_new_worktree_waits_for_item_9(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cl.main(["start", "PD-3"])
    with pytest.raises(cl.StepError, match="item 9 is not closed"):
        cl.move_worktree("PD-3", cl.load("PD-3"), str(tmp_path), "x")


# ---------------------------------------------------------------- 4 and 5. the review and the integrity gate measure the item's own change

def test_the_integrity_gate_does_not_count_mains_commits_on_a_stale_stacked_base(stacked):
    _g(stacked, "merge", "-q", "--no-edit", "origin/main")       # the branch took main in; base.json still names W1, which lags main
    assert integrity.check(stacked, "shipwright/PD-1-W1") == []  # was: tests/test_old.py: 1 assertion(s) removed (main's commit)
    _commit(stacked, "tests/test_w2.py", "x = 1\n", "w2 test")
    _commit(stacked, "tests/test_w2.py", "x = 2\n", "w2 test again")
    _commit(stacked, "tests/test_old.py", "def test_a():\n    pass\n", "w2 weakens a test")
    assert integrity.check(stacked, "shipwright/PD-1-W1") == ["tests/test_old.py: 1 assertion(s) removed, 0 added"]   # its own still counts


def test_a_stacked_items_review_diffs_from_its_own_base(stacked):
    seen = []

    def run(cmd, **kw):
        seen.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="no claude here")
    res = sw.review_run({"ticket": "PD-1"}, stacked, run)
    assert not res["ok"]
    prompt = seen[0][2]
    w1 = _g(stacked, "rev-parse", "shipwright/PD-1-W1")
    assert "git diff %s HEAD" % w1 in prompt and "origin/main...HEAD" not in prompt


# ---------------------------------------------------------------- 6. a required human approval is a person's step, not failing CI

def _gh(checks):
    def fake(cmd, **k):
        if cmd[:3] == ["gh", "pr", "view"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"state": "OPEN", "isDraft": True, "headRefOid": "abc", "url": cmd[3]}), stderr="")
        if cmd[:3] == ["gh", "pr", "checks"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(checks), stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    return fake


def test_a_pr_whose_only_red_check_is_a_human_approval_waits_on_a_person():
    url = "https://github.com/degreed/Degreed/pull/1"
    e = cl.check_pr(url, "", _gh([{"name": "build", "bucket": "pass"}, {"name": "check-human-approval", "bucket": "fail"}]))
    assert e["ok"] and "check-human-approval" in e["waiting_on_person"] and e["ci"]["failing"] == []
    assert "waiting on a person's approval: check-human-approval" in cl._brief(e)
    e = cl.check_pr(url, "", _gh([{"name": "unit", "bucket": "fail"}, {"name": "check-human-approval", "bucket": "fail"}]))
    assert not e["ok"] and e["ci"]["failing"] == ["unit"] and "check-human-approval" not in e["why"]
    e = cl.check_pr(url, "", _gh([{"name": "gate", "bucket": "fail", "description": "Waiting for 1 code owner review"}]))
    assert e["ok"] and e["ci"]["awaiting_person"] == ["gate"]


# ---------------------------------------------------------------- 7. one ticket, a task in several repos

def test_a_second_repos_task_keeps_the_first_repos_record(tmp_path):
    fe, be = tmp_path / "PD-9-fe", tmp_path / "PD-9-be"
    _task(fe, "PD-9", playbook="fe-workspace")
    _task(be, "PD-9", playbook="Degreed")
    snap = json.loads((cl.home() / "tasks" / "PD-9" / "state.json").read_text())
    assert {r["repo"] for r in snap["repos"]} == {"fe-workspace", "Degreed"}
    assert {r["worktree"] for r in snap["repos"]} == {str(fe), str(be)}
    taskstate.write_handoff_copy(fe, {"ticket": "PD-9", "playbook": "fe-workspace"}, "**Done** fe side\n")
    kept = taskstate.write_handoff_copy(be, {"ticket": "PD-9", "playbook": "Degreed"}, "**Done** backend side\n")
    text = kept.read_text()
    assert "## Degreed" in text and "backend side" in text and "## fe-workspace" in text and "fe side" in text


def test_the_stop_hook_finds_either_repos_task(tmp_path, monkeypatch):
    import finish_gate
    fe, be = tmp_path / "PD-9-fe", tmp_path / "PD-9-be"
    _task(fe, "PD-9", playbook="fe-workspace")
    time.sleep(1.1)
    _task(be, "PD-9", playbook="Degreed")
    root, t = finish_gate.recent_task()
    assert t and t["ticket"] == "PD-9" and Path(root) == be


# ---------------------------------------------------------------- 8. the browser commands

def test_browser_plan_outside_a_git_checkout_lists_the_origins(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sw, "list_profiles", lambda: [{"name": "p", "url": "https://staging.degreed.com", "session": "stg", "default": True}])
    assert sw.main(["sw", "browser", "plan"]) == 0                     # was: TypeError from Path(None)
    assert "https://staging.degreed.com" in capsys.readouterr().out
    assert sw.serve_status(None) == {}
    assert sw.main(["sw", "serve", "stop"]) == 1


def test_help_prints_the_usage_and_runs_nothing(monkeypatch, capsys):
    monkeypatch.setattr(sw, "browser_ready", lambda *a, **k: pytest.fail("help ran the command"))
    assert sw.main(["sw", "browser", "ready", "--help"]) == 0
    assert "shipwright browser ready" in capsys.readouterr().out
    assert sw.main(["sw", "step", "-h"]) == 0
    assert "shipwright step start KEY" in capsys.readouterr().out


class _Pw:
    """A fake playwright-cli that records its calls and fails the ones named in FAIL with STDERR."""

    def __init__(self, fail=(), stderr="", landed="https://staging.degreed.com/me", slow=()):
        self.calls, self.kw, self.fail, self.stderr, self.landed, self.slow = [], [], fail, stderr, landed, slow

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        self.kw.append(kw)
        verb = next((x for x in cmd[2:] if not x.startswith("-")), "")
        if verb in self.slow:
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
        rc = 1 if verb in self.fail else 0
        return subprocess.CompletedProcess(cmd, rc, stdout='"%s"' % self.landed if verb == "eval" else "", stderr=self.stderr if rc else "")


def test_a_profile_in_use_is_said_as_such_not_unreachable():
    msg = "Error: browserType.launchPersistentContext: Failed to create a ProcessSingleton for your profile directory"
    ok, text = browser.check_one("https://staging.degreed.com", "stg", _Pw(fail=("open",), stderr=msg))
    assert not ok and "PROFILE IN USE" in text and "UNREACHABLE" not in text
    res = browser.login("https://staging.degreed.com", "stg", done=True, run=_Pw(fail=("goto",), stderr="the user data directory is already in use"))
    assert not res["ok"] and "PROFILE IN USE" in res["text"] and "UNREACHABLE" not in res["text"]
    ok, text = browser.check_one("https://localhost:44330", "stg", _Pw(landed="chrome-error://chromewebdata/"))
    assert not ok and "UNREACHABLE" in text                              # a page that did not load is still unreachable


def test_the_browser_check_never_waits_on_stdin_and_is_bounded_as_a_whole(monkeypatch):
    run = _Pw()
    ok, _ = browser.check_one("https://staging.degreed.com", "stg", run)
    assert ok and all(k.get("stdin") == subprocess.DEVNULL for k in run.kw)
    ok, text = browser.check_one("https://staging.degreed.com", "stg", _Pw(slow=("goto",)))
    assert not ok and "did not finish within" in text and "install it" not in text
    monkeypatch.setattr(browser, "budget_s", lambda: 30)
    real = time.time
    monkeypatch.setattr(browser.time, "time", lambda: real() + 3600 if len(browser._DEADLINE) and run.calls else real())
    ok, text = browser.check_one("https://staging.degreed.com", "stg", run)
    assert not ok and "did not finish within 30s" in text
    assert browser._DEADLINE == []


# ---------------------------------------------------------------- 9. last action and cost per ticket, not per session

def test_cost_marks_are_diffed_along_the_session_so_no_dollar_counts_twice():
    rows = [{"ts": "2026-11-30T05:00:0%dZ" % i, "event": "cost_mark", "session": "s1", "work": w, "phase": "build", "key": w,
             "input_tokens": n, "model": "claude-opus-5-5"} for i, (w, n) in enumerate([("PD-1", 100), ("PD-2", 250), ("PD-1", 400)])]
    runs = {r["key"]: r for r in telemetry.runs(rows)}
    assert runs["PD-1"]["work"]["PD-1"]["tokens"] == 100 + 150 and runs["PD-2"]["work"]["PD-2"]["tokens"] == 150
    assert runs["PD-1"]["session_tickets"] == ["PD-1", "PD-2"]


def test_a_tickets_transcript_numbers_are_its_own_subagents_only(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    sid = "sess-12345678"

    def reply(n, t="2026-11-30T05:01:00Z"):
        return json.dumps({"type": "assistant", "timestamp": t, "message": {"role": "assistant", "id": "m%d" % n, "model": "claude-opus-5-5",
                                                                          "usage": {"input_tokens": n, "output_tokens": 0}}}) + "\n"
    main = _agent_transcript(tmp_path, sid, "a1", "Fix PD-1 in /w/PD-1-degreed.")
    _agent_transcript(tmp_path, sid, "a2", "Fix PD-2 in /w/PD-2-degreed.")
    _agent_transcript(tmp_path, sid, "a3", "Review the diff.", parent="a2")
    main.write_text(reply(5000))
    sub = main.with_suffix("") / "subagents"
    for a, n in (("a1", 100), ("a2", 200), ("a3", 30)):
        with open(sub / ("agent-%s.jsonl" % a), "a") as fh:
            fh.write(reply(n))
    tok = lambda s: sum(u["input_tokens"] for u in s["tokens"].values())  # noqa: E731
    assert tok(transcripts.stats(sid)) == 5330                                  # alone: the whole session, as before
    one = transcripts.stats(sid, key="PD-1", known=["PD-1", "PD-2"])
    two = transcripts.stats(sid, key="PD-2", known=["PD-1", "PD-2"])
    assert tok(one) == 100 and tok(two) == 230 and one["own_agents_only"]       # the nested reviewer is PD-2's; the session's own thread is nobody's


def test_each_ticket_shows_its_own_last_action(tmp_path):
    a, b = tmp_path / "wt-a", tmp_path / "wt-b"
    _task(a, "PD-1")
    _task(b, "PD-2")
    now = time.time()
    health.beat({"session_id": "s-1", "cwd": str(a), "tool_name": "Read", "tool_input": {"file_path": str(a / "x.py")}}, "Read", now=now - 600)
    tp = _agent_transcript(tmp_path, "s-1", "ag2", "Fix PD-2 in %s." % b)
    health.beat({"session_id": "s-1", "cwd": str(a), "agent_id": "ag2", "transcript_path": str(tp), "tool_name": "Bash",
                 "tool_input": {"command": "pytest"}}, "Bash", now=now - 30)
    d = health.load("s-1")
    assert d["last"] == "Read"                                   # a subagent's call is not the session's turn
    d.update(state="working", detail="last: Read")
    one, two = health.for_key(d, "PD-1", now), health.for_key(d, "PD-2", now)
    assert "last for PD-1: Read, 10m ago" in one["detail"]
    assert "last for PD-2: Bash" in two["detail"] and "(a subagent)" in two["detail"]
    assert health.for_key(d, "PD-3", now) is None              # 0.21.7: no action of its own in this session: not live here
