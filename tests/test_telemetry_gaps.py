"""0.21.3: what the plugin did not record, recorded where it happens. An epic's run had no kind; a run under another Claude config folder lost
its transcript; a run without a transcript had no time per step; a feature run was one step; a run that stopped for the person read as
abandoned."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins" / "shipwright" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import dashboard  # noqa: E402
import health  # noqa: E402
import post_task  # noqa: E402
import taskstate  # noqa: E402
import telemetry  # noqa: E402
import transcripts  # noqa: E402

SID = "bbbbbbbb-1111-2222-3333-444444444444"
DAY = "2026-11-27T"


def rows():
    return [json.loads(l) for l in telemetry.path().read_text().splitlines() if l.strip()]


def t(hm):
    return telemetry._ts({"ts": "%s%s:00Z" % (DAY, hm)})


def ev(hm, event, key="PD-9", session=SID, **f):
    row = {"ts": "%s%s:00Z" % (DAY, hm), "event": event, "session": session}
    if key:
        row["key"] = key
    row.update(f)
    return row


def write_events(rs):
    f = telemetry.path("2026-11")
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a") as fh:
        for r in rs:
            fh.write(json.dumps(r) + "\n")


# ---------------------------------------------------------------- where the transcript is


def test_the_session_remembers_its_transcript_without_stamping_it_on_events():
    telemetry.context(SID, transcript="/x/%s.jsonl" % SID, ticket_kind="bug")
    telemetry.emit("probe", session=SID)
    r = rows()[-1]
    assert r["ticket_kind"] == "bug" and "transcript" not in r
    assert telemetry.remembered(SID, "transcript") == "/x/%s.jsonl" % SID and telemetry.remembered(SID, "ticket_kind") == ""


def test_a_transcript_under_another_claude_folder_is_found_where_the_hooks_saw_it(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "default"))
    other = tmp_path / "bench-profile" / "projects" / "-repo"
    (other / SID / "subagents").mkdir(parents=True)
    main = other / ("%s.jsonl" % SID)
    main.write_text(json.dumps({"timestamp": DAY + "06:00:00.000Z", "type": "user"}) + "\n")
    (other / SID / "subagents" / "agent-a.jsonl").write_text("{}\n")
    assert transcripts.find(SID) == (None, None)
    telemetry.context(SID, transcript=str(main))
    assert transcripts.find(SID) == (main, other / SID / "subagents")


def test_a_remembered_path_that_is_not_this_sessions_transcript_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "default"))
    stranger = tmp_path / "notes.jsonl"
    stranger.write_text("{}\n")
    telemetry.context(SID, transcript=str(stranger))
    assert transcripts.find(SID) == (None, None)


def test_a_shipwright_command_remembers_the_transcript_path(tmp_path, monkeypatch):
    tr = tmp_path / ("%s.jsonl" % SID)
    tr.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "start"}}) + "\n")   # no model reply yet: no cost mark to carry it
    t_ = taskstate.new_task("PD-9", "feature", [], {})
    taskstate.save(tmp_path, t_)
    post_task.phase_mark({"tool_name": "Bash", "tool_input": {"command": "shipwright task approve"}, "cwd": str(tmp_path),
                          "transcript_path": str(tr), "session_id": SID})
    assert telemetry.remembered(SID, "transcript") == str(tr)


# ---------------------------------------------------------------- the ticket's kind


def test_a_checked_breakdown_stamps_the_tickets_kind_and_size_for_the_session(tmp_path):
    repo = tmp_path / "my-scratch"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo)
    (repo / "app.py").write_text("x = 1\n")
    f = repo / "s.json"
    f.write_text(json.dumps({"ticket": "PD-9", "ticket_kind": "epic", "summary": "s", "children": [{"key": "proposed", "title": "t"}], "pr_strategy": {"my-scratch": "whole"},
                             "surfaces": [{"layer": "api", "repo": "my-scratch", "path": "app.py", "change": "modify", "why": "w", "cite": {"path": "app.py", "line": 1}}],
                             "work_items": [{"id": "W1", "repo": "my-scratch", "layer": "api", "title": "t", "criteria": ["c"], "depends_on": [], "surfaces": [0]},
                                            {"id": "W2", "repo": "my-scratch", "layer": "api", "title": "u", "criteria": ["d"], "depends_on": ["W1"], "surfaces": [0]}]}))
    home = tmp_path / "home"
    env = dict(os.environ, SHIPWRIGHT_HOME=str(home), CLAUDE_CODE_SESSION_ID=SID)
    r = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "surface", "check", str(f)], cwd=repo, capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    ctx = json.loads((home / "telemetry" / "ctx" / ("%s.json" % SID)).read_text())
    assert ctx["ticket_kind"] == "epic" and ctx["ticket_size"] == 2


# ---------------------------------------------------------------- time per step without a transcript


def test_a_cost_mark_carries_the_heartbeats_time_split(tmp_path):
    health._save(SID, {"session": SID, "split": {"model_working": 600, "waiting_on_you": 1200}, "bucket": "", "bucket_since": 0})
    tr = tmp_path / "t.jsonl"
    tr.write_text(json.dumps({"message": {"model": "claude-opus-5-5", "usage": {"input_tokens": 10}}}) + "\n")
    post_task.cost_mark({"transcript_path": str(tr)}, "PD-9", "plan", SID)
    m = rows()[-1]
    assert m["event"] == "cost_mark" and m["split_model_working"] == 600 and m["split_waiting_on_you"] == 1200 and m["split_stalled"] == 0


def test_without_a_transcript_each_steps_time_comes_from_the_marks(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    write_events([ev("06:00", "item_started", item="W1", split_model_working=0, split_tools=0, split_agents=0, split_waiting_on_you=0, split_stalled=0),
                  ev("06:00", "cost_mark", key=None, work="PD-9 W1", phase="start", split_model_working=0, split_tools=0, split_agents=0, split_waiting_on_you=0, split_stalled=0),
                  ev("07:00", "cost_mark", key=None, work="PD-9 W1", phase="done", split_model_working=1200, split_tools=600, split_agents=0, split_waiting_on_you=1500, split_stalled=0),
                  ev("07:00", "item_done", item="W1", passed=1, criteria=1)])
    d = dashboard.detail("PD-9", SID, now=t("08:00"), live_runs=[])
    w1 = d["steps"][0]
    assert (w1["working_min"], w1["waiting_min"], w1["idle_min"]) == (30.0, 25.0, 5.0) and w1["from_heartbeat"] and d["from_heartbeat"]
    ov = dashboard.overview(now=t("08:00"), show_all=True, live_runs=[])
    assert ov["runs"][0]["from_heartbeat"] and ov["runs"][0]["working_min"] == 30.0


def test_marks_from_a_reset_heartbeat_give_no_answer_rather_than_a_wrong_one():
    rs = [ev("06:00", "cost_mark", work="PD-9", split_model_working=900, split_tools=0, split_agents=0, split_waiting_on_you=0, split_stalled=0),
          ev("07:00", "cost_mark", work="PD-9", split_model_working=100, split_tools=0, split_agents=0, split_waiting_on_you=0, split_stalled=0)]
    assert dashboard.split_between(rs, t("06:00"), t("07:00")) == {}


# ---------------------------------------------------------------- steps and how a run ended


def test_a_single_tasks_phases_are_its_steps(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    write_events([ev("06:00", "phase_entered", item="PD-9", phase="plan"), ev("06:30", "phase_entered", item="PD-9", phase="implement"),
                  ev("07:30", "phase_entered", item="PD-9", phase="review"), ev("07:40", "review_run", verdict="pass")])
    d = dashboard.detail("PD-9", SID, now=t("08:00"), live_runs=[])
    assert [(s["id"], s["wall_min"]) for s in d["steps"]] == [("plan", 30.0), ("implement", 60.0), ("review", 10.0)]


def test_a_run_whose_turn_ended_cleanly_waits_on_you_and_one_that_did_not_is_abandoned(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    write_events([ev("06:00", "checklist_started", kind="bug", items=15), ev("06:10", "step_closed", item=1),
                  ev("06:11", "time_split", key=None, model_working=600),
                  ev("06:00", "checklist_started", key="PD-8", session="S8", kind="bug", items=15), ev("06:10", "step_closed", key="PD-8", session="S8", item=1)])
    st = {r["key"]: r["state"] for r in dashboard.overview(now=t("13:00"), show_all=True, live_runs=[])["runs"]}
    assert st == {"PD-9": "waiting on you", "PD-8": "abandoned"}
