#!/usr/bin/env python3
"""Benchmark harness: run Shipwright on one real case, completely fresh, and record what it did. Stdlib only.

    python3 bench/run.py CASE --plugin-dir PATH [--label NAME] [--model ID] [--stop-after N] [--max-minutes N] [--stall-minutes N] [--local-only] [--unattended] [--dry-run]
    python3 bench/run.py --resume RUN_DIR --answers FILE|--defaults|--continue [--max-minutes N] [--stall-minutes N]
    python3 bench/run.py --list

Two phases, like a person at the keyboard: the run reads the ticket and every repo, opens its one question round (`shipwright ask open`) and
ends its turn with the questions; the harness keeps its home and prints them. The person answers in a file (JSON {"1": "their words", ...});
`--resume` continues the same session with those answers, verbatim, and the run goes on to the end. `--unattended` skips the round (the run
takes its stated defaults). A run with no progress (no item closed, no breakdown item started or done, no question round moved) for
--stall-minutes (default 45) is stopped and its stall report written: where it stopped and why, brought to the person instead of another run.

Cases live outside the repo in ~/.shipwright-bench/cases.json (inputs, the person's decision, and the right answer, which the run never sees).
Fresh means: a new empty SHIPWRIGHT_HOME (only the staging sign-in copied in), no worktree, local branch or open PR for the ticket, a start folder
outside ~/Degreed (so no saved memory loads), a new session (never --resume), and only the plugin under test loaded (the installed one disabled).
Each run is kept in ~/.shipwright-bench/runs/<case>-<label>-<time>/: the stream, stderr, the checklist, telemetry and summary.json."""

from __future__ import annotations

import datetime
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BENCH = Path.home() / ".shipwright-bench"
REPOS = Path(os.environ.get("SHIPWRIGHT_REPOS_ROOT") or next((p for p in (Path.home() / "DegreedHQ", Path.home() / "Degreed") if p.is_dir())))
# ~/DegreedHQ: one clone per repo on main, nothing else (2026-11-20). ~/Degreed holds 37 clone folders, and every one of them looked like a repo to
# the runs (the 1c A/B's first four runs cleared 25 to 27 "repo" doubts that were copies of the same four repos)
REAL_HOME = Path.home() / ".shipwright"
CLONES = ("fe-workspace", "Degreed", "degreed-coach-builder", "degreed-assistant")
TOOLS = "Bash Read Edit Write Glob Grep Agent Skill ToolSearch TodoWrite"
MODEL = "claude-sonnet-5-5"     # every run is pinned and states its model; this default matches every run logged before the pin (2026-11-20)


def pasted_key(case: dict) -> str:
    """The id a pasted case gets in a fresh home: the short description of its report's first line (what `triage start --text` makes)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "shipwright" / "scripts"))
    from common import local_id
    try:
        first = (BENCH / "cases" / case["file"]).read_text().strip().partition("\n")[0]
    except (OSError, KeyError):
        return ""
    return local_id(first)


def cases() -> dict:
    return json.loads((BENCH / "cases.json").read_text())


def preflight(case: dict) -> list:
    """Why this case cannot start fresh, or []."""
    errs = []
    key = case.get("key", "")
    pk = pasted_key(case) if not key else ""             # a pasted case has the id of its report in a fresh home: an old one would collide
    leftovers = sorted(str(w) for w in (REPOS / "worktrees").glob("%s-*" % pk)) if pk else []
    for c in CLONES if pk else ():
        r = subprocess.run(["git", "-C", str(REPOS / c), "branch", "--list", "shipwright/%s" % pk], capture_output=True, text=True)
        leftovers += ["%s branch %s" % (c, b) for b in r.stdout.split() if b not in ("*", "+")]
        # a pushed branch of that name (draft PRs a person keeps) no longer blocks: a pasted run's id is numbered when a branch holds it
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


NEEDED = {"datadog@claude-plugins-official", "degreed-fe-workspace@claude-code-workflows"}   # Shipwright's own tools come from these


def plugins_off() -> dict:
    """Every plugin the person has enabled, switched off for the run, except the ones Shipwright needs: a run sees only the plugin under test
    (learning 23: runs 11 and 12 also loaded maestro-qa-plugin, figma and slack, unused but not clean)."""
    on = {}
    for f in ("settings.json", "settings.local.json"):
        try:
            on.update(json.loads((Path.home() / ".claude" / f).read_text()).get("enabledPlugins") or {})
        except (OSError, ValueError):
            pass
    off = {k: False for k, v in on.items() if v and k not in NEEDED}
    off["shipwright@degreed-harness"] = False            # the installed copy: the plugin under test comes from --plugin-dir
    return off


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
    elif case.get("kind") == "feature":
        p = ("/shipwright:ship the request in %s (pasted: no Jira ticket, start with `shipwright triage start --text`)"
             % (BENCH / "cases" / case["file"]))
    else:
        p = ("/shipwright:ship the bug in %s (a pasted report: no Jira ticket, start with `shipwright triage start --text`)"
             % (BENCH / "cases" / case["file"]))
    if case.get("decision"):
        p += "\n\nThe person's decision for this work, in their words: \"%s\"" % case["decision"]
    return p


def keys_of(case: dict) -> list:
    return [case["key"]] if case.get("key") else [pasted_key(case)]


def clean(patterns: list, save_to: Path = None) -> list:
    """Remove the worktrees and local branches a benchmark run made (its diff saved first): the next run starts fresh. Returns what was removed."""
    done = []
    for pat in patterns:
        for wt in sorted((REPOS / "worktrees").glob("%s-*" % pat)):
            if save_to:
                mb = subprocess.run(["git", "-C", str(wt), "merge-base", "origin/main", "HEAD"], capture_output=True, text=True).stdout.strip()
                subprocess.run(["git", "-C", str(wt), "add", "-N", "."], capture_output=True)          # new files the run left uncommitted show in the diff
                d = subprocess.run(["git", "-C", str(wt), "diff", mb or "origin/main"], capture_output=True, text=True).stdout   # against where the run started
                (save_to / ("%s.diff" % wt.name)).write_text(d)
            common = subprocess.run(["git", "-C", str(wt), "rev-parse", "--git-common-dir"], capture_output=True, text=True).stdout.strip()
            clone = (wt / common).resolve().parent if common else None
            if clone:
                subprocess.run(["git", "-C", str(clone), "worktree", "remove", "--force", str(wt)], capture_output=True)
            done.append(str(wt))
            if save_to and (wt / ".shipwright").is_dir():                # the run's handoff, brief, review and evidence: its findings when no PR came
                shutil.copytree(wt / ".shipwright", save_to / ("%s.shipwright" % wt.name), dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("*.lock", "gates.log"))
        for c in CLONES:
            subprocess.run(["git", "-C", str(REPOS / c), "worktree", "prune"], capture_output=True)   # base copies and scratch worktrees in the deleted home
            r = subprocess.run(["git", "-C", str(REPOS / c), "branch", "--list", "shipwright/%s" % pat], capture_output=True, text=True)
            for b in [x for x in r.stdout.split() if x not in ("*", "+")]:
                subprocess.run(["git", "-C", str(REPOS / c), "branch", "-D", b], capture_output=True)
                done.append("%s:%s" % (c, b))
    return done


def stop(proc, sig) -> None:
    """Stop the run's whole process group. The group may already be gone or not ours to signal (hq-R3, 2026-11-20: EPERM as the run exited, and
    the harness crashed before writing the summary or cleaning up): then the process alone, and never raise."""
    for kill in (lambda: os.killpg(proc.pid, sig), lambda: proc.send_signal(sig)):
        try:
            kill()
            return
        except (ProcessLookupError, PermissionError, OSError):
            continue


def reached(home: Path, n: int) -> bool:
    """The run's checklist has item n closed (done, skipped) or blocked: the reasoning is decided there, so a reasoning-only run can stop."""
    for f in (home / "tasks").glob("*/checklist.json"):
        try:
            items = json.loads(f.read_text()).get("items") or []
        except (OSError, ValueError):
            continue
        if any(it.get("id") == n and it.get("status") in ("done", "skipped", "blocked") for it in items):
            return True
    return False


def progress(home: Path, patterns=None) -> tuple:
    """What a run has moved so far: checklist items closed, breakdown items started and done, question rounds and their state."""
    closed = done = started = 0
    for f in (home / "tasks").glob("*/checklist.json"):
        try:
            closed += sum(1 for it in json.loads(f.read_text()).get("items") or [] if it.get("status") in ("done", "skipped", "blocked"))
        except (OSError, ValueError):
            pass
    for f in (home / "surfaces").glob("*.progress.json"):
        try:
            p = json.loads(f.read_text())
            done += len(p.get("done") or []) + (1 if p.get("final_check") else 0)
            started += len(p.get("items") or {})
        except (OSError, ValueError):
            pass
    batches = []
    for f in sorted((home / "questions").glob("*.json")):
        try:
            b = json.loads(f.read_text())
            batches.append((f.stem, b.get("status"), sum(1 for q in b.get("questions") or [] if q.get("status") != "open")))
        except (OSError, ValueError):
            pass
    # the work inside one item moves too: the epic run of 2026-11-23 was stopped 45 minutes into W1 a minute after its gates passed and its
    # reviewer finished, because only items started and done counted. A gate run that passes, a review recorded and a helper that finished
    # are progress; a gate failing again and again is not. Every passing run counts: the gates of all items carry the epic's key and no item,
    # so counting each gate once (the first fix) stopped counting after the first item (the rerun of the same day, stalled in W9)
    passed, steps = 0, 0
    for f in (home / "telemetry").glob("events-*.jsonl"):
        try:
            for line in f.read_text().splitlines():
                e = json.loads(line)
                kind = e.get("event") or e.get("type")
                if kind == "gate_result" and e.get("pass"):
                    passed += 1
                elif kind in ("review_run", "subagent_end", "criteria_check"):
                    steps += 1
        except (OSError, ValueError):
            pass
    return closed, started, done, tuple(batches), passed, steps, worktree_activity(patterns)


def api_error(stream: Path) -> str:
    """The model API error a session is stuck on, or ''. The continued epic of 2026-11-25 printed an "API Error" about loading the Azure
    login for the model and then waited 45 minutes for the stall rule, though the error had cleared within minutes."""
    try:
        with open(stream, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 20000))
            tail = f.read().decode("utf-8", "replace").splitlines()[1:]
    except OSError:
        return ""
    for line in reversed(tail):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "assistant":
            for c in e.get("message", {}).get("content", []):
                if c.get("type") == "text":
                    return c["text"].strip() if c["text"].strip().startswith("API Error") else ""
            return ""
    return ""


def worktree_activity(patterns) -> tuple:
    """The run's code moving: each of its worktrees' commit and the newest change to a file it changed. Edits, test runs that rewrite files
    and commits are progress even while no gate or helper has finished (W9 of the 2026-11-23 rerun: 26 files changed in review fixes)."""
    out = []
    for pat in patterns or []:
        for wt in sorted((REPOS / "worktrees").glob("%s-*" % pat)):
            head = subprocess.run(["git", "-C", str(wt), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            st = subprocess.run(["git", "-C", str(wt), "status", "--porcelain", "-uall"], capture_output=True, text=True).stdout
            newest = 0.0
            for line in st.splitlines():
                f = wt / line[3:].split(" -> ")[-1].strip('"')
                try:
                    newest = max(newest, f.stat().st_mtime)
                except OSError:
                    pass
            out.append((wt.name, head, int(newest)))
    return tuple(out)


def items_left(home: Path) -> list:
    """Breakdown items not done when the run ended. A run that ends its turn with items left is kept like a stalled one: the epic of
    2026-11-24 ended at W10 (a done rule it could not meet) and the cleanup removed every worktree, so it could not be continued."""
    left = []
    for f in (home / "surfaces").glob("*.json"):
        if f.name.endswith(".progress.json"):
            continue
        try:
            items = [w.get("id") for w in json.loads(f.read_text()).get("work_items") or []]
            prog = home / "surfaces" / (f.stem + ".progress.json")
            done = set(json.loads(prog.read_text()).get("done") or []) if prog.is_file() else set()
        except (OSError, ValueError):
            continue
        left += [i for i in items if i and i not in done]
    return left


def waiting_batch(home: Path) -> dict:
    """The question round a run left open for the person, or {}."""
    for f in sorted((home / "questions").glob("*.json")):
        try:
            b = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if b.get("status") == "open" and b.get("questions"):
            return b
    return {}


def stall_report(run_dir: Path, home: Path, why: str) -> str:
    """Where a run stopped and why, from its own telemetry: the last steps, refusals, guard denials and holds."""
    rows = []
    for f in (home / "telemetry").glob("*.jsonl"):
        try:
            rows += [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        except (OSError, ValueError):
            pass
    rows.sort(key=lambda r: r.get("ts", ""))
    lines = ["# Stall report: %s" % run_dir.name, "", why, "",
             "progress (checklist items closed, breakdown items started, done, question rounds, gates newly passed, reviews and helpers finished): %s" % (progress(home),), "", "## Last steps"]
    lines += ["- %s %s %s" % (r.get("ts"), r.get("event"), {k: v for k, v in r.items() if k not in ("ts", "event", "session")})
              for r in [r for r in rows if r.get("event") not in ("usage_mark", "hint")][-12:]]
    for title, ev in (("Refused evidence", "evidence_rejected"), ("Guard denials", "guard_denied"), ("Stop holds", "stop_blocked")):
        got = [r for r in rows if r.get("event") == ev][-5:]
        if got:
            lines += ["", "## " + title] + ["- %s %s" % (r.get("ts"), (r.get("why") or r.get("reason") or "")[:400]) for r in got]
    final = ""
    for line in (run_dir / "stream.jsonl").read_text(errors="replace").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "result":
            final = d.get("result") or ""
    if final:
        lines += ["", "## The run's last message", final[:2000]]
    text = "\n".join(lines) + "\n"
    (run_dir / "stall.md").write_text(text)
    return text


def summarise(run_dir: Path, home: Path) -> dict:
    s = {"result": None}
    seen, use = set(), {}
    for line in (run_dir / "stream.jsonl").read_text(errors="replace").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "system" and d.get("subtype") == "init":
            s["model_used"] = d.get("model", "")
        m = d.get("message") if d.get("type") == "assistant" else None
        if isinstance(m, dict) and m.get("usage") and m.get("id") not in seen:     # one usage per message (a message streams in several lines)
            seen.add(m.get("id"))
            for k, v in m["usage"].items():
                if isinstance(v, int):
                    use[k] = use.get(k, 0) + v
        if d.get("type") == "system" and d.get("subtype") == "init" and d.get("session_id"):
            s["session_id"] = d["session_id"]
        if d.get("type") == "result":
            # duration_ms is the last turn only (run 8 showed 1.0 minute for a 290-minute run); the wall clock is set by main
            s["result"] = {"turns": d.get("num_turns"), "cost_usd": d.get("total_cost_usd"), "last_turn_minutes": round((d.get("duration_ms") or 0) / 60000, 1),
                           "final": (d.get("result") or "")[:3000]}
    s["stream_usage"] = use          # the main session's tokens, also for a run the harness stopped (no result line, so no exact cost)
    if s["result"] is None:
        try:
            started = datetime.datetime.strptime(json.loads((run_dir / "meta.json").read_text())["started"], "%Y%m%d-%H%M%S")
            s["result"] = {"turns": len(seen), "cost_usd": None, "final": "",
                           "minutes": round((datetime.datetime.fromtimestamp((run_dir / "stream.jsonl").stat().st_mtime) - started).total_seconds() / 60, 1)}
        except (OSError, ValueError, KeyError):
            pass
    tasks = list((home / "tasks").glob("*/checklist.json"))
    if tasks:
        cl = json.loads(tasks[0].read_text())
        s["checklist"] = [{"id": it["id"], "status": it["status"], "reason": it.get("reason", "")[:200]} for it in cl["items"]]
        shutil.copy2(tasks[0], run_dir / "checklist.json")
        pr = [e.get("url") for it in cl["items"] for e in it.get("evidence", []) if e.get("kind") == "pr" and e.get("ok")]
        s["pr"] = pr[-1] if pr else ""
    for d in ("triage", "investigations", "surfaces", "questions"):  # the cause write-up, the breakdown and its progress, the question round: kept
        if (home / d).is_dir():
            shutil.copytree(home / d, run_dir / d, dirs_exist_ok=True)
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
        print("\n".join(clean([pasted_key(c) for c in allc.values() if not c.get("key") and pasted_key(c)])) or "nothing to clean")
        return 0
    if "--resume" in a:
        return resume(Path(arg("--resume")), "--continue" if "--continue" in a else "" if "--defaults" in a else arg("--answers"), float(arg("--max-minutes", "0") or 0), float(arg("--stall-minutes", "45") or 45))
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
    model = arg("--model", MODEL)
    prompt = prompt_for(name, case)
    cli = which_shipwright(plugin)
    if Path(cli).resolve() != (Path(plugin) / "bin" / "shipwright").resolve():
        print("the run would call %s, not the plugin under test's CLI" % cli, file=sys.stderr)
        return 1
    if "--dry-run" in a:
        print("fresh: ok\nplugin: %s (%s)\nmodel: %s\ncli: %s\nprompt:\n%s" % (plugin, version, model, cli, prompt))
        return 0
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = BENCH / "runs" / ("%s-%s-%s" % (name, label, stamp))
    run_dir.mkdir(parents=True)
    home = fresh_home()
    start = Path(tempfile.mkdtemp(prefix="sw-bench-cwd-"))       # outside ~/Degreed: no saved memory for this folder
    env = dict(os.environ, SHIPWRIGHT_HOME=str(home), SHIPWRIGHT_REPOS_ROOT=str(REPOS), PATH=path_for(plugin),
               SHIPWRIGHT_REVIEW_MODEL=model)
    if "--local-only" in a or case.get("local_only"):
        env["SHIPWRIGHT_LOCAL_ONLY"] = "1"                       # guard and CLI refuse every push and PR: the work stays in the worktrees
    env.setdefault("SHIPWRIGHT_STACK_ONLY", "sw-")           # a run uses only Shipwright's own stacks, never the person's
    if "--unattended" in a:
        env["SHIPWRIGHT_UNATTENDED"] = "1"                       # nobody answers: the question round closes on the stated defaults
    env.pop("SHIPWRIGHT_TASK_ANYWHERE", None)                    # the tests' switch never reaches a run
    cmd = ["caffeinate", "-i", "claude", "-p", prompt, "--model", model, "--plugin-dir", plugin,
           "--settings", json.dumps({"enabledPlugins": plugins_off()}),
           "--permission-mode", "dontAsk", "--allowedTools", TOOLS, "--output-format", "stream-json", "--verbose"]
    meta = {"case": name, "plugin": plugin, "version": version, "prompt": prompt, "home": str(home), "model": model, "start_dir": str(start),
            "started": stamp, "env": {k: env[k] for k in env if k.startswith("SHIPWRIGHT_")}}
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=1))
    return drive(run_dir, cmd, start, env, home, case, name, version, model, int(arg("--stop-after", "0") or 0),
                 float(arg("--max-minutes", "0") or 0), float(arg("--stall-minutes", "45") or 45), phase="1")


def drive(run_dir, cmd, start, env, home, case, name, version, model, stop_after, max_minutes, stall_minutes, phase) -> int:
    """Run one phase of a case and record it. The home is kept while a question round waits for the person (phase 2 resumes there)."""
    began = time.time()
    stopped = ""
    last_move, seen = time.time(), progress(home, keys_of(case))
    stream = run_dir / ("stream.jsonl" if phase == "1" else "stream-%s.jsonl" % phase)
    with open(stream, "w") as out, open(run_dir / "stderr.log", "a") as err:
        proc = subprocess.Popen(cmd, cwd=str(start), env=env, stdout=out, stderr=err, start_new_session=True)
        while proc.poll() is None:
            time.sleep(10)
            now = progress(home, keys_of(case))
            if now != seen:
                seen, last_move = now, time.time()
            why = ""
            if max_minutes and time.time() - began > max_minutes * 60:
                why = "time limit of %s minutes: stopped by the harness" % max_minutes
            elif stall_minutes and time.time() - last_move > stall_minutes * 60:
                why = "stalled: no progress for %s minutes (no item closed, no breakdown item started or done, no question round moved, no gate newly passed, no review or helper finished)" % stall_minutes
            elif api_error(stream) and time.time() - stream.stat().st_mtime > 300:
                why = "api-error: %s (the session stopped on a model API error; the harness continues it)" % api_error(stream)[:160]
            elif stop_after and reached(home, stop_after):
                why = "item %d closed or blocked: stopped by the harness (the run was told nothing)" % stop_after
            if why:
                stopped = why
                stop(proc, signal.SIGTERM)
                try:
                    proc.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    stop(proc, signal.SIGKILL)
                break
        rc = proc.wait()
    if phase != "1":                                             # the phases' streams read as one run
        with open(run_dir / "stream.jsonl", "a") as all_, open(stream) as part:
            all_.write(part.read())
    s = summarise(run_dir, home)
    prev = json.loads((run_dir / "summary.json").read_text()) if (run_dir / "summary.json").is_file() else {}
    wall = round((time.time() - began) / 60, 1) + float((prev.get("result") or {}).get("minutes") or 0)
    if s.get("result") is not None:
        s["result"]["minutes"] = wall
    s.update(case=name, version=version, model=model, exit=rc, stopped=stopped, expect=case["expect"], right_fix=case.get("right_fix", ""), phase=phase)
    batch = waiting_batch(home)
    if batch and not stopped:
        s["waiting_for_answers"] = batch.get("key")
        qs = "\n".join("%d [%s] %s\n   default: %s" % (q["n"], q.get("class") or "-", q["question"], q.get("default") or "-") for q in batch["questions"])
        (run_dir / "questions.md").write_text("# %s: questions for the person\n\n%s\n" % (batch.get("key"), qs))
        (run_dir / "summary.json").write_text(json.dumps(s, indent=1))
        print("the run asked its questions and is waiting for the person:\n%s\n\nAnswer in a JSON file {\"1\": \"your words\", ...}, then:\n"
              "python3 bench/run.py --resume %s --answers FILE" % (qs, run_dir))
        return 0
    progress_made = any(progress(home)[:3])
    if stopped.startswith("stalled") or (not progress_made and not s.get("pr")):
        print(stall_report(run_dir, home, stopped or "the run ended with no progress"))
    left = items_left(home)
    if s.get("session_id") and progress_made and (stopped.startswith(("stalled", "api-error")) or left):
        # keep the home and the worktrees when it stalled or ended with items left: a stall can be the harness's own misjudgement, a stop can be a
        # rule to fix, and a cleaned run loses hours of work (the rerun
        # of 2026-11-23 lost W9's uncommitted review fixes after 8.7 hours). The person decides: --continue it, or --clean it
        s["resumable"] = True
        s["items_left"] = left
        (run_dir / "summary.json").write_text(json.dumps(s, indent=1))
        print("kept for the person (%s): the home and worktrees are untouched. Continue the same session:\n"
              "python3 bench/run.py --resume %s --continue\nor remove it: python3 bench/run.py --clean" % (stopped or "items left: " + ", ".join(left), run_dir))
        return 0
    s["cleaned"] = clean(keys_of(case), save_to=run_dir)        # the run's diff is kept in run_dir; PRs it opened are left for the person
    (run_dir / "summary.json").write_text(json.dumps(s, indent=1))
    shutil.rmtree(home, ignore_errors=True)
    shutil.rmtree(start, ignore_errors=True)
    for c in CLONES:                                             # base copies and scratch worktrees lived in the home just removed
        subprocess.run(["git", "-C", str(REPOS / c), "worktree", "prune"], capture_output=True)
    print(json.dumps({k: s.get(k) for k in ("case", "version", "model", "model_used", "exit", "pr", "events", "stopped")}, indent=1))
    print("kept in %s" % run_dir)
    return 0


def resume(run_dir: Path, answers_file: str, max_minutes: float, stall_minutes: float, attempt: int = 0) -> int:
    """Phase 2: the person's answers go to the same session, in their words, and the run goes on to the end."""
    meta = json.loads((run_dir / "meta.json").read_text())
    s = json.loads((run_dir / "summary.json").read_text())
    cont = answers_file == "--continue"
    if not s.get("session_id") or not (s.get("waiting_for_answers") or (cont and s.get("resumable"))):
        print("%s is not waiting for answers or kept after a stall" % run_dir, file=sys.stderr)
        return 1
    answers = json.loads(Path(answers_file).read_text()) if answers_file and not cont else {}
    words = "\n".join("%s: %s" % (n, text) for n, text in sorted(answers.items(), key=lambda kv: int(kv[0])))
    prompt = ("The person's answers to your questions, in their words:\n%s\n\nRecord each with `shipwright ask answer %s N --text ...`, close the "
              "round, and carry on to the end." % (words, s.get("waiting_for_answers"))) if answers else (
              "Nobody answered your questions: this run is now unattended. `shipwright ask close %s` takes each stated default; list them in the "
              "final report, and carry on to the end." % s.get("waiting_for_answers"))
    if cont:
        prompt = ("Your run stopped before every item was done: the harness misjudged a stall, or a rule you could not meet has been fixed in the "
                  "plugin since. Your worktrees and records are as you left them. Carry on exactly where you stopped (`shipwright surface show` and "
                  "`git status` in the current item's worktree tell you where), and on to the end.")
    case = cases()[meta["case"]]
    plugin, model, home, start = meta["plugin"], meta["model"], Path(meta["home"]), Path(meta["start_dir"])
    env = dict(os.environ, **meta.get("env", {}), PATH=path_for(plugin))
    env.pop("SHIPWRIGHT_TASK_ANYWHERE", None)
    if not answers and not cont:
        env["SHIPWRIGHT_UNATTENDED"] = "1"                       # --defaults: the round closes on the stated defaults
    (run_dir / "answers.json").write_text(json.dumps(answers, indent=1))
    cmd = ["caffeinate", "-i", "claude", "-p", prompt, "--resume", s["session_id"], "--model", model, "--plugin-dir", plugin,
           "--settings", json.dumps({"enabledPlugins": plugins_off()}),
           "--permission-mode", "dontAsk", "--allowedTools", TOOLS, "--output-format", "stream-json", "--verbose"]
    phase = str(next(n for n in range(2, 99) if not (run_dir / ("stream-%d.jsonl" % n)).exists()))   # a continue after phase 2 is phase 3
    rc = drive(run_dir, cmd, start, env, home, case, meta["case"], meta["version"], model, 0, max_minutes, stall_minutes, phase=phase)
    after = json.loads((run_dir / "summary.json").read_text())
    if str(after.get("stopped", "")).startswith("api-error") and after.get("resumable") and attempt < 3:
        print("model API error: continuing the same session in 2 minutes (attempt %d of 3)" % (attempt + 1))
        time.sleep(120)
        return resume(run_dir, "--continue", max_minutes, stall_minutes, attempt + 1)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
