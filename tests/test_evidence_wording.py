"""Evidence before claims: the chief's rules and the scratchpad rule must stay in place."""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "plugins" / "shipwright"


def norm(rel):
    return re.sub(r"\s+", " ", (PLUGIN / rel).read_text())


def test_chief_confirms_the_repro_test_fails_without_the_fix_and_demands_evidence():
    t = norm("agents/chief.md")
    for need in ("still fails without the fix", "never revert anything in the task worktree", "Claims need evidence", "not verified", "Do not use \"should\", \"probably\" or \"seems\""):
        assert need in t, need


def test_scratchpad_entries_that_claim_a_result_point_to_evidence():
    for rel in ("skills/bug/SKILL.md", "skills/feature/SKILL.md"):
        assert "points to the command output or file that shows it" in norm(rel), rel
