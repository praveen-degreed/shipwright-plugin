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
    assert out and out["decision"] == "block" and "NEW-1 W1 is ready" in out["reason"]
    assert finish_gate.decide({"session_id": "OTHER", "cwd": str(nowhere)}) is None          # not another session's epic
    assert "next: `shipwright surface next NEW-1`" in sw.surface_cmd(["surface", "done", "NEW-1", "W1"])
    assert "NEW-1 W2 is ready" in finish_gate.decide({"session_id": "S1", "cwd": str(nowhere)})["reason"]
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
    assert "PD-7 W1 is ready" in finish_gate.decide({"session_id": "S2", "cwd": str(nowhere)})["reason"]


def test_the_skills_no_longer_stop_after_the_split():
    ship = (ROOT / "plugins" / "shipwright" / "skills" / "ship" / "SKILL.md").read_text()
    assert "shipwright surface question KEY" in ship and "the split is" in ship
    assert "Record the epic's scope as `shipwright task need-human" not in ship
