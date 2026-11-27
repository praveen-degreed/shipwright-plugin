"""A breakdown (an epic, or a story or task split into items) is delivered item by item to completion, after one question round (2026-11-21:
"before starting work the plugin asks any doubts and questions, but once it begins, the end is full work completion")."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import finish_gate  # noqa: E402
import journey  # noqa: E402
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


def _finish(monkeypatch, key, item, repo="cb"):
    """Mark ITEM started and let its done gate pass, as if its task were done and checked on the stack."""
    journey.record_start(key, item, Path(sw.home()), "shipwright/%s-%s" % (key, item), repo)
    monkeypatch.setattr(journey, "done_gate", lambda k, i, prog, root=None: {"passed": 1, "unverified": 0, "criteria": 1, "stack": "s", "branch": "b", "started_at": 0})
    return sw.surface_cmd(["surface", "done", key, item])


def _ready_to_build(key, report, closed=True):
    sw.surface_cmd(["surface", "review", key, "--verdict", "pass", "--file", str(report)])
    if closed:
        journey.ask_close(key)


def test_the_questions_come_first_and_nothing_starts_before_the_batch_closes(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _breakdown(home)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S1")
    out = sw.surface_cmd(["surface", "review", "NEW-1", "--verdict", "pass", "--file", str(report)])
    assert "ask close NEW-1" in out                                     # nothing recorded: close the round
    try:
        sw.surface_cmd(["surface", "question", "NEW-1", "--class", "vibes", "--question", "q", "--default", "d", "--evidence", "e"])
        raise AssertionError("an unknown class was accepted")
    except ValueError as e:
        assert "--class is one of" in str(e)
    out = sw.surface_cmd(["surface", "question", "NEW-1", "--class", "product", "--question", "Which agent architecture is meant?",
                          "--default", "build on coach-builder's existing MCP layer", "--evidence", "the request names none; main has app/llm/tools"])
    assert "question 1 recorded" in out and "ask open NEW-1" in out
    try:
        sw.surface_cmd(["surface", "next", "NEW-1"])
        raise AssertionError("an item started before the questions were asked")
    except ValueError as e:
        assert "the questions come first" in str(e)
    opened = journey.ask_open("NEW-1")
    assert "AskUserQuestion" in opened and "Which agent architecture" in opened
    try:
        journey.ask_close("NEW-1")
        raise AssertionError("closed with an unanswered question in an interactive run")
    except ValueError as e:
        assert "no answer yet" in str(e)
    journey.ask_answer("NEW-1", 1, "the dg-maestro chat model")
    assert "batch closed (1 answered" in journey.ask_close("NEW-1")
    nxt = sw.surface_cmd(["surface", "next", "NEW-1"])
    assert "NEW-1 W1" in nxt and "the dg-maestro chat model" in nxt and "stack use" in nxt
    try:
        sw.surface_cmd(["surface", "question", "NEW-1", "--class", "product", "--question", "late?", "--default", "d", "--evidence", "e"])
        raise AssertionError("a question was asked after the round")
    except ValueError as e:
        assert "batch is closed" in str(e)


def test_an_unattended_run_closes_the_round_on_the_defaults(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _breakdown(home, key="NEW-9")
    monkeypatch.setenv("SHIPWRIGHT_UNATTENDED", "1")
    sw.surface_cmd(["surface", "review", "NEW-9", "--verdict", "pass", "--file", str(report)])
    sw.surface_cmd(["surface", "question", "NEW-9", "--class", "product", "--question", "Coaching first?", "--default", "yes", "--evidence", "e"])
    assert "unattended" in journey.ask_open("NEW-9")
    assert "1 on the default" in journey.ask_close("NEW-9")
    assert "default: yes" in sw.surface_cmd(["surface", "next", "NEW-9"])


def test_each_items_task_carries_the_answers_its_criteria_and_its_item(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _breakdown(home)
    sw.surface_cmd(["surface", "review", "NEW-1", "--verdict", "pass", "--file", str(report)])
    sw.surface_cmd(["surface", "question", "NEW-1", "--class", "auth", "--question", "Which flag gates the tools?",
                    "--default", "the existing is_mcp_enabled gate", "--evidence", "Ask Maestro uses it on main"])
    journey.ask_open("NEW-1")
    journey.ask_answer("NEW-1", 1, "use is_mcp_enabled")
    journey.ask_close("NEW-1")
    wt = tmp_path / "wt"
    wt.mkdir()
    subprocess.run(["git", "init", "-q", str(wt)], check=True)
    r = subprocess.run([sys.executable, str(ROOT / "plugins" / "shipwright" / "scripts" / "sw.py"), "task", "init", "NEW-1", "--kind", "feature", "--item", "W1"],
                       cwd=wt, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    _, t = ts.find_task(wt)
    assert t["item"] == "W1" and t["breakdown"] == "NEW-1" and "AC1: a slow tool call times out" in t["criteria"]["text"]
    assert t["surfaces"] == str((home / "surfaces" / "NEW-1.json").resolve())          # no hand-written surface map for an item
    assert "no surface map recorded" not in " ".join(ts.unmet(t))
    asks = [n for n in t.get("need_human") or [] if n.get("epic")]
    assert asks and asks[0]["status"] == "answered" and asks[0]["answer"] == "use is_mcp_enabled"
    assert "W1" in json.loads((home / "surfaces" / "NEW-1.progress.json").read_text())["items"]


def test_one_item_at_a_time_and_the_session_is_held_until_the_ticket_is_verified(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _breakdown(home)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S1")
    _ready_to_build("NEW-1", report)
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    out = finish_gate.decide({"session_id": "S1", "cwd": str(nowhere)})
    assert out and "NEW-1: 1 item(s) ready: W1" in out["reason"]
    assert finish_gate.decide({"session_id": "OTHER", "cwd": str(nowhere)}) is None          # not another session's breakdown
    journey.record_start("NEW-1", "W1", home, "shipwright/NEW-1-W1", "cb")
    assert "W1 is in progress" in sw.surface_cmd(["surface", "next", "NEW-1"])              # the next waits for this one
    assert "W1 is in progress" in finish_gate.decide({"session_id": "S1", "cwd": str(nowhere)})["reason"]
    assert "next: `shipwright surface next NEW-1`" in _finish(monkeypatch, "NEW-1", "W1")
    assert ": W2" in finish_gate.decide({"session_id": "S1", "cwd": str(nowhere)})["reason"]
    assert "whole-ticket check" in _finish(monkeypatch, "NEW-1", "W2")
    assert "whole-ticket check is left" in finish_gate.decide({"session_id": "S1", "cwd": str(nowhere)})["reason"]
    rep = tmp_path / "e2e.md"
    rep.write_text("AC1 pass on the stack")
    monkeypatch.setattr(sw, "running_stacks", lambda k, *a, **kw: [{"name": "sw-s", "url": "https://localhost:44340", "running": True, "http": 200}])
    try:
        sw.surface_cmd(["surface", "verify", "NEW-1", "--file", str(rep), "--env", "https://staging.degreed.com", "--result", "verified"])
        raise AssertionError("the whole-ticket check passed on staging")
    except ValueError as e:
        assert "running local stack" in str(e)
    assert "the work is complete" in sw.surface_cmd(["surface", "verify", "NEW-1", "--file", str(rep), "--env", "https://localhost:44340",
                                                     "--result", "verified"])
    assert finish_gate.decide({"session_id": "S1", "cwd": str(nowhere)}) is None             # complete: the run may end


def _all_done(monkeypatch, tmp_path, key="NEW-1", verified=True):
    home = Path(sw.home())
    report = _breakdown(home, key=key)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S5")
    _ready_to_build(key, report)
    for item in ("W1", "W2"):
        journey.record_start(key, item, home, "shipwright/%s-%s" % (key, item), "cb")
        monkeypatch.setattr(journey, "done_gate", lambda k, i, prog, root=None: {"passed": 1 if verified else 0, "unverified": 0 if verified else 1,
                                                                                 "criteria": 1, "stack": "s", "branch": "b", "started_at": 0, "verified": verified})
        sw.surface_cmd(["surface", "done", key, item])
    rep = tmp_path / "e2e.md"
    rep.write_text("AC1 unverified: no stack here")
    nowhere = tmp_path / "start"
    nowhere.mkdir(exist_ok=True)
    return rep, nowhere


def test_the_whole_ticket_is_not_called_checked_on_an_address_that_is_not_a_running_stack(tmp_path, monkeypatch):
    """PD-135675 (2026-11-27): the run recorded the check on a dev server's address (localhost:44330) and the CLI printed "the whole ticket was
    checked ... the work is complete" while the report said every criterion was unverified."""
    rep, _ = _all_done(monkeypatch, tmp_path)
    monkeypatch.setattr(sw, "running_stacks", lambda k, *a, **kw: [{"name": "sw-s", "url": "https://localhost:44340", "running": True, "http": 200}])
    for argv, why in ((["--env", "http://localhost:44330", "--result", "verified"], "running local stack"),
                      (["--env", "https://localhost:44340"], "--result verified|unverified")):
        try:
            sw.surface_cmd(["surface", "verify", "NEW-1", "--file", str(rep)] + argv)
            raise AssertionError("accepted %s" % argv)
        except ValueError as e:
            assert why in str(e), str(e)


def test_a_check_that_could_not_run_is_recorded_unverified_and_lets_the_run_end(tmp_path, monkeypatch):
    """The Stop hook kept demanding the whole-ticket check after the run said no stack could run (PD-135675): an honest unverified result ends it."""
    rep, nowhere = _all_done(monkeypatch, tmp_path)
    monkeypatch.setattr(sw, "running_stacks", lambda k, *a, **kw: [])
    assert "whole-ticket check is left" in finish_gate.decide({"session_id": "S5", "cwd": str(nowhere)})["reason"]
    try:
        sw.surface_cmd(["surface", "verify", "NEW-1", "--file", str(rep), "--result", "unverified", "--reason", "no stack"])
        raise AssertionError("an unverified check with no allowed reason was recorded")
    except ValueError as e:
        assert "needs-person-sign-in:" in str(e)
    out = sw.surface_cmd(["surface", "verify", "NEW-1", "--file", str(rep), "--result", "unverified",
                          "--reason", "ENV: no local stack runs on this machine (stack ls is empty)"])
    assert "NOT verified" in out and "complete" not in out
    assert finish_gate.decide({"session_id": "S5", "cwd": str(nowhere)}) is None
    prog = json.loads((Path(sw.home()) / "surfaces" / "NEW-1.progress.json").read_text())
    assert prog["final_check"]["verified"] is False


def test_items_that_passed_nothing_on_the_stack_never_make_the_ticket_verified(tmp_path, monkeypatch):
    rep, _ = _all_done(monkeypatch, tmp_path, verified=False)
    monkeypatch.setattr(sw, "running_stacks", lambda k, *a, **kw: [{"name": "sw-s", "url": "https://localhost:44340", "running": True, "http": 200}])
    try:
        sw.surface_cmd(["surface", "verify", "NEW-1", "--file", str(rep), "--env", "https://localhost:44340", "--result", "verified"])
        raise AssertionError("verified with no item checked on the stack")
    except ValueError as e:
        assert "no item passed a criterion on the stack" in str(e)


def test_the_session_waits_while_the_questions_are_with_the_person(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _breakdown(home, key="NEW-8")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S8")
    sw.surface_cmd(["surface", "review", "NEW-8", "--verdict", "pass", "--file", str(report)])
    sw.surface_cmd(["surface", "question", "NEW-8", "--class", "product", "--question", "Coaching first?", "--default", "yes", "--evidence", "e"])
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    assert "ask open NEW-8" in finish_gate.decide({"session_id": "S8", "cwd": str(nowhere)})["reason"]
    journey.ask_open("NEW-8")
    assert finish_gate.decide({"session_id": "S8", "cwd": str(nowhere)}) is None             # asked: it waits for the answers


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
    _ready_to_build("PD-7", report)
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


def test_a_stuck_item_lets_the_run_go_on_but_a_new_decision_is_not_asked_mid_run(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _wide_breakdown(home)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S4")
    _ready_to_build("NEW-2", report)
    _finish(monkeypatch, "NEW-2", "W1")
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    why = finish_gate.decide({"session_id": "S4", "cwd": str(nowhere)})["reason"]
    assert "3 item(s) ready" in why and "W2, W3, W4" in why and "no session limit" in why
    try:
        sw.surface_cmd(["surface", "block", "NEW-2", "W2", "--class", "auth", "--reason", "issuing a per-user token is an auth decision",
                        "--why-not-off", "the token issuer runs on every connect today; no switch can hold it off"])
        raise AssertionError("a decision was asked after the question round")
    except ValueError as e:
        assert "batch is closed" in str(e)
    out = sw.surface_cmd(["surface", "block", "NEW-2", "W2", "--class", "stuck", "--reason", "the token issuer does not build on this machine",
                          "--attempts", "ran dotnet build three ways and the NuGet restore fails each time with 401"])
    assert "W2 blocked (stuck)" in out and "ready now: W3, W4" in out
    _finish(monkeypatch, "NEW-2", "W3")
    _finish(monkeypatch, "NEW-2", "W4")
    assert finish_gate.decide({"session_id": "S4", "cwd": str(nowhere)}) is None                 # W2 stuck, W5 waits on it: the run may end
    assert "blocked: W2 (stuck)" in sw.surface_cmd(["surface", "next", "NEW-2"])


def test_a_local_only_item_ends_with_task_done_and_the_stack(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _breakdown(home, key="NEW-3")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S5")
    monkeypatch.setenv("SHIPWRIGHT_LOCAL_ONLY", "1")
    _ready_to_build("NEW-3", report)
    nxt = sw.surface_cmd(["surface", "next", "NEW-3"])
    assert "no PR and no ticket key needed" in nxt and "task done" in nxt and "stack use" in nxt
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    assert "no PR and no ticket key needed" in finish_gate.decide({"session_id": "S5", "cwd": str(nowhere)})["reason"]


def test_the_hold_repeats_while_items_keep_finishing_and_never_loops(tmp_path, monkeypatch):
    home = Path(sw.home())
    report = _wide_breakdown(home, key="NEW-4")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S6")
    _ready_to_build("NEW-4", report)
    nowhere = tmp_path / "start"
    nowhere.mkdir()
    first = finish_gate.decide({"session_id": "S6", "cwd": str(nowhere)})
    assert first and "no session limit" in first["reason"]
    assert finish_gate.decide({"session_id": "S6", "cwd": str(nowhere), "stop_hook_active": True}) is None   # nothing moved since: let go
    _finish(monkeypatch, "NEW-4", "W1")                                                                     # progress
    again = finish_gate.decide({"session_id": "S6", "cwd": str(nowhere), "stop_hook_active": True})
    assert again and "W2, W3, W4" in again["reason"]
    assert finish_gate.decide({"session_id": "S6", "cwd": str(nowhere), "stop_hook_active": True}) is None


def test_an_item_is_done_only_when_its_task_is_done_and_it_ran_on_the_stack(tmp_path, monkeypatch):
    home = Path(sw.home())
    _breakdown(home, key="NEW-5")
    prog = {"done": []}
    try:
        journey.done_gate("NEW-5", "W1", prog)
        raise AssertionError("an item that never started was done")
    except ValueError as e:
        assert "never started" in str(e)
    wt = tmp_path / "wt5"
    (wt / ".shipwright").mkdir(parents=True)
    t = ts.new_task("NEW-5", "feature", [], {}, False, "api")
    t.update({"item": "W1", "local_env": True, "playbook": "cb", "criteria": {"text": "AC1: x", "approved_by": "breakdown review"}})
    ts.save(wt, t)
    prog = {"done": [], "items": {"W1": {"worktree": str(wt), "branch": "shipwright/NEW-5-W1", "repo": "cb"}}}
    try:
        journey.done_gate("NEW-5", "W1", prog)
        raise AssertionError("an item whose task is not done was done")
    except ValueError as e:
        assert "is not finished" in str(e)
    monkeypatch.setattr(ts, "unmet", lambda t: [])
    try:
        journey.done_gate("NEW-5", "W1", prog)
        raise AssertionError("an item that never ran on the stack was done")
    except ValueError as e:
        assert "not run on the local stack" in str(e)
    t["access"] = {"env": "https://localhost:44340", "profile": "local-stack:sw-1"}
    t["criteria_checks"] = {"1": {"result": "pass", "env": "http://localhost:8040", "evidence": "r.json"}}
    ts.save(wt, t)
    assert journey.done_gate("NEW-5", "W1", prog)["passed"] == 1


def test_the_skills_describe_the_question_round_and_the_journey():
    ship = (ROOT / "plugins" / "shipwright" / "skills" / "ship" / "SKILL.md").read_text()
    assert "shipwright ask open" in ship and "surface done" in ship and "stack use" in ship
