"""Telemetry for where a run failed and why, what each item cost and took, how it reasoned, and how it ended (plan of 2026-11-20)."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402
import post_task  # noqa: E402
import telemetry  # noqa: E402


def rows():
    return [json.loads(l) for l in telemetry.path().read_text().splitlines() if l.strip()]


def test_reasons_are_kept_whole_and_still_redacted():
    why = "the fix changes none of the places phase 1 chose (fix_place: trunk/Degreed.AgentService/Agents/MaestroCoachAuthorAgent.Prompt.cs) " * 3
    telemetry.emit("evidence_rejected", key="PD-1", item=11, why=why + " token ghp_" + "a" * 36)
    r = rows()[-1]
    assert len(r["why"]) > 300 and "MaestroCoachAuthorAgent.Prompt.cs" in r["why"] and "ghp_" not in r["why"]
    assert len(r["why"]) <= telemetry.MAX_STR == 500


def test_telemetry_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_TELEMETRY", "off")
    telemetry.emit("probe", key="PD-1")
    assert not telemetry.path().exists()


def test_an_item_records_when_it_closed_and_how_long_it_took(monkeypatch):
    s = {"started_ts": 1000.0, "items": [{"id": 1, "closed_at": 1100}, {"id": 2}]}
    monkeypatch.setattr(cl.time, "time", lambda: 1250.0)
    assert cl._close_clock(s, s["items"][1]) == 150 and s["items"][1]["closed_at"] == 1250
    s2 = {"started_ts": 1000.0, "items": [{"id": 1}]}
    assert cl._close_clock(s2, s2["items"][0]) == 250                          # the first item counts from the start


def _transcript(tmp_path, usages):
    f = tmp_path / "t.jsonl"
    f.write_text("\n".join(json.dumps({"message": {"model": "claude-sonnet-5-5", "usage": u}}) for u in usages) + "\n")
    return str(f)


def test_a_step_command_leaves_a_usage_mark_and_items_get_the_difference(tmp_path, monkeypatch):
    s = {"items": [{"id": 3, "status": "open"}]}
    monkeypatch.setattr(cl, "session_checklist", lambda sid: ("PD-1", s))
    t = _transcript(tmp_path, [{"input_tokens": 100, "output_tokens": 10}])
    post_task.record({"tool_name": "Bash", "tool_input": {"command": "shipwright step done 3 PD-1 --run x"}, "transcript_path": t, "session_id": "S"})
    t = _transcript(tmp_path, [{"input_tokens": 100, "output_tokens": 10}, {"input_tokens": 50, "output_tokens": 20, "cache_read_input_tokens": 1000}])
    post_task.record({"tool_name": "Bash", "tool_input": {"command": "shipwright step block 4 --ask stuck --reason x"}, "transcript_path": t,
                      "session_id": "S"})
    post_task.record({"tool_name": "Bash", "tool_input": {"command": "ls"}, "transcript_path": t, "session_id": "S"})     # not a step: no mark
    marks = [r for r in rows() if r["event"] == "usage_mark"]
    assert [m["item"] for m in marks] == [3, 4] and marks[1]["input_tokens"] == 150
    run = telemetry.runs(rows())[0]
    assert run["items"][3]["units"] == 150 and run["items"][4]["units"] == 50 + 100 + 100      # 50 in, 20 out x5, 1000 cache read x0.1


def test_a_subagent_end_records_its_tokens_and_time(monkeypatch):
    monkeypatch.setattr(cl, "session_checklist", lambda sid: ("PD-1", {"items": [{"id": 8, "status": "open"}]}))
    post_task.record({"tool_name": "Agent", "tool_input": {"subagent_type": "shipwright:claim-verify"}, "session_id": "S",
                      "tool_response": {"totalDurationMs": 93000, "totalTokens": 41000, "totalToolUseCount": 12,
                                        "usage": {"input_tokens": 300, "output_tokens": 900}}})
    r = [x for x in rows() if x["event"] == "subagent_end"][0]
    assert r["type"] == "shipwright:claim-verify" and r["item"] == 8 and r["seconds"] == 93 and r["total_tokens"] == 41000 and r["output_tokens"] == 900
    post_task.record({"tool_name": "Task", "tool_input": {}, "session_id": "S", "tool_response": {"content": "x", "odd": 1}})
    assert [x for x in rows() if x["event"] == "subagent_end"][-1]["response_fields"] == "content,odd"   # unknown shape: the field names, to fix the parser


def test_cost_is_weighed_by_price_ratios_and_dollars_need_a_stated_price(monkeypatch):
    u = {"input_tokens": 1000, "output_tokens": 1000, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 1000}
    assert telemetry.cost_units(u) == 1000 + 5000 + 1250 + 100
    assert telemetry.dollars(1e6) is None
    monkeypatch.setenv("SHIPWRIGHT_PRICE_INPUT_PER_MTOK", "3")
    assert telemetry.dollars(1e6) == 3.0


def test_phase_1_records_how_the_run_reasoned_without_answer_text():
    ans = {"valid": {"answer": "valid: the editor caps at 4"}, "model": {"answer": "yes: the generator is a model"},
           "else": {"source": [{"path": "Prompt.cs", "line": 36, "repo": "/r/Degreed"}]},
           "fix_place": {"cites": [{"path": "Prompt.cs", "line": 36, "repo": "/r/Degreed"}, {"path": "gen.py", "line": 9, "repo": "/r/cb"}]},
           "questions": [{"question": "keep saved coaches with 5?", "changes_fix": True}]}
    f = cl.reasoning_fields(ans, {"AC1": "eval"})
    assert f["valid"] == "valid" and f["model_symptom"] and f["proof_kinds"] == "eval"
    assert f["source_files"] == "Degreed:Prompt.cs" and f["fix_files"] == "Degreed:Prompt.cs,cb:gen.py"
    assert f["questions"] == 1 and f["questions_change_fix"] == 1
    assert "caps at 4" not in json.dumps(f)


def test_run_state_says_how_far_it_got_and_why_it_stopped():
    s = {"items": [{"id": 1, "status": "done", "evidence": []}, {"id": 9, "status": "blocked", "ask": "clarify", "evidence": []},
                   {"id": 10, "status": "open", "evidence": []}]}
    st = cl.run_state(s)
    assert st["furthest"] == 9 and st["blocked"] == 9 and st["blocked_class"] == "clarify" and st["pr"] == ""


def test_the_report_puts_refusals_time_and_reasoning_per_run(capsys):
    for ev in ({"event": "step_closed", "item": 3, "seconds": 120}, {"event": "evidence_rejected", "item": 11, "why": "the fix changes none of the places"},
               {"event": "step_blocked", "item": 9, "seconds": 60, "ask": "clarify", "reason": "needs a person (clarify): saved coaches?"},
               {"event": "phase1", "valid": "valid", "fix_files": "cb:gen.py", "doubts": 1},
               {"event": "run_state", "furthest": 9, "current": 9, "blocked": 9, "blocked_class": "clarify", "pr": ""}):
        telemetry.emit(ev.pop("event"), key="PD-1", **ev)
    assert telemetry.main(["report", "PD-1"]) == 0
    out = capsys.readouterr().out
    assert "blocked at item 9 (clarify)" in out and "refused: the fix changes none of the places" in out and "fix cb:gen.py" in out
    assert "saved coaches" in out


def test_the_report_names_the_weakest_steps(monkeypatch, capsys):
    """0.20.8: the report showed 0.0 minutes and 0-second agents everywhere and never said where a run was weakest."""
    def ev(ts, event, **f):
        return dict({"ts": "2026-11-26T%s:00Z" % ts, "event": event, "session": "S1", "key": "PD-9"}, **f)
    rs = [ev("06:00", "phase_entered", item="PD-9 W1", phase="implement"),
          ev("06:40", "gate_result", gate="jest-related-lxp", seconds=720, **{"pass": True}),
          ev("06:50", "gate_result", gate="build", seconds=30, **{"pass": False}),
          ev("07:00", "phase_entered", item="PD-9 W1", phase="review"),
          ev("07:05", "stop_blocked", reason="Shipwright task PD-9 is not finished (phase: review):\n- no independent review recorded (x)"),
          ev("07:06", "stop_blocked", reason="Shipwright task PD-9 is not finished (phase: review):\n- no independent review recorded (x)"),
          ev("07:10", "subagent_end", type="shipwright:independent-reviewer", seconds=900, total_tokens=5000),
          ev("07:20", "guard_denied", reason="a command named by a variable cannot be checked"),
          ev("07:30", "item_done", item="W1", minutes=90, passed=0, criteria=4),
          ev("07:30", "phase_entered", item="PD-9 W1", phase="done")]
    w = telemetry.weakest(telemetry.runs(rs))
    text = "\n".join(w)
    assert "slowest phases: implement 60 min, review 30 min" in text
    assert "slowest gates: jest-related-lxp 12.0 min" in text and "failing gates: build 1 of 1" in text
    assert "Stop-hook holds (2): review: no independent review recorded (2)" in text
    assert "background agents: shipwright:independent-reviewer 15 min" in text
    assert "criteria checked on the stack: 0 of 4 (0%)" in text
    run = telemetry.runs(rs + [ev("07:31", "item_started", item="W1"), ev("07:32", "ticket_verified")])[0]
    assert "whole ticket not verified" in "\n".join(telemetry._fmt_run(run))          # nothing passed on the stack: never "verified"
