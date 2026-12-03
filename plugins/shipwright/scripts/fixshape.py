#!/usr/bin/env python3
"""Does this change leave one decision in more than one place? Reads the code a change adds (TypeScript, Python and C#; tests excluded) and
reports three shapes, whatever the names are:

  - REPEAT: a compound condition the change adds (`a && b`, `x or not y`) that is also written somewhere else in the repo, compared after
    dropping the receivers (`this.facade.callStarted()` and `self.callStarted()` are the same decision). The fix is one method that decides,
    called from both places; a copy left in a sibling feature is the usual case.
  - MODE: an added call that passes a literal mode (`true`/`false`, `True`/`False`, `Kind.MEMBER`) to a method whose other callers pass a
    different one or none: the callers choose what the method could read itself. An enum counts only when the method branches on it.
  - TWIN / WRAPPER: an added method beside a near-identical one in the same file, or whose body calls one (a wrapper that picks the argument).
    Names are a hint here, so these two shapes are kept narrow: the shorter name's words, in order, inside the longer, same first and last word.

Each finding is a question the author answers in code, or with a recorded reason when only the caller can know the fact. A decision the change
fixes in one place but leaves, in its OLD form, in a copy elsewhere is not visible to a text check: the rule text and the reviewers own that.
Built from fe-workspace PR 5031 (2026-12-03). Standard library only.
"""

from __future__ import annotations

import re

import integrity

LANGS = {".ts": "ts", ".tsx": "ts", ".py": "py", ".cs": "cs"}
TEST = re.compile(r"(\.(spec|test)\.tsx?$)|(\.d\.ts$)|((^|/)test_[^/]*\.py$)|(_test\.py$)|((^|/)tests?/)|(Tests?\.cs$)|(\.Tests?[./])|((^|/)[\w.]*Tests?(\.[\w]+)*/)|((^|/)conftest\.py$)", re.I)
PATHSPEC = {"ts": ["*.ts", "*.tsx"], "py": ["*.py"], "cs": ["*.cs"]}
KEYWORDS = {"if", "for", "while", "switch", "catch", "function", "constructor", "return", "new", "await", "typeof", "using", "lock", "foreach",
            "elif", "not", "and", "or", "in", "is", "def", "class", "true", "false", "null", "undefined", "none", "self", "this"}
# calls whose literal argument is the value, not a mode
VALUE_CALLS = {"set", "next", "emit", "setValue", "patchValue", "update", "toggle", "of", "resolve", "reject", "setItem", "mockReturnValue",
               "mockResolvedValue", "enable", "disable", "focus", "scrollIntoView", "cloneNode", "addEventListener", "removeEventListener",
               "setAttribute", "toggleAttribute", "markAsTouched", "markAsDirty", "markAsPristine", "toBe", "toEqual", "toHaveBeenCalledWith",
               "subscribe", "pipe", "filter", "map", "startWith", "apply", "call", "bind", "get", "getattr", "setattr", "append", "add", "put",
               "Add", "Set", "Equal", "AreEqual", "IsTrue", "IsFalse", "Should", "Be", "Returns", "SetValue", "push", "includes"}
IDENT = r"[A-Za-z_$][\w$]*"
METHOD = {
    "ts": re.compile(r"^\s*(?:(?:public|protected|private|static|async|override|readonly)\s+)*(" + IDENT + r")\s*\("),
    "py": re.compile(r"^\s*(?:async\s+)?def\s+(\w+)\s*\("),
    "cs": re.compile(r"^\s*(?:\[[^\]]*\]\s*)*(?:(?:public|private|protected|internal|static|async|virtual|override|sealed|abstract|new)\s+)+"
                     r"[\w<>\[\],.?\s]+?\s+(\w+)\s*(?:<[^>]*>)?\s*\("),
}
BOOLS = {"true": "true", "false": "false", "True": "true", "False": "false"}
ENUM_MEMBER = re.compile(r"^[A-Z]\w*\.[A-Z]\w*$")


def lang_of(path: str):
    for ext, lang in LANGS.items():
        if path.endswith(ext):
            return lang
    return None


def is_code(path: str) -> bool:
    return lang_of(path) is not None and not TEST.search(path)


def words(name: str) -> list:
    return [w.lower() for part in name.split("_") for w in re.findall(r"[A-Z]?[^A-Z]*", part) if w]


def within(short: str, long: str) -> bool:
    """The words of `short` appear in order inside `long`, which has more words, and both share the first and the last word."""
    s, lw = words(short), words(long)
    if short == long or len(s) < 2 or len(s) >= len(lw) or s[0] != lw[0] or s[-1] != lw[-1]:
        return False
    it = iter(lw)
    return all(w in it for w in s)


# ---------------------------------------------------------------- reading the code
def _strip_strings(s: str) -> str:
    """String literals blanked to the same length, so brackets inside them do not count and indexes still match the original line."""
    return re.sub(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"|`(?:[^`\\]|\\.)*`", lambda m: m.group(0)[0] + "_" * (len(m.group(0)) - 2) + m.group(0)[-1], s)


def _close(s: str, i: int):
    """Index of the bracket closing the one at s[i], on this line, or None."""
    depth, pairs = 0, {"(": ")", "[": "]", "{": "}"}
    for j in range(i, len(s)):
        if s[j] in pairs:
            depth += 1
        elif s[j] in ")]}":
            depth -= 1
            if depth == 0:
                return j
    return None


def _split_args(s: str) -> list:
    out, depth, cur = [], 0, ""
    for c in s:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
    if cur.strip():
        out.append(cur.strip())
    return out


def normalize(expr: str) -> str:
    """A condition without receivers, spaces or language spelling: `!this.f.isOn() && self.ready` and `not is_on() and ready` style alike."""
    e = " " + expr + " "
    e = re.sub(r"\bnot\s+", "!", e)
    e = re.sub(r"\s+and\s+", "&&", e)
    e = re.sub(r"\s+or\s+", "||", e)
    e = re.sub(r"(?:" + IDENT + r"\??\.)+(?=" + IDENT + ")", "", e)
    return re.sub(r"\s+", "", e)


def is_decision(expr: str) -> bool:
    """A condition worth deciding in one place: two or more clauses, and at least one that is more than a guard on a local value
    (`x`, `!x`, `x.length > 0`, `Array.isArray(x)`, `x === null`). A read of a member (`this.f.started`, `self.ready`) or a call is a fact."""
    parts = [x.strip() for x in re.split(r"&&|\|\||\band\b|\bor\b", expr) if x.strip()]
    if len(parts) < 2:
        return False
    if re.search(r"(\|\||\bor\b)\s*(['\"`][^'\"`]*['\"`]|-?\d+(\.\d+)?|true|false|True|False|null|None|undefined|\[\]|\{\})\s*\)?$", expr):
        return False      # `x || 'Coach'`: a default value, not a decision

    def trivial(x):
        x = re.sub(r"^(!|not\s+)+", "", x).strip().strip("()").strip()
        x = re.sub(r"^(!|not\s+)+", "", x).strip()
        return bool(re.match(r"^" + IDENT + r"$", x) or re.match(r"^(['\"`].*['\"`]|\d+(\.\d+)?|true|false|True|False|null|None|undefined|\[\]|\{\})$", x) or re.search(r"\.length\b|\blen\(|\.Count\b|\.Any\(\)|isArray\(|isinstance\(", x)
                    or re.match(r"^" + IDENT + r"\s*(===|!==|==|!=|is not|is)\s*(null|undefined|None|''|\"\"|0)$", x))
    lits = [re.match(r"^(" + IDENT + r"(?:\." + IDENT + r")*)\s*(===|!==|==|!=)\s*(['\"].*['\"]|\w+\.\w+)$", x) for x in parts]
    if all(lits) and len({m.group(1) for m in lits}) == 1:      # one value compared with a list of literals (`key === 'Enter' || key === ','`)
        return False
    return any(not trivial(x) for x in parts)


def conditions(line: str, lang: str) -> list:
    """The compound conditions on one line: an `if`/`while` test, or the right side of an assignment or `return`, holding `&&`/`||`/`and`/`or`."""
    raw = line.split("//")[0] if lang != "py" else line.split("#")[0]
    s = _strip_strings(raw)
    found = []
    for m in re.finditer(r"\b(?:if|while)\s*\(", s):
        j = _close(s, m.end() - 1)
        if j:
            found.append(raw[m.end():j])
    m = re.match(r"^\s*(?:el)?if\s+(.+):\s*$", s) if lang == "py" else None
    if m:
        found.append(raw[m.start(1):m.end(1)])
    m = re.search(r"(?:[^=!<>]=(?![=>])|\breturn\b)\s*(.+?);?\s*$", s)
    if m and not re.search(r"\b(?:if|while)\s*\(", s) and "=>" not in s[:m.start(1)]:
        found.append(raw[m.start(1):m.end(1)])
    out = []
    for c in found:
        c = c.strip().rstrip(";,").strip()
        if "=>" in c or "lambda" in c:
            continue
        m = re.match(r"^" + IDENT + r"(?:\." + IDENT + r")*\s*\(", c)
        if m and _close(c, m.end() - 1) == len(c) - 1:      # a call whose arguments hold the operator, not a condition
            continue
        if not re.search(r"&&|\|\||\band\b|\bor\b", c):
            continue
        ids = {x for x in re.findall(IDENT, normalize(c)) if x.lower() not in KEYWORDS}
        if len(ids) >= 2 and len(normalize(c)) >= 15 and is_decision(c):
            out.append(c)
    return out


def literal_calls(line: str):
    """(method, position, value) for each call on the line whose argument at `position` is a literal mode (a bool or `Kind.MEMBER`).
    Python keyword arguments use the keyword as the position."""
    s = _strip_strings(line)
    for m in re.finditer(r"(?:^|[^\w$])(" + IDENT + r")\s*\(", s):
        name = m.group(1)
        if name in VALUE_CALLS or name.lower() in KEYWORDS or len(words(name)) < 2 or name[:1].isupper() and not re.match(r"^[A-Z]\w*Async$|^[A-Z][a-z]+[A-Z]", name):
            continue
        j = _close(s, m.end() - 1)
        if j is None:
            continue
        for i, a in enumerate(_split_args(s[m.end():j])):
            key, val = i, a
            kw = re.match(r"^(\w+)\s*=\s*(.+)$", a)
            if kw and "==" not in a:
                key, val = kw.group(1), kw.group(2).strip()
            if val in BOOLS:
                yield name, key, BOOLS[val], "bool"
            elif ENUM_MEMBER.match(val):
                yield name, key, val, "enum"


def call_sites(text: str, name: str):
    """(line number, args) for each call of `name` in a text, skipping its declarations."""
    pat = re.compile(r"(?:^|[^\w$])" + re.escape(name) + r"\s*\(")
    for n, raw in enumerate(text.splitlines(), 1):
        s = _strip_strings(raw)
        if re.match(r"^\s*(?:(?:public|protected|private|static|async|override|internal|virtual|def)\s+)", s) and re.search(r"\b" + re.escape(name) + r"\s*\(", s) and not re.search(r"[.=]\s*" + re.escape(name) + r"\s*\(", s):
            continue
        for m in pat.finditer(s):
            j = _close(s, m.end() - 1)
            if j is not None:
                yield n, _split_args(s[m.end():j])


def methods(src: list, lang: str) -> list:
    """(line, name, parameter text) of each method declared in a file; a signature may run over a few lines."""
    out = []
    for i, line in enumerate(src):
        m = METHOD[lang].match(line)
        if not m or m.group(1) in KEYWORDS or (lang != "py" and re.search(r"=\s*$|^\s*return\b", line)):
            continue
        sig = " ".join(src[i:i + 6])
        k = sig.find("(", m.end(1))
        j = _close(sig, k) if k >= 0 else None
        if j is None:
            continue
        rest = sig[j + 1:].lstrip()
        if lang == "py" and not re.match(r"^(->[^:]*)?:", rest):
            continue
        if lang != "py" and not re.match(r"^(:[^{;=]*)?(\{|=>)", rest) and not (lang == "cs" and re.match(r"^(where[^{]*)?(\{|=>)", rest)):
            continue
        out.append((i + 1, m.group(1), sig[k + 1:j]))
    return out


def is_private(line: str, name: str, lang: str) -> bool:
    return bool(re.search(r"\bprivate\b", line)) or (lang == "py" and name.startswith("_") and not name.startswith("__"))


def _body(src: list, start: int, decls: list) -> list:
    nxt = [ln for ln, _, _ in decls if ln > start]
    end = min(nxt[0] - 1 if nxt else len(src), start + 40)
    return src[start:end]


# ---------------------------------------------------------------- the three shapes
def analyze(diff: str, repo) -> list:
    """Findings from a `git diff -U0` text. `repo.read(path)` gives a file at the head (or None); `repo.grep(token, lang)` gives
    (path, line, text) for code lines of that language holding `token` (tests excluded)."""
    findings, seen = [], set()

    def add(f):
        if f not in seen:
            seen.add(f)
            findings.append(f)
    for path, lines in sorted(added_lines(diff).items()):
        lang = lang_of(path)
        if not is_code(path):
            continue
        text = repo.read(path)
        if text is None:
            continue
        src = text.splitlines()
        decls = methods(src, lang)
        old = repo.read_base(path) or ""
        old_src = old.splitlines()
        old_conds = {normalize(c) for x in old_src for c in conditions(x, lang)}
        old_calls = {t for x in old_src for t in literal_calls(x)}
        old_names = {n for _, n, _ in methods(old_src, lang)}
        # REPEAT
        for ln in sorted(lines):
            if ln > len(src):
                continue
            for c in conditions(src[ln - 1], lang):
                key = normalize(c)
                if key in old_conds:          # already in this file before the change (moved or reformatted)
                    continue
                ids = sorted({x for x in re.findall(IDENT, key) if x.lower() not in KEYWORDS}, key=len, reverse=True)
                for p, n, t in repo.grep(ids[0], lang):
                    if (p, n) == (path, ln):
                        continue
                    if any(normalize(o) == key for o in conditions(t, lang)):
                        add("REPEAT %s:%d the decision `%s` is also written at %s:%d: decide it once, in one method, and call that from both"
                            % (path, ln, c.strip()[:80], p, n))
                        break
        # MODE
        for ln in sorted(lines):
            if ln > len(src) or re.match(r"\s*(//|/\*|\*|#)", src[ln - 1]):
                continue
            if any(ln == d for d, _, _ in decls):
                continue
            for name, pos, val, kind in literal_calls(src[ln - 1]):
                if (name, pos, val, kind) in old_calls:
                    continue
                values = {}
                files = {p for p, _, _ in repo.grep(name + "(", lang)} | {path}
                for p in sorted(files):
                    for n, args in call_sites(repo.read(p) or "", name):
                        if isinstance(pos, int):
                            v = args[pos] if pos < len(args) else "(left out)"
                        else:
                            hit = [a.split("=", 1)[1].strip() for a in args if re.match(r"^" + pos + r"\s*=", a)]
                            v = hit[0] if hit else "(left out)"
                        v = BOOLS.get(v, v)
                        if v in ("true", "false", "(left out)") or ENUM_MEMBER.match(v):
                            values.setdefault(v, (p, n))
                if len(values) < 2 or not _branches_on(repo, name, pos, lang, forward=(kind == "bool")):
                    continue
                where = ", ".join("%s at %s:%d" % (v, p, n) for v, (p, n) in sorted(values.items()))
                add("MODE %s:%d callers choose `%s`'s mode (%s): let `%s` read that fact itself and give it one plain call" % (path, ln, name, where, name))
        # TWIN / WRAPPER: a new, short method that calls a near-identical method callers can reach and picks its argument
        for k, (ln, name, _) in enumerate(decls):
            if ln not in lines or name in old_names:      # only a method the change adds, not one it edits
                continue
            body = [b for b in _body(src, ln, decls) if b.strip() and b.strip() not in ("}", "{")]
            if len(body) > 4:
                continue
            assigned = {m.group(1) for b in body for m in [re.match(r"\s*(?:const|let|var)?\s*(" + IDENT + r")\s*(?::[^=]+)?=(?!=)\s*(.+)", b)]
                        if m and (re.search(r"&&|\|\||\band\b|\bor\b", m.group(2)) or re.match(r"\s*(!|not\s)", m.group(2)))}
            for off, b in enumerate(_body(src, ln, decls), ln + 1):
                for m in re.finditer(r"(" + IDENT + r")\s*\(", _strip_strings(b)):
                    c = m.group(1)
                    if not within(c, name) or any(n2 == c and is_private(src[l2 - 1], n2, lang) for l2, n2, _ in decls):
                        continue
                    j = _close(b, m.end() - 1)
                    args = _split_args(b[m.end():j]) if j else []
                    picks = [a for a in args if a.split("=")[-1].strip() in BOOLS or ENUM_MEMBER.match(a.split("=")[-1].strip()) or a.strip() in assigned]
                    if not picks:
                        continue
                    twin = next((l2 for l2, n2, _ in decls if n2 == c), None)
                    if twin:
                        add("TWIN %s:%d `%s` added next to `%s` (:%d) and picks its argument: one method should decide, delete the other" % (path, ln, name, c, twin))
                    else:
                        add("WRAPPER %s:%d `%s` wraps `%s` (:%d) and picks its argument: move the decision into `%s` and call it directly" % (path, ln, name, c, off, c))
                    break
    return findings


def _branches_on(repo, name: str, pos, lang: str, forward: bool = False) -> bool:
    """Whether the method `name`, as declared in the repo, uses the parameter at `pos` to choose behaviour: an `if`, `switch`/`match`, comparison
    or ternary on it, or (`forward`, for a boolean) handing it straight to another call. A method declared outside the repo (a library) never does,
    and neither does a name whose declarations (overloads, other classes) disagree on which parameter sits at `pos`: the caller's choice is unclear."""
    found = []
    for p in sorted({p for p, _, _ in repo.grep(name, lang)}):
        src = (repo.read(p) or "").splitlines()
        decls = methods(src, lang)
        for ln, n, params in decls:
            if n != name:
                continue
            names = [re.match(r"\s*(?:[\w<>\[\],.?]+\s+)*?(\w+)\s*$", re.split(r"[:=]", a)[0]).group(1) for a in _split_args(params)
                     if re.match(r"\s*(?:[\w<>\[\],.?]+\s+)*?(\w+)\s*$", re.split(r"[:=]", a)[0])]
            names = [x for x in names if x not in ("self", "cls")]
            param = pos if isinstance(pos, str) else (names[pos] if pos < len(names) else None)
            found.append((param, "\n".join(_body(src, ln, decls))))
    params = {x for x, _ in found}
    if not found or len(params) != 1 or None in params:
        return False
    param = params.pop()
    for _, body in found:
        if forward and re.search(r"\(\s*(?:[^()]*,\s*)?" + param + r"\s*[,)]", body):
            return True
        if re.search(r"(switch|match)\s*\(?\s*" + param + r"\b|\b" + param + r"\s*(===|!==|==|!=|\?)|(===|!==|==|!=)\s*" + param +
                     r"\b|\bif\s*\(?\s*!?\s*" + param + r"\b|\bif\s+(not\s+)?" + param + r"\b", body):
            return True
    return False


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


class Repo:
    """The worktree: files read from disk (so unstaged edits count), searched with `git grep` plus the new files git does not track yet."""

    def __init__(self, root, base=None):
        self.root = str(root)
        self.base = base
        self.untracked = [p for p in integrity._git(root, "ls-files", "--others", "--exclude-standard").stdout.split("\n") if is_code(p)]
        self._cache = {}

    def read(self, path):
        if path not in self._cache:
            try:
                with open("%s/%s" % (self.root, path), encoding="utf-8") as f:
                    self._cache[path] = f.read()
            except (OSError, UnicodeDecodeError):
                self._cache[path] = None
        return self._cache[path]

    def read_base(self, path):
        """The file before the change ("" for a new file)."""
        if not self.base:
            return ""
        r = integrity._git(self.root, "show", "%s:%s" % (self.base, path))
        return r.stdout if r.returncode == 0 else ""

    def grep(self, token: str, lang: str) -> list:
        r = integrity._git(self.root, "grep", "-n", "-I", "-F", "-e", token, "--", *PATHSPEC[lang])
        out = []
        for line in r.stdout.splitlines()[:400]:
            p, n, t = (line.split(":", 2) + ["", ""])[:3]
            if is_code(p) and lang_of(p) == lang and n.isdigit():
                out.append((p, int(n), t))
        for p in self.untracked:
            if lang_of(p) == lang:
                for n, t in enumerate((self.read(p) or "").splitlines(), 1):
                    if token in t:
                        out.append((p, n, t))
        return out


def check(root, base: str = "origin/main") -> list:
    """Findings for the work in `root` against the same diff point the integrity gate uses. Cannot read the diff: that is a finding (fails closed)."""
    mb = integrity.diff_point(root, base)
    if not mb:
        return ["the base branch %r cannot be resolved (merge-base failed): check the change for a decision written twice by hand" % base]
    d = integrity._git(root, "diff", "-U0", "--no-color", "-M", mb)
    if d.returncode != 0:
        return ["git diff failed (%s): check the change for a decision written twice by hand" % ((d.stderr or "").strip().splitlines() or ["unknown"])[0][:80]]
    repo = Repo(root, mb)
    extra = []
    for p in repo.untracked:      # a new file not yet staged is not in `git diff`: every line of it is added
        text = repo.read(p)
        if text is not None:
            extra.append("+++ b/%s\n@@ -0,0 +1,%d @@\n%s" % (p, len(text.splitlines()), "".join("+" + s + "\n" for s in text.splitlines())))
    return analyze(d.stdout + "\n" + "\n".join(extra), repo)
