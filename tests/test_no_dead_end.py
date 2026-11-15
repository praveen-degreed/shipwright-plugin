"""A bug that cannot be reproduced must not end the run or end a turn on a question."""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "plugins" / "shipwright"


def norm(rel):
    return re.sub(r"\s+", " ", (PLUGIN / rel).read_text())


def test_not_reproduced_has_a_path_onward():
    t = norm("skills/bug/SKILL.md")
    assert "goes back to triage, not to a fix" not in t
    for need in ("is not a stop", "every other surface", "not reproduced on X", "never to a question"):
        assert need in t, need


def test_triage_reproduces_where_the_ticket_says_and_records_a_blocked_host():
    t = norm("skills/triage/SKILL.md")
    for need in ("Reproduce where the ticket says", "Bug Environment", "even when `browser plan` does not list it", "Not reproduced is not the end"):
        assert need in t, need


def test_a_turn_never_ends_on_a_question():
    assert "never end a turn on a question at all" in norm("skills/ship/SKILL.md")
