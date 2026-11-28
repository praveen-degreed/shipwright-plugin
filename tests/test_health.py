"""Run health (0.20.8): a run is working, waiting on the person, waiting on its own work, or stalled; the watcher says so once per stall.
PD-135675 (2026-11-27): a session went idle mid-turn and nothing noticed; the Stop hook demanded a review while the reviewer was still running."""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))
import finish_gate  # noqa: E402
import health  # noqa: E402
import post_task  # noqa: E402
import sw  # noqa: E402
import taskstate  # noqa: E402

NOW = 1_800_000_000.0


def test_a_run_is_working_then_stalled_when_its_turn_stays_open_with_nothing_alive():
    health.beat({"session_id": "S1", "cwd": "/w"}, "Bash", now=NOW, phase="post")
    assert health.state(health.load("S1"), NOW + 60)[0] == "working"
    st, why = health.state(health.load("S1"), NOW + 25 * 60)
    assert st == "stalled" and "claude --resume S1" in why


def test_a_run_waiting_on_its_own_work_or_on_the_person_is_not_stalled():
    health.beat({"session_id": "S2"}, "Agent", now=NOW, phase="post")
    health.wait("S2", "agent", "shipwright:independent-reviewer", ref="a1", now=NOW)
    st, why = health.state(health.load("S2"), NOW + 30 * 60)
    assert st == "waiting on its work" and "independent-reviewer" in why
    assert health.state(health.load("S2"), NOW + (health.AGENT_MAX_MIN + 1) * 60)[0] == "stalled"     # an agent that never ended is not alive
    health.subagent_stop({"session_id": "S2", "agent_id": "a1"})
    assert health.state(health.load("S2"), NOW + 30 * 60)[0] == "stalled"
    health.turn_ended({"session_id": "S2"}, now=NOW)
    assert health.state(health.load("S2"), NOW + 600 * 60)[0] == "waiting on you"                     # the turn ended: nothing is stuck
    health.beat({"session_id": "S2"}, "prompt", now=NOW + 601 * 60, phase="prompt")
    assert health.state(health.load("S2"), NOW + 602 * 60)[0] == "working"


def test_the_gates_job_counts_while_its_process_lives():
    health.beat({"session_id": "S3"}, "Bash", now=NOW, phase="post")
    health.wait("S3", "gates", "the gates job", pid=4242, now=NOW)
    d = health.load("S3")
    assert health.state(d, NOW + 40 * 60, alive=lambda p: True)[0] == "waiting on its work"
    assert health.state(d, NOW + 40 * 60, alive=lambda p: False)[0] == "stalled"


def test_a_background_agent_is_recorded_as_a_wait_when_it_starts():
    post_task.record({"session_id": "S4", "tool_name": "Agent", "tool_input": {"subagent_type": "shipwright:independent-reviewer", "run_in_background": True},
                      "tool_response": {"isAsync": True, "agentId": "ag-7", "status": "async_launched"}})
    ws = health.load("S4").get("waits") or []
    assert [(w["kind"], w["what"], w["ref"]) for w in ws] == [("agent", "shipwright:independent-reviewer", "ag-7")]


def test_the_stop_hook_does_not_demand_the_review_while_the_reviewer_runs(tmp_path, monkeypatch):
    t = taskstate.new_task("PD-7", "feature", [], {})
    taskstate.save(tmp_path, t)
    monkeypatch.setattr(taskstate, "unmet", lambda t: ["no independent review recorded (shipwright task review)"])
    ev = {"session_id": "S5", "cwd": str(tmp_path)}
    assert "no independent review recorded" in finish_gate.decide(ev)["reason"]
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    tr = tmp_path / "claude" / "projects" / "-w" / "S5" / "subagents" / "agent-r1.jsonl"
    tr.parent.mkdir(parents=True)
    tr.write_text("{}\n")                                                     # the reviewer is writing its transcript: it is working
    health.wait("S5", "agent", "shipwright:independent-reviewer", ref="r1")
    assert finish_gate.decide(ev) is None
    monkeypatch.setattr(taskstate, "unmet", lambda t: ["no independent review recorded (x)", "gate 'unit' failed (exit 1)"])
    assert finish_gate.decide(ev) is None                                     # 0.21.1: the reviewer's end wakes the run; the failed gate is held then
    health.subagent_stop({"session_id": "S5", "agent_id": "r1"})
    assert "gate 'unit' failed" in finish_gate.decide(ev)["reason"]


def test_the_watcher_tells_the_person_once_per_stall():
    health.beat({"session_id": "S6", "cwd": "/w/PD-1-fe", "tool_input": {"command": "shipwright task gates"}}, "Bash", now=NOW, phase="post")
    sent = []
    send = lambda title, text: sent.append(text)  # noqa: E731
    assert health.check_once(NOW + 30 * 60, send) == ["S6"] and "claude --resume S6" in sent[0]
    assert health.check_once(NOW + 31 * 60, send) == []                                               # said once
    health.beat({"session_id": "S6", "cwd": "/w/PD-1-fe"}, "Bash", now=NOW + 40 * 60, phase="post")
    assert health.check_once(NOW + 70 * 60, send) == ["S6"]                                           # a new stall after new activity


def test_the_watcher_starts_once_and_never_when_switched_off(monkeypatch):
    started = []

    class P:
        pid = os.getpid()                                                                             # alive: a second start sees it running

    def popen(*a, **k):
        started.append(a)
        return P()
    assert health.ensure_watcher(popen) is False and not started                                      # SHIPWRIGHT_WATCH=off (conftest)
    monkeypatch.setenv("SHIPWRIGHT_WATCH", "on")
    assert health.ensure_watcher(popen) is True and health.ensure_watcher(popen) is False and len(started) == 1


def test_status_and_health_show_each_runs_state(capsys):
    health.beat({"session_id": "S8", "cwd": "/w/x", "tool_input": {"command": "shipwright task gates"}}, "Bash")
    assert sw.main(["sw", "health"]) == 0
    assert "working" in capsys.readouterr().out


def test_a_gate_past_its_limit_is_stopped_with_its_children():
    t0 = time.time()
    r = sw.run_bounded("sleep 30 & sleep 30; wait", "/tmp", dict(os.environ), 1)
    assert r.returncode == 124 and "timed out" in r.stderr and time.time() - t0 < 15
    assert sw.gate_timeout_s("jest", {"gates": [{"name": "jest", "timeout_min": 2}]}) == 120
    assert sw.gate_timeout_s("other", {}) == 45 * 60


def test_review_fixes_an_unrelated_agent_end_a_subagents_own_calls_and_an_open_tool():
    """The independent review of 0.20.8: an unrelated SubagentStop cleared the reviewer's wait; a subagent's tool calls reopened an ended turn; a
    permission prompt read as a stall; any Claude session on the machine was watched."""
    health.wait("S9", "agent", "shipwright:independent-reviewer", ref="a1")
    health.subagent_stop({"session_id": "S9", "agent_id": "zz9", "agent_type": "Explore"})
    assert [w["ref"] for w in health.live_waits(health.load("S9"))] == ["a1"]                        # still waiting on the reviewer
    health.turn_ended({"session_id": "S9"}, now=NOW)
    health.beat({"session_id": "S9", "agent_id": "a1"}, "Bash", now=NOW + 60)                         # the reviewer's own tool call
    assert health.load("S9")["turn"] == "ended"
    health.beat({"session_id": "S10", "tool_input": {"command": "shipwright task review"}}, "Bash", now=NOW)
    st, why = health.state(health.load("S10"), NOW + 30 * 60)
    assert st == "waiting on you" and "permission prompt" in why                                       # a tool that never returned
    health.beat({"session_id": "S11"}, "Bash", now=NOW, phase="post")                                 # a session that never touched Shipwright
    assert "S11" not in [r["session"] for r in health.runs(NOW + 30 * 60)]


def test_a_command_that_leaks_a_process_holding_its_output_still_returns():
    r = sw.run_bounded('python3 -c "import os,time; os.setsid(); time.sleep(40)" & echo done', "/tmp", dict(os.environ), 2)
    assert r.returncode == 124


def test_two_gates_runs_never_overlap(tmp_path):
    (tmp_path / ".shipwright").mkdir()
    p = subprocess.Popen(["sleep", "30"])
    try:
        (tmp_path / ".shipwright" / "gates.run").write_text("%d\n" % p.pid)
        assert "already running" in sw._gates_running(tmp_path)
    finally:
        p.kill()
        p.wait()
    assert sw._gates_running(tmp_path) == ""


def test_a_gate_stopped_at_its_limit_fails_and_is_never_excused_by_the_base_branch(tmp_path, monkeypatch):
    pb = {"repo": "demo", "gates": [{"name": "slow", "cmd": "sleep 5", "timeout_min": 0.02}]}
    monkeypatch.setattr(sw, "playbook_for", lambda d: pb)
    monkeypatch.setattr(sw, "baseline_check", lambda *a, **k: {"ok": True, "base": "main", "failures": [], "also_failing_on_base": []})
    monkeypatch.chdir(tmp_path)
    assert sw._task_cmd(["task", "init", "PD-90", "--kind", "feature"]) == 0
    sw._task_cmd(["task", "gates"])
    g = taskstate.find_task(tmp_path)[1]["gates"]["slow"]
    assert g["exit"] == 124 and "baseline" not in g and not taskstate.gate_ok(g)
