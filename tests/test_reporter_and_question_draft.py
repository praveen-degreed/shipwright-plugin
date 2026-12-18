"""PD-141456: the person to ask is the ticket's reporter (a field), not a name guessed from the description, and the question to them is drafted for the
person to review, never posted. The description said "Chris Whitchurch", Jira has two Whitchurchs, and the reporter was a third person."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "scripts"))
import journey  # noqa: E402
import redact  # noqa: E402
import sw  # noqa: E402
import ticket as tk  # noqa: E402

REPORTER = {"accountId": "712020:aaaa-1111", "displayName": "Yuriy Lebedev", "emailAddress": "yuriy@example.com"}
ISSUE = {"key": "PD-9", "fields": {
    "summary": "Auto-close", "description": "Ask Chris Whitchurch about the cutoff.", "issuetype": {"name": "Task"}, "status": {"name": "To Do"},
    "assignee": {"displayName": "Alex Other", "emailAddress": "alex@example.com"}, "reporter": REPORTER, "creator": dict(REPORTER)}}
COMMENTS = {"comments": [], "total": 0}
JOSH = ("Chris Whitchurch", "712020:bbbb-2222", "Josh Whitchurch")

GOOD = """[~accountid:712020:aaaa-1111] [~accountid:712020:bbbb-2222]

If a user has two sessions open, should the cutoff use the first start or the latest activity?

Why I am asking: the suggestion closes on the first start and misses a session that keeps going.

Example:
- 09:00 session A starts
- 09:30 session B starts and works until 12:00
- 10:05 A closes at the cutoff and B is cut off with it

Cost of the safe version: one extra field and about a day of work.

Options (reply with a number):
1. Use the latest activity (about a day)
2. Keep the first start (no work, B is cut off)
"""


def _start(tmp_path, issue=ISSUE):
    f = tmp_path / "issue.json"
    c = tmp_path / "c.json"
    f.write_text(json.dumps(issue))
    c.write_text(json.dumps(COMMENTS))
    assert sw.main(["sw", "triage", "start", "PD-9", "--issue", str(f), "--comments", str(c)]) == 0


def test_the_reporter_and_creator_are_saved_by_account_id(tmp_path):
    _start(tmp_path)
    t = tk.saved_ticket("PD-9")
    assert t["people"]["reporter"] == {"accountId": "712020:aaaa-1111", "displayName": "Yuriy Lebedev"}
    assert t["people"]["creator"]["accountId"] == "712020:aaaa-1111"
    assert "yuriy@example.com" not in json.dumps(t)
    assert tk.parse_ticket(ISSUE, {})["people"] == tk.ticket_from_mcp(ISSUE, COMMENTS)["people"]


def test_a_person_tagged_in_the_text_is_kept_by_account_id():
    raw = json.loads(json.dumps(ISSUE))
    raw["fields"]["description"] = {"type": "doc", "content": [{"type": "paragraph", "content": [
        {"type": "mention", "attrs": {"id": "712020:cccc-3333", "text": "@Chris Whitchurch"}}]}]}
    assert tk.parse_ticket(raw, {})["people"]["mentioned"] == [{"accountId": "712020:cccc-3333", "displayName": "Chris Whitchurch"}]


def test_account_ids_survive_redaction():
    assert redact.ticket({"people": {"reporter": {"accountId": "712020:aaaa-1111", "displayName": "Y"}}})["people"]["reporter"]["accountId"] == "712020:aaaa-1111"


def test_ask_open_shows_who_is_who_and_never_picks_from_the_prose(tmp_path):
    _start(tmp_path)
    head = journey.ask_open("PD-9")
    assert "reporter: Yuriy Lebedev (accountId 712020:aaaa-1111)" in head
    out = journey.ask_person("PD-9", *JOSH[:2], JOSH[2])
    assert 'the text names "Chris Whitchurch" = Jira user Josh Whitchurch' in out and "NOT the reporter Yuriy Lebedev" in out
    assert "Do not pick one from the prose" in out
    assert "NOT the reporter" in journey.ask_open("PD-9")


def test_an_old_saved_ticket_without_people_says_to_read_it_again(tmp_path):
    _start(tmp_path)
    p = Path(sw.home()) / "triage" / "pd-9" / "ticket.json"
    t = json.loads(p.read_text())
    t.pop("people")
    p.write_text(json.dumps(t))
    assert "re-run `shipwright triage start PD-9`" in journey.ask_open("PD-9")


def test_the_template_tags_the_reporter_and_the_named_person(tmp_path):
    _start(tmp_path)
    journey.ask_person("PD-9", *JOSH[:2], JOSH[2])
    tpl = journey.ask_draft("PD-9", template=True)
    assert "[~accountid:712020:aaaa-1111]" in tpl and "[~accountid:712020:bbbb-2222]" in tpl and "1." in tpl


def test_a_good_draft_is_saved_and_shown_not_posted(tmp_path):
    _start(tmp_path)
    journey.ask_person("PD-9", *JOSH[:2], JOSH[2])
    f = tmp_path / "d.md"
    f.write_text(GOOD)
    out = journey.ask_draft("PD-9", str(f))
    assert "NOT posted yet" in out and "post it with" in out and GOOD.strip() in out
    assert (Path(sw.home()) / "triage" / "pd-9" / "question-draft.md").read_text() == GOOD


@pytest.mark.parametrize("change,needle", [
    (lambda s: s.replace("[~accountid:712020:aaaa-1111] ", ""), "tag Yuriy Lebedev"),
    (lambda s: s.replace("[~accountid:712020:bbbb-2222]", ""), "tag Josh Whitchurch"),
    (lambda s: s.replace("latest activity?", "latest activity."), "the question comes first"),
    (lambda s: s.replace("09:00", "early").replace("09:30", "later").replace("10:05", "then").replace("12:00", "noon"), "timeline"),
    (lambda s: s.replace("Cost of the safe version", "Note"), "Cost"),
    (lambda s: s.split("Options")[0], "numbered options"),
    (lambda s: s + "\nSo this ticket is being dropped.\n1. ok\n2. fine\n", "dropped"),
    (lambda s: s.replace("Why I am asking: the suggestion", "Why I am asking: <what the ticket suggestion does not cover>"), "placeholder"),
])
def test_a_draft_missing_a_part_is_refused(tmp_path, change, needle):
    _start(tmp_path)
    journey.ask_person("PD-9", *JOSH[:2], JOSH[2])
    f = tmp_path / "d.md"
    f.write_text(change(GOOD))
    with pytest.raises(ValueError, match=needle):
        journey.ask_draft("PD-9", str(f))


def test_shipwright_has_no_jira_write_path():
    """The hard rule stays: drafting is a file and a printout. Nothing in the draft code calls a Jira, Confluence or Slack write."""
    src = (Path(journey.__file__)).read_text()
    for forbidden in ("addOrEditJiraIssueComment", "urllib", "requests", "jira issue comment"):
        assert forbidden not in src


def test_a_posted_comment_is_recorded_only_after_a_checked_draft(tmp_path):
    _start(tmp_path)
    journey.ask_person("PD-9", *JOSH[:2], JOSH[2])
    with pytest.raises(ValueError, match="no checked draft"):
        journey.ask_posted("PD-9", "634209")
    f = tmp_path / "d.md"
    f.write_text(GOOD)
    journey.ask_draft("PD-9", str(f))
    assert "634209 recorded" in journey.ask_posted("PD-9", "634209")
    assert journey.load_batch("PD-9")["asked"][0]["comment_id"] == "634209"
    with pytest.raises(ValueError, match="comment-id"):
        journey.ask_posted("PD-9", "")
    with pytest.raises(ValueError, match="already has a question comment"):
        journey.ask_posted("PD-9", "634211")
    assert "634211 recorded" in journey.ask_posted("PD-9", "634211", again=True)


def test_an_unattended_run_saves_the_draft_but_never_posts(tmp_path, monkeypatch):
    _start(tmp_path)
    journey.ask_person("PD-9", *JOSH[:2], JOSH[2])
    f = tmp_path / "d.md"
    f.write_text(GOOD)
    monkeypatch.setenv("SHIPWRIGHT_UNATTENDED", "1")
    assert "unattended" in journey.ask_draft("PD-9", str(f))
    assert (Path(sw.home()) / "triage" / "pd-9" / "question-draft.md").is_file()
    with pytest.raises(ValueError, match="unattended run does not post"):
        journey.ask_posted("PD-9", "634209")
