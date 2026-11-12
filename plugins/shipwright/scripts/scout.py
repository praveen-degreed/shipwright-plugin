"""Scout: a deterministic first pass over the checked-out repos, so the investigating agent starts from a short ranked brief instead of
spending dozens of model turns searching. No model calls. Stdlib only.

    shipwright scout KEY|--ticket FILE [--repos NAME,...] [--out FILE]

It takes identifiers and phrases from the ticket text, counts which repos and files mention them (rare terms weigh more), shows the top
matching lines and the recent history of the top files, and adds route chains for terms that look like endpoints. It is a lead list, not proof:
a file that matches many terms is where to read first; the cause may still be elsewhere."""

from __future__ import annotations

import math
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gitref  # noqa: E402

STOP = set("""the and for with that this from have has not are was were but all any can will would should could into onto than then them they their there when where which while who
what why how also just only more most some such very been being does doing done each other over under again once both few own same too our out off about after before above below between
because during further here these those through until your you report ticket issue problem users user description expected actual behavior behaviour steps environment severity priority org""".split())
GENERIC_FILE = re.compile(r"(^|/)(tests?|__tests__|e2e|node_modules|dist|bin|obj|migrations/archive|archive|mocks?|fixtures?|snapshots?|specs?|docs?|reviews?|\.claude|\.github|\.specify)(/|$)|\.(html?|md|txt)$|\.(lock|min\.js|map|snap|png|jpg|svg)$|package-lock\.json$|\.spec\.|\.test\.|(^|/)test_|Tests?\.cs$", re.I)
CAMEL = re.compile(r"\b[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+\b")
SNAKE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
UPPER = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b|\b[A-Z]{3}[A-Z0-9]{6,}\b")
HEADER = re.compile(r"\b[A-Za-z]+(?:-[A-Za-z]+){2,}\b")
PATH = re.compile(r"(?<![\w:])/[A-Za-z][\w{}.\-/]{3,}")
QUOTED = re.compile(r"[\"'`“”]([^\"'`“”\n]{4,60})[\"'`“”]")
PHRASE = re.compile(r"\b(?:[A-Z][a-z]{2,}[ \t]){1,2}[A-Z][a-z]{2,}\b")      # spaces only: "Bug\nSummary" is not a phrase
JIRA_LABEL = re.compile(r"(?m)^\s*(?:Issue Type|Summary|Description|Steps to Reproduce|Expected Result|Actual Result|Impact|Environment|Frequency|Priority|Attachments(?: / Logs)?|Session ID|URL)\b\s*:?")


def _words(s: str) -> list:
    return [w for w in re.findall(r"[A-Za-z][A-Za-z0-9]+", s) if w.lower() not in STOP]


GENERIC_WORDS = set("ticket tickets jira issue issues user users description expected actual behavior behaviour steps environment severity priority report reports problem".split())
PLAIN_STOP = set("""needs need wants want access answer answers question questions tailor recommendations recommendation learner learners feature features task tasks request requests
make makes want would should could able allow allows enable enables support supports provide provides improve improvement ability add adds adding new existing current something everything""".split())


def plain_terms(text: str, limit: int = 12) -> list:
    """Two-word phrases from plain prose ("team context"), each as variants joined by | (teamcontext, team_context, team-context, team context),
    so a request written in ordinary words can still be searched. The title line weighs more. The ones that hit nothing are dropped later by the scan."""
    count, order = {}, []
    for ln_no, ln in enumerate([l for l in text.splitlines() if l.strip()]):
        for clause in re.split(r"[.!?;:,()\[\]\"]|\s[-\u2013\u2014]\s", ln):
            ws = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9]{3,}", clause) if w.lower() not in STOP and w.lower() not in PLAIN_STOP and w.lower() not in GENERIC_WORDS]
            for a, b in zip(ws, ws[1:]):
                k = (a, b)
                if k not in count:
                    order.append(k)
                count[k] = count.get(k, 0) + (3 if ln_no == 0 else 1)
    ranked = sorted(order, key=lambda k: (-count[k], order.index(k)))[:limit]
    return ["%s %s|%s%s|%s_%s|%s-%s" % (a, b, a, b, a, b, a, b) for a, b in ranked]


def extract_terms(text: str, limit: int = 24) -> list:
    """Identifiers and phrases worth searching for, most specific first (by the shape of the term, before any counting)."""
    text = JIRA_LABEL.sub("", text)        # the ticket form's own field names say nothing about the code
    found, seen = [], set()

    def add(t, w):
        k = t.lower()
        if len(t) >= 5 and k not in STOP and k not in seen:
            seen.add(k)
            found.append((w, t))

    for rx, w in ((UPPER, 5), (CAMEL, 5), (SNAKE, 4), (HEADER, 4), (PATH, 4)):
        for m in rx.findall(text):
            add(m.strip().rstrip(".,;:)]}'\""), w)
    for q in QUOTED.findall(text):
        ws = _words(q)
        if 1 <= len(ws) <= 4:
            add("".join(ws), 3)                 # "Credit Detailed" -> CreditDetailed
            if len(ws) > 1:
                add(ws[0] + ws[1][:6], 2)
    for ph in PHRASE.findall(text):
        ws = _words(ph)
        if len(ws) >= 2:
            add("".join(ws[-2:]), 3)
            add("".join(w[:6] for w in ws[-2:]), 2)  # stems: CreditDetail
    found.sort(key=lambda x: -x[0])
    out = [t for _, t in found[:limit]]
    for pt in plain_terms(text):
        if len(out) >= limit:
            break
        out.append(pt)
    return out


def _git_grep_files(tree, term: str) -> list:
    """Files that mention a term; a term may be variants joined by |, any one of which counts."""
    files = set()
    for v in term.split("|"):
        files.update(f for f in tree.grep_files(v) if f and not GENERIC_FILE.search(f))
    return sorted(files)


def _lines(tree, file: str, terms: list, per_term: int = 2, width: int = 130) -> list:
    out = []
    for t in terms[:6]:
        out += tree.grep_lines(file, t.split("|"), per_term)[:per_term]
    return [(ln, tx.strip()[:width]) for ln, tx in out]


def scan(repos: dict, terms: list, top: int = 8, max_workers: int = 8, boost: dict = None) -> dict:
    """repos: name -> a gitref.Tree. Returns {repo: {"hits": {term: nfiles}, "files": [(score, file, [terms])]}}."""
    repos = {n: gitref.as_tree(p) for n, p in repos.items()}
    jobs = [(n, p, t) for n, p in repos.items() for t in terms]
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        res = list(ex.map(lambda j: (j[0], j[2], _git_grep_files(j[1], j[2])), jobs))
    out = {}
    for name in repos:
        hits, per_file = {}, {}
        for n, t, files in res:
            if n != name or not files:
                continue
            if len(files) > 300:      # too common to say anything
                continue
            hits[t] = len(files)
            w = (1.0 / math.log2(2 + len(files))) * (boost or {}).get(t, 1.0)
            for f in files:
                per_file.setdefault(f, []).append((t, w))
        ranked = sorted(((sum(w for _, w in v), f, [t for t, _ in v]) for f, v in per_file.items()), key=lambda x: (-x[0], x[1]))[:top]
        out[name] = {"hits": hits, "files": ranked}
    return out


def history(tree, file: str, n: int = 3) -> list:
    return [l[:110] for l in tree.log(file, n)]


def brief(text: str, repos: dict, max_chars: int = 9000, with_routes: bool = True) -> str:
    repos = {n: gitref.as_tree(p) for n, p in repos.items()}      # a Tree as it is; a path as a plain folder
    terms = extract_terms(text)
    title = next((l for l in text.splitlines() if l.strip()), "").lower()
    boost = {t: 2.5 for t in terms if any(v.lower() in title for v in t.split("|"))}   # words in the ticket title are what it is about
    found = scan(repos, terms, boost=boost)
    L = ["# Scout brief (deterministic; a lead list, not proof)", "", "Terms searched: " + ", ".join(t.split("|")[0] for t in terms), ""]
    heads = []
    for n, p in repos.items():
        heads.append("%s@%s" % (n, p.head()))
    L += ["Read at (origin/main through git, no checkout folder): " + ", ".join(heads), ""]
    ranked_repos = sorted(found.items(), key=lambda kv: -sum(f[0] for f in kv[1]["files"][:3]))
    L.append("## Where the terms are (repos ranked by their best files)")
    for name, d in ranked_repos:
        if not d["files"]:
            L.append("- %s: no term hits" % name)
            continue
        L.append("- %s: %d term(s) hit; top score %.2f" % (name, len(d["hits"]), d["files"][0][0]))
    L.append("")
    shown = 0
    for name, d in ranked_repos:
        if not d["files"]:
            continue
        L.append("## %s" % name)
        for score, f, ts in d["files"][:6]:
            L.append("- `%s` (%.2f; %s)" % (f, score, ", ".join(t.split("|")[0] for t in ts[:4])))
            if shown < 12:
                for ln, tx in _lines(repos[name], f, ts):
                    L.append("    %d: %s" % (ln, tx))
                for h in history(repos[name], f, 2):
                    L.append("    log: " + h)
                shown += 1
        L.append("")
    try:
        import investigate
        L.append("## Recent changes to the top files (last 60 days up to main: most bugs are a recent change; read these first)")
        shown_r = 0
        for name, d in ranked_repos:
            fl = [f for _, f, _ in d["files"][:5]]
            if not fl:
                continue
            for c in investigate.suspects(Path(repos[name].root), fl, 60, extract_terms(text)[:6], limit=5, ref=repos[name].ref or ""):
                L.append("- %s %s %s (%s): %s  [%s]%s" % (name.split("@")[0], c["commit"], c["date"], c["author"][:12], c["subject"][:75], ", ".join(f.split("/")[-1] for f in c["files"][:3]),
                                                           "  terms: " + ",".join(c["terms"]) if c["terms"] else ""))
                shown_r += 1
        if not shown_r:
            L.append("- none in the window")
        L.append("")
    except Exception as e:
        L.append("(recent-change scan skipped: %s)" % type(e).__name__)
    try:
        import capabilities
        allc = capabilities.scan(repos)
        caps = capabilities.match(allc, text, limit=4)
        inplay = {n.split("@")[0] for n, d in found.items() if d["files"]}
        aid = [c for c in capabilities.aids(allc, inplay, text) if (c["repo"], c["name"]) not in {(m["repo"], m["name"]) for m in caps}]
        if caps or aid:
            L.append("## Repo skills and agents (instruction text: read it before following it)")
            for c in caps:
                L.append("- possibly relevant (shares rare words with the ticket): %s %s `%s`: %s  [%s]" % (c["repo"], c["kind"], c["name"], c["description"][:100], c["path"]))
            for c in aid[:16]:
                L.append("- aid in a repo you are reading: %s %s `%s`: %s  [%s]" % (c["repo"], c["kind"], c["name"], c["description"][:90], c["path"]))
            L.append("")
    except Exception as e:
        L.append("(capability matching skipped: %s)" % type(e).__name__)
    if with_routes:
        try:
            import routemap
            idx = routemap.build(repos)
            lc = [v.lower() for t in terms for v in t.split("|")]
            rts = [r for r in idx["records"] if r["kind"] in ("server", "const", "client") and r.get("norm") and any(t in r["norm"] or t in (r.get("symbol") or "").lower() for t in lc)]
            if rts:
                L.append("## Routes that match (use `shipwright trace find FRAGMENT` for the full chain)")
                for r in rts[:10]:
                    L.append("- %s %s  %s:%s [%s]" % (r.get("method", ""), r["path"] or "(unresolved)", r["file"], r["line"], r["repo"]))
        except Exception as e:  # the brief is still useful without routes
            L.append("(route matching skipped: %s)" % type(e).__name__)
    text_out = "\n".join(L)
    return text_out if len(text_out) <= max_chars else text_out[:max_chars] + "\n... (truncated; rerun with --max-chars)"


def main(a: list, home: Path, find_repos=None) -> int:
    def arg(flag, default=None):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default

    tf = arg("--ticket")
    if not tf and len(a) > 1 and not a[1].startswith("-"):
        cand = home / "triage" / a[1].lower() / "ticket.md"
        tf = str(cand) if cand.is_file() else None
    if not tf or not Path(tf).is_file():
        print("usage: shipwright scout KEY|--ticket FILE [--repos NAME,...] [--out FILE]\n(KEY needs the ticket read first: shipwright triage start KEY)", file=sys.stderr)
        return 1
    avail = {n: p for n, p in find_repos().items()} if find_repos else {}
    if arg("--repos"):
        want = set(arg("--repos").split(","))
        avail = {n: p for n, p in avail.items() if n.split("@")[0] in want}
    if not avail:
        print("no clones of the known repos found (set SHIPWRIGHT_REPOS_ROOT; the clones live under ~/Degreed)", file=sys.stderr)
        return 1
    avail = {n: gitref.Tree(p, fetch="--no-fetch" not in a) for n, p in avail.items()}   # each clone read at the fetched origin/main through git
    out = brief(Path(tf).read_text(), avail, int(arg("--max-chars", "9000")))
    if arg("--out"):
        Path(arg("--out")).write_text(out)
        print("scout brief written: %s (%d chars)" % (arg("--out"), len(out)))
    else:
        print(out)
    return 0
