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
    health.beat({"session_id": "S1", "cwd": "/w"}, "Bash", now=NOW)
    assert health.state(health.load("S1"), NOW + 60)[0] == "working"
    st, why = health.state(health.load("S1"), NOW + 25 * 60)
    assert st == "stalled" and "claude --resume S1" in why


def test_a_run_waiting_on_its_own_work_or_on_the_person_is_not_stalled():
    health.beat({"session_id": "S2"}, "Agent", now=NOW)
    health.wait("S2", "agent", "shipwright:independent-reviewer", ref="a1", now=NOW)
    st, why = health.state(health.load("S2"), NOW + 30 * 60)
    assert st == "waiting on its work" and "independent-reviewer" in why
    assert health.state(health.load("S2"), NOW + (health.AGENT_MAX_MIN + 1) * 60)[0] == "stalled"     # an agent that never ended is not alive
    health.subagent_stop({"session_id": "S2", "agent_id": "a1"})
    assert health.state(health.load("S2"), NOW + 30 * 60)[0] == "stalled"
    health.turn_ended({"session_id": "S2"}, now=NOW)
    assert health.state(health.load("S2"), NOW + 600 * 60)[0] == "waiting on you"                     # the turn ended: nothing is stuck
    health.beat({"session_id": "S2"}, "prompt", now=NOW + 601 * 60)
    assert health.state(health.load("S2"), NOW + 602 * 60)[0] == "working"


def test_the_gates_job_counts_while_its_process_lives():
    health.beat({"session_id": "S3"}, "Bash", now=NOW)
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
    health.wait("S5", "agent", "shipwright:independent-reviewer", ref="r1")
    assert finish_gate.decide(ev) is None
    monkeypatch.setattr(taskstate, "unmet", lambda t: ["no independent review recorded (x)", "gate 'unit' failed (exit 1)"])
    assert "gate 'unit' failed" in finish_gate.decide(ev)["reason"]                                   # only the review waits; a failed gate does not


def test_the_watcher_tells_the_person_once_per_stall():
    health.beat({"session_id": "S6", "cwd": "/w/PD-1-fe"}, "Bash", now=NOW)
    sent = []
    send = lambda title, text: sent.append(text)  # noqa: E731
    assert health.check_once(NOW + 30 * 60, send) == ["S6"] and "claude --resume S6" in sent[0]
    assert health.check_once(NOW + 31 * 60, send) == []                                               # said once
    health.beat({"session_id": "S6", "cwd": "/w/PD-1-fe"}, "Bash", now=NOW + 40 * 60)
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
    health.beat({"session_id": "S8", "cwd": "/w/x"}, "Bash")
    assert sw.main(["sw", "health"]) == 0
    assert "working" in capsys.readouterr().out


def test_a_gate_past_its_limit_is_stopped_with_its_children():
    t0 = time.time()
    r = sw.run_bounded("sleep 30 & sleep 30; wait", "/tmp", dict(os.environ), 1)
    assert r.returncode == 124 and "timed out" in r.stderr and time.time() - t0 < 15
    assert sw.gate_timeout_s("jest", {"gates": [{"name": "jest", "timeout_min": 2}]}) == 120
    assert sw.gate_timeout_s("other", {}) == 45 * 60
