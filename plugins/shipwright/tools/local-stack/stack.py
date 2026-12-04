#!/usr/bin/env python3
"""local-stack — run several isolated, FULL Degreed stacks side by side on one Mac.

A *stack* is a named folder worktrees/<name>/ plus the processes started from it:

    layer    repo                     default            process
    dotnet   Degreed                  origin/main        Degreed.Web.vNext   (port 44300+10N)
    fe       fe-workspace             shared bundle      none (static files served by vNext)
    py       degreed-coach-builder    origin/main        FastAPI (port 8000+10N) [+ LiveKit worker]

Every layer comes from `main` unless you say otherwise, so "I only changed the Python
layer" still gives you a complete stack. Layers can be switched later on a live stack.

    stack.py doctor
    stack.py up <name> [--dotnet REF] [--fe REF|shared] [--py REF] [--no-py] [--db dev|staging]
    stack.py set <name> [--dotnet REF] [--fe REF|shared] [--py REF] [--db ...]   # switch layers
    stack.py ls | status [name] | logs <name> [layer] | start|restart|down <name> | rm <name>

Standard library only. The stack root (clones and worktrees) is SHIPWRIGHT_STACK_ROOT and the state
lives OUTSIDE the repos in SHIPWRIGHT_STACK_HOME (default ~/.shipwright/local-stack). Secrets are read from files and put only into child-process
environments — never printed, logged or stored in state.
"""
from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HOME_DIR = Path(os.environ.get("SHIPWRIGHT_STACK_HOME") or Path.home() / ".shipwright" / "local-stack")
ROOT = Path(os.environ.get("SHIPWRIGHT_STACK_ROOT") or HOME_DIR / "root")  # the clones of the three repos and their worktrees live here
STATE_DIR, LOG_DIR, WT_DIR = HOME_DIR / "stacks", HOME_DIR / "logs", ROOT / "worktrees"
DEGREED, FE, COACH = ROOT / "Degreed", ROOT / "fe-workspace", ROOT / "degreed-coach-builder"
VNEXT_REL = Path("trunk/Degreed.Web.vNext")
LAYER_REPO = {"dotnet": DEGREED, "fe": FE, "py": COACH}

BASE_PORT, PY_BASE, SLOT_STEP, MAX_SLOT = 44300, 8000, 10, 9  # slot N -> dotnet 44300+10N, python 8000+10N
REALTIME_VENV = HOME_DIR / "venvs/realtime"  # Python 3.11 venv for the LiveKit worker; kept OUTSIDE every repo (venv-realtime/ is not gitignored there)
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$")
SITE_FOR_DB = {"dev": "Local", "staging": "LocalStaging"}  # verified: Local->degreeddbdev, LocalStaging->degreeddbStaging
SHARED_DIRS = ("scripts", "content", "tinymce")  # git-ignored FE build output inside Degreed.Web.vNext
FEED_PROBE = "https://nuget.pkg.github.com/DEGREED/download/degreed.foundation/index.json"
DEFAULT_PY_ENV = ROOT / "py.env.local"  # OPTIONAL extra Python environment file
SECRETS_DIR = HOME_DIR / "secrets"
SHIM_DIR = Path(__file__).resolve().parent / "shim"  # sitecustomize.py: local-only httpx cookie-domain fix (see its docstring)
# ONE shared Redis Stack (RediSearch) container for every local stack, bound to 127.0.0.1 only.
REDIS_CONTAINER, REDIS_IMAGE, REDIS_VOLUME = "lstack-redis", "redis/redis-stack-server:latest", "lstack-redis-data"
REDIS_PLAIN_PORT, REDIS_TLS_PORT = 16379, 16380  # cache (REDIS_HOST/PORT) and vector/RAG store (AZURE_MANAGED_REDIS_*, TLS-only in the app)
APP_CONFIG_EP = "https://dgscuappconfig01.azconfig.io"
LABEL_FOR_DB = {"dev": "Local", "staging": "Staging"}  # App Config label (Python's own SITE_ENV->label table agrees)
# Python env var <- App Config key (`Web:<key>`; Key Vault references are resolved with YOUR az login).
# Names verified to exist for labels Local+Staging. NOT mapped: Web:CookieEncryptionKey — it is not a Fernet key
# (found by format check). COOKIE_ENCRYPTION_KEY only encrypts cookies inside Python's own Redis, so each stack
# uses one shared generated key (shared_fernet_key) because the Redis it protects is shared.
APPCONFIG_MAP = {"OPENAI_API_KEY": "OPENAI-API-KEY"}
# Only these names are taken from <repo>/.env — it also holds personal tooling keys (OPENAI/GEMINI/GENAI/VERTEX,
# NODE_AUTH_TOKEN, push tokens) that must NOT reach the service. Anything else: `stack.py env set` or personal.env.
PERSONAL_ALLOW = re.compile(r"^(LIVEKIT_|AZURE_GPT_|AZURE_ADA_|AZURE_TEXT_ANALYTICS_|AZURE_SPEECH_|COOKIE_ENCRYPTION_KEY$|REALTIME_MODEL$)")
# Non-secret settings taken from the SAME committed file the deployment uses (devops/infra/environments/<env>.values.yaml).
# Strict allowlist: no hosts (Redis/AMR/Private Link), no Datadog, nothing credential-like.
DEPLOY_ALLOW = re.compile(r"^(AZURE_(ADA_LARGE|GPT_5_1|GPT_4O)_(BASE_URL|API_VERSION|DEPLOYMENT_NAME)|AZURE_TEXT_ANALYTICS_ENDPOINT|OPENAI_BASE_URL|"
                          r"REALTIME_MODEL(_NAME|_PROVIDER)?|GEMINI_(MODEL_NAME|ADVANCED_MODEL|REALTIME_MODEL|EMBEDDING_MODEL_NAME|BASE_URL)|LIVEKIT_VERBOSE)$")
ENV_FILE_FOR_DB = {"dev": "dev", "staging": "staging"}
SECRETISH = re.compile(r"KEY|SECRET|PASSWORD|TOKEN|CREDENTIAL|_JSON|PAT$", re.I)
OK, WARN, FAIL = "ok", "warn", "FAIL"


# --------------------------------------------------------------------------- utils
def say(msg: str = "") -> None:
    print(msg, flush=True)


def die(msg: str, code: int = 1) -> "NoReturn":  # noqa: F821
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def read_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines (also `export KEY=...`, quotes, # comments). Never prints values."""
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        line = line.removeprefix("export ").strip()
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            v = v[1:-1]
        elif " #" in v:
            v = v.split(" #", 1)[0].strip()
        out[k.strip()] = v
    return out


def node_auth_token() -> tuple[str | None, str]:
    """<repo>/.env wins over the shell var (the shell one is often a stale token)."""
    v = read_env_file(ROOT / ".env").get("NODE_AUTH_TOKEN")
    if v:
        return v, ".env"
    v = os.environ.get("NODE_AUTH_TOKEN")
    return (v, "shell env") if v else (None, "")


def dotnet_dir() -> Path | None:
    for c in (Path.home() / ".dotnet", Path("/opt/homebrew/opt/dotnet/libexec"), Path("/usr/local/share/dotnet")):
        if (c / "dotnet").exists():
            return c
    p = shutil.which("dotnet")
    return Path(p).resolve().parent if p else None


def tool_env(extra: dict[str, str] | None = None, with_token: bool = False) -> dict[str, str]:
    env = dict(os.environ)
    dd = dotnet_dir()
    paths = []
    if dd:
        env["DOTNET_ROOT"] = str(dd)
        paths += [str(dd), str(dd / "tools")]
    paths += ["/opt/homebrew/bin", "/usr/local/bin"]
    env["PATH"] = os.pathsep.join(paths + [env.get("PATH", "")])
    env["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1"
    if with_token:
        tok, _ = node_auth_token()
        if tok:
            env["NODE_AUTH_TOKEN"] = tok
    env.update(extra or {})
    return env


def http(url: str, headers: dict[str, str] | None = None, insecure: bool = False, timeout: int = 20):
    ctx = ssl._create_unverified_context() if insecure else None
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return r.status, r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.headers
    except Exception:
        return 0, {}


def port_in_use(port: int) -> bool:
    for fam, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        s = socket.socket(fam, socket.SOCK_STREAM)
        s.settimeout(0.4)
        try:
            if s.connect_ex((host, port)) == 0:
                return True
        except OSError:
            pass
        finally:
            s.close()
    return False


_PROCS: dict[int, subprocess.Popen] = {}  # children spawned by THIS invocation (so we can reap them)


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    child = _PROCS.get(pid)
    if child is not None:  # an exited child stays a zombie (kill -0 succeeds) until reaped; poll() reaps it
        return child.poll() is None
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def realtime_python() -> Path | None:
    for c in (REALTIME_VENV / "bin/python", COACH / "venv-realtime/bin/python"):
        if c.exists():
            return c
    return None


def git(repo: Path, *args: str, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout)


def run_logged(cmd: list[str], cwd: Path, env: dict[str, str], log: Path, label: str) -> None:
    say(f"  → {label}")
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "ab") as fh:
        fh.write(f"\n$ {' '.join(cmd)}  (cwd={cwd})\n".encode())
        rc = subprocess.call(cmd, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT)
    if rc != 0:
        tail = "\n".join(log.read_text(errors="replace").splitlines()[-25:])
        die(f"{label} failed (exit {rc}). Last log lines from {log}:\n{tail}")


def spawn(cmd: list[str], cwd: Path, env: dict[str, str], log: Path) -> int:
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")
    fh = open(log, "ab")
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT, start_new_session=True)
    _PROCS[proc.pid] = proc
    return proc.pid


def stop_pid(pid: int | None, port: int | None = None) -> bool:
    if not pid_alive(pid):
        return False
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)  # parent + children share the group
    except OSError:
        os.kill(pid, signal.SIGTERM)
    for _ in range(40):
        if not pid_alive(pid) and (port is None or not port_in_use(port)):
            return True
        time.sleep(0.5)
    try:
        os.killpg(os.getpgid(pid), signal.SIGKILL)
    except OSError:
        pass
    return True


# --------------------------------------------------------------------------- state
def state_path(name: str) -> Path:
    return STATE_DIR / f"{name}.json"


def load_state(name: str) -> dict | None:
    p = state_path(name)
    return json.loads(p.read_text()) if p.exists() else None


def need_state(name: str) -> dict:
    return load_state(name) or die(f"unknown stack '{name}' (see `stack.py ls`)")


def save_state(st: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state_path(st["name"]).write_text(json.dumps(st, indent=2))


def all_states() -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(STATE_DIR.glob("*.json"))] if STATE_DIR.exists() else []


def lpath(st: dict, layer: str) -> Path | None:
    p = st["layers"].get(layer, {}).get("path")
    return Path(p) if p else None


def vnext(st: dict) -> Path:
    return lpath(st, "dotnet") / VNEXT_REL


def backend(st: dict) -> Path:
    return lpath(st, "py") / "backend"


def py_enabled(st: dict) -> bool:
    return bool(st["layers"].get("py", {}).get("path"))


def dotnet_up(st: dict) -> bool:
    return pid_alive(st["pids"].get("dotnet")) and port_in_use(st["ports"]["dotnet"])


def py_up(st: dict) -> bool:
    return py_enabled(st) and pid_alive(st["pids"].get("py")) and port_in_use(st["ports"]["py"])


def py_base_url(st: dict) -> str | None:
    if py_enabled(st):
        return f"http://localhost:{st['ports']['py']}"
    return st.get("ext", {}).get("py_url")


# --------------------------------------------------------------------------- doctor
def check_dotnet():
    dd = dotnet_dir()
    if not dd:
        return FAIL, "dotnet not found", "curl -sSL https://dot.net/v1/dotnet-install.sh | bash -s -- --version 8.0.408 --install-dir ~/.dotnet"
    out = subprocess.run([str(dd / "dotnet"), "--list-sdks"], capture_output=True, text=True, env=tool_env()).stdout
    eights = [l.split()[0] for l in out.splitlines() if l.startswith("8.")]
    if not eights:
        return FAIL, "no 8.0.x SDK", "dotnet-install.sh --version 8.0.408 --install-dir ~/.dotnet"
    return OK, f"SDK {eights[-1]} (global.json pins 8.0.100, rollForward latestFeature)", ""


def check_pwsh():
    env = tool_env()
    pw = shutil.which("pwsh", path=env["PATH"])
    if not pw:
        return FAIL, "pwsh not found", "dotnet tool install --global PowerShell   (no sudo needed)"
    r = subprocess.run([pw, "-NoProfile", "-c", "(Get-Module -ListAvailable psake | Select-Object -First 1).Version.ToString()"],
                       capture_output=True, text=True, env=env)
    if not r.stdout.strip():
        return FAIL, "psake module missing", "pwsh -c 'Install-Module psake -Scope CurrentUser -Force'"
    return OK, f"pwsh + psake {r.stdout.strip()}", ""


def fe_node_version() -> str | None:
    try:
        return json.loads((FE / "package.json").read_text()).get("engines", {}).get("node", "").lstrip("=^~ ") or None
    except Exception:
        return None


def check_node():
    want = fe_node_version()
    if not shutil.which("fnm", path=tool_env()["PATH"]):
        return FAIL, "fnm not found", "brew install fnm"
    r = subprocess.run(["fnm", "list"], capture_output=True, text=True, env=tool_env())
    if want and want not in r.stdout:
        return WARN, f"Node {want} (fe-workspace engines) not installed in fnm", f"fnm install {want}  (an FE build does this for you)"
    return OK, f"fnm + Node {want}", ""


def check_cert():
    dd = dotnet_dir()
    if not dd:
        return WARN, "dotnet missing, cannot check", ""
    r = subprocess.run([str(dd / "dotnet"), "dev-certs", "https", "--check", "--trust"], capture_output=True, text=True, env=tool_env())
    if r.returncode == 0:
        return OK, "dev HTTPS cert trusted", ""
    return WARN, "dev HTTPS cert not trusted (browser will warn)", "run yourself (asks for your password):  dotnet dev-certs https --trust"


def check_token():
    tok, src = node_auth_token()
    if not tok:
        return FAIL, "NODE_AUTH_TOKEN not found in <repo>/.env or shell", "put a classic PAT (read:packages + Degreed SSO authorized) in <repo>/.env as NODE_AUTH_TOKEN=..."
    h = {"Authorization": f"token {tok}", "User-Agent": "local-stack"}
    if http("https://api.github.com/user", h)[0] == 401:
        return FAIL, f"token from {src} is invalid/expired (GitHub 401)", "create a new classic token at https://github.com/settings/tokens"
    code, hdr = http("https://api.github.com/repos/degreed/Degreed", h)
    if code == 403 and hdr.get("x-github-sso"):
        return FAIL, f"token from {src} is not SSO-authorized for the Degreed org", "token settings → Configure SSO → Authorize Degreed"
    basic = base64.b64encode(f"x:{tok}".encode()).decode()
    code, _ = http(FEED_PROBE, {"Authorization": f"Basic {basic}", "User-Agent": "local-stack"})
    if code != 200:
        return FAIL, f"token from {src} cannot read the NuGet feed (HTTP {code})", "token needs read:packages (or write:packages) and SSO authorization"
    return OK, f"token from {src} valid, SSO ok, NuGet feed 200", ""


def check_az():
    if not shutil.which("az"):
        return WARN, "az CLI not found", "brew install azure-cli"
    r = subprocess.run(["az", "account", "show", "--query", "user.name", "-o", "tsv"], capture_output=True, text=True)
    return (OK, f"az logged in as {r.stdout.strip()}", "") if r.returncode == 0 else (WARN, "not logged in to Azure (App Config / Key Vault)", "az login")


def check_primary():
    miss = [p.name for p in (DEGREED, FE, COACH) if not (p / ".git").exists()]
    if miss:
        return FAIL, f"missing clones: {', '.join(miss)}", "clone them next to each other under the stack root"
    if not (DEGREED / VNEXT_REL / "scripts/deploy/dgapp/main.js").exists():
        return WARN, "primary FE bundle not built (stacks with --fe shared link to it)", "cd Degreed/trunk && pwsh -File dg.ps1 BuildAll   (or use --fe <ref> to build per stack)"
    return OK, "Degreed + fe-workspace + degreed-coach-builder present, primary FE bundle built", ""


def py_problems(env_file: Path | None = None) -> tuple[list[str], list[str]]:
    """(blocking problems for the python API, warnings for the voice worker). The env is composed from layers;
    an env file is only an optional legacy layer."""
    bad, warn = [], []
    vpy = COACH / "venv/bin/python"
    # Run it, don't just stat it: a relocated venv keeps console scripts (venv/bin/uvicorn) with a stale
    # shebang that fails to exec, while `python -m uvicorn` still works — so that is what we invoke.
    ok = vpy.exists() and subprocess.run([str(vpy), "-c", "import uvicorn, fastapi"], capture_output=True, timeout=60).returncode == 0
    if not ok:
        bad.append(f"shared venv at {COACH / 'venv'} is missing or cannot import uvicorn/fastapi → cd degreed-coach-builder && python3.12 -m venv venv && venv/bin/pip install -r backend/requirements.txt")
    if not docker_ok():
        bad.append(f"Docker is not running (the shared Redis Stack runs in Docker) → {docker_fix()}")
    if not shutil.which("az") or not _az("account", "show", "--query", "user.name", "-o", "tsv"):
        bad.append("not logged in to Azure (Python reads App Config; secrets are pulled with your login) → az login")
    if env_file is not None and not env_file.exists():
        bad.append(f"env file missing: {env_file} → pass an existing --py-env FILE, or omit it (the env is composed from layers)")
    have = {**{k: 1 for k in read_env_file(ROOT / ".env") if PERSONAL_ALLOW.match(k)}, **read_env_file(SECRETS_DIR / "personal.env")}
    if not all(have.get(k) for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET")):
        warn.append("LIVEKIT_URL/API_KEY/API_SECRET not found in <repo>/.env or personal.env → voice will not work")
    if not realtime_python():
        warn.append("no realtime venv → LiveKit voice worker skipped → stack.py venv realtime   (builds Python 3.11 + requirements-realtime.txt with uv)")
    return bad, warn


def check_python():
    bad, warn = py_problems(None)
    if bad:
        return WARN, "python layer not ready: " + bad[0].split(" → ")[0], bad[0].split(" → ")[-1] + (f"   (+{len(bad) - 1} more)" if len(bad) > 1 else "") + "   — or use --no-py"
    return (WARN, "python ready; " + warn[0], "") if warn else (OK, "python layer ready (venv, Docker, az login, LiveKit keys)", "")


def check_ports():
    busy = [BASE_PORT + SLOT_STEP * s for s in range(MAX_SLOT + 1) if port_in_use(BASE_PORT + SLOT_STEP * s)]
    return OK, f"dotnet slot ports in use: {busy or 'none'}", ""


CORE_CHECKS = [("dotnet", check_dotnet), ("pwsh/psake", check_pwsh), ("node", check_node), ("dev cert", check_cert),
               ("github token", check_token), ("azure", check_az), ("repos", check_primary)]
def check_redis():
    if not docker_ok():
        return WARN, "Docker not running (the shared Redis Stack needs it)", docker_fix()
    s = redis_state()
    if not s["exists"]:
        return WARN, f"shared Redis container '{REDIS_CONTAINER}' not created yet (created on first `up` with Python)", "stack.py redis up"
    if not (s["running"] and s["ping"] and s["tls_ping"]):
        return WARN, "shared Redis container exists but is not answering on both ports", "stack.py redis up"
    return (OK, f"shared Redis Stack up (cache :{REDIS_PLAIN_PORT}, TLS :{REDIS_TLS_PORT}, RediSearch {'loaded' if s['search'] else 'MISSING'})", "") if s["search"] else (WARN, "shared Redis up but RediSearch missing", "stack.py redis rm && stack.py redis up")


CHECKS = CORE_CHECKS + [("python layer", check_python), ("shared redis", check_redis), ("ports", check_ports)]


def cmd_doctor(args) -> int:
    results = []
    for name, fn in CHECKS:
        try:
            results.append((name, *fn()))
        except Exception as e:  # a broken check must not hide the others
            results.append((name, FAIL, f"check crashed: {e}", ""))
    if args.json:
        say(json.dumps([{"check": n, "status": s, "detail": d, "fix": f} for n, s, d, f in results], indent=2))
    else:
        for n, s, d, f in results:
            say(f"[{s:>4}] {n:<13} {d}")
            if f and s != OK:
                say(f"       fix: {f}")
    return 1 if any(s == FAIL for _, s, _, _ in results) else 0


def cmd_docker(args) -> int:
    name, _ = docker_runtime()
    say(json.dumps({"running": docker_ok(), "runtime": name, "fix": docker_fix()}))
    return 0


# --------------------------------------------------------------------------- git: refs, worktrees, switching
def resolve_ref(repo: Path, ref: str) -> str:
    git(repo, "fetch", "origin", ref)  # best effort; offline is fine
    order = [f"refs/remotes/origin/{ref}", f"refs/heads/{ref}"] if ref == "main" else [f"refs/heads/{ref}", f"refs/remotes/origin/{ref}"]
    for cand in order + [ref]:
        if git(repo, "rev-parse", "--verify", "--quiet", f"{cand}^{{commit}}").returncode == 0:
            return cand
    die(f"cannot resolve ref '{ref}' in {repo.name}")


def branches_checked_out(repo: Path) -> set[str]:
    out = git(repo, "worktree", "list", "--porcelain").stdout
    return {l.split(" ", 1)[1].removeprefix("refs/heads/") for l in out.splitlines() if l.startswith("branch ")}


def checkout_plan(repo: Path, ref: str, new_branch: str | None) -> dict:
    cand = resolve_ref(repo, ref)
    local = cand.removeprefix("refs/heads/")
    # `rev-parse refs/heads/main~20` succeeds (an ancestor), so confirm these are REAL branch refs
    is_branch = cand.startswith("refs/heads/") and git(repo, "show-ref", "--verify", "--quiet", cand).returncode == 0
    is_remote = cand.startswith("refs/remotes/origin/") and git(repo, "show-ref", "--verify", "--quiet", cand).returncode == 0
    if new_branch:
        return {"kind": "new", "branch": new_branch, "cand": cand, "how": f"new branch {new_branch} from {cand}"}
    if is_branch and local not in branches_checked_out(repo):
        return {"kind": "branch", "branch": local, "cand": cand, "how": f"branch {local}"}
    if is_remote and ref != "main" and git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{ref}").returncode != 0:
        return {"kind": "track", "branch": ref, "cand": cand, "how": f"new local branch {ref} tracking origin/{ref}"}
    return {"kind": "detach", "branch": None, "cand": cand, "how": f"detached at {cand} (main, or branch checked out elsewhere; use --new-branch to commit)"}


def is_worktree_of(dest: Path, repo: Path) -> bool:
    common = git(dest, "rev-parse", "--git-common-dir").stdout.strip()
    return bool(common) and (Path(common) if Path(common).is_absolute() else dest / common).resolve() == (repo / ".git").resolve()


def ensure_worktree(repo: Path, dest: Path, ref: str, new_branch: str | None) -> str:
    if dest.exists():
        if is_worktree_of(dest, repo):
            return f"reusing existing worktree {dest.relative_to(ROOT)}"
        die(f"{dest} exists and is not a worktree of {repo.name}; pick another stack name")
    dest.parent.mkdir(parents=True, exist_ok=True)
    p = checkout_plan(repo, ref, new_branch)
    args = {"new": ["-b", p["branch"], str(dest), p["cand"]], "branch": [str(dest), p["branch"] or ""],
            "track": ["--track", "-b", p["branch"] or "", str(dest), p["cand"]], "detach": ["--detach", str(dest), p["cand"]]}[p["kind"]]
    r = git(repo, "worktree", "add", *args)
    if r.returncode != 0:
        die(f"git worktree add failed for {repo.name}: {r.stderr.strip()}")
    return p["how"]


def switch_worktree(repo: Path, wt: Path, ref: str, new_branch: str | None, force: bool) -> str:
    """Move an existing worktree to another ref. Refuses over uncommitted changes."""
    dirty = git(wt, "status", "--porcelain").stdout.strip()
    if dirty and not force:
        die(f"{wt.relative_to(ROOT)} has {len(dirty.splitlines())} uncommitted change(s); commit/stash them or pass --force")
    if not new_branch and git(wt, "branch", "--show-current").stdout.strip() == ref:
        return f"already on {ref}"
    p = checkout_plan(repo, ref, new_branch)
    args = {"new": ["switch", "-c", p["branch"] or "", p["cand"]], "branch": ["switch", p["branch"] or ""],
            "track": ["switch", "--track", "-c", p["branch"] or "", p["cand"]], "detach": ["switch", "--detach", p["cand"]]}[p["kind"]]
    if force:
        args.insert(1, "--force")
    r = git(wt, *args)
    if r.returncode != 0:
        die(f"git switch failed in {wt.name}: {r.stderr.strip()}")
    return p["how"]


def worktree_problems(wt: Path) -> list[str]:
    """Reasons it is NOT safe to delete this worktree."""
    if not wt.exists():
        return []
    probs = []
    dirty = git(wt, "status", "--porcelain").stdout.strip()
    if dirty:
        probs.append(f"{len(dirty.splitlines())} uncommitted change(s)")
    unpushed = git(wt, "rev-list", "--count", "HEAD", "--not", "--remotes").stdout.strip()
    if unpushed.isdigit() and int(unpushed) > 0:
        probs.append(f"{unpushed} commit(s) not on any remote")
    return probs


def current_ref(wt: Path) -> str:
    b = git(wt, "branch", "--show-current").stdout.strip()
    return b or ("detached@" + git(wt, "rev-parse", "--short", "HEAD").stdout.strip())


# --------------------------------------------------------------------------- frontend output (shared vs own)
def _inside_worktrees(p: Path) -> None:
    if WT_DIR.resolve() not in p.resolve().parents:  # never touch the primary clone's bundle
        die(f"refusing to modify {p}: not inside {WT_DIR}")


def unlink_shared_links(vn: Path) -> None:
    """Remove ONLY symlinks to the primary bundle. A real FE build must never write through them."""
    _inside_worktrees(vn)
    for d in SHARED_DIRS:
        dst = vn / d
        if dst.is_symlink():
            dst.unlink()
        elif dst.is_dir():
            for c in dst.iterdir():
                if c.is_symlink():
                    c.unlink()


def wipe_fe_output(vn: Path) -> None:
    """Delete this stack's own built FE output (git-ignored). Symlinks are unlinked, never followed."""
    _inside_worktrees(vn)
    for d in SHARED_DIRS:
        dst = vn / d
        if dst.is_symlink() or dst.is_file():
            dst.unlink()
        elif dst.is_dir():
            for c in dst.iterdir():
                if c.is_symlink() or c.is_file():
                    c.unlink()
                else:
                    shutil.rmtree(c)
            dst.rmdir()


def link_shared_bundle(vn: Path) -> None:
    """Make scripts/ content/ tinymce/ REAL dirs holding one symlink per child of the primary bundle.

    (A symlink *named* `scripts` would not match the repo's `/…/scripts/` ignore rule and would
    show as an untracked change; entries inside a real ignored directory are ignored.)
    """
    wipe_fe_output(vn)
    src_root = DEGREED / VNEXT_REL
    for d in SHARED_DIRS:
        src = src_root / d
        if not src.is_dir():
            die(f"primary FE bundle missing: {src}. Build it once (dg BuildAll) or use --fe <ref>.")
        (vn / d).mkdir(parents=True)
        for child in sorted(src.iterdir()):
            (vn / d / child.name).symlink_to(child)


def ensure_node(version: str) -> None:
    if version not in subprocess.run(["fnm", "list"], capture_output=True, text=True, env=tool_env()).stdout:
        say(f"  → installing Node {version} via fnm")
        subprocess.run(["fnm", "install", version], check=True, env=tool_env())


def build_fe(st: dict) -> None:
    fe, ver, log = lpath(st, "fe"), fe_node_version(), Path(st["logs"]["dir"]) / "build-fe.log"
    ensure_node(ver)
    unlink_shared_links(vnext(st))  # MUST come first: building through links would overwrite the primary bundle
    env = tool_env(with_token=True)
    nm, lock = fe / "node_modules/.package-lock.json", fe / "package-lock.json"
    if nm.exists() and lock.exists() and nm.stat().st_mtime >= lock.stat().st_mtime:
        say("  → npm ci skipped (node_modules newer than package-lock.json)")
    else:
        run_logged(["fnm", "exec", f"--using={ver}", "--", "npm", "ci"], fe, env, log, "npm ci (slow on first run, several GB)")
    run_logged(["fnm", "exec", f"--using={ver}", "--", "npm", "run", "build:lxp", "--", "--skip-nx-cache"], fe, env, log, "npm run build:lxp")


# --------------------------------------------------------------------------- processes
def dotnet_env(st: dict) -> dict[str, str]:
    env = tool_env(extra={"ASPNETCORE_ENVIRONMENT": "Development", "Site": st["site"]})
    if py_base_url(st):
        env["DGAICoachBackendURL"] = py_base_url(st)  # Runtime.GetLocalValue reads env vars first
    if st.get("ext", {}).get("assistant_url"):
        env["DGAssistantURL"] = st["ext"]["assistant_url"]
    return env


# --------------------------------------------------------------------------- python environment (layers)
def write_secret_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    os.chmod(path, 0o600)


def dotenv_line(k: str, v: str) -> str:
    return f'{k}="' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"\n'


def _az(*args: str, timeout: int = 90) -> str:
    r = subprocess.run(["az", *args], capture_output=True, text=True, timeout=timeout)
    return r.stdout.strip() if r.returncode == 0 else ""


def fernet_ok(v: str) -> bool:
    try:
        return len(base64.urlsafe_b64decode(v + "=" * (-len(v) % 4))) == 32
    except Exception:
        return False


def pull_appconfig(label: str, force: bool = False) -> tuple[dict[str, str], list[str]]:
    """Read APPCONFIG_MAP from Azure App Config with the developer's `az login` (Key Vault refs resolved).
    Cached 24 h in the secrets folder under the stack state (0600), like the .NET AppConfigFileCache. Never prints values."""
    cache, notes = SECRETS_DIR / f"appconfig-{label}.env", []
    if cache.exists() and not force and time.time() - cache.stat().st_mtime < 24 * 3600:
        return read_env_file(cache), [f"using cached pull ({int((time.time() - cache.stat().st_mtime) / 3600)} h old)"]
    if not shutil.which("az") or not _az("account", "show", "--query", "user.name", "-o", "tsv"):
        return (read_env_file(cache) if cache.exists() else {}), ["az not logged in — cannot pull (run `az login`)"]
    out: dict[str, str] = {}
    for var, key in APPCONFIG_MAP.items():
        val = _az("appconfig", "kv", "show", "--endpoint", APP_CONFIG_EP, "--auth-mode", "login", "--key", f"Web:{key}", "--label", label, "--query", "value", "-o", "tsv")
        if val.startswith("{") and '"uri"' in val:  # Key Vault reference → resolve it
            try:
                val = _az("keyvault", "secret", "show", "--id", json.loads(val)["uri"], "--query", "value", "-o", "tsv")
            except Exception:
                val = ""
        if not val:
            notes.append(f"{var}: Web:{key} (label {label}) not readable with your access")
        elif var == "COOKIE_ENCRYPTION_KEY" and not fernet_ok(val):
            notes.append(f"{var}: value is not a 32-byte Fernet key — skipped (Python would crash on it)")
        else:
            out[var] = val
    write_secret_file(cache, "".join(dotenv_line(k, v) for k, v in out.items()))
    return out, notes or [f"pulled {len(out)}/{len(APPCONFIG_MAP)} from App Config label {label}"]


def shared_secret(fname: str, nbytes: int, pad: bool = True) -> str:
    f = SECRETS_DIR / fname
    if not f.exists():
        tok = base64.urlsafe_b64encode(os.urandom(nbytes)).decode()
        write_secret_file(f, tok if pad else tok.rstrip("="))
    return f.read_text().strip()


def shared_fernet_key() -> str:
    """One Fernet key (32 random bytes, urlsafe-base64) for all stacks: it encrypts cookies in the SHARED Redis."""
    return shared_secret("cookie.fernet", 32)


def shared_redis_password() -> str:
    return shared_secret("redis.pw", 24, pad=False)


def redis_tls_dir() -> Path:
    """Self-signed localhost cert for the Redis TLS port. The app connects with ssl_cert_reqs=None (no verification)."""
    d = SECRETS_DIR / "redis-tls"
    if not (d / "server.crt").exists():
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
        r = subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(d / "server.key"), "-out", str(d / "server.crt"),
                            "-days", "825", "-subj", "/CN=localhost"], capture_output=True, text=True)
        if r.returncode != 0:
            die(f"could not create the Redis TLS certificate: {r.stderr.strip()[:200]}")
        for f in ("server.key", "server.crt"):
            os.chmod(d / f, 0o644)  # read by the container's non-root redis user; throwaway localhost cert inside a 0700 dir
    return d


# --------------------------------------------------------------------------- shared redis (docker)
def docker(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, env=tool_env())


def docker_ok() -> bool:
    return bool(shutil.which("docker", path=tool_env()["PATH"])) and docker("info", "--format", "{{.ServerVersion}}", timeout=30).returncode == 0


def docker_runtime() -> tuple[str, list[str]]:
    """(name, start command) of the Docker engine this machine has: colima, Docker Desktop, or none. The one place that knows it, so starting
    Docker and every message that says how agree. PD-140255 (2026-12-04): the machine had the docker CLI and colima, the daemon was stopped,
    and every hint said `open -a Docker`; the run concluded Docker was not installed and skipped the local stack."""
    path = tool_env()["PATH"]
    if shutil.which("colima", path=path):
        return "colima", ["colima", "start"]
    if sys.platform == "darwin" and Path("/Applications/Docker.app").exists():
        return "Docker Desktop", ["open", "-a", "Docker"]
    return "", []


def docker_fix() -> str:
    """How a person starts Docker on this machine, or installs it when there is none."""
    name, cmd = docker_runtime()
    if cmd:
        return " ".join(cmd) + (f"   (`up` starts {name} for you)")
    return "install a Docker engine (colima: brew install colima docker, or Docker Desktop)"


def ensure_docker(start: bool = False) -> bool:
    if docker_ok():
        return True
    name, cmd = docker_runtime()
    if not (start and cmd):
        return False
    say(f"  → starting {name} …")
    subprocess.run(cmd, capture_output=True, text=True, env=tool_env(), timeout=600)
    for _ in range(60):
        if docker_ok():
            return True
        time.sleep(3)
    return False


def _redis_exec(*args: str) -> str:
    r = docker("exec", "-e", f"REDISCLI_AUTH={shared_redis_password()}", REDIS_CONTAINER, "redis-cli", *args, timeout=30)
    return (r.stdout or "").strip()


def redis_state() -> dict:
    """{'exists','running','ping','tls_ping','search'} for the shared container."""
    out = {"exists": False, "running": False, "ping": False, "tls_ping": False, "search": False}
    r = docker("inspect", "-f", "{{.State.Running}}", REDIS_CONTAINER, timeout=30)
    if r.returncode != 0:
        return out
    out["exists"], out["running"] = True, r.stdout.strip() == "true"
    if out["running"]:
        out["ping"] = _redis_exec("ping") == "PONG"
        out["tls_ping"] = _redis_exec("--tls", "--insecure", "-p", "6380", "ping") == "PONG"
        out["search"] = "search" in _redis_exec("MODULE", "LIST").lower()
    return out


def ensure_shared_redis() -> str | None:
    """Start the shared Redis Stack container if needed. Returns an error string, or None when plain + TLS ports answer."""
    if not ensure_docker(start=True):
        return "Docker is not running and could not be started"
    st = redis_state()
    if not st["exists"]:
        tls, pw = redis_tls_dir(), shared_redis_password()
        args = ["run", "-d", "--name", REDIS_CONTAINER, "--restart", "unless-stopped",
                "-p", f"127.0.0.1:{REDIS_PLAIN_PORT}:6379", "-p", f"127.0.0.1:{REDIS_TLS_PORT}:6380",
                "-v", f"{REDIS_VOLUME}:/data", "-v", f"{tls}:/tls:ro",
                "-e", f"REDIS_ARGS=--requirepass {pw} --appendonly yes --tls-port 6380 --tls-cert-file /tls/server.crt "
                      "--tls-key-file /tls/server.key --tls-ca-cert-file /tls/server.crt --tls-auth-clients no",
                REDIS_IMAGE]
        say(f"  → creating shared Redis Stack container '{REDIS_CONTAINER}' (first run pulls {REDIS_IMAGE})")
        r = docker(*args, timeout=900)
        if r.returncode != 0:
            return f"docker run failed: {r.stderr.strip()[:300]}"
    elif not st["running"]:
        r = docker("start", REDIS_CONTAINER, timeout=60)
        if r.returncode != 0:
            return f"docker start failed: {r.stderr.strip()[:300]}"
    for _ in range(40):
        st = redis_state()
        if st["ping"] and st["tls_ping"]:
            return None if st["search"] else "Redis is up but the RediSearch module is not loaded (wrong image?)"
        time.sleep(1)
    return f"shared Redis did not answer on the plain and TLS ports (docker logs {REDIS_CONTAINER})"


def stack_overrides_path(name: str) -> Path:
    return STATE_DIR / f"{name}.env"


def deploy_values(st: dict, worker: bool) -> dict[str, str]:
    """Non-secret env the deployment would give this service, read from the stack's own py worktree. API = common +
    degreed-coach-builder; the self-hosted worker = common + degreed-coach-realtime. Parsed with the coach venv's PyYAML
    (the tool itself stays stdlib-only). Returns {} if the file or parser is unavailable."""
    f = lpath(st, "py") / "devops/infra/environments" / f"{ENV_FILE_FOR_DB[st['db']]}.values.yaml"
    vpy = COACH / "venv/bin/python"
    if not f.exists() or not vpy.exists():
        return {}
    code = ("import yaml,json,sys; d=yaml.safe_load(open(sys.argv[1])) or {}; "
            "print(json.dumps({k:(d.get(k) or {}).get('env') or {} for k in ('common','degreed-coach-builder','degreed-coach-realtime')}))")
    r = subprocess.run([str(vpy), "-c", code, str(f)], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return {}
    d = json.loads(r.stdout)
    merged = {**d["common"], **d["degreed-coach-realtime" if worker else "degreed-coach-builder"]}
    return {k: str(v) for k, v in merged.items() if DEPLOY_ALLOW.match(k)}


def compose_py_env(st: dict, worker: bool = False) -> tuple[dict[str, str], dict[str, str]]:
    """Merge the layers, low → high. Returns (env, {name: layer})."""
    label = LABEL_FOR_DB[st["db"]]
    pw = shared_redis_password()
    legacy = Path(st["py"]["env_file"]) if st["py"].get("env_file") else None
    layers: list[tuple[str, dict[str, str]]] = [
        ("pulled(App Config)", read_env_file(SECRETS_DIR / f"appconfig-{label}.env")),
        # NB: USE_AZURE_REDIS=False makes redis_client.py use a Redis CLUSTER hardcoded to 127.0.0.1:6380-6382 (not configurable,
        # one per machine). "True" is the host/port path (REDIS_HOST/PORT/PASSWORD, db 1). The vector/RAG client
        # (AZURE_MANAGED_REDIS_*) is TLS-only when REDIS_RAG_SSL_ENABLED=true — the only branch that works in origin/main — and with
        # REDIS_FORCE_ACCESS_KEY_AUTH it authenticates with the access key (= the shared password) instead of Entra.
        ("deploy values (repo)", deploy_values(st, worker)),
        # LIVEKIT_MODE: the deployed API runs in "cloud" mode (LiveKit Cloud agents); a local stack must dispatch to ITS OWN
        # worker, which registers in self-hosted mode under LIVEKIT_AGENT_NAME.
        ("stack defaults", {"LIVEKIT_MODE": "self-hosted", "SITE_ENV": st["site"], "AZURE_APP_CONFIG_URL": APP_CONFIG_EP, "USE_AZURE_REDIS": "True",
                            "REDIS_HOST": "localhost", "REDIS_PORT": str(REDIS_PLAIN_PORT), "REDIS_SSL_ENABLED": "False", "REDIS_PASSWORD": pw,
                            "AZURE_MANAGED_REDIS_HOST": "localhost", "AZURE_MANAGED_REDIS_PORT": str(REDIS_TLS_PORT),
                            "AZURE_MANAGED_REDIS_PASSWORD": pw, "REDIS_RAG_SSL_ENABLED": "true", "REDIS_FORCE_ACCESS_KEY_AUTH": "true",
                            "REDIS_RAG_URL": f"rediss://:{pw}@localhost:{REDIS_TLS_PORT}",
                            "REDIS_STACK_SERVER_HOST": "localhost", "REDIS_STACK_SERVER_PORT": str(REDIS_PLAIN_PORT),
                            "REDIS_STACK_SERVER_PASSWORD": pw, "DISABLE_DOCS": "False",
                            "COOKIE_ENCRYPTION_KEY": shared_fernet_key()}),
        ("<repo>/.env (allowlist)", {k: v for k, v in read_env_file(ROOT / ".env").items() if PERSONAL_ALLOW.match(k)}),
        ("personal.env", read_env_file(SECRETS_DIR / "personal.env")),
        ("legacy env file", read_env_file(legacy) if legacy else {}),
        ("legacy worker file", read_env_file(legacy.parent / ".env.worker.local") if legacy and worker else {}),
        ("stack overrides", read_env_file(stack_overrides_path(st["name"]))),
        ("forced", {"LIVEKIT_AGENT_NAME": agent_name(st), "PYTHONPATH": f"{SHIM_DIR}{os.pathsep}{backend(st)}"}),
    ]
    env: dict[str, str] = {}
    src: dict[str, str] = {}
    for name, d in layers:
        for k, v in d.items():
            env[k], src[k] = v, name
    return env, src


def write_stack_dotenv(st: dict, env: dict[str, str]) -> Path:
    """Write the merged env as <py worktree>/.env (0600, gitignored). server.py runs load_dotenv(override=True), which
    walks UP from backend/app and would otherwise pick up <repo>/.env (personal keys) and override the stack's env."""
    path = lpath(st, "py") / ".env"
    write_secret_file(path, "# generated by local-stack — edit with `stack.py env set`, not by hand\n" + "".join(dotenv_line(k, v) for k, v in sorted(env.items())))
    return path


URL_CREDS = re.compile(r"://[^/@\s]*:[^@\s]+@")  # scheme://user:password@host


def mask(k: str, v: str) -> str:
    # mask by NAME and by CONTENT: a URL such as rediss://:<password>@host carries a secret whatever it is called
    return f"<set, {len(v)} chars>" if (SECRETISH.search(k) or URL_CREDS.search(v)) else (v if len(v) <= 70 else v[:67] + "…")


def label_warning(st: dict, env: dict[str, str]) -> str | None:
    want = LABEL_FOR_DB[st["db"]]
    site = env.get("SITE_ENV", "")
    got = {"local": "Local", "localdb": "Local", "dev": "Local", "localstaging": "Staging", "staging": "Staging"}.get(site.lower())
    return None if got == want else (f"SITE_ENV={site} maps to App Config label {got}, but this stack's .NET uses {want}: " 
                                     "the X-Internal-Key from the two sides will not match")


def agent_name(st: dict) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", f"maestro-local-{getpass.getuser()}-{st['name']}".lower()).strip("-")[:60]


def py_env(st: dict, worker: bool) -> dict[str, str]:
    composed, _ = compose_py_env(st, worker)
    env = tool_env()
    env.update(composed)
    return env


def start_dotnet(st: dict, timeout: int) -> None:
    log = Path(st["logs"]["dotnet"])
    st["pids"]["dotnet"] = spawn(["dotnet", "run", "--no-build", "--no-launch-profile", "--urls", st["url"]], vnext(st), dotnet_env(st), log)
    save_state(st)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not pid_alive(st["pids"]["dotnet"]):
            die(f"vNext exited early. See {log}")
        if "Now listening on" in log.read_text(errors="replace") and http(f"{st['url']}/account/login", insecure=True, timeout=60)[0] == 200:
            return
        time.sleep(3)
    die(f"timed out after {timeout}s waiting for {st['url']}. See {log}")


def start_py(st: dict, timeout: int) -> bool:
    """Start FastAPI for the stack. Returns False (stack stays up) if it never becomes ready."""
    log, port = Path(st["logs"]["py"]), st["ports"]["py"]
    legacy = Path(st["py"]["env_file"]) if st["py"].get("env_file") else None
    bad = py_problems(legacy)[0]
    if bad:  # never start with a silently empty environment
        say("  ✖ python layer not started:\n    " + "\n    ".join(bad))
        return False
    label = LABEL_FOR_DB[st["db"]]
    pulled, notes = pull_appconfig(label)
    for n in notes:
        say(f"  secrets: {n}")
    ensure_docker(start=True)
    err = ensure_shared_redis()
    if err:
        say(f"  ✖ shared redis: {err}")
        return False
    env, _src = compose_py_env(st, False)
    w = label_warning(st, env)
    if w:
        say(f"  ⚠ {w}")
    write_stack_dotenv(st, env)
    try:
        st["pids"]["py"] = spawn([str(COACH / "venv/bin/python"), "-m", "uvicorn", "app.server:app", "--port", str(port)],
                                 backend(st), py_env(st, False), log)
    except OSError as e:
        say(f"  ✖ could not start python API: {e}")
        return False
    save_state(st)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not pid_alive(st["pids"]["py"]):
            say(f"  ✖ python API exited early. Last log lines ({log}):\n" + "\n".join(log.read_text(errors="replace").splitlines()[-15:]))
            return False
        if http(f"http://localhost:{port}/readiness", timeout=10)[0] == 200:
            return True
        time.sleep(3)
    say(f"  ✖ python API not ready after {timeout}s (often `az login` expired or a missing env key). See {log}")
    return False


def start_worker(st: dict) -> str:
    """Start this stack's LiveKit voice worker. Returns a one-line status.

    Runs `realtime.py dev --no-reload`, NOT `start`: `start` hard-codes the worker's health server to :8081 (the app builds
    AgentServer() without a port and livekit-agents 1.8.0 has no flag/env for it), so only one worker per machine could run.
    `dev` defaults that port to 0 (a free random one), so every stack can have its own worker. The worker registers under this
    stack's unique LIVEKIT_AGENT_NAME; the API puts the same name in RoomAgentDispatch, so a stack's calls reach only its worker."""
    if not st["py"].get("worker"):
        return "worker disabled (--no-worker)"
    rpy = realtime_python()
    if not rpy:
        return "worker skipped: no realtime venv → stack.py venv realtime"
    env, _ = compose_py_env(st, True)
    missing = [k for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET") if not env.get(k)]
    if missing:
        return f"worker skipped: {', '.join(missing)} not set (put them in <repo>/.env)"
    log = Path(st["logs"]["worker"])
    st["pids"]["worker"] = spawn([str(rpy), "app/realtime.py", "dev", "--no-reload", "--log-level", "INFO"], backend(st), py_env(st, True), log)
    save_state(st)
    for _ in range(60):
        txt = log.read_text(errors="replace")
        if re.search("registered worker", txt, re.I):
            return f"worker registered with LiveKit as '{agent_name(st)}'"
        if not pid_alive(st["pids"]["worker"]):
            return f"worker exited early (see {log})"
        time.sleep(2)
    return f"worker started but not registered after 120s (see {log})"


def stop_all(st: dict, which: tuple[str, ...] = ("worker", "py", "dotnet")) -> list[str]:
    ports = {"dotnet": st["ports"]["dotnet"], "py": st["ports"].get("py"), "worker": None}
    stopped = []
    for k in which:
        if stop_pid(st["pids"].get(k), ports[k]):
            stopped.append(k)
        st["pids"][k] = None
    save_state(st)
    return stopped


def req_drift(st: dict) -> bool:
    a, b = COACH / "backend/requirements.txt", backend(st) / "requirements.txt"
    return a.exists() and b.exists() and hashlib.sha1(a.read_bytes()).digest() != hashlib.sha1(b.read_bytes()).digest()


# --------------------------------------------------------------------------- up / start / set
def pick_slot(requested: int | None, need_py: bool) -> int:
    taken = {s["slot"] for s in all_states()}
    cands = [requested] if requested is not None else range(MAX_SLOT + 1)
    for s in cands:
        if not 0 <= s <= MAX_SLOT:
            die(f"--slot must be 0..{MAX_SLOT}")
        busy = port_in_use(BASE_PORT + SLOT_STEP * s) or (need_py and (port_in_use(PY_BASE + SLOT_STEP * s)))
        if s in taken or busy:
            if requested is not None:
                die(f"slot {s} is already in use (stack or port {BASE_PORT + SLOT_STEP * s}/{PY_BASE + SLOT_STEP * s})")
            continue
        return s
    die("no free slot; run `stack.py ls` and remove a stack")


def describe_plan(st: dict, args) -> str:
    L = st["layers"]
    rows = [f"stack      : {st['name']}  (slot {st['slot']})",
            f"dotnet     : {L['dotnet']['ref']}  → {st['url']}   [{L['dotnet']['path'].replace(str(ROOT) + '/', '')}]",
            "fe         : " + ("shared primary bundle (no build)" if L["fe"]["ref"] == "shared" else f"{L['fe']['ref']} (own build: npm ci + build:lxp)"),
            "python     : " + (f"{L['py']['ref']}  → http://localhost:{st['ports']['py']}" + (" + voice worker" if st["py"]["worker"] else "") if L.get("py", {}).get("path")
                              else (f"external {st['ext']['py_url']}" if st.get("ext", {}).get("py_url") else "OFF (.NET will use its default Python URL)")),
            f"database   : {st['db']} (Site={st['site']})  — shared remote DB",
            ("env        : layered (App Config pull < stack defaults < <repo>/.env allowlist < personal.env < `env set` < forced); "
             f"shared Docker Redis Stack (cache :{REDIS_PLAIN_PORT}, vector/TLS :{REDIS_TLS_PORT}); written to the py worktree .env") if st["layers"].get("py", {}).get("path") else "env        : n/a",
            f"logs       : {st['logs']['dir']}"]
    return "\n".join(rows)


def cmd_up(args) -> int:
    name = args.name
    if not NAME_RE.match(name):
        die("name must be letters/digits/.-_ (e.g. pd-123456)")
    ex = load_state(name)
    if ex:
        if dotnet_up(ex):
            say(f"stack '{name}' is already up: {ex['url']}   (use `set` to change layers)")
            return 0
        die(f"stack '{name}' exists but is stopped. `stack.py start {name}` to start it, `set` to change layers, or `rm` it first.")

    use_py = not (args.no_py or args.py_url)
    legacy = args.py_env or os.environ.get("LOCAL_STACK_PY_ENV") or (str(DEFAULT_PY_ENV) if DEFAULT_PY_ENV.exists() else None)
    env_file = Path(legacy).expanduser() if legacy else None
    slot = pick_slot(args.slot, use_py)
    stack_dir, log_dir = WT_DIR / name, LOG_DIR / name
    st = {"schema": 2, "name": name, "slot": slot, "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
          "db": args.db, "site": SITE_FOR_DB[args.db],
          "ports": {"dotnet": BASE_PORT + SLOT_STEP * slot, "py": PY_BASE + SLOT_STEP * slot},
          "url": f"https://localhost:{BASE_PORT + SLOT_STEP * slot}",
          "layers": {"dotnet": {"ref": args.dotnet, "path": str(stack_dir / "Degreed")},
                     "fe": {"ref": args.fe, "path": None if args.fe == "shared" else str(stack_dir / "fe-workspace")},
                     "py": {"ref": args.py, "path": str(stack_dir / "degreed-coach-builder") if use_py else None}},
          "py": {"env_file": str(env_file) if env_file else None, "worker": use_py and not args.no_worker},
          "ext": {"py_url": args.py_url, "assistant_url": args.assistant_url},
          "pids": {"dotnet": None, "py": None, "worker": None},
          "logs": {"dir": str(log_dir), "dotnet": str(log_dir / "dotnet.log"), "py": str(log_dir / "py.log"), "worker": str(log_dir / "worker.log")}}
    say(describe_plan(st, args))
    if args.dry_run:
        say("\n(dry run — nothing changed)")
        return 0

    if use_py:
        ensure_docker(start=True)
    bad = []
    if not args.skip_doctor:
        for n, fn in CORE_CHECKS[:5]:
            s, d, f = fn()
            if s == FAIL:
                bad.append(f"{n}: {d}\n       fix: {f}")
    if use_py:
        bad += [f"python: {p}" for p in py_problems(env_file)[0]]
    if bad:
        die("preflight failed — nothing was created:\n  " + "\n  ".join(bad) + ("\n  (or use --no-py to skip the Python layer)" if use_py else ""))

    say("\n1/5 worktrees")
    say(f"  dotnet: {ensure_worktree(DEGREED, Path(st['layers']['dotnet']['path']), args.dotnet, args.new_branch)}")
    if st["layers"]["fe"]["path"]:
        say(f"  fe: {ensure_worktree(FE, Path(st['layers']['fe']['path']), args.fe, args.fe_new_branch)}")
        save_state(st)
    if use_py:
        say(f"  py: {ensure_worktree(COACH, Path(st['layers']['py']['path']), args.py, args.py_new_branch)}")
        if req_drift(st):
            say("  ⚠ requirements.txt differs from the shared venv's source — if the app fails to import, install this branch's deps into the shared venv")
    save_state(st)

    try:
        say("\n2/5 build .NET (dg BuildvNext)")
        run_logged(["pwsh", "-NoProfile", "-File", "./dg.ps1", "BuildvNext"], lpath(st, "dotnet") / "trunk", tool_env(with_token=True),
                   log_dir / "build-dotnet.log", "dg BuildvNext")

        say("\n3/5 frontend")
        if st["layers"]["fe"]["path"]:
            build_fe(st)
        else:
            link_shared_bundle(vnext(st))
            say("  linked scripts/ content/ tinymce/ → primary bundle")

        say("\n4/5 start .NET")
        start_dotnet(st, args.timeout)
    except SystemExit:
        print(f"\nstack '{name}' was left partially created. Fix the cause above, then `stack.py rm {name} --force` and `up` again.", file=sys.stderr)
        raise

    py_ok, worker_msg = True, "n/a"
    say("\n5/5 python")
    if use_py:
        py_ok = start_py(st, 240)
        if py_ok:
            say(f"  ✔ API ready on http://localhost:{st['ports']['py']}")
            worker_msg = start_worker(st)
            say(f"  {worker_msg}")
    else:
        say("  (not started)")
    save_state(st)

    say(f"\n{'✔' if py_ok else '⚠'} stack '{name}'  →  {st['url']}   db={args.db} (shared remote)")
    say(f"  stop: stack.py down {name} | switch a layer: stack.py set {name} --fe <branch> | remove: stack.py rm {name}")
    return 0 if py_ok else 2


def cmd_start(args) -> int:
    st = need_state(args.name)
    if dotnet_up(st):
        say(f"already up: {st['url']}")
        return 0
    if not (vnext(st) / "bin").exists():
        say("→ no build output; building .NET first")
        run_logged(["pwsh", "-NoProfile", "-File", "./dg.ps1", "BuildvNext"], lpath(st, "dotnet") / "trunk", tool_env(with_token=True),
                   Path(st["logs"]["dir"]) / "build-dotnet.log", "dg BuildvNext")
    start_dotnet(st, args.timeout)
    ok = True
    if py_enabled(st):
        ok = start_py(st, 240)
        if ok:
            say(f"  {start_worker(st)}")
    save_state(st)
    say(f"✔ {st['url']}" if ok else f"⚠ {st['url']} up, python failed")
    return 0 if ok else 2


def cmd_restart(args) -> int:
    st = need_state(args.name)
    which = tuple(args.layer) if args.layer else ("worker", "py", "dotnet")
    say("stopped: " + (", ".join(stop_all(st, which)) or "nothing running"))
    ok = True
    if "dotnet" in which:
        start_dotnet(st, args.timeout)
    if "py" in which and py_enabled(st):
        ok = start_py(st, 240)
    if "worker" in which and py_enabled(st) and ok:
        say(f"  {start_worker(st)}")
    save_state(st)
    return 0 if ok else 2


def cmd_set(args) -> int:
    """Switch layers of an existing stack. Each layer only rebuilds/restarts what it must."""
    st = need_state(args.name)
    if not any([args.dotnet, args.fe, args.py, args.db, args.py_env]):
        die("nothing to change: pass --dotnet REF, --fe REF|shared, --py REF, --py-env FILE and/or --db dev|staging")
    was_up, py_was_up = dotnet_up(st), py_up(st)
    restart_dotnet = restart_py = False

    if args.db and args.db != st["db"]:
        st["db"], st["site"], restart_dotnet = args.db, SITE_FOR_DB[args.db], True
        say(f"db → {args.db} (Site={st['site']})")

    if args.py_env:
        st["py"]["env_file"] = str(Path(args.py_env).expanduser())
        restart_py = True
        say(f"python env file → {st['py']['env_file']}")

    if args.dotnet:
        say(f"dotnet → {args.dotnet}")
        # switch FIRST (cheap, fails fast) — only stop the running stack once we know the new ref is checked out
        say("  " + switch_worktree(DEGREED, lpath(st, "dotnet"), args.dotnet, args.new_branch, args.force))
        stop_all(st, ("dotnet",))
        run_logged(["pwsh", "-NoProfile", "-File", "./dg.ps1", "BuildvNext"], lpath(st, "dotnet") / "trunk", tool_env(with_token=True),
                   Path(st["logs"]["dir"]) / "build-dotnet.log", "dg BuildvNext")
        st["layers"]["dotnet"]["ref"] = args.dotnet
        restart_dotnet = True

    if args.fe:
        say(f"fe → {args.fe}")
        stack_dir, fe_path = Path(st["layers"]["dotnet"]["path"]).parent, Path(st["layers"]["dotnet"]["path"]).parent / "fe-workspace"
        if args.fe == "shared":
            if fe_path.exists():
                probs = worktree_problems(fe_path)
                if probs and not args.force:
                    die(f"fe worktree has {', '.join(probs)}; push/commit it or pass --force to discard")
                git(FE, "worktree", "remove", "--force", str(fe_path))
                git(FE, "worktree", "prune")
            link_shared_bundle(vnext(st))
            st["layers"]["fe"] = {"ref": "shared", "path": None}
            say("  linked to the primary bundle (static files — no restart needed)")
        else:
            say("  " + (switch_worktree(FE, fe_path, args.fe, args.fe_new_branch, args.force) if fe_path.exists()
                        else ensure_worktree(FE, fe_path, args.fe, args.fe_new_branch)))
            st["layers"]["fe"] = {"ref": args.fe, "path": str(fe_path)}
            save_state(st)  # record the worktree BEFORE the long build: if interrupted, `rm` still knows it and re-running `set` resumes
            build_fe(st)
            say("  built into this stack only (static files — no restart needed)")

    if args.py:
        env_file = Path(st["py"]["env_file"]) if st["py"].get("env_file") else None
        if not py_enabled(st):
            bad = py_problems(env_file)[0]
            if bad:
                die("python layer prerequisites missing:\n  " + "\n  ".join(bad))
        say(f"py → {args.py}")
        py_path = Path(st["layers"]["dotnet"]["path"]).parent / "degreed-coach-builder"
        say("  " + (switch_worktree(COACH, py_path, args.py, args.py_new_branch, args.force) if py_path.exists()
                    else ensure_worktree(COACH, py_path, args.py, args.py_new_branch)))
        stop_all(st, ("worker", "py"))
        st["layers"]["py"] = {"ref": args.py, "path": str(py_path)}
        st["py"]["worker"] = st["py"].get("worker", True)
        st["ext"]["py_url"] = None
        restart_py = restart_dotnet = True  # .NET must point at the (new) local python URL
        if req_drift(st):
            say("  ⚠ requirements.txt differs from the shared venv's source")

    save_state(st)
    # Only (re)start what was running: `set` never starts a stack you deliberately stopped.
    if restart_dotnet and was_up:
        stop_all(st, ("dotnet",))
        start_dotnet(st, args.timeout)
    ok = True
    if restart_py and py_enabled(st) and (was_up or py_was_up):
        ok = start_py(st, 240)
        if ok:
            say(f"  {start_worker(st)}")
    save_state(st)
    note = "" if was_up or not (restart_dotnet or restart_py) else f"  (stack is stopped — `stack.py start {st['name']}` to run it)"
    say(f"{'✔' if ok else '⚠'} '{st['name']}' updated → {st['url']}{note}")
    return 0 if ok else 2


# --------------------------------------------------------------------------- secrets / env commands
def cmd_secrets(args) -> int:
    if args.action == "pull":
        for db in ([args.db] if args.db else sorted(LABEL_FOR_DB)):
            label = LABEL_FOR_DB[db]
            got, notes = pull_appconfig(label, force=args.force)
            say(f"[{label}] {', '.join(sorted(got)) or 'nothing pulled'}")
            for n in notes:
                say(f"   {n}")
        say("values are in the secrets folder under the stack state (0600) and are never printed")
    else:  # status
        for db, label in sorted(LABEL_FOR_DB.items()):
            f = SECRETS_DIR / f"appconfig-{label}.env"
            say(f"[{label}] " + (f"{', '.join(sorted(read_env_file(f)))}  ({int((time.time() - f.stat().st_mtime) / 3600)} h old)" if f.exists() else "not pulled"))
    return 0


def cmd_env(args) -> int:
    st = need_state(args.name)
    if not py_enabled(st):
        die(f"stack '{args.name}' has no local Python layer (env applies to it)")
    path = stack_overrides_path(args.name)
    if args.action in ("set", "unset"):
        cur = read_env_file(path)
        if args.action == "set":
            for kv in args.items:
                if "=" not in kv or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", kv):
                    die(f"expected KEY=VALUE, got '{kv.split('=')[0]}…'")
                k, v = kv.split("=", 1)
                cur[k] = v
        else:
            for k in args.items:
                cur.pop(k, None)
        write_secret_file(path, "".join(dotenv_line(k, v) for k, v in cur.items()))
        env, _ = compose_py_env(st, st["py"].get("worker", False))
        write_stack_dotenv(st, env)
        say(f"{args.action}: {', '.join(k.split('=')[0] for k in args.items)}  → applied to the stack .env. Restart to take effect:  stack.py restart {args.name} py")
        return 0
    env, src = compose_py_env(st, st["py"].get("worker", False))
    say(f"python env for '{args.name}' (db={st['db']}, label {LABEL_FOR_DB[st['db']]}); values of secret-looking names are masked\n")
    for k in sorted(env):
        say(f"  {k:<34}{src[k]:<26}{mask(k, env[k])}")
    w = label_warning(st, env)
    if w:
        say(f"\n⚠ {w}")
    missing = [k for k in ("AZURE_GPT_5_1_API_KEY", "AZURE_GPT_4O_API_KEY", "AZURE_ADA_LARGE_API_KEY", "AZURE_ADA_LARGE_BASE_URL", "LIVEKIT_API_KEY") if k not in env]
    if missing:
        say("\nnot set (the service may need them):  " + ", ".join(missing) + "   → `stack.py env set " + args.name + " KEY=VALUE`")
    return 0


# --------------------------------------------------------------------------- venv command
def cmd_venv(args) -> int:
    """Build the Python 3.11 venv the LiveKit worker needs (outside every repo)."""
    if not shutil.which("uv", path=tool_env()["PATH"]):
        die("uv not found → brew install uv")
    if args.name:
        req = backend(need_state(args.name)) / "requirements-realtime.txt"
        src = f"stack '{args.name}' worktree"
    else:
        r = git(COACH, "show", "origin/main:backend/requirements-realtime.txt")
        if r.returncode != 0:
            die(f"could not read origin/main:backend/requirements-realtime.txt ({r.stderr.strip()[:120]}); pass a stack name")
        req = HOME_DIR / "venvs" / "requirements-realtime.origin-main.txt"
        req.parent.mkdir(parents=True, exist_ok=True)
        req.write_text(r.stdout)
        src = "origin/main"
    if args.rebuild and REALTIME_VENV.exists():
        shutil.rmtree(REALTIME_VENV)
    env = tool_env()
    if not (REALTIME_VENV / "bin/python").exists():
        say(f"→ creating {REALTIME_VENV} (Python 3.11)")
        if subprocess.call(["uv", "venv", "--python", "3.11", str(REALTIME_VENV)], env=env) != 0:
            die("uv venv failed")
    say(f"→ installing requirements-realtime.txt from {src}")
    if subprocess.call(["uv", "pip", "install", "--python", str(REALTIME_VENV / "bin/python"), "-r", str(req)], env=env) != 0:
        die("uv pip install failed")
    chk = subprocess.run([str(REALTIME_VENV / "bin/python"), "-c", "import livekit.agents, livekit.plugins.openai, livekit.plugins.silero; print('ok')"], capture_output=True, text=True)
    say("✔ realtime venv ready" if chk.stdout.strip() == "ok" else f"⚠ venv built but imports failed: {chk.stderr.strip()[-200:]}")
    return 0 if chk.stdout.strip() == "ok" else 1


# --------------------------------------------------------------------------- redis command
def cmd_redis(args) -> int:
    if args.action == "up":
        err = ensure_shared_redis()
        say(f"shared Redis Stack: {err or 'up'}")
        if not err:
            say(f"  cache  redis://:<pw>@localhost:{REDIS_PLAIN_PORT}   vector/RAG (TLS)  rediss://:<pw>@localhost:{REDIS_TLS_PORT}   password in the secrets folder under the stack state/redis.pw")
        return 1 if err else 0
    if not docker_ok():
        say("Docker is not running")
        return 1
    if args.action == "status":
        s = redis_state()
        say(f"container '{REDIS_CONTAINER}': " + ("running" if s["running"] else "stopped" if s["exists"] else "not created"))
        if s["running"]:
            say(f"  plain port :{REDIS_PLAIN_PORT} ping={s['ping']}   TLS port :{REDIS_TLS_PORT} ping={s['tls_ping']}   RediSearch loaded={s['search']}")
            say(f"  keys: {_redis_exec('-n', '1', 'dbsize')} in db1 (cache), {_redis_exec('-n', '0', 'dbsize')} in db0")
        return 0
    users = [s["name"] for s in all_states() if py_up(s)]
    if users and not args.force:
        die(f"stacks with a running Python layer use it: {', '.join(users)} (stop them or pass --force)")
    if args.action == "down":
        docker("stop", REDIS_CONTAINER)
        say("stopped (data kept in volume; `redis up` restarts it)")
    else:  # rm
        docker("rm", "-f", REDIS_CONTAINER)
        docker("volume", "rm", "-f", REDIS_VOLUME)
        say("removed the container AND its data volume (cached sessions and vector indexes are gone)")
    return 0


# --------------------------------------------------------------------------- ls / status / logs
def describe(st: dict) -> dict:
    up = dotnet_up(st)
    py_state = "-"
    if py_enabled(st):
        py_state = "ready" if py_up(st) and http(f"http://localhost:{st['ports']['py']}/readiness", timeout=5)[0] == 200 else ("starting" if py_up(st) else "down")
    return {"name": st["name"], "slot": st["slot"], "url": st["url"], "db": st["db"], "running": up,
            "http": http(f"{st['url']}/account/login", insecure=True, timeout=8)[0] if up else 0,
            "py": py_state, "py_url": py_base_url(st), "worker": pid_alive(st["pids"].get("worker")),
            "layers": {k: v["ref"] for k, v in st["layers"].items() if v.get("path") or k == "fe"}}


def cmd_ls(args) -> int:
    rows = [describe(s) for s in all_states() if not getattr(args, "name", None) or s["name"] == args.name]
    if getattr(args, "json", False):
        say(json.dumps(rows, indent=2))
        return 0
    if not rows:
        say("no stacks. Create one:  stack.py up <name>")
        return 0
    say(f"{'NAME':<16}{'SLOT':<5}{'URL':<26}{'.NET':<10}{'DB':<8}{'DOTNET REF':<16}{'FE':<14}{'PY (ref:port)':<22}{'WORKER'}")
    for r in rows:
        net = "up" if r["running"] and r["http"] == 200 else ("starting" if r["running"] else "stopped")
        L = r["layers"]
        py = f"{L['py']}:{r['py_url'].rsplit(':', 1)[-1]} {r['py']}" if "py" in L else (f"ext {r['py']}" if r["py_url"] else "off")
        say(f"{r['name']:<16}{r['slot']:<5}{r['url']:<26}{net:<10}{r['db']:<8}{L['dotnet']:<16}{L['fe']:<14}{py:<22}{'up' if r['worker'] else '-'}")
    return 0


def cmd_status(args) -> int:
    sts = [s for s in all_states() if not args.name or s["name"] == args.name]
    if not sts:
        say("no stacks")
        return 0
    for st in sts:
        d = describe(st)
        say(f"\n■ {st['name']}  slot {st['slot']}  {st['url']}  .NET={'up' if d['http'] == 200 else ('starting' if d['running'] else 'stopped')}  db={st['db']}")
        for layer in ("dotnet", "fe", "py"):
            L = st["layers"].get(layer, {})
            if L.get("path"):
                say(f"  {layer:<7}{current_ref(Path(L['path'])):<28}{L['path'].replace(str(ROOT) + '/', '')}")
            elif layer == "fe":
                say(f"  {layer:<7}{'shared bundle':<28}(primary Degreed/trunk/Degreed.Web.vNext)")
            else:
                say(f"  {layer:<7}{'off' if not py_base_url(st) else 'external'}")
        say(f"  logs   {st['logs']['dir']}")
    return 0


def cmd_logs(args) -> int:
    st = need_state(args.name)
    f = {"dotnet": st["logs"]["dotnet"], "py": st["logs"]["py"], "worker": st["logs"]["worker"],
         "build-dotnet": f"{st['logs']['dir']}/build-dotnet.log", "build-fe": f"{st['logs']['dir']}/build-fe.log"}[args.layer]
    if not Path(f).exists():
        die(f"no log yet: {f}")
    say("\n".join(Path(f).read_text(errors="replace").splitlines()[-args.n:]))
    return 0


# --------------------------------------------------------------------------- down / rm
def cmd_down(args) -> int:
    st = need_state(args.name)
    s = stop_all(st)
    say(f"stopped {', '.join(s)} for '{args.name}'" if s else f"'{args.name}' was not running")
    return 0


def cmd_rm(args) -> int:
    st = need_state(args.name)
    wts = [(LAYER_REPO[k], Path(v["path"])) for k, v in st["layers"].items() if v.get("path")]
    if not args.force:
        blocked = {str(w.relative_to(ROOT)): p for _, w in wts if (p := worktree_problems(w))}
        if blocked:
            for k, v in blocked.items():
                say(f"refusing: {k}: {', '.join(v)}")
            die("commit/push your work, or re-run with --force to discard it")
    stop_all(st)
    for repo, w in wts:
        if w.exists():
            if repo == DEGREED:
                wipe_fe_output(w / VNEXT_REL)  # unlinks shared-bundle links without following them
            r = git(repo, "worktree", "remove", "--force", str(w))
            say(f"  removed worktree {w.relative_to(ROOT)}" if r.returncode == 0 else f"  warn: could not remove {w}: {r.stderr.strip()}")
        git(repo, "worktree", "prune")
    sd = Path(st["layers"]["dotnet"]["path"]).parent
    if sd.exists() and not any(sd.iterdir()):
        sd.rmdir()
    state_path(args.name).unlink(missing_ok=True)
    stack_overrides_path(args.name).unlink(missing_ok=True)
    for ext in ("fernet", "redispw"):  # legacy per-stack files
        (STATE_DIR / f"{args.name}.{ext}").unlink(missing_ok=True)
    say(f"removed stack '{args.name}' (logs kept in {st['logs']['dir']})")
    return 0


# --------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(prog="stack.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def layer_flags(p, defaults: bool):
        d = (lambda v: v) if defaults else (lambda v: None)
        p.add_argument("--dotnet", default=d("main"), metavar="REF", help="Degreed branch/ref" + (" (default main)" if defaults else ""))
        p.add_argument("--fe", default=d("shared"), metavar="REF|shared", help="fe-workspace: own build of REF, or `shared` primary bundle" + (" (default shared)" if defaults else ""))
        p.add_argument("--py", default=d("main"), metavar="REF", help="degreed-coach-builder branch/ref" + (" (default main)" if defaults else ""))
        p.add_argument("--new-branch", metavar="BRANCH", help="create this branch for the Degreed layer")
        p.add_argument("--fe-new-branch", metavar="BRANCH")
        p.add_argument("--py-new-branch", metavar="BRANCH")
        p.add_argument("--timeout", type=int, default=300, help="seconds to wait for .NET (default 300)")

    p = sub.add_parser("doctor", help="check prerequisites")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_doctor)

    p = sub.add_parser("docker", help="is the Docker engine running, which one this machine has, and how to start it (JSON)")
    p.set_defaults(fn=cmd_docker)

    p = sub.add_parser("up", help="create + start a full stack (every layer from main unless overridden)")
    p.add_argument("name")
    layer_flags(p, True)
    p.add_argument("--db", choices=sorted(SITE_FOR_DB), default="dev", help="shared remote DB: dev (Site=Local) or staging (Site=LocalStaging)")
    p.add_argument("--slot", type=int, help=f"force a slot 0..{MAX_SLOT} (dotnet 44300+10N, python 8000+10N)")
    p.add_argument("--no-py", action="store_true", help="do not run the Python layer (.NET keeps its default Python URL)")
    p.add_argument("--no-worker", action="store_true", help="run the Python API but not the LiveKit voice worker")
    p.add_argument("--py-env", metavar="FILE", help=f"python env file (default {DEFAULT_PY_ENV.relative_to(ROOT)})")
    p.add_argument("--py-url", help="use an EXISTING Python service instead of starting one (implies --no-py)")
    p.add_argument("--assistant-url", help="DGA URL for DGAssistantURL")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--skip-doctor", action="store_true")
    p.set_defaults(fn=cmd_up)

    p = sub.add_parser("set", help="switch layers (ref / FE mode / db) on an existing stack")
    p.add_argument("name")
    layer_flags(p, False)
    p.add_argument("--db", choices=sorted(SITE_FOR_DB))
    p.add_argument("--py-env", metavar="FILE", help="change the python env file (restarts the Python layer)")
    p.add_argument("--force", action="store_true", help="switch/remove even over uncommitted changes (discards them)")
    p.set_defaults(fn=cmd_set)

    for nm, h in (("ls", "table of stacks"), ):
        p = sub.add_parser(nm, help=h)
        p.add_argument("name", nargs="?")
        p.add_argument("--json", action="store_true")
        p.set_defaults(fn=cmd_ls)
    p = sub.add_parser("status", help="per-layer detail (ref, path, health)")
    p.add_argument("name", nargs="?")
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("logs", help="tail a stack log")
    p.add_argument("name")
    p.add_argument("layer", nargs="?", default="dotnet", choices=["dotnet", "py", "worker", "build-dotnet", "build-fe"])
    p.add_argument("-n", type=int, default=60)
    p.set_defaults(fn=cmd_logs)

    p = sub.add_parser("start", help="start a stopped stack (no ref changes)")
    p.add_argument("name")
    p.add_argument("--timeout", type=int, default=300)
    p.set_defaults(fn=cmd_start)

    p = sub.add_parser("restart", help="restart processes (default: all)")
    p.add_argument("name")
    p.add_argument("layer", nargs="*", choices=["dotnet", "py", "worker"])
    p.add_argument("--timeout", type=int, default=300)
    p.set_defaults(fn=cmd_restart)

    p = sub.add_parser("secrets", help="pull python secrets from Azure App Config (your az login) / show what is cached")
    p.add_argument("action", choices=["pull", "status"])
    p.add_argument("--db", choices=sorted(LABEL_FOR_DB))
    p.add_argument("--force", action="store_true", help="ignore the 24 h cache")
    p.set_defaults(fn=cmd_secrets)

    p = sub.add_parser("env", help="show / edit one stack's python environment (per-stack overrides)")
    p.add_argument("action", choices=["show", "set", "unset"])
    p.add_argument("name")
    p.add_argument("items", nargs="*", help="KEY=VALUE (set) or KEY (unset)")
    p.set_defaults(fn=cmd_env)

    p = sub.add_parser("venv", help="build the Python 3.11 venv for the LiveKit voice worker (outside the repos)")
    p.add_argument("target", choices=["realtime"])
    p.add_argument("name", nargs="?", help="build from this stack's requirements-realtime.txt (default: origin/main)")
    p.add_argument("--rebuild", action="store_true")
    p.set_defaults(fn=cmd_venv)

    p = sub.add_parser("redis", help="the shared Docker Redis Stack used by every local stack's Python layer")
    p.add_argument("action", choices=["up", "status", "down", "rm"])
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_redis)

    p = sub.add_parser("down", help="stop a stack's processes, keep worktrees")
    p.add_argument("name")
    p.set_defaults(fn=cmd_down)

    p = sub.add_parser("rm", help="stop and delete a stack and its worktrees")
    p.add_argument("name")
    p.add_argument("--force", action="store_true", help="discard uncommitted/unpushed work")
    p.set_defaults(fn=cmd_rm)

    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
