#!/usr/bin/env python3
"""PreToolUse guard. Claude Code passes the tool call as JSON on stdin; this answers with a permission decision.

Silent when the call is fine. Blocks, with a reason the model sees, calls that must never run unattended:
secret files, `.git` internals, force pushes, pushes to protected branches, merging PRs, publishing packages,
destructive deletes and SQL drops. Pure stdlib so it runs anywhere the plugin is installed."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys

SECRET_PATH = re.compile(
    r"(^|/)(\.env(\.[\w.-]+)?|\.npmrc|\.pypirc|\.netrc|id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|credentials(\.json)?|"
    r"[\w.-]+\.(pem|key|pfx|p12|keystore))$",
    re.IGNORECASE,
)
GIT_INTERNALS = re.compile(r"(^|/)\.git(/|$)")
PROTECTED_BRANCH = r"(main|master|develop|release/[\w./-]+)"

APPROVE = re.compile(r"\bgh\s+pr\s+review\s+[^;&|]*--approve\b|\bgh\s+api\b[^;&|]*/reviews\b[^;&|]*\bAPPROVE\b")


def approval_allowed(command: str, cwd: str) -> bool:
    """An approving review is allowed only when the person named `approve-review` in their standing authorization (shipwright authorize set --actions approve-review) for this repo."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from standing import allows_review_approval
        m = re.search(r"(?:-R|--repo)[ =]+(?:[\w.-]+/)?([\w.-]+)", command) or re.search(r"repos/[\w.-]+/([\w.-]+)/pulls/", command)
        repo = m.group(1) if m else ""
        if not repo and cwd:
            url = subprocess.run(["git", "-C", cwd, "remote", "get-url", "origin"], capture_output=True, text=True, timeout=5).stdout.strip()
            repo = re.sub(r"\.git$", "", url.rstrip("/").rsplit("/", 1)[-1])
        return bool(repo) and allows_review_approval(repo)
    except Exception:
        return False   # any doubt keeps the guard on


BASH_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bgit\s+push\b[^;&|]*(\s--force\b|\s-f\b|\s--force-with-lease\b|\s\+\w)"), "force pushes are not allowed"),
    (
        re.compile(rf"\bgit\s+push\b[^;&|]*\s(origin\s+)?(HEAD:)?(refs/heads/)?{PROTECTED_BRANCH}(\s|$)"),
        "pushing to a protected branch is not allowed; push a new branch and open a draft PR",
    ),
    (re.compile(r"\bgh\s+pr\s+merge\b"), "merging is a human decision"),
    (re.compile(r"\bgh\s+pr\s+ready\b"), "marking ready or approving a PR is a human decision"),
    (APPROVE, "marking ready or approving a PR is a human decision"),
    (re.compile(r"\bgh\s+pr\s+(close|merge\b.*--auto)\b|\bgh\s+pr\s+merge\b"), "closing a PR or turning on auto-merge is a human decision"),
    (re.compile(r"\bgh\s+api\b[^;&|]*(/merge\b|auto_merge|--method\s+(DELETE|delete))|markPullRequestReadyForReview|enablePullRequestAutoMerge|mergePullRequest|closePullRequest"), "merging, closing, auto-merging or marking ready through the API is a human decision"),
    (re.compile(r"\b(npm|yarn|pnpm)\s+publish\b|\bdotnet\s+nuget\s+push\b|\btwine\s+upload\b"), "publishing packages is not allowed"),
    (re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?[a-zA-Z]*\s+(/|~|\$HOME|\.\.?)(\s|$|/\s)"), "recursive delete of a root, home or parent directory"),
    (re.compile(r"\bgit\s+reset\s+--hard\b[^;&|]*\b" + PROTECTED_BRANCH + r"\b"), "hard reset of a protected branch"),
    (re.compile(r"\bdrop\s+(database|table|schema)\b", re.IGNORECASE), "dropping database objects is not allowed"),
]

READERS = {"cat", "less", "more", "head", "tail", "cp", "mv", "scp", "rsync", "base64", "xxd", "strings", "grep", "rg", "curl", "sed", "awk"}
SEGMENTS = re.compile(r"\s*(?:&&|\|\||[;|&])\s*")


def reads_secret(command: str) -> bool:
    """Whether any piece of a (possibly chained) shell command reads or sends a secret file."""
    for segment in SEGMENTS.split(command):
        try:
            words = shlex.split(segment)
        except ValueError:
            words = segment.split()
        if not words or words[0].rsplit("/", 1)[-1] not in READERS:
            continue
        for w in words[1:]:
            if w.startswith("-"):
                continue
            target = w.split("@", 1)[-1] if w.startswith("@") else w
            if SECRET_PATH.search("/" + target.lstrip("/")):
                return True
    return False


def decide(event: dict) -> str | None:
    """A reason to block this tool call, or None to let it through."""
    tool = event.get("tool_name", "")
    args = event.get("tool_input") or {}
    if tool == "Bash":
        command = str(args.get("command", ""))
        for rx, why in BASH_RULES:
            if rx.search(command):
                if rx is APPROVE and approval_allowed(command, str(event.get("cwd") or "")):
                    continue
                return why
        if reads_secret(command):
            return "secret files must not be read or sent"
        return None
    path = str(args.get("file_path") or args.get("notebook_path") or args.get("path") or "")
    if not path:
        return None
    norm = path.replace("\\", "/")
    if SECRET_PATH.search(norm):
        return f"{norm} looks like a secret file"
    if tool != "Read" and GIT_INTERNALS.search(norm):
        return "git internals must not be edited"
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0  # not our input: never block on a parse problem
    why = decide(event)
    if why:
        json.dump(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": f"Shipwright guard: {why}.",
                }
            },
            sys.stdout,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
