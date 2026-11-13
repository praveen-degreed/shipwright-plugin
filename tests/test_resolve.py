import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))
import resolve  # noqa: E402


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *a], capture_output=True, text=True, check=True)


def make_repo(tmp_path):
    repo = tmp_path / "clone"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "quiz.py").write_text("def retake_focus():\n    return 'answer group'\n")
    git(repo, "add", "."), git(repo, "commit", "-q", "-m", "add retake focus")
    (repo / "quiz.py").write_text("def retake_focus():\n    return 'answer group, focused'\n")
    git(repo, "commit", "-qam", "focus the answer group on retake")
    notes = tmp_path / "knowledge"
    (notes / "quiz").mkdir(parents=True)
    (notes / "quiz" / "focus.md").write_text("# Focus\nThe answer group takes focus after a retake.\n")
    home = tmp_path / "home"
    (home / "triage" / "pd-1").mkdir(parents=True)
    (home / "triage" / "pd-1" / "ticket.json").write_text(json.dumps({"comments": [{"author": "Sam", "created": "2026-11-01", "text": "line one\nfocus must land on the answer group"}]}))
    return repo, notes, home


def test_every_section_shows_evidence_and_nothing_is_written(tmp_path):
    repo, notes, home = make_repo(tmp_path)
    out = resolve.resolve("where does the answer group take focus?", "demo", str(repo), terms=["answer group"], ticket="PD-1", home=home, notes_dir=notes, fetch=False)
    assert "quiz.py:2" in out                                              # CODE: path:line
    assert "focus the answer group on retake" in out                       # HISTORY: the commit that touched it
    assert "quiz/focus.md:2" in out                                        # NOTES
    assert "Sam, 2026-11-01: focus must land on the answer group" in out   # TICKET
    assert "evidence found in 4 place(s)" in out
    assert git(repo, "status", "--porcelain").stdout == ""                 # it never writes


def test_an_unknown_term_says_to_take_the_conservative_default(tmp_path):
    repo, notes, home = make_repo(tmp_path)
    out = resolve.resolve("what about zzzqqq?", "demo", str(repo), terms=["zzzqqq"], ticket="PD-1", home=home, notes_dir=notes, fetch=False)
    assert "no evidence found" in out and "shipwright task default" in out
    assert out.count("(nothing)") == 4


def test_the_command_always_exits_zero_and_explains_a_missing_clone(tmp_path, capsys):
    assert resolve.main(["resolve", "q", "--repo", "nope"], tmp_path, lambda: {}) == 0
    assert "no clone of nope" in capsys.readouterr().err
    assert resolve.main(["resolve"], tmp_path, lambda: {}) == 0
    assert "usage" in capsys.readouterr().err
