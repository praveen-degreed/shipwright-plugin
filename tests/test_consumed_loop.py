"""0.21.10: item 11 for a batch item that consumes what another item serves (PD-139821, 2026-12-01: the front-end item could not turn item 3's
loop green, since the loop fed the validator a field limit as main's backend serves it, without the flag the backend item adds)."""
import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "shipwright" / "scripts"))
import batch  # noqa: E402
import checklist as cl  # noqa: E402

# The consumer reads the file `limit.py` from the checkout in SRC, else the one on main (here: next to the loop).
LOOP = """import os, pathlib, sys
src = pathlib.Path(os.environ.get("SRC", str(pathlib.Path(__file__).parent / "main")))
ns = {}
exec((src / "limit.py").read_text(), ns)
limit = {"max": 2}
if ns["count"]("\\U0001F600\\U0001F600", limit) > limit["max"]:
    print("BUG: counted twice")
    sys.exit(1)
"""
MAIN = "def count(v, limit):\n    return len(v.encode('utf-16-le')) // 2\n"
FIXED = "def count(v, limit):\n    return len(v) if limit.get('countsCodePoints') else len(v.encode('utf-16-le')) // 2\n"


def _git(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True)


def _repo(path, first, second):
    path.mkdir()
    _git(path, "init", "-q")
    _git(path, "config", "user.email", "t@t")
    _git(path, "config", "user.name", "t")
    (path / "limit.py").write_text(first)
    _git(path, "add", "-A")
    _git(path, "commit", "-qm", "main")
    _git(path, "update-ref", "refs/remotes/origin/main", "HEAD")
    (path / "limit.py").write_text(second)
    _git(path, "commit", "-qam", "change")
    return str(path)


@pytest.fixture
def case(tmp_path, monkeypatch):
    loop_dir = tmp_path / "loop"
    (loop_dir / "main").mkdir(parents=True)
    (loop_dir / "main" / "limit.py").write_text(MAIN)
    loop = loop_dir / "red.py"
    loop.write_text(LOOP)
    consumer = _repo(tmp_path / "consumer", MAIN, FIXED)
    producer = _repo(tmp_path / "producer", "x = 1\n", "x = 1\nSERVED = {'countsCodePoints': True}\n")
    cmd = "%s %s" % (sys.executable, loop)
    s = {"ticket": "PD-2", "items": [{"id": 3, "status": "done", "evidence": [
        {"kind": "run", "cmd": cmd, "expect": "fail", "ok": True, "cwd": str(loop_dir), "symptom": "BUG: counted twice",
         "files": {str(loop): hashlib.sha256(loop.read_bytes()).hexdigest()}}]}]}
    monkeypatch.setattr(batch, "batch_of", lambda k: {"design": {"ticket_item": {"PD-2": "W2"}, "depends_on": {"W2": ["W1"]}, "owner": {"W1": "PD-1", "W2": "PD-2"}}})
    monkeypatch.setattr(batch, "_built", lambda k: True)
    monkeypatch.setattr(cl, "load", lambda k: {"owner": k})
    monkeypatch.setattr(cl, "worktree", lambda st: producer if st.get("owner") == "PD-1" else consumer)
    return s


def _args(new='limit = {"max": 2, "countsCodePoints": True}', pid="W1"):
    return ["--consumes", pid, "--edit", 'limit = {"max": 2}', "--with", new, "--source-env", "SRC"]


def test_the_loop_with_what_the_producer_serves_proves_the_consumer(case):
    e = cl.check_consumed("PD-2", case, _args(), 60)
    assert e["ok"], e.get("why")
    assert [r["expect"] for r in e["runs3"]] == ["fail", "pass", "fail"]


def test_part_of_the_symptom_already_gone_on_the_fix_still_counts_as_red(case, tmp_path):
    loop = Path(case["items"][0]["evidence"][0]["cmd"].split()[1])
    text = loop.read_text().replace('print("BUG: counted twice")', 'print("BUG: counted twice" if "SRC" not in os.environ else "BUG: still flagged")')
    loop.write_text(text)
    case["items"][0]["evidence"][0]["files"] = {str(loop): hashlib.sha256(loop.read_bytes()).hexdigest()}
    e = cl.check_consumed("PD-2", case, _args(), 60)
    assert e["ok"], e.get("why")


def test_a_rejected_check_can_be_journalled(case):
    e = cl.check_consumed("PD-2", case, _args(pid="W3"), 60)
    assert not e["ok"] and cl._brief(e)


def test_a_substitution_may_add_only_what_the_producer_serves(case):
    e = cl.check_consumed("PD-2", case, _args('limit = {"max": 200}'), 60)
    assert not e["ok"] and "adds no name" in e["why"]
    e = cl.check_consumed("PD-2", case, _args('limit = {"max": 2, "skipCheck": True}'), 60)
    assert not e["ok"] and "skipCheck" in e["why"]


def test_only_a_built_dependency_is_consumed(case, monkeypatch):
    assert "does not depend on W3" in cl.check_consumed("PD-2", case, _args(pid="W3"), 60)["why"]
    monkeypatch.setattr(batch, "_built", lambda k: False)
    assert "not built yet" in cl.check_consumed("PD-2", case, _args(), 60)["why"]
