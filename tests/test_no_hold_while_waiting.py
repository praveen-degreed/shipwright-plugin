"""0.21.1: a run waiting on its own background work is not held. PD-135675 (2026-11-26): 66 Stop-hook holds demanded the blast-radius write-up
while the run waited on the experts building, the reviewers and the gates job it needed first; each hold cost a model turn for nothing."""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))
import finish_gate  # noqa: E402
import health  # noqa: E402
import sw  # noqa: E402
import taskstate  # noqa: E402

MISSING = ["no blast-radius analysis recorded (shipwright:blast-radius skill, then shipwright task blast-radius)", "no independent review recorded (x)"]


def _task(tmp_path, monkeypatch, sid):
    taskstate.save(tmp_path, taskstate.new_task("PD-7", "feature", [], {}))
    monkeypatch.setattr(taskstate, "unmet", lambda t: list(MISSING))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    return {"session_id": sid, "cwd": str(tmp_path)}


def _agent(tmp_path, sid, ref, quiet_s=0):
    """A background agent with its own transcript, last written quiet_s ago."""
    tr = tmp_path / "claude" / "projects" / "-w" / sid / "subagents" / ("agent-%s.jsonl" % ref)
    tr.parent.mkdir(parents=True, exist_ok=True)
    tr.write_text("{}\n")
    t = time.time() - quiet_s
    os.utime(tr, (t, t))
    health.wait(sid, "agent", "shipwright:fastapi-expert", ref=ref)


def test_no_hold_while_an_expert_or_reviewer_works_whatever_step_is_missing(tmp_path, monkeypatch):
    ev = _task(tmp_path, monkeypatch, "B1")
    assert "no blast-radius analysis recorded" in finish_gate.decide(ev)["reason"]         # nothing running: the step is demanded
    _agent(tmp_path, "B1", "x1")
    assert finish_gate.decide(ev) is None                                                  # the expert's end wakes the run
    health.subagent_stop({"session_id": "B1", "agent_id": "x1"})
    assert "no blast-radius analysis recorded" in finish_gate.decide(ev)["reason"]


def test_an_agent_that_never_reported_does_not_excuse_the_run_forever(tmp_path, monkeypatch):
    ev = _task(tmp_path, monkeypatch, "B2")
    health.wait("B2", "agent", "shipwright:implementer", ref="x2", now=time.time() - (health.AGENT_MAX_MIN + 1) * 60)
    assert finish_gate.decide(ev)["decision"] == "block"


def test_while_the_gates_job_runs_the_hold_says_to_wait_for_it_in_one_command(tmp_path, monkeypatch):
    ev = _task(tmp_path, monkeypatch, "B3")
    p = subprocess.Popen(["sleep", "30"])
    try:
        health.wait("B3", "gates", "the gates job", pid=p.pid, now=time.time() - 120)
        r = finish_gate.decide(ev)["reason"]
        assert "gates job is still running (started 2m ago)" in r and "shipwright task gates --wait" in r and "no blast-radius analysis" in r
    finally:
        p.kill()
        p.wait()
    assert "Next:" in finish_gate.decide(ev)["reason"]                                     # the job ended: the usual hold


def test_gates_wait_returns_when_the_job_ends_and_says_to_wait_again_when_it_does_not(tmp_path, monkeypatch, capsys):
    (tmp_path / ".shipwright").mkdir()
    job = tmp_path / ".shipwright" / "gates-job.json"
    monkeypatch.setattr(taskstate, "find_task", lambda root: (tmp_path, {"required_gates": [], "gates": {}}))
    monkeypatch.setenv("SHIPWRIGHT_GATES_WAIT_S", "20")                                   # a bound, so a broken wait fails instead of hanging
    short = subprocess.Popen(["sleep", "1"])
    import threading
    threading.Thread(target=short.wait, daemon=True).start()                               # reaped when it ends, as the real job is
    job.write_text('{"pid": %d, "started": "now"}' % short.pid)
    t0 = time.time()
    rc = sw.gates_job(tmp_path, ["task", "gates", "--wait"])
    assert rc != 3 and time.time() - t0 < 10                                              # waited for it, then gave the result
    long = subprocess.Popen(["sleep", "30"])
    try:
        job.write_text('{"pid": %d, "started": "now"}' % long.pid)
        monkeypatch.setenv("SHIPWRIGHT_GATES_WAIT_S", "0.5")
        capsys.readouterr()
        assert sw.gates_job(tmp_path, ["task", "gates", "--wait"]) == 3
        assert "run `shipwright task gates --wait` again" in capsys.readouterr().out
    finally:
        long.kill()
        long.wait()


def test_task_gates_wait_goes_to_the_wait_not_a_new_gates_run(tmp_path, monkeypatch):
    monkeypatch.setattr(sw, "playbook_for", lambda d: {"repo": "demo", "gates": [{"name": "slow", "cmd": "sleep 30"}]})
    monkeypatch.chdir(tmp_path)
    assert sw._task_cmd(["task", "init", "PD-92", "--kind", "feature"]) == 0
    seen = []
    monkeypatch.setattr(sw, "gates_job", lambda root, a: seen.append(a) or 3)
    assert sw._task_cmd(["task", "gates", "--wait"]) == 3 and seen and "--wait" in seen[0]


def test_review_an_agent_that_died_or_was_never_named_does_not_let_the_run_stop(tmp_path, monkeypatch):
    """The review of 0.21.1: the Mac slept and the expert died with it; resumed within two hours, every Stop would have ended the turn with
    nothing to wake the run, and the watcher would not have called it stalled."""
    ev = _task(tmp_path, monkeypatch, "B4")
    _agent(tmp_path, "B4", "x4", quiet_s=health.AGENT_QUIET_S + 60)
    assert finish_gate.decide(ev)["decision"] == "block"
    assert health.live_waits(health.load("B4")) == []                                      # the watcher no longer counts it as work going on
    ev = _task(tmp_path, monkeypatch, "B5")
    health.wait("B5", "agent", "general-purpose", ref="")                                  # started with no id: nothing can match its end
    assert finish_gate.decide(ev)["decision"] == "block"


def test_review_an_agent_also_covers_the_holds_before_a_task_and_between_items(tmp_path, monkeypatch):
    import checklist
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(checklist, "session_hold", lambda sid: "Shipwright checklist PD-8 is open at item 3")
    ev = {"session_id": "B6", "cwd": str(tmp_path / "nowhere")}
    assert "open at item 3" in finish_gate.decide(ev)["reason"]
    _agent(tmp_path, "B6", "x6")
    assert finish_gate.decide(ev) is None and finish_gate.decide(dict(ev, stop_hook_active=True)) is None


def test_review_a_real_stop_and_an_agent_beating_the_gates_job(tmp_path, monkeypatch):
    ev = _task(tmp_path, monkeypatch, "B7")
    p = subprocess.Popen(["sleep", "30"])
    try:
        health.wait("B7", "gates", "the gates job", pid=p.pid)
        _agent(tmp_path, "B7", "x7")
        assert finish_gate.decide(ev) is None                                              # the agent wakes the run; the gates are checked then
    finally:
        p.kill()
        p.wait()
    t = taskstate.find_task(tmp_path)[1]
    t.setdefault("needs", []).append({"class": "stuck", "question": "q", "default": "d", "evidence": "e", "status": "open"})
    taskstate.save(tmp_path, t)
    monkeypatch.setattr(taskstate, "open_needs", lambda t: [{"class": "stuck"}])
    assert finish_gate.decide(ev) is None                                                  # a real stop stays a stop


def test_review_the_gates_job_file_goes_when_the_job_ends(tmp_path, monkeypatch):
    monkeypatch.setattr(sw, "playbook_for", lambda d: {"repo": "demo", "gates": [{"name": "ok", "cmd": "true"}]})
    monkeypatch.setattr(sw, "baseline_check", lambda *a, **k: {"ok": True, "base": "main", "failures": [], "also_failing_on_base": []})
    monkeypatch.chdir(tmp_path)
    assert sw._task_cmd(["task", "init", "PD-93", "--kind", "feature"]) == 0
    job = tmp_path / ".shipwright" / "gates-job.json"
    job.write_text('{"pid": 1, "started": "now"}')
    monkeypatch.setenv("SHIPWRIGHT_GATES_JOB", "1")
    sw._task_cmd(["task", "gates"])
    assert not job.exists()                                                                # a reused pid can never read as this job


def test_review_an_agent_also_covers_the_breakdown_hold_right_after_a_hold(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(sw, "surfaces_hold", lambda sid, repeat=False: "PD-8: W2 is ready")
    ev = {"session_id": "B8", "cwd": str(tmp_path), "stop_hook_active": True}
    assert "W2 is ready" in finish_gate.decide(ev)["reason"]
    _agent(tmp_path, "B8", "x8")
    assert finish_gate.decide(ev) is None
