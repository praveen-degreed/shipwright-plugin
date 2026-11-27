import subprocess
import sys

import pytest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))
import integrity  # noqa: E402
import sw  # noqa: E402
import taskstate  # noqa: E402


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *a], capture_output=True, text=True, check=True)


def make(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_a.py").write_text("def test_a():\n    assert f(1) == 1\n    assert f(2) == 2\n")
    (repo / "tests" / "test_b.py").write_text("def test_b():\n    assert g() is True\n")
    (repo / "jest.config.js").write_text("module.exports = { coverageThreshold: { global: { branches: 80, lines: 85 } } };\n")
    git(repo, "add", "."), git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "work")
    return repo


def test_a_clean_change_and_added_tests_pass(tmp_path):
    repo = make(tmp_path)
    (repo / "tests" / "test_a.py").write_text("def test_a():\n    assert f(1) == 1\n    assert f(2) == 2\n    assert f(3) == 3\n")
    (repo / "tests" / "test_new.py").write_text("def test_n():\n    assert h()\n")
    git(repo, "add", "."), git(repo, "commit", "-q", "-m", "more tests")
    assert integrity.check(repo, "main") == []


def test_removing_an_assertion_fails_even_when_committed(tmp_path):
    repo = make(tmp_path)
    (repo / "tests" / "test_a.py").write_text("def test_a():\n    assert f(1) == 1\n")
    git(repo, "commit", "-qam", "tidy")
    f = integrity.check(repo, "main")
    assert len(f) == 1 and "test_a.py" in f[0] and "1 assertion(s) removed, 0 added" in f[0]


def test_replacing_an_assertion_with_another_is_not_a_removal(tmp_path):
    repo = make(tmp_path)
    (repo / "tests" / "test_a.py").write_text("def test_a():\n    assert f(1) == 1\n    assert f(2) == 3\n")
    assert integrity.check(repo, "main") == []                                           # unstaged and net neutral


def test_adding_a_skip_marker_fails(tmp_path):
    repo = make(tmp_path)
    (repo / "tests" / "test_b.py").write_text("import pytest\n\n@pytest.mark.skip(reason='flaky')\ndef test_b():\n    assert g() is True\n")
    git(repo, "add", ".")
    f = integrity.check(repo, "main")
    assert any("skip marker added" in x for x in f)
    assert any("xit(" in x or "skip marker" in x for x in integrity.analyze("+++ b/a.spec.ts\n+  xit('x', () => {});\n", ""))


def test_a_new_eval_that_skips_without_keys_is_not_a_weaker_test(tmp_path):
    """PD-135675 (2026-11-27): W4, W6, W8 and W9 each needed a waiver for a new eval that skips when no model keys are set."""
    repo = make(tmp_path)
    (repo / "tests" / "test_eval_new.py").write_text("import os, pytest\n\ndef test_e():\n    if not os.getenv('KEY'):\n        pytest.skip('no keys')\n    assert run()\n")
    (repo / "tests" / "test_a.py").write_text("import os, pytest\n\n@pytest.mark.skipif(not os.getenv('KEY'), reason='no keys')\ndef test_live():\n    assert f(9)\n\n"
                                              "def test_a():\n    assert f(1) == 1\n    assert f(2) == 2\n\ndef test_c():\n    if not os.getenv('KEY'):\n        pytest.skip('no keys')\n    assert f(3)\n")
    git(repo, "add", ".")
    assert integrity.check(repo, "main") == []
    (repo / "tests" / "test_a.py").write_text("import pytest\n\ndef test_a():\n    pytest.skip('later')\n    assert f(1) == 1\n    assert f(2) == 2\n")
    git(repo, "add", ".")
    assert any("skip marker added" in x for x in integrity.check(repo, "main"))   # an existing test switched off still fails


def test_deleting_a_test_file_fails_but_a_rename_does_not(tmp_path):
    repo = make(tmp_path)
    git(repo, "mv", "tests/test_b.py", "tests/test_c.py")
    assert integrity.check(repo, "main") == []
    git(repo, "rm", "-q", "tests/test_a.py")
    f = integrity.check(repo, "main")
    assert any("test_a.py: test file deleted" in x for x in f)


def test_lowering_or_removing_a_coverage_threshold_fails(tmp_path):
    repo = make(tmp_path)
    (repo / "jest.config.js").write_text("module.exports = { coverageThreshold: { global: { branches: 60, lines: 85 } } };\n")
    f = integrity.check(repo, "main")
    assert any("branches" in x and "lowered from 80 to 60" in x for x in f)
    (repo / "jest.config.js").write_text("module.exports = { coverageThreshold: { global: { branches: 90, lines: 85 } } };\n")
    assert integrity.check(repo, "main") == []                                            # raising it is fine


def test_an_unreadable_base_fails_closed(tmp_path):
    repo = make(tmp_path)
    f = integrity.check(repo, "origin/nope")
    assert len(f) == 1 and "cannot be resolved" in f[0]


def _task(tmp_path, monkeypatch):
    repo = make(tmp_path)
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(sw, "playbook_for", lambda d: {"repo": "demo", "base_branch": "main", "gates": [{"name": "ok", "cmd": "true"}]})
    monkeypatch.chdir(repo)
    assert sw._task_cmd(["task", "init", "PD-77", "--kind", "feature"]) == 0
    return repo


def test_task_gates_runs_integrity_and_an_override_is_recorded_and_listed(tmp_path, monkeypatch, capsys):
    repo = _task(tmp_path, monkeypatch)
    (repo / "tests" / "test_a.py").write_text("def test_a():\n    assert f(1) == 1\n")
    capsys.readouterr()
    sw._task_cmd(["task", "gates"])
    out = capsys.readouterr().out
    assert "integrity: FAIL" in out and "assertion(s) removed" in out and "--allow-weaker-tests" in out
    t = taskstate.find_task(repo)[1]
    assert t["gates"]["integrity"]["exit"] == 1 and "integrity" in t["required_gates"]
    with pytest.raises(ValueError, match="--reason"):
        sw._task_cmd(["task", "integrity", "--allow-weaker-tests"])                          # no reason: refused
    assert "integrity_override" not in taskstate.find_task(repo)[1]
    assert sw._task_cmd(["task", "integrity", "--allow-weaker-tests", "--reason", "the endpoint was removed by the ticket"]) == 0
    capsys.readouterr()
    sw._task_cmd(["task", "gates"])
    assert "integrity: pass (overridden)" in capsys.readouterr().out
    t = taskstate.find_task(repo)[1]
    assert t["gates"]["integrity"]["exit"] == 0
    body = sw.pr_body(t)
    assert "Tests made weaker on purpose" in body and "the endpoint was removed by the ticket" in body and "assertion(s) removed" in body


def test_a_new_test_file_under_a_folder_starting_with_b_is_still_new():
    diff = "--- /dev/null\n+++ b/backend/tests/test_new.py\n+import pytest\n+pytest.skip('no keys', allow_module_level=True)\n"
    assert integrity.analyze(diff, "A\tbackend/tests/test_new.py\n") == []
