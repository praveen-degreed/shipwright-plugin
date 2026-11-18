#!/usr/bin/env python3
"""shipwright doctor: is this machine ready to run Shipwright? Read-only; it never prints a token or a password (a secret is reported only as "set" or "not set").

    shipwright doctor [--json] [--mark-ready]      each check is ok, warn (a workflow is limited) or MISSING (the plugin cannot work); exit 1 only when a required one is missing; --mark-ready records ~/.shipwright/.setup-done when nothing required is missing (the setup skill's last step; it stops the first-run hint at session start)

Standard library only."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

KNOWN_REPOS = ("fe-workspace", "Degreed", "degreed-coach-builder", "degreed-assistant")


def _out(cmd, run=subprocess.run, timeout=20):
    try:
        r = run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or r.stderr or "").strip()
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def checks(env=None, which=shutil.which, run=subprocess.run, py=None) -> list:
    """(name, level, state, detail, fix): level is required or optional; state is ok, warn or missing."""
    env = os.environ if env is None else env
    py = py or sys.version_info[:3]
    out = []

    def add(name, level, ok, detail, fix=""):
        out.append({"name": name, "level": level, "state": "ok" if ok else ("missing" if level == "required" else "warn"), "detail": detail, "fix": "" if ok else fix})

    add("python 3.9+", "required", tuple(py) >= (3, 9), "%d.%d.%d" % tuple(py), "install Python 3.9 or newer")
    add("git", "required", bool(which("git")), which("git") or "not found", "install git")
    gh = bool(which("gh"))
    code = _out(["gh", "auth", "status"], run)[0] if gh else 127
    add("gh logged in", "required", gh and code == 0, "logged in" if gh and code == 0 else ("installed, not logged in" if gh else "not found"), "install gh, then `gh auth login`")
    add("claude CLI", "optional", bool(which("claude")), which("claude") or "not found (the plugin runs inside it; only needed to validate and test the plugin)", "install Claude Code")
    jira = bool(which("jira"))
    add("jira CLI", "optional", jira, which("jira") or "not found (tickets can be pasted instead)", "install the Jira CLI and log in")
    add("JIRA_API_TOKEN", "optional", bool(env.get("JIRA_API_TOKEN")), "set" if env.get("JIRA_API_TOKEN") else "not set", "export JIRA_API_TOKEN in your shell profile")
    add("playwright-cli", "optional", bool(which("playwright-cli")), which("playwright-cli") or "not found (browser checks are recorded unverified)", "npm i -g @playwright/cli")
    add("node and npm", "optional", bool(which("node")) and bool(which("npm")), "found" if which("node") and which("npm") else "not found (needed for fe-workspace)", "install Node (fnm or nvm)")
    add("dotnet 8", "optional", bool(which("dotnet")), which("dotnet") or "not found (needed to build Degreed; try ~/.dotnet)", "install the .NET 8 SDK")
    add("uv or python venv", "optional", bool(which("uv")), which("uv") or "not found (Python repos use their own venv; uv runs this plugin's tests)", "brew install uv")
    add("docker or colima", "optional", bool(which("docker")) or bool(which("colima")), "found" if which("docker") or which("colima") else "not found (the local stack needs it)", "install colima and docker")
    add("pwsh", "optional", bool(which("pwsh")), which("pwsh") or "not found (the local stack needs it)", "brew install powershell")
    add("az", "optional", bool(which("az")), which("az") or "not found (the local stack reads Azure App Config)", "install the Azure CLI and `az login`")
    base = Path(env.get("SHIPWRIGHT_REPOS_ROOT") or Path.home() / "Degreed")
    found = [r for r in KNOWN_REPOS if (base / r / ".git").exists()]
    add("repo clones", "required", bool(found), "%d of %d under %s: %s" % (len(found), len(KNOWN_REPOS), base, ", ".join(found) or "none"), "clone the repos under %s (SHIPWRIGHT_REPOS_ROOT)" % base)
    home = Path(env.get("SHIPWRIGHT_HOME") or Path.home() / ".shipwright")
    try:
        home.mkdir(parents=True, exist_ok=True)
        probe = home / ".doctor-probe"
        probe.write_text("ok")
        probe.unlink()
        writable = True
    except OSError:
        writable = False
    add("SHIPWRIGHT_HOME writable", "required", writable, str(home), "make %s writable" % home)
    return out


def render(rows: list) -> str:
    mark = {"ok": "ok     ", "warn": "warn   ", "missing": "MISSING"}
    lines = ["%s %-26s %s%s" % (mark[r["state"]], r["name"], r["detail"], ("   -> " + r["fix"]) if r["fix"] else "") for r in rows]
    miss = [r["name"] for r in rows if r["state"] == "missing"]
    warn = [r["name"] for r in rows if r["state"] == "warn"]
    lines.append("")
    lines.append("READY" + (" (%d optional item(s) limit some workflows)" % len(warn) if warn else "") if not miss else "NOT READY: %s" % ", ".join(miss))
    return "\n".join(lines)


def main(a: list) -> int:
    rows = checks()
    print(json.dumps(rows) if "--json" in a else render(rows))
    bad = any(r["state"] == "missing" for r in rows)
    if "--mark-ready" in a and not bad:
        home = Path(os.environ.get("SHIPWRIGHT_HOME") or Path.home() / ".shipwright")
        try:
            home.mkdir(parents=True, exist_ok=True)
            (home / ".setup-done").write_text("ok\n")
        except OSError:
            pass
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
