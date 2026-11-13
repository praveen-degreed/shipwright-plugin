#!/usr/bin/env python3
"""shipwright resolve: check the code, its history, the knowledge notes and the ticket comments for the answer to a question before asking a person.

    shipwright resolve "QUESTION" --repo NAME [--terms a,b,c] [--ticket KEY] [--no-fetch]

It gathers and prints evidence in four sections (CODE, HISTORY, NOTES, TICKET); the model decides. It reads the clone at origin/main through git, reads the
plugin's knowledge notes and the ticket as saved by `shipwright triage start`, makes no network call except the fetch of main, writes nothing and always exits 0.
Standard library only."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gitref  # noqa: E402
import investigate  # noqa: E402
import scout  # noqa: E402

MAX_FILES, MAX_LINE_FILES, MAX_LINE = 20, 10, 160
NOTES_DIR = Path(__file__).resolve().parent.parent / "knowledge"


def code_section(tree, terms: list) -> tuple:
    """(lines, files): `path:line  excerpt` for each term, and the files that mention any of them."""
    files, seen = [], set()
    for t in terms:
        for f in tree.grep_files(t)[:MAX_FILES]:
            if f not in seen:
                seen.add(f)
                files.append(f)
    lines = []
    for f in files[:MAX_LINE_FILES]:
        for n, text in tree.grep_lines(f, terms, per=2):
            lines.append("%s:%d  %s" % (f, n, text.strip()[:MAX_LINE]))
    return lines, files


def history_section(tree, clone, files: list, terms: list) -> list:
    if not files:
        return []
    found = []
    for days in (60, 180):
        found = investigate.suspects(Path(clone), files[:MAX_FILES], days=days, terms=terms, ref=tree.ref or "")
        if found:
            break
    out = ["%s %s %s: %s (%s)%s" % (c["commit"], c["date"], c["author"], c["subject"], ", ".join(c["files"][:2]), "  [terms: %s]" % ", ".join(c["terms"]) if c["terms"] else "") for c in found[:8]]
    for f in files[:3]:
        out += ["%s: %s" % (f, row) for row in tree.log(f, 5)[:3]]
    return out


def notes_section(terms: list, notes_dir: Path = NOTES_DIR) -> list:
    out = []
    low = [t.lower() for t in terms]
    for p in sorted(notes_dir.rglob("*.md")) if notes_dir.is_dir() else []:
        try:
            lines = p.read_text().splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        for n, ln in enumerate(lines, 1):
            if any(t in ln.lower() for t in low):
                out.append("%s:%d  %s" % (p.relative_to(notes_dir), n, ln.strip()[:MAX_LINE]))
                break
    return out[:10]


def ticket_section(key: str, terms: list, home: Path) -> list:
    f = home / "triage" / key.lower() / "ticket.json"
    try:
        data = json.loads(f.read_text())
    except (OSError, ValueError):
        return []
    low = [t.lower() for t in terms]
    out = []
    for c in data.get("comments") or []:
        for ln in str(c.get("text", "")).splitlines():
            if any(t in ln.lower() for t in low):
                out.append("%s, %s: %s" % (c.get("author") or "?", c.get("created", ""), ln.strip()[:MAX_LINE]))
    return out[:10]


def resolve(question: str, repo: str, clone: str, terms: list = (), ticket: str = "", home: Path = None, notes_dir: Path = NOTES_DIR, fetch: bool = True) -> str:
    terms = list(terms) or scout.plain_terms(question)
    flat = []
    for t in terms:
        flat += [v for v in t.split("|") if v]            # plain_terms joins spelling variants with |
    terms = list(dict.fromkeys(flat))
    tree = gitref.Tree(clone, fetch=fetch)
    code, files = code_section(tree, terms)
    hist = history_section(tree, clone, files, terms)
    notes = notes_section(terms, notes_dir)
    tick = ticket_section(ticket, terms, home or Path(os.environ.get("SHIPWRIGHT_HOME") or Path.home() / ".shipwright")) if ticket else []
    parts = ["resolve: %s  (repo %s at %s; terms: %s)" % (question, repo, tree.ref, ", ".join(terms) or "none")]
    for title, rows in (("CODE", code), ("HISTORY", hist), ("NOTES", notes), ("TICKET", tick)):
        parts.append("\n%s" % title + ("" if rows else "  (nothing)"))
        parts += ["  " + r for r in rows]
    places = sum(1 for rows in (code, hist, notes, tick) if rows)
    parts.append("\n" + ("evidence found in %d place(s)" % places if places else "no evidence found: take the conservative default (shipwright task default ...)"))
    return "\n".join(parts)


def main(a: list, home: Path, find_repos) -> int:
    def arg(flag, default=""):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default

    question = a[1] if len(a) > 1 and not a[1].startswith("--") else ""
    repo = arg("--repo")
    clones = find_repos() or {}
    if not question or not repo:
        print('usage: shipwright resolve "QUESTION" --repo NAME [--terms a,b,c] [--ticket KEY]', file=sys.stderr)
        return 0
    if repo not in clones:
        print("no clone of %s found (known: %s); set SHIPWRIGHT_REPOS_ROOT" % (repo, ", ".join(sorted(clones)) or "none"), file=sys.stderr)
        return 0
    terms = [t.strip() for t in arg("--terms").split(",") if t.strip()]
    print(resolve(question, repo, clones[repo], terms, arg("--ticket"), home, fetch="--no-fetch" not in a))
    return 0
