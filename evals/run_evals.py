#!/usr/bin/env python3
"""Run the Shipwright behaviour evals headless and grade them.

    python3 -m evals.run_evals [NAME-GLOB] [--model MODEL] [--timeout MIN] [--keep]

Each case in evals/cases/ sets up fixtures in a temporary folder (git repos with a bare origin under repos/, a fresh
SHIPWRIGHT_HOME under home/), runs `claude -p` with this checkout's plugin (an installed shipwright is switched off for the
run and its bin is taken off PATH), then grades the files the CLI wrote. The grade never reads what the agent said.

Cost: one Claude run per case, a few minutes and about a dollar each. Run it after changing a skill, the checklist, a
CLI check or an agent, not on every commit. Wrap long runs in `caffeinate -i` on a Mac so it does not sleep.
Output: a pass/fail table; details in evals/results/<timestamp>.json, and for a failed case its home folder and the
run's stream in evals/results/<timestamp>-<case>/ (gitignored).
"""

from __future__ import annotations

import fnmatch
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals import lib  # noqa: E402

TOOLS = "Bash Read Edit Write Glob Grep Agent Skill ToolSearch TodoWrite"


def cases(pattern: str = "*") -> list:
    names = sorted(p.stem for p in (ROOT / "evals" / "cases").glob("*.py") if not p.stem.startswith("_"))
    return [importlib.import_module("evals.cases." + n) for n in names if fnmatch.fnmatch(n, pattern)]


def clean_path(path: str) -> str:
    """PATH without an installed shipwright's bin, so `shipwright` resolves to this checkout's."""
    return os.pathsep.join(p for p in path.split(os.pathsep) if "/shipwright/" not in p.replace("\\", "/") or str(lib.PLUGIN) in p)


def run_case(mod, model: str = "", timeout_min: int = 25, keep: bool = False, results: Path = None, stamp: str = "") -> dict:
    name = mod.__name__.rsplit(".", 1)[1]
    tmp = Path(tempfile.mkdtemp(prefix="sw-eval-%s-" % name)).resolve()
    (tmp / "home").mkdir()
    ctx = mod.setup(tmp)
    if ctx.get("skip"):
        shutil.rmtree(tmp, ignore_errors=True)
        return {"case": name, "skip": ctx["skip"]}
    env = {**os.environ, "SHIPWRIGHT_HOME": str(tmp / "home"), "SHIPWRIGHT_REPOS_ROOT": str(tmp / "repos"),
           "PATH": clean_path(os.environ.get("PATH", "")) + os.pathsep + str(lib.PLUGIN / "bin"), **ctx.get("env", {})}
    prompt = mod.PROMPT.format(**{k: v for k, v in ctx.items() if isinstance(v, str)})
    cmd = ["claude", "-p", prompt, "--plugin-dir", str(lib.PLUGIN), "--settings", json.dumps({"enabledPlugins": {"shipwright@degreed-harness": False}}),
           "--permission-mode", "dontAsk", "--allowedTools", TOOLS, "--output-format", "stream-json", "--verbose"] + (["--model", model] if model else [])
    t0 = time.time()
    with open(tmp / "stream.jsonl", "w") as out:
        try:
            proc = subprocess.run(cmd, cwd=str(tmp), env=env, stdout=out, stderr=subprocess.STDOUT, timeout=timeout_min * 60)
            code = proc.returncode
        except subprocess.TimeoutExpired:
            code = 124
    secs = int(time.time() - t0)
    os.environ["SHIPWRIGHT_REPOS_ROOT"] = env["SHIPWRIGHT_REPOS_ROOT"]   # graders that call the brief check read the clones the run used
    try:
        grade = mod.check(tmp, ctx)
    except Exception as e:  # noqa: BLE001  a grader crash is a failed case, with the reason
        grade = {"pass": False, "checks": [{"name": "grader crashed", "ok": False, "got": repr(e)[:300]}]}
    res = {"case": name, "seconds": secs, "exit": code, "cost_usd": _cost(tmp / "stream.jsonl"), **grade}
    if not grade.get("pass") and results:
        kept = results / ("%s-%s" % (stamp, name))
        shutil.copytree(tmp / "home", kept / "home", dirs_exist_ok=True)
        shutil.copy(tmp / "stream.jsonl", kept / "stream.jsonl")
        res["kept"] = str(kept)
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        res["tmp"] = str(tmp)
    return res


def _cost(stream: Path):
    try:
        for line in reversed(stream.read_text().splitlines()):
            m = json.loads(line)
            if m.get("type") == "result":
                return round(m.get("total_cost_usd") or 0, 2)
    except (OSError, ValueError):
        pass
    return None


def main(argv: list) -> int:
    sys.stdout.reconfigure(line_buffering=True)   # each case's line shows as it finishes, also when the output goes to a file
    pattern, model, timeout, i = "*", "", 25, 0
    while i < len(argv):
        a = argv[i]
        if a in ("--model", "--timeout") and i + 1 < len(argv):
            model, timeout = (argv[i + 1], timeout) if a == "--model" else (model, int(argv[i + 1]))
            i += 2
            continue
        if not a.startswith("--"):
            pattern = a
        i += 1
    results = ROOT / "evals" / "results"
    results.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    rows, passed, ran = [], 0, 0
    for mod in cases(pattern):
        r = run_case(mod, model, timeout, "--keep" in argv, results, stamp)
        rows.append(r)
        name = r["case"]
        if r.get("skip"):
            print("%-34s SKIP  %s" % (name, r["skip"]))
            continue
        ran += 1
        passed += bool(r.get("pass"))
        print("%-34s %s  %4ss  $%s" % (name, "PASS" if r.get("pass") else "FAIL", r["seconds"], r.get("cost_usd")))
        for c in r.get("checks", []):
            if not c["ok"]:
                print("    x %s%s" % (c["name"], ("  (got: %s)" % json.dumps(c["got"])[:200]) if "got" in c else ""))
        if r.get("kept"):
            print("    kept for inspection: %s" % r["kept"])
    (results / ("%s.json" % stamp)).write_text(json.dumps(rows, indent=1))
    print("\n%d of %d passed%s" % (passed, ran, ("; %d skipped" % (len(rows) - ran)) if len(rows) > ran else ""))
    return 0 if passed == ran else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
