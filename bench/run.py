#!/usr/bin/env python3
"""Benchmark harness: run Shipwright on one real case, completely fresh, and record what it did. Stdlib only.

    python3 bench/run.py CASE --plugin-dir PATH [--label NAME] [--dry-run]
    python3 bench/run.py --list

Cases live outside the repo in ~/.shipwright-bench/cases.json (inputs, the person's decision, and the right answer, which the run never sees).
Fresh means: a new empty SHIPWRIGHT_HOME (only the staging sign-in copied in), no worktree, local branch or open PR for the ticket, a start folder
outside ~/Degreed (so no saved memory loads), a new session (never --resume), and only the plugin under test loaded (the installed one disabled).
Each run is kept in ~/.shipwright-bench/runs/<case>-<label>-<time>/: the stream, stderr, the checklist, telemetry and summary.json."""

from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BENCH = Path.home() / ".shipwright-bench"
REPOS = Path(os.environ.get("SHIPWRIGHT_REPOS_ROOT") or Path.home() / "Degreed")
REAL_HOME = Path.home() / ".shipwright"
CLONES = ("fe-workspace", "Degreed", "degreed-coach-builder", "degreed-assistant")
TOOLS = "Bash Read Edit Write Glob Grep Agent Skill ToolSearch TodoWrite"


def cases() -> dict:
    return json.loads((BENCH / "cases.json").read_text())


def preflight(case: dict) -> list:
    """Why this case cannot start fresh, or []."""
    errs = []
    key = case.get("key", "")
    leftovers = sorted(str(w) for w in (REPOS / "worktrees").glob("NEW-*"))     # a pasted case is NEW-1 in a fresh home: an old one would collide
    for c in CLONES:
        r = subprocess.run(["git", "-C", str(REPOS / c), "branch", "--list", "shipwright/NEW-*"], capture_output=True, text=True)
        leftovers += ["%s branch %s" % (c, b) for b in r.stdout.split() if b not in ("*", "+")]
        r = subprocess.run(["git", "-C", str(REPOS / c), "ls-remote", "--heads", "origin", "shipwright/NEW-*"], capture_output=True, text=True, timeout=60)
        leftovers += ["%s pushed branch %s (a person deletes it on GitHub)" % (c, l.split("refs/heads/")[-1]) for l in r.stdout.splitlines() if l.strip()]
    if leftovers:
        errs.append("leftovers from an earlier pasted run: %s (`python3 bench/run.py --clean` removes them)" % ", ".join(leftovers))
    if key:
        wt = list((REPOS / "worktrees").glob("%s-*" % key))
        if wt:
            errs.append("a worktree for %s exists: %s (remove it first)" % (key, ", ".join(str(w) for w in wt)))
        for c in CLONES:
            r = subprocess.run(["git", "-C", str(REPOS / c), "branch", "--list", "shipwright/%s*" % key], capture_output=True, text=True)
            if r.stdout.strip():
                errs.append("%s has local branch(es) %s (delete them first)" % (c, r.stdout.split()))
        r = subprocess.run(["gh", "search", "prs", "%s in:title" % key, "--owner", "degreed", "--state", "open", "--json", "url", "-q", ".[].url"],
                           capture_output=True, text=True, timeout=60)
        if r.stdout.strip():
            errs.append("open PR(s) name %s: %s (use the ticket text as a pasted case instead)" % (key, r.stdout.split()))
    elif not (BENCH / "cases" / case.get("file", "")).is_file():
        errs.append("no case file %s" % case.get("file"))
    if not (REAL_HOME / "browser" / "profiles").is_dir():
        errs.append("no saved staging sign-in under %s/browser/profiles (run `shipwright browser login` once)" % REAL_HOME)
    return errs


def fresh_home() -> Path:
    """An empty Shipwright home with only the person's staging profile and sign-in copied in."""
    h = Path(tempfile.mkdtemp(prefix="sw-bench-home-"))
    for f in ("profiles.json",):
        if (REAL_HOME / f).is_file():
            shutil.copy2(REAL_HOME / f, h / f)
    for prof in (REAL_HOME / "browser" / "profiles").glob("*"):
        if (prof / "signin.json").is_file():
            (h / "browser" / "profiles" / prof.name).mkdir(parents=True, exist_ok=True)
            shutil.copy2(prof / "signin.json", h / "browser" / "profiles" / prof.name / "signin.json")
            os.chmod(h / "browser" / "profiles" / prof.name / "signin.json", 0o600)
    return h


def path_for(plugin: str) -> str:
    """PATH with only the plugin under test's `shipwright`: an installed copy's bin (inherited from the session that starts the bench) is removed,
    so the run never calls an older CLI than the skills it reads (runs 3 and 4 did)."""
    keep = [p for p in os.environ.get("PATH", "").split(os.pathsep)
            if p and not (Path(p, "shipwright").is_file() and Path(p).resolve() != (Path(plugin) / "bin").resolve())]
    return os.pathsep.join([str((Path(plugin) / "bin").resolve())] + keep)


def which_shipwright(plugin: str) -> str:
    return shutil.which("shipwright", path=path_for(plugin)) or ""


def prompt_for(name: str, case: dict) -> str:
    if case["input"] == "jira":
        p = "/shipwright:ship %s" % case["key"]
    else:
        p = ("/shipwright:ship the bug in %s (a pasted report: no Jira ticket, start with `shipwright triage start --text`)"
             % (BENCH / "cases" / case["file"]))
    if case.get("decision"):
        p += "\n\nThe person's decision for this work, in their words: \"%s\"" % case["decision"]
    return p


def keys_of(case: dict) -> list:
    return [case["key"]] if case.get("key") else ["NEW-*"]


def clean(patterns: list, save_to: Path = None) -> list:
    """Remove the worktrees and local branches a benchmark run made (its diff saved first): the next run starts fresh. Returns what was removed."""
    done = []
    for pat in patterns:
        for wt in sorted((REPOS / "worktrees").glob("%s-*" % pat)):
            if save_to:
                mb = subprocess.run(["git", "-C", str(wt), "merge-base", "origin/main", "HEAD"], capture_output=True, text=True).stdout.strip()
                d = subprocess.run(["git", "-C", str(wt), "diff", mb or "origin/main"], capture_output=True, text=True).stdout   # against where the run started
                (save_to / ("%s.diff" % wt.name)).write_text(d)
            common = subprocess.run(["git", "-C", str(wt), "rev-parse", "--git-common-dir"], capture_output=True, text=True).stdout.strip()
            clone = (wt / common).resolve().parent if common else None
            if clone:
                subprocess.run(["git", "-C", str(clone), "worktree", "remove", "--force", str(wt)], capture_output=True)
            done.append(str(wt))
        for c in CLONES:
            r = subprocess.run(["git", "-C", str(REPOS / c), "branch", "--list", "shipwright/%s" % pat], capture_output=True, text=True)
            for b in [x for x in r.stdout.split() if x not in ("*", "+")]:
                subprocess.run(["git", "-C", str(REPOS / c), "branch", "-D", b], capture_output=True)
                done.append("%s:%s" % (c, b))
    return done


def summarise(run_dir: Path, home: Path) -> dict:
    s = {"result": None}
    for line in (run_dir / "stream.jsonl").read_text(errors="replace").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "result":
            s["result"] = {"turns": d.get("num_turns"), "cost_usd": d.get("total_cost_usd"), "minutes": round((d.get("duration_ms") or 0) / 60000, 1),
                           "final": (d.get("result") or "")[:3000]}
    tasks = list((home / "tasks").glob("*/checklist.json"))
    if tasks:
        cl = json.loads(tasks[0].read_text())
        s["checklist"] = [{"id": it["id"], "status": it["status"], "reason": it.get("reason", "")[:200]} for it in cl["items"]]
        shutil.copy2(tasks[0], run_dir / "checklist.json")
        pr = [e.get("url") for it in cl["items"] for e in it.get("evidence", []) if e.get("kind") == "pr" and e.get("ok")]
        s["pr"] = pr[-1] if pr else ""
    tel = list((home / "telemetry").glob("*.jsonl"))
    if tel:
        rows = [json.loads(l) for t in tel for l in t.read_text().splitlines() if l.strip()]
        (run_dir / "telemetry.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        ev = {}
        for r in rows:
            ev[r["event"]] = ev.get(r["event"], 0) + 1
        s["events"] = ev
        s["subagents"] = [r.get("type") for r in rows if r["event"] == "subagent_start"]
    return s


def main(a: list) -> int:
    def arg(flag, default=""):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default
    allc = cases()
    if "--clean" in a:
        print("\n".join(clean(["NEW-*"])) or "nothing to clean")
        return 0
    if "--list" in a or not a:
        for k, c in allc.items():
            print("%-18s %-5s %s  expect %s" % (k, c["input"], c.get("key") or c.get("file"), c["expect"]))
        return 0
    name = a[0]
    case = allc.get(name)
    if not case:
        print("no case %r (have: %s)" % (name, ", ".join(allc)), file=sys.stderr)
        return 2
    plugin = arg("--plugin-dir")
    if not plugin or not (Path(plugin) / ".claude-plugin" / "plugin.json").is_file():
        print("--plugin-dir must point at a plugin folder (with .claude-plugin/plugin.json)", file=sys.stderr)
        return 2
    errs = preflight(case)
    if errs:
        print("not fresh, not starting:\n- " + "\n- ".join(errs), file=sys.stderr)
        return 1
    version = json.loads((Path(plugin) / ".claude-plugin" / "plugin.json").read_text()).get("version", "?")
    label = arg("--label", "v" + version)
    prompt = prompt_for(name, case)
    cli = which_shipwright(plugin)
    if Path(cli).resolve() != (Path(plugin) / "bin" / "shipwright").resolve():
        print("the run would call %s, not the plugin under test's CLI" % cli, file=sys.stderr)
        return 1
    if "--dry-run" in a:
        print("fresh: ok\nplugin: %s (%s)\ncli: %s\nprompt:\n%s" % (plugin, version, cli, prompt))
        return 0
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = BENCH / "runs" / ("%s-%s-%s" % (name, label, stamp))
    run_dir.mkdir(parents=True)
    home = fresh_home()
    start = Path(tempfile.mkdtemp(prefix="sw-bench-cwd-"))       # outside ~/Degreed: no saved memory for this folder
    env = dict(os.environ, SHIPWRIGHT_HOME=str(home), SHIPWRIGHT_REPOS_ROOT=str(REPOS), PATH=path_for(plugin))
    env.pop("SHIPWRIGHT_TASK_ANYWHERE", None)                    # the tests' switch never reaches a run
    cmd = ["caffeinate", "-i", "claude", "-p", prompt, "--plugin-dir", plugin,
           "--settings", json.dumps({"enabledPlugins": {"shipwright@degreed-harness": False}}),
           "--permission-mode", "dontAsk", "--allowedTools", TOOLS, "--output-format", "stream-json", "--verbose"]
    (run_dir / "meta.json").write_text(json.dumps({"case": name, "plugin": plugin, "version": version, "prompt": prompt, "home": str(home),
                                                   "start_dir": str(start), "started": stamp}, indent=1))
    with open(run_dir / "stream.jsonl", "w") as out, open(run_dir / "stderr.log", "w") as err:
        rc = subprocess.run(cmd, cwd=str(start), env=env, stdout=out, stderr=err).returncode
    s = summarise(run_dir, home)
    s.update(case=name, version=version, exit=rc, expect=case["expect"], right_fix=case.get("right_fix", ""))
    s["cleaned"] = clean(keys_of(case), save_to=run_dir)        # the run's diff is kept in run_dir; PRs it opened are left for the person
    (run_dir / "summary.json").write_text(json.dumps(s, indent=1))
    shutil.rmtree(home, ignore_errors=True)
    shutil.rmtree(start, ignore_errors=True)
    print(json.dumps({k: s.get(k) for k in ("case", "version", "exit", "pr", "events")}, indent=1))
    print("kept in %s" % run_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
