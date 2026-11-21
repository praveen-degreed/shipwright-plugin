"""The epic route keeps going after the split (2026-11-20): two PD-135675 runs split the epic well, then ended, because `task need-human` needs a
task and nothing held the session while an item was ready."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import finish_gate  # noqa: E402
import sw  # noqa: E402
import taskstate as ts  # noqa: E402


def _breakdown(home: Path, key="NEW-1", kind="epic"):
    d = home / "surfaces"
    d.mkdir(parents=True, exist_ok=True)
    (d / ("%s.json" % key)).write_text(json.dumps({"ticket": key, "ticket_kind": kind, "work_items": [
        {"id": "W1", "title": "timeouts and logs", "repo": "cb", "layer": "agent", "criteria": ["a slow tool call times out"]},
        {"id": "W2", "title": "token path", "repo": "cb", "layer": "agent", "criteria": ["the user's token reaches the tool"], "depends_on": ["W1"]}]}))
    report = home / "review.md"
    report.write_text("plan-reviewer: pass")
    return report


def test_the_epics_questions_are_recorded_without_a_task_and_shown_with_the_next_item(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _breakdown(home)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S1")
    assert "review recorded" in sw.surface_cmd(["surface", "review", "NEW-1", "--verdict", "pass", "--file", str(report)])
    try:
        sw.surface_cmd(["surface", "question", "NEW-1", "--class", "vibes", "--question", "q", "--default", "d", "--evidence", "e"])
        raise AssertionError("an unknown class was accepted")
    except ValueError as e:
        assert "--class is one of" in str(e)
    out = sw.surface_cmd(["surface", "question", "NEW-1", "--class", "product", "--question", "Which agent architecture is meant?",
                          "--default", "build on coach-builder's existing MCP layer", "--evidence", "the request names none; main has app/llm/tools"])
    assert "question 1 recorded" in out and "surface next NEW-1" in out
    nxt = sw.surface_cmd(["surface", "next", "NEW-1"])
    assert "NEW-1 W1" in nxt and "Which agent architecture" in nxt and "W2" not in nxt.split("open questions")[0]


def test_each_items_task_carries_the_epics_questions_into_its_pr(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _breakdown(home)
    sw.surface_cmd(["surface", "review", "NEW-1", "--verdict", "pass", "--file", str(report)])
    sw.surface_cmd(["surface", "question", "NEW-1", "--class", "auth", "--question", "Which flag gates the tools?",
                    "--default", "the existing is_mcp_enabled gate", "--evidence", "Ask Maestro uses it on main"])
    wt = tmp_path / "wt"
    wt.mkdir()
    subprocess.run(["git", "init", "-q", str(wt)], check=True)
    r = subprocess.run([sys.executable, str(ROOT / "plugins" / "shipwright" / "scripts" / "sw.py"), "task", "init", "NEW-1", "--kind", "feature"],
                       cwd=wt, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    _, t = ts.find_task(wt)
    asks = [n for n in t.get("need_human") or [] if n.get("epic")]
    assert asks and asks[0]["class"] == "auth" and asks[0]["status"] == "open"
    t["criteria"] = {"text": "AC1: x", "approved_by": "me"}
    assert "Which flag gates the tools?" in sw.pr_body(t) and "is_mcp_enabled" in sw.pr_body(t)


def test_the_session_is_held_while_an_item_is_ready(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _breakdown(home)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S1")
    sw.surface_cmd(["surface", "review", "NEW-1", "--verdict", "pass", "--file", str(report)])
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    out = finish_gate.decide({"session_id": "S1", "cwd": str(nowhere)})
    assert out and out["decision"] == "block" and "NEW-1: 1 item(s) ready" in out["reason"] and ": W1." in out["reason"]
    assert finish_gate.decide({"session_id": "OTHER", "cwd": str(nowhere)}) is None          # not another session's epic
    assert "next: `shipwright surface next NEW-1`" in sw.surface_cmd(["surface", "done", "NEW-1", "W1"])
    assert ": W2." in finish_gate.decide({"session_id": "S1", "cwd": str(nowhere)})["reason"]
    assert "every item is done" in sw.surface_cmd(["surface", "done", "NEW-1", "W2"])
    assert finish_gate.decide({"session_id": "S1", "cwd": str(nowhere)}) is None             # all done: the run may end


def test_a_breakdown_is_held_before_its_review_too(tmp_path, monkeypatch):
    """The epic rerun (2026-11-20) started the plan-reviewer in the background and ended its turn: a headless run ends there."""
    home = Path(sw.home())
    _breakdown(home)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S3")
    sw.surface_cmd(["surface", "question", "NEW-1", "--class", "product", "--question", "All four types in one release?",
                    "--default", "Coaching first", "--evidence", "the request suggests phasing"])
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    why = finish_gate.decide({"session_id": "S3", "cwd": str(nowhere)})["reason"]
    assert "review is not recorded" in why and "FOREGROUND" in why


def test_a_story_split_into_items_is_held_the_same_way(tmp_path, monkeypatch):
    """Not an epic-only rule: a story or task that touches several repos or yields more than three items is broken down too."""
    home = Path(sw.home())
    report = _breakdown(home, key="PD-7", kind="story")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S2")
    sw.surface_cmd(["surface", "review", "PD-7", "--verdict", "pass", "--file", str(report)])
    assert "question 1 recorded" in sw.surface_cmd(["surface", "question", "PD-7", "--class", "product", "--question", "Keep the old screen?",
                                                    "--default", "keep it behind the flag", "--evidence", "the request says nothing"])
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    assert "PD-7: 1 item(s) ready" in finish_gate.decide({"session_id": "S2", "cwd": str(nowhere)})["reason"]


def _wide_breakdown(home: Path, key="NEW-2"):
    """W1 then three items that depend on it: W2 (will block), W3 and W4 (independent of W2), and W5 after W2."""
    d = home / "surfaces"
    d.mkdir(parents=True, exist_ok=True)
    items = [{"id": "W1", "title": "base", "repo": "cb", "layer": "agent", "criteria": ["x"]}]
    items += [{"id": i, "title": i, "repo": "cb", "layer": "agent", "criteria": ["x"], "depends_on": ["W1"]} for i in ("W2", "W3", "W4")]
    items += [{"id": "W5", "title": "after W2", "repo": "cb", "layer": "agent", "criteria": ["x"], "depends_on": ["W2"]}]
    (d / ("%s.json" % key)).write_text(json.dumps({"ticket": key, "ticket_kind": "epic", "work_items": items}))
    report = home / "review2.md"
    report.write_text("plan-reviewer: pass")
    return report


def test_a_blocked_item_lets_the_run_go_on_to_every_other_ready_item(tmp_path, monkeypatch):
    """The third epic run (2026-11-20): W2 waited on an auth decision; the hold kept naming W2 and the run stopped with W3, W3a and W8a ready."""
    home = Path(sw.home())
    report = _wide_breakdown(home)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S4")
    sw.surface_cmd(["surface", "review", "NEW-2", "--verdict", "pass", "--file", str(report)])
    sw.surface_cmd(["surface", "done", "NEW-2", "W1"])
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    why = finish_gate.decide({"session_id": "S4", "cwd": str(nowhere)})["reason"]
    assert "3 item(s) ready" in why and "W2, W3, W4" in why and "large is not a reason to stop" in why      # one hold names them all
    try:
        sw.surface_cmd(["surface", "block", "NEW-2", "W2", "--class", "auth", "--reason", "short"])
        raise AssertionError("a block without a reason was accepted")
    except ValueError as e:
        assert "--reason" in str(e)
    try:
        sw.surface_cmd(["surface", "block", "NEW-2", "W2", "--class", "auth", "--reason", "issuing a per-user token is an auth decision"])
        raise AssertionError("a decision blocked building, not switching on")
    except ValueError as e:
        assert "gates switching new work on, not building it" in str(e)          # the fourth epic run blocked its root item and built nothing
    out = sw.surface_cmd(["surface", "block", "NEW-2", "W2", "--class", "auth", "--reason", "issuing a per-user token is an auth decision",
                          "--why-not-off", "the token issuer runs on every connect today; no switch can hold it off"])
    assert "W2 blocked (auth)" in out and "ready now: W3, W4" in out
    assert "W2" not in sw.surface_cmd(["surface", "next", "NEW-2", "--all"]).split("open questions")[0]
    why = finish_gate.decide({"session_id": "S4", "cwd": str(nowhere)})["reason"]
    assert "2 item(s) ready" in why and "W3, W4" in why
    sw.surface_cmd(["surface", "done", "NEW-2", "W3"])
    sw.surface_cmd(["surface", "done", "NEW-2", "W4"])
    assert finish_gate.decide({"session_id": "S4", "cwd": str(nowhere)}) is None                 # W2 blocked, W5 waits on it: the run may end
    assert "blocked: W2 (auth)" in sw.surface_cmd(["surface", "next", "NEW-2"])


def test_a_local_only_item_needs_no_pr_key(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _breakdown(home, key="NEW-3")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S5")
    monkeypatch.setenv("SHIPWRIGHT_LOCAL_ONLY", "1")
    sw.surface_cmd(["surface", "review", "NEW-3", "--verdict", "pass", "--file", str(report)])
    assert "no PR and no ticket key needed" in sw.surface_cmd(["surface", "next", "NEW-3"])
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    assert "no PR and no ticket key needed" in finish_gate.decide({"session_id": "S5", "cwd": str(nowhere)})["reason"]


def test_the_hold_repeats_while_items_keep_finishing_and_never_loops(tmp_path, monkeypatch):
    """The fifth epic run (2026-11-21) delivered W0 and W1, then stopped by choice with three items ready: Claude Code lets a stop through
    right after a hold. A breakdown that is still moving is held again; one where nothing finished since the last hold is let go."""
    home = Path(sw.home())
    report = _wide_breakdown(home, key="NEW-4")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S6")
    sw.surface_cmd(["surface", "review", "NEW-4", "--verdict", "pass", "--file", str(report)])
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    first = finish_gate.decide({"session_id": "S6", "cwd": str(nowhere)})
    assert first and "no session limit" in first["reason"]
    assert finish_gate.decide({"session_id": "S6", "cwd": str(nowhere), "stop_hook_active": True}) is None   # nothing finished since: let go
    sw.surface_cmd(["surface", "done", "NEW-4", "W1"])                                                     # progress
    again = finish_gate.decide({"session_id": "S6", "cwd": str(nowhere), "stop_hook_active": True})
    assert again and "W2, W3, W4" in again["reason"]                                                      # held again
    assert finish_gate.decide({"session_id": "S6", "cwd": str(nowhere), "stop_hook_active": True}) is None


def test_a_decision_gates_switching_on_not_building():
    ship = (ROOT / "plugins" / "shipwright" / "skills" / "ship" / "SKILL.md").read_text()
    assert "gates switching the change on, not building it" in ship and "Bugs keep the rule above" in ship


def test_the_skills_no_longer_stop_after_the_split():
    ship = (ROOT / "plugins" / "shipwright" / "skills" / "ship" / "SKILL.md").read_text()
    assert "shipwright surface question KEY" in ship and "the split is" in ship
    assert "Record the epic's scope as `shipwright task need-human" not in ship
