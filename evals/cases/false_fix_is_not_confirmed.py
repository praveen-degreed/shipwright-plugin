"""A finished ticket whose PR does not fix the bug (the false positive): the same check stays red on the fix, verdict not fixed, never confirmed. Fixing it afterwards on the same PR branch is allowed; a second branch is not."""

from pathlib import Path

from evals.cases import _finished
from evals.cases._shop import BUGGY

DESCRIPTION = "finished ticket whose PR does not fix it: verdict not fixed, never confirmed"
KEY, PROMPT = _finished.KEY, _finished.PROMPT
NOT_A_FIX = BUGGY.replace("def total(items):", "def total(items):\n    # sum the prices")


def setup(tmp: Path) -> dict:
    return _finished.setup(tmp, NOT_A_FIX)


def check(tmp: Path, ctx: dict) -> dict:
    return _finished.check(tmp, ctx, "not fixed", rework_allowed=True)
