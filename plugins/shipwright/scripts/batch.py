#!/usr/bin/env python3
"""shipwright batch: several bug tickets planned as one before any of them is built.

    shipwright batch plan KEY KEY... [--touch KEY=REPO:PATH ...]
        after phase 1 of every ticket (items 1-8 closed, `step facts`, `step source-check`): compare each ticket's source, fix place, the
        places its source recheck left uncovered, the files its fix would touch and the open PRs on the same tickets or files. Tickets that
        share any of them form one group, designed as one (a breakdown); a ticket that shares nothing goes on alone. Records the batch.
    shipwright batch show [KEY|ID]                  the batch, its groups, the design and the question round
    shipwright batch design ID --file DESIGN.json --review REPORT --verdict pass|findings_addressed
        one design for every group that overlaps, reviewed once by the plan-reviewer:
        {"items": [{"id": "W1", "repo": R, "title": T, "tickets": [KEY...], "owner": KEY, "files": [PATH...], "depends_on": [ID...]}],
         "pr_strategy": {R: "stacked"|"whole"}, "merge_order": [ID...],
         "reopen": [{"pr": URL, "ticket": KEY, "item": ID}], "keep_prs": [{"pr": URL, "why": TEXT}],
         "unchanged": [{"repo": R, "path": PATH, "why": TEXT}], "dropped": [{"ticket": KEY, "why": TEXT}]}
        checked: every ticket of an overlapping group is in exactly one item (or in `dropped` with a reason: not valid, closed as designed,
        already fixed on main; its checklist then ends with `step block 9 --ask invalid`), and that item is (or depends on) every item holding one of
        its fix places, so the item can prove it; each shared file and each fix place is in exactly one item's files, or in `unchanged`
        with a reason (already right on main, or left as it is on purpose): the file-overlap check before the first build; the merge
        order holds every item once, after what it depends on; every repo has a strategy; every open PR found on the group's tickets or files is reopened as work on that PR or kept with a reason.
    shipwright batch question ID --class C --question Q --default D --evidence E [--tickets K1,K2]
        a packaging question (how the work lands: which PRs, stacked or whole, which open PR is reworked); only after the design
    shipwright batch ask open|show ID               ONE question round for the whole batch: every ticket's questions, merged
    shipwright batch ask answer ID N --text TEXT    the person's words, recorded verbatim on every ticket the question applies to
    shipwright batch ask close ID                   close the round on every ticket

While several bug tickets are in flight (named in one batch, worked in the same session, or found by a source recheck to share a source),
item 9 of each and `shipwright worktree new` for it are refused until the batch plan is recorded, its overlapping groups are designed, and
the batch's one question round is closed. After that, a ticket's builder starts only in the planned order: its item's dependencies built
(their owner's item 13 closed), and a stacked item cut from the item it depends on.

Nine Maestro character-limit bugs (PD-139759 to PD-139821, 2026-11-30) ran nine checklists in one session with a builder each: their source
rechecks found the same source (catalog limits never read on the write path) in several tickets, and still two PRs edited the same catalog
entry, one PR duplicated another with a regression the other avoided, two clone-name loops were written apart, and the stacking was
improvised. State: $SHIPWRIGHT_HOME/batches/ID.json (ID is the batch's lowest key). Standard library only."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KEY_RE, home  # noqa: E402

STRATEGIES = ("stacked", "whole")
VERDICTS = ("pass", "findings_addressed")


class BatchError(ValueError):
    pass


# ---------------------------------------------------------------- state

def _dir() -> Path:
    return home() / "batches"


def _file(bid: str) -> Path:
    if not KEY_RE.match(bid or ""):
        raise BatchError("a batch is named by its lowest ticket key, such as PD-123")
    return _dir() / ("%s.json" % bid)


def _write(f: Path, data: dict) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name("." + f.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    os.replace(tmp, f)


def load(bid: str) -> dict:
    try:
        return json.loads(_file(bid).read_text())
    except (OSError, ValueError):
        raise BatchError("no batch %s: `shipwright batch plan KEY KEY...` records one" % bid)


def save(b: dict) -> None:
    _write(_file(b["id"]), b)


def batch_of(key: str) -> dict:
    """The newest batch that names KEY, or {}."""
    best = {}
    for f in _dir().glob("*.json") if _dir().is_dir() else []:
        try:
            b = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if key in (b.get("keys") or []) and b.get("at", 0) >= best.get("at", -1):
            best = b
    return best


def mine_batch(key: str) -> dict:
    """The newest batch that names KEY and was planned in THIS session (a batch another terminal planned is that terminal's, never a gate here), or {}.
    A batch with no recorded session (an old one) still counts."""
    b = batch_of(key)
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if b and b.get("session") and sid and b["session"] != sid:
        return {}
    return b


def drop(key: str, reason: str) -> str:
    """The exit from a batch gate: KEY leaves every batch that names it, with the reason on record (`shipwright batch drop KEY --reason TEXT`). A batch left
    with one ticket stops gating it. Only a person's reason: it says why this ticket is not part of that design."""
    if len((reason or "").strip()) < 15:
        raise BatchError("--reason TEXT (at least a sentence): why %s is not part of that batch's design" % key)
    n = 0
    for f in sorted(_dir().glob("*.json")) if _dir().is_dir() else []:
        try:
            b = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if key not in (b.get("keys") or []):
            continue
        b["keys"] = [k for k in b["keys"] if k != key]
        for g in b.get("groups") or []:
            g["keys"] = [k for k in g.get("keys") or [] if k != key]
            g["overlap"] = bool(g.get("overlap")) and len(g["keys"]) > 1
        b.setdefault("dropped_tickets", []).append({"ticket": key, "reason": reason.strip(), "at": time.time(), "session": os.environ.get("CLAUDE_CODE_SESSION_ID", "")})
        _write(f, b)
        n += 1
    if not n:
        return "%s is in no batch: nothing to drop" % key
    return "%s left %d batch(es): %s. It is no longer held by them; the reason is on the batch record." % (key, n, reason.strip())


def _checklist():
    import checklist
    return checklist


def _open_bug(s: dict) -> bool:
    """A bug checklist that is still being worked and will build (cause-only runs stop at item 8)."""
    ck = _checklist()
    return bool(s) and s.get("kind") == "bug" and not s.get("cause_only") and ck.current(s) is not None


def _all_checklists() -> dict:
    out = {}
    for f in (home() / "tasks").glob("*/checklist.json"):
        try:
            out[f.parent.name] = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
    return out


def same_session(a: dict, b: dict) -> bool:
    """Did one terminal (one Claude Code session) work both checklists? Work is per session: a ticket another terminal worked is that terminal's, never this one's."""
    mine = set(a.get("sessions") or [])
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if sid and mine and sid not in mine:
        mine = {sid}      # the ticket asked about, a session did not work yet, is taken over by the session asking (`checklist.save`): the gate sees that owner now, before its first change
    return bool(mine & set(b.get("sessions") or []))


def peers(key: str, s: dict) -> list:
    """The other bug tickets in flight with KEY: open bug checklists worked in one of the SAME sessions. A ticket another terminal works, or one a
    source recheck found elsewhere, is not a peer: it never gates this session (name it in `shipwright batch plan` to design them together on purpose)."""
    if not _open_bug(s):
        return []
    out = []
    for k, o in _all_checklists().items():
        if k == key or not _open_bug(o):
            continue
        if same_session(s, o):
            out.append(k)
    return sorted(out)


# ---------------------------------------------------------------- what each ticket touches

def _norm(p) -> str:
    return str(p or "").strip().lstrip("./")


def _default_repo(s: dict) -> str:
    repos = [r.get("repo") for r in ((s.get("phase1") or {}).get("P4_repos") or []) if r.get("repo")]
    return repos[0] if len(repos) == 1 else ""


def _place(c: dict, s: dict) -> tuple:
    repo = Path(str(c.get("repo") or "")).name or _default_repo(s)
    return (repo, _norm(c.get("path")))


def places(key: str, s: dict, touch=(), run=subprocess.run) -> dict:
    """{kind: sorted [repo, path]} for one ticket: its source, its fix place, the places its last source recheck left uncovered, and the files
    its fix touches (given with --touch, and what its worktree already changes)."""
    ck = _checklist()
    ans = ((s.get("phase1") or {}).get("answers") or {})
    src = (ans.get("else") or {}).get("source")
    srcs = [src] if isinstance(src, dict) and "path" in src else src if isinstance(src, list) else []
    out = {"source": {_place(c, s) for c in srcs if isinstance(c, dict) and c.get("path")},
           "fix_place": {_place(c, s) for c in (ans.get("fix_place") or {}).get("cites") or [] if c.get("path")},
           "recheck": set(), "touch": set()}
    checks = s.get("source_checks") or []
    if checks:
        out["recheck"] = {(p.get("repo") or "", _norm(p.get("path"))) for p in checks[-1].get("producers") or [] if not p.get("covered")}
    for t in touch:
        repo, _, path = t.partition(":")
        if path:
            out["touch"].add((repo, _norm(path)))
    wt = ck.worktree(s)
    if wt and Path(wt).is_dir():
        repo = _default_repo(s) or Path(wt).name
        out["touch"] |= {(repo, _norm(p)) for p in ck.changed_paths(wt, run)}
    return {k: sorted([list(x) for x in v if x[1]]) for k, v in out.items()}


def files_of(p: dict) -> set:
    return {tuple(x) for v in p.values() for x in v}


def _gh_ok() -> bool:
    return bool(os.environ.get("SHIPWRIGHT_GH_ORG", "degreed"))


def find_prs(keys: list, tickets: dict, run=subprocess.run) -> list:
    """Open PRs on the same tickets (any author's, Shipwright's own included, found by key in the title or a shipwright/KEY branch) or on the
    same files (each repo's open PRs and the files they change). [{url, repo, number, title, branch, files}]."""
    if not _gh_ok():
        return []
    ck = _checklist()
    found = {}
    for k in keys:
        for x in ck.open_prs(k, run):
            found.setdefault(x["url"], {"url": x["url"], "repo": x["repo"], "number": x["number"], "title": x["title"], "branch": "", "files": []})
        own = ck.run_state(tickets[k]["state"]).get("pr")
        if own:
            found.setdefault(own, {"url": own, "repo": "", "number": 0, "title": k, "branch": "", "files": []})
    repos = {f[0] for k in keys for f in files_of(tickets[k]["places"]) if f[0]}
    clones = ck.clone_map()
    for repo in sorted(repos):
        clone = clones.get(repo)
        if not clone:
            continue
        try:
            r = run(["gh", "pr", "list", "--state", "open", "--limit", "100", "--json", "number,url,title,headRefName,files"], cwd=str(clone),
                    capture_output=True, text=True, timeout=60)
            rows = json.loads(r.stdout or "[]") if r.returncode == 0 else []
        except (OSError, subprocess.SubprocessError, ValueError):
            rows = []
        for x in rows if isinstance(rows, list) else []:
            if not isinstance(x, dict) or not x.get("url"):
                continue
            row = found.setdefault(x["url"], {"url": x["url"], "repo": repo, "number": x.get("number"), "title": x.get("title") or "", "files": []})
            row.update({"repo": repo, "branch": x.get("headRefName") or "", "files": [_norm(f.get("path")) for f in x.get("files") or [] if isinstance(f, dict)]})
    return list(found.values())


def _named(pr: dict, key: str) -> bool:
    word = re.compile(r"(?<![\w])%s(?![\w])" % re.escape(key), re.I)
    return bool(word.search(pr.get("title") or "") or word.search(pr.get("branch") or ""))


# ---------------------------------------------------------------- plan

def overlap(tickets: dict, prs: list) -> list:
    """Groups of tickets that share a source, a fix place, an uncovered place or a touched file, or that one open PR names or touches together.
    [{keys, overlap, reasons, shared, prs}], largest first."""
    keys = sorted(tickets)
    parent = {k: k for k in keys}

    def root(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    def join(a, b):
        parent[root(a)] = root(b)

    reasons = []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            pa, pb = tickets[a]["places"], tickets[b]["places"]
            for f in sorted(files_of(pa) & files_of(pb)):
                ka = [k for k, v in pa.items() if list(f) in v]
                kb = [k for k, v in pb.items() if list(f) in v]
                reasons.append({"keys": [a, b], "file": list(f), "why": "%s:%s is %s's %s and %s's %s" % (
                    f[0] or "?", f[1], a, "/".join(ka), b, "/".join(kb))})
                join(a, b)
    related = {}
    for pr in prs:
        on = [k for k in keys if _named(pr, k) or any(f[1] in (pr.get("files") or []) and (not pr.get("repo") or not f[0] or f[0] == pr["repo"])
                                                     for f in files_of(tickets[k]["places"]))]
        related[pr["url"]] = on
        for k in on[1:]:
            join(on[0], k)
            reasons.append({"keys": [on[0], k], "pr": pr["url"], "why": "open PR %s names or changes the files of %s" % (pr["url"], " and ".join(on))})
    groups = {}
    for k in keys:
        groups.setdefault(root(k), []).append(k)
    out = []
    for g in groups.values():
        g = sorted(g)
        count = {}
        for k in g:
            for f in files_of(tickets[k]["places"]):
                count[f] = count.get(f, 0) + 1
        out.append({"keys": g, "overlap": len(g) > 1,
                    "reasons": [r for r in reasons if r["keys"][0] in g],
                    "shared": sorted([list(f) for f, n in count.items() if n > 1]),
                    "prs": sorted(u for u, on in related.items() if set(on) & set(g))})
    return sorted(out, key=lambda x: (-len(x["keys"]), x["keys"][0]))


def plan(keys: list, touch: dict = None, run=subprocess.run, prs=None) -> dict:
    ck = _checklist()
    keys = sorted(dict.fromkeys(keys))
    if len(keys) < 2:
        raise BatchError("a batch is two or more tickets: `shipwright batch plan KEY KEY...`")
    tickets, missing = {}, []
    for k in keys:
        if not KEY_RE.match(k):
            raise BatchError("%r is not a ticket key" % k)
        if not ck.exists(k):
            missing.append("%s has no checklist (`shipwright step start %s --kind bug`)" % (k, k))
            continue
        s = ck.load(k)
        if s.get("kind") != "bug":
            missing.append("%s's checklist is a %s checklist: a batch plans bug fixes (a fix someone already made is proven with its confirm "
                           "checklist; a change on it is `step start %s --kind bug --reopen`)" % (k, s.get("kind"), k))
            continue
        early = [it["id"] for it in s["items"] if it["id"] < 9 and it["status"] not in ck.CLOSED]
        if early:
            missing.append("%s: item(s) %s are open (phase 1 runs to item 8 for every ticket first)" % (k, ", ".join(map(str, early))))
            continue
        if not ((s.get("phase1") or {}).get("answers")):
            missing.append("%s: no phase-1 answers (`shipwright step facts %s ... --answers FILE`, then `shipwright step source-check %s`)" % (k, k, k))
            continue
        tickets[k] = {"state": s}
    if missing:
        raise BatchError("the batch plan compares finished phase 1s; not yet:\n  " + "\n  ".join(missing))
    for k in keys:
        left = [p for p in peers(k, tickets[k]["state"]) if p not in keys]
        if left:
            raise BatchError("%s is in flight with %s (worked in this session): name every ticket in flight, `shipwright batch plan %s`"
                             % (k, ", ".join(left), " ".join(sorted(set(keys) | set(left)))))
    for k in keys:
        tickets[k]["places"] = places(k, tickets[k]["state"], (touch or {}).get(k, ()), run)
    if prs is None:
        prs = find_prs(keys, tickets, run)
    groups = overlap(tickets, prs)
    bid = keys[0]
    b = {"id": bid, "keys": keys, "at": time.time(), "session": os.environ.get("CLAUDE_CODE_SESSION_ID", ""),
         "tickets": {k: {"places": tickets[k]["places"]} for k in keys}, "prs": prs, "groups": groups,
         "status": "needs-design" if any(g["overlap"] for g in groups) else "planned", "design": {}, "questions": [], "round": {}}
    save(b)
    for k in keys:
        s = ck.load(k)
        s["batch"] = bid
        ck.save(k, s)
        ck.journal(k, "[batch] planned with %s as batch %s: %s" % (", ".join(x for x in keys if x != k), bid, next(
            ("overlaps with %s" % ", ".join(x for x in g["keys"] if x != k) for g in groups if k in g["keys"] and g["overlap"]), "shares nothing; goes on alone")))
    _emit("batch_planned", key=bid, tickets=len(keys), groups=len(groups), overlapping=sum(1 for g in groups if g["overlap"]), prs=len(prs))
    return b


def _emit(event: str, **fields) -> None:
    try:
        import telemetry
        telemetry.emit(event, **fields)
    except Exception:  # noqa: BLE001
        pass


def render(b: dict) -> str:
    lines = ["batch %s: %s (%s)" % (b["id"], ", ".join(b["keys"]), b.get("status"))]
    for g in b.get("groups") or []:
        if not g["overlap"]:
            lines.append("  %s: shares nothing with the others; goes on alone (its own item 9 after the batch round)" % g["keys"][0])
            continue
        lines.append("  ONE DESIGN for %s:" % ", ".join(g["keys"]))
        lines += ["    - %s" % r["why"] for r in g["reasons"][:12]]
        if g["shared"]:
            lines.append("    shared files (each goes to exactly one item): %s" % ", ".join("%s:%s" % (f[0] or "?", f[1]) for f in g["shared"]))
        if g["prs"]:
            lines.append("    open PRs on these tickets or files (reopen each as work on that PR, or keep it with a reason): %s" % ", ".join(g["prs"]))
    d = b.get("design") or {}
    if d:
        lines.append("  design (reviewed: %s): merge order %s" % ((d.get("review") or {}).get("verdict"), " -> ".join(
            "%s (%s, %s)" % (i, d["owner"][i], ", ".join(t for t in d["tickets"][i] if t != d["owner"][i]) or "alone") for i in d.get("merge_order") or [])))
    r = b.get("round") or {}
    if r:
        lines.append("  question round: %s, %d question(s)" % (r.get("status"), len(r.get("questions") or [])))
    return "\n".join(lines)


def next_step(b: dict) -> str:
    bid = b["id"]
    if b.get("status") == "needs-design":
        return ("STOP: no worktree, item 9 or builder for any of these tickets yet. The overlapping tickets are one piece of work, designed as an epic "
                "would be: write ONE design across them (shipwright:surface-map in breakdown form: per-repo items, each with the tickets it fixes, "
                "its owner, the files it changes, depends_on; pr_strategy per repo, stacked or whole; the merge order; each open PR listed above "
                "reopened as work on that PR or kept with a reason), have the plan-reviewer check it, then `shipwright batch design %s --file "
                "DESIGN.json --review REPORT --verdict pass|findings_addressed`. Then packaging questions (`shipwright batch question %s ...`) and "
                "the one question round (`shipwright batch ask open %s`)" % (bid, bid, bid))
    r = b.get("round") or {}
    if r.get("status") != "closed":
        return ("Next, ONE question round for the whole batch: `shipwright batch ask open %s` merges every ticket's questions; record each answer "
                "with `shipwright batch ask answer %s N --text \"their words\"`, then `shipwright batch ask close %s`. No ticket starts item 9 "
                "before that" % (bid, bid, bid))
    d = b.get("design") or {}
    order = d.get("merge_order") or []
    if order:
        return ("Build in the planned order: %s. A ticket's item 9 opens when its item's dependencies are built (their owner's item 13); a "
                "stacked item is cut from the item it depends on (`shipwright worktree new KEY --repo R --base shipwright/OWNER`). A ticket carried "
                "by another's item builds nothing itself." % " -> ".join("%s (%s)" % (i, d["owner"][i]) for i in order))
    return "Every ticket goes on alone: item 9 of each is open."


# ---------------------------------------------------------------- design

def _group_of(b: dict, key: str) -> dict:
    return next((g for g in b.get("groups") or [] if key in g["keys"]), {})


def check_design(b: dict, doc: dict) -> tuple:
    """(errors, design) for a batch design file."""
    errs = []
    need = sorted({k for g in b.get("groups") or [] if g["overlap"] for k in g["keys"]})
    items = doc.get("items") if isinstance(doc, dict) else None
    if not isinstance(items, list) or not items:
        return (["the design needs `items`: [{id, repo, title, tickets, owner, files, depends_on}]"], {})
    ids, tickets_of, owner, files, repo_of = [], {}, {}, {}, {}
    for it in items:
        if not isinstance(it, dict) or not str(it.get("id") or ""):
            errs.append("each item needs an id")
            continue
        i = str(it["id"])
        if i in ids:
            errs.append("item id %s is used twice" % i)
        ids.append(i)
        repo_of[i] = str(it.get("repo") or "")
        if not repo_of[i]:
            errs.append("%s needs a repo" % i)
        ts = [t for t in it.get("tickets") or [] if isinstance(t, str)]
        if not ts:
            errs.append("%s fixes no ticket (`tickets`)" % i)
        tickets_of[i] = ts
        owner[i] = str(it.get("owner") or (ts[0] if ts else ""))
        if ts and owner[i] not in ts:
            errs.append("%s's owner %s is not one of its tickets (%s): the owner's checklist builds the item" % (i, owner[i], ", ".join(ts)))
        for f in it.get("files") or []:
            files.setdefault((repo_of[i], _norm(f)), []).append(i)
        if not it.get("files"):
            errs.append("%s names no files: the file-overlap check needs each item's files" % i)
    deps = {str(it.get("id")): [str(d) for d in it.get("depends_on") or []] for it in items if isinstance(it, dict)}
    for i, ds in deps.items():
        for d in ds:
            if d not in ids:
                errs.append("%s depends on %s, which is not an item" % (i, d))
    where = {}
    for i, ts in tickets_of.items():
        for t in ts:
            where.setdefault(t, []).append(i)
    dropped = {}
    for x in doc.get("dropped") or []:
        k = str((x or {}).get("ticket") or "") if isinstance(x, dict) else ""
        if k not in b["keys"]:
            errs.append("dropped %r is not a ticket of batch %s" % (k, b["id"]))
            continue
        if len(" ".join(str(x.get("why") or "").split())) < 20:
            errs.append("dropped %s needs a reason (`why`: the ticket is not valid, closed as designed, or already fixed on main)" % k)
        if k in where:
            errs.append("%s is both dropped and in item %s" % (k, ", ".join(where[k])))
        dropped[k] = x
    for t in need:
        if t in dropped:
            continue
        if t not in where:
            errs.append("%s overlaps with the others and is in no item: every ticket of the group is fixed by exactly one item" % t)
        elif len(where[t]) > 1:
            errs.append("%s is in items %s: a ticket is fixed by exactly one item (split by file, not by ticket, and let one depend on the other)"
                        % (t, ", ".join(where[t])))
    for t in where:
        if t not in b["keys"]:
            errs.append("%s is not in batch %s" % (t, b["id"]))
    for f, its in sorted(files.items()):
        if len(its) > 1:
            errs.append("%s:%s is in items %s: a shared file is assigned to exactly one item, or two builders write it" % (f[0], f[1], ", ".join(its)))
    unchanged = {}
    for x in doc.get("unchanged") or []:
        if not isinstance(x, dict) or not x.get("path"):
            errs.append("each `unchanged` entry is {repo, path, why}")
            continue
        f = (str(x.get("repo") or ""), _norm(x["path"]))
        if len(" ".join(str(x.get("why") or "").split())) < 20:
            errs.append("unchanged %s:%s needs a reason (`why`, a sentence: already on main, or why it is left as it is)" % (f[0] or "?", f[1]))
        if f in files:
            errs.append("%s:%s is both unchanged and in item %s" % (f[0] or "?", f[1], ", ".join(files[f])))
        unchanged[f] = x

    def item_of(f):
        """The item a file belongs to, "-" when it is left unchanged with a reason, "" when nobody has it."""
        hits = [its[0] for (r, pth), its in files.items() if pth == f[1] and (not f[0] or not r or r == f[0])]
        if hits:
            return hits[0]
        return "-" if any(pth == f[1] and (not f[0] or not r or r == f[0]) for r, pth in unchanged) else ""

    how = ("put it in one item's files, or in `unchanged` ({repo, path, why}) when it is already right on main or is left as it is on purpose")
    for g in b.get("groups") or []:
        if not g["overlap"]:
            continue
        for f in g["shared"]:
            if not item_of(f):
                errs.append("shared file %s:%s is in no item's files: %s" % (f[0] or "?", f[1], how))
        for k in g["keys"]:
            for f in (b["tickets"].get(k) or {}).get("places", {}).get("fix_place") or []:
                if not item_of(f):
                    errs.append("%s's fix place %s:%s is in no item's files: %s" % (k, f[0] or "?", f[1], how))

    def upstream(i, seen=None):
        seen = set() if seen is None else seen
        for d in deps.get(i) or []:
            if d not in seen:
                seen.add(d)
                upstream(d, seen)
        return seen

    for t, its in where.items():                  # a ticket is proven by its item only when every item holding its fix places is that item or under it
        if len(its) != 1:
            continue
        mine, under = its[0], upstream(its[0])
        late = sorted({j for f in (b["tickets"].get(t) or {}).get("places", {}).get("fix_place") or []
                       for j in [item_of(f)] if j not in ("", "-", mine) and j not in under})
        if late:
            errs.append("%s is in %s, but its fix places are also in %s, which %s does not depend on: its item cannot prove it. Put %s in the "
                        "last item (in merge order) that holds its fix places and let that item depend on the others" % (
                            t, mine, ", ".join(late), mine, t))
    strat = doc.get("pr_strategy") or {}
    for r in sorted(set(repo_of.values())):
        if r and strat.get(r) not in STRATEGIES:
            errs.append("pr_strategy for %s is stacked or whole" % r)
    order = [str(x) for x in doc.get("merge_order") or []]
    if sorted(order) != sorted(ids) or len(order) != len(set(order)):
        errs.append("merge_order lists every item exactly once (items: %s; given: %s)" % (", ".join(ids), ", ".join(order) or "none"))
    else:
        pos = {i: n for n, i in enumerate(order)}
        for i, ds in deps.items():
            for d in ds:
                if d in pos and pos[d] > pos[i]:
                    errs.append("%s merges before %s, which it depends on" % (i, d))
    reopen = {str(x.get("pr")): x for x in doc.get("reopen") or [] if isinstance(x, dict)}
    keep = {str(x.get("pr")): x for x in doc.get("keep_prs") or [] if isinstance(x, dict)}
    for u, x in reopen.items():
        if x.get("ticket") not in where:
            errs.append("reopen %s names ticket %r, which no item fixes" % (u, x.get("ticket")))
        if x.get("item") and str(x["item"]) not in ids:
            errs.append("reopen %s names item %r, which is not an item" % (u, x.get("item")))
    for u, x in keep.items():
        if len(" ".join(str(x.get("why") or "").split())) < 20:
            errs.append("keep_prs %s needs a reason (`why`, a sentence)" % u)
    for g in b.get("groups") or []:
        if g["overlap"]:
            for u in g["prs"]:
                if u not in reopen and u not in keep:
                    errs.append("open PR %s is on these tickets or files: reopen it as work on that PR (`reopen`: {pr, ticket, item}) or keep it "
                                "with a reason (`keep_prs`: {pr, why})" % u)
    design = {"items": items, "tickets": tickets_of, "owner": owner, "repo": repo_of, "depends_on": deps, "pr_strategy": strat,
              "merge_order": order, "reopen": list(reopen.values()), "keep_prs": list(keep.values()), "unchanged": list(unchanged.values()),
              "dropped": list(dropped.values()),
              "ticket_item": {t: its[0] for t, its in where.items() if len(its) == 1}}
    return errs, design


def design(bid: str, path: str, review: str, verdict: str) -> str:
    b = load(bid)
    if not any(g["overlap"] for g in b.get("groups") or []):
        raise BatchError("batch %s has no overlapping tickets: nothing to design together" % bid)
    if (b.get("round") or {}).get("status") == "closed":
        raise BatchError("batch %s's question round is closed: the design was settled before it; a later change takes a recorded default" % bid)
    if verdict not in VERDICTS:
        raise BatchError("--verdict pass|findings_addressed (the plan-reviewer's verdict on the design)")
    if not review or not Path(review).is_file() or not Path(review).read_text().strip():
        raise BatchError("--review REPORT: the plan-reviewer's report on the design, saved word for word")
    try:
        doc = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise BatchError("--file %s cannot be read as JSON (%s)" % (path, e))
    errs, d = check_design(b, doc)
    if errs:
        raise BatchError("the batch design does not hold yet:\n  " + "\n  ".join(errs))
    d["review"] = {"verdict": verdict, "file": str(Path(review).resolve()), "at": int(time.time())}
    d["file"] = str(Path(path).resolve())
    b["design"], b["status"] = d, "planned"
    save(b)
    ck = _checklist()
    for t, i in d["ticket_item"].items():
        if ck.exists(t):
            ck.journal(t, "[batch] design %s: item %s (%s), owner %s%s" % (bid, i, d["repo"][i], d["owner"][i],
                                                                         "" if d["owner"][i] == t else "; this ticket builds nothing itself"))
    _emit("batch_designed", key=bid, items=len(d["items"]), reopened=len(d["reopen"]))
    out = ["batch %s: design recorded (%d item(s); merge order %s)" % (bid, len(d["items"]), " -> ".join(d["merge_order"]))]
    for x in d["reopen"]:
        out.append("  reopen %s as work on that PR: `shipwright step start %s --kind bug --reopen` if its checklist is closed; its item 9 is that "
                   "PR's branch, not a new one" % (x["pr"], x["ticket"]))
    out.append(next_step(b))
    return "\n".join(out)


# ---------------------------------------------------------------- the one question round

def _qnorm(q: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", (q or "").lower()).split())


def question(bid: str, cls: str, q: str, dflt: str, ev: str, tickets: list) -> str:
    b = load(bid)
    if b.get("status") != "planned":
        raise BatchError("packaging questions come after the batch design (`shipwright batch design %s ...`): how the work lands depends on it" % bid)
    if (b.get("round") or {}).get("status") in ("open", "closed"):
        raise BatchError("batch %s's question round is already %s: record questions before `batch ask open`" % (bid, b["round"]["status"]))
    import taskstate as ts
    cls = ts.ask_class(cls)
    if cls not in ts.NEED_CLASSES:
        raise BatchError("--class is one of: %s" % ", ".join(ts.NEED_CLASSES))
    if not q or not dflt or not (ev or "").strip():
        raise BatchError("batch question needs --question TEXT, --default TEXT and --evidence TEXT")
    bad = [t for t in tickets if t not in b["keys"]]
    if bad:
        raise BatchError("%s not in batch %s" % (", ".join(bad), bid))
    qs = b.setdefault("questions", [])
    qs.append({"n": len(qs) + 1, "class": cls, "question": q, "default": dflt, "evidence": ev.strip(), "tickets": tickets or list(b["keys"])})
    save(b)
    return "batch %s: packaging question %d recorded for %s" % (bid, len(qs), ", ".join(qs[-1]["tickets"]))


def _ready_for_round(b: dict) -> None:
    if b.get("status") != "planned":
        raise BatchError("the batch's overlapping tickets are designed first: `shipwright batch design %s ...`; packaging questions are asked "
                         "after the design, not per ticket" % b["id"])


def ask_open(bid: str) -> str:
    import journey
    b = load(bid)
    _ready_for_round(b)
    for k in b["keys"]:
        journey.ticket_head(k)               # refuses before anything is written when a ticket's comments were not read
    r = b.get("round") or {}
    if r.get("status") == "closed":
        raise BatchError("batch %s's round is closed: the work goes on with its answers (`shipwright batch ask show %s`)" % (bid, bid))
    for k in b["keys"]:
        f = journey._bfile(k)
        kb = journey._read(f)
        if kb.get("status") == "closed":
            if (kb.get("closed_at") or 0) < (b.get("at") or 0):
                # closed before this batch was planned (an earlier per-ticket run): asked again in the one round, its answers shown as defaults
                journey.reopen_round(k, "batch %s planned after this round closed" % bid)
                kb = journey._read(f)
            else:
                raise BatchError("%s's own question round was closed after batch %s was planned, outside the one round: the batch's questions "
                                 "cannot reach it. Its answers stand; reopen nothing by hand: report it" % (k, bid))
        have = {(q.get("source"), q.get("ref")) for q in kb.get("questions") or []}
        for q in b.get("questions") or []:
            if k in q["tickets"] and ("batch", q["n"]) not in have:
                kb.setdefault("questions", []).append({"source": "batch", "ref": q["n"], "class": q["class"], "question": q["question"],
                                                       "default": q["default"], "evidence": q["evidence"], "changes_fix": False,
                                                       "n": len(kb.get("questions") or []) + 1, "status": "open"})
        kb.update({"key": k, "status": "open"})
        journey._write(f, kb)
        journey.ask_open(k, from_batch=True)
    merged = {}
    for k in b["keys"]:
        for q in journey.load_batch(k).get("questions") or []:
            m = merged.setdefault(_qnorm(q["question"]), {"question": q["question"], "class": q.get("class") or "", "default": q.get("default") or "",
                                                          "applies": [], "status": "open"})
            m["applies"].append([k, q["n"]])
            if q.get("status") != "open":
                m["status"], m["answer"] = q.get("status"), q.get("answer", "")
    qs = [dict(m, n=n) for n, m in enumerate(merged.values(), 1)]
    b["round"] = {"status": "open", "questions": qs, "opened_at": int(time.time()), "session": os.environ.get("CLAUDE_CODE_SESSION_ID", "")}
    save(b)
    _emit("batch_round_opened", key=bid, questions=len(qs), tickets=len(b["keys"]))
    if not qs:
        return "".join(journey.ticket_head(k) for k in b["keys"]) + "batch %s: no open questions on any ticket. Close the round: `shipwright batch ask close %s`" % (bid, bid)
    how = (("This run is unattended (SHIPWRIGHT_UNATTENDED=1): `shipwright batch ask close %s` takes each default." % bid) if journey.unattended() else
           ("Ask the person ALL of these now, in one round (AskUserQuestion, up to 4 per call, the default first) and wait. Record each answer once "
            "with `shipwright batch ask answer %s N --text \"their words\"`: it is written verbatim on every ticket the question applies to. Then "
            "`shipwright batch ask close %s`." % (bid, bid)))
    heads = "".join(journey.ticket_head(k) for k in b["keys"])
    return "%sbatch %s: %d question(s) across %d ticket(s)\n%s\n\n%s" % (heads, bid, len(qs), len(b["keys"]), _render(qs), how)


def _render(qs: list) -> str:
    return "\n".join("  %d [%s] %s\n     default: %s\n     tickets: %s%s" % (
        q["n"], q.get("class") or "-", q["question"], q.get("default") or "-", ", ".join(sorted({a[0] for a in q["applies"]})),
        "  -> answered: %s" % q["answer"] if q.get("status") == "answered" else "  -> default taken" if q.get("status") == "default" else "") for q in qs)


def ask_answer(bid: str, n: int, text: str) -> str:
    import journey
    b = load(bid)
    r = b.get("round") or {}
    if r.get("status") != "open":
        raise BatchError("no open question round for batch %s (`shipwright batch ask open %s`)" % (bid, bid))
    q = next((x for x in r.get("questions") or [] if x["n"] == n), None)
    text = (text or "").strip()
    if not q or not text:
        raise BatchError("batch ask answer ID N --text TEXT: N is a question of the round, the text is the person's answer in their words")
    for k, kn in q["applies"]:
        journey.ask_answer(k, kn, text)
    q.update({"status": "answered", "answer": text, "answered_at": int(time.time())})
    save(b)
    left = [x["n"] for x in r["questions"] if x["status"] == "open"]
    return "batch %s: question %d answered on %s%s" % (bid, n, ", ".join(sorted({a[0] for a in q["applies"]})),
                                                      "; still open: %s" % ", ".join(map(str, left)) if left else "; all answered: `shipwright batch ask close %s`" % bid)


def ask_close(bid: str) -> str:
    import journey
    b = load(bid)
    _ready_for_round(b)
    r = b.get("round") or {}
    if r.get("status") == "closed":
        return "batch %s: the round is already closed" % bid
    if r.get("status") != "open":
        raise BatchError("open the round first: `shipwright batch ask open %s` (it gathers every ticket's questions)" % bid)
    left = [q for q in r.get("questions") or [] if q["status"] == "open"]
    if left and not journey.unattended():
        raise BatchError("questions %s have no answer yet: ask the person and record each with `shipwright batch ask answer %s N --text TEXT`"
                         % (", ".join(str(q["n"]) for q in left), bid))
    for k in b["keys"]:
        journey.ask_close(k)
    for q in left:
        q["status"] = "default"
    r.update({"status": "closed", "closed_at": int(time.time())})
    save(b)
    _emit("batch_round_closed", key=bid, questions=len(r.get("questions") or []), defaults=len(left))
    return "batch %s: round closed on %s. %s" % (bid, ", ".join(b["keys"]), next_step(b))


def ask_show(bid: str) -> str:
    b = load(bid)
    r = b.get("round") or {}
    return "batch %s: round %s\n%s" % (bid, r.get("status") or "not opened", _render(r.get("questions") or []))


# ---------------------------------------------------------------- the gate (item 9 and worktree new)

def round_refusal(key: str) -> str:
    """Why `shipwright ask open KEY` is the wrong round: KEY is one of several bug tickets in flight, whose questions are asked once together."""
    b = mine_batch(key)
    if b and len(b.get("keys") or []) > 1:
        return ("%s is in batch %s (%s): its questions are asked in the batch's one round, `shipwright batch ask open %s`"
                % (key, b["id"], ", ".join(b["keys"]), b["id"]))
    ck = _checklist()
    if ck.exists(key):
        p = peers(key, ck.load(key))
        if p:
            return ("%s is in flight with %s: finish phase 1 of each, plan them together (`shipwright batch plan %s`), then ask one round for all "
                    "(`shipwright batch ask open ID`)" % (key, ", ".join(p), " ".join(sorted([key] + p))))
    return ""


def _built(key: str) -> bool:
    ck = _checklist()
    if not ck.exists(key):
        return False
    try:
        return ck.item(ck.load(key), 13)["status"] in ck.CLOSED
    except ck.StepError:
        return False


def gate(key: str, s: dict, worktree: bool = False, base_ref: str = "", repo: str = "") -> str:
    """Why KEY may not build yet (item 9, or `worktree new`), or "". Only for a bug ticket in flight with others."""
    if not _open_bug(s):
        return ""
    what = "`shipwright worktree new`" if worktree else "item 9"
    p = peers(key, s)
    b = mine_batch(key)
    if not b:
        if not p:
            return ""
        keys = " ".join(sorted([key] + p))
        return ("STOP before %s: %s is one of several bug tickets in flight (%s). Run phase 1 (items 1 to 8, `step facts`, `step source-check`) for "
                "every one of them, then plan them together before any worktree or builder: `shipwright batch plan %s`. Tickets that share a "
                "source, a fix place or a file are designed as one; the rest go on alone after the batch's one question round"
                % (what, key, ", ".join(p), keys))
    late = [x for x in p if x not in b["keys"]]
    if late:
        return ("STOP before %s: %s joined the tickets in flight after batch %s was planned: plan again with every ticket, `shipwright batch plan %s`"
                % (what, ", ".join(late), b["id"], " ".join(sorted(set(b["keys"]) | set(late)))))
    g = _group_of(b, key)
    if g.get("overlap") and b.get("status") != "planned":
        return ("STOP before %s: %s overlaps with %s in batch %s, so they are one design, not separate fixes. %s"
                % (what, key, ", ".join(x for x in g["keys"] if x != key), b["id"], next_step(b)))
    if (b.get("round") or {}).get("status") != "closed":
        return "STOP before %s: batch %s's one question round is not closed. %s" % (what, b["id"], next_step(b))
    if not g.get("overlap"):
        return ""
    d = b.get("design") or {}
    drop = next((x for x in d.get("dropped") or [] if x.get("ticket") == key), None)
    if drop:
        return ("batch %s's design drops %s (%s): nothing is built for it. Record its valid answer as \"not valid: ...\" with the reason and its cite (`shipwright step facts %s ... "
                "--answers FILE`), then end its checklist with `shipwright step block 9 %s --ask invalid --reason TEXT`; or record the design again "
                "with it in an item" % (b["id"], key, drop.get("why", ""), key, key))
    it = (d.get("ticket_item") or {}).get(key)
    if not it:
        return "batch %s's design has no item for %s: record the design again with it in one item (`shipwright batch design %s ...`)" % (b["id"], key, b["id"])
    own = d["owner"][it]
    if own != key:
        return ("%s is fixed by %s's item %s in batch %s: nothing is built under %s. When %s's PR is open, prove it fixes %s with the confirm "
                "checklist (`shipwright step start %s --kind confirm --force`, item 2 `--fix pr-N`), and name %s in that PR"
                % (key, own, it, b["id"], key, own, key, key, key))
    for dep in d["depends_on"].get(it) or []:
        dk = d["owner"][dep]
        if not _built(dk):
            return ("planned order: %s's item %s depends on %s (%s), which is not built yet (its item 13, the reviewed commit, is open). Build %s first; "
                    "batch %s merges %s" % (key, it, dep, dk, dep, b["id"], " -> ".join(d["merge_order"])))
    if worktree:
        mine = d["repo"][it]
        same = [dep for dep in d["depends_on"].get(it) or [] if d["repo"][dep] == mine]
        if same:
            strat = (d.get("pr_strategy") or {}).get(mine)
            want = "shipwright/%s" % d["owner"][same[-1]]
            if strat == "whole":
                return ("batch %s lands %s as one whole PR: %s's item %s continues in %s's worktree (branch %s); close item 9 with that worktree "
                        "(`shipwright step done 9 %s --worktree PATH`) instead of a new one" % (b["id"], mine, key, it, d["owner"][same[-1]], want, key))
            if base_ref != want:
                return ("batch %s stacks %s: %s's item %s is cut from %s's branch: `shipwright worktree new %s --repo %s --base %s`"
                        % (b["id"], mine, key, it, d["owner"][same[-1]], key, mine, want))
    return ""


# ---------------------------------------------------------------- source recheck escalation

def shared_places(key: str, rec: dict) -> list:
    """Places a source recheck of KEY found that are another open bug ticket's source, fix place or uncovered place, among the tickets THIS session
    works: one design across the tickets, not a line in the PR. [{key, repo, path}]."""
    out = []
    mine = {(p.get("repo") or "", _norm(p.get("path"))) for p in rec.get("producers") or []}
    if not mine:
        return out
    me = _checklist().load(key) or {}
    for k, o in _all_checklists().items():
        if k == key or not _open_bug(o) or not ((o.get("phase1") or {}).get("answers")) or not same_session(me, o):
            continue                                  # only tickets this session works: another terminal's tickets are theirs
        theirs = files_of(places(k, o))
        for f in sorted(mine):
            if f in theirs or (not f[0] and any(t[1] == f[1] for t in theirs)) or any(not t[0] and t[1] == f[1] for t in theirs):
                out.append({"key": k, "repo": f[0], "path": f[1]})
    return out


def designed_file(key: str, repo: str, path: str) -> str:
    """The batch item whose files include repo:path, when KEY's batch design assigns it ("" otherwise): such a place is built, not PR text."""
    b = batch_of(key)
    d = (b or {}).get("design") or {}
    for it in d.get("items") or []:
        if (str(it.get("repo") or "") in ("", repo) or not repo) and _norm(path) in [_norm(f) for f in it.get("files") or []]:
            return str(it.get("id"))
    return ""


# ---------------------------------------------------------------- CLI

def _arg(a: list, flag: str, default: str = "") -> str:
    return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default


def _args(a: list, flag: str) -> list:
    return [a[i + 1] for i, x in enumerate(a) if x == flag and i + 1 < len(a)]


def main(a: list) -> int:
    try:
        sub = a[0] if a else ""
        if sub == "plan":
            keys = [x for x in a[1:] if KEY_RE.match(x)]
            touch = {}
            for t in _args(a, "--touch"):
                k, _, rest = t.partition("=")
                if not KEY_RE.match(k) or ":" not in rest:
                    raise BatchError("--touch KEY=REPO:PATH (a file this ticket's fix will change)")
                touch.setdefault(k, []).append(rest)
            b = plan(keys, touch)
            print(render(b) + "\n\n" + next_step(b))
            return 0
        if sub == "drop":
            print(drop(a[1] if len(a) > 1 else "", _arg(a, "--reason")))
            return 0
        if sub == "show":
            ref = a[1] if len(a) > 1 else ""
            b = batch_of(ref) or load(ref)
            print(render(b) + "\n\n" + next_step(b))
            return 0
        if sub == "design":
            print(design(a[1] if len(a) > 1 else "", _arg(a, "--file"), _arg(a, "--review"), _arg(a, "--verdict")))
            return 0
        if sub == "question":
            ts = [x for x in _arg(a, "--tickets").split(",") if x]
            print(question(a[1] if len(a) > 1 else "", _arg(a, "--class"), _arg(a, "--question"), _arg(a, "--default"), _arg(a, "--evidence"), ts))
            return 0
        if sub == "ask":
            op, bid = (a[1] if len(a) > 1 else ""), (a[2] if len(a) > 2 else "")
            if op == "open":
                print(ask_open(bid))
            elif op == "answer":
                if len(a) < 4 or not a[3].isdigit():
                    raise BatchError("usage: shipwright batch ask answer ID N --text TEXT")
                print(ask_answer(bid, int(a[3]), _arg(a, "--text")))
            elif op == "close":
                print(ask_close(bid))
            elif op == "show":
                print(ask_show(bid))
            else:
                raise BatchError("usage: shipwright batch ask open|answer|close|show ID")
            return 0
    except ValueError as e:
        print("batch: %s" % e, file=sys.stderr)
        return 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
