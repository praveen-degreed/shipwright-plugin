"""A gate that fails only on tests that also fail on the base branch passes with a note; a new failure still blocks."""
import importlib.util
import subprocess
import sys
from pathlib import Path

PLUG = Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "scripts"


def load(name):
    sys.path.insert(0, str(PLUG))
    sp = importlib.util.spec_from_file_location(name, PLUG / (name + ".py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def git(root, *a):
    subprocess.run(["git", "-C", str(root), "-c", "user.email=t@t", "-c", "user.name=t", *a], check=True, capture_output=True)


def repo(tmp_path, branch_test):
    r = tmp_path / "r"
    (r / "tests").mkdir(parents=True)
    (r / "tests" / "test_a.py").write_text("def test_old_red():\n    assert False\n\n\ndef test_ok():\n    assert True\n")
    git(r, "init", "-q", "-b", "main")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "base")
    git(r, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(r, "checkout", "-q", "-b", "work")
    (r / "tests" / "test_b.py").write_text(branch_test)
    return r


def run_gate(sw, r):
    cmd = "%s -m pytest -q -p no:cacheprovider tests/test_a.py tests/test_b.py" % sys.executable
    p = subprocess.run(cmd, shell=True, cwd=r, capture_output=True, text=True)
    return cmd, p, sw.baseline_check(r, "origin/main", cmd, p.stdout + p.stderr, dict(__import__("os").environ))


def test_only_pre_existing_failures_pass_with_a_baseline_note(tmp_path):
    sw, ts = load("sw"), load("taskstate")
    r = repo(tmp_path, "def test_new():\n    assert True\n")
    cmd, p, bl = run_gate(sw, r)
    assert p.returncode != 0 and bl and bl["ok"] and bl["also_failing_on_base"] == ["tests/test_a.py::test_old_red"]
    assert ts.gate_ok({"exit": 1, "baseline": bl}) and not ts.gate_ok({"exit": 1})


def test_a_new_failure_still_blocks(tmp_path):
    sw, ts = load("sw"), load("taskstate")
    r = repo(tmp_path, "def test_new_red():\n    assert False\n")
    cmd, p, bl = run_gate(sw, r)
    assert bl and not bl["ok"] and "tests/test_b.py::test_new_red" in bl["failures"]
    assert not ts.gate_ok({"exit": 1, "baseline": bl})


def test_not_applicable_without_pytest_failures(tmp_path):
    sw = load("sw")
    assert sw.baseline_check(tmp_path, "origin/main", "make test", "boom", {}) is None
    assert sw.baseline_check(tmp_path, "origin/main", "pytest -q", "no failed lines here", {}) is None


def test_pr_body_handoff_and_evidence_show_a_baseline_gate_as_a_pass_with_a_note():
    sw, ts = load("sw"), load("taskstate")
    t = ts.new_task("PD-1", "bug", [], {})
    t["gates"] = {"unit-tests": {"cmd": "pytest", "exit": 1, "baseline": {"ok": True, "base": "origin/main", "failures": ["a::b"], "also_failing_on_base": ["a::b"]}},
                  "conformance": {"cmd": "x", "exit": 1}}
    assert "unit-tests pass (baseline: 1 pre-existing failure(s)" in sw.evidence_block(t, "abc1234") or "unit-tests: pass (baseline" in sw.evidence_block(t, "abc1234")
    assert "conformance FAIL" in sw.evidence_block(t, "abc1234") or "conformance: FAIL" in sw.evidence_block(t, "abc1234")
    assert "pass (baseline" in sw.pr_body(t) and "conformance: FAIL" in sw.pr_body(t)
    assert "pass (baseline" in sw.final_handoff(t, "2026-11-15")
