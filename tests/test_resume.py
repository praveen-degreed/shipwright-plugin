"""A run cut off by an API error is found on disk and resumed by the next session, and one that ended cleanly is not restarted."""
import importlib.util
import json
import os
import time
from pathlib import Path

PLUG = Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "scripts"


def load(name):
    import sys
    sys.path.insert(0, str(PLUG))
    sp = importlib.util.spec_from_file_location(name, PLUG / (name + ".py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def triage_run(home, key, age_s=60, status=None, sessions=()):
    d = home / "tasks" / key
    d.mkdir(parents=True)
    pad = d / "scratchpad.md"
    pad.write_text("# s\n- triage done\n- NEXT: wait for the decision, then task init\n")
    t = time.time() - age_s
    os.utime(pad, (t, t))
    if status or sessions:
        (d / "state.json").write_text(json.dumps({"ticket": key, "status": status or "active", "phase": "x", "updated": int(t), "sessions": list(sessions)}))


def test_a_triage_run_with_no_task_is_found_with_its_next_line(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    triage_run(tmp_path, "PD-9")
    r = load("resume")
    rows = r.unfinished()
    assert [x["ticket"] for x in rows] == ["PD-9"] and "wait for the decision" in rows[0]["next"]
    assert "/shipwright:ship PD-9" in r.render_one(rows[0])


def test_finished_and_empty_folders_are_not_listed(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    triage_run(tmp_path, "PD-1", status="done")
    (tmp_path / "tasks" / "PD-2" / "replay").mkdir(parents=True)
    assert load("resume").unfinished() == []


def test_another_sessions_unfinished_work_is_mentioned_never_resumed(tmp_path, monkeypatch):
    """Work is per terminal session: a new terminal does not resume or act on what another one left, cut off or not."""
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    (tmp_path / ".setup-done").write_text("ok")
    triage_run(tmp_path, "PD-9", age_s=600)
    r, ss = load("resume"), load("session_start")
    assert [x["ticket"] for x in r.interrupted()] == ["PD-9"]
    for _ in range(2):                                                          # cut off, then after a clean stop: the same, never automatic
        text = ss.decide({"cwd": str(tmp_path / "elsewhere")})["hookSpecificOutput"]["additionalContext"]
        assert "PD-9" in text and "NOT this session's work" in text and "AUTOMATICALLY" not in text and "per terminal" in text
        r.mark_clean_stop()


def test_continue_and_a_ticket_key_both_point_at_the_saved_work(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    triage_run(tmp_path, "PD-9", age_s=600, sessions=["sess-1"])
    ph = load("prompt_hint")
    cwd = str(tmp_path / "elsewhere")
    a = ph.decide({"prompt": "continue", "cwd": cwd, "session_id": "sess-1"})["hookSpecificOutput"]["additionalContext"]
    b = ph.decide({"prompt": "https://x.atlassian.net/browse/PD-9", "cwd": cwd})["hookSpecificOutput"]["additionalContext"]
    assert "shipwright resume PD-9" in a and "shipwright resume PD-9" in b


def test_the_ship_skill_says_how_to_resume():
    t = " ".join((PLUG.parent / "skills" / "ship" / "SKILL.md").read_text().split())
    assert "## Resuming a run that was cut off" in t and "never run `shipwright task init` again" in t and "NEXT:" in t


def test_a_ticket_closed_on_purpose_is_not_offered_again(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    triage_run(tmp_path, "PD-5")
    r = load("resume")
    assert [x["ticket"] for x in r.unfinished()] == ["PD-5"]
    with open(tmp_path / "tasks" / "PD-5" / "scratchpad.md", "a") as f:
        f.write("- 2026-11-15 [decision] DONE: works as designed, owner chose to close with no change\n")
    assert r.unfinished() == []


def test_a_final_handoff_closes_a_run_even_without_state(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    triage_run(tmp_path, "PD-6")
    triage_run(tmp_path, "PD-7")
    (tmp_path / "tasks" / "PD-6" / "handoff.md").write_text("## Final handoff (2026-11-15)\n\n**Outcome:** draft PR\n")
    (tmp_path / "tasks" / "PD-7" / "handoff.md").write_text("# PD-7 handoff\n**Done.** capped at 4\n")
    assert load("resume").unfinished() == []


def test_a_continue_prompt_in_a_new_terminal_never_resumes_another_terminals_ticket(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    triage_run(tmp_path, "PD-2", age_s=600, sessions=["sess-OTHER"])
    ph = load("prompt_hint")
    for word in ("continue", "try again", "proceed", "go on"):
        assert ph.decide({"prompt": word, "cwd": str(tmp_path / "elsewhere"), "session_id": "sess-NEW"}) is None
    own = ph.decide({"prompt": "continue", "cwd": str(tmp_path / "elsewhere"), "session_id": "sess-OTHER"})
    assert "shipwright resume PD-2" in own["hookSpecificOutput"]["additionalContext"]


def test_a_resumed_session_is_told_its_own_cut_off_work_is_its_own_and_other_work_is_not(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    (tmp_path / ".setup-done").write_text("ok")
    triage_run(tmp_path, "PD-7", age_s=600, sessions=["sess-A"])
    triage_run(tmp_path, "PD-8", age_s=600, sessions=["sess-B"])
    ss = load("session_start")
    text = ss.decide({"cwd": str(tmp_path / "elsewhere"), "session_id": "sess-A", "source": "resume"})["hookSpecificOutput"]["additionalContext"]
    assert "This session was cut off while working on PD-7" in text and "RESUME IT AUTOMATICALLY" in text
    assert "PD-8" in text and "NOT this session's work" in text
    assert "PD-7" not in text.split("Other Shipwright sessions")[1]            # its own ticket is never listed as another session's
    other = ss.decide({"cwd": str(tmp_path / "elsewhere"), "session_id": "sess-C"})["hookSpecificOutput"]["additionalContext"]
    assert "AUTOMATICALLY" not in other and other.count("NOT this session's work") == 1 and "PD-7" in other and "PD-8" in other
