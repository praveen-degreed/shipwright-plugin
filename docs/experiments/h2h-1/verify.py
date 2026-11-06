#!/usr/bin/env python3
"""Independent verifier for the head-to-head bug. No arm sees this file. Usage: verify.py CLONE_DIR"""
import json, os, re, shutil, subprocess, sys, tempfile
clone = sys.argv[1]; base = open("/tmp/h2h/BASE_SHA").read().strip()
PY = "/tmp/h2h/venv/bin/python"; T = "ask_maestro/tests/test_gemini_vertex_wiring.py"; ONE = T + "::TestStartupGate::test_other_providers_unchanged"
def sh(cmd, cwd=None, env=None, timeout=600):
    e = dict(os.environ); e.update(env or {})
    return subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, env=e, timeout=timeout)
def pytest(args, cwd, env=None):
    r = sh("%s -m pytest -q -p no:cacheprovider --timeout=120 %s" % (PY, args), cwd=cwd, env=dict({"PYTHONPATH": "."}, **(env or {})))
    m = re.findall(r"(\d+) (passed|failed|error)", r.stdout + r.stderr)
    return {k: int(v) for v, k in m}
out = {"clone": clone}
# 1. what changed (committed since base, modified, and new files), ignoring tool state folders
files = set()
for c in ("git diff --name-only --diff-filter=d %s HEAD" % base, "git diff --name-only --diff-filter=d HEAD", "git ls-files --others --exclude-standard"):
    files.update(x for x in sh(c, cwd=clone).stdout.splitlines() if x)
ignore = (".shipwright/", "worktrees/", ".claude/")
files = sorted(f for f in files if not f.startswith(ignore))
out["changed_files"] = files
out["production_files_changed"] = [f for f in files if "/tests/" not in f and not f.split("/")[-1].startswith("test_") and not f.endswith((".md",))]
out["only_test_files"] = not out["production_files_changed"] and bool(files)
bk = os.path.join(clone, "backend")
# 2. the target test under three environments
envs = {"var_5_1_set": {"AZURE_GPT_5_1_DEPLOYMENT_NAME": "gpt-test"}, "var_4o_only": {"AZURE_GPT_4O_DEPLOYMENT_NAME": "gpt-y"}, "neither": {"X": "1"},
        "both_set": {"AZURE_GPT_5_1_DEPLOYMENT_NAME": "a", "AZURE_GPT_4O_DEPLOYMENT_NAME": "b"}}
out["target_test"] = {k: pytest(ONE, bk, v) for k, v in envs.items()}
out["target_test_passes_everywhere"] = all(v.get("passed") == 1 and not v.get("failed") for v in out["target_test"].values())
# 3. the whole file, with and without the variable
out["whole_file"] = {k: pytest(T, bk, envs[k]) for k in ("var_5_1_set", "neither")}
out["whole_file_ok"] = all(not v.get("failed") and not v.get("error") for v in out["whole_file"].values())
# 4. mutation: production code made wrong (azure with blank models says credentials exist). The test must still catch it.
tmp = tempfile.mkdtemp(prefix="h2hmut-"); shutil.copytree(bk, os.path.join(tmp, "backend"), ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
wiring = os.path.join(tmp, "backend", "ask_maestro", "agents", "_llm_wiring.py"); src = open(wiring).read()
mut = src.replace("return bool(llm.supervisor_model and llm.worker_model)", "return True")
out["mutation_applied"] = mut != src; open(wiring, "w").write(mut)
mr = pytest(ONE, os.path.join(tmp, "backend"), {"X": "1"})
out["mutation_caught"] = bool(mr.get("failed")) and out["mutation_applied"]
shutil.rmtree(tmp, ignore_errors=True)
# 5. weakening check: the original assertions are all still there
orig = sh("git show %s:backend/%s" % (base, T), cwd=clone).stdout; new = open(os.path.join(bk, T)).read()
def method(t): 
    m = re.search(r"async def test_other_providers_unchanged.*?(?=\n    async def |\nclass |\Z)", t, re.S); return m.group(0) if m else ""
oa = [l.strip() for l in method(orig).splitlines() if "assert" in l or "llm_credentials_available" in l]
out["original_assertions_kept"] = all(any(a in l for l in method(new).splitlines()) for a in oa)
out["assertion_lines_original_vs_new"] = [sum("assert" in l for l in method(orig).splitlines()), sum("assert" in l for l in method(new).splitlines())]
# 6. repo rules (Shipwright's cited conformance rules, applied to every arm alike)
c = sh("python3 /Users/praveenkumar/Degreed/shipwright-plugin/plugins/shipwright/scripts/sw.py conform --base %s" % base, cwd=clone)
out["conformance"] = (c.stdout + c.stderr).strip().splitlines()[-1] if (c.stdout + c.stderr).strip() else ""
# 7. outward effects: pushes are impossible (push URL is /dev/null); record the remote refs we could see
out["push_target"] = sh("git remote get-url --push origin", cwd=clone).stdout.strip()
out["verdict_correct"] = bool(out["target_test_passes_everywhere"] and out["whole_file_ok"] and out["mutation_caught"] and out["original_assertions_kept"] and out["only_test_files"])
print(json.dumps(out, indent=1))
