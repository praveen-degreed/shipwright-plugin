"""The triage brief finds the expected behaviour, the decision status and the questions by itself, and the check refuses an unfinished brief."""
import importlib.util
import sys
from datetime import date
from pathlib import Path

PLUG = Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "scripts"


def load():
    sys.path.insert(0, str(PLUG))
    sp = importlib.util.spec_from_file_location("discussion", PLUG / "discussion.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def ticket():
    return {"key": "PD-1", "description": "Problem: removal differs by method.\n## Expected Behavior\nRetention is the same for every removal method and follows the org setting.\n## Actual Behavior\nThe UI deletes chats at once; the file keeps them.\n",
            "comments": [
                {"author": "Ann", "created": "2026-10-06", "text": "Should all three removal methods behave the same way? Could you please take a look?"},
                {"author": "Bob", "created": "2026-10-08", "text": "In my mind retention should align to the org setting and be independent of user removal."},
                {"author": "Cy", "created": "2026-10-14", "text": "Here is the proposal we are currently discussing:\n- removal does not delete chats\n- what happens to retained chats after the 90 days?"},
                {"author": "Cy", "created": "2026-10-28", "text": "We don't believe this issue requires an immediate fix. We want a holistic approach."},
                {"author": "Ann", "created": "2026-11-03", "text": "Should all three removal methods behave the same way? Which team owns the purge?"},
                {"author": "Dee", "created": "2026-11-05", "text": "Jordan confirmed it too: CE does not own this."}]}


def test_the_brief_finds_expected_status_and_questions():
    d = load().digest(ticket())
    assert "same for every removal method" in d["expected"] and "deletes chats at once" in d["actual"]
    assert d["status"] == "deferred" and d["last"]["who"] == "Cy" and d["last"]["date"] == "2026-10-28"   # a later 'confirmed' is not a decision
    kinds = {q["q"][:30]: q["kind"] for q in d["questions"]}
    assert len(d["questions"]) == 4   # the repeated question is merged
    assert list(kinds.values()).count("ownership") == 1 and list(kinds.values()).count("request") == 1


def test_the_check_refuses_an_unfinished_brief_and_accepts_a_filled_one():
    m = load()
    md = m.render(ticket(), today=date(2026, 11, 16))
    assert "TODO" in md and "days ago" in md and m.check(md)
    filled = []
    for line in md.splitlines():
        if line.startswith("Already answered"):
            line = "Already answered on the ticket: no"
        elif line.startswith("Answer from code:"):
            line = "Answer from code: Organization_DeleteUser.sql:617" 
        elif line.startswith("who decides") or line.startswith("my reading"):
            line = line.replace("TODO", "Cy decides; owner unknown")
        elif line == "TODO":
            line = "| same behaviour for every method | field | the UI deletes, the file keeps | Organization_DeleteUser.sql:617 | deviates |"
        elif line.startswith("between stakeholders") or line.startswith("none stated") or "derive it from the discussion" in line:
            line = "none found"
        filled.append(line)
    assert m.check("\n".join(filled)) == []


def test_an_answer_needs_a_file_line_or_a_reason_and_the_table_needs_a_row():
    m = load()
    md = m.render(ticket())
    md = md.replace("Answer from code: TODO (file:line, `cannot answer from code: what would settle it`, or `same as Qn` for a repeat, or `not a code question: why` for a request or a nudge)", "Answer from code: it is probably fine")
    assert any("needs a file:line" in p for p in m.check(md))
    assert any("deviation table has no row" in p for p in m.check(md.replace("TODO", "x")))


def test_the_triage_and_bug_skills_require_the_brief_and_the_check():
    t = " ".join((PLUG.parent / "skills" / "triage" / "SKILL.md").read_text().split())
    b = " ".join((PLUG.parent / "skills" / "bug" / "SKILL.md").read_text().split())
    for need in ("1a.", "shipwright triage brief KEY", "shipwright triage brief KEY --check", "A question the code or the ticket can answer is never left to the person", "9a.", "A bug that waits on a decision still ends complete", "never with 'shall I build it'"):
        assert need in t, need
    assert "shipwright triage brief KEY" in b and "shipwright triage brief KEY --check" in b
