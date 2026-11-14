import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "scripts"))
import worktree as wt  # noqa: E402


def git(cwd, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def world(tmp_path, monkeypatch):
    """An origin with one commit on main, the person's clone of it (on some other branch), and the worktree root."""
    origin, repos = tmp_path / "origin.git", tmp_path / "repos"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    repos.mkdir()
    git(repos, "clone", "-q", str(origin), "Repo")
    clone = repos / "Repo"
    (clone / "a.txt").write_text("one")
    git(clone, "add", "-A"); git(clone, "commit", "-qm", "base"); git(clone, "push", "-q", "origin", "HEAD:main")
    git(clone, "checkout", "-q", "-b", "my-own-feature")
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repos))
    monkeypatch.delenv("SHIPWRIGHT_WORKTREE_ROOT", raising=False)
    return origin, repos, clone


def gh_says(state):
    """A stand-in for `gh pr list` answering one PR state; git commands run for real."""
    def run(cmd, **k):
        if cmd[0] == "gh":
            return subprocess.CompletedProcess(cmd, 0, stdout=state + "\n", stderr="")
        return subprocess.run(cmd, **k)
    return run


def test_new_cuts_a_worktree_from_the_freshly_fetched_main_and_leaves_the_clone_alone(world, tmp_path):
    origin, repos, clone = world
    other = tmp_path / "other"                                                          # someone pushes to main after the clone was last fetched
    git(tmp_path, "clone", "-q", str(origin), str(other))
    (other / "newer.txt").write_text("two")
    git(other, "add", "-A"); git(other, "commit", "-qm", "newer"); git(other, "push", "-q", "origin", "HEAD:main")
    path = wt.new("Repo", "PD-7")
    assert path == repos / "worktrees" / "PD-7-repo" and (path / "newer.txt").read_text() == "two"
    assert git(path, "branch", "--show-current") == "shipwright/PD-7"
    assert git(clone, "branch", "--show-current") == "my-own-feature" and not (clone / "newer.txt").exists()
    with pytest.raises(ValueError, match="already has work"):
        wt.new("Repo", "PD-7")
    with pytest.raises(ValueError):
        wt.new("../evil", "PD-7")
    with pytest.raises(ValueError, match="no clone of Missing"):
        wt.new("Missing", "PD-7")


def test_clean_removes_only_finished_clean_worktrees_under_the_root_and_dry_run_removes_nothing(world):
    origin, repos, clone = world
    done, busy, open_pr = wt.new("Repo", "PD-1"), wt.new("Repo", "PD-2"), wt.new("Repo", "PD-3")
    (busy / "wip.txt").write_text("uncommitted")                                         # a finished PR, but uncommitted changes: kept
    (done / "f.txt").write_text("fix")
    git(done, "add", "-A"); git(done, "commit", "-qm", "fix"); git(done, "push", "-q", "origin", "shipwright/PD-1")
    git(clone, "worktree", "add", "-q", "--detach", str(repos / "elsewhere"), "origin/main")  # a worktree outside the root: never touched

    states = {"shipwright/PD-1": "MERGED", "shipwright/PD-2": "MERGED", "shipwright/PD-3": "OPEN"}

    def run(cmd, **k):
        if cmd[0] == "gh":
            return subprocess.CompletedProcess(cmd, 0, stdout=states.get(cmd[cmd.index("--head") + 1], "") + "\n", stderr="")
        return subprocess.run(cmd, **k)

    rows = wt.clean(run=run)
    assert [Path(r["path"]).name for r in rows] == ["PD-1-repo"] and rows[0]["action"] == "would remove"
    assert done.exists()                                                                  # a dry run removes nothing
    rows = wt.clean(yes=True, run=run)
    assert rows[0]["action"] == "removed" and not done.exists()
    assert busy.exists() and open_pr.exists() and (repos / "elsewhere").exists()          # changes, an open PR and a foreign worktree all stay
    assert "shipwright/PD-1" not in git(clone, "branch", "--list", "shipwright/*")


def test_a_closed_pr_is_cleaned_only_when_its_commits_are_on_a_remote(world):
    origin, repos, clone = world
    local_only, pushed = wt.new("Repo", "PD-4"), wt.new("Repo", "PD-5")
    for p, push in ((local_only, False), (pushed, True)):
        (p / (p.name + ".txt")).write_text(p.name)                                       # different content, so the commits differ
        git(p, "add", "-A"); git(p, "commit", "-qm", "work")
        if push:
            git(p, "push", "-q", "origin", "HEAD:refs/heads/" + git(p, "branch", "--show-current"))
    rows = wt.clean(yes=True, run=gh_says("CLOSED"))
    assert [Path(r["path"]).name for r in rows] == ["PD-5-repo"]                          # unmerged work that exists nowhere else is never deleted
    assert local_only.exists() and not pushed.exists()


def test_new_fetches_only_main_so_a_stale_lock_on_another_remote_ref_does_not_stop_it(world, tmp_path):
    origin, repos, clone = world
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(origin), str(other))
    git(other, "push", "-q", "origin", "HEAD:refs/heads/feature/x")                       # a branch someone else pushed
    git(clone, "fetch", "-q", "origin")
    (other / "n.txt").write_text("n")
    git(other, "add", "-A"); git(other, "commit", "-qm", "n"); git(other, "push", "-q", "origin", "HEAD:feature/x", "HEAD:main")
    (clone / ".git" / "refs" / "remotes" / "origin" / "feature" / "x.lock").write_text("")   # the stale lock a crashed fetch leaves
    assert subprocess.run(["git", "fetch", "-q", "origin"], cwd=clone, capture_output=True).returncode != 0   # a full fetch fails, as it did for the person
    path = wt.new("Repo", "PD-9")
    assert (path / "n.txt").read_text() == "n"


def test_new_records_the_base_sha(world):
    import json
    _o, _r, clone = world
    path = wt.new("Repo", "PD-8")
    rec = json.loads((path / ".shipwright" / "base.json").read_text())
    assert rec["base_ref"] == "origin/main" and rec["base_sha"] == git(path, "rev-parse", "HEAD")


def test_new_refuses_when_the_ticket_already_has_an_open_pr_and_new_overrides(world):
    def gh_pr(cmd, **k):
        if cmd[0] == "gh":
            return subprocess.CompletedProcess(cmd, 0, stdout='[{"number":1,"headRefName":"other","url":"https://x/pr/1"}]', stderr="")
        return subprocess.run(cmd, **k)
    with pytest.raises(ValueError, match="open PR https://x/pr/1"):
        wt.new("Repo", "PD-9", run=gh_pr)
    assert wt.new("Repo", "PD-9", run=gh_pr, force=True).exists()


def test_a_gh_that_cannot_run_never_blocks_a_new_worktree(world):
    def no_gh(cmd, **k):
        if cmd[0] == "gh":
            raise OSError("no gh")
        return subprocess.run(cmd, **k)
    assert wt.new("Repo", "PD-10", run=no_gh).exists()
