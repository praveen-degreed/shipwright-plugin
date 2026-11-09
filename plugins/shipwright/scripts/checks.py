"""The checkers that read a report, plan, pack, playbook or surface list and return what is wrong with it, checking cited lines on disk. Stdlib only."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from common import (KEY_RE, MAX_VERIFIER_ROUNDS, HOW_SURE, VERDICTS, REPRO_STATUS, CONFIDENCE, SECRET_WORDS, NAME_RE, home)  # noqa: F401


def _safe_rel(path: str) -> bool:
    p = path.replace("\\", "/")
    return bool(p) and not p.startswith("/") and ".." not in p.split("/") and "\x00" not in p


def _check_ref(ref: dict, roots: dict, where: str) -> list:
    path, repo, line = ref.get("path", ""), ref.get("repo", ""), ref.get("line")
    label = "%s: %s%s%s" % (where, repo + ":" if repo else "", path, ":%s" % line if line else "")
    if not isinstance(path, str) or not _safe_rel(path):
        return ["%s is not a safe relative path" % label]
    root = roots.get(repo)
    if root is None:
        return ["%s: no checkout for repo %r to verify against" % (label, repo)]
    target = (Path(root) / path)
    try:
        inside = target.resolve().is_relative_to(Path(root).resolve()) if hasattr(Path, "is_relative_to") else str(target.resolve()).startswith(str(Path(root).resolve()))
    except OSError:
        inside = False
    if not inside or not target.is_file():
        return ["%s does not exist" % label]
    if line:
        try:
            n = len(target.read_text("utf8", "replace").splitlines())
        except OSError:
            return ["%s cannot be read" % label]
        if line > n:
            return ["%s is past the end of the file (%d lines)" % (label, n)]
    quote = ref.get("quote")
    if isinstance(quote, str) and quote.strip():              # optional: the exact words of the cited line; a line that does not say it is a wrong citation
        lines = target.read_text("utf8", "replace").splitlines()
        window = lines[max(0, (line or 1) - 4):(line or 0) + 3] if line else lines
        if " ".join(quote.split()) not in " ".join(" ".join(window).split()):
            return ["%s: the quote is not at the cited line (within 3 lines): \"%s\"" % (label, quote.strip()[:60])]
    return []


def lint_report(r: dict, roots: dict) -> list:
    """Everything that stops a triage report from being accepted. Empty means it may go to the human."""
    p = []
    if not isinstance(r, dict):
        return ["the report must be a JSON object"]
    for field in ("ticket", "verdict", "summary"):
        if not r.get(field):
            p.append("missing %r" % field)
    if r.get("verdict") not in VERDICTS:
        p.append("verdict must be one of %s" % ", ".join(VERDICTS))
    confidence = r.get("confidence", "low")
    if confidence not in CONFIDENCE:
        p.append("confidence must be high, medium or low")
    claims = r.get("claims") or []
    for i, c in enumerate(claims):
        hs = c.get("how_sure")
        if not isinstance(hs, int) or not 1 <= hs <= 5:
            p.append("claim %d: how_sure must be 1 to 5" % i)
            continue
        if not c.get("text"):
            p.append("claim %d has no text" % i)
        if hs >= 2 and not c.get("evidence"):
            p.append("claim %d says '%s' but cites no evidence" % (i, HOW_SURE[hs]))
        for ref in c.get("evidence") or []:
            p += _check_ref(ref, roots, "claim %d" % i)
    objections = r.get("objections") or []
    for j, o in enumerate(objections):
        if not isinstance(o.get("claim"), int) or o["claim"] >= len(claims) or o["claim"] < 0:
            p.append("objection %d refers to claim %s, which does not exist" % (j, o.get("claim")))
        for ref in o.get("evidence") or []:
            p += _check_ref(ref, roots, "objection %d" % j)
    rounds = r.get("verifier_rounds", 0)
    if not isinstance(rounds, int) or rounds < 0 or rounds > MAX_VERIFIER_ROUNDS:
        p.append("verifier_rounds must be 0 to %d" % MAX_VERIFIER_ROUNDS)
    open_objections = [o for o in objections if not o.get("resolved") and o.get("evidence")]
    if confidence == "high":
        if not claims or any(isinstance(c.get("how_sure"), int) and c["how_sure"] < 3 for c in claims):
            p.append("confidence is high but a claim is only 'said so' or 'pointed at the line', or there are none")
        if open_objections:
            p.append("confidence is high with an unresolved objection that has evidence")
    repro = r.get("reproduction") or {}
    status = repro.get("status", "not_attempted")
    if status not in REPRO_STATUS:
        p.append("reproduction.status must be one of %s" % ", ".join(REPRO_STATUS))
    verdict = r.get("verdict")
    if verdict == "reproduced" and (status != "reproduced" or not repro.get("evidence")):
        p.append("verdict is reproduced but the reproduction has no 'reproduced' status with evidence")
    if verdict == "not_reproduced" and status not in ("not_reproduced", "blocked"):
        p.append("verdict is not_reproduced but no reproduction attempt says so")
    if verdict not in ("not_a_bug", "needs_data") and r.get("root_cause") and not r.get("competing_explanations"):
        p.append("a root cause is claimed with no competing explanation considered")
    questions = r.get("questions") or []
    unanswered = [q for q in questions if not (q.get("answer") or "").strip()]
    if unanswered and verdict != "needs_data":
        p.append("%d question(s) are unanswered: record the answer, or 'I don't know'" % len(unanswered))
    if any((q.get("answer") or "").strip() and not q.get("answered_by") for q in questions):
        p.append("an answer has no named person: answers are the human's own, never the agent's")
    return p


KINDS = ("existing", "open_source", "paid", "build")


def lint_research(r: dict, roots: dict) -> list:
    """A feature research report: what the code already offers, outside options, how each was validated, a recommendation."""
    p = []
    if not isinstance(r, dict):
        return ["the report must be a JSON object"]
    for f in ("ticket", "summary"):
        if not r.get(f):
            p.append("missing %r" % f)
    current = r.get("current") or []
    if not current:
        p.append("'current' is empty: say what the code already offers, with file and line, before looking outside")
    for i, c in enumerate(current):
        if not c.get("what"):
            p.append("current %d has no 'what'" % i)
        p += _check_ref(c, roots, "current %d" % i)
    cands = r.get("candidates") or []
    names = set()
    if len(cands) < 2:
        p.append("compare at least two candidates (existing code, open source, paid, or build)")
    for i, c in enumerate(cands):
        where = "candidate %d" % i
        if not c.get("name"):
            p.append("%s has no name" % where)
        names.add(c.get("name"))
        if c.get("kind") not in KINDS:
            p.append("%s: kind must be one of %s" % (where, ", ".join(KINDS)))
        if c.get("kind") in ("open_source", "paid"):
            if not str(c.get("source", "")).startswith("https://"):
                p.append("%s: needs an https source (docs, registry or vendor page)" % where)
            if not c.get("license_or_price"):
                p.append("%s: needs the license (open source) or the price (paid), as the source states it" % where)
            if not c.get("version_or_release"):
                p.append("%s: needs the version or last release date" % where)
        for f in ("fit", "risks"):
            if not c.get(f):
                p.append("%s: missing %r" % (where, f))
        if c.get("notes") and not Path(os.path.expanduser(str(c["notes"]))).is_file():
            p.append("%s: notes file %s does not exist" % (where, c["notes"]))
        v = c.get("validation") or {}
        if v.get("method") not in ("docs", "spike", "trial", "code_read"):
            p.append("%s: validation.method must be docs, spike, trial or code_read" % where)
        if not isinstance(v.get("how_sure"), int) or not 1 <= v["how_sure"] <= 5:
            p.append("%s: validation.how_sure must be 1 to 5" % where)
        elif v["how_sure"] >= 3 and v.get("method") == "docs" and v["how_sure"] > 3:
            p.append("%s: reading docs alone cannot be above 3; run a spike or trial" % where)
    rec = r.get("recommendation") or {}
    if rec.get("choice") not in names:
        p.append("recommendation.choice must name one of the candidates")
    if not rec.get("reason"):
        p.append("recommendation has no reason")
    chosen = next((c for c in cands if c.get("name") == rec.get("choice")), {})
    if chosen.get("kind") in ("open_source", "paid") and rec.get("needs_human_approval") is not True:
        p.append("a new dependency or paid service must set recommendation.needs_human_approval to true")
    if chosen.get("kind") == "paid" and not rec.get("cost_note"):
        p.append("a paid option needs a cost_note (what it costs and who would pay)")
    if isinstance(chosen.get("validation", {}).get("how_sure"), int) and chosen["validation"]["how_sure"] < 3 and not rec.get("unvalidated_flag"):
        p.append("the recommended option is validated below level 3; validate it or set unvalidated_flag")
    if not r.get("not_checked"):
        p.append("list what was not checked (even if short)")
    return p


PLAYBOOK_LISTS = ("gates", "ci_only", "experts", "rules", "never")


def lint_playbook(pb: dict, root) -> list:
    """A repo playbook: gates, experts and rules, each tied to a real file and line in that repo."""
    p = []
    if not isinstance(pb, dict):
        return ["the playbook must be a JSON object"]
    repo = pb.get("repo")
    if not repo:
        return ["missing 'repo'"]
    if not pb.get("base_branch"):
        p.append("missing 'base_branch'")
    if pb.get("pr_title_pattern"):
        try:
            re.compile(pb["pr_title_pattern"])
        except re.error as e:
            p.append("pr_title_pattern is not a valid regex: %s" % e)
    roots = {repo: root}
    for kind in PLAYBOOK_LISTS:
        for i, item in enumerate(pb.get(kind) or []):
            where = "%s %d" % (kind, i)
            if kind == "gates":
                if not item.get("name") or not item.get("cmd"):
                    p.append("%s needs a name and a cmd" % where)
                elif re.search(r"(password|passwd|api_?key|token|secret)\s*[=:]|bearer\s+\S|://[^/\s]*:[^/\s@]*@", item["cmd"], re.IGNORECASE):
                    p.append("%s: a command must not carry credentials" % where)
                elif re.search(r"\b(push|publish|deploy|merge)\b", item["cmd"]):
                    p.append("%s: a gate must not push, publish, deploy or merge" % where)
            elif not (item.get("rule") or item.get("name")):
                p.append("%s has no text" % where)
            src = item.get("source") or {}
            if not src.get("path"):
                p.append("%s cites no source" % where)
            else:
                p += _check_ref({"repo": repo, "path": src["path"], "line": src.get("line")}, roots, where)
    for i, c in enumerate(pb.get("conformance") or []):
        w = "conformance %d" % i
        if not c.get("name") or not (c.get("forbid") or (c.get("trigger") and c.get("require"))):
            p.append("%s needs a name and either forbid, or trigger plus require" % w)
        for key in ("forbid", "trigger", "require"):
            if c.get(key):
                try:
                    re.compile(c[key])
                except re.error as e:
                    p.append("%s: %s is not a valid regex: %s" % (w, key, e))
        src = c.get("source") or {}
        if not src.get("path"):
            p.append("%s cites no source rule" % w)
        else:
            p += _check_ref({"repo": repo, "path": src["path"], "line": src.get("line")}, roots, w)
            if not src.get("quote"):
                p.append("%s: the cited rule needs a `quote` (a few words that appear at the cited line)" % w)
            elif src.get("line") and not _symbol_near(root, src["path"], src["line"], src["quote"], span=1):
                p.append("%s: the quote %r is not at %s:%s (the line moved, or the rule is not there)" % (w, src["quote"], src["path"], src["line"]))
    le = pb.get("local_env")
    if le is not None:
        for k in ("provider", "source", "up", "needs", "cautions"):
            if not le.get(k):
                p.append("local_env needs %r" % k)
        if le.get("source") and not str(le["source"]).startswith("https://"):
            p.append("local_env.source must start with an https URL")
        if any(w in json.dumps(le).lower() for w in ("ghp_", "xoxb-", "password=", "token=")):
            p.append("local_env must not carry a credential")
    for i, at in enumerate(pb.get("acceptance_tools") or []):
        if not (at.get("name") and at.get("use_when") and at.get("needs") and str(at.get("source", "")).startswith("https://")):
            p.append("acceptance_tools %d needs name, use_when, needs and an https source" % i)
    if not pb.get("gates"):
        p.append("no gates: a playbook with nothing to run locally is not useful (say why in ci_only)")
    bv = pb.get("browser_verify") or {}
    if bv.get("how") and (bv.get("source") or {}).get("path"):
        p += _check_ref({"repo": repo, "path": bv["source"]["path"], "line": bv["source"].get("line")}, roots, "browser_verify")
    return p


def playbook_warnings(pb: dict, root) -> list:
    """Soft check: a gate's command should appear within 3 lines of the line it cites. A miss is a warning, not a rejection
    (a command may be assembled from scripts), so a person looks at it."""
    out = []
    for i, g in enumerate(pb.get("gates") or []):
        src = g.get("source") or {}
        try:
            lines = (Path(root) / src["path"]).read_text("utf8", "replace").splitlines()
            near = " ".join(lines[max(0, src["line"] - 4): src["line"] + 3])
        except (OSError, KeyError, TypeError):
            continue
        words = (g.get("cmd") or "").split()[:2]
        if words and not all(w in near for w in words):
            out.append("gate %d (%s): %r is not near %s:%s" % (i, g.get("name"), " ".join(words), src.get("path"), src.get("line")))
    return out


def _symbol_near(root, path: str, line, symbol: str, span: int = 5) -> bool:
    try:
        lines = (Path(root) / path).read_text("utf8", "replace").splitlines()
        return symbol in " ".join(lines[max(0, int(line) - 1 - span): int(line) + span])
    except (OSError, TypeError, ValueError):
        return False


def lint_pack(pack: dict, root, roots_all: dict = None) -> list:
    """A repo knowledge pack: per area, public interface, invariants and side effects, each cited to file and line, with the
    symbol actually present near the line. Nothing inferred from file or directory names."""
    p = []
    if not isinstance(pack, dict):
        return ["the pack must be a JSON object"]
    repo = pack.get("repo")
    for f in ("repo", "commit", "area", "summary"):
        if not pack.get(f):
            p.append("missing %r" % f)
    roots = {repo: root}
    for i, c in enumerate(pack.get("contracts") or []):
        where = "contract %d (%s)" % (i, c.get("path", "?"))
        if not c.get("path"):
            p.append("%s has no path" % where)
        for kind in ("interface", "invariants", "side_effects"):
            items = c.get(kind)
            if not items:
                p.append("%s: %s is empty (write [{\"text\": \"None\"}] when the code has none)" % (where, kind))
                continue
            for j, it in enumerate(items):
                if it.get("text") == "None" and len(items) == 1:
                    # a "None" is a claim about the whole file: prove the whole file was read
                    try:
                        total = len((Path(root) / c.get("path", "")).read_text("utf8", "replace").splitlines())
                    except OSError:
                        total = None
                    if total is not None and (not isinstance(c.get("lines_read"), int) or c["lines_read"] < total):
                        p.append("%s: %s is None, but lines_read %s is less than the file's %d lines (read the whole file, then set lines_read)" % (where, kind, c.get("lines_read"), total))
                    continue
                cite = it.get("cite") or {}
                if not (it.get("symbol") or it.get("text")) or not cite.get("path"):
                    p.append("%s: %s %d needs a symbol or text and a cite" % (where, kind, j))
                    continue
                p += _check_ref({"repo": repo, "path": cite["path"], "line": cite.get("line")}, roots, "%s %s %d" % (where, kind, j))
                sym = it.get("symbol")
                if sym and cite.get("line") and not _symbol_near(root, cite["path"], cite["line"], sym):
                    p.append("%s: symbol %r is not near %s:%s" % (where, sym, cite["path"], cite["line"]))
                route = it.get("route")
                if route and cite.get("line"):
                    parts = str(route).split()
                    path_part = parts[-1] if parts else ""
                    if not path_part or not _symbol_near(root, cite["path"], cite["line"], path_part, span=6):
                        p.append("%s: route %r (its path %r) is not near %s:%s" % (where, route, path_part, cite["path"], cite["line"]))
    for i, x in enumerate(pack.get("cross_repo") or []):
        w = "cross_repo %d" % i
        cite = x.get("cite") or {}
        other = (roots_all or {}).get(x.get("repo"))
        if not x.get("repo") or not x.get("text") or not cite.get("path"):
            p.append("%s needs repo, text and a cite" % w)
        elif other is None:
            p.append("%s: no checkout for repo %r to verify against (say it was not read in not_read instead)" % (w, x.get("repo")))
        else:
            p += _check_ref({"repo": x["repo"], "path": cite["path"], "line": cite.get("line")}, {x["repo"]: other}, w)
    if not pack.get("contracts"):
        p.append("no contracts: map at least the area's public interface")
    return p


def pack_status(pack: dict, root, run=subprocess.run) -> list:
    """Cited files that changed since the commit the pack was made from: the pack is stale for those."""
    r = run(["git", "diff", "--name-only", "%s..HEAD" % pack.get("commit", "")], cwd=root, capture_output=True, text=True)
    if r.returncode != 0:
        return ["cannot compare with commit %s: %s" % (pack.get("commit"), (r.stderr or "").strip()[:100])]
    changed = set(r.stdout.split())
    cited = {c.get("path") for c in pack.get("contracts", [])}
    for c in pack.get("contracts", []):
        for kind in ("interface", "invariants", "side_effects"):
            cited |= {(it.get("cite") or {}).get("path") for it in c.get(kind, [])}
    return sorted(x for x in cited if x in changed)


SURFACE_LAYERS = ("fe", "api", "db", "test", "config", "docs", "infra")


def lint_surfaces(r: dict, roots: dict) -> list:
    """Ticket -> surfaces it changes, work items with dependencies, and open questions answered from code or handed to the human."""
    p = []
    if not isinstance(r, dict):
        return ["the file must be a JSON object"]
    for f in ("ticket", "summary"):
        if not r.get(f):
            p.append("missing %r" % f)
    surfaces = r.get("surfaces") or []
    if not surfaces:
        p.append("no surfaces: say what this ticket changes (or that it changes nothing in code)")
    for i, sf in enumerate(surfaces):
        w = "surface %d" % i
        if sf.get("layer") not in SURFACE_LAYERS:
            p.append("%s: layer must be one of %s" % (w, ", ".join(SURFACE_LAYERS)))
        if sf.get("change") not in ("modify", "create", "delete"):
            p.append("%s: change must be modify, create or delete" % w)
        root = roots.get(sf.get("repo"))
        if root is None or not _safe_rel(sf.get("path", "")):
            p.append("%s: needs a known repo and a safe relative path" % w)
            continue
        target = Path(root) / sf["path"]
        if sf.get("change") in ("modify", "delete") and not target.is_file():
            p.append("%s: %s %s does not exist (it is not an existing file: use create)" % (w, sf.get("change"), sf["path"]))
        if sf.get("change") == "create" and (target.exists() or not target.parent.exists()):
            p.append("%s: create %s, but it already exists or its folder does not" % (w, sf["path"]))
        if not sf.get("why"):
            p.append("%s has no reason" % w)
        if sf.get("change") != "create":
            p += _check_ref({"repo": sf.get("repo"), "path": (sf.get("cite") or {}).get("path", ""), "line": (sf.get("cite") or {}).get("line")}, roots, w + " cite")
    items = r.get("work_items") or []
    ids = [it.get("id") for it in items]
    if len(set(ids)) != len(ids) or not all(ids):
        p.append("work item ids must be present and unique")
    for it in items:
        for d in it.get("depends_on") or []:
            if d not in ids:
                p.append("work item %s depends on %s, which does not exist" % (it.get("id"), d))
        for n in it.get("surfaces") or []:
            if not isinstance(n, int) or not 0 <= n < len(surfaces):
                p.append("work item %s refers to surface %s, which does not exist" % (it.get("id"), n))
    state = {i: 0 for i in ids}

    def cyc(n):
        if state.get(n) == 1:
            return True
        if state.get(n) == 2 or n not in state:
            return False
        state[n] = 1
        dep = next((x for x in items if x.get("id") == n), {})
        if any(cyc(d) for d in dep.get("depends_on") or []):
            return True
        state[n] = 2
        return False

    if any(cyc(i) for i in ids):
        p.append("work items have a dependency cycle")
    for i, q in enumerate(r.get("open_questions") or []):
        w = "question %d" % i
        if not q.get("question"):
            p.append("%s has no text" % w)
        elif q.get("ask_human") is True:
            continue
        elif not (q.get("answer") and (q.get("cite") or {}).get("path")):
            p.append("%s is neither answered from code (answer plus cite) nor handed to the human (ask_human: true)" % w)
        else:
            p += _check_ref({"repo": q.get("repo"), "path": q["cite"]["path"], "line": q["cite"].get("line")}, roots, w + " cite")
    return p
