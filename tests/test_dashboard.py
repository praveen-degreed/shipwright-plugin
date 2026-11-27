"""0.21.0: the dashboard page (six panels, inline SVG, light and dark, nothing fetched), its live server on 127.0.0.1, the mod's health line."""

import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import dashboard  # noqa: E402
import health  # noqa: E402
import status  # noqa: E402
import sw  # noqa: E402
import telemetry  # noqa: E402


def write(rows):
    f = telemetry.path()
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def ev(ts, event, session="S1", key="PD-9", **f):
    return dict({"ts": "2026-11-27T%s:00Z" % ts, "event": event, "session": session, "key": key}, **f)


def epic(session="S1", v="0.21.0", kind="feature"):
    st = {"v": v, "kind": kind, "size": 2}
    return [ev("06:00", "phase_entered", session, item="PD-9 W1", phase="plan", **st),
            ev("06:00", "cost_mark", session, work="PD-9 W1", phase="start", input_tokens=1_000_000, model="claude-opus-5-5", **st),
            ev("06:30", "phase_entered", session, item="PD-9 W1", phase="implement", **st),
            ev("06:30", "cost_mark", session, work="PD-9 W1", phase="plan", input_tokens=2_000_000, model="claude-opus-5-5", **st),
            ev("07:30", "phase_entered", session, item="PD-9 W1", phase="done", **st),
            ev("07:30", "cost_mark", session, work="PD-9 W1", phase="implement", input_tokens=3_000_000, model="claude-opus-5-5", **st),
            ev("07:30", "item_started", session, item="W1", **st),
            ev("07:31", "item_done", session, item="W1", passed=2, criteria=3, unverified=1, minutes=90, stack="local", **st),
            ev("07:40", "stop_blocked", session, reason="Shipwright task PD-9 is not finished (phase: review):\n- no independent review recorded", **st),
            ev("07:50", "time_split", session, model_working=3000, tools=1200, agents=600, waiting_on_you=600, stalled=0, **st)]


def test_the_page_has_six_panels_inline_svg_light_and_dark_and_fetches_nothing():
    write(epic())
    page = dashboard.build()
    for h in ("Live runs", "Run summary", "Items of a run", "Where the time went", "Weakest steps", "Versions"):
        assert "<h2>%s" % h in page
    assert "<svg class=\"bar\"" in page and "prefers-color-scheme: dark" in page
    assert not re.search(r"(src|href)=[\"']?https?:", page) and "<link" not in page and "fetch(" not in page   # a static page fetches nothing


def test_the_items_panel_shows_each_items_minutes_cost_phases_and_criteria():
    write(epic())
    page = dashboard.build("PD-9")
    row = re.search(r"<tr><td>PD-9 W1</td>.*?</tr>", page).group(0)
    assert "<td>90</td>" in row and "$12.00" in row                            # 30 + 60 minutes; 3M tokens of Opus 5.5 input at $4
    assert "plan: 30" in row and "implement: 60" in row and "2 of 3 passed, 1 unverified" in row


def test_a_number_that_was_not_measured_says_so():
    write([ev("06:00", "step_closed", "S2", key="PD-1", item=3, seconds=60), ev("06:05", "run_state", "S2", key="PD-1", furthest=3, current=4)])
    page = dashboard.build("PD-1")
    summary = page.split("<h2>Run summary")[1].split("</section>")[0]
    assert "unversioned" in summary and summary.count("not measured") >= 3      # no kind, no cost, no criteria: never shown as 0
    assert "no cost or phase marks recorded" in page
    time_panel = page.split("<h2>Where the time went")[1].split("</section>")[0]
    assert "not measured" in time_panel


def test_the_time_panel_draws_every_bucket_agents_included():
    write(epic())
    t = dashboard.build().split("<h2>Where the time went")[1].split("</section>")[0]
    assert "<td>90</td>" in t and "model working: 3000" in t and "background agents: 600" in t   # each second in one bucket: 5400 s in all


def test_versions_compare_the_same_kind_only():
    write(epic("S1", "0.20.9") + epic("S3", "0.21.0") + epic("S4", "0.21.0", kind="bug"))
    vs = dashboard.versions(telemetry.runs(telemetry._all_rows()))
    assert set(vs) == {"feature", "bug"} and set(vs["feature"]) == {"0.20.9", "0.21.0"} and set(vs["bug"]) == {"0.21.0"}
    assert vs["feature"]["0.21.0"]["usd_item"] == 12.0 and vs["feature"]["0.21.0"]["verified"] == round(2 / 3, 2)
    page = dashboard.build()
    assert "<h3>bug</h3>" in page and "<h3>feature</h3>" in page and "<svg class=\"spark\"" in page


def test_a_stalled_run_is_red_with_the_resume_command_and_its_work_and_cost():
    write(epic("S5"))
    health.beat({"session_id": "S5", "cwd": "/w/PD-9-fe", "tool_input": {"command": "shipwright task gates"}}, "Bash", now=time.time() - 40 * 60, phase="post")
    health.mark("S5", now={"work": "PD-9 W2", "phase": "implement", "since": time.time() - 40 * 60})
    live = dashboard.build().split('<div id="live">')[1].split("</section>")[0]
    assert 'class="run-stalled"' in live and "claude --resume S5" in live and "PD-9 W2" in live and "implement (40 min)" in live and "$12.00" in live


def test_values_are_escaped():
    write([ev("06:00", "run_state", "S6", key="PD-2", current="<script>x</script>", furthest=1),
           ev("06:01", "item_started", "S7", key="PD-3", item="W1"),
           ev("06:02", "item_done", "S7", key="PD-3", item="W1", passed="x", criteria=2, unverified="<img src=x onerror=alert(1)>")])
    assert "&lt;img" in dashboard.build("PD-3")                                 # the criteria cell, escaped
    page = dashboard.build()                                                    # a malformed number does not take the page down
    assert "<script>x</script>" not in page and "&lt;script&gt;" in page and "<img" not in page


def test_a_month_of_events_builds_in_under_five_seconds():
    rows = []
    for s in range(150):
        for i in range(200):
            rows.append(ev("%02d:%02d" % (i // 60 % 24, i % 60), "gate_result" if i % 2 else "cost_mark", "S%d" % s, key="PD-%d" % (s % 30), gate="unit",
                           work="PD-%d W1" % (s % 30), phase="implement", input_tokens=i * 1000, seconds=3, **{"pass": True}))
    write(rows)
    t0 = time.time()
    dashboard.build()
    assert time.time() - t0 < 5


def test_the_cli_writes_the_page(monkeypatch, capsys):
    write(epic())
    assert sw.main(["sw", "dashboard", "PD-9", "--no-open"]) == 0
    out = capsys.readouterr().out
    page = Path(re.search(r"written to (\S+)", out).group(1))
    assert page.is_file() and "Shipwright dashboard: PD-9" in page.read_text()


def _get(port, path, host=None):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), headers={"Host": host or "127.0.0.1:%d" % port})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as x:
        return x.code, x.read().decode()


def test_the_live_server_shows_a_changed_run_on_the_next_refresh_and_answers_only_localhost():
    srv = dashboard.make_server(0)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        health.beat({"session_id": "L1", "cwd": "/w/x", "tool_input": {"command": "shipwright task gates"}}, "Bash", phase="post")
        code, body = _get(port, "/live.json")
        assert code == 200 and json.loads(body)[0]["state"] == "working"
        health.mark("L1", last_at=time.time() - 30 * 60)                       # the record changes under the server
        assert json.loads(_get(port, "/live.json")[1])[0]["state"] == "stalled"
        assert "claude --resume L1" in _get(port, "/live")[1]
        code, page = _get(port, "/")
        assert code == 200 and "setInterval" in page and "fetch('/live')" in page and "refreshes every 15 seconds" in page
        assert _get(port, "/", host="evil.example:%d" % port)[0] == 403         # another name pointed at this machine gets nothing
        assert _get(port, "/etc/passwd")[0] == 404
        assert srv.server_address[0] == "127.0.0.1"
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_live_server_stops_when_no_run_moved_for_its_idle_limit(monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_NO_OPEN", "1")
    srv = dashboard.make_server(0)
    srv.timeout = 0.1
    calls = []

    def once():
        calls.append(1)
        time.sleep(0.01)                                                        # one request's wait, like srv.timeout
        assert len(calls) < 1000, "the server never stopped"                   # fails instead of hanging when the idle stop is broken
    monkeypatch.setattr(srv, "handle_request", once)
    t0 = time.time()
    assert dashboard.serve(0, "", "", idle_hours=0.0001, srv=srv) == 0 and time.time() - t0 < 10


def test_status_json_carries_each_tasks_run_health_for_the_mod(monkeypatch):
    home = Path(telemetry.home())
    (home / "tasks" / "PD-9").mkdir(parents=True)
    (home / "tasks" / "PD-9" / "state.json").write_text(json.dumps({"ticket": "PD-9", "status": "active", "updated": time.time()}))
    health.beat({"session_id": "H1", "cwd": "/w", "tool_input": {"command": "shipwright task gates"}}, "Bash", phase="post")
    health.mark("H1", phases={"PD-9 W1": "implement"})
    monkeypatch.setattr(sys, "stdout", __import__("io").StringIO())
    status.main(["--json"])
    t = json.loads(sys.stdout.getvalue())[0]
    assert t["health"]["state"] == "working"
    mod = (ROOT / "plugins" / "shipwright" / "hooks" / "live.tsx").read_text()
    assert "task.health" in mod and "tasks-3" in mod                           # the mod shows it, and its stored shape changed with the row


def test_a_phase_change_records_what_the_run_works_on_now(tmp_path, monkeypatch):
    import post_task
    import taskstate
    t = taskstate.new_task("PD-9", "feature", [], {})
    t.update({"item": "W2", "breakdown": "PD-9"})
    taskstate.save(tmp_path, t)
    monkeypatch.setattr(taskstate, "phase", lambda t: ("implement", "next"))
    post_task.phase_mark({"tool_name": "Bash", "tool_input": {"command": "shipwright task approve"}, "cwd": str(tmp_path), "session_id": "N1"})
    now = health.load("N1")["now"]
    assert now["work"] == "PD-9 W2" and now["phase"] == "implement" and now["since"] > time.time() - 60


def test_replay_an_older_run_shows_each_items_own_minutes_and_built_is_never_complete():
    """Replaying PD-135675 (0.20.7 events): the items panel was empty and the run read "complete" with 0 of 38 criteria on the stack."""
    rows = [ev("06:00", "item_started", "S9", key="PD-7", item="W1"), ev("06:01", "item_started", "S9", key="PD-7", item="W2"),
            ev("07:00", "item_done", "S9", key="PD-7", item="W1", minutes=828, passed=0, criteria=4, unverified=4),
            ev("07:30", "item_done", "S9", key="PD-7", item="W2", minutes=56, passed=0, criteria=3, unverified=3),
            ev("07:40", "ticket_verified", "S9", key="PD-7")]
    write(rows)
    page = dashboard.build("PD-7")
    assert re.search(r"<tr><td>PD-7 W1</td><td>828</td>", page) and re.search(r"<tr><td>PD-7 W2</td><td>56</td>", page)
    assert "all items built, not verified" in page and ">complete<" not in page and "<td>0 of 7</td>" in page
    write([ev("07:50", "item_done", "S9", key="PD-7", item="W2", minutes=60, passed=3, criteria=3, unverified=0)])
    page = dashboard.build("PD-7")
    assert ">complete<" in page and "<td>3 of 7</td>" in page                   # W2 done again replaces its earlier result: never 3 of 10


def test_review_the_items_panel_keeps_to_its_ticket_when_a_session_worked_two():
    write([ev("06:00", "phase_entered", "S8", key="PD-20", item="PD-20 W1", phase="implement"),
           ev("06:30", "phase_entered", "S8", key="PD-20", item="PD-20 W1", phase="done"),
           ev("06:31", "phase_entered", "S8", key="PD-21", item="PD-21 W1", phase="implement"),
           ev("06:40", "cost_mark", "S8", key="PD-21", work="PD-21 W1", phase="implement", input_tokens=10)])
    items = dashboard.build("PD-20").split("<h2>Items of a run")[1].split("</section>")[0]
    assert "PD-20 W1" in items and "PD-21" not in items


def test_review_status_puts_a_runs_health_on_the_ticket_it_works_on_now(monkeypatch):
    home = Path(telemetry.home())
    for k in ("PD-9", "PD-10"):
        (home / "tasks" / k).mkdir(parents=True)
        (home / "tasks" / k / "state.json").write_text(json.dumps({"ticket": k, "status": "active", "updated": time.time()}))
    health.beat({"session_id": "X1", "cwd": "/w", "tool_input": {"command": "shipwright task gates"}}, "Bash", now=time.time() - 40 * 60, phase="post")
    health.mark("X1", phases={"PD-9 W1": "done", "PD-10 W1": "implement"}, now={"work": "PD-10 W1", "phase": "implement", "since": time.time()})
    monkeypatch.setattr(sys, "stdout", __import__("io").StringIO())
    status.main(["--json"])
    got = {t["ticket"]: t.get("health") for t in json.loads(sys.stdout.getvalue())}
    assert got["PD-10"]["state"] == "stalled" and got["PD-9"] is None          # the finished ticket never shows the other one's stall


def test_review_switching_work_restarts_its_clock(tmp_path, monkeypatch):
    import post_task
    import taskstate
    t = taskstate.new_task("PD-9", "feature", [], {})
    t.update({"item": "W1", "breakdown": "PD-9"})
    taskstate.save(tmp_path, t)
    monkeypatch.setattr(taskstate, "phase", lambda t: ("implement", "next"))
    health.mark("N2", phases={"PD-9 W1": "implement"}, now={"work": "PD-9 W2", "phase": "verify", "since": time.time() - 3600})
    post_task.phase_mark({"tool_name": "Bash", "tool_input": {"command": "shipwright task gates"}, "cwd": str(tmp_path), "session_id": "N2"})
    now = health.load("N2")["now"]
    assert now["work"] == "PD-9 W1" and now["since"] > time.time() - 60       # back on W1: its own clock, not W2's


def test_review_live_respects_no_open(monkeypatch):
    opened = []
    monkeypatch.setattr(dashboard, "_open", lambda target: opened.append(target))
    monkeypatch.setattr(dashboard, "serve", lambda port, key, since, open_page=True: (opened.append("serve") if open_page else None) or 0)
    dashboard.main(["--live", "--no-open"])
    assert opened == []
