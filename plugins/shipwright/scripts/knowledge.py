"""Check the knowledge notes (knowledge/**/*.md): format, quotes and staleness. No model calls. Stdlib only.

    shipwright knowledge check [--dir DIR] [--repos-root DIR]     check every note
    knowledge.py hook                                              PostToolUse hook: after an edit of a note, check that note (exit 2 sends errors back)

Rules: a note has title, sources and updated in its front matter; each quote line `> "text" - Repo:path` must appear word for word in that file of that repo
(checked against the clone under --repos-root, default ~/Degreed, read at origin/main through git); a note is stale when a cited file changed after `updated`.
A repo that is not checked out is reported as not verified, never as a pass. A source written `told by NAME, DATE` needs no quote."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

QUOTE = re.compile(r'^>\s*"(.+?)"\s*[—–-]+\s*([\w.\-]+):(\S(?:.*\S)?)\s*$', re.M)   # a path may contain spaces ("Stored Procedures/X.sql")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gitref  # noqa: E402

NEED = ("title", "sources", "updated")


def _front(text: str):
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    if end < 0:
        return None
    fm = {}
    for line in text[4:end].splitlines():
        if ":" in line:
            a, b = line.split(":", 1)
            fm[a.strip()] = b.strip()
    return fm


def _root(repo: str, repos_root: Path):
    """The person's own clone of the repo, read at origin/main through git (no checkout folder; no fetch here, the check must stay quick and offline)."""
    p = repos_root / repo
    return gitref.Tree(p, fetch=False) if (p / ".git").exists() else None


def check_note(path: Path, repos_root: Path) -> tuple:
    """(errors, warnings) for one note."""
    errs, warns = [], []
    text = path.read_text()
    fm = _front(text)
    if fm is None:
        return ["%s: missing front matter" % path.name], []
    for need in NEED:
        if need not in fm:
            errs.append("%s: front matter lacks '%s'" % (path.name, need))
    updated = fm.get("updated", "")
    for q, repo, rel in QUOTE.findall(text):
        root = _root(repo, repos_root)
        if root is None:
            warns.append("%s: %s is not checked out, quote not verified: \"%s\"" % (path.name, repo, q[:50]))
            continue
        if rel not in set(root.paths()):
            errs.append("%s: quote cites a missing file %s:%s" % (path.name, repo, rel))
        elif " ".join(q.split()) not in " ".join(root.read(rel).split()):
            errs.append("%s: QUOTE NOT IN SOURCE -> \"%s\" (%s:%s)" % (path.name, q[:60], repo, rel))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", updated):
            last = (root.log(rel, 1, "%cs") or [""])[0].strip()
            if last and last > updated:
                warns.append("%s: stale, %s:%s changed on %s after the note's date %s" % (path.name, repo, rel, last, updated))
    return errs, warns


def check_dir(d: Path, repos_root: Path) -> tuple:
    errs, warns, n = [], [], 0
    for p in sorted(d.rglob("*.md")):
        if p.name in ("README.md", "index.md", "hot.md"):
            continue
        n += 1
        e, w = check_note(p, repos_root)
        errs += e
        warns += w
    return errs, warns, n


def main(a: list) -> int:
    def arg(flag, default):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default

    d = Path(arg("--dir", Path(__file__).resolve().parent.parent / "knowledge"))
    repos_root = Path(arg("--repos-root", os.environ.get("SHIPWRIGHT_REPOS_ROOT") or Path.home() / "Degreed"))
    errs, warns, n = check_dir(d, repos_root)
    for w in warns:
        print("warning: " + w)
    for e in errs:
        print("error: " + e, file=sys.stderr)
    print("knowledge: %d notes, %d error(s), %d warning(s)" % (n, len(errs), len(warns)))
    return 2 if errs else 0


def hook() -> int:
    if os.environ.get("SHIPWRIGHT_REVIEWER"):
        return 0      # the reviewer the CLI starts is not a Shipwright run
    try:
        ev = json.load(sys.stdin)
    except ValueError:
        return 0
    path = ((ev.get("tool_input") or {}).get("file_path") or "") if isinstance(ev, dict) else ""
    p = Path(path)
    if "/knowledge/" not in path.replace("\\", "/") or p.suffix != ".md" or p.name in ("README.md", "index.md", "hot.md") or not p.is_file():
        return 0
    errs, _ = check_note(p, Path(os.environ.get("SHIPWRIGHT_REPOS_ROOT") or Path.home() / "Degreed"))
    for e in errs:
        print(e, file=sys.stderr)
    return 2 if errs else 0


if __name__ == "__main__":
    sys.exit(hook() if sys.argv[1:2] == ["hook"] else main(sys.argv[1:]))
