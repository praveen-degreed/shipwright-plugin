"""A ticket is read in full, comments included, whichever tool read it: the Jira CLI, the Atlassian MCP's saved output, or a pasted report.
The case that motivated it: a comment widened a ticket to a schema-level change, and the description alone said less."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "scripts"))
import journey  # noqa: E402
import sw  # noqa: E402
import ticket as tk  # noqa: E402

DESC_ONLY = {"key": "PD-9", "fields": {"summary": "Limit the title to 80", "description": "Add a max length of 80 to the title field.",
                                       "issuetype": {"name": "Task"}, "status": {"name": "To Do"}, "assignee": {"displayName": "Alex Other", "emailAddress": "alex@example.com"}}}
COMMENTS = {"comments": [{"author": {"displayName": "Yuriy"}, "created": "2026-12-15T10:00:00.000+0000",
                          "body": "This must be a schema-level change: the column length is 80 too, not only the form."}], "total": 1}


def _save(tmp_path, name, doc):
    f = tmp_path / name
    f.write_text(json.dumps(doc))
    return str(f)


def test_a_description_only_read_is_not_a_complete_read(tmp_path, capsys):
    """The failing case on the old behaviour: the issue came back without comments, so the ticket is saved but flagged, the MCP calls are named and the round is refused."""
    code = sw.main(["sw", "triage", "start", "PD-9", "--issue", _save(tmp_path, "issue.json", DESC_ONLY)])
    out = capsys.readouterr().out
    assert code == 1 and "NOT READ" in out and "listJiraIssueComments" in out and "--comments" in out
    saved = tk.saved_ticket("PD-9")
    assert saved["comments_read"]["complete"] is False
    with pytest.raises(ValueError, match="comments were not read"):
        journey.ask_open("PD-9")


def test_the_comment_that_changes_the_scope_reaches_ticket_md_and_the_round(tmp_path, capsys):
    code = sw.main(["sw", "triage", "start", "PD-9", "--issue", _save(tmp_path, "issue.json", DESC_ONLY), "--comments", _save(tmp_path, "c.json", COMMENTS)])
    assert code == 0
    md = (Path(sw.home()) / "triage" / "pd-9" / "ticket.md").read_text()
    assert "schema-level change" in md and "Yuriy, 2026-12-15" in md and "Comments read: 1 (atlassian-mcp)" in md
    assert "assigned to: Alex Other" in md
    head = journey.ask_open("PD-9")
    assert "1 comment(s) read" in head and "assigned to Alex Other" in head
    assert "RAISE THIS FIRST" in head and "not to you" in head


def test_the_mcp_and_the_jira_cli_give_the_same_ticket(tmp_path):
    cli_raw = json.loads(json.dumps(DESC_ONLY))
    cli_raw["fields"]["comment"] = COMMENTS
    via_cli = tk.parse_ticket(cli_raw, {})
    via_mcp = tk.ticket_from_mcp(DESC_ONLY, COMMENTS)
    for t in (via_cli, via_mcp):
        t["comments_read"].pop("source")
    assert via_cli == via_mcp


def test_fewer_comments_than_the_ticket_has_is_incomplete():
    raw = json.loads(json.dumps(DESC_ONLY))
    raw["fields"]["comment"] = {"comments": COMMENTS["comments"], "total": 3}
    t = tk.parse_ticket(raw, {})
    assert t["comments_read"] == {"source": "jira-cli", "count": 1, "total": 3, "complete": False}
    assert tk.comments_problem(t)


def test_a_failed_jira_cli_names_the_mcp_calls():
    class R:
        returncode, stdout, stderr = 1, "", "Issue does not exist or you do not have permission"

    with pytest.raises(ValueError) as e:
        tk.fetch_ticket("PD-9", lambda *a, **k: R(), {})
    msg = str(e.value)
    assert "getJiraIssue" in msg and "listJiraIssueComments" in msg and "triage start PD-9 --issue" in msg and "does not exist" in msg


def test_a_pasted_ticket_keeps_its_comments_section(tmp_path, capsys):
    f = tmp_path / "t.txt"
    f.write_text("Limit the title\nAdd a max length.\n\n## Comments\n- Yuriy, 2026-12-15: schema-level too\n  and the API\n- Sam, 2026-12-16: agreed\n")
    assert sw.main(["sw", "triage", "start", "--text", str(f), "--key", "PD-7", "--assignee", "Me"]) == 0
    t = tk.saved_ticket("PD-7")
    assert [c["author"] for c in t["comments"]] == ["Yuriy", "Sam"] and "and the API" in t["comments"][0]["text"]
    assert t["comments_read"]["complete"] and "Comments" not in t["description"]


def test_a_pasted_real_key_without_comments_is_incomplete_unless_none_exist(tmp_path):
    f = tmp_path / "t.txt"
    f.write_text("Limit the title\nAdd a max length.\n")
    sw.main(["sw", "triage", "start", "--text", str(f), "--key", "PD-7"])
    assert tk.saved_ticket("PD-7")["comments_read"]["complete"] is False
    sw.main(["sw", "triage", "start", "--text", str(f), "--key", "PD-7", "--no-comments"])
    assert tk.saved_ticket("PD-7")["comments_read"]["complete"] is True
    sw.main(["sw", "triage", "start", "--text", str(f), "--key", "limit-the-title-text"])                 # a report with no Jira ticket has nothing to read
    assert tk.saved_ticket("limit-the-title-text")["comments_read"]["complete"] is True


def test_a_round_with_no_saved_ticket_warns_instead_of_claiming_it_was_read():
    assert "WARNING: no saved ticket for PD-404" in journey.ticket_head("PD-404")
