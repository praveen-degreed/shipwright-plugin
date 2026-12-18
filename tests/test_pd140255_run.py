"""What the PD-140255 run (2026-12-04, session 710de111) showed the plugin got wrong, one behaviour per test."""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_sw import SCRIPT, _stack_env  # noqa: E402

STACK = Path(__file__).resolve().parents[1] / "plugins" / "shipwright" / "tools" / "local-stack" / "stack.py"


def _commit(work, g):
    (work / "b.txt").write_text("feature work")
    g("add", "-A")
    g("-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "the change")


def test_stack_up_passes_no_py_to_the_stack_tool(tmp_path, monkeypatch):
    sd, work, g = _stack_env(tmp_path, monkeypatch)
    _commit(work, g)
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), *a], cwd=work, capture_output=True, text=True, env=dict(os.environ))  # noqa: E731
    run("task", "init", "PD-1", "--kind", "feature")
    r = run("stack", "up", "--name", "pd-1", "--no-py")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "stack.log").read_text().splitlines()[0] == "up pd-1 --py shipwright/pd-1 --db dev --no-py"


def test_stack_up_refuses_a_flag_it_would_otherwise_drop(tmp_path, monkeypatch):
    sd, work, g = _stack_env(tmp_path, monkeypatch)
    _commit(work, g)
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), *a], cwd=work, capture_output=True, text=True, env=dict(os.environ))  # noqa: E731
    run("task", "init", "PD-1", "--kind", "feature")
    r = run("stack", "up", "--name", "pd-1", "--no-pyy")
    assert r.returncode == 1 and "does not take --no-pyy" in r.stderr
    assert not (tmp_path / "stack.log").exists()


def _load_stack(monkeypatch, tmp_path, have):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name in have:
        (bindir / name).write_text("#!/bin/sh\nexit 0\n")
        (bindir / name).chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))
    spec = importlib.util.spec_from_file_location("stack_under_test", STACK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "tool_env", lambda *a, **k: dict(os.environ, PATH=str(bindir)))
    return mod


def test_a_colima_machine_is_told_to_start_colima_and_up_starts_it(tmp_path, monkeypatch):
    mod = _load_stack(monkeypatch, tmp_path, ["docker", "colima"])
    assert mod.docker_runtime() == ("colima", ["colima", "start"])
    assert mod.docker_fix().startswith("colima start")
    started = []
    state = {"up": False}
    monkeypatch.setattr(mod, "docker_ok", lambda: state["up"])
    monkeypatch.setattr(mod, "say", lambda *_: None)

    def fake_run(cmd, **_):
        started.append(cmd)
        state["up"] = True
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    assert mod.ensure_docker(start=True) and started == [["colima", "start"]]


def test_no_engine_says_install_not_open_docker(tmp_path, monkeypatch):
    mod = _load_stack(monkeypatch, tmp_path, ["docker"])
    monkeypatch.setattr(mod.sys, "platform", "linux")
    assert mod.docker_runtime() == ("", [])
    assert "install a Docker engine" in mod.docker_fix() and "open -a Docker" not in mod.docker_fix()


def test_the_probe_is_not_ready_when_the_only_stack_is_held_and_docker_is_stopped(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "shipwright" / "scripts"))
    import checklist as cl
    av = {"free": [], "claimed": {"sw-main-check": "PD-139786"}, "docker": {"running": False, "runtime": "colima", "fix": "colima start"}}
    line = cl.stack_line(["Degreed", "degreed-coach-builder", "fe-workspace"], tmp_path, av)
    assert not line.startswith("ready")
    assert "sw-main-check (PD-139786)" in line and "starts colima first" in line and "colima start" in line
    none = cl.stack_line(["Degreed"], tmp_path, {"free": [], "claimed": {}, "docker": {"running": False, "runtime": "", "fix": "install a Docker engine"}})
    assert "has none" in none and "--no-py" in none
    assert cl.stack_line(["Degreed"], tmp_path, {"free": ["sw-1"]}).startswith("ready to use: sw-1")


def test_stack_availability_splits_free_from_held(tmp_path, monkeypatch):
    sd, work, g = _stack_env(tmp_path, monkeypatch)
    sys.path.insert(0, str(SCRIPT.parent))
    import json
    import sw
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    (home / "stack-claims.json").write_text(json.dumps({"pd-1": {"ticket": "PD-9"}}))
    av = sw.stack_availability("PD-1", find=lambda: sd)
    assert av["free"] == [] and av["claimed"] == {"pd-1": "PD-9"}
    assert sw.stack_availability("PD-9", find=lambda: sd)["free"] == ["pd-1"]


def _cl():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "shipwright" / "scripts"))
    import checklist
    return checklist


def test_a_red_that_is_a_compile_error_is_not_a_red_on_the_bug(tmp_path):
    cl = _cl()
    out = ("UserOrganizationOrchestratorTests.cs(3319,37): error CS1501: No overload for method 'ValidateAdminPreviewAccessAsync' takes 4 arguments")
    fake = lambda *a, **k: subprocess.CompletedProcess(a, 1, out, "")  # noqa: E731
    e = cl.check_run("dotnet test X.csproj --filter Y", "fail", str(tmp_path), run=fake, symptom="ValidateAdminPreviewAccessAsync")
    assert not e["ok"] and "did not build" in e["why"] and "caller that exists on main" in e["why"]
    assert_fail = "Expected result to be True, but found False. ValidateAdminPreviewAccessAsync denied an Update holder"
    good = lambda *a, **k: subprocess.CompletedProcess(a, 1, assert_fail, "")  # noqa: E731
    assert cl.check_run("dotnet test X.csproj --filter Y", "fail", str(tmp_path), run=good, symptom="denied an Update holder")["ok"]


def test_item_13_needs_the_repos_own_review_recorded(tmp_path):
    import json
    cl = _cl()
    wt = tmp_path / "wt"
    (wt / ".shipwright").mkdir(parents=True)
    task = {"ticket": "PD-1", "tier": "standard", "repo_review_skills": ["dg-maestro-review", "dg-wip-review"], "review": {"verdict": "pass"}}
    (wt / ".shipwright" / "task.json").write_text(json.dumps(task))
    s = {"items": [{"id": 9, "evidence": [{"kind": "worktree", "ok": True, "path": str(wt)}]}]}
    why = cl.repo_review_left(s)
    assert "dg-maestro-review or dg-wip-review" in why and "--repo-review NAME" in why
    task["review"]["repo_review"] = {"skill": "dg-maestro-review", "why": ""}
    (wt / ".shipwright" / "task.json").write_text(json.dumps(task))
    assert "findings are not recorded" in cl.repo_review_left(s)                  # run, but what it found is not said (2026-12-18)
    task["review"]["repo_review"] = {"skill": "dg-maestro-review", "why": "", "findings": "none found"}
    task["system_claims"] = {"checked": [], "none_why": "no text describes another system"}
    (wt / ".shipwright" / "task.json").write_text(json.dumps(task))
    assert cl.repo_review_left(s) == ""
    task["review"]["repo_review"] = {}
    task["repo_review_skills"] = []                     # a repo with no review skill of its own: nothing to wait for
    (wt / ".shipwright" / "task.json").write_text(json.dumps(task))
    assert cl.repo_review_left(s) == ""
