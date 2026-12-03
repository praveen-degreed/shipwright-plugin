#!/usr/bin/env python3
"""Did this change add a second way to do one job? Reads the TypeScript the change adds (spec and typing files excluded) and reports:

  - a method added next to a near-identical one in the same file (`stopAnyVoiceCall` beside `stopVoiceCall`): the shorter name's words appear
    in order inside the longer one, with the same first and last word
  - an added method whose body calls such a near-identical method (a wrapper that only picks the argument)
  - an added method declaration that takes a boolean parameter
  - added calls that pass a literal `true` or `false` (one finding per method per file)

Each is a lead the author answers: one method that decides from state it can read, every caller making one plain call, the extra method or
parameter deleted. A flag only the caller knows (a user choice, a route value) is a valid reason to record an override. Built from fe-workspace
PR 5031 (2026-12-03), where the first fix added `stopAnyVoiceCall()` beside `stopVoiceCall(flag)` and the person rejected it. Standard library only.
"""

from __future__ import annotations

import re

import integrity

TS_CODE = re.compile(r"\.ts$")
NOT_CODE = re.compile(r"\.(spec|test|d)\.ts$")
METHOD = re.compile(r"^\s*(?:(?:public|protected|private|static|async|override)\s+)*([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*(?::[^{=;]+)?\{\s*$")
NOT_METHOD = {"if", "for", "while", "switch", "catch", "function", "constructor", "return"}
CALL = re.compile(r"\.([A-Za-z_$][\w$]*)\(")
BOOL_PARAM = re.compile(r"\(([^)]*(?:[A-Za-z_$][\w$]*\s*\??\s*:\s*boolean|[A-Za-z_$][\w$]*\s*=\s*(?:true|false))[^)]*)\)")
FLAG_CALL = re.compile(r"\.([A-Za-z_$][\w$]*)\((?:[^()]*,\s*)?(true|false)\s*\)")
# framework and library calls whose boolean is the value, not a mode
VALUE_CALLS = {"set", "next", "emit", "setValue", "patchValue", "update", "toggle", "of", "resolve", "reject", "setItem", "mockReturnValue",
               "mockResolvedValue", "enable", "disable", "focus", "scrollIntoView", "cloneNode", "addEventListener", "removeEventListener",
               "setAttribute", "toggleAttribute", "markAsTouched", "markAsDirty", "toBe", "toEqual", "toHaveBeenCalledWith", "subscribe", "pipe",
               "filter", "map", "startWith", "apply", "call", "bind"}
SETTER = re.compile(r"^(set[A-Z]|toggle)")


def words(name: str) -> list:
    return [w.lower() for w in re.findall(r"[A-Z]?[^A-Z]*", name) if w]


def within(short: str, long: str) -> bool:
    """The words of `short` appear in order inside `long`, which has more words, and both share the first and the last word."""
    s, lw = words(short), words(long)
    if short == long or len(s) < 2 or len(s) >= len(lw) or s[0] != lw[0] or s[-1] != lw[-1]:
        return False
    it = iter(lw)
    return all(w in it for w in s)


def added_lines(diff: str) -> dict:
    """{path: {line numbers at the head}} for every added line of a `git diff -U0` text."""
    out, path, n = {}, "", 0
    for ln in diff.splitlines():
        if ln.startswith("+++ "):
            path = ln[6:] if ln[4:].startswith("b/") else ""
            continue
        m = re.match(r"^@@ -\S+ \+(\d+)", ln)
        if m:
            n = int(m.group(1))
            continue
        if ln.startswith("+") and path:
            out.setdefault(path, set()).add(n)
            n += 1
    return out


def analyze(diff: str, read) -> list:
    """Findings from a `git diff -U0` text; `read(path)` returns a file's text at the head (or None). Pure apart from `read`, so it is easy to test."""
    findings = []
    for path, lines in sorted(added_lines(diff).items()):
        if not TS_CODE.search(path) or NOT_CODE.search(path):
            continue
        text = read(path)
        if text is None:
            continue
        src = text.splitlines()
        methods = [(i + 1, m.group(1)) for i, s in enumerate(src) for m in [METHOD.match(s)] if m and m.group(1) not in NOT_METHOD]
        for k, (ln, name) in enumerate(methods):
            if ln not in lines:
                continue
            twin = next(((l2, n2) for l2, n2 in methods if n2 != name and (within(n2, name) or within(name, n2))), None)
            if twin:
                findings.append("%s:%d `%s` added next to `%s` (:%d): one method should decide, delete the other" % (path, ln, name, twin[1], twin[0]))
            else:
                end = min(methods[k + 1][0] - 1 if k + 1 < len(methods) else len(src), ln + 30)
                for bl in range(ln + 1, end + 1):
                    called = next((c for c in CALL.findall(src[bl - 1]) if within(c, name)), None)
                    if called:
                        findings.append("%s:%d `%s` wraps `%s` (:%d): move the decision into `%s` and call it directly" % (path, ln, name, called, bl, called))
                        break
            if BOOL_PARAM.search(src[ln - 1]) and not SETTER.match(name):
                findings.append("%s:%d `%s` takes a boolean parameter: if the method can read that fact itself, drop the parameter" % (path, ln, name))
        flags = {}
        for ln in sorted(lines):
            if ln > len(src) or re.match(r"\s*(//|/\*|\*)", src[ln - 1]):
                continue
            for name, _ in FLAG_CALL.findall(src[ln - 1]):
                if name not in VALUE_CALLS:
                    flags.setdefault(name, []).append(ln)
        for name, at in flags.items():
            findings.append("%s:%d `%s(true|false)` called with a literal flag%s: if `%s` can read that fact itself, callers make one plain call" % (
                path, at[0], name, " (also %s)" % " ".join(":%d" % x for x in at[1:]) if len(at) > 1 else "", name))
    return findings


def check(root, base: str = "origin/main") -> list:
    """Findings for the work in `root` against the same diff point the integrity gate uses. Cannot read the diff: that is a finding (fails closed)."""
    mb = integrity.diff_point(root, base)
    if not mb:
        return ["the base branch %r cannot be resolved (merge-base failed): check the change for a second entry point by hand" % base]
    d = integrity._git(root, "diff", "-U0", "--no-color", "-M", mb)
    if d.returncode != 0:
        return ["git diff failed (%s): check the change for a second entry point by hand" % ((d.stderr or "").strip().splitlines() or ["unknown"])[0][:80]]

    def read(path):
        try:
            with open("%s/%s" % (root, path), encoding="utf-8") as f:
                return f.read()
        except (OSError, UnicodeDecodeError):
            return None
    # a new file not yet staged is not in `git diff`: every line of it is added
    new = integrity._git(root, "ls-files", "--others", "--exclude-standard").stdout.split("\n")
    extra = []
    for p in (x for x in new if TS_CODE.search(x) and not NOT_CODE.search(x)):
        text = read(p)
        if text is not None:
            extra.append("+++ b/%s\n@@ -0,0 +1,%d @@\n%s" % (p, len(text.splitlines()), "".join("+" + s + "\n" for s in text.splitlines())))
    return analyze(d.stdout + "\n" + "\n".join(extra), read)
