"""The checkers that read a report, plan, pack, playbook or surface list and return what is wrong with it, checking cited lines on disk or, for a gitref.Tree, at its ref through git. Stdlib only."""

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
from common import (JIRA_KEY_RE, KEY_RE, MAX_VERIFIER_ROUNDS, HOW_SURE, VERDICTS, REPRO_STATUS, CONFIDENCE, SECRET_WORDS, NAME_RE, home)  # noqa: F401


def _safe_rel(path: str) -> bool:
    p = path.replace("\\", "/")
    return bool(p) and not p.startswith("/") and ".." not in p.split("/") and "\x00" not in p


def _file_text(root, path: str):
    """The text of a cited file, or None if it is not a file: a gitref.Tree is read at its ref through git, a folder from disk."""
    if hasattr(root, "paths") and hasattr(root, "read"):
        return root.read(path) if path in set(root.paths()) else None
    target = Path(root) / path
    try:
        inside = target.resolve().is_relative_to(Path(root).resolve()) if hasattr(Path, "is_relative_to") else str(target.resolve()).startswith(str(Path(root).resolve()))
    except OSError:
        inside = False
    if not inside or not target.is_file():
        return None
    try:
        return target.read_text("utf8", "replace")
    except OSError:
        return None


def _exists(root, rel: str) -> bool:
    return root.exists(rel) if hasattr(root, "paths") else (Path(root) / rel).exists()


def _parent_exists(root, rel: str) -> bool:
    parent = rel.rsplit("/", 1)[0] if "/" in rel else ""
    return root.is_dir(parent) if hasattr(root, "paths") else (Path(root) / rel).parent.exists()


def _check_ref(ref: dict, roots: dict, where: str) -> list:
    path, repo, line = ref.get("path", ""), ref.get("repo", ""), ref.get("line")
    label = "%s: %s%s%s" % (where, repo + ":" if repo else "", path, ":%s" % line if line else "")
    if not isinstance(path, str) or not _safe_rel(path):
        return ["%s is not a safe relative path" % label]
    root = roots.get(repo)
    if root is None and not repo:
        return ['%s: say which repo it is in: add "repo": "NAME" (one of %s)' % (label, ", ".join(sorted(roots)) or "the checked-out repos")]
    if root is None:
        return ["%s: no checkout for repo %r to verify against" % (label, repo)]
    text = _file_text(root, path)
    if text is None:
        return ["%s does not exist" % label]
    if line:
        n = len(text.splitlines())
        if line > n:
            return ["%s is past the end of the file (%d lines)" % (label, n)]
    quote = ref.get("quote")
    if isinstance(quote, str) and quote.strip():              # optional: the exact words of the cited line; a line that does not say it is a wrong citation
        lines = text.splitlines()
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


PLAYBOOK_LISTS = ("gates", "ci_only", "experts", "rules", "never", "llm_evals")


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
            if kind in ("gates", "llm_evals"):
                if not item.get("name") or not item.get("cmd"):
                    p.append("%s needs a name and a cmd" % where)
                elif re.search(r"(password|passwd|api_?key|token|secret)\s*[=:]|bearer\s+\S|://[^/\s]*:[^/\s@]*@", item["cmd"], re.IGNORECASE):
                    p.append("%s: a command must not carry credentials" % where)
                elif re.search(r"\b(push|publish|deploy|merge)\b", item["cmd"]):
                    p.append("%s: a gate must not push, publish, deploy or merge" % where)
                elif kind == "llm_evals" and not set(item.get("triggers") or []) <= set(("auth", "schema", "prompts", "privacy")):
                    p.append("%s: triggers must be ask-class names (auth, schema, prompts, privacy)" % where)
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
    ds = pb.get("dev_server")
    if ds is not None:
        if not isinstance(ds.get("command"), list) or not ds.get("command") or not any("{port}" in str(x) for x in ds["command"]):
            p.append("dev_server.command must be a list that carries {port}")
        if not ds.get("ready"):
            p.append("dev_server needs `ready` (text the log shows when it is up)")
        if "PROXY_REWRITE_LOCAL_ORIGIN" in json.dumps(ds.get("env") or {}):
            p.append("dev_server.env must not set PROXY_REWRITE_LOCAL_ORIGIN (it crashes the dev server on Node 26)")
        if any(w in json.dumps(ds).lower() for w in ("ghp_", "xoxb-", "password=", "token=")):
            p.append("dev_server must not carry a credential")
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
            lines = (_file_text(root, src["path"]) or "").splitlines()
            near = " ".join(lines[max(0, src["line"] - 4): src["line"] + 3])
        except (KeyError, TypeError):
            continue
        words = (g.get("cmd") or "").split()[:2]
        if words and not all(w in near for w in words):
            out.append("gate %d (%s): %r is not near %s:%s" % (i, g.get("name"), " ".join(words), src.get("path"), src.get("line")))
    return out


def _symbol_near(root, path: str, line, symbol: str, span: int = 5) -> bool:
    try:
        text = _file_text(root, path)
        if text is None:
            return False
        lines = text.splitlines()
        return symbol in " ".join(lines[max(0, int(line) - 1 - span): int(line) + span])
    except (TypeError, ValueError):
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
                    _t = _file_text(root, c.get("path", ""))
                    total = len(_t.splitlines()) if _t is not None else None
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


SURFACE_LAYERS = ("fe", "api", "db", "agent", "test", "config", "docs", "infra")
LAYER_RANK = {"db": 0, "api": 0, "agent": 1, "fe": 2}   # producers before consumers
MAX_BREAKDOWN_ITEMS = 15                                 # an assumption to tune


def normalize_cites(r: dict) -> list:
    """A cite is {"path": ..., "line": N} (a repo comes from the surface or question). A plain "path:line" string is accepted and turned into that; anything else is a clear problem, never a crash."""
    bad = []
    for kind, label in (("surfaces", "surface"), ("open_questions", "question")):
        for i, x in enumerate(r.get(kind) or []):
            if not isinstance(x, dict) or "cite" not in x or x["cite"] in (None, "", {}):
                continue
            c = x["cite"]
            if isinstance(c, str):
                m = re.fullmatch(r"(.+?)(?::(\d+))?", c.strip())
                x["cite"] = {"path": m.group(1), "line": int(m.group(2))} if m and m.group(1) else {}
            if not isinstance(x["cite"], dict) or not x["cite"].get("path"):
                bad.append("%s %d: cite must be an object {\"path\": \"file\", \"line\": 12} (or the string \"file:12\"), got %r" % (label, i, c))
                x["cite"] = {}
    return bad


def _repo_ask_classes(repo: str) -> dict:
    f = Path(__file__).resolve().parent.parent / "playbooks" / ("%s.json" % repo)
    try:
        return json.loads(f.read_text()).get("ask_classes") or {}
    except (OSError, ValueError):
        return {}


def lint_breakdown(r: dict, roots: dict, items: list, surfaces: list) -> list:
    """The extra rules for a breakdown (a file that declares `ticket_kind`): per-item repo, layer and observable criteria, one repo per item, no producer that depends
    on its consumer, asks-classes that agree with the playbook, an epic's children, and a size cap. An older file without `ticket_kind` is checked as before."""
    kind = r.get("ticket_kind")
    if kind is None:
        return []
    import taskstate as ts
    p = []
    if kind not in ("epic", "story", "task"):
        return ["ticket_kind must be epic, story or task"]
    if len(items) > MAX_BREAKDOWN_ITEMS:
        p.append("%d work items is over the cap of %d: split the ticket further or merge items" % (len(items), MAX_BREAKDOWN_ITEMS))
    if kind == "epic":
        ch = r.get("children")
        if not isinstance(ch, list) or not ch or not all(isinstance(c, dict) and c.get("key") and c.get("title") for c in ch):
            p.append("an epic needs `children`: a list of {key (a Jira key or \"proposed\"), title}")
    by_id = {it.get("id"): it for it in items}
    for it in items:
        w = "work item %s" % it.get("id")
        if it.get("repo") not in roots:
            p.append("%s: needs a known `repo`" % w)
        if it.get("layer") not in LAYER_RANK and it.get("layer") not in SURFACE_LAYERS:
            p.append("%s: needs a `layer` (%s)" % (w, ", ".join(SURFACE_LAYERS)))
        crit = it.get("criteria")
        if not (isinstance(crit, list) and crit and all(isinstance(c, str) and c.strip() for c in crit)):
            p.append("%s: needs `criteria`, at least one observable statement" % w)
        sf = [surfaces[n] for n in it.get("surfaces") or [] if isinstance(n, int) and 0 <= n < len(surfaces)]
        repos = {s.get("repo") for s in sf}
        if len(repos) > 1 or (repos and it.get("repo") not in repos):
            p.append("%s spans repos %s: one repo per item (a cross-repo change is one item per repo plus a contract)" % (w, ", ".join(sorted(map(str, repos | {it.get("repo")})))))
        for d in it.get("depends_on") or []:
            dep = by_id.get(d)
            if dep and LAYER_RANK.get(it.get("layer"), 9) < LAYER_RANK.get(dep.get("layer"), -1):
                p.append("%s (%s) depends on %s (%s): a producer cannot wait for its consumer" % (w, it.get("layer"), d, dep.get("layer")))
        declared = it.get("ask_classes_touched")
        if declared is not None:
            cls = _repo_ask_classes(it.get("repo", ""))
            actual = sorted(c for c, globs in cls.items() if any(ts.in_scope(s.get("path", ""), globs) for s in sf))
            if sorted(declared) != actual:
                p.append("%s: ask_classes_touched %s disagrees with the playbook for its paths (%s)" % (w, sorted(declared), actual))
    ps = r.get("pr_strategy")
    if ps is not None:
        repos = {it.get("repo") for it in items}
        if not isinstance(ps, dict) or any(v not in ("stacked", "whole") for v in ps.values()):
            p.append("pr_strategy is {repo: \"stacked\" | \"whole\"} (stacked: one branch and PR per item, each cut from the previous; whole: the repo's items on one branch, one PR)")
        elif set(ps) - repos:
            p.append("pr_strategy names repos with no work item: %s" % ", ".join(sorted(set(ps) - repos)))
    return p


def lint_contracts(r: dict, roots: dict, items: list) -> list:
    """What crosses a repo boundary: every route, event, header or tool one item calls in another repo has a producer, either code on main (a
    cite) or an earlier item the caller depends on. The epic of 2026-11-24 built eleven items and found only in its final report that the
    frontend's confirmation card calls a .NET route no item built; the plan review never saw a list of what each side expects of the other."""
    p = []
    repos = {it.get("repo") for it in items if it.get("repo")}
    contracts = r.get("contracts")
    if contracts is None:
        if len(repos) > 1:
            p.append("contracts missing: the items span %s, so list what crosses between them, each {name, kind (route, event, header, tool), "
                     "producer (the item that builds it, or a cite of where it exists on main), consumers (the items that call it)}" % ", ".join(sorted(repos)))
        return p
    by_id = {it.get("id"): it for it in items}

    def needs(a, b, seen=None):
        """a depends on b, directly or through others."""
        seen = seen or set()
        for d in (by_id.get(a) or {}).get("depends_on") or []:
            if d == b or (d not in seen and needs(d, b, seen | {d})):
                return True
        return False

    for i, c in enumerate(contracts if isinstance(contracts, list) else []):
        w = "contract %d (%s)" % (i, c.get("name") or "no name")
        if not c.get("name") or c.get("kind") not in ("route", "event", "header", "tool"):
            p.append("%s: needs a name and a kind (route, event, header or tool)" % w)
        consumers = c.get("consumers") or []
        if not consumers or any(x not in by_id for x in consumers):
            p.append("%s: consumers must be work item ids" % w)
        prod = c.get("producer")
        if isinstance(prod, dict):
            p += _check_ref({"repo": prod.get("repo"), "path": prod.get("path", ""), "line": prod.get("line")}, roots, w + " producer")
        elif prod in by_id:
            for x in consumers:
                if x in by_id and x != prod and not needs(x, prod):
                    p.append("%s: %s calls it but does not depend on %s, which builds it" % (w, x, prod))
        else:
            p.append("%s: no producer: name the item that builds it, or cite where it exists on main; if nothing builds it, add the item" % w)
    if not isinstance(contracts, list):
        p.append("contracts must be a list")
    return p


def lint_surfaces(r: dict, roots: dict) -> list:
    """Ticket -> surfaces it changes, work items with dependencies, and open questions answered from code or handed to the human."""
    p = []
    if not isinstance(r, dict):
        return ["the file must be a JSON object"]
    p += normalize_cites(r)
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
        is_file = _file_text(root, sf["path"]) is not None
        if sf.get("change") in ("modify", "delete") and not is_file:
            p.append("%s: %s %s does not exist (it is not an existing file: use create)" % (w, sf.get("change"), sf["path"]))
        if sf.get("change") == "create" and (_exists(root, sf["path"]) or not _parent_exists(root, sf["path"])):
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
        if it.get("tickets") is not None and not (isinstance(it["tickets"], list) and all(isinstance(k, str) and JIRA_KEY_RE.match(k) for k in it["tickets"])):
            p.append("work item %s: tickets is a list of Jira keys such as [\"PD-123\"]" % it.get("id"))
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
    p += lint_breakdown(r, roots, items, surfaces)
    p += lint_contracts(r, roots, items)
    for i, q in enumerate(r.get("open_questions") or []):
        w = "question %d" % i
        if not q.get("question"):
            p.append("%s has no text" % w)
        elif q.get("ask_human") is True:
            continue
        elif not (q.get("answer") and (q.get("cite") or {}).get("path")):
            p.append("%s is neither answered from code (answer plus cite) nor handed to the human (ask_human: true)" % w)
        else:
            p += _check_ref({"repo": q.get("repo") or q["cite"].get("repo"), "path": q["cite"]["path"], "line": q["cite"].get("line")}, roots, w + " cite")
    return p
