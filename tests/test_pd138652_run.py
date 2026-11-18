"""Flaws found by running /shipwright:ship on PD-138652 (a one-file Angular bug) on 2026-11-18.

- `task approve` refused a bug on its checklist without a plan review, though bug/SKILL.md says a bug has none; the run spent two plan-reviewers.
- `task plan-review` took any file and a verdict the run declared, so the gate proved nothing.
- The scope hook read `--reason "Add Content > Assessment"` as a write to a file named Assessment.
- `stack use` said "is not a clone" when no stack had been set up at all; the run took the dev server of `browser ready` for a stack.
- The run used bare `git stash` / `git stash pop` in a base copy, and renamed the item 3 loop's tests at item 11; the guide said nothing about either."""

import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402
import scope  # noqa: E402
import sw  # noqa: E402
from test_sw import _cli  # noqa: E402

PLUGIN = ROOT / "plugins" / "shipwright"


def _bug_task(tmp_path, key):
    _cli(tmp_path, "task", "init", key, "--kind", "bug", "--verify", "ui")
    env = dict(os.environ, SHIPWRIGHT_HOME=str(tmp_path / "home"))
    return env


def test_a_bug_on_its_checklist_is_approved_without_a_plan_review(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    cl.start("PD-9001", "bug", reopen=True)
    _bug_task(tmp_path, "PD-9001")
    r = _cli(tmp_path, "task", "approve", "--criteria", "AC1: the switch is disabled with no scored question", "--scope", "libs/*")
    assert r.returncode == 0, r.stderr
    (tmp_path / "plan.md").write_text("p")
    r = _cli(tmp_path, "task", "plan-review", "--file", "plan.md", "--verdict", "pass")
    assert r.returncode == 1 and "no plan review" in r.stderr                     # and it is not offered one


def test_a_feature_still_needs_its_plan_review(tmp_path):
    _cli(tmp_path, "task", "init", "PD-9002", "--kind", "feature", "--verify", "ui")
    r = _cli(tmp_path, "task", "approve", "--criteria", "AC1: x")
    assert r.returncode == 1 and "plan-reviewer" in r.stderr


def test_the_plan_review_must_agree_with_the_reviewers_own_report(tmp_path):
    plan, rev = tmp_path / "plan.md", tmp_path / "review.md"
    plan.write_text("the plan")
    with pytest.raises(ValueError, match="--review FILE"):
        sw.plan_review_record(plan, "pass", None)
    with pytest.raises(ValueError, match="not the plan itself"):
        sw.plan_review_record(plan, "pass", plan)
    rev.write_text("looks fine to me")
    with pytest.raises(ValueError, match="no `VERDICT"):
        sw.plan_review_record(plan, "pass", rev)
    rev.write_text("1. blocking: the file does not exist\nVERDICT: findings\n")
    with pytest.raises(ValueError, match="said VERDICT: findings"):
        sw.plan_review_record(plan, "pass", rev)
    with pytest.raises(ValueError, match="has not changed"):
        sw.plan_review_record(plan, "findings_addressed", rev)                    # the plan is older than the report
    later = time.time() + 5
    plan.write_text("the plan, fixed")
    os.utime(plan, (later, later))
    rec = sw.plan_review_record(plan, "findings_addressed", rev)
    assert rec["reviewer_said"] == "findings" and rec["review"] == str(rev) and len(rec["plan_sha256"]) == 64
    rev.write_text("**VERDICT: pass**\n")
    assert sw.plan_review_record(plan, "pass", rev)["reviewer_said"] == "pass"


def test_a_reviewer_that_failed_twice_is_recorded_as_not_reviewed_never_pass(tmp_path):
    plan = tmp_path / "plan.md"
    plan.write_text("p")
    with pytest.raises(ValueError, match="findings_addressed"):
        sw.plan_review_record(plan, "pass", None, "the reviewer returned nothing on two runs in a row")
    with pytest.raises(ValueError, match="a sentence"):
        sw.plan_review_record(plan, "findings_addressed", None, "failed")
    rec = sw.plan_review_record(plan, "findings_addressed", None, "the reviewer returned nothing on two runs in a row")
    assert rec["not_reviewed"].startswith("the reviewer")


@pytest.mark.parametrize("cmd", [
    'shipwright step done 3 --reason "Add Content > Assessment asks only for a URL"',
    "shipwright task default --text 'a < b and c > d'",
    'echo "x | y ; z & w"',
])
def test_quoted_text_is_not_a_redirect(cmd):
    assert scope.bash_write_paths(cmd) == []


@pytest.mark.parametrize("cmd,path", [
    ('echo hi > out.txt', "out.txt"),
    ('echo "a > b" >> notes.md', "notes.md"),
    ("sed -i 's/a>b/c/' src/f.ts", "src/f.ts"),
    ("npm test 2>&1 | tee log.txt", "log.txt"),
])
def test_real_redirects_are_still_seen(cmd, path):
    assert path in scope.bash_write_paths(cmd)


def test_a_redirect_inside_command_substitution_in_double_quotes_is_still_seen():
    assert any(p.startswith("y.ts") for p in scope.bash_write_paths('echo "$(cat x > y.ts)"'))


def test_stack_use_with_no_stack_set_up_says_so_and_how(tmp_path, monkeypatch):
    repos = tmp_path / "repos"
    (repos / "fe-workspace" / ".git").mkdir(parents=True)
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repos))
    monkeypatch.setenv("SHIPWRIGHT_STACK_ROOT", str(tmp_path / "stack"))
    m = sw.stack_not_set_up(tmp_path / "stack" / "fe-workspace", "fe-workspace")
    assert "no local stack is set up" in m and "is not a clone" not in m
    assert "ln -s %s %s" % (repos / "fe-workspace", tmp_path / "stack" / "fe-workspace") in m
    assert "clone Degreed, degreed-coach-builder" in m                            # what is missing is named, not guessed
    assert "browser ready` is not a stack" in m and "local-attempt" in m


def test_the_guide_covers_stash_and_an_unchanged_loop():
    assert "Never `git stash`" in (PLUGIN / "skills" / "bug" / "SKILL.md").read_text()
    item11 = next(i for i in json.loads((PLUGIN / "checklists" / "bug.json").read_text())["items"] if i["id"] == 11)
    assert "item 3's command unchanged" in item11["do"] and "never rename a test" in item11["do"]
    for f in ("skills/plan/SKILL.md", "agents/chief.md", "agents/plan-reviewer.md"):
        assert "--review" in (PLUGIN / f).read_text(), f
