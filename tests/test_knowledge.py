import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "shipwright" / "scripts"))
import knowledge  # noqa: E402

NOTE = """---
title: t
sources: Repo:a.py
updated: %s
---
claim
> "%s" - Repo:a.py
"""


def _setup(tmp_path, updated="2026-11-09", quote="x = 1"):
    repos = tmp_path / "repos"
    r = repos / "Repo"
    r.mkdir(parents=True)
    (r / "a.py").write_text("y = 0\nx = 1\n")
    for c in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "m"]):
        subprocess.run(["git"] + c, cwd=r, check=True)
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "n.md").write_text(NOTE % (updated, quote))
    return notes, repos


def test_a_true_quote_passes(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "none"))
    notes, repos = _setup(tmp_path)
    errs, warns, n = knowledge.check_dir(notes, repos)
    assert n == 1 and not errs


def test_a_quote_not_in_the_source_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "none"))
    notes, repos = _setup(tmp_path, quote="x = 2")
    errs, _, _ = knowledge.check_dir(notes, repos)
    assert any("QUOTE NOT IN SOURCE" in e for e in errs)


def test_a_note_older_than_the_file_is_stale_and_a_missing_repo_is_not_a_pass(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "none"))
    notes, repos = _setup(tmp_path, updated="2000-01-01")
    errs, warns, _ = knowledge.check_dir(notes, repos)
    assert not errs and any("stale" in w for w in warns)
    errs, warns, _ = knowledge.check_dir(notes, tmp_path / "nowhere")
    assert not errs and any("not verified" in w for w in warns)


def test_front_matter_is_required(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "none"))
    notes, repos = _setup(tmp_path)
    (notes / "bad.md").write_text("no front matter\n")
    errs, _, _ = knowledge.check_dir(notes, repos)
    assert any("missing front matter" in e for e in errs)


def test_hook_checks_only_notes_and_exits_2_on_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "none"))
    notes, repos = _setup(tmp_path, quote="x = 2")
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repos))
    k = notes.parent / "knowledge"
    k.mkdir()
    (k / "n.md").write_text((notes / "n.md").read_text())
    script = Path(knowledge.__file__)
    run = lambda f: subprocess.run([sys.executable, str(script), "hook"], input=json.dumps({"tool_input": {"file_path": str(f)}}), capture_output=True, text=True)
    assert run(k / "n.md").returncode == 2
    assert run(notes / "n.md").returncode == 0           # not under a knowledge folder: ignored


def test_the_shipped_notes_are_well_formed():
    d = Path(__file__).resolve().parents[1] / "plugins" / "shipwright" / "knowledge"
    for p in d.rglob("*.md"):
        if p.name not in ("README.md", "index.md", "hot.md"):
            fm = knowledge._front(p.read_text())
            assert fm and all(k in fm for k in knowledge.NEED), p


def _gate(tmp_path, monkeypatch, kind="proposal", note=False, notes_txt=False, active=False):
    import importlib.util
    spec = importlib.util.spec_from_file_location("finish_gate", Path(knowledge.__file__).parent / "finish_gate.py")
    fg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fg)
    run, home = tmp_path / "run", tmp_path / "home"
    run.mkdir()
    (run / "checkpoint.json").write_text(json.dumps({"kind": kind, "at": 1_800_000_000}))
    monkeypatch.setenv("SHIPWRIGHT_RUN_DIR", str(run))
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(home))
    if note:
        (home / "knowledge-proposed" / "a").mkdir(parents=True)
        p = home / "knowledge-proposed" / "a" / "n.md"
        p.write_text("x")
        import os
        os.utime(p, (1_800_000_100, 1_800_000_100))
    if notes_txt:
        (run / "notes.txt").write_text("no notes: nothing new")
    return fg.decide({"stop_hook_active": active, "cwd": str(tmp_path)})


def test_a_proposal_handover_without_notes_is_blocked_once(tmp_path, monkeypatch):
    out = _gate(tmp_path, monkeypatch)
    assert out and out["decision"] == "block" and "worth remembering" in out["reason"]


def test_notes_or_a_no_notes_line_or_a_second_stop_lets_it_through(tmp_path, monkeypatch):
    (tmp_path / "a").mkdir()
    assert _gate(tmp_path / "a", monkeypatch, note=True) is None
    (tmp_path / "b").mkdir()
    assert _gate(tmp_path / "b", monkeypatch, notes_txt=True) is None
    (tmp_path / "c").mkdir()
    assert _gate(tmp_path / "c", monkeypatch, active=True) is None
    (tmp_path / "d").mkdir()
    assert _gate(tmp_path / "d", monkeypatch, kind="plan") is None
