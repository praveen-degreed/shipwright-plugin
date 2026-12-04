"""Proof the agent cannot fake: the holes the 2026-11-18 audit found , and two flaws of the PD-138652 rerun.

- `task gates` exited 0 with a red gate, so bug item 12 closed on `--run "shipwright task gates" --expect pass` whatever the gates said.
- The guard protected `.shipwright/task.json` only: the checklist that holds the evidence could be edited by hand or by inline code.
- Item 3 accepted any red run outside a git checkout: `echo SYMPTOM; exit 1` closed it.
- Item 11 accepted any two passing commands, not the test and the loop that went red.
- The checklist and the task named the same ask classes differently (personal-data/production against privacy/prod).
- PD-138652 rerun: a cite read the person's checkout (another branch) instead of origin/main; the scope hook took macOS `sed -i ''` apart wrongly."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402
import guard  # noqa: E402
import scope  # noqa: E402
from test_checklist import close_until, git, repo, state, step  # noqa: E402,F401
from test_sw import SCRIPT  # noqa: E402


def _edit(path, tool="Edit"):
    return guard.decide({"tool_name": tool, "tool_input": {"file_path": path}, "cwd": "/w"})


def _task(tmp_path, *a):
    return subprocess.run([sys.executable, str(SCRIPT), "task", *a], cwd=tmp_path, capture_output=True, text=True)


def test_task_gates_exits_non_zero_when_a_required_gate_fails(tmp_path):
    assert _task(tmp_path, "init", "PD-9", "--kind", "bug", "--gate", "unit=false").returncode == 0
    r = _task(tmp_path, "gates")
    assert r.returncode == 1 and "unit: FAIL" in r.stdout and "gates failed: unit" in r.stderr


def test_task_gates_exits_zero_when_every_gate_passes(tmp_path):
    _task(tmp_path, "init", "PD-9", "--kind", "bug", "--gate", "unit=true")
    assert _task(tmp_path, "gates").returncode == 0


def test_the_guard_refuses_hand_edits_of_every_shipwright_record():
    for path in ("/w/.shipwright/task.json", "/home/u/.shipwright/tasks/PD-1/checklist.json", "/home/u/.shipwright/tasks/PD-1/state.json",
                 "/home/u/.shipwright/tasks/PD-1/checklist.bug.20261118.json", "/home/u/.shipwright/telemetry/events-2026-11.jsonl"):
        assert "written by the shipwright CLI only" in (_edit(path) or ""), path
    for path in ("/home/u/.shipwright/tasks/PD-1/scratchpad.md", "/w/.shipwright/handoff.md", "/w/package.json", "/w/src/launch_state.json"):
        assert _edit(path) is None, path
    assert _edit("/home/u/.shipwright/tasks/PD-1/checklist.json", "Write") and _edit("/x/checklist.json", "Read") is None


def test_the_guard_refuses_shell_and_inline_writes_to_the_records(tmp_path):
    cwd = str(tmp_path)
    assert guard.check_command("echo '{}' > ~/.shipwright/tasks/PD-1/checklist.json", cwd)
    assert guard.check_command("cp /tmp/x.json ~/.shipwright/tasks/PD-1/checklist.json", cwd)
    code = "python3 -c \"import json; p='checklist.json'; d=json.load(open(p)); d['items'][2]['status']='done'; json.dump(d, open(p,'w'))\""
    assert "inline code" in (guard.check_command(code, cwd) or "")
    assert guard.check_command("python3 -c \"import json; print(json.load(open('checklist.json'))['kind'])\"", cwd) is None   # reading is fine


def test_a_red_run_outside_git_that_drives_nothing_is_not_a_measure_of_main(tmp_path):
    e = {"kind": "run", "cmd": "echo 'AssertionError: switch enabled'; exit 1", "cwd": str(tmp_path), "expect": "fail"}
    assert "drives nothing" in cl.off_main(e)
    e["cmd"] = "curl -s https://staging.example.test/api/quiz | grep -q enabled && exit 1"
    assert cl.off_main(e) == ""
    script = tmp_path / "red.sh"
    script.write_text("npx jest libs/quiz -t PD-1\n")
    e["cmd"] = "bash red.sh"
    assert cl.off_main(e) == ""                                    # the script it runs drives a test runner


def test_a_loop_that_sets_its_own_folder_is_refused(tmp_path):
    (tmp_path / "red.sh").write_text("cd /Users/x/Degreed/fe-workspace-base && npx jest libs/quiz -t PD-1\n")
    e = {"kind": "run", "cmd": "bash red.sh", "cwd": str(tmp_path), "expect": "fail"}
    assert "--cwd" in cl.off_main(e)
    e["cmd"] = "cd ~/Degreed/fe && npx jest x"
    assert "--cwd" in cl.off_main(e)


def test_item_11_must_rerun_the_commands_that_went_red(repo, tmp_path, capsys):
    red = close_until(11, repo, tmp_path)
    (repo / "a.py").write_text("def f():\n    return 2\n")
    assert step("done", "11", "PD-1", "--run", "true", "--expect", "pass", "--cwd", str(repo)) == 1     # refused evidence exits 1, the reason first
    out = capsys.readouterr().out
    first = next(l for l in out.splitlines() if l.startswith("REFUSED item 11"))
    assert "not a command that went red" in first
    step("done", "11", "PD-1", "--run", red, "--expect", "pass", "--cwd", str(repo))
    step("done", "11", "PD-1", "--run", red + " # the test", "--expect", "pass", "--cwd", str(repo))
    assert state()["items"][10]["status"] == "done"


def test_a_changed_test_file_is_not_the_same_loop(tmp_path):
    t = tmp_path / "q.spec.ts"
    t.write_text("it('PD-1', () => expect(1).toBe(2))")
    red = {"cmd": "npx jest q.spec.ts -t PD-1", "files": cl.named_files("npx jest q.spec.ts -t PD-1", str(tmp_path))}
    assert red["files"] and cl.repeats(dict(red), red)
    t.write_text("it('PD-1', () => expect(2).toBe(2))")           # the assertion was edited to pass
    green = {"cmd": red["cmd"], "files": cl.named_files(red["cmd"], str(tmp_path))}
    assert not cl.repeats(green, red)
    assert not cl.repeats({"cmd": "npx jest q.spec.ts -t other"}, red)


def test_one_list_of_ask_classes_with_both_spellings(repo, tmp_path):
    import taskstate
    assert cl.ask_class("personal-data") == "privacy" and cl.ask_class("production") == "prod"
    assert set(taskstate.ASK_CLASSES) <= set(cl.ASK_CLASSES)


def test_a_cite_before_the_worktree_reads_origin_main_not_the_checkout(repo):
    git(repo, "checkout", "-q", "-b", "someone/else")
    (repo / "a.py").write_text("def f():\n    return 99\n")       # the person's checkout is on another branch with other content
    ref = cl.cite_default_ref("a.py:2", str(repo))
    assert ref == "origin/main"
    assert cl.check_cite("a.py:2", "return 1", str(repo), ref)["ok"]
    assert not cl.check_cite("a.py:2", "return 1", str(repo))["ok"]  # the working file says 99
    assert cl.check_cite(str(repo / "a.py") + ":2", "return 1", "", "origin/main")["ok"]   # an absolute path is read inside its repo


def test_the_scope_hook_reads_macos_sed_in_place():
    assert scope.bash_write_paths("sed -i '' 's/return a > b/return b/' src/x.ts") == ["src/x.ts"]
    assert scope.bash_write_paths("sed -i '' -e 's/a/b/' $F") == ["$F"]
    assert scope.bash_write_paths("sed -i.bak 's/a/b/' y.py") == ["y.py"]


def test_telemetry_records_steps_rejections_and_gates_and_summarises_them(repo, tmp_path):
    import json
    import telemetry
    close_until(4, repo, tmp_path)
    assert step("need", "4", "PD-1", "--reason", "the red case has many inputs to cut") == 0
    step("done", "4", "PD-1", "--run", "echo nope; exit 1", "--expect", "fail", "--symptom", "nope", "--cwd", str(tmp_path))
    rows = telemetry.load(key="PD-1")
    ev = [r["event"] for r in rows]
    assert ev[0] == "checklist_started" and ev.count("step_closed") == 3 and "evidence_rejected" in ev and "step_planned_in" in ev
    rej = next(r for r in rows if r["event"] == "evidence_rejected")
    assert rej["item"] == 4 and rej["kind"] == "run" and "drives nothing" in rej["why"]
    s = telemetry.summary(rows)
    assert s["by_event"]["step_closed"] == 3 and s["most_rejected"][0][0] == "PD-1 item 4"
    _task(tmp_path, "init", "PD-1", "--kind", "bug", "--gate", "unit=false")
    _task(tmp_path, "gates")
    assert any(r["event"] == "gate_result" and r["gate"] == "unit" and r["pass"] is False for r in telemetry.load())
    assert "written by the shipwright CLI only" in (_edit(str(telemetry.path())) or "")   # the agent cannot write it
    assert json.loads(telemetry.path().read_text().splitlines()[0])["ts"].endswith("Z")


def test_session_usage_is_read_from_the_transcript(tmp_path):
    import json
    import telemetry
    t = tmp_path / "t.jsonl"
    t.write_text("\n".join(json.dumps(x) for x in [
        {"type": "user", "message": {"content": "hi"}},
        {"type": "assistant", "message": {"model": "claude-opus-5-5", "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100}}},
        {"type": "assistant", "message": {"model": "claude-opus-5-5", "usage": {"input_tokens": 3, "output_tokens": 7}}}]))
    u = telemetry.usage(str(t))
    assert u == {"turns": 2, "input_tokens": 13, "output_tokens": 12, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 100, "model": "claude-opus-5-5"}
    assert telemetry.usage(str(tmp_path / "missing")) == {}


def test_a_subagent_start_and_a_guard_denial_are_recorded(tmp_path, monkeypatch, capsys):
    import io
    import json
    import telemetry
    for ev in ({"tool_name": "Agent", "tool_input": {"subagent_type": "shipwright:implementer"}, "cwd": str(tmp_path)},
               {"tool_name": "Bash", "tool_input": {"command": "gh pr merge 12"}, "cwd": str(tmp_path)}):
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(ev)))
        guard.main()
    ev = {r["event"]: r for r in telemetry.load()}
    assert ev["subagent_start"]["type"] == "shipwright:implementer" and ev["guard_denied"]["tool"] == "Bash"
