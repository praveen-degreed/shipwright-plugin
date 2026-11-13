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


REDIRECT = re.compile(r"(?:^|[\s;&|])\d*>>?\s*([^\s;&|<>]+)")
TEE = re.compile(r"\btee\s+(?:-[a-z]+\s+)*([^\s;&|<>]+)")
SED_I = re.compile(r"\bsed\s+(?:-[A-Za-z]*i[A-Za-z]*\S*\s+)(?:-e\s+)?(?:'[^']*'|\"[^\"]*\"|\S+)\s+([^\s;&|<>]+)")


def bash_write_paths(command: str) -> list:
    """Files a shell command writes with a redirect, tee or sed -i: the same edit as the Write tool, only harder to see."""
    found = REDIRECT.findall(command) + TEE.findall(command) + SED_I.findall(command)
    out = []
    for p in found:
        try:
            p = shlex.split(p)[0]
        except (ValueError, IndexError):
            pass
        if p and not p.startswith("&") and p != "/dev/null" and not p.startswith("/dev/"):
            out.append(p)
    return out


def decide(event: dict):
    ti = event.get("tool_input") or {}
    cwd = event.get("cwd") or os.getcwd()
    if event.get("tool_name") == "Bash":
        for target in bash_write_paths(str(ti.get("command", ""))):
            full = os.path.expanduser(target)
            full = full if os.path.isabs(full) else os.path.join(cwd, full)
            out = decide({"tool_name": "Write", "tool_input": {"file_path": full}, "cwd": cwd, "_bash": True})
            if out:
                return out
        return None
    path = ti.get("file_path") or ti.get("notebook_path")
    if not path:
        return None
    try:
        root, t = taskstate.find_task(cwd)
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
