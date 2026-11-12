import importlib.util
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("swdriver", ROOT / "plugins" / "shipwright" / "driver" / "swdriver.py")
drv = importlib.util.module_from_spec(spec)
sys.modules["swdriver"] = drv
spec.loader.exec_module(drv)

FAKE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
mode = os.environ.get("FAKE_MODE", "checkpoint")
resumed = "--resume" in args
print(json.dumps({"type": "system", "subtype": "init", "session_id": "sess-1"}))
print("not json at all")
if mode == "checkpoint" and not resumed:
    open(os.path.join(os.environ["SHIPWRIGHT_RUN_DIR"], "checkpoint.json"), "w").write(json.dumps({"kind": "questions", "title": "3 questions", "body": "q"}))
if mode == "fail":
    print(json.dumps({"type": "result", "subtype": "error_max_turns", "is_error": True, "total_cost_usd": 0.5}))
else:
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.25}))
open(os.environ["SHIPWRIGHT_RUN_DIR"] + "/args.txt", "w").write(" ".join(args))
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    fake = tmp_path / "claude"
    fake.write_text(FAKE)
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SHIPWRIGHT_CLAUDE", str(fake))
    monkeypatch.delenv("SHIPWRIGHT_APPROVERS", raising=False)
    monkeypatch.delenv("SHIPWRIGHT_NOTIFY_CMD", raising=False)
    return tmp_path


def test_run_stops_at_checkpoint_and_notifies_once(env):
    run = drv.start("fix PD-1", cwd=str(env))
    assert run["status"] == "awaiting_human" and run["checkpoint"]["title"] == "3 questions"
    assert run["session_id"] == "sess-1"
    d = drv.runs_dir() / run["id"]
    assert "not json at all" in (d / "raw.jsonl").read_text()  # raw output kept untouched
    assert any('"unparsed"' in l for l in (d / "events.jsonl").read_text().splitlines())  # unknown input kept, not dropped
    log = (drv.home() / "notifications.log").read_text()
    assert log.count("needs a human") == 1
    drv.notify(run, "again")  # same status twice stays quiet
    assert (drv.home() / "notifications.log").read_text().count(run["id"]) == 1
    assert "--max-budget-usd 10.0" in (d / "args.txt").read_text() and "--resume" not in (d / "args.txt").read_text()
    assert "%s/skills/<name>/SKILL.md" % drv.PLUGIN in (d / "args.txt").read_text()   # a run reads this plugin's skills, not an old copy found under ~/.claude/plugins


def test_answer_resumes_with_verbatim_text_and_name(env):
    run = drv.start("fix PD-1", cwd=str(env))
    done = drv.answer(run["id"], "Praveen", "skip research: it's a one-liner")
    assert done["status"] == "done" and done["answers"] == 1 and done["cost_usd"] == 0.25  # each leg reports the same cumulative 0.25: not summed to 0.5
    d = drv.runs_dir() / run["id"]
    rec = json.loads((d / "answers.jsonl").read_text().splitlines()[0])
    assert rec["by"] == "Praveen" and rec["text"] == "skip research: it's a one-liner"
    args = (d / "args.txt").read_text()
    assert "--resume sess-1" in args and "skip research: it's a one-liner" in args and "Praveen" in args


def test_answer_refused_for_wrong_state_unnamed_or_unauthorized(env, monkeypatch):
    run = drv.start("x", cwd=str(env))
    with pytest.raises(ValueError, match="needs --text"):
        drv.answer(run["id"], "", "  ")                                     # the answer itself is required; who gave it is not
    monkeypatch.setenv("SHIPWRIGHT_APPROVERS", "Praveen,Madhuri")
    with pytest.raises(ValueError, match="not an approver"):
        drv.answer(run["id"], "Mallory", "approved")
    drv.answer(run["id"], "Madhuri", "ok")
    with pytest.raises(ValueError, match="not waiting"):
        drv.answer(run["id"], "Madhuri", "again")


def test_failure_is_reported_and_costs_recorded(env, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "fail")
    run = drv.start("x", cwd=str(env))
    assert run["status"] == "failed" and run["cost_usd"] == 0.5
    assert "failed: error_max_turns" in (drv.home() / "notifications.log").read_text()


def test_watch_flags_dead_process_and_stop(env):
    run = drv.new_run("x", str(env), dict(drv.DEFAULT_LIMITS))
    run["status"], run["pid"] = "running", 99999999
    drv.save_meta(run)
    assert drv.watch_once() == [run["id"]]
    assert drv.load(run["id"])["status"] == "failed"
    run2 = drv.new_run("y", str(env), dict(drv.DEFAULT_LIMITS))
    assert drv.stop(run2["id"])["status"] == "stopped"


def test_notify_command_receives_text(env, monkeypatch):
    out = env / "got.txt"
    monkeypatch.setenv("SHIPWRIGHT_NOTIFY_CMD", "cat > %s" % out)
    drv.start("x", cwd=str(env))
    assert "needs a human" in out.read_text()


def test_checkpoint_command_writes_into_run_dir(env):
    body = env / "b.md"
    body.write_text("the plan")
    sw = ROOT / "plugins" / "shipwright" / "scripts" / "sw.py"
    e = dict(os.environ, SHIPWRIGHT_RUN_DIR=str(env))
    r = subprocess.run([sys.executable, str(sw), "checkpoint", "--kind", "plan", "--title", "Plan ready", "--body-file", str(body)], capture_output=True, text=True, env=e)
    assert r.returncode == 0 and json.loads((env / "checkpoint.json").read_text())["body"] == "the plan"
    bad = subprocess.run([sys.executable, str(sw), "checkpoint", "--kind", "nope", "--title", "t", "--body-file", str(body)], capture_output=True, text=True, env=e)
    assert bad.returncode == 1


def test_tail_renders_what_the_chief_says_and_does(env):
    run = drv.new_run("x", str(env), dict(drv.DEFAULT_LIMITS))
    lines = [
        {"type": "system", "subtype": "init", "session_id": "s1"},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Starting triage"}, {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "shipwright:rca"}}]}},
        {"type": "assistant", "parent_tool_use_id": "t1", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "git log -1"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "abc123 init"}]}},
        {"type": "result", "subtype": "success", "num_turns": 3, "total_cost_usd": 0.12},
    ]
    raw = drv.runs_dir() / run["id"] / "raw.jsonl"
    raw.write_text("\n".join(json.dumps(l) for l in lines) + "\nnot json\n")
    got = []
    drv.tail(run["id"], out=got.append)
    text = "\n".join(got)
    assert "CHIEF  Starting triage" in text and "TOOL  Agent shipwright:rca" in text
    assert "TOOL  (subagent)  Bash git log -1" in text.replace("TOOL  (subagent)", "TOOL  (subagent)") or "(subagent)" in text
    assert "->  abc123 init" in text and "success  turns 3  cost $0.12" in text and "?  not json" in text


def test_epic_run_starts_ready_children_within_limits(env, monkeypatch):
    f = drv.home() / "epics" / "pd-1" / "epic.json"
    f.parent.mkdir(parents=True)
    kid = lambda k, after=(), ok=True: {"key": k, "state": "planned", "blocked_by": list(after), "approved": ok, "summary": k, "run_id": ""}  # noqa: E731
    f.write_text(json.dumps({"key": "PD-1", "summary": "the epic", "children": [kid("PD-2"), kid("PD-3", ["PD-2"]), kid("PD-4"), kid("PD-5", ok=False)]}))
    monkeypatch.setattr(drv, "start", lambda task, cwd, limits, foreground: {"id": "run-" + task.split()[1]})
    e = drv.epic_step("PD-1", str(env), parallel=1, max_budget_usd=100)
    assert e["_started"] == ["PD-2"]  # one at a time; PD-3 waits for PD-2, PD-5 was never approved
    e = drv.epic_step("PD-1", str(env), parallel=1, max_budget_usd=100)
    assert e["_started"] == []  # PD-2 is still running (no meta file means it keeps its state)
    saved = json.loads(f.read_text())
    saved["children"][0]["state"], saved["children"][0]["run_id"] = "done", ""
    f.write_text(json.dumps(saved))
    e = drv.epic_step("PD-1", str(env), parallel=5, max_budget_usd=100)
    assert sorted(e["_started"]) == ["PD-3", "PD-4"]
    saved = json.loads(f.read_text())
    for c in saved["children"]:
        c["cost_usd"] = 60
    f.write_text(json.dumps(saved))
    assert drv.epic_step("PD-1", str(env), parallel=5, max_budget_usd=100)["_started"] == []  # budget spent: nothing new starts


def test_resume_continues_a_failed_run_in_the_same_session_without_recording_any_answer(env, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "fail")
    run = drv.start("x", cwd=str(env))
    assert run["status"] == "failed" and run["session_id"] == "sess-1"
    monkeypatch.setenv("FAKE_MODE", "ok")
    done = drv.resume(run["id"])
    assert done["status"] == "done" and done.get("resumes") == 1
    d = drv.runs_dir() / run["id"]
    args = (d / "args.txt").read_text()
    assert "--resume sess-1" in args and "interrupted" in args
    assert not (d / "answers.jsonl").exists()  # a recovery is not a human answer
    with pytest.raises(ValueError, match="only a failed or stopped"):
        drv.resume(run["id"])  # a finished run is not resumed


def test_resume_refuses_a_run_waiting_for_a_human_and_a_run_with_no_session(env):
    waiting = drv.start("x", cwd=str(env))
    assert waiting["status"] == "awaiting_human"
    with pytest.raises(ValueError, match="takes an answer"):
        drv.resume(waiting["id"])
    r = drv.new_run("y", str(env), dict(drv.DEFAULT_LIMITS))
    r["status"] = "failed"
    drv.save_meta(r)
    with pytest.raises(ValueError, match="no session"):
        drv.resume(r["id"])


def test_the_driver_ships_inside_the_plugin_with_a_command_on_the_path():
    plugin = ROOT / "plugins" / "shipwright"
    assert (plugin / "driver" / "swdriver.py").exists() and not (ROOT / "driver").exists()
    assert drv.PLUGIN == plugin.resolve()
    wrapper = plugin / "bin" / "shipwright-driver"
    assert wrapper.exists() and wrapper.stat().st_mode & stat.S_IEXEC
    out = subprocess.run([str(wrapper), "list"], capture_output=True, text=True, env=dict(__import__("os").environ, SHIPWRIGHT_HOME=str(ROOT / "nonexistent-home")))
    assert out.returncode == 0


def _budget_fake(env, cost, subtype="success", route_usd=0.75):
    """A fake claude that records a route budget (as `shipwright task init --route` does) and then reports its cost."""
    code = FAKE.replace('if mode == "fail":', '''open(os.path.join(os.environ["SHIPWRIGHT_RUN_DIR"], "budget.json"), "w").write(json.dumps({"tickets": {"PD-1": %s}}))
if mode == "fail":''' % route_usd)
    code = code.replace('"subtype": "success", "is_error": False, "total_cost_usd": 0.25', '"subtype": "%s", "is_error": %s, "total_cost_usd": %s' % (subtype, subtype != "success", cost))
    f = env / "claude"
    f.write_text(code)


def test_route_budget_stops_the_run_for_the_human(env, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "plain")
    _budget_fake(env, cost=0.9, subtype="error_max_budget_usd")
    run = drv.start("fix PD-1", cwd=str(env))
    assert run["status"] == "awaiting_human" and run["checkpoint"]["kind"] == "budget" and "0.90" in run["checkpoint"]["title"]
    assert drv.route_budget(run) == 0.75
    assert "budget" in (drv.home() / "notifications.log").read_text()


def test_a_run_inside_its_route_budget_finishes_normally(env, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "plain")
    _budget_fake(env, cost=0.5)
    run = drv.start("fix PD-1", cwd=str(env))
    assert run["status"] == "done"


def test_a_later_leg_is_capped_to_what_remains_and_extra_budget_is_recorded_with_the_answer(env, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "plain")
    _budget_fake(env, cost=0.9, subtype="error_max_budget_usd")
    run = drv.start("fix PD-1", cwd=str(env))
    with pytest.raises(ValueError):
        drv.answer(run["id"], "alice", "more", add_budget=-1.0)
    # answering without adding budget does not launch another spending pass: it is still at the budget
    again = drv.answer(run["id"], "alice", "keep going")
    assert again["status"] == "awaiting_human" and again["checkpoint"]["kind"] == "budget"
    _budget_fake(env, cost=1.2)
    done = drv.answer(run["id"], "alice", "the ticket is riskier than it looked", add_budget=1.0)
    d = drv.runs_dir() / run["id"]
    assert done["status"] == "done" and done["budget_extra"] == 1.0
    assert "--max-budget-usd 0.77" in (d / "args.txt").read_text()  # (0.75 + 1.0 - 0.9 spent) x 0.9 headroom, rounded
    assert any('"alice"' in l and "riskier" in l for l in (d / "answers.jsonl").read_text().splitlines())


def test_no_route_means_the_global_limit_only(env):
    run = drv.start("fix PD-1", cwd=str(env))
    assert drv.route_budget(run) is None and "--max-budget-usd 10.0" in (drv.runs_dir() / run["id"] / "args.txt").read_text()


def test_without_a_route_the_started_limit_is_the_total_for_all_legs(env):
    run = drv.start("fix PD-1", cwd=str(env))                       # default fake run: one cheap leg
    run["limits"]["max_budget_usd"], run["cost_usd"], run["session_id"] = 4.0, 3.0, "s1"
    assert drv.total_budget(run) == 4.0
    drv._launch(run, "go on")
    assert "--max-budget-usd 0.9" in (drv.runs_dir() / run["id"] / "args.txt").read_text()   # 90% of what the whole run has left
    run["cost_usd"] = 4.0                                            # spent it all: ask, do not spend
    out = drv._launch(run, "go on")
    assert out["status"] == "awaiting_human" and out["checkpoint"]["kind"] == "budget"
    run["budget_extra"] = 1.5                                        # a named person added budget
    assert drv.total_budget(run) == 5.5


def test_live_view_estimates_cost_and_progress_while_a_leg_runs():
    st = drv._live_new(1.0)                      # 1.0 USD already spent in earlier legs
    msg = lambda i, tool: {"type": "assistant", "message": {"id": i, "usage": {"input_tokens": 1000, "output_tokens": 1000, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 10000},
                                                              "content": [{"type": "tool_use", "name": "Bash", "input": {"command": tool}}]}}
    drv._live_step(st, msg("m1", "ls"))
    drv._live_step(st, msg("m1", "ls"))          # the same message seen again: counted once
    drv._live_step(st, msg("m2", "git log\nsecond line"))
    v = drv._live_view(st)
    weighted = 2 * (1000 + 5000 + 1000)          # two messages: input 1000, output 1000 x5, cache read 10000 x0.1
    assert v["tool_calls"] == 3 and v["last_action"] == "Bash git log second line" and v["estimated"] is True
    assert v["est_cost_usd"] == round(1.0 + weighted / 1e6 * drv.LIVE_RATE_USD_PER_MTOK, 2)


def test_a_finished_run_shows_the_real_cost_and_a_running_one_shows_an_estimate(env):
    run = drv.start("fix PD-1", cwd=str(env))
    assert run["live"]["estimated"] is False and run["live"]["est_cost_usd"] == run["cost_usd"]
    run["status"], run["live"] = "running", {"estimated": True, "est_cost_usd": 2.34, "tool_calls": 7, "last_action": "Bash ls"}
    assert "~$2.34" in drv._line(run) and "7 tool calls" in drv._line(run)


def _prepared_investigation(env, monkeypatch, key="PD-7", checkpoint_kind="proposal", status="awaiting_human"):
    """A finished investigation waiting at its proposal, with its proposal file and a checkout of one repo."""
    import subprocess as sp
    monkeypatch.setenv("FAKE_MODE", "plain")
    monkeypatch.setenv("SHIPWRIGHT_ALLOWED_TOOLS", "x")      # build_from sets this in the process: have pytest put it back afterwards
    monkeypatch.delenv("SHIPWRIGHT_ALLOWED_TOOLS")
    run = drv.new_run("Investigate Jira ticket %s on your own" % key, str(env), dict(drv.DEFAULT_LIMITS))
    run.update({"mode": "investigate", "ticket": key, "status": status, "checkpoint": {"kind": checkpoint_kind, "title": "%s: proposal" % key, "body": "x"}})
    drv.save_meta(run)
    inv = drv.home() / "investigations" / key
    inv.mkdir(parents=True)
    (inv / "proposal.md").write_text("# proposal\n")
    g = lambda cwd, *c: sp.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *c], cwd=cwd, check=True, capture_output=True)  # noqa: E731
    origin, repos = env / "origin.git", env / "repos"
    repos.mkdir()
    sp.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    g(repos, "clone", "-q", str(origin), "Repo")
    clone = repos / "Repo"
    (clone / "a.txt").write_text("one")
    g(clone, "add", "-A")
    g(clone, "commit", "-qm", "base")
    g(clone, "push", "-q", "origin", "HEAD:main")
    g(clone, "checkout", "-q", "-b", "my-own-feature")                      # the person's clone is on some other branch
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repos))
    monkeypatch.delenv("SHIPWRIGHT_WORKTREE_ROOT", raising=False)
    return run


def test_build_works_in_a_worktree_cut_from_the_latest_main_of_the_persons_own_clone(env, monkeypatch):
    import subprocess as sp
    src = _prepared_investigation(env, monkeypatch)
    clone = env / "repos" / "Repo"
    other = env / "other"                                                                                              # someone else pushes to main after the clone was last fetched
    sp.run(["git", "clone", "-q", str(env / "origin.git"), str(other)], check=True)
    (other / "newer.txt").write_text("two")
    for c in (["add", "-A"], ["commit", "-qm", "newer main"], ["push", "-q", "origin", "HEAD:main"]):
        sp.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *c], cwd=other, check=True, capture_output=True)
    built = drv.build_from(src["id"], "Repo", "alice", "approved, option A only", max_budget_usd=3.0)
    wt = env / "repos" / "worktrees" / "PD-7-repo"
    assert built["mode"] == "build" and built["ticket"] == "PD-7" and built["built_from"] == src["id"] and built["cwd"] == str(wt.resolve())
    assert (wt / "newer.txt").read_text() == "two"                                                                     # cut from the freshly fetched origin/main, not the stale or checked-out branch
    assert sp.run(["git", "branch", "--show-current"], cwd=wt, capture_output=True, text=True).stdout.strip() == "shipwright/PD-7"
    assert sp.run(["git", "branch", "--show-current"], cwd=clone, capture_output=True, text=True).stdout.strip() == "my-own-feature"   # the person's clone is untouched
    assert not (clone / "newer.txt").exists()
    assert "worktree" in sp.run(["git", "worktree", "list"], cwd=clone, capture_output=True, text=True).stdout or str(wt.resolve()) in sp.run(["git", "worktree", "list"], cwd=clone, capture_output=True, text=True).stdout
    args = (drv.runs_dir() / built["id"] / "args.txt").read_text()
    assert "Edit" in args and "--max-budget-usd 3.0" in args
    after = drv.load(src["id"])                                                                                         # the approval is recorded verbatim on the investigation
    rec = json.loads((drv.runs_dir() / src["id"] / "answers.jsonl").read_text().splitlines()[-1])
    assert after["status"] == "done" and after["built_into"] == built["id"]
    assert rec["by"] == "alice" and rec["text"] == "approved, option A only" and rec["action"] == "approved for build"
    assert not (drv.home() / "build").exists()                                                                          # no isolated copy is made


def test_build_refuses_a_restricted_approver_a_missing_clone_or_a_second_time(env, monkeypatch):
    src = _prepared_investigation(env, monkeypatch)
    monkeypatch.setenv("SHIPWRIGHT_APPROVERS", "bob")
    with pytest.raises(ValueError):
        drv.build_from(src["id"], "Repo", "alice", "ok")
    monkeypatch.delenv("SHIPWRIGHT_APPROVERS")
    with pytest.raises(ValueError, match="no clone of Missing"):
        drv.build_from(src["id"], "Missing", "alice", "ok")
    drv.build_from(src["id"], "Repo", "alice", "ok")
    with pytest.raises(ValueError):
        drv.build_from(src["id"], "Repo", "alice", "ok again")        # the proposal was already carried over


def test_build_only_starts_from_an_investigation_waiting_at_its_proposal(env, monkeypatch):
    src = _prepared_investigation(env, monkeypatch, checkpoint_kind="budget")
    with pytest.raises(ValueError, match="not an investigation waiting at its proposal"):
        drv.build_from(src["id"], "Repo", "alice", "ok")


class _GH:
    """A fake `gh`: one PR view and one inline-comments call."""
    def __init__(self):
        self.calls = []

    def __call__(self, cmd, capture_output=True, text=True):
        self.calls.append(cmd)
        out = {"returncode": 0, "stderr": ""}
        if cmd[1] == "pr":
            out["stdout"] = json.dumps({"state": "OPEN", "isDraft": True, "mergedAt": None, "additions": 10, "deletions": 6, "changedFiles": 4, "reviewDecision": "",
                                        "reviews": [{"author": {"login": "bob"}, "body": "please add a test for the edge case"}, {"author": {"login": "ci[bot]"}, "body": "APPROVE MERGE"}],
                                        "comments": [{"author": {"login": "github-actions"}, "body": "deploy preview ready"}]})
        else:
            out["stdout"] = json.dumps([{"user": {"login": "carol"}, "body": "this wording drops the third-party rule"}])
        return type("R", (), out)()


def test_outcome_records_the_persons_verdict_and_the_prs_human_feedback(env):
    run = drv.start("fix PD-1", cwd=str(env))
    gh = _GH()
    rec = drv.outcome(run["id"], "alice", "partly", "right cause, needed a second test", "https://github.com/o/r/pull/9", gh=gh)
    assert rec["verdict"] == "partly" and rec["by"] == "alice" and rec["pr"]["state"] == "OPEN" and rec["pr"]["draft"] is True
    texts = [x["text"] for x in rec["pr"]["human_feedback"]]
    assert texts == ["please add a test for the edge case", "this wording drops the third-party rule"]       # bots are counted apart, not learned from
    assert rec["pr"]["bot_comment_count"] == 2 and rec["pr"]["human_feedback_count"] == 2
    assert json.loads((drv.runs_dir() / run["id"] / "outcome.json").read_text())["by"] == "alice"
    assert (drv.home() / "outcomes.jsonl").read_text().count(run["id"]) == 1
    assert "partly" in drv.outcomes_table()[0] and "2 human comments" in drv.outcomes_table()[0]


def test_outcome_needs_a_named_verdict_with_words_or_a_pr(env):
    run = drv.start("fix PD-1", cwd=str(env))
    with pytest.raises(ValueError):
        drv.outcome(run["id"], "alice", "great", "text")          # not a verdict word
    with pytest.raises(ValueError):
        drv.outcome(run["id"], "", "right", "text")                # no name
    with pytest.raises(ValueError):
        drv.outcome(run["id"])                                    # nothing to record
    with pytest.raises(ValueError):
        drv.outcome(run["id"], pr="https://example.com/x")       # not a PR url


def test_release_is_an_allowed_observability_mode_and_the_datadog_tools_are_read_only():
    t = drv.investigate_prompt("PD-1", observability="release")
    assert "staging and release" in t and "never customer-facing" in t and "observability: release" in t
    with pytest.raises(ValueError):
        drv.investigate_prompt("PD-1", observability="prod")
    tools = drv.DATADOG_READ_TOOLS.split(",")
    assert tools and all(x.startswith("mcp__plugin_datadog_mcp__") for x in tools)
    for bad in ("create", "delete", "edit", "upsert", "recover", "submit", "write"):
        assert not any(bad in x for x in tools), bad                                  # nothing that changes Datadog is ever allowlisted


def test_deliver_runs_a_bug_to_the_pr_with_one_set_of_triage_questions_and_nothing_else(env, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_ALLOWED_TOOLS", "x")
    monkeypatch.delenv("SHIPWRIGHT_ALLOWED_TOOLS")
    monkeypatch.setenv("FAKE_MODE", "plain")
    with pytest.raises(ValueError):
        drv.deliver("not a key")
    run = drv.deliver("PD-9", max_budget_usd=2.0)
    assert run["mode"] == "deliver" and run["ticket"] == "PD-9"
    args = (drv.runs_dir() / run["id"] / "args.txt").read_text()
    assert "PD-9" in args and "--kind questions" in args and "every question" in args.lower() and "--kind pr" in args   # one batch of questions at triage, then the PR
    assert "Never merge, mark ready, deploy" in args and "no questions and no approvals" in args and "--max-budget-usd 2.0" in args


def test_a_waiting_run_is_shown_and_handed_to_the_session_that_starts(env, monkeypatch, capsys):
    run = drv.start("fix PD-1", cwd=str(env))
    assert drv.main(["swdriver", "show", run["id"]]) == 0
    shown = capsys.readouterr().out
    assert "3 questions" in shown and "shipwright-driver answer %s" % run["id"] in shown
    ss = importlib.util.spec_from_file_location("session_start", ROOT / "plugins" / "shipwright" / "scripts" / "session_start.py")
    mod = importlib.util.module_from_spec(ss)
    ss.loader.exec_module(mod)
    monkeypatch.delenv("SHIPWRIGHT_RUN_DIR", raising=False)
    out = mod.decide({"cwd": str(env)})["hookSpecificOutput"]["additionalContext"]
    assert run["id"] in out and "waiting for the person" in out and "Never answer for them" in out
    monkeypatch.setenv("SHIPWRIGHT_RUN_DIR", str(env))
    assert mod.decide({"cwd": str(env)}) is None                 # a driver run is not the person's session
    drv.answer(run["id"], "Praveen", "go")
    monkeypatch.delenv("SHIPWRIGHT_RUN_DIR")
    assert mod.decide({"cwd": str(env)}) is None                 # nothing waits any more


def test_story_gives_what_a_run_said_and_did_without_tool_results(env):
    run = drv.start("fix PD-1", cwd=str(env))
    raw = drv.runs_dir() / run["id"] / "raw.jsonl"
    raw.write_text("\n".join(json.dumps(e) for e in [
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Looking at the quiz code"}, {"type": "tool_use", "name": "Bash", "input": {"command": "git log"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "a long result"}]}},
    ]) + "\n")
    lines = drv.story(run["id"], 10)
    assert lines == ["CHIEF  Looking at the quiz code", "TOOL  Bash git log"]
    assert len(drv.story(run["id"], 1)) == 1
