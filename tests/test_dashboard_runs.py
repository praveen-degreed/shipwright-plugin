"""0.21.7: the dashboard after a nine-ticket session (2026-11-30). A ticket's newest run speaks for it (an older blocked run was in "Needs you"
after the newest one opened its PR), a ticket is running only on actions of its own (eight finished tickets read "running" because they shared
one live session), every transcript line is counted once in the spend ($1966 summed the session window under each ticket), and each failure
names the ticket it was about."""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402
import dashboard  # noqa: E402
import health  # noqa: E402
from test_dashboard import DAY, SID, ev, reply, t, tool_error, transcript, write_events  # noqa: E402


def brief(hm, text):
    return {"timestamp": "%s%s:00.000Z" % (DAY, hm), "type": "user", "message": {"role": "user", "content": text}}


# ---------------------------------------------------------------- 1. the newest run speaks for the ticket

def test_an_older_blocked_run_never_raises_a_blocker_its_newer_run_passed(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    write_events([ev("06:00", "checklist_started", key="PD-7", session="OLD", kind="bug", items=15),
                  ev("06:20", "step_blocked", key="PD-7", session="OLD", item=7, ask="stuck", reason="needs a person (stuck): cause not proven"),
                  ev("06:21", "run_state", key="PD-7", session="OLD", current=7, blocked=7, blocked_class="stuck"),
                  ev("09:00", "checklist_started", key="PD-7", session="NEW", kind="bug", items=15),
                  ev("10:00", "run_state", key="PD-7", session="NEW", current=0, closed=15, items=15, pr="https://github.com/degreed/fe-workspace/pull/1")])
    ov = dashboard.overview(now=t("11:00"), show_all=True, live_runs=[])
    st = {r["session"]: r for r in ov["runs"]}
    assert st["NEW"]["state"] == "PR open"
    assert st["OLD"]["state"] == "superseded" and "the newest (session NEW" in st["OLD"]["detail"]     # history, not a blocker
    assert [(n["session"], n["state"]) for n in ov["needs"]] == [("NEW", "PR open")]


def _closed_checklist(key):
    cl.start(key)
    s = cl.load(key)
    for it in s["items"]:
        it["status"] = "done"
    cl.save(key, s)


def test_a_finished_checklist_is_never_shown_running_at_an_earlier_item(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    _closed_checklist("PD-7")
    write_events([ev("09:00", "checklist_started", key="PD-7", kind="bug", items=15), ev("09:30", "step_closed", key="PD-7", item=10),
                  ev("09:40", "run_state", key="PD-7", current=11, closed=10, items=15)])
    live = [{"session": SID, "turn": "open", "state": "working", "detail": "last: Browser navigate", "last_at": t("09:59")}]
    r = dashboard.overview(now=t("10:00"), show_all=True, live_runs=live)["runs"][0]
    assert r["state"] != "running" and r["current"] is None and r["last_beat_s"] is None
    assert dashboard.finished("PD-7") == "its checklist is closed"


def test_a_checklist_stopped_for_a_persons_merge_is_not_running(tmp_path):
    cl.start("PD-8")
    s = cl.load("PD-8")
    for it in s["items"]:
        it["status"] = "done" if it["id"] < 14 else it["status"]
    cl.item(s, 14).update(status="blocked", ask="merge", reason="needs a person (merge)")
    cl.save("PD-8", s)
    assert dashboard.finished("PD-8") == "its checklist stopped at item 14 for a person (merge)"
    assert dashboard.finished("PD-9", {"status": "done"}) == "its task is done"
    assert dashboard.finished("PD-10") == ""


# ---------------------------------------------------------------- 2. running only on its own actions

def test_in_a_session_of_several_tickets_only_the_one_acting_lately_is_running(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    write_events([ev("08:00", "checklist_started", key="PD-1", kind="bug", items=15), ev("08:00", "checklist_started", key="PD-2", kind="bug", items=15)])
    now = t("10:00")
    live = [{"session": SID, "turn": "open", "state": "working", "detail": "last: Bash", "last_at": now - 30, "last": "Bash",
             "by_key": {"PD-1": {"last": "Bash", "at": now - 30, "agent": "a1"}, "PD-2": {"last": "Read", "at": now - 3600, "agent": "a2"}}}]
    ov = dashboard.overview(now=now, show_all=True, live_runs=live)
    st = {r["key"]: r for r in ov["runs"]}
    assert st["PD-1"]["state"] == "running" and "last for PD-1: Bash" in st["PD-1"]["detail"]
    assert st["PD-2"]["state"] != "running" and st["PD-2"]["last_beat_s"] is None
    assert ov["totals"]["running"] == 1


def test_a_ticket_waiting_on_its_own_background_agent_stays_live():
    now = time.time()
    d = {"session": "s", "turn": "ended", "state": "waiting on its work", "last_at": now - 3600,
         "by_key": {"PD-1": {"last": "Agent", "at": now - 3600}, "PD-2": {"last": "Read", "at": now - 3600}},
         "waits": [{"kind": "agent", "what": "implementer", "since": now - 60, "work": "PD-1", "ref": ""}]}
    assert health.for_key(d, "PD-1", now) is not None
    assert health.for_key(d, "PD-2", now) is None


# ---------------------------------------------------------------- 3 and 4. spend counted once; failures name their ticket

def _two_ticket_session(tmp_path, monkeypatch):
    write_events([ev("06:00", "checklist_started", key="PD-1", kind="bug", items=15), ev("06:00", "checklist_started", key="PD-2", kind="bug", items=15),
                  ev("07:00", "run_state", key="PD-1", current=5), ev("07:00", "run_state", key="PD-2", current=5)])
    main = [reply("06:00", out=10000), reply("06:30", out=10000),
            tool_error("06:40", "Shipwright guard: this task is PD-1: another task's folder (PD-2) must not be read"),
            tool_error("06:41", "Exit code 1 something broke"), tool_error("06:42", "Exit code 1 the PD-1 build broke")]
    one = [brief("06:05", "Fix PD-1 in /w/PD-1-degreed."), reply("06:10", mid="x1", out=2000)]
    two = [brief("06:05", "Fix PD-2 in /w/PD-2-degreed."), reply("06:10", mid="y1", out=3000),
           tool_error("06:20", "Shipwright guard: this task is PD-1: another task's folder (PD-2) must not be read")]
    transcript(tmp_path, monkeypatch, main, {"a1": ("shipwright:implementer", one), "a2": ("shipwright:implementer", two)})


def test_the_total_counts_every_transcript_line_once_and_the_chiefs_share_is_shared(tmp_path, monkeypatch):
    _two_ticket_session(tmp_path, monkeypatch)
    ov = dashboard.overview(now=t("12:00"), show_all=True, live_runs=[])
    usd = {r["key"]: r["usd"] for r in ov["runs"]}
    whole = dashboard.transcripts.stats(SID, price=dashboard.telemetry.cost_usd)["usd"]
    assert usd["PD-2"] > usd["PD-1"] > 0                        # each ticket's own subagent only
    assert ov["shared"][0]["tickets"] == ["PD-1", "PD-2"] and ov["shared"][0]["usd"] > 0
    assert abs(ov["totals"]["usd"] - whole) < 0.02             # every line once: no ticket carries another's, the chief's thread counted once
    assert abs(ov["totals"]["usd_shared"] - (whole - usd["PD-1"] - usd["PD-2"])) < 0.02


def test_each_failure_names_the_ticket_it_was_about(tmp_path, monkeypatch):
    _two_ticket_session(tmp_path, monkeypatch)
    g = dashboard.overview(now=t("12:00"), show_all=True, live_runs=[])["failures"]
    items = g["guard_denied"]["items"]
    sub = next(i for i in items if "(subagent)" in i["source"])
    assert sub["key"] == "PD-2" and sub["note"] == "the guard took this call for PD-1; it was PD-2's work"
    chief = next(i for i in items if "own thread" in i["source"])
    assert chief["key"] == ""                                     # the session's own denial names two tickets: shared, charged to neither
    own = {i["text"]: i["key"] for i in g["tool_error"]["items"] if "own thread" in i["source"]}
    assert own == {"Exit code 1 something broke": "", "Exit code 1 the PD-1 build broke": "PD-1"}    # one ticket named: it is that ticket's
    assert dict(g["guard_denied"]["tickets"]) == {"PD-2": 1, "shared": 1}
    assert dict(g["tool_error"]["tickets"]) == {"shared": 1, "PD-1": 1}
