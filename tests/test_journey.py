"""The journey's parts: stacked branches per item, each measured against its own base, the plan's PR strategy, and every layer of the stack on
the breakdown's finished work (2026-11-21)."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checks  # noqa: E402
import journey  # noqa: E402
import sw  # noqa: E402
import worktree  # noqa: E402
from test_checklist import git  # noqa: E402


def _clone(tmp_path, monkeypatch, name="cb"):
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    repos = tmp_path / "repos"
    clone = repos / name
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    (clone / "a.py").write_text("x = 1\n")
    git(clone, "add", "a.py")
    git(clone, "commit", "-q", "-m", "base")
    git(clone, "push", "-q", "origin", "HEAD:main")
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repos))
    monkeypatch.setenv("SHIPWRIGHT_WORKTREE_ROOT", str(tmp_path / "wts"))
    monkeypatch.setattr(worktree, "prepare", lambda *a, **k: [])
    return clone


def test_a_stacked_item_is_cut_from_the_previous_items_branch_and_measured_against_it(tmp_path, monkeypatch):
    _clone(tmp_path, monkeypatch)
    w1 = worktree.new("cb", "PD-9", item="W1")
    assert w1.name == "PD-9-W1-cb" and git(w1, "rev-parse", "--abbrev-ref", "HEAD") == "shipwright/PD-9-W1"
    assert sw.diff_base(w1, {}) == "origin/main"
    (w1 / "b.py").write_text("y = 2\n")
    git(w1, "add", "b.py")
    git(w1, "commit", "-q", "-m", "W1")
    w2 = worktree.new("cb", "PD-9", item="W2", base_ref="shipwright/PD-9-W1")
    assert (w2 / "b.py").is_file()                                       # it has W1's code
    assert sw.diff_base(w2, {}) == "shipwright/PD-9-W1"                  # and its own diff is only its own change
    assert sw.changed_files(w2, sw.diff_base(w2, {})) == []
    try:
        worktree.new("cb", "PD-9", item="W3", base_ref="shipwright/PD-9-W7")
        raise AssertionError("a base that does not exist was accepted")
    except ValueError as e:
        assert "not a branch" in str(e)


def test_what_crosses_a_repo_boundary_has_a_producer():
    # the epic of 2026-11-24: the frontend's confirmation card calls a .NET confirm-write route no item built; found only in the final report
    items = [{"id": "W1", "repo": "Degreed"}, {"id": "W3", "repo": "cb", "depends_on": ["W1"]}, {"id": "W10", "repo": "fe", "depends_on": ["W3"]}]
    assert any("contracts missing" in p for p in checks.lint_contracts({}, {}, items))
    assert checks.lint_contracts({}, {}, [{"id": "W1", "repo": "cb"}, {"id": "W2", "repo": "cb"}]) == []     # one repo: nothing crosses
    gap = {"contracts": [{"name": "POST /api/maestro/confirm-write", "kind": "route", "consumers": ["W10"]}]}
    assert any("no producer" in p for p in checks.lint_contracts(gap, {}, items))
    built = {"contracts": [{"name": "X-Maestro-Mcp-Token", "kind": "header", "producer": "W1", "consumers": ["W3", "W10"]}]}
    assert checks.lint_contracts(built, {}, items) == []                      # W10 needs W1 through W3
    loose = {"contracts": [{"name": "tool_call event", "kind": "event", "producer": "W10", "consumers": ["W3"]}]}
    assert any("does not depend on W10" in p for p in checks.lint_contracts(loose, {}, items))
    assert any("consumers must be" in p for p in checks.lint_contracts({"contracts": [{"name": "e", "kind": "event", "producer": "W1", "consumers": ["W9"]}]}, {}, items))


def test_the_plan_chooses_stacked_or_whole_per_repo():
    doc = {"work_items": [{"id": "W%d" % i, "repo": "cb"} for i in range(3)] + [{"id": "F1", "repo": "fe"}]}
    assert journey.pr_strategy(doc, "cb") == "stacked" and journey.pr_strategy(doc, "fe") == "whole"
    doc["pr_strategy"] = {"cb": "whole"}
    assert journey.pr_strategy(doc, "cb") == "whole"
    items = doc["work_items"]
    assert any("pr_strategy is" in p for p in checks.lint_breakdown({"ticket_kind": "story", "pr_strategy": {"cb": "sideways"}}, {}, items, []))
    assert any("no work item" in p for p in checks.lint_breakdown({"ticket_kind": "story", "pr_strategy": {"zz": "whole"}}, {}, items, []))


def test_next_says_how_each_item_starts_for_its_strategy():
    doc = {"work_items": [{"id": "W1", "repo": "cb"}, {"id": "W2", "repo": "cb"}, {"id": "W3", "repo": "cb"}, {"id": "F1", "repo": "fe"}, {"id": "F2", "repo": "fe"}]}
    prog = {"items": {"W1": {"repo": "cb", "branch": "shipwright/PD-9-W1", "worktree": "/w/1", "started_at": 1}}}
    line = journey.start_lines("PD-9", doc, prog, doc["work_items"][1])
    assert "--item W2" in line and "--base shipwright/PD-9-W1" in line and "stacked" in line
    prog["items"]["F1"] = {"repo": "fe", "branch": "shipwright/PD-9", "worktree": "/w/fe", "started_at": 2}
    line = journey.start_lines("PD-9", doc, prog, doc["work_items"][4])
    assert "cd /w/fe" in line and "worktree new" not in line and "--item F2" in line


def test_the_stack_carries_the_breakdowns_finished_work_of_the_other_repos(tmp_path, monkeypatch):
    home = Path(sw.home())
    d = home / "surfaces"
    d.mkdir(parents=True, exist_ok=True)
    (d / "PD-9.progress.json").write_text(json.dumps({"done": ["W1", "W2"], "items": {
        "W1": {"repo": "Degreed", "worktree": "/w/d1", "branch": "shipwright/PD-9-W1", "done_at": 1},
        "W2": {"repo": "Degreed", "worktree": "/w/d2", "branch": "shipwright/PD-9-W2", "done_at": 2},
        "W3": {"repo": "fe-workspace", "worktree": "/w/fe", "branch": "shipwright/PD-9"}}}))
    stack = tmp_path / "stack"
    (stack / "Degreed" / ".git").mkdir(parents=True)
    monkeypatch.setenv("SHIPWRIGHT_STACK_ROOT", str(stack))
    calls = []
    run = lambda cmd, **k: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", "")  # noqa: E731
    out = sw._breakdown_layers({"breakdown": "PD-9", "item": "W3"}, "fe-workspace", run)
    assert out == ["--dotnet", "shipwright/pd-9-w2"]                     # the newest finished .NET item, not main
    assert calls and "/w/d2" in calls[0] and "+shipwright/PD-9-W2:refs/heads/shipwright/pd-9-w2" in calls[0]
    assert sw._breakdown_layers({"ticket": "PD-9"}, "fe-workspace", run) == []


def test_unverified_is_only_for_a_reason_the_stack_cannot_get_past():
    import taskstate as ts
    assert not ts.unverified_ok("no model credentials")
    assert ts.unverified_ok("needs-keys: voice needs LiveKit keys and none are in the stack env")
    assert ts.unverified_ok("blocked [the CLI's browser ready: (served branch) signed-out]")


def test_telemetry_shows_a_breakdowns_journey_and_real_minutes(monkeypatch):
    import telemetry
    rows = [{"ts": "2026-11-21T10:00:00Z", "event": "batch_opened", "session": "S", "key": "PD-9", "questions": 3},
            {"ts": "2026-11-21T10:05:00Z", "event": "batch_closed", "session": "S", "key": "PD-9", "questions": 3, "answered": 2, "defaults": 1},
            {"ts": "2026-11-21T10:06:00Z", "event": "item_started", "session": "S", "key": "PD-9", "item": "W1"},
            {"ts": "2026-11-21T11:00:00Z", "event": "item_done", "session": "S", "key": "PD-9", "item": "W1", "passed": 2, "unverified": 0,
             "criteria": 2, "stack": "sw-1", "minutes": 54},
            {"ts": "2026-11-21T11:01:00Z", "event": "item_started", "session": "S", "key": "PD-9", "item": "W2"},
            {"ts": "2026-11-21T12:00:00Z", "event": "item_blocked", "session": "S", "key": "PD-9", "item": "W2", "cls": "stuck"}]
    r = telemetry.runs(rows)[0]
    assert r["minutes"] == 120.0 and r["breakdown"]["round"]["answered"] == 2 and r["breakdown"]["done"]["W1"]["passed"] == 2
    text = "\n".join(telemetry._fmt_run(r))
    assert "2 item(s) started, 1 done, 1 blocked" in text and "3 questions, 2 answered, 1 defaults" in text and "W2    blocked (stuck)" in text


def _bench(monkeypatch, tmp_path):
    import importlib.util
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path))
    sp = importlib.util.spec_from_file_location("bench_run", ROOT / "bench" / "run.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_the_bench_sees_progress_and_a_waiting_question_round(tmp_path, monkeypatch):
    bench = _bench(monkeypatch, tmp_path)
    home = tmp_path / "home"
    assert bench.progress(home) == (0, 0, 0, (), 0, 0, ())
    (home / "surfaces").mkdir(parents=True)
    (home / "surfaces" / "PD-9.progress.json").write_text(json.dumps({"done": ["W1"], "items": {"W1": {}, "W2": {}}}))
    (home / "questions").mkdir()
    (home / "questions" / "PD-9.json").write_text(json.dumps({"key": "PD-9", "status": "open", "questions": [{"n": 1, "question": "q", "status": "open"}]}))
    assert bench.progress(home)[:3] == (0, 2, 1) and bench.waiting_batch(home)["key"] == "PD-9"


def test_work_inside_an_item_is_progress_but_a_gate_failing_again_is_not(tmp_path, monkeypatch):
    # the epic run of 2026-11-23 was stopped 45 minutes into W1, a minute after its gates passed and its reviewer finished
    bench = _bench(monkeypatch, tmp_path)
    home = tmp_path / "home"
    (home / "telemetry").mkdir(parents=True)
    log = home / "telemetry" / "events-2026-11.jsonl"

    def add(*rows):
        with log.open("a") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))
    add({"event": "gate_result", "key": "PD-9", "gate": "build", "pass": False})
    before = bench.progress(home)
    add({"event": "gate_result", "key": "PD-9", "gate": "build", "pass": False})
    assert bench.progress(home) == before
    add({"event": "gate_result", "key": "PD-9", "gate": "build", "pass": True})
    after_gate = bench.progress(home)
    assert after_gate != before
    # the next item's gates carry the same epic key and gate names (the rerun of 2026-11-23 stalled in W9 when they stopped counting)
    add({"event": "gate_result", "key": "PD-9", "gate": "build", "pass": True})
    after_second = bench.progress(home)
    assert after_second != after_gate
    add({"event": "subagent_end", "type": "shipwright:independent-reviewer"})
    assert bench.progress(home) != after_second


def test_code_changing_in_the_runs_worktree_is_progress(tmp_path, monkeypatch):
    # W9 of the 2026-11-23 rerun: 26 files changed in review fixes, no gate or helper finished for 45 minutes, and the bench stopped it
    import os
    import subprocess
    bench = _bench(monkeypatch, tmp_path)
    wt = tmp_path / "worktrees" / "NEW-1-W9-fe"
    wt.mkdir(parents=True)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(wt)]
    subprocess.run(git + ["init", "-q"], check=True)
    (wt / "a.ts").write_text("a")
    subprocess.run(git + ["add", "."], check=True)
    subprocess.run(git + ["commit", "-qm", "a"], check=True)
    home = tmp_path / "home"
    before = bench.progress(home, ["NEW-*"])
    assert before[-1] and before[-1][0][0] == "NEW-1-W9-fe"
    (wt / "a.ts").write_text("b")
    os.utime(wt / "a.ts", (2000000000, 2000000000))
    edited = bench.progress(home, ["NEW-*"])
    assert edited != before
    assert bench.progress(home, ["NEW-*"]) == edited          # nothing moved since: no progress
    subprocess.run(git + ["commit", "-qam", "b"], check=True)
    assert bench.progress(home, ["NEW-*"]) != edited
    assert bench.progress(home, ["PD-1"]) == bench.progress(home)   # another case's worktrees are not this run's


def test_the_bench_knows_which_breakdown_items_are_left(tmp_path, monkeypatch):
    # the epic of 2026-11-24 ended its turn at W10 with W11 not started, and the cleanup removed the worktrees: a run with items left is kept
    bench = _bench(monkeypatch, tmp_path)
    home = tmp_path / "home"
    (home / "surfaces").mkdir(parents=True)
    (home / "surfaces" / "NEW-2.json").write_text(json.dumps({"work_items": [{"id": "W1"}, {"id": "W10"}, {"id": "W11"}]}))
    assert bench.items_left(home) == ["W1", "W10", "W11"]
    (home / "surfaces" / "NEW-2.progress.json").write_text(json.dumps({"done": ["W1"], "items": {"W1": {}, "W10": {}}}))
    assert bench.items_left(home) == ["W10", "W11"]
    (home / "surfaces" / "NEW-2.progress.json").write_text(json.dumps({"done": ["W1", "W10", "W11"]}))
    assert bench.items_left(home) == []


def test_the_bench_sees_a_session_stuck_on_a_model_api_error(tmp_path, monkeypatch):
    # the continued epic of 2026-11-25 printed a model API error and waited 45 minutes for the stall rule
    bench = _bench(monkeypatch, tmp_path)
    stream = tmp_path / "stream-3.jsonl"

    def say(text):
        return json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})
    stream.write_text("\n".join([say("Now the gates."), say("API Error: could not load the Azure login for the model")]) + "\n")
    assert bench.api_error(stream).startswith("API Error: could not load")
    with stream.open("a") as f:
        f.write(say("Retrying: the gates pass.") + "\n")
    assert bench.api_error(stream) == ""
    assert bench.api_error(tmp_path / "missing.jsonl") == ""


def test_a_stalled_run_writes_where_it_stopped_and_why(tmp_path, monkeypatch):
    bench = _bench(monkeypatch, tmp_path)
    home, run_dir = tmp_path / "home", tmp_path / "run"
    (home / "telemetry").mkdir(parents=True)
    run_dir.mkdir()
    (home / "telemetry" / "events-2026-11.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"ts": "2026-11-21T10:00:00Z", "event": "step_closed", "item": 2},
        {"ts": "2026-11-21T10:01:00Z", "event": "guard_denied", "reason": "a push from a local-only run"},
        {"ts": "2026-11-21T10:02:00Z", "event": "stop_blocked", "reason": "W1 is in progress"}]) + "\n")
    (run_dir / "stream.jsonl").write_text(json.dumps({"type": "result", "result": "I stopped because the build failed"}) + "\n")
    text = bench.stall_report(run_dir, home, "stalled: no progress for 45 minutes")
    assert "a push from a local-only run" in text and "W1 is in progress" in text and "the build failed" in text
    assert (run_dir / "stall.md").is_file()


def test_a_gate_whose_tool_is_missing_is_an_environment_failure_not_a_code_failure():
    out = "ERROR: usage: __main__.py [options]\n__main__.py: error: unrecognized arguments: --timeout=60\n"
    assert sw.gate_env_failure(4, out) == "unrecognized arguments: --timeout=60"
    assert sw.gate_env_failure(1, "1 failed, 3 passed") == ""
    assert sw.gate_env_failure(127, "") .startswith("command not found")
    import taskstate as ts
    g = {"exit": 4, "env": "unrecognized arguments: --timeout=60"}
    assert ts.gate_ok(g) and sw.gate_word(g).startswith("unverified (ENV:")
    assert sw.gate_word({"exit": 1}) == "FAIL"


def test_the_question_round_asks_for_what_only_the_person_can_do(tmp_path, monkeypatch):
    home = Path(sw.home())
    (home / "surfaces").mkdir(parents=True, exist_ok=True)
    (home / "surfaces" / "PD-77.json").write_text(json.dumps({"work_items": [{"id": "W1", "repo": "cb"}]}))
    (tmp_path / "cb" / ".git").mkdir(parents=True)
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path))
    monkeypatch.setenv("SHIPWRIGHT_STACK_ONLY", "sw-")
    steps = journey.readiness("PD-77", probe=lambda c, r: [("unit-tests", "unrecognized arguments: --timeout=60")],
                              stacks=lambda k: [{"name": "pd-1", "url": "https://localhost:1"}, {"name": "sw-a", "url": "https://localhost:44340"}],
                              check=lambda u: {"signed_in": False})
    assert [s["class"] for s in steps] == ["person-step"]                       # a signed-out stack is never a question: sign-in is env based
    assert "--timeout=60" in steps[0]["question"] and not any("browser login" in s["question"] for s in steps)
    assert journey.readiness("PD-77", probe=lambda c, r: [], stacks=lambda k: [{"name": "sw-a", "url": "https://x"}],
                             check=lambda u: {"signed_in": True}) == []


def test_the_question_round_asks_for_dev_keys_when_the_work_has_live_model_evals(tmp_path, monkeypatch):
    import profiles
    home = Path(sw.home())
    (home / "surfaces").mkdir(parents=True, exist_ok=True)
    (home / "surfaces" / "PD-79.json").write_text(json.dumps({"work_items": [{"id": "W1", "repo": "cb"}, {"id": "W2", "repo": "fe"}]}))
    for r in ("cb", "fe"):
        (tmp_path / r / ".git").mkdir(parents=True)
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path))
    monkeypatch.setattr(profiles, "dev_envs", lambda: {})
    kw = dict(probe=lambda c, r: [], stacks=lambda k: [], evals=lambda r: r == "cb")
    steps = journey.readiness("PD-79", **kw)
    assert len(steps) == 1 and steps[0]["ref"] == "dev-keys:cb" and "profile dev-env --repo cb" in steps[0]["question"]
    monkeypatch.setattr(profiles, "dev_envs", lambda: {"cb": {"file": ".env.dev"}})
    assert journey.readiness("PD-79", **kw) == []


def test_a_stack_that_needs_the_vpn_is_a_person_step():
    log = "[22:26:02 INF] Program - Configuring SpiceDB authorization services with endpoint http://10.66.37.200:50051\n" \
          "[06:13:23 INF] Factory - Configured gRPC channel for endpoint: http://10.66.37.200:50051 with resilience pipeline\n" \
          "public endpoint https://api.example.com:443\n"
    assert journey.private_endpoints(log) == [("10.66.37.200", 50051)]
    def refuse(a):
        raise OSError("no route")
    assert journey.unreachable([("10.66.37.200", 50051)], refuse) == ["10.66.37.200:50051"]
    assert journey.unreachable([("10.66.37.200", 50051)], lambda a: None) == []


def test_the_vpn_step_reads_the_startup_line_of_a_long_stack_log(tmp_path, monkeypatch):
    # the epic run of 2026-11-23: the endpoint was line 4 of a 12.8 MB log and the round read only its last 2 MB, so no VPN step was asked
    home = Path(sw.home())
    (home / "surfaces").mkdir(parents=True, exist_ok=True)
    (home / "surfaces" / "PD-78.json").write_text(json.dumps({"work_items": []}))
    logs = tmp_path / "stack" / "logs" / "sw-a"
    logs.mkdir(parents=True)
    (logs / "dotnet.log").write_text("[07:19:53 INF] Program - Configuring SpiceDB authorization services with endpoint http://10.66.37.200:50051\n"
                                     + "[07:20:00 INF] request served\n" * 150000)
    monkeypatch.setenv("SHIPWRIGHT_STACK_HOME", str(tmp_path / "stack"))
    monkeypatch.setenv("SHIPWRIGHT_STACK_ONLY", "sw-")
    def refuse(a):
        raise OSError("no route")
    steps = journey.readiness("PD-78", probe=lambda c, r: [], stacks=lambda k: [{"name": "sw-a", "url": "https://localhost:44340"}],
                              check=lambda u: {"signed_in": True}, connect=refuse)
    assert len(steps) == 1 and "VPN" in steps[0]["question"] and "10.66.37.200:50051" in steps[0]["question"]


def test_a_pass_from_tests_is_not_a_pass_on_the_stack(tmp_path, monkeypatch):
    import taskstate as ts
    t = {"ticket": "PD-9", "item": "W1", "criteria": {"text": "1. a\n2. b"}, "stack": {"url": "https://localhost:44340"},
         "criteria_checks": {"1": {"result": "pass", "env": "unit-test"}, "2": {"result": "pass", "env": "unit-test"}}}
    monkeypatch.setattr(ts, "find_task", lambda p: (p, t))
    monkeypatch.setattr(ts, "unmet", lambda t: [])
    s = journey.done_gate("PD-9", "W1", {"items": {"W1": {"worktree": str(tmp_path)}}})
    assert s["passed"] == 0 and s["unit"] == 2 and s["verified"] is False
    t["criteria_checks"]["1"]["env"] = "https://localhost:44340"
    assert journey.done_gate("PD-9", "W1", {"items": {"W1": {"worktree": str(tmp_path)}}})["verified"] is True
