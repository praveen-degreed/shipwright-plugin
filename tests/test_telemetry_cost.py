"""0.20.9 telemetry: every event stamped (version, model, kind, size), tokens and dollars per piece of work and phase, background agents booked to
the work that started them, phase marks from surface and step commands, and where a run's time went (model, tools, agents, the person, stalled).
PD-135675 (2026-11-27): the report had no cost per item for an epic, no time split, and phases only after `task` commands."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402
import finish_gate  # noqa: E402
import health  # noqa: E402
import post_task  # noqa: E402
import taskstate  # noqa: E402
import telemetry  # noqa: E402

NOW = 1_800_000_000.0


def rows():
    return [json.loads(l) for l in telemetry.path().read_text().splitlines() if l.strip()]


def _transcript(tmp_path, usages, model="claude-opus-5-5", name="t.jsonl"):
    f = tmp_path / name
    f.write_text("\n".join(json.dumps({"message": {"model": model, "usage": u}}) for u in usages) + "\n")
    return str(f)


def test_every_event_carries_the_version_and_the_sessions_model_kind_and_size():
    version = json.loads((ROOT / "plugins" / "shipwright" / ".claude-plugin" / "plugin.json").read_text())["version"]
    telemetry.emit("probe", session="S1")
    assert rows()[-1]["v"] == version and "ticket_kind" not in rows()[-1]
    telemetry.context("S1", ticket_kind="feature", ticket_size=4, model="claude-opus-5-5", other="ignored")
    telemetry.emit("evidence_rejected", session="S1", kind="pr")
    assert rows()[-1]["kind"] == "pr" and rows()[-1]["ticket_kind"] == "feature"   # the event's own kind is not the ticket's
    telemetry.emit("probe", session="S1")
    telemetry.emit("subagent_end", session="S1", model="claude-haiku-5-5")
    telemetry.emit("probe", session="S2")
    a, b, c = rows()[-3:]
    assert (a["ticket_kind"], a["ticket_size"], a["model"]) == ("feature", 4, "claude-opus-5-5") and "other" not in a
    assert b["model"] == "claude-haiku-5-5"                                      # the event's own value wins over the session's
    assert "ticket_kind" not in c                                                # another session is not stamped


def test_dollars_come_from_the_models_list_price():
    assert telemetry.price("claude-opus-5-5") == (4.0, 20.0, 5.0, 0.20)
    assert telemetry.price("claude-opus-4-8") == (5.0, 25.0, 6.25, 0.50)         # the longest matching prefix
    assert telemetry.price("claude-sonnet-5-5[1m]") == (2.0, 10.0, 2.5, 0.10)
    assert telemetry.price("claude-sonnet-5") == (2.0, 10.0, 2.5, 0.20)
    u = {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cache_creation_input_tokens": 1_000_000, "cache_read_input_tokens": 1_000_000}
    assert telemetry.cost_usd(u, "claude-opus-5-5") == 4.0 + 20.0 + 5.0 + 0.2
    assert telemetry.cost_usd(u, "some-other-model") is None                     # unknown model and no stated price: no guess


def test_a_stated_price_or_a_prices_file_overrides_the_table(tmp_path, monkeypatch):
    u = {"input_tokens": 1_000_000}
    monkeypatch.setenv("SHIPWRIGHT_PRICE_INPUT_PER_MTOK", "3")
    assert telemetry.cost_usd(u, "some-other-model") == 3.0
    f = tmp_path / "prices.json"
    f.write_text(json.dumps({"claude-opus-5-5": [2, 10, 2.5, 0.1]}))
    monkeypatch.setenv("SHIPWRIGHT_PRICES_FILE", str(f))
    assert telemetry.cost_usd(u, "claude-opus-5-5") == 2.0


def _task(tmp_path, monkeypatch, item="W2"):
    t = taskstate.new_task("PD-9", "feature", [], {})
    t.update({"item": item, "breakdown": "PD-9"})
    bd = tmp_path / "surfaces.json"
    bd.write_text(json.dumps({"ticket_kind": "epic", "work_items": [{"id": "W1"}, {"id": "W2"}, {"id": "W3"}]}))
    t["surfaces"] = str(bd)
    taskstate.save(tmp_path, t)
    return t


def _bash(cmd, tmp_path, transcript, sid="S1"):
    return {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(tmp_path), "transcript_path": transcript, "session_id": sid}


def test_tokens_and_dollars_are_booked_per_item_and_phase(tmp_path, monkeypatch):
    _task(tmp_path, monkeypatch)
    phases = iter(["plan", "plan", "implement", "verify"])
    monkeypatch.setattr(taskstate, "phase", lambda t: (next(phases), "next"))
    t1 = _transcript(tmp_path, [{"input_tokens": 1000}])
    post_task.phase_mark(_bash("shipwright task init PD-9 --item W2", tmp_path, t1))                 # start -> plan
    post_task.phase_mark(_bash("shipwright task criteria --text x", tmp_path, t1))                   # still plan: no mark
    t2 = _transcript(tmp_path, [{"input_tokens": 1000}, {"input_tokens": 4000, "output_tokens": 100}])
    post_task.phase_mark(_bash("shipwright task approve", tmp_path, t2))                             # plan -> implement
    post_task.phase_mark(_bash("ls", tmp_path, t2))                                                  # not a Shipwright command
    t3 = _transcript(tmp_path, [{"input_tokens": 1000}, {"input_tokens": 4000, "output_tokens": 100}, {"input_tokens": 0, "output_tokens": 1000}])
    post_task.phase_mark(_bash("shipwright task gates", tmp_path, t3))                               # implement -> verify
    marks = [r for r in rows() if r["event"] == "cost_mark"]
    assert [(m["work"], m["phase"]) for m in marks] == [("PD-9 W2", "start"), ("PD-9 W2", "plan"), ("PD-9 W2", "implement")]
    assert [r["phase"] for r in rows() if r["event"] == "phase_entered"] == ["plan", "implement", "verify"]
    # the item's task says "feature"; the ticket is the breakdown's epic (0.21.3: an epic's run read "kind ?")
    assert rows()[-1]["ticket_kind"] == "epic" and rows()[-1]["ticket_size"] == 3 and rows()[-1]["model"] == "claude-opus-5-5"
    w = telemetry.work_costs(rows())["PD-9 W2"]
    assert w["phases"] == {"start": 1000, "plan": 4500, "implement": 5000}
    assert w["usd"] == round((5000 * 4 + 1100 * 20) / 1e6, 2)


def test_an_item_ending_leaves_a_cost_mark_even_without_a_phase_change(tmp_path, monkeypatch):
    _task(tmp_path, monkeypatch)
    monkeypatch.setattr(taskstate, "phase", lambda t: ("done", ""))
    t1 = _transcript(tmp_path, [{"input_tokens": 10}])
    post_task.phase_mark(_bash("shipwright task done", tmp_path, t1))
    post_task.phase_mark(_bash("shipwright surface done PD-9 W2", tmp_path, t1))
    assert [m["phase"] for m in rows() if m["event"] == "cost_mark"] == ["start", "done"]


def test_a_background_agents_tokens_go_to_the_work_that_started_it_at_its_own_price(tmp_path, monkeypatch):
    _task(tmp_path, monkeypatch)
    post_task.record({"session_id": "S1", "cwd": str(tmp_path), "tool_name": "Agent",
                      "tool_input": {"subagent_type": "shipwright:independent-reviewer", "run_in_background": True},
                      "tool_response": {"isAsync": True, "agentId": "ag-1"}})
    assert health.load("S1")["waits"][0]["work"] == "PD-9 W2"
    at = _transcript(tmp_path, [{"input_tokens": 1_000_000}], model="claude-haiku-5-5", name="agent.jsonl")
    health.subagent_stop({"session_id": "S1", "agent_id": "ag-1", "agent_transcript_path": at})
    end = [r for r in rows() if r["event"] == "subagent_end"][-1]
    assert end["work"] == "PD-9 W2" and end["model"] == "claude-haiku-5-5"
    w = telemetry.work_costs(rows(), "claude-opus-5-5")["PD-9 W2"]
    assert w["agents"] == 1 and w["agent_units"] == 1_000_000 and w["usd"] == 0.1        # Haiku's price, not the session's Opus


def test_surface_and_step_commands_mark_phases_too(tmp_path, monkeypatch):
    t = _transcript(tmp_path, [{"input_tokens": 10}])
    plain = tmp_path / "plain"
    plain.mkdir()
    monkeypatch.setattr(cl, "session_checklist", lambda sid: ("", None))
    post_task.phase_mark(_bash("shipwright surface review PD-9 --file x", plain, t))
    post_task.phase_mark(_bash("shipwright surface next PD-9", plain, t))
    post_task.phase_mark(_bash("shipwright surface verify PD-9 --file r --result verified", plain, t))
    assert [(r["item"], r["phase"]) for r in rows() if r["event"] == "phase_entered"] == [
        ("PD-9", "breakdown"), ("PD-9", "items"), ("PD-9", "whole-ticket check")]
    s = {"items": [{"id": 10, "status": "open"}]}
    monkeypatch.setattr(cl, "session_checklist", lambda sid: ("PD-5", s))
    post_task.phase_mark(_bash("shipwright step done 9 PD-5", plain, t, sid="S2"))
    assert [(r["item"], r["phase"]) for r in rows() if r["event"] == "phase_entered"][-1] == ("PD-5", "build")


def test_the_heartbeat_splits_a_runs_time():
    S = {"session_id": "T1"}
    health.beat(dict(S, tool_input={"command": "shipwright task gates"}), "prompt", now=NOW, phase="prompt")
    health.beat(S, "Bash", now=NOW + 60, phase="pre")                          # 60s model
    health.beat(S, "Bash", now=NOW + 360, phase="post")                        # 300s a tool (the gates)
    health.beat(S, "Write", now=NOW + 420, phase="pre")                        # 60s model
    health.beat(S, "Write", now=NOW + 420 + 30 * 60, phase="post")             # a Write open 30 min: a permission prompt, the person
    sp = health.turn_ended(S, now=NOW + 2220 + 28 * 60)                        # 28 quiet minutes with nothing alive: 20 working, 8 stalled
    assert sp == {"model_working": 60 + 60 + 20 * 60, "tools": 300, "agents": 0, "waiting_on_you": 30 * 60, "stalled": 8 * 60}
    R = {"session_id": "T3"}
    health.beat(dict(R, tool_input={"command": "shipwright"}), "Agent", now=NOW, phase="post")
    health.wait("T3", "agent", "shipwright:independent-reviewer", ref="a9", now=NOW)
    sp = health.turn_ended(R, now=NOW + 28 * 60)                               # quiet, but the reviewer was alive: its time, not a stall
    assert (sp["model_working"], sp["agents"], sp["stalled"]) == (20 * 60, 8 * 60, 0)
    d = health.load("T3")
    assert d["bucket"] == "agents"                                             # the turn ended with the reviewer running
    assert health.split(d, NOW + 38 * 60)["agents"] == 8 * 60 + 600


def test_the_last_background_agent_ending_after_the_turn_hands_the_wait_to_the_person():
    S = {"session_id": "T2"}
    health.beat(dict(S, tool_input={"command": "shipwright"}), "prompt", now=NOW, phase="prompt")
    health.wait("T2", "agent", "shipwright:interrogator", ref="b1", now=NOW)
    health.turn_ended(S, now=NOW + 10)
    health.done("T2", "agent", ref="b1")
    assert health.load("T2")["bucket"] == "waiting_on_you"


def test_the_stop_hook_writes_the_time_split_for_shipwright_runs_only(tmp_path, monkeypatch):
    monkeypatch.setattr(finish_gate, "decide", lambda ev: None)
    for sid, cmd in (("U1", "shipwright task gates"), ("U2", "ls")):
        health.beat({"session_id": sid, "tool_input": {"command": cmd}}, "Bash", phase="post")
        monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps({"session_id": sid, "cwd": str(tmp_path)})))
        finish_gate.main()
    splits = [r for r in rows() if r["event"] == "time_split"]
    assert [r["session"] for r in splits] == ["U1"] and set(telemetry.SPLIT) <= set(splits[0])


def test_the_report_shows_cost_per_work_the_time_split_and_the_version(capsys):
    def ev(ts, event, **f):
        return dict({"ts": "2026-11-27T%s:00Z" % ts, "event": event, "session": "S7", "key": "PD-9", "v": "0.20.9", "ticket_kind": "feature", "ticket_size": 3}, **f)
    rs = [ev("06:00", "cost_mark", work="PD-9 W1", phase="start", input_tokens=1_000_000, model="claude-opus-5-5"),
          ev("07:00", "cost_mark", work="PD-9 W1", phase="implement", input_tokens=3_000_000, model="claude-opus-5-5"),
          ev("07:30", "cost_mark", work="PD-9 W2", phase="implement", input_tokens=3_500_000, model="claude-opus-5-5"),
          ev("07:40", "time_split", model_working=3000, tools=1200, agents=600, waiting_on_you=1200, stalled=0)]
    run = telemetry.runs(rs)[0]
    assert run["v"] == "0.20.9" and run["kind"] == "feature" and run["work"]["PD-9 W1"]["usd"] == 12.0 and run["work"]["PD-9 W2"]["usd"] == 2.0
    text = "\n".join(telemetry.weakest([run]) + telemetry._fmt_run(run))
    assert "costliest work: PD-9 W1 $12.00, PD-9 W2 $2.00" in text
    assert "time went to (100 min): model working 50 min (50%), tools and gates 20 min (20%), background agents 10 min (10%), waiting on you 20 min (20%)" in text
    assert "plugin 0.20.9; feature, 3 work item(s)" in text and "PD-9 W1" in text and "implement 2000000" in text


def test_review_background_work_that_ends_after_the_turn_gives_the_rest_to_the_person():
    """The review of 0.20.9: a gates job ending after the turn closed, or an agent past its limit, kept the whole wait in "agents"."""
    t0 = NOW
    d = {"bucket": "agents", "bucket_since": t0, "waits": [{"kind": "gates", "pid": 0, "since": t0}], "work_ended_at": t0 + 180}
    health._tick(d, t0 + 3600, "model_working")
    assert (d["split"]["agents"], d["split"]["waiting_on_you"]) == (180, 3420)
    d = {"bucket": "agents", "bucket_since": t0, "waits": [{"kind": "agent", "since": t0 - 100 * 60}]}
    health._tick(d, t0 + 3600, "model_working")                                  # alive until since + AGENT_MAX_MIN, then the person's
    assert (d["split"]["agents"], d["split"]["waiting_on_you"]) == ((health.AGENT_MAX_MIN - 100) * 60, 3600 - (health.AGENT_MAX_MIN - 100) * 60)


def test_review_the_gates_job_says_when_it_ends(tmp_path, monkeypatch):
    import sw
    monkeypatch.setattr(sw, "playbook_for", lambda d: {"repo": "demo", "gates": [{"name": "ok", "cmd": "true"}]})
    monkeypatch.setattr(sw, "baseline_check", lambda *a, **k: {"ok": True, "base": "main", "failures": [], "also_failing_on_base": []})
    monkeypatch.chdir(tmp_path)
    assert sw._task_cmd(["task", "init", "PD-91", "--kind", "feature"]) == 0
    health.wait("G1", "gates", "the gates job", pid=4242)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "G1")
    monkeypatch.setenv("SHIPWRIGHT_GATES_JOB", "1")
    sw._task_cmd(["task", "gates"])
    assert health.load("G1")["waits"] == [] and health.load("G1")["work_ended_at"]


def test_review_every_tool_beats_before_it_runs_and_a_denied_one_is_not_left_open(monkeypatch):
    import guard
    for name, inp in (("mcp__Claude_Browser__navigate", {"url": "http://localhost"}), ("Grep", {"pattern": "x", "path": ".shipwright/tasks"})):
        monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps({"session_id": "P1", "tool_name": name, "tool_input": inp})))
        assert guard.main() == 0
        assert health.load("P1")["open_tool"]["tool"] == name and health.load("P1")["bucket"] == "tools"
    assert guard.decide({"tool_name": "Grep", "tool_input": {"path": "/x/.env"}}) is None        # tools it did not check before stay unchecked
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps({"session_id": "P1", "tool_name": "Read", "tool_input": {"file_path": "/x/.env"}})))
    guard.main()
    assert "open_tool" not in health.load("P1")                                  # denied: it never runs, so nothing waits on it


def test_review_a_prices_file_adds_to_the_list_prices_and_a_bad_one_is_ignored(tmp_path, monkeypatch):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"Claude-Opus-5-5": [2, 10, 2.5, 0.1]}))
    monkeypatch.setenv("SHIPWRIGHT_PRICES_FILE", str(f))
    assert telemetry.price("claude-opus-5-5")[0] == 2 and telemetry.price("claude-sonnet-5-5")[0] == 2.0      # merged, case-blind
    f.write_text("[]")
    assert telemetry.price("claude-opus-5-5")[0] == 4.0
    assert telemetry.price("claude-opus-4-1-20250805")[0] == 15.0 and telemetry.price("claude-opus-4-20250514")[0] == 15.0
    assert telemetry.price("claude-opus-4-5-20251101")[0] == 5.0


def test_review_a_subagents_shipwright_command_leaves_no_mark_and_its_model_is_not_the_runs(tmp_path, monkeypatch):
    _task(tmp_path, monkeypatch)
    ev = dict(_bash("shipwright task gates", tmp_path, _transcript(tmp_path, [{"input_tokens": 5}])), agent_id="ag-3")
    post_task.phase_mark(ev)
    assert not telemetry.path().exists() or not [r for r in rows() if r["event"] in ("cost_mark", "phase_entered")]
    rs = [{"ts": "2026-11-27T06:00:00Z", "event": "cost_mark", "session": "S", "key": "PD-9", "model": "claude-opus-5-5", "work": "PD-9"},
          {"ts": "2026-11-27T06:10:00Z", "event": "subagent_end", "session": "S", "key": "PD-9", "model": "claude-haiku-5-5"}]
    assert telemetry.runs(rs)[0]["model"] == "claude-opus-5-5"
