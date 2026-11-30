#!/usr/bin/env python3
"""Did this change weaken the tests to get green? Compares the work (committed, staged and unstaged) with the merge-base of the base branch and reports, per finding:

  - more assertions removed than added in a test file (`assert`, `expect(`, `Assert.`, `.Should()`)
  - a skip marker added (`@pytest.mark.skip`, `xit(`, `it.skip`, `describe.skip`, `[Fact(Skip`, `[Ignore]` ...)
  - a deleted test file (a rename is not a deletion)
  - a lowered or removed coverage threshold in a config file

It counts lines, so a swap of a strong assertion for a weak one with the same count is not seen; the independent review is the backstop for that.
Fails closed: when the diff cannot be read, that is itself a finding. Standard library only. The patterns are written for this plugin; the idea of a deterministic guard is borrowed from dg-loop's integrity check.
"""

from __future__ import annotations

import re
import subprocess

TEST_PATH = re.compile(r"(\.(spec|test)\.(ts|tsx|js|jsx)$)|((^|/)test_[^/]*\.py$)|(_test\.py$)|((^|/)tests?/[^/]*\.(py|ts|js|cs)$)|(Tests?\.cs$)|(\.Tests?/)", re.IGNORECASE)
CONFIG_PATH = re.compile(r"(^|/)(jest\.config\.[a-z]+|vitest\.config\.[a-z]+|package\.json|pyproject\.toml|\.coveragerc|setup\.cfg|tox\.ini|codecov\.ya?ml|\.codecov\.ya?ml|Directory\.Build\.props|[^/]*\.runsettings)$", re.IGNORECASE)
ASSERT = re.compile(r"\bassert\b|\bexpect\s*\(|\bAssert\.|\.Should\s*\(", )
SKIP = re.compile(r"@pytest\.mark\.skip(?!if)|pytest\.skip\s*\(|\bxit\s*\(|\bxdescribe\s*\(|\bxtest\s*\(|\b(it|test|describe)\.skip\b|\[\s*Fact\s*\(\s*Skip|\[\s*Theory\s*\(\s*Skip|\[\s*Ignore\b|@unittest\.skip")
THRESHOLD = re.compile(r"(threshold|fail[_-]under|coverage|branches|functions|lines|statements|target)", re.IGNORECASE)
NUMBER = re.compile(r"([A-Za-z_\-\.]+)[\"']?\s*[:=]\s*(\d+(?:\.\d+)?)")


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True, timeout=120)


def is_repo(root) -> bool:
    """A git checkout with at least one commit: only then is there a diff to read. (A task worktree always is one.)"""
    r = _git(root, "rev-parse", "--is-inside-work-tree")
    return r.returncode == 0 and r.stdout.strip() == "true" and _git(root, "rev-parse", "--verify", "--quiet", "HEAD").returncode == 0


def _base(root, base: str):
    for ref in (base, base.replace("origin/", "", 1)):
        r = _git(root, "merge-base", "HEAD", ref)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    return None


def diff_point(root, base: str, main: str = "origin/main"):
    """What the branch's own change is measured from: the merge-base with BASE, and when BASE is not main (a stacked item) also main's, so main's
    own commits never count as this change. A stacked base that lags main, on a branch that took main in, made the gate count main's test changes
    as weakened tests (2026-11-30). When one merge-base contains the other, the newer one; when neither does, the tree of the two merged (git
    merge-tree); when they conflict, BASE's merge-base as before. None when BASE does not resolve."""
    mb = _base(root, base)
    if not mb or base in (main, main.replace("origin/", "", 1)):
        return mb
    mm = _base(root, main)
    if not mm or mm == mb or _git(root, "merge-base", "--is-ancestor", mm, mb).returncode == 0:
        return mb
    if _git(root, "merge-base", "--is-ancestor", mb, mm).returncode == 0:
        return mm
    r = _git(root, "merge-tree", "--write-tree", mb, mm)
    tree = (r.stdout or "").split("\n")[0].strip()
    return tree if r.returncode == 0 and tree else mb


def analyze(diff: str, status: str) -> list:
    """Findings from a `git diff -U0` text and a `git diff --name-status -M` text. Pure, so it is easy to test."""
    findings = []
    added = set()
    for ln in status.splitlines():
        parts = ln.split("\t")
        if parts and parts[0] == "D" and len(parts) > 1 and TEST_PATH.search(parts[1]):
            findings.append("%s: test file deleted" % parts[1])
        if parts and parts[0] == "A" and len(parts) > 1:
            added.add(parts[1])     # a new test file weakens nothing that was there (PD-135675: new evals skip when no model keys are set)
    path, per = "", {}
    for ln in diff.splitlines():
        if ln.startswith("+++ "):
            path = ln[6:] if ln[4:].startswith("b/") else ln[4:]
            continue
        if ln.startswith("--- "):
            if not ln.startswith("--- /dev/null"):
                path = ln[4:][2:] if ln[4:].startswith("a/") else ln[4:]
            continue
        if ln.startswith(("+", "-")) and not ln.startswith(("+++", "---")):
            per.setdefault(path, {"add": [], "del": []})["add" if ln[0] == "+" else "del"].append(ln[1:])
    for p, ch in per.items():
        if TEST_PATH.search(p):
            a = sum(1 for x in ch["add"] if ASSERT.search(x))
            d = sum(1 for x in ch["del"] if ASSERT.search(x))
            if d > a:
                findings.append("%s: %d assertion(s) removed, %d added" % (p, d, a))
            prev = ""
            for x in ch["add"]:
                conditional = re.match(r"\s*(el)?if\b.*:\s*$", prev) and re.search(r"\bpytest\.skip\s*\(", x)   # skipped only when a condition holds
                if SKIP.search(x) and p not in added and not conditional:
                    findings.append("%s: skip marker added: %s" % (p, x.strip()[:80]))
                prev = x
        if CONFIG_PATH.search(p):
            new = {}
            for x in ch["add"]:
                for k, v in NUMBER.findall(x):
                    if THRESHOLD.search(k) or THRESHOLD.search(x):
                        new[k] = float(v)
            for x in ch["del"]:
                for k, v in NUMBER.findall(x):
                    if (THRESHOLD.search(k) or THRESHOLD.search(x)) and float(v) > 0:
                        if k not in new:
                            findings.append("%s: coverage setting `%s` (%s) removed" % (p, k, v))
                        elif new[k] < float(v):
                            findings.append("%s: coverage threshold `%s` lowered from %g to %g" % (p, k, float(v), new[k]))
    return sorted(set(findings))


def check(root, base: str = "origin/main") -> list:
    """Findings for the work in `root` against `diff_point(root, base)`. Empty means clean. Cannot read the diff: that is a finding (fails closed)."""
    mb = diff_point(root, base)
    if not mb:
        return ["the base branch %r cannot be resolved (merge-base failed): inspect the test changes by hand" % base]
    d = _git(root, "diff", "-U0", "--no-color", "-M", mb)
    s = _git(root, "diff", "--name-status", "-M", mb)
    if d.returncode != 0 or s.returncode != 0:
        return ["git diff failed (%s): inspect the test changes by hand" % ((d.stderr or s.stderr).strip().splitlines() or ["unknown"])[0][:80]]
    return analyze(d.stdout, s.stdout)
