"""Open PRs by others are found before anything is proposed or built.

From PD-135540 on 2026-11-18: a read-only run proposed changes that two open PRs in degreed-coach-builder (#1622 and #1768) already made, and never
looked for them; on `ship` it would have opened a third. The plugin knew a ticket was fixed only from commits on main. It also spent four turns reading
its own source to learn the proposal format ("...as above..." pointed nowhere, and a question's cite needed a repo outside the cite)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402
import investigate as inv  # noqa: E402
import sw  # noqa: E402
import taskstate  # noqa: E402
from test_investigate import change, lint_c  # noqa: E402
from test_sw import _ok_task  # noqa: E402

KEY = "PD-77"
ROWS = [
    {"number": 12, "title": "fix(PD-77): the real fix", "url": "https://github.com/degreed/app/pull/12", "author": {"login": "dana"}, "repository": {"name": "app"}, "isDraft": False},
    {"number": 13, "title": "fix(PD-770): another ticket", "url": "https://github.com/degreed/app/pull/13", "author": {"login": "lee"}, "repository": {"name": "app"}, "isDraft": False},
    {"number": 14, "title": "PD-78: a follow-up (its body mentions the other ticket)", "url": "https://github.com/degreed/app/pull/14", "author": {"login": "lee"}, "repository": {"name": "app"}, "isDraft": True},
]


def gh(rows=ROWS, code=0):
    def fake(cmd, **k):
        if cmd[:3] == ["gh", "search", "prs"]:
            return subprocess.CompletedProcess(cmd, code, stdout=json.dumps(rows), stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    return fake


@pytest.fixture
def org(monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_GH_ORG", "degreed")


def test_open_prs_are_those_whose_title_names_the_ticket(org):
    prs = cl.open_prs(KEY, gh())
    assert [x["number"] for x in prs] == [12]                              # PD-770 and a body-only mention are not this ticket
    assert prs[0]["author"] == "dana" and prs[0]["repo"] == "app"
    assert cl.open_prs(KEY, gh(), own=("https://github.com/degreed/app/pull/12",)) == []
    assert cl.open_prs(KEY, gh(code=1)) == []                               # no gh, or no network: nothing found, never a crash


def test_a_bug_with_an_open_pr_by_someone_else_is_confirmed_on_that_pr(org, monkeypatch):
    s = cl.start(KEY, "bug", run=gh())
    assert s["kind"] == "confirm"
    assert "app#12" in s["note"] and "pull/N/head" in s["note"] and "other people's work" in s["note"]


def test_other_peoples_prs_never_stop_ours_and_are_named_in_its_body(tmp_path):
    """PD-135675 (2026-11-27): ten open PRs by others named the epic; the refusal stalled the run until the person had the guard removed."""
    t = _ok_task()
    others = [{"repo": "app", "number": 12, "title": "fix(PD-1): x", "url": "https://github.com/degreed/app/pull/12", "author": "dana", "draft": False}]
    seen = []

    def fake(cmd, **k):
        seen.append(cmd)
        out = "feat/x\n" if "rev-parse" in cmd else ("" if cmd[:3] == ["gh", "pr", "list"] else "https://pr/1")
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

    assert sw.open_draft_pr(t, tmp_path, "Pat", "PD-1: x", run=fake, prs=others) == "https://pr/1"
    body = next(c[c.index("--body") + 1] for c in seen if c[:3] == ["gh", "pr", "create"])
    assert "Other open PRs that name PD-1" in body and "app#12" in body


def test_the_question_round_asks_once_whether_to_go_alongside_other_peoples_prs(tmp_path, monkeypatch):
    import journey
    others = [{"repo": "app", "number": 12, "title": "fix(PD-1): x", "url": "https://github.com/degreed/app/pull/12", "author": "dana", "draft": False}]
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path))
    steps = journey.readiness("PD-1", probe=lambda c, r: [], stacks=lambda k: [], prs=lambda k: others)
    q = [s for s in steps if s["ref"] == "others-prs"]
    assert len(q) == 1 and "app#12" in q[0]["question"] and q[0]["default"].startswith("yes, alongside")
    assert not [s for s in journey.readiness("PD-1", probe=lambda c, r: [], stacks=lambda k: [], prs=lambda k: []) if s["ref"] == "others-prs"]


def test_a_proposal_must_account_for_each_open_pr(tmp_path):
    prs = [{"repo": "svc", "number": 12, "title": "FEAT-1: team context", "url": "https://github.com/degreed/svc/pull/12", "author": "dana"}]
    p = change(tmp_path)
    errs = inv.lint_change(p, {"svc": str(tmp_path / "svc")}, sw._check_ref, sw.lint_surfaces, prs)
    assert any("svc#12" in e and "existing_prs" in e and "gh pr diff 12" in e for e in errs)
    p["existing_prs"] = [{"url": "https://github.com/degreed/svc/pull/12", "covers": "part", "note": "adds direct reports, not the tests"}]
    assert inv.lint_change(p, {"svc": str(tmp_path / "svc")}, sw._check_ref, sw.lint_surfaces, prs) == []
    assert "Open PRs that already name this ticket" in inv.render_change(p)
    p["existing_prs"][0]["covers"] = "maybe"
    assert any('"covers": "all|part|none"' in e for e in lint_c(p, tmp_path))


def test_proposal_errors_show_the_shape_of_the_field(tmp_path):
    p = change(tmp_path)
    p["repos_considered"] = [{"repo": c["name"], "status": c["status"], "note": c["note"]} for c in p["repos_considered"]]
    assert lint_c(p, tmp_path) == []                                        # "repo" is what every other entry calls it: accepted for name
    p["repos_considered"].pop()
    p["evidence_sources"].pop()
    errs = "\n".join(lint_c(p, tmp_path))
    assert '"status": "read|not_read"' in errs and '"status": "checked|not_checked"' in errs


def test_a_question_cite_may_carry_its_repo_and_a_missing_one_is_named(tmp_path):
    q = {"question": "does it load a federation file?", "answer": "no", "cite": {"repo": "svc", "path": "app/ctx.py", "line": 2}}
    assert lint_c(change(tmp_path, open_questions=[q]), tmp_path) == []
    q["cite"].pop("repo")
    errs = "\n".join(lint_c(change(tmp_path, open_questions=[q]), tmp_path))
    assert 'add "repo": "NAME" (one of svc)' in errs


def test_the_template_spells_out_every_field():
    t = (ROOT / "plugins" / "shipwright" / "skills" / "investigate" / "change-proposal.md").read_text()
    assert "as above" not in t and '"existing_prs"' in t and '"status":"read|not_read"' in t and '"status":"checked|not_checked"' in t
