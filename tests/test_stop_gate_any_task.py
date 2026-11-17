"""The Stop hook gates a delivery in progress even when the session's working directory is not the worktree."""
import importlib.util
import sys
import time
from pathlib import Path

PLUG = Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "scripts"


def load(name):
    sys.path.insert(0, str(PLUG))
    sp = importlib.util.spec_from_file_location(name, PLUG / (name + ".py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    ts, fg = load("taskstate"), load("finish_gate")
    wt = tmp_path / "worktree"
    wt.mkdir()
    t = ts.new_task("PD-7", "feature", [], {})
    ts.save(wt, t)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    return ts, fg, wt, t, elsewhere


def test_blocks_from_another_directory_while_the_task_is_unfinished(tmp_path, monkeypatch):
    ts, fg, wt, t, elsewhere = setup(tmp_path, monkeypatch)
    out = fg.decide({"cwd": str(elsewhere)})
    assert out and out["decision"] == "block" and "PD-7" in out["reason"]


def test_the_loop_guard_and_old_or_finished_tasks_do_not_block(tmp_path, monkeypatch):
    ts, fg, wt, t, elsewhere = setup(tmp_path, monkeypatch)
    assert fg.decide({"cwd": str(elsewhere), "stop_hook_active": True}) is None
    assert fg.recent_task(now=time.time() + 3600) == (None, None)   # untouched for an hour: not this session's work
    t["status"] = "done"
    ts.save(wt, t)
    assert fg.decide({"cwd": str(elsewhere)}) is None


def test_a_genuine_stop_is_allowed(tmp_path, monkeypatch):
    ts, fg, wt, t, elsewhere = setup(tmp_path, monkeypatch)
    t.setdefault("need_human", []).append({"class": "stuck", "question": "q", "default": "d", "status": "open"})
    ts.save(wt, t)
    assert fg.decide({"cwd": str(elsewhere)}) is None


def test_only_the_sessions_that_worked_the_task_are_held(tmp_path, monkeypatch):
    """PD-138497: the task-level hold caught a watcher session that never touched the task."""
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-run")
    ts, fg, wt, t, elsewhere = setup(tmp_path, monkeypatch)
    assert fg.decide({"cwd": str(elsewhere), "session_id": "sess-watcher"}) is None
    out = fg.decide({"cwd": str(elsewhere), "session_id": "sess-run"})
    assert out and out["decision"] == "block" and "PD-7" in out["reason"]
