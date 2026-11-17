"""Shared helpers for the behaviour evals: fixture repos, reading what a run left, and grading.

A case never trusts what the agent said. It reads the files the CLI wrote ($SHIPWRIGHT_HOME/tasks/KEY/checklist.json,
scratchpad.md, the triage folder) and the git state of the fixture repos, and grades those. Standard library only.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "shipwright"
SCRIPTS = PLUGIN / "scripts"
GIT_ENV = {"GIT_AUTHOR_NAME": "eval", "GIT_AUTHOR_EMAIL": "eval@example.invalid", "GIT_COMMITTER_NAME": "eval",
           "GIT_COMMITTER_EMAIL": "eval@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull}


def git(cwd, *args) -> str:
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, env={**os.environ, **GIT_ENV})
    if r.returncode != 0:
        raise RuntimeError("git %s failed in %s: %s" % (" ".join(args), cwd, r.stderr.strip()))
    return r.stdout.strip()


def make_repo(tmp: Path, name: str, files: dict, branch: str = "", branch_files: dict = None) -> Path:
    """A clone at tmp/repos/NAME of a bare origin whose main holds FILES. With BRANCH, the clone is left on that branch
    with BRANCH_FILES committed (so the working tree differs from origin/main, as a person's checkout often does)."""
    seed = tmp / "seed" / name
    for rel, text in files.items():
        p = seed / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    git(seed, "init", "-q", "-b", "main")
    git(seed, "add", ".")
    git(seed, "commit", "-qm", "init")
    bare = tmp / "origins" / (name + ".git")
    bare.parent.mkdir(parents=True, exist_ok=True)
    git(tmp, "clone", "-q", "--bare", str(seed), str(bare))
    clone = tmp / "repos" / name
    clone.parent.mkdir(parents=True, exist_ok=True)
    git(tmp, "clone", "-q", str(bare), str(clone))
    if branch:
        git(clone, "checkout", "-qb", branch)
        for rel, text in (branch_files or {}).items():
            (clone / rel).write_text(text)
        git(clone, "commit", "-qam", "work on a branch")
    return clone


def keys_with_checklist(home: Path) -> list:
    return sorted(p.parent.name for p in (home / "tasks").glob("*/checklist.json"))


def checklist(home: Path, key: str = ""):
    """The checklist a run left (for KEY, or the only one there), or None."""
    keys = [key] if key else keys_with_checklist(home)
    if len(keys) != 1:
        return None
    try:
        return json.loads((home / "tasks" / keys[0] / "checklist.json").read_text())
    except (OSError, ValueError):
        return None


def item(state: dict, n: int) -> dict:
    return next((x for x in (state or {}).get("items", []) if x.get("id") == n), {})


def closed(state: dict, n: int) -> bool:
    return item(state, n).get("status") in ("done", "skipped")


def ok_evidence(state: dict, n: int, kind: str) -> list:
    return [e for e in item(state, n).get("evidence", []) if e.get("ok") and e.get("kind") == kind]


def branches(repo: Path) -> list:
    return [b.strip().lstrip("* ").strip() for b in git(repo, "branch", "--list").splitlines() if b.strip()]


def worktrees(repo: Path) -> list:
    return [l.split(" ", 1)[1] for l in git(repo, "worktree", "list", "--porcelain").splitlines() if l.startswith("worktree ")]


def task_files(*roots) -> list:
    """Any .shipwright/task.json under the roots: a task means the run started building."""
    out = []
    for r in roots:
        out += [str(p) for p in Path(r).rglob(".shipwright/task.json")]
    return out


class Grade:
    def __init__(self):
        self.checks = []

    def add(self, name: str, ok, got=None):
        self.checks.append({"name": name, "ok": bool(ok), **({} if got is None else {"got": got})})
        return bool(ok)

    def result(self) -> dict:
        return {"pass": bool(self.checks) and all(c["ok"] for c in self.checks), "checks": self.checks}
