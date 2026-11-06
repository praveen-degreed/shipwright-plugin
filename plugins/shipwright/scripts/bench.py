"""Benchmark: judge the investigation on merged bug fixes it was NOT tuned on. Stdlib only.

    shipwright bench cases [--repos NAME=PATH ...] [--since "8 months ago"] [--max-files N] [--out FILE]   mine fixed tickets from git history (free)
    shipwright bench score CASE.json PROPOSAL.json        score one proposal against the real fix (free)
    shipwright bench run --cases FILE --keys K1,K2 --out DIR [--parallel N]   run the investigation on cases, score, report (costs money: ~$2-5 each)

A case is a ticket key, an as-of date just before its first commit anywhere, and the files the real fix changed (the answer key). Nothing in the
answer key is given to the investigation: it runs on checkouts rewound to the as-of date. Cases it was tuned on are marked `dev`; the rest are `test`
(held out). A change to the tool is kept only if it helps the `test` cases."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

KEY = re.compile(r"\b([A-Z][A-Z0-9]{1,9}-\d{2,6})\b")
FIXY = re.compile(r"\b(fix|fixes|fixed|bug|regress\w*|crash\w*|wrong|incorrect|fail\w*|broken|error)\b", re.I)
SKIP_SUBJECT = re.compile(r"pentest|vulnerab|\bbump\b|dependenc|chore|\bdocs?\b|format|revert|merge|deploy|pipeline|workflow|terraform|helm|lint", re.I)
SKIP_KEYS = ("DV-", "INFRA-")
CODE_EXT = (".py", ".cs", ".ts", ".tsx", ".js", ".sql", ".html", ".scss", ".css", ".razor", ".java", ".go", ".yml", ".yaml", ".json")
NOT_CODE = re.compile(r"(^|/)(tests?|__tests__|e2e|node_modules|dist|bin|obj|migrations/archive|archive|mocks?|fixtures?|snapshots?|docs?)(/|$)|\.(lock|snap|md|png|svg)$|package-lock\.json$|\.spec\.|\.test\.|(^|/)test_|Tests?\.cs$|CHANGELOG", re.I)
TUNED_ON = ("PD-137545", "PD-135615", "AIDATASCI-5417", "PD-133874")   # seen while building the tool: development cases, not held out


def _git(repo, *a):
    return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True, timeout=300).stdout


def mine(repos: dict, since: str = "8 months ago", max_files: int = 8, tuned: tuple = TUNED_ON) -> list:
    by = {}
    for name, p in repos.items():
        ref = "origin/main" if _git(p, "rev-parse", "--verify", "--quiet", "origin/main").strip() else "HEAD"
        for line in _git(p, "log", ref, "--no-merges", "--since=%s" % since, "--format=%H|%cs|%s").splitlines():
            h, d, subj = line.split("|", 2)
            m = KEY.search(subj)
            if not m or m.group(1).startswith(SKIP_KEYS) or SKIP_SUBJECT.search(subj) or not FIXY.search(subj):
                continue
            files = []
            for ln in _git(p, "show", "--numstat", "--format=", h).splitlines():
                parts = ln.split("\t")
                if len(parts) == 3 and parts[2].endswith(CODE_EXT) and not NOT_CODE.search(parts[2]):
                    files.append({"repo": name, "path": parts[2], "adds": parts[0], "dels": parts[1]})
            if files:
                c = by.setdefault(m.group(1), {"key": m.group(1), "subjects": [], "truth": {}, "commits": []})
                c["subjects"].append("%s: %s" % (name, subj[:90]))
                c["commits"].append({"repo": name, "sha": h[:10], "date": d})
                for f in files:
                    c["truth"][(f["repo"], f["path"])] = f
    cases = []
    for k, c in by.items():
        truth = list(c["truth"].values())
        if not truth or len(truth) > max_files:
            continue
        first = min(_first_date(repos, k), min(x["date"] for x in c["commits"]))
        cases.append({"key": k, "asof": first, "split": "dev" if k in tuned else "test", "repos": sorted({t["repo"] for t in truth}),
                      "truth": truth, "subjects": c["subjects"][:3], "commits": c["commits"]})
    return sorted(cases, key=lambda c: c["asof"], reverse=True)


def _first_date(repos: dict, key: str) -> str:
    best = "9999-12-31"
    for name, p in repos.items():
        ref = "origin/main" if _git(p, "rev-parse", "--verify", "--quiet", "origin/main").strip() else "HEAD"
        ds = _git(p, "log", ref, "--format=%cs", "--grep=%s" % key).split()
        if ds:
            best = min(best, min(ds))
    return best


def _norm(repo: str, path: str) -> tuple:
    return (repo.replace("degreed-", "").lower(), path.strip("/"))


def _hit(ref: dict, truth_set: set) -> bool:
    r, p = _norm(ref.get("repo", ""), ref.get("path", ""))
    return any(r == tr and (p == tp or p.endswith("/" + tp) or tp.endswith("/" + p)) for tr, tp in truth_set)


def score(case: dict, proposal: dict) -> dict:
    """How close a proposal came to the real fix. Files are the answer key: where the real fix changed code."""
    truth = {_norm(t["repo"], t["path"]) for t in case["truth"]}
    bug = proposal.get("bug") or {}
    where = list(bug.get("where") or []) + ([bug["origin"]] if bug.get("origin") else [])
    opts = (proposal.get("solution") or {}).get("options") or []
    rec = next((o for o in opts if o.get("name") == (proposal.get("solution") or {}).get("recommended")), {})
    opt_refs = [w for o in opts for w in o.get("where") or []]

    def covered(refs):
        return {t for t in truth if any(_hit(r, {t}) for r in refs)}

    w, o, r = covered(where), covered(opt_refs), covered(rec.get("where") or [])
    orig = covered([bug["origin"]]) if bug.get("origin") else set()
    wpaths = {(x.get("repo"), x.get("path")) for x in where}
    prec = (sum(1 for x in where if _hit(x, truth)) / len(where)) if where else 0.0
    n = len(truth)
    return {"key": case["key"], "split": case.get("split"), "truth_files": n,
            "where_recall": round(len(w) / n, 2), "options_recall": round(len(o) / n, 2), "recommended_recall": round(len(r) / n, 2),
            "origin_hit": bool(orig), "where_precision": round(prec, 2),
            "recommended_layer": rec.get("layer", ""), "recommended_is_restore": bool(rec.get("restores_previous")),
            "wrong_repo_only": bool(where) and not w and any(x.get("repo") for x in where) and not any(_hit(x, truth) for x in opt_refs)}


def summarize(scores: list) -> dict:
    out = {}
    for split in ("dev", "test"):
        s = [x for x in scores if x.get("split") == split]
        if not s:
            continue
        avg = lambda k: round(sum(x[k] for x in s) / len(s), 2)  # noqa: E731
        out[split] = {"cases": len(s), "where_recall": avg("where_recall"), "options_recall": avg("options_recall"), "recommended_recall": avg("recommended_recall"),
                      "origin_hit_rate": round(sum(1 for x in s if x["origin_hit"]) / len(s), 2), "where_precision": avg("where_precision"),
                      "cost_usd": round(sum(x.get("cost_usd", 0) for x in s), 2)}
    return out


# ---------------------------------------------------------------- the paid part
def run(cases_file: Path, keys: list, out_dir: Path, parallel: int = 3, observability: str = "none", sub_model: str = "") -> dict:
    cases = {c["key"]: c for c in json.loads(cases_file.read_text())}
    plugin = Path(__file__).resolve().parent.parent
    tools = ("Agent,Read,Grep,Glob,Write,Bash(shipwright:*),Bash(git:*),Bash(ls:*),Bash(cat:*),Bash(grep:*),Bash(rg:*),Bash(find:*),Bash(sed:*),"
             "Bash(head:*),Bash(tail:*),Bash(wc:*),Bash(mkdir:*),Bash(python3:*),Bash(sleep:*)")
    out_dir.mkdir(parents=True, exist_ok=False)          # never reuse or delete a folder
    started = {}
    for k in keys:
        c = cases[k]
        home = out_dir / k
        home.mkdir()
        env = dict(os.environ, SHIPWRIGHT_HOME=str(home), SHIPWRIGHT_ALLOWED_TOOLS=tools, PATH=str(plugin / "bin") + os.pathsep + os.environ["PATH"])
        cmd = [sys.executable, str(plugin / "driver" / "swdriver.py"), "investigate", k, "--background", "--asof", c["asof"], "--observability", observability]
        if sub_model:
            cmd += ["--sub-model", sub_model]
        subprocess.run(cmd, env=env, capture_output=True, text=True)
        started[k] = home
        while sum(1 for h in started.values() if _status(h)[0] not in ("awaiting_human", "done", "failed", "stopped")) >= parallel:
            time.sleep(10)
    deadline = time.time() + 3600
    while time.time() < deadline and any(_status(h)[0] not in ("awaiting_human", "done", "failed", "stopped") for h in started.values()):
        time.sleep(10)
    scores = []
    for k, home in started.items():
        st, cost = _status(home)
        pf = list(home.glob("investigations/*/proposal.json"))
        if not pf:
            scores.append({"key": k, "split": cases[k].get("split"), "failed": st, "cost_usd": cost, "truth_files": len(cases[k]["truth"]), "where_recall": 0, "options_recall": 0,
                           "recommended_recall": 0, "origin_hit": False, "where_precision": 0, "recommended_layer": "", "recommended_is_restore": False, "wrong_repo_only": False})
            continue
        s = score(cases[k], json.loads(pf[0].read_text()))
        s["cost_usd"] = cost
        scores.append(s)
    report = {"scores": scores, "summary": summarize(scores)}
    (out_dir / "report.json").write_text(json.dumps(report, indent=1))
    return report


def _status(home: Path) -> tuple:
    plugin = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(plugin / "driver" / "swdriver.py"), "list"], env=dict(os.environ, SHIPWRIGHT_HOME=str(home)), capture_output=True, text=True)
    parts = r.stdout.split()
    try:
        return parts[1], float(parts[2].lstrip("$"))
    except (IndexError, ValueError):
        return "queued", 0.0


def render(report: dict) -> str:
    L = ["| key | split | where | options | recommended | origin | precision | cost |", "|---|---|---|---|---|---|---|---|"]
    for s in report["scores"]:
        L.append("| %s | %s | %.0f%% | %.0f%% | %.0f%% | %s | %.0f%% | $%.2f |" % (s["key"], s.get("split"), s["where_recall"] * 100, s["options_recall"] * 100,
                                                                         s["recommended_recall"] * 100, "yes" if s["origin_hit"] else "no", s["where_precision"] * 100, s.get("cost_usd", 0)))
    for split, m in report["summary"].items():
        L.append("\n**%s (%d cases)**: where %.0f%%, options %.0f%%, recommended %.0f%%, origin %.0f%%, precision %.0f%%, $%.2f" % (
            split, m["cases"], m["where_recall"] * 100, m["options_recall"] * 100, m["recommended_recall"] * 100, m["origin_hit_rate"] * 100, m["where_precision"] * 100, m["cost_usd"]))
    return "\n".join(L)


def main(a: list, find_repos) -> int:
    def arg(flag, default=None):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default

    sub = a[1] if len(a) > 1 else ""
    if sub == "cases":
        repos = dict(x.split("=", 1) for i, x in enumerate(a) if i and a[i - 1] == "--repos" and "=" in x) or find_repos()
        cs = mine(repos, arg("--since", "8 months ago"), int(arg("--max-files", "8")))
        if arg("--out"):
            Path(arg("--out")).write_text(json.dumps(cs, indent=1))
        for c in cs[:40]:
            print("%-16s %-4s asof %s  %-34s %d files  %s" % (c["key"], c["split"], c["asof"], ",".join(r.replace("degreed-", "") for r in c["repos"]), len(c["truth"]), c["subjects"][0][:60]))
        print("\n%d cases (%d held out)" % (len(cs), sum(1 for c in cs if c["split"] == "test")))
        return 0
    if sub == "score" and len(a) >= 4:
        print(json.dumps(score(json.loads(Path(a[2]).read_text()), json.loads(Path(a[3]).read_text())), indent=1))
        return 0
    if sub == "run" and arg("--cases") and arg("--keys") and arg("--out"):
        rep = run(Path(arg("--cases")), arg("--keys").split(","), Path(arg("--out")), int(arg("--parallel", "3")), arg("--observability", "none"), arg("--sub-model", ""))
        print(render(rep))
        return 0
    print("usage: shipwright bench cases|score|run ...", file=sys.stderr)
    return 1
