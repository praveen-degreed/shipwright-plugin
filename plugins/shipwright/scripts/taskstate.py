"""Task state shared by the CLI and the hooks. Stdlib only.

The state lives in `<worktree>/.shipwright/task.json`. Hooks read it; only `shipwright task` writes it, and gate results
are recorded from real exit codes, never from what a model claims."""

from __future__ import annotations

import fnmatch
import json
from pathlib import Path

FILE = Path(".shipwright") / "task.json"


def find_task(start) -> tuple:
    """Walk up from `start`; return (root, data) or (None, None)."""
    p = Path(start or ".").resolve()
    for d in [p, *p.parents]:
        f = d / FILE
        if f.is_file():
            try:
                return d, json.loads(f.read_text())
            except (OSError, ValueError):
                return None, None
    return None, None


def save(root: Path, data: dict) -> None:
    f = Path(root) / FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=2))


def new_task(key: str, kind: str, scope: list, gates: dict, ui: bool = False) -> dict:
    return {
        "ticket": key, "kind": kind, "status": "active", "scope": scope,
        "criteria": {"text": "", "approved_by": ""}, "required_gates": sorted(gates), "gate_cmds": gates,
        "gates": {}, "review": {}, "repro_test": "", "ui": ui, "evidence": [],
    }


def unmet(t: dict) -> list:
    """Reasons an active task may not be finished yet. Empty means done-able."""
    if t.get("status") != "active":
        return []
    out = []
    c = t.get("criteria") or {}
    if not (c.get("text") and c.get("approved_by")):
        out.append("the criteria have not been approved by a named person (shipwright task approve)")
    if t.get("kind") == "bug" and not t.get("repro_test"):
        out.append("a bug needs a failing test recorded first (shipwright task repro-test PATH)")
    for g in t.get("required_gates", []):
        r = (t.get("gates") or {}).get(g)
        if r is None:
            out.append("gate '%s' has not run (shipwright task gates)" % g)
        elif r.get("exit") != 0:
            out.append("gate '%s' failed (exit %s)" % (g, r.get("exit")))
    if t.get("ui") and not t.get("evidence"):
        out.append("a UI change needs browser evidence (shipwright task evidence PATH --note TEXT)")
    if (t.get("review") or {}).get("verdict") not in ("pass", "findings_addressed"):
        out.append("no independent review recorded (shipwright task review)")
    return out


def in_scope(rel: str, scope: list) -> bool:
    if not scope or rel.startswith(".shipwright/"):
        return True
    return any(fnmatch.fnmatch(rel, g) or rel.startswith(g.rstrip("*").rstrip("/") + "/") for g in scope)


TEST_PATH = ("test", "tests", "spec", "__tests__", ".spec.", ".test.", "_test.", "Tests/", ".Tests/")


def is_test_path(rel: str) -> bool:
    low = rel.lower()
    return any(m.lower() in low for m in TEST_PATH)


def phase_block(rel: str, t: dict):
    """The order of work, enforced: nothing is edited before the criteria are approved, and a bug's first edit is its failing test."""
    if rel.startswith(".shipwright/"):
        return None
    c = t.get("criteria") or {}
    if not (c.get("text") and c.get("approved_by")):
        return "plan phase: the criteria are not approved yet, so no files may be edited (shipwright task approve)"
    if t.get("kind") == "bug" and not t.get("repro_test") and not is_test_path(rel):
        return "bug: write and record the failing test first (shipwright task repro-test); only test files may be edited until then"
    return None
