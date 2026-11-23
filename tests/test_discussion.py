"""The triage brief finds the expected behaviour, the decision status and the questions by itself, and the check refuses an unfinished brief."""
import importlib.util
import os
import subprocess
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


GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull}


def clones(tmp_path, monkeypatch):
    """A Degreed clone whose origin/main has the procedure, and a local branch where the line moved (as in run 5 on PD-132025)."""
    def git(cwd, *a):
        subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, env={**os.environ, **GIT_ENV})
    seed = tmp_path / "seed"
    proc = seed / "trunk" / "Degreed.SqlDb" / "dbo" / "Stored Procedures"
    proc.mkdir(parents=True)
    (proc / "Organization_DeleteUser.sql").write_text("create procedure x\n" + "-- filler\n" * 615 + "/* aicoach / Maestro */\ndelete mf\n")
    git(seed, "init", "-q", "-b", "main")
    git(seed, "add", ".")
    git(seed, "commit", "-qm", "init")
    root = tmp_path / "repos"
    root.mkdir()
    git(tmp_path, "clone", "-q", str(seed), str(root / "Degreed"))
    wt = root / "Degreed"
    git(wt, "checkout", "-qb", "feature")
    f = wt / "trunk" / "Degreed.SqlDb" / "dbo" / "Stored Procedures" / "Organization_DeleteUser.sql"
    f.write_text("create procedure x\n" + "-- filler\n" * 600 + "/* aicoach / Maestro */\ndelete mf\n")   # on the branch the block sits at line 602
    git(wt, "commit", "-qam", "branch work")
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(root))
    return root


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


def test_the_check_refuses_an_unfinished_brief_and_accepts_a_filled_one(tmp_path, monkeypatch):
    clones(tmp_path, monkeypatch)
    m = load()
    md = m.render(ticket(), today=date(2026, 11, 16))
    assert "TODO" in md and "days ago" in md and m.check(md)
    filled, replied = [], False
    for line in md.splitlines():
        if line.startswith("### Q"):
            replied = False
        elif line.startswith("Later replies"):
            replied = True
        if line.startswith("Already answered"):
            line = "Already answered on the ticket: " + ("yes: Dee, 2026-11-05" if replied else "no")
        elif line.startswith("Answer from code:"):
            line = 'Answer from code: Stored Procedures/Organization_DeleteUser.sql:617 "/* aicoach / Maestro */"' 
        elif line.startswith("who decides") or line.startswith("my reading"):
            line = line.replace("TODO", "Cy decides; owner unknown")
        elif line == "TODO":
            line = "| same behaviour for every method | field | the UI deletes, the file keeps | Organization_DeleteUser.sql:617 | deviates |"
        elif line.startswith("between stakeholders") or line.startswith("none stated") or "derive it from the discussion" in line:
            line = "none found"
        filled.append(line)
    assert m.check("\n".join(filled)) == []


def test_an_answer_needs_a_file_line_or_a_reason_and_the_table_needs_a_row(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path))   # no clones here
    m = load()
    md = m.render(ticket())
    md = md.replace('Answer from code: TODO (path:line "the words on that line" as they are on origin/main, `cannot answer from code: what would settle it`, `same as Qn` for a repeat, or `not a code question: why` for a request or a nudge)', "Answer from code: it is probably fine")
    assert any("needs a file:line" in p for p in m.check(md))
    assert any("deviation table has no row" in p for p in m.check(md.replace("TODO", "x")))


def test_the_triage_and_bug_skills_require_the_brief_and_the_check():
    t = " ".join((PLUG.parent / "skills" / "triage" / "SKILL.md").read_text().split())
    b = " ".join((PLUG.parent / "skills" / "bug" / "SKILL.md").read_text().split())
    for need in ("2. **Read the discussion yourself", "shipwright triage brief KEY", "shipwright triage brief KEY --check", "A question the code or the ticket can answer is never left to the person", "15. **A bug that waits on a decision still ends complete", "never with 'shall I build it'"):
        assert need in t, need
    assert "shipwright triage brief KEY" in b and "shipwright triage brief KEY --check" in b


def test_a_later_answer_shows_under_its_question_and_no_cannot_ignore_it():
    """PD-132025: 'which team owns it?' was answered two days later by someone else; the brief must show that reply and the check must not take 'no'."""
    m = load()
    d = m.digest(ticket())
    owner_q = next(q for q in d["questions"] if q["kind"] == "ownership")
    assert [r["who"] for r in owner_q["replies"]] == ["Dee"]
    assert ("2026-11-05", "Dee", "ownership") in [(s["date"], s["who"], s["kind"]) for s in d["statements"]]
    assert not any(s["who"] == "Ann" and s["kind"] == "ownership" for s in d["statements"])   # asking who owns it is not saying who does
    assert d["status"] == "deferred"                                                           # an ownership statement is not a decision
    md = m.render(ticket())
    assert "Later replies that may answer it (read each):\n- 2026-11-05, Dee: Jordan confirmed it too: CE does not own this." in md
    block = md.split("Which team owns the purge?")[1].split("### ")[0]
    said = lambda s: md.replace(block, block.replace(block.split("Already answered on the ticket: ")[1].split("\n")[0], s))   # noqa: E731
    assert any("a later reply may answer it (Dee 2026-11-05)" in p for p in m.check(said("no: unconfirmed as of 2026-11-05 x")))   # names a date, not the reply
    assert any("a later reply may answer it" in p for p in m.check(said("no")))
    assert not any("later reply" in p for p in m.check(said("no: Dee only says CE does not own it, not who does")))
    assert not any("later reply" in p for p in m.check(said("yes: Dee, 2026-11-05 (not CE)")))


def test_a_behaviour_question_shows_replies_that_share_its_topic():
    m = load()
    t = {"key": "PD-2", "comments": [
        {"author": "Ann", "created": "2026-10-01", "text": "Are retained conversations deleted when the recovery window ends?"},
        {"author": "Bob", "created": "2026-10-02", "text": "Nudge: are retained conversations deleted when the recovery window ends?"},
        {"author": "Cy", "created": "2026-10-03", "text": "Retained conversations are never deleted: the recovery window job skips them."}]}
    q = m.digest(t)["questions"][0]
    assert [r["who"] for r in q["replies"]] == ["Cy"]


def test_a_code_answer_quotes_its_line_and_the_quote_holds_on_origin_main(tmp_path, monkeypatch):
    """Run 5 on PD-132025 cited Organization_DeleteUser.sql:664 from the person's feature branch; on origin/main that line said something else."""
    clones(tmp_path, monkeypatch)
    m = load()
    def problems(answer):
        md = "### Q1 [behaviour] (Ann, 2026-10-06): why?\nAlready answered on the ticket: no\nAnswer from code: %s\n\n## Deviation\n| expectation | verdict |\n|---|---|\n| x | deviates |\n## Conflicts\nnone found\n" % answer
        return m.check(md)
    assert problems('Stored Procedures/Organization_DeleteUser.sql:617 "/* aicoach / Maestro */"') == []
    assert problems('Organization_DeleteUser.sql:618 "delete mf"') == []                                  # a bare file name resolves too
    assert any("needs the words on that line in quotes" in p for p in problems("Organization_DeleteUser.sql:617"))
    branch = problems('Organization_DeleteUser.sql:602 "/* aicoach / Maestro */"')                         # true on the branch only
    assert any("on origin/main does not say" in p and "not on a branch" in p for p in branch)
    assert any("is not a file on origin/main" in p for p in problems('Nope.sql:3 "anything at all"'))


def test_without_clones_a_quote_is_still_required_but_not_checked(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path))
    m = load()
    md = "### Q1 [behaviour] (Ann, 2026-10-06): why?\nAlready answered on the ticket: no\nAnswer from code: %s\n\n## Deviation\n| expectation | verdict |\n|---|---|\n| x | deviates |\n## Conflicts\nnone found\n"
    assert m.check(md % 'Organization_DeleteUser.sql:617 "/* aicoach / Maestro */"') == []
    assert any("in quotes" in p for p in m.check(md % "Organization_DeleteUser.sql:617"))


def test_a_question_must_keep_its_labels_or_it_is_never_checked(tmp_path, monkeypatch):
    """Eval run 2026-11-17: the agent wrote the right answers but deleted 'Already answered on the ticket:' and 'Answer from code:',
    so the later-reply and quote checks found nothing to read and --check passed."""
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path))
    m = load()
    tail = "\n## Deviation\n| expectation | verdict |\n|---|---|\n| x | deviates |\n## Conflicts\nnone found\n"
    head = "### Q1 [ownership] (Ann, 2026-11-01): Which team owns it?\nLater replies that may answer it (read each):\n- 2026-11-03, Bob: we don't own it\n"
    bare = head + "yes: Bob, 2026-11-03\ncannot answer from code: no CODEOWNERS\n" + tail
    probs = m.check(bare)
    assert any("keep the line label(s) 'Already answered on the ticket:' and 'Answer from code:'" in p for p in probs), probs
    good = head + "Already answered on the ticket: yes: Bob, 2026-11-03\nAnswer from code: cannot answer from code: no CODEOWNERS\n" + tail
    assert m.check(good) == []
