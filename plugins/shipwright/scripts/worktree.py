"""Worktrees for the work: make one from the latest main, list them, and clean the finished ones. Stdlib only.

    shipwright worktree new KEY --repo NAME [--item ID] [--base REF] [--branch B] [--new]   fetch origin, refuse if the ticket already has a branch or open PR (--new overrides), record the base SHA, then a worktree on a new branch cut from origin/main (default branch shipwright/KEY, or shipwright/<short-description> for a report pasted as text); a breakdown item stacked on the previous item gets --item (branch shipwright/<the item's Jira key>, or shipwright/<short-description> of its title when it has none or several) and --base (that item's branch)
    shipwright worktree list [--repo NAME]                 the worktrees under the worktree root, with branch, PR state and whether they have changes
    shipwright worktree clean [--repo NAME] [--yes]        show the finished ones (PR merged, or closed and pushed; no uncommitted changes); --yes removes them and their local branches

The person's own clones are under $SHIPWRIGHT_REPOS_ROOT (default ~/Degreed); worktrees go under $SHIPWRIGHT_WORKTREE_ROOT (default <repos root>/worktrees).
Only worktrees under that root are ever listed or removed, never a clone, never one with uncommitted changes."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path


def repos_root() -> Path:
    return Path(os.environ.get("SHIPWRIGHT_REPOS_ROOT") or Path.home() / "Degreed")


def worktree_root() -> Path:
    return Path(os.environ.get("SHIPWRIGHT_WORKTREE_ROOT") or repos_root() / "worktrees")


def _git(cwd, *args, run=subprocess.run, timeout=600):
    return run(["git", "-C", str(cwd), *args], capture_output=True, text=True, timeout=timeout)


def preflight(clone: Path, key: str, branch: str, run=subprocess.run, prs: bool = True) -> list:
    """What already exists for this ticket: a local or remote branch of the same name, or a PR whose head branch or title carries the key.
    A lookup that cannot run (no gh, no network) finds nothing and never blocks; it is one more reason to look before building."""
    found = []
    for ref, what in (("refs/heads/%s" % branch, "local branch"), ("refs/remotes/origin/%s" % branch, "remote branch")):
        if _git(clone, "rev-parse", "--verify", "--quiet", ref, run=run).returncode == 0:
            found.append("%s %s exists" % (what, branch))
    if not prs:
        return found              # a later item of a breakdown: the ticket's earlier items have their own PRs on purpose
    try:
        r = run(["gh", "pr", "list", "--search", "%s in:title" % key, "--state", "open", "--json", "number,headRefName,url"], cwd=str(clone), capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and r.stdout.strip():
            import json
            found += ["open PR %s (%s)" % (x["url"], x["headRefName"]) for x in json.loads(r.stdout)]
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return found


def new(repo: str, key: str, branch: str = "", run=subprocess.run, force: bool = False, item: str = "", base_ref: str = "") -> Path:
    """A worktree of the person's own clone for this ticket, on a new branch cut from the freshly fetched origin/main (never from whatever is checked out there).
    The fetch only moves remote-tracking refs; the clone's own branch and files are not touched."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", repo or ""):
        raise ValueError("--repo NAME (a repo name)")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", key or ""):
        raise ValueError("a ticket key like PD-12345")
    why = _batch_refusal(key, item, base_ref, repo)
    if why:
        raise ValueError(why)
    clone = repos_root() / repo
    if not (clone / ".git").exists():
        raise ValueError("no clone of %s under %s: the work is done in a worktree of your own clone (set SHIPWRIGHT_REPOS_ROOT)" % (repo, repos_root()))
    # only the default branch: a stale lock or a broken ref elsewhere in the person's clone must not stop a fetch of main
    f = next((r for r in (_git(clone, "fetch", "--quiet", "origin", b, run=run) for b in ("main", "master")) if r.returncode == 0), None)
    if f is None:
        why = _git(clone, "fetch", "--quiet", "origin", "main", run=run)
        raise ValueError("could not fetch origin main for %s, so main may be stale: %s" % (repo, (why.stderr or why.stdout).strip()[:200]))
    base = next((b for b in ("origin/main", "origin/master") if _git(clone, "rev-parse", "--verify", "--quiet", b, run=run).returncode == 0), "")
    if not base:
        raise ValueError("%s has no origin/main or origin/master after the fetch" % repo)
    if item and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", item):
        raise ValueError("--item ID (a work item id such as W2)")
    if base_ref:
        # a stacked item is cut from the previous item's branch, so it has that code and its own diff is only its own change
        if _git(clone, "rev-parse", "--verify", "--quiet", base_ref, run=run).returncode != 0:
            raise ValueError("--base %s is not a branch of %s's clone (the previous item's branch, e.g. shipwright/PD-123, or shipwright/<short-description> for an item with no one ticket)" % (base_ref, repo))
        base = base_ref
    path = worktree_root() / ("%s-%s%s" % (key, (item + "-") if item else "", repo.lower()))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from common import branch_for
    if item and not branch:
        import journey
        branch = branch_for(key, item, **journey.item_named(key, item))   # the ticket the item delivers, not Shipwright's internal key
    branch = branch or branch_for(key, item)
    existing = preflight(clone, key, branch, run=run, prs=not item and not base_ref)
    if existing and not force:
        raise ValueError("%s already has work: %s. Continue it instead of starting a second one (--new to start anyway)" % (key, "; ".join(existing)))
    if path.exists():
        raise ValueError("%s already exists: a worktree for %s was made before (continue in it, or `shipwright worktree clean`)" % (path, key))
    worktree_root().mkdir(parents=True, exist_ok=True)
    r = _git(clone, "worktree", "add", "-q", "-b", branch, str(path), base, run=run)
    if r.returncode:
        raise ValueError("could not create the worktree (%s from %s): %s" % (branch, base, (r.stderr or r.stdout).strip()[:200]))
    prepare(clone, path, run=run)
    sha = _git(path, "rev-parse", "HEAD", run=run).stdout.strip()
    (path / ".shipwright").mkdir(exist_ok=True)
    (path / ".shipwright" / "base.json").write_text(json.dumps({"base_ref": base, "base_sha": sha}))
    return path


def _batch_refusal(key: str, item: str, base_ref: str, repo: str) -> str:
    """A bug ticket in flight with others gets no worktree before their batch plan, its one question round and its turn in the planned order."""
    if item:
        return ""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import batch
    import checklist
    try:
        s = checklist.load(key) if checklist.exists(key) else {}
    except ValueError:
        return ""
    return batch.gate(key, s, worktree=True, base_ref=base_ref, repo=repo) if s else ""


def prepare(clone: Path, path: Path, run=subprocess.run) -> list:
    """Make a fresh worktree usable the way the repo expects, with nothing installed: link the clone's node_modules (when git ignores it) so tests can run, and generate husky's own
    `_` folder from the clone's installed husky so a commit runs the repo's hooks instead of failing on a missing husky.sh. Returns what it did."""
    did = []
    nm = Path(clone) / "node_modules"
    if nm.is_dir() and not (Path(path) / "node_modules").exists() and _git(path, "check-ignore", "-q", "node_modules", run=run).returncode == 0:
        try:
            (Path(path) / "node_modules").symlink_to(nm)
            did.append("linked node_modules from %s" % clone)
        except OSError:
            pass
    husky = Path(path) / "node_modules" / ".bin" / "husky"
    if (Path(path) / ".husky").is_dir() and not (Path(path) / ".husky" / "_").exists() and husky.exists():
        r = run([str(husky), "install"], cwd=str(path), capture_output=True, text=True)
        if r.returncode == 0:
            did.append("ran husky install (the repo's prepare step)")
    return did


def _clones(repo: str = "") -> list:
    root = repos_root()
    if repo:
        return [root / repo] if (root / repo / ".git").is_dir() else []
    return sorted(p for p in root.iterdir() if (p / ".git").is_dir()) if root.is_dir() else []


def _pr_state(clone: Path, branch: str, run=subprocess.run) -> str:
    if not branch:
        return ""
    r = run(["gh", "pr", "list", "--head", branch, "--state", "all", "--json", "state", "-q", ".[0].state"], cwd=str(clone), capture_output=True, text=True, timeout=60)
    return r.stdout.strip() if r.returncode == 0 else ""


def entries(repo: str = "", run=subprocess.run) -> list:
    """The worktrees under the worktree root: path, repo, branch, PR state, uncommitted changes, whether the head is on a remote."""
    out, wt_root = [], worktree_root().resolve()
    for clone in _clones(repo):
        txt = _git(clone, "worktree", "list", "--porcelain", run=run).stdout
        for block in txt.split("\n\n"):
            fields = dict(l.split(" ", 1) if " " in l else (l, "") for l in block.splitlines())
            p = fields.get("worktree")
            if not p:
                continue
            try:
                Path(p).resolve().relative_to(wt_root)
            except ValueError:
                continue                                                      # not under the worktree root: never ours to list or remove
            branch = fields.get("branch", "").replace("refs/heads/", "")
            dirty = [l for l in _git(p, "status", "--porcelain", run=run).stdout.splitlines() if ".shipwright/" not in l]
            pushed = bool(_git(p, "branch", "-r", "--contains", "HEAD", run=run).stdout.strip())
            out.append({"path": p, "repo": clone.name, "clone": str(clone), "branch": branch, "pr": _pr_state(clone, branch, run=run), "dirty": len(dirty), "pushed": pushed})
    return out


def finished(e: dict) -> bool:
    """A merged PR, or a closed one whose commits are on a remote; with no uncommitted changes."""
    return e["branch"] != "" and e["dirty"] == 0 and (e["pr"] == "MERGED" or (e["pr"] == "CLOSED" and e["pushed"]))


def clean(repo: str = "", yes: bool = False, run=subprocess.run) -> list:
    done = []
    for e in entries(repo, run=run):
        if not finished(e):
            continue
        action = "would remove"
        if yes:
            r = _git(e["clone"], "worktree", "remove", e["path"], run=run)          # without --force: git itself refuses a worktree with changes
            if r.returncode:
                action = "kept (%s)" % (r.stderr or r.stdout).strip()[:80]
            else:
                _git(e["clone"], "branch", "-D", e["branch"], run=run)               # squash merges are not seen as merged by git
                action = "removed"
        done.append(dict(e, action=action))
    return done


def main(a: list) -> int:
    def arg(flag, default=""):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default

    sub = a[0] if a else ""
    try:
        if sub == "new":
            print(new(arg("--repo"), a[1] if len(a) > 1 and not a[1].startswith("--") else "", arg("--branch"), force="--new" in a, item=arg("--item"), base_ref=arg("--base")))
            return 0
        if sub == "list":
            rows = entries(arg("--repo"))
            for e in rows:
                print("%-60s %-28s PR %-7s changes %d%s" % (e["path"].replace(str(Path.home()), "~"), e["branch"] or "(detached)", e["pr"] or "?", e["dirty"], "  ready to clean" if finished(e) else ""))
            if not rows:
                print("no worktrees under %s" % worktree_root())
            return 0
        if sub == "clean":
            rows = clean(arg("--repo"), "--yes" in a)
            for r in rows:
                print("%s  %s  (%s, PR %s)" % (r["action"], r["path"].replace(str(Path.home()), "~"), r["branch"], r["pr"]))
            if not rows:
                print("nothing to clean: no worktree is finished (merged or closed and pushed, with no changes)")
            elif "--yes" not in a:
                print("run again with --yes to remove them")
            return 0
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    print("usage: shipwright worktree new KEY --repo NAME [--item ID] [--base REF] [--branch B] | list [--repo NAME] | clean [--repo NAME] [--yes]", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
