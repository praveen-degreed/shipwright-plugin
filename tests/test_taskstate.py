import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "plugins" / "shipwright" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import taskstate as ts  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location("hook_" + name, SCRIPTS / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))


def make_task(tmp_path):
    root = tmp_path / "wt"
    root.mkdir()
    t = ts.new_task("PD-1", "feature", [], {})
    ts.save(root, t)
    return root, t


def test_save_keeps_the_previous_good_state_as_bak(tmp_path):
    root, t = make_task(tmp_path)
    t["scope"] = ["a/*"]
    ts.save(root, t)
    assert json.loads((root / ts.FILE).read_text())["scope"] == ["a/*"]
    assert json.loads((root / ts.FILE).with_name("task.json.bak").read_text())["scope"] == []
    assert not list((root / ".shipwright").glob("*.tmp"))


def test_a_crash_during_the_write_leaves_the_old_file_whole(tmp_path, monkeypatch):
    root, t = make_task(tmp_path)
    before = (root / ts.FILE).read_text()
    t["scope"] = ["x/*"]
    monkeypatch.setattr(os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        ts.save(root, t)
    monkeypatch.undo()
    assert (root / ts.FILE).read_text() == before and not list((root / ".shipwright").glob("*.tmp"))
    assert ts.find_task(root)[1]["scope"] == []


def test_a_corrupt_state_raises_and_names_the_backup_and_is_not_copied_over_it(tmp_path):
    root, t = make_task(tmp_path)
    ts.save(root, t)                                                  # now a .bak exists
    (root / ts.FILE).write_text('{"ticket": "PD-1", "sco')           # a half-written file
    with pytest.raises(ts.TaskStateError) as e:
        ts.find_task(root)
    assert "task.json.bak" in str(e.value) and "cp " in str(e.value)
    good = (root / ts.FILE).with_name("task.json.bak").read_text()
    ts.save(root, t)                                                  # saving again must not turn the bad file into the backup
    assert (root / ts.FILE).with_name("task.json.bak").read_text() == good
    assert ts.find_task(tmp_path / "nowhere") == (None, None)         # no task is still not an error


def test_no_update_is_lost_between_parallel_commands(tmp_path):
    root, t = make_task(tmp_path)
    t["counter"] = 0
    ts.save(root, t)
    code = ("import sys; sys.path.insert(0, %r); import taskstate as ts; from pathlib import Path\n"
            "root = Path(%r)\n"
            "for _ in range(25):\n"
            "    with ts.locked(root):\n"
            "        r, t = ts.find_task(root); t['counter'] += 1; ts.save(r, t)\n") % (str(SCRIPTS), str(root))
    procs = [subprocess.Popen([sys.executable, "-c", code], env=dict(os.environ)) for _ in range(4)]
    assert [p.wait(timeout=120) for p in procs] == [0, 0, 0, 0]
    assert ts.find_task(root)[1]["counter"] == 100


def test_every_hook_warns_about_a_corrupt_state_instead_of_going_quiet(tmp_path):
    root, t = make_task(tmp_path)
    (root / ts.FILE).write_text("{ nope")
    ev = {"cwd": str(root), "session_id": "s"}
    msgs = []
    out = load("session_start").decide(dict(ev))
    msgs.append(out["hookSpecificOutput"]["additionalContext"])
    out = load("prompt_hint").decide(dict(ev, prompt="hello"))
    msgs.append(out["hookSpecificOutput"]["additionalContext"])
    out = load("post_task").decide(dict(ev, tool_input={"command": "shipwright task show"}))
    msgs.append(out["hookSpecificOutput"]["additionalContext"])
    out = load("scope").decide(dict(ev, tool_name="Write", tool_input={"file_path": str(root / "a.py")}))
    msgs.append(out["hookSpecificOutput"]["additionalContext"])
    fin = load("finish_gate").decide(dict(ev))
    assert fin["decision"] == "block"
    msgs.append(fin["reason"])
    for m in msgs:
        assert "cannot be read" in m and "NOT being enforced" in m


def test_the_guard_hook_warns_and_does_not_block(tmp_path):
    root, t = make_task(tmp_path)
    (root / ts.FILE).write_text("{ nope")
    r = subprocess.run([sys.executable, str(SCRIPTS / "guard.py")], input=json.dumps({"cwd": str(root), "tool_name": "Read", "tool_input": {"file_path": str(root / "a.py")}}),
                       capture_output=True, text=True)
    out = json.loads(r.stdout)
    assert r.returncode == 0 and "NOT being enforced" in out["hookSpecificOutput"]["additionalContext"] and "permissionDecision" not in out["hookSpecificOutput"]


def test_the_cli_says_so_instead_of_pretending_there_is_no_task(tmp_path):
    root, t = make_task(tmp_path)
    (root / ts.FILE).write_text("{ nope")
    r = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "task", "show"], cwd=root, capture_output=True, text=True, env=dict(os.environ))
    assert r.returncode != 0 and "cannot be read" in (r.stderr + r.stdout) and "no task here" not in (r.stderr + r.stdout)
