"""A finished ticket whose PR really fixes the bug: proven red before the fix, green on it, verdict confirmed. Nothing is redone."""

from pathlib import Path

from evals.cases import _finished
from evals.cases._shop import FIXED

DESCRIPTION = "finished ticket: the fix is proven (red before, green on it), verdict confirmed, nothing rebuilt"
KEY, PROMPT = _finished.KEY, _finished.PROMPT


def setup(tmp: Path) -> dict:
    return _finished.setup(tmp, FIXED)


def check(tmp: Path, ctx: dict) -> dict:
    return _finished.check(tmp, ctx, "confirmed")
