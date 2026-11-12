"""A repo at a git ref, read through git only: no checkout folder, no copy, nothing written, the person's branch and files untouched.

    Tree(clone)                     the clone's origin/main after a fetch of main alone
    Tree(clone, ref="HEAD", fetch=False)
    Tree(folder, ref=None)          a plain folder read from disk (tests, a worktree the person made): same methods

Standard library only."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import PurePosixPath

MAIN_REFS = ("refs/remotes/origin/main", "refs/remotes/origin/master", "refs/heads/main", "HEAD")


def _git(clone, *args, timeout=300):
    return subprocess.run(["git", "-C", str(clone), *args], capture_output=True, text=True, timeout=timeout, errors="replace")


def fetch_main(clone) -> str:
    """Fetch only the default branch (a broken or locked ref elsewhere in the clone must not stop it). "" if it worked, else a note that main may be stale."""
    if _git(clone, "remote", "get-url", "origin").returncode:
        return ""
    for b in ("main", "master"):
        if _git(clone, "fetch", "--quiet", "origin", b, timeout=600).returncode == 0:
            return ""
    return " (the fetch failed: main may be stale)"


def main_ref(clone) -> str:
    return next((x for x in MAIN_REFS if _git(clone, "rev-parse", "--verify", "--quiet", x).returncode == 0), "HEAD")


class Tree:
    def __init__(self, root, ref: str | None = "origin/main", fetch: bool = True):
        self.root = str(root)
        self.note = ""
        if ref == "origin/main":
            if fetch:
                self.note = fetch_main(self.root)
            ref = main_ref(self.root)
        self.ref = ref
        self._paths = None
        self._batch = None

    # ---- what is in the tree
    @property
    def on_disk(self) -> bool:
        return self.ref is None

    def paths(self) -> list:
        """Every file path, relative, posix style."""
        if self._paths is None:
            if self.on_disk:
                out = []
                for dp, dns, fns in os.walk(self.root):
                    dns[:] = [d for d in dns if d != ".git"]
                    out += [os.path.relpath(os.path.join(dp, f), self.root).replace(os.sep, "/") for f in fns]
                self._paths = sorted(out)
            else:
                r = _git(self.root, "ls-tree", "-r", "-z", "--name-only", self.ref)
                self._paths = sorted(p for p in r.stdout.split("\0") if p)
        return self._paths

    def is_dir(self, rel: str = "") -> bool:
        rel = rel.strip("/")
        if not rel:
            return True
        pre = rel + "/"
        return any(p.startswith(pre) for p in self.paths())

    def exists(self, rel: str) -> bool:
        return rel in set(self.paths()) or self.is_dir(rel)

    def glob(self, prefix: str, suffix: str = "", name: str = "") -> list:
        """Files under prefix whose path ends with suffix, or whose file name equals name."""
        pre = prefix.strip("/") + "/" if prefix.strip("/") else ""
        return [p for p in self.paths() if p.startswith(pre) and (not suffix or p.endswith(suffix)) and (not name or p.rsplit("/", 1)[-1] == name)]

    # ---- reading
    def read(self, rel: str) -> str:
        if self.on_disk:
            try:
                with open(os.path.join(self.root, rel), errors="replace") as f:
                    return f.read()
            except OSError:
                return ""
        r = subprocess.run(["git", "-C", self.root, "show", "%s:%s" % (self.ref, rel)], capture_output=True, timeout=120)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""

    def read_all(self, rels: list) -> dict:
        """Many files in one git process (git cat-file --batch): thousands of `git show` calls would take minutes."""
        out = {}
        if self.on_disk:
            return {r: self.read(r) for r in rels}
        if not rels:
            return out
        req = "".join("%s:%s\n" % (self.ref, r) for r in rels).encode()
        r = subprocess.run(["git", "-C", self.root, "cat-file", "--batch"], input=req, capture_output=True, timeout=1800)
        data, pos = r.stdout, 0
        for rel in rels:
            nl = data.find(b"\n", pos)
            if nl < 0:
                break
            head = data[pos:nl].split()
            pos = nl + 1
            if len(head) == 3 and head[1] == b"blob":
                size = int(head[2])
                out[rel] = data[pos:pos + size].decode("utf-8", "replace")
                pos += size + 1
            else:
                out[rel] = ""
        return out

    # ---- searching and history (always at the ref, never at the person's HEAD)
    def grep_files(self, term: str) -> list:
        """Files that mention a term (fixed string, case-insensitive)."""
        args = ["grep", "-I", "-l", "-F", "-i", "-e", term] + ([self.ref] if self.ref else [])
        out = _git(self.root, *args, timeout=120).stdout.splitlines()
        pre = (self.ref + ":") if self.ref else ""
        return [x[len(pre):] if pre and x.startswith(pre) else x for x in out if x]

    def grep_regex_files(self, pattern: str, glob: str) -> list:
        """Files with a line matching an extended regular expression, limited to a path glob."""
        args = ["grep", "-l", "-E", pattern] + ([self.ref] if self.ref else []) + ["--", glob]
        r = _git(self.root, *args, timeout=60)
        if r.returncode not in (0, 1):
            return []
        pre = (self.ref + ":") if self.ref else ""
        return [x[len(pre):] if pre and x.startswith(pre) else x for x in r.stdout.splitlines() if x]

    def grep_lines(self, rel: str, patterns: list, per: int = 2) -> list:
        """(line number, text) of the first lines in a file that match any pattern."""
        pats = []
        for p in patterns:
            pats += ["-e", p]
        args = ["grep", "-I", "-n", "-i", "-F", "-m", str(per)] + pats + ([self.ref] if self.ref else []) + ["--", rel]
        out = []
        pre = (self.ref + ":") if self.ref else ""
        for ln in _git(self.root, *args, timeout=60).stdout.splitlines()[:per]:
            if pre and ln.startswith(pre):
                ln = ln[len(pre):]
            parts = ln.split(":", 2)
            if len(parts) == 3 and parts[1].isdigit():
                out.append((int(parts[1]), parts[2]))
        return out

    def log(self, rel: str, n: int = 3, fmt: str = "%h %cs %s") -> list:
        r = _git(self.root, "log", "-%d" % n, "--format=" + fmt, *([self.ref] if self.ref else []), "--", rel, timeout=60)
        return r.stdout.splitlines()

    def head(self) -> str:
        r = _git(self.root, "log", "-1", "--format=%h %cs", *([self.ref] if self.ref else []))
        return r.stdout.strip()


def as_tree(x, ref: str | None = None, fetch: bool = False) -> "Tree":
    """A Tree as it is, a path as a plain folder read from disk (ref None) or, with a ref, as a clone read at that ref."""
    return x if isinstance(x, Tree) else Tree(x, ref=ref, fetch=fetch)


def rel_suffix(p: str) -> str:
    return PurePosixPath(p).suffix
