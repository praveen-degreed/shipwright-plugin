import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins" / "shipwright" / "scripts" / "sw.py"
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))
import taskstate as ts  # noqa: E402


def cli(wt, home, *a):
    return subprocess.run([sys.executable, str(SCRIPT), "task", *a], cwd=wt, capture_output=True, text=True, env=dict(os.environ, SHIPWRIGHT_HOME=str(home)))


def make(tmp_path):
    wt, home = tmp_path / "wt", tmp_path / "home"
    wt.mkdir()
    assert cli(wt, home, "init", "PD-8", "--kind", "feature").returncode == 0
    return wt, home


def test_a_final_handoff_renders_every_section_in_order_and_copies_the_file(tmp_path):
    wt, home = make(tmp_path)
    assert cli(wt, home, "default", "--question", "name the helper?", "--chose", "build_x").returncode == 0
    r = cli(wt, home, "need-human", "--class", "schema", "--question", "add a nullable column?", "--default", "reuse the Status column", "--evidence", "Foo.sql:12 has Status")
    assert r.returncode == 0
    t = ts.find_task(wt)[1]
    t["criteria_checks"] = {"1": {"result": "unverified", "evidence": "needs a one-time sign-in on localhost"}, "2": {"result": "pass", "env": "https://staging.example", "evidence": "shot.png"}}
    ts.save(wt, t)
    r = cli(wt, home, "handoff", "--final")                                  # no --note needed
    assert r.returncode == 0, r.stderr
    text = (wt / ".shipwright" / "handoff.md").read_text()
    order = [text.index(x) for x in ("**Outcome:**", "**Decisions made for you**", "**Needs you**", "**Verified**")]
    assert order == sorted(order)
    assert "no PR yet" in text and "name the helper?: chose build_x" in text
    assert "[schema] add a nullable column? (meanwhile: reuse the Status column)" in text
    assert "AC1 not verified: needs a one-time sign-in on localhost" in text and "AC2 pass on https://staging.example" in text
    assert (home / "tasks" / "PD-8" / "handoff.md").read_text() == text         # the task-folder copy is the same text


def test_with_nothing_open_the_sections_say_so_and_a_note_and_final_work_together(tmp_path):
    wt, home = make(tmp_path)
    assert cli(wt, home, "handoff").returncode != 0                              # neither --note nor --final
    assert cli(wt, home, "handoff", "--note", "triage done", "--final").returncode == 0
    text = (wt / ".shipwright" / "handoff.md").read_text()
    assert "triage done" in text and "**Decisions made for you**\n- none" in text and "**Needs you**\n- nothing" in text


def test_the_snapshot_counts_stops_open_needs_and_unverified_criteria():
    t = ts.new_task("PD-9", "feature", [], {})
    t["need_human"] = [{"class": "auth", "question": "q1", "default": "d", "status": "answered", "answer": "yes"}, {"class": "schema", "question": "q2", "default": "d", "status": "open"}]
    t["criteria_checks"] = {"1": {"result": "unverified"}, "2": {"result": "pass"}}
    t["defaults"] = [{"question": "x", "chose": "y"}]
    s = ts.snapshot("/tmp", t)
    assert (s["human_stops"], s["needs_open"], s["unverified"], s["defaults"]) == (2, 1, 1, 1)
    assert s["needs"] == ["[schema] q2"]


def test_status_shows_the_counts_and_the_open_needs():
    import status
    out = status.render([{"ticket": "PD-9", "kind": "feature", "phase": "implement", "age_s": 5, "steps": [], "criteria": [], "defaults": 1, "human_stops": 2, "needs_open": 1, "unverified": 1, "needs": ["[schema] q2"]}])
    assert "decisions made for you: 1" in out and "stops for a person: 2 (1 open)" in out and "needs you: [schema] q2" in out
