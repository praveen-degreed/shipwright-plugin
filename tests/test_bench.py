import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "plugins" / "shipwright" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import bench  # noqa: E402


def git(cwd, *a, date=None):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, env=env, check=True).stdout.strip()


@pytest.fixture
def repos(tmp_path):
    out = {}
    for name in ("svc", "ui"):
        r = tmp_path / name
        r.mkdir()
        git(r, "init", "-q", "-b", "main")
        (r / "base.txt").write_text("x")
        git(r, "add", "."); git(r, "commit", "-qm", "init", date="2026-01-01T10:00:00")
        out[name] = str(r)
    s, u = Path(out["svc"]), Path(out["ui"])
    # PD-100: a real bug fix across two repos, plus a test and a doc (not part of the answer key)
    (s / "app").mkdir(); (s / "app" / "usage.py").write_text("a = 1\n"); (s / "tests").mkdir(); (s / "tests" / "test_usage.py").write_text("t\n"); (s / "README.md").write_text("d\n")
    git(s, "add", "."); git(s, "commit", "-qm", "PD-100: fix usage rows not spanning the call", date="2026-09-05T10:00:00")
    (u / "src").mkdir(); (u / "src" / "chat.service.ts").write_text("export {}\n")
    git(u, "add", "."); git(u, "commit", "-qm", "fix(lxp): send the chat id (PD-100)", date="2026-09-07T10:00:00")
    # an earlier non-fix commit on the same ticket decides the as-of date
    (s / "app" / "spike.py").write_text("s\n"); git(s, "add", "."); git(s, "commit", "-qm", "PD-100: spike", date="2026-09-01T10:00:00")
    # noise that must not become cases: a chore, an infra key, a docs-only fix, a huge change
    (s / "x.py").write_text("1"); git(s, "add", "."); git(s, "commit", "-qm", "chore: PD-200 bump deps", date="2026-09-10T10:00:00")
    (s / "y.py").write_text("1"); git(s, "add", "."); git(s, "commit", "-qm", "DV-9 fix deploy", date="2026-09-11T10:00:00")
    (s / "NOTES.md").write_text("n"); git(s, "add", "."); git(s, "commit", "-qm", "PD-300 fix typo", date="2026-09-12T10:00:00")
    for i in range(12):
        (s / ("big%d.py" % i)).write_text("1")
    git(s, "add", "."); git(s, "commit", "-qm", "PD-400 fix everything", date="2026-09-13T10:00:00")
    for r in (s, u):
        git(r, "update-ref", "refs/remotes/origin/main", "HEAD")
    return out


def test_mine_builds_cases_with_an_answer_key_and_an_asof_before_the_first_commit(repos):
    cs = bench.mine(repos, since="2025-01-01", tuned=("PD-777",))
    assert [c["key"] for c in cs] == ["PD-100"]             # chore, infra key, docs-only fix and the 12-file change are skipped
    c = cs[0]
    assert c["asof"] == "2026-09-01" and c["split"] == "test" and c["repos"] == ["svc", "ui"]
    assert {(t["repo"], t["path"]) for t in c["truth"]} == {("svc", "app/usage.py"), ("ui", "src/chat.service.ts")}  # no tests, no docs, no spike (not a fix commit)
    assert bench.mine(repos, since="2025-01-01", tuned=("PD-100",))[0]["split"] == "dev"


CASE = {"key": "PD-100", "split": "test", "truth": [{"repo": "degreed-coach-builder", "path": "backend/app/usage.py"}, {"repo": "fe-workspace", "path": "libs/x/chat.service.ts"}]}


def prop(where=(), origin=None, opts=(), rec=""):
    return {"bug": {"where": list(where), **({"origin": origin} if origin else {})}, "solution": {"options": list(opts), "recommended": rec}}


def test_score_measures_recall_precision_origin_and_the_recommended_option():
    cb = {"repo": "degreed-coach-builder", "path": "backend/app/usage.py", "line": 3}
    fe = {"repo": "fe-workspace", "path": "libs/x/chat.service.ts", "line": 9}
    other = {"repo": "Degreed", "path": "trunk/Other.cs", "line": 1}
    p = prop(where=[cb, other], origin=cb, opts=[{"name": "A", "where": [other], "layer": "downstream"}, {"name": "B", "where": [cb, fe], "layer": "origin"}], rec="B")
    s = bench.score(CASE, p)
    assert s["where_recall"] == 0.5 and s["options_recall"] == 1.0 and s["recommended_recall"] == 1.0
    assert s["origin_hit"] is True and s["where_precision"] == 0.67 and s["recommended_layer"] == "origin"
    bad = bench.score(CASE, prop(where=[other], opts=[{"name": "A", "where": [other]}], rec="A"))
    assert bad["where_recall"] == 0 and bad["recommended_recall"] == 0 and bad["origin_hit"] is False and bad["wrong_repo_only"] is True
    # path matching tolerates a different prefix and the repo alias without 'degreed-'
    assert bench.score(CASE, prop(where=[{"repo": "coach-builder", "path": "app/usage.py"}]))["where_recall"] == 0.5
    empty = bench.score(CASE, {})
    assert empty["where_recall"] == 0 and empty["where_precision"] == 0.0


def test_summarize_keeps_dev_and_held_out_apart():
    a = dict(bench.score(CASE, prop(where=[{"repo": "fe-workspace", "path": "libs/x/chat.service.ts"}])), cost_usd=2.0, split="dev")
    b = dict(bench.score(CASE, {}), cost_usd=3.0, split="test")
    sm = bench.summarize([a, b])
    assert sm["dev"]["where_recall"] == 0.5 and sm["test"]["where_recall"] == 0 and sm["test"]["cost_usd"] == 3.0 and sm["dev"]["cases"] == 1
    assert "| PD-100 |" in bench.render({"scores": [a], "summary": sm})


def test_cli_score(tmp_path):
    cf, pf = tmp_path / "case.json", tmp_path / "p.json"
    cf.write_text(json.dumps(CASE)); pf.write_text(json.dumps(prop(where=[{"repo": "fe-workspace", "path": "libs/x/chat.service.ts"}])))
    r = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "bench", "score", str(cf), str(pf)], capture_output=True, text=True)
    assert r.returncode == 0 and json.loads(r.stdout)["where_recall"] == 0.5
    assert subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "bench"], capture_output=True, text=True).returncode == 1
