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


def test_a_turn_never_ends_on_a_question_after_the_round():
    assert "after the round, never end a turn on a question at all" in norm("skills/ship/SKILL.md")


def test_ship_and_bug_agree_when_the_change_itself_is_the_undecided_decision():
    """Five runs on PD-132025 stopped at checklist item 9 (bug skill) while ship said to build on the default: both now state the same exception."""
    s, b = norm("skills/ship/SKILL.md"), norm("skills/bug/SKILL.md")
    for need in ("One exception: the change itself is the undecided decision", "a default would be that decision, so nothing is built",
                 "shipwright step block N --ask CLASS --reason TEXT", "An ask-class question the change does not depend on still goes on its default"):
        assert need in s, need
    assert "never end a turn on a question at all" in s                     # the stop ends the run with its deliverable; it is not a question mid-run
    for need in ("an ask-class decision the fix itself depends on stops the flow with `step block --ask`", "the exception in `shipwright:ship`",
                 "an ask-class side question the fix does not depend on goes on its default"):
        assert need in b, need
