"""0.21.0: what each run achieved, what it cost and where, and what waits on the person, in plain sentences (`shipwright telemetry report`,
`shipwright status`). The six-panel page it replaces was mostly empty on real runs and called two finished bugs "blocked"."""

import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import status  # noqa: E402
import telemetry  # noqa: E402
import transcripts  # noqa: E402


def write(rows):
    f = telemetry.path()
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def ev(ts, event, session="S1", key="PD-9", **f):
    row = {"ts": "2026-11-27T%s:00Z" % ts, "event": event, "session": session}
    if key:
        row["key"] = key
    row.update(f)
    return row


def run_of(key, rows=None):
    return [r for r in telemetry.runs(rows if rows is not None else telemetry._all_rows()) if r["key"] == key][-1]


def test_a_draft_pr_waiting_for_merge_is_a_finish_not_a_block():
    rows = [ev("06:00", "checklist_started", kind="bug", items=15, version="0.20.1"),
            ev("07:00", "step_blocked", item=14, seconds=60, ask="merge",
               reason="needs a person (merge): Draft PR https://github.com/degreed/Degreed/pull/59099 is open on the reviewed commit"),
            ev("07:01", "run_state", furthest=14, current=14, blocked=14, blocked_class="merge", pr="")]
    what, you = telemetry.outcome(run_of("PD-9", rows))
    assert what == "draft PR open: https://github.com/degreed/Degreed/pull/59099"
    assert you == ["review and merge the PR https://github.com/degreed/Degreed/pull/59099"]


def test_a_stuck_bug_says_where_and_gives_the_reason_to_the_person():
    rows = [ev("06:00", "checklist_started", kind="bug", items=15),
            ev("07:00", "step_blocked", item=7, ask="stuck", reason="needs a person (stuck): Cause not proven. Ran a unit probe"),
            ev("07:01", "run_state", furthest=7, current=7, blocked=7, blocked_class="stuck")]
    what, you = telemetry.outcome(run_of("PD-9", rows))
    assert what == "stopped at item 7 (Hypotheses, ranked and falsifiable): it needs you (stuck)" and you == ["Cause not proven. Ran a unit probe"]


def test_an_epic_says_how_many_items_were_built_and_checked_and_its_pr():
    rows = [ev("06:00", "item_started", item="W1"), ev("06:01", "item_started", item="W2"),
            ev("07:00", "item_done", item="W1", passed=0, criteria=3, minutes=50), ev("08:00", "item_done", item="W2", passed=2, criteria=2, minutes=60)]
    what, you = telemetry.outcome(run_of("PD-9", rows), {"pr": "https://github.com/degreed/x/pull/7", "needs": ["sign in on the stack"]})
    assert what == "2 of 2 items built, 1 checked on a running app; draft PR open: https://github.com/degreed/x/pull/7"
    assert you == ["review and merge the PR https://github.com/degreed/x/pull/7", "1 built item(s) were never checked on a running app: their criteria are unverified",
                   "sign in on the stack"]


def test_rows_without_a_ticket_go_to_the_ticket_they_name_or_the_one_being_worked_then():
    """One session worked PD-2 then PD-1: hook rows with no key went to the session's first ticket, so PD-2 showed PD-1's holds and its hours."""
    rows = [ev("08:00", "step_closed", "S", "PD-2", item=1, seconds=60),
            ev("09:00", "stop_blocked", "S", None, reason="Shipwright checklist PD-1 is open at item 2"),
            ev("09:30", "step_closed", "S", "PD-1", item=1, seconds=60),
            ev("09:40", "stop_blocked", "S", None, reason="Shipwright task is not finished (phase: review):\n- no review"),
            ev("09:50", "step_closed", "S", "PD-1", item=2, seconds=60)]
    rs = {r["key"]: r for r in telemetry.runs(rows)}
    assert rs["PD-1"]["stop_blocked"] == 2 and rs["PD-2"]["stop_blocked"] == 0
    assert rs["PD-2"]["minutes"] == 0 and rs["PD-1"]["minutes"] == 20               # each run's span is its own rows, not the session's


def test_one_hold_is_not_friction_but_the_same_hold_again_and_again_is():
    stop = lambda t: ev(t, "stop_blocked", reason="Shipwright task PD-9 is not finished (phase: review):\n- no independent review recorded (x)")  # noqa: E731
    once = telemetry.findings(run_of("PD-9", [ev("06:00", "run_state", current=1), stop("06:01")]))
    assert not any("held" in x for x in once)
    many = telemetry.findings(run_of("PD-9", [ev("06:00", "run_state", current=1)] + [stop("06:0%d" % i) for i in range(1, 4)]))
    assert "  got in the way: held 3 times at review: no independent review recorded" in many


def test_placeholder_and_test_runs_are_left_out_unless_asked():
    rs = telemetry.runs([ev("06:00", "run_state", key="NEW-1", current=1), ev("06:00", "run_state", key="PD-9", current=1, session="S2")])
    assert [r["key"] for r in telemetry.real_runs(rs)] == ["PD-9"]


def _transcripts(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    d = tmp_path / "claude" / "projects" / "-w"
    (d / "SESSION-1" / "subagents").mkdir(parents=True)

    n = iter(range(10000))

    def line(ts, **f):                                                                    # every line has its own uuid, as in Claude Code
        return json.dumps(dict({"timestamp": "2026-11-27T%s.000Z" % ts, "uuid": "u%d" % next(n)}, **f))
    reply = lambda ts, mid, model, u, content=(): line(ts, type="assistant", message={"id": mid, "role": "assistant", "model": model, "usage": u,  # noqa: E731
                                                                                       "content": list(content)})
    main = [line("05:00:00", type="user", message={"role": "user", "content": "before the run"}),
            reply("05:00:10", "m0", "claude-opus-5-5", {"input_tokens": 9_000_000}),                       # outside the run's window
            line("06:00:00", type="user", message={"role": "user", "content": "go"}),
            reply("06:01:00", "m1", "claude-sonnet-5-5", {"input_tokens": 1_000_000, "output_tokens": 100_000},
                  [{"type": "tool_use", "name": "Bash", "input": {}}, {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "shipwright:implementer"}}]),
            reply("06:01:00", "m1", "claude-sonnet-5-5", {"input_tokens": 1_000_000, "output_tokens": 100_000}),   # the same reply on a second line
            line("06:02:00", type="user", message={"role": "user", "content": [
                {"type": "tool_result", "is_error": True, "content": "PreToolUse:Bash hook error: Shipwright guard: a command named by a variable"},
                {"type": "tool_result", "is_error": True, "content": "Exit code 1 not ready"},
                {"type": "tool_result", "is_error": True, "content": "Permission for this action was denied by the Claude Code auto mode classifier"}]}),
            line("06:03:00", type="assistant", isApiErrorMessage=True, message={"role": "assistant", "content": [
                {"type": "text", "text": "API Error: The response stopped arriving. The response above may be incomplete."}]}),
            line("07:00:00", type="user", message={"role": "user", "content": "after a long wait"}),
            reply("07:00:30", "m2", "claude-sonnet-5-5", {"output_tokens": 50_000}, [{"type": "tool_use", "name": "Bash", "input": {}}])]
    (d / "SESSION-1.jsonl").write_text("\n".join(main) + "\n")
    (d / "SESSION-1" / "subagents" / "a1.jsonl").write_text("\n".join([
        reply("06:10:00", "s1", "claude-haiku-5-5", {"input_tokens": 1_000_000}), reply("06:14:00", "s2", "claude-haiku-5-5", {"output_tokens": 0})]) + "\n")
    return telemetry._ts({"ts": "2026-11-27T06:00:00Z"}), telemetry._ts({"ts": "2026-11-27T07:01:00Z"})


def test_the_transcripts_give_time_models_tokens_cost_errors_and_activity(tmp_path, monkeypatch):
    lo, hi = _transcripts(tmp_path, monkeypatch)
    s = transcripts.stats("SESSION-1", lo, hi, price=telemetry.cost_usd)
    assert s["replies"] == {"claude-sonnet-5-5": 2} and s["agents"] == 1                     # one reply on two lines counts once; Opus was before the run
    assert s["tokens"]["claude-sonnet-5-5"]["input_tokens"] == 1_000_000 and s["tokens"]["claude-haiku-5-5"]["input_tokens"] == 1_000_000
    assert s["usd"] == round(2.0 + 1.5 + 0.1, 2) and s["usd_agents"] == 0.1                 # Sonnet 1M in + 150k out; Haiku 1M in, at its own price
    assert s["api_errors"] == {"The response stopped arriving.": 1}
    assert s["tool_errors"] == {"Shipwright guard": 1, "command failed": 1, "auto-mode classifier": 1}
    assert s["calls"] == {"Bash": 2, "agent shipwright:implementer": 1}
    assert s["wall_min"] == 60.5 and s["active_min"] == 7.5                               # 06:00-06:03, the agent 06:10-06:14, 07:00-07:00:30
    text = "\n".join(transcripts.lines(s))
    assert "1.0 h from first to last message, 0.1 h of it working" in text and "about $3.60 (subagents $0.10 of it)" in text
    assert "claude-sonnet-5-5 (2 replies), claude-haiku-5-5 (2 replies in subagents)" in text          # a model only subagents used is named
    assert "1 tool call(s) refused or failed" not in text and "3 tool call(s) refused or failed: " in text


def test_no_transcript_is_said_plainly(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    out = telemetry.findings(run_of("PD-9", [ev("06:00", "run_state", current=1)]))
    assert "  (no transcript of this session on this machine: time, tokens, cost and errors unknown)" in out


def test_a_changed_reader_reads_the_transcripts_again(tmp_path, monkeypatch):
    lo, hi = _transcripts(tmp_path, monkeypatch)
    transcripts.stats("SESSION-1", lo, hi)
    calls = []
    real = transcripts.scan
    monkeypatch.setattr(transcripts, "scan", lambda p: calls.append(p) or real(p))
    transcripts.stats("SESSION-1", lo, hi)
    assert calls == []                                                                     # cached
    monkeypatch.setattr(transcripts, "SCAN_VERSION", "test-new")
    transcripts.stats("SESSION-1", lo, hi)
    assert len(calls) == 2                                                                 # the main transcript and the subagent's


def test_the_report_and_status_lead_with_the_findings(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    write([ev("06:00", "checklist_started", kind="bug", items=15), ev("06:30", "step_closed", item=3, seconds=600),
           ev("07:00", "run_state", furthest=7, current=7, blocked=7, blocked_class="stuck"),
           ev("07:00", "step_blocked", item=7, ask="stuck", reason="needs a person (stuck): no proof"),
           ev("06:00", "run_state", "S9", "NEW-1", current=1)])
    assert telemetry.main(["report"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("PD-9 (bug, 60 min): stopped at item 7") and "waiting on you: no proof" in out and "NEW-1" not in out
    home = Path(telemetry.home())
    (home / "tasks" / "PD-9").mkdir(parents=True)
    (home / "tasks" / "PD-9" / "state.json").write_text(json.dumps({"ticket": "PD-9", "status": "active", "updated": __import__("time").time()}))
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    status.main([])
    assert "findings:\nPD-9 (bug, 60 min): stopped at item 7" in buf.getvalue()


def test_the_runs_cost_comes_from_its_transcripts_when_they_are_there(tmp_path, monkeypatch):
    _transcripts(tmp_path, monkeypatch)
    rows = [ev("06:00", "run_state", "SESSION-1", current=1), ev("07:01", "session_usage", "SESSION-1", input_tokens=1, model="claude-sonnet-5-5")]
    head = telemetry.findings(run_of("PD-9", rows))[0]
    assert "about $3.60)" in head                                                          # the transcripts' cost, not the session total's few cents


def test_review_the_cache_keeps_every_session(tmp_path, monkeypatch):
    """The review of 0.21.0: each stats() call dropped every other session's scans, so `status` read every transcript again on every call."""
    lo, hi = _transcripts(tmp_path, monkeypatch)
    d = tmp_path / "claude" / "projects" / "-w"
    (d / "SESSION-2.jsonl").write_text((d / "SESSION-1.jsonl").read_text())
    transcripts.stats("SESSION-1", lo, hi)
    transcripts.stats("SESSION-2", lo, hi)
    calls = []
    real = transcripts.scan
    monkeypatch.setattr(transcripts, "scan", lambda p: calls.append(p) or real(p))
    transcripts.stats("SESSION-1", lo, hi)
    transcripts.stats("SESSION-2", lo, hi)
    assert calls == []


def test_review_bad_lines_and_a_bad_cache_never_hide_a_transcript(tmp_path, monkeypatch):
    lo, hi = _transcripts(tmp_path, monkeypatch)
    f = tmp_path / "claude" / "projects" / "-w" / "SESSION-1.jsonl"
    f.write_text('[1, 2]\n"text"\n{"timestamp": "2026-11-27T06:30:00.000Z", "message": {"role": "assistant", "model": "m", "usage": "bad", '
                 '"content": [{"type": "text", "text": 5}]}}\n' + f.read_text())
    cache = Path(telemetry.home()) / "telemetry" / "transcripts-cache.json"
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text("[]")
    s = transcripts.stats("SESSION-1", lo, hi, price=telemetry.cost_usd)
    assert s["replies"] == {"claude-sonnet-5-5": 2} and isinstance(json.loads(cache.read_text()), dict)


def test_review_subagents_count_their_errors_and_calls_inside_the_window_and_alone(tmp_path, monkeypatch):
    lo, hi = _transcripts(tmp_path, monkeypatch)
    sub = tmp_path / "claude" / "projects" / "-w" / "SESSION-1" / "subagents"
    (sub / "a2.jsonl").write_text("\n".join(json.dumps(x) for x in [
        {"timestamp": "2026-11-27T06:20:00.000Z", "uuid": "z1", "message": {"role": "assistant", "id": "q1", "model": "claude-haiku-5-5", "usage": {"output_tokens": 1},
                                                                          "content": [{"type": "tool_use", "name": "Grep", "id": "g1", "input": {}}]}},
        {"timestamp": "2026-11-27T06:20:05.000Z", "uuid": "z2", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "g1", "is_error": True, "content": "PreToolUse:Grep hook error: Shipwright scope: outside"}]}},
        {"timestamp": "2026-11-27T09:00:00.000Z", "uuid": "z3", "message": {"role": "assistant", "id": "q2", "model": "claude-haiku-5-5",
                                                                          "usage": {"output_tokens": 999}, "content": []}}]) + "\n")
    s = transcripts.stats("SESSION-1", lo, hi, price=telemetry.cost_usd)
    assert s["calls"]["Grep"] == 1 and s["tool_errors"]["Shipwright scope"] == 1
    assert s["tokens"]["claude-haiku-5-5"]["output_tokens"] == 1                         # the reply at 09:00 is after the run: not counted
    (tmp_path / "claude" / "projects" / "-w" / "SESSION-1.jsonl").unlink()
    alone = transcripts.stats("SESSION-1", lo, hi, price=telemetry.cost_usd)              # only the subagents' transcripts on this machine
    assert alone["agents"] == 2 and not alone["main"] and "only the subagents' transcripts" in transcripts.lines(alone)[0]


def test_review_a_long_command_is_working_time(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    d = tmp_path / "claude" / "projects" / "-w"
    d.mkdir(parents=True)
    (d / "SESSION-3.jsonl").write_text("\n".join(json.dumps(x) for x in [
        {"timestamp": "2026-11-27T06:00:00.000Z", "message": {"role": "assistant", "id": "r1", "model": "claude-sonnet-5-5", "usage": {"output_tokens": 1},
                                                            "content": [{"type": "tool_use", "name": "Bash", "id": "b1", "input": {}}]}},
        {"timestamp": "2026-11-27T06:20:00.000Z", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "b1", "content": "ok"}]}}]) + "\n")
    assert transcripts.stats("SESSION-3")["active_min"] == 20.0                           # a 20-minute test run, not 20 idle minutes


def test_review_a_row_in_the_same_second_as_the_next_ticket_stays_with_its_own():
    rows = [ev("08:00", "step_closed", "S", "PD-2", item=1, seconds=60),
            ev("09:00", "stop_blocked", "S", None, reason="Shipwright task is not finished (phase: review):\n- no review"),
            ev("09:00", "checklist_started", "S", "PD-1", kind="bug")]
    rs = {r["key"]: r for r in telemetry.runs(rows)}
    assert rs["PD-2"]["stop_blocked"] == 1 and rs["PD-1"]["stop_blocked"] == 0               # written before PD-1 started, in the same second


def test_review_a_session_total_is_never_one_tickets_cost_when_the_session_worked_two(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    usage = dict(input_tokens=1_000_000, model="claude-sonnet-5-5")
    one = telemetry.runs([ev("08:00", "run_state", "S", "PD-2", current=1), ev("08:10", "session_usage", "S", None, **usage)])
    two = telemetry.runs([ev("08:00", "run_state", "S", "PD-2", current=1), ev("08:10", "session_usage", "S", None, **usage),
                          ev("09:00", "run_state", "S", "PD-1", current=1), ev("09:10", "session_usage", "S", None, **usage)])
    assert one[0]["dollars"] == 2.0 and all(r["dollars"] is None for r in two)


def test_review_a_subagents_folder_with_no_transcripts_is_no_transcript(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    d = tmp_path / "claude" / "projects" / "-w" / "SESSION-9" / "subagents"
    d.mkdir(parents=True)
    (d / "agent-a1.meta.json").write_text("{}")
    assert transcripts.find("SESSION-9") == (None, None) and transcripts.stats("SESSION-9") == {}
