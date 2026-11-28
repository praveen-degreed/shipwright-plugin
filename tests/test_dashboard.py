"""0.21.2: the dashboard, every run's metrics and blockers on one local page, read-only. Its numbers come from the transcripts and the plugin's
events through the same code as the report; each step's time is split into working, waiting on the person and idle; a step's cost is its own plus
its subagents'; failures are one row each, counted once; the server answers only this machine and only reads."""

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import dashboard  # noqa: E402
import telemetry  # noqa: E402
import transcripts  # noqa: E402

SID = "aaaaaaaa-1111-2222-3333-444444444444"
DAY = "2026-11-27T"


def t(hm, s="00"):
    return telemetry._ts({"ts": "%s%s:%sZ" % (DAY, hm, s)})


def ev(hm, event, key="PD-9", session=SID, **f):
    row = {"ts": "%s%s:00Z" % (DAY, hm), "event": event, "session": session}
    if key:
        row["key"] = key
    row.update(f)
    return row


def write_events(rows):
    f = telemetry.path("2026-11")
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def reply(hm, model="claude-sonnet-5-5", mid=None, out=1000, s="00"):
    return {"timestamp": "%s%s:%s.000Z" % (DAY, hm, s), "type": "assistant",
            "message": {"id": mid or "m" + hm + s, "role": "assistant", "model": model,
                        "usage": {"input_tokens": 0, "output_tokens": out, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
                        "content": [{"type": "text", "text": "x"}]}}


def prompt(hm):
    return {"timestamp": "%s%s:00.000Z" % (DAY, hm), "type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": "go on"}}


def tool_error(hm, text):
    return {"timestamp": "%s%s:00.000Z" % (DAY, hm), "type": "user",
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "x", "is_error": True, "content": text}]}}


def api_error(hm):
    return {"timestamp": "%s%s:00.000Z" % (DAY, hm), "isApiErrorMessage": True, "message": {"content": "API Error: The response stopped arriving. Retry."}}


def transcript(tmp_path, monkeypatch, lines, agents=None):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    d = tmp_path / "claude" / "projects" / "-repo"
    d.mkdir(parents=True, exist_ok=True)
    (d / ("%s.jsonl" % SID)).write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    for aid, (atype, alines) in (agents or {}).items():
        sd = d / SID / "subagents"
        sd.mkdir(parents=True, exist_ok=True)
        (sd / ("agent-%s.jsonl" % aid)).write_text("\n".join(json.dumps(x) for x in alines) + "\n")
        (sd / ("agent-%s.meta.json" % aid)).write_text(json.dumps({"agentType": atype}))


def epic(tmp_path, monkeypatch):
    """A breakdown run: planning 06:00-06:10, W1 06:10-07:00 (a subagent, a guard denial, an API error), W2 07:00-09:30 with a 2-hour gap that
    ends with the person typing (waiting) and W2 ended by 09:30; a failed gate and a refused evidence in W1."""
    write_events([ev("06:00", "batch_opened", questions=2), ev("06:05", "batch_closed", questions=2, answered=2, defaults=0),
                  ev("06:10", "item_started", item="W1"), ev("06:30", "gate_result", gate="build-mac", exit=1, **{"pass": False}),
                  ev("06:40", "evidence_rejected", item="W1", why="no stack URL"), ev("06:45", "guard_denied", key=None, reason="a command named by a variable"),
                  ev("07:00", "item_done", item="W1", passed=1, criteria=2, unverified=1),
                  ev("07:00", "item_started", item="W2"), ev("09:30", "item_done", item="W2", passed=0, criteria=1, unverified=1)])
    main = [reply("06:00"), reply("06:04"), reply("06:08"), reply("06:10"), reply("06:14"), reply("06:18"),
            tool_error("06:45", "Shipwright guard: a command named by a variable cannot be checked"), api_error("06:50"), reply("06:54"), reply("06:58"),
            reply("07:00"), reply("07:04"),               # then two hours quiet
            prompt("09:04"), reply("09:08"), reply("09:12"), reply("09:16"), reply("09:20"), reply("09:24"), reply("09:28")]
    agent = [reply("06:20", model="claude-opus-5-5", mid="a1", out=4000), reply("06:24", model="claude-opus-5-5", mid="a2", out=4000),
             reply("06:28", model="claude-opus-5-5", mid="a3", out=4000)]
    transcript(tmp_path, monkeypatch, main, {"abc": ("shipwright:independent-reviewer", agent)})


# ---------------------------------------------------------------- time split


def test_a_steps_time_splits_into_working_waiting_and_idle_that_add_up_to_the_window(tmp_path, monkeypatch):
    epic(tmp_path, monkeypatch)
    s = transcripts.stats(SID, t("07:00"), t("09:30"), price=telemetry.cost_usd)
    assert s["window_min"] == 150
    assert s["waiting_min"] == pytest.approx(120, abs=0.1)        # 07:04 to 09:04, ended by the person typing
    assert s["active_min"] == pytest.approx(28, abs=0.1)          # 07:00-07:04 and 09:04-09:28; 09:28-09:30 nobody worked
    assert s["active_min"] + s["waiting_min"] + s["idle_min"] == pytest.approx(150, abs=0.2)


def test_a_long_gap_nobody_answered_is_idle_not_waiting(tmp_path, monkeypatch):
    transcript(tmp_path, monkeypatch, [reply("06:00"), reply("06:04"), reply("08:04"), reply("08:08")])
    s = transcripts.stats(SID, t("06:00"), t("08:08"), price=telemetry.cost_usd)
    assert s["waiting_min"] == 0 and s["idle_min"] == pytest.approx(120, abs=0.1)


def test_working_never_exceeds_the_window_even_with_a_command_that_started_before_it(tmp_path, monkeypatch):
    call = {"timestamp": DAY + "05:50:00.000Z", "type": "assistant", "message": {"id": "c", "role": "assistant", "content": [{"type": "tool_use", "id": "tu1", "name": "Bash", "input": {}}]}}
    done = {"timestamp": DAY + "06:20:00.000Z", "type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "tu1", "content": "ok"}]}}
    transcript(tmp_path, monkeypatch, [call, done, reply("06:21")])
    s = transcripts.stats(SID, t("06:00"), t("06:21"), price=telemetry.cost_usd)
    assert s["active_min"] <= s["window_min"] == 21


def test_a_long_quiet_while_a_subagent_works_is_working_not_idle(tmp_path, monkeypatch):
    agent = [reply("06:%02d" % m, mid="a%d" % m) for m in range(4, 60, 4)]
    transcript(tmp_path, monkeypatch, [reply("06:00"), reply("06:02"), prompt("07:00"), reply("07:01")], {"x": ("general-purpose", agent)})
    s = transcripts.stats(SID, t("06:00"), t("07:01"), price=telemetry.cost_usd)
    # the 54 minutes the agent worked are working; only the minutes before it started and after it ended wait on the person
    assert s["idle_min"] == 0 and s["waiting_min"] == pytest.approx(6, abs=0.1) and s["active_min"] == pytest.approx(55, abs=0.1)


def test_agent_work_inside_a_gap_the_person_ended_is_not_counted_as_waiting(tmp_path, monkeypatch):
    """A 30-minute idle gap first, so the cap (waiting <= window - working) cannot hide waiting counted over the agent's work."""
    agent = [reply("06:%02d" % m, mid="a%d" % m) for m in range(34, 60, 4)]
    transcript(tmp_path, monkeypatch, [reply("06:00"), reply("06:30"), reply("06:32"), prompt("07:00"), reply("07:01")], {"x": ("general-purpose", agent)})
    s = transcripts.stats(SID, t("06:00"), t("07:01"), price=telemetry.cost_usd)
    assert s["idle_min"] == pytest.approx(30, abs=0.1) and s["waiting_min"] == pytest.approx(4, abs=0.1)     # 06:32-06:34 and 06:58-07:00


def test_a_gap_ended_by_something_other_than_the_person_is_not_a_wait_on_them(tmp_path, monkeypatch):
    note = {"timestamp": DAY + "08:04:00.000Z", "type": "user", "origin": {"kind": "task-notification"}, "message": {"role": "user", "content": "agent done"}}
    transcript(tmp_path, monkeypatch, [reply("06:00"), reply("06:04"), note, reply("08:05")])
    s = transcripts.stats(SID, t("06:00"), t("08:05"), price=telemetry.cost_usd)
    assert s["waiting_min"] == 0 and s["idle_min"] == pytest.approx(120, abs=0.1)


# ---------------------------------------------------------------- the overview


def test_the_overview_gives_each_run_a_state_and_a_blocker_with_where_to_act(tmp_path, monkeypatch):
    epic(tmp_path, monkeypatch)
    write_events([ev("10:00", "checklist_started", key="PD-7", session="S7", kind="bug", items=15),
                  ev("10:20", "step_blocked", key="PD-7", session="S7", item=7, ask="stuck", reason="needs a person (stuck): cause not proven"),
                  ev("10:21", "run_state", key="PD-7", session="S7", current=7, blocked=7, blocked_class="stuck"),
                  ev("11:00", "checklist_started", key="PD-8", session="S8", kind="bug", items=15),
                  ev("11:30", "step_blocked", key="PD-8", session="S8", item=14, ask="merge",
                     reason="needs a person (merge): Draft PR https://github.com/degreed/Degreed/pull/1 is open"),
                  ev("11:31", "run_state", key="PD-8", session="S8", current=14, blocked=14, blocked_class="merge"),
                  ev("12:00", "checklist_started", key="PD-6", session="S6", kind="bug", items=15), ev("12:05", "step_closed", key="PD-6", session="S6", item=1)])
    ov = dashboard.overview(now=t("13:00"), show_all=True, live_runs=[])
    st = {r["key"]: r["state"] for r in ov["runs"]}
    assert st == {"PD-9": "done", "PD-7": "blocked", "PD-8": "PR open", "PD-6": "abandoned"}
    need = {n["key"]: n for n in ov["needs"]}
    assert need["PD-7"]["reason"] == "cause not proven" and need["PD-7"]["act"][0]["text"].endswith("claude --resume S7")
    assert need["PD-8"]["act"] == [{"kind": "link", "label": "Open PR", "url": "https://github.com/degreed/Degreed/pull/1"}]
    assert ov["needs"][0]["key"] == "PD-7"                                  # blocked before PR open


def test_a_live_run_takes_its_state_from_the_heartbeat_and_its_open_step_runs_to_now(tmp_path, monkeypatch):
    epic(tmp_path, monkeypatch)
    write_events([ev("09:40", "item_started", item="W3")])
    live = [{"session": SID, "turn": "open", "state": "waiting on its work", "detail": "agent reviewer (3m)", "last_at": t("09:59"), "cwd": "/w"}]
    ov = dashboard.overview(now=t("10:00"), show_all=True, live_runs=live)
    r = ov["runs"][0]
    assert r["state"] == "waiting on its work" and r["current"] == {"id": "W3", "title": "Item W3", "minutes": 20.0} and r["last_beat_s"] == 60
    assert r["wall_min"] == 240 and r["end"] == DAY + "10:00:00Z"            # a live run's time runs to now, not to its last event
    assert ov["totals"]["running"] == 1
    d = dashboard.detail("PD-9", SID, now=t("10:00"), live_runs=live)
    assert d["steps"][-1]["open"] and d["steps"][-1]["end"] == DAY + "10:00:00Z"


def test_a_session_waiting_for_a_reply_and_a_stalled_one_are_named_so(tmp_path, monkeypatch):
    epic(tmp_path, monkeypatch)
    for live_state, want in (("stalled", "stuck"), ("waiting on you", "waiting on you"), ("working", "running")):
        live = [{"session": SID, "turn": "open", "state": live_state, "detail": "d", "last_at": t("09:59")}]
        assert dashboard.overview(now=t("10:00"), show_all=True, live_runs=live)["runs"][0]["state"] == want


def test_failures_are_one_row_each_and_a_guard_denial_is_not_counted_twice(tmp_path, monkeypatch):
    epic(tmp_path, monkeypatch)
    ov = dashboard.overview(now=t("13:00"), show_all=True, live_runs=[])
    counts = {k: v["count"] for k, v in ov["failures"].items()}
    assert counts == {"gate_failed": 1, "evidence_refused": 1, "guard_denied": 1, "api_error": 1}
    assert ov["totals"]["failures"] == 4


def test_without_a_transcript_guard_denials_come_from_the_plugins_events(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    write_events([ev("06:00", "checklist_started", kind="bug", items=15), ev("06:10", "guard_denied", key=None, reason="secret files must not be read")])
    ov = dashboard.overview(now=t("13:00"), show_all=True, live_runs=[])
    assert ov["failures"]["guard_denied"]["count"] == 1 and ov["runs"][0]["usd"] is None and ov["totals"]["usd_unknown"] == 1


# ---------------------------------------------------------------- the run detail


def test_steps_own_cost_plus_their_subagents_add_up_to_the_run(tmp_path, monkeypatch):
    epic(tmp_path, monkeypatch)
    d = dashboard.detail("PD-9", SID, now=t("13:00"), live_runs=[])
    assert [s["id"] for s in d["steps"]] == ["plan", "W1", "W2"]
    w1 = d["steps"][1]
    assert w1["usd_agents"] and w1["agents"] == [{"type": "shipwright:independent-reviewer", "minutes": 8.0, "usd": w1["usd_agents"], "replies": 3}]
    total = sum((s["usd_own"] or 0) + (s["usd_agents"] or 0) for s in d["steps"])
    assert total == pytest.approx(d["usd"], abs=0.02)
    assert {f["type"] for f in w1["failures"]} == {"gate_failed", "evidence_refused", "guard_denied", "api_error"}
    assert d["steps"][2]["waiting_min"] == pytest.approx(120, abs=0.1)
    assert d["items_done"]["W1"]["passed"] == 1


def test_error_text_is_given_only_when_asked_for_one_failure(tmp_path, monkeypatch):
    epic(tmp_path, monkeypatch)
    d = dashboard.detail("PD-9", SID, now=t("13:00"), live_runs=[])
    assert "text" not in json.dumps(d["steps"])                       # no transcript text in the detail
    f = next(x for x in d["steps"][1]["failures"] if x["type"] == "guard_denied")
    got = dashboard.error_text("PD-9", SID, f["id"], now=t("13:00"), live_runs=[])
    assert got["source"] == "Shipwright guard" and got["text"].startswith("Shipwright guard: a command named by a variable")
    assert dashboard.error_text("PD-9", SID, 999, now=t("13:00"), live_runs=[]) == {}


def test_a_bug_runs_steps_are_its_checklist_items_in_the_order_they_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    write_events([ev("06:00", "checklist_started", kind="bug", items=15), ev("06:10", "step_closed", item=1), ev("06:30", "step_closed", item=2),
                  ev("06:40", "step_skipped", item=3), ev("07:00", "step_closed", item=2), ev("07:30", "step_blocked", item=7, ask="stuck", reason="x")])
    d = dashboard.detail("PD-9", SID, now=t("13:00"), live_runs=[])
    ids = [(s["id"], s["status"]) for s in d["steps"]]
    assert ids == [("1", "done"), ("2", "done"), ("3", "skipped"), ("7", "blocked")]   # item 2 closed again: one row, its first start, latest close
    assert d["steps"][1]["start"] == DAY + "06:10:00Z" and d["steps"][1]["end"] == DAY + "07:00:00Z"


# ---------------------------------------------------------------- summaries outlive transcripts


def test_a_runs_numbers_outlive_its_transcript(tmp_path, monkeypatch):
    epic(tmp_path, monkeypatch)
    first = dashboard.overview(now=t("13:00"), show_all=True, live_runs=[])["runs"][0]
    assert first["transcript"] and first["usd"]
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "gone"))     # Claude Code deleted it after 30 days
    later = dashboard.overview(now=t("13:00"), show_all=True, live_runs=[])["runs"][0]
    assert later["from_summary"] and later["usd"] == first["usd"] and later["working_min"] == first["working_min"]


# ---------------------------------------------------------------- the server


@pytest.fixture
def server(tmp_path, monkeypatch):
    epic(tmp_path, monkeypatch)
    monkeypatch.setattr(dashboard.health, "runs", lambda now=None, alive=None: [])
    srv = dashboard.ThreadingHTTPServer(("127.0.0.1", 0), dashboard._Handler)
    port = srv.server_address[1]
    dashboard._Handler.allowed_hosts = ("127.0.0.1:%d" % port, "localhost:%d" % port)
    dashboard._Handler.show_all = True
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield port
    srv.shutdown()
    srv.server_close()


def _get(port, path, host=None, method="GET"):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), method=method)
    if host:
        req.add_header("Host", host)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def test_the_server_serves_the_page_and_the_data_to_this_machine(server):
    code, body, headers = _get(server, "/")
    assert code == 200 and b"Shipwright runs" in body and "Content-Security-Policy" in headers
    code, body, _ = _get(server, "/api/overview")
    assert code == 200 and json.loads(body)["runs"][0]["key"] == "PD-9"
    code, body, _ = _get(server, "/api/run?key=PD-9&session=%s" % SID)
    assert code == 200 and len(json.loads(body)["steps"]) == 3


def test_the_server_refuses_another_sites_host_and_any_write(server):
    assert _get(server, "/api/overview", host="evil.example:%d" % server)[0] == 403
    assert _get(server, "/api/overview", method="POST")[0] == 405
    assert _get(server, "/nope")[0] == 404


def test_the_page_never_puts_data_into_html():
    """Ticket text, error words and criteria come from tickets and transcripts: the page builds every node with textContent, never innerHTML."""
    page = (ROOT / "plugins" / "shipwright" / "scripts" / "dashboard.html").read_text()
    assert "innerHTML" not in page and "insertAdjacentHTML" not in page and "document.write" not in page
