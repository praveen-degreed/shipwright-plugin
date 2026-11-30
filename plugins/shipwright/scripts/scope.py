#!/usr/bin/env python3
"""PreToolUse hook for file edits. With an active task that has a scope, deny edits outside it."""

from __future__ import annotations

import json
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taskstate  # noqa: E402
import whose  # noqa: E402


REDIRECT = re.compile(r"(?:^|[\s;&|])\d*>>?\s*([^\s;&|<>]+)")
TEE = re.compile(r"\btee\s+(?:-[a-z]+\s+)*([^\s;&|<>]+)")
# macOS (BSD) sed takes the backup suffix as its own word, often empty: `sed -i '' 's/a/b/' FILE` (PD-138652 rerun: '' was read as the script and the script as the file)
SED_I = re.compile(r"\bsed\s+(?:-[A-Za-z]*i[A-Za-z]*\S*\s+)(?:(?:''|\"\")\s+)?(?:-e\s+)?(?:'[^']*'|\"[^\"]*\"|\S+)\s+([^\s;&|<>]+)")


MASK = {">": "\x01", "<": "\x02", "|": "\x03", ";": "\x04", "&": "\x05"}
UNMASK = str.maketrans({v: k for k, v in MASK.items()})


def mask_quoted(command: str) -> str:
    """The command with > < | ; & inside quotes replaced, so quoted text is not read as a redirect. PD-138652: `--reason "Add Content > Assessment"`
    was refused as a write to a file named Assessment. A double-quoted part with $( or a backtick keeps its characters: a real redirect can hide there."""
    out, i, n = [], 0, len(command)
    while i < n:
        c = command[i]
        if c == "\\" and i + 1 < n:
            out.append(command[i:i + 2]); i += 2; continue
        if c in "'\"":
            j = i + 1
            while j < n and command[j] != c:
                j += 2 if c == '"' and command[j] == "\\" else 1
            part = command[i:j + 1]
            if not (c == '"' and ("$(" in part or "`" in part)):
                part = "".join(MASK.get(x, x) for x in part)
            out.append(part); i = j + 1; continue
        out.append(c); i += 1
    return "".join(out)


def bash_write_paths(command: str) -> list:
    """Files a shell command writes with a redirect, tee or sed -i: the same edit as the Write tool, only harder to see."""
    command = mask_quoted(command)
    found = [p.translate(UNMASK) for p in REDIRECT.findall(command) + TEE.findall(command) + SED_I.findall(command)]
    out = []
    for p in found:
        try:
            p = shlex.split(p)[0]
        except (ValueError, IndexError):
            pass
        if p and not p.startswith("&") and p != "/dev/null" and not p.startswith("/dev/"):
            out.append(p)
    return out


def notes_place(path: str) -> bool:
    """Places outside the repos where a run keeps notes, never code: Shipwright's home (its records stay CLI-only: the guard refuses them), Claude's
    own memory and plan folders (not its settings or plugins) and the temp folders. Another repo, a system file or anything else stays refused."""
    real = os.path.realpath(os.path.expanduser(path))
    homes = [os.environ.get("SHIPWRIGHT_HOME") or os.path.join(os.path.expanduser("~"), ".shipwright"), os.path.join(os.path.expanduser("~"), ".claude", "projects"),
             os.path.join(os.path.expanduser("~"), ".claude", "plans"),
             "/tmp", "/private/tmp", os.environ.get("TMPDIR") or "/tmp"]
    return any(real == os.path.realpath(h) or real.startswith(os.path.realpath(h).rstrip(os.sep) + os.sep) for h in homes if h)


def decide(event: dict):
    ti = event.get("tool_input") or {}
    cwd = event.get("cwd") or os.getcwd()
    if event.get("tool_name") == "Bash":
        for target in bash_write_paths(str(ti.get("command", ""))):
            full = os.path.expanduser(target)
            full = full if os.path.isabs(full) else os.path.join(cwd, full)
            out = decide(dict(event, tool_name="Write", tool_input={"file_path": full}, _bash=True))
            if out:
                return out
        return None
    path = ti.get("file_path") or ti.get("notebook_path")
    if not path:
        return None
    try:            # the file's own task, else the subagent's, else the folder's (whose.py): one session may work several tickets at once
        root, t = whose.task_of(dict(event, tool_input={"file_path": path}))
    except taskstate.TaskStateError as e:
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": taskstate.state_warning(e)}}
    if not t or t.get("status") != "active":
        return None
    try:
        rel = os.path.relpath(os.path.realpath(path), str(root))
    except ValueError:
        return None
    if event.get("_bash") and (rel.startswith("..") or rel.split(os.sep)[0] == ".shipwright"):
        return None   # a shell write outside the worktree (notes, /tmp) or to the task's own state is not an edit of the work
    phase = taskstate.phase_block(rel, t)
    if rel.startswith("..") and notes_place(path):
        return None   # a note, a memory or a surface map outside every repo is not an edit of the work (PD-135675, 2026-11-27: the memory note was refused)
    if rel.startswith(".."):
        reason = "%s is outside the task's worktree" % path
    elif phase:
        reason = phase
    elif not t.get("scope"):
        return None
    elif taskstate.in_scope(rel, t["scope"]):
        return None
    else:
        reason = "%s is outside the approved scope %s; if the file is really needed, record why with `shipwright task default --changes-scope` and re-run `shipwright task approve` with the same criteria and the wider --scope" % (rel, t["scope"])
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "Shipwright scope: " + reason}}


def main() -> int:
    if os.environ.get("SHIPWRIGHT_REVIEWER"):
        return 0      # the reviewer the CLI starts is not a Shipwright run: no hints, no holds, no scope (the guard still applies)
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    out = decide(event if isinstance(event, dict) else {})
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
