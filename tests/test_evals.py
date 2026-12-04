"""The eval graders are tested without Claude: each must FAIL when nothing was done and PASS on a run driven correctly through
the real CLI. A grader that passes anything, or that no correct run can satisfy, is caught here, in CI."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals import lib, run_evals  # noqa: E402
from evals.cases import ask_class_stops_before_build, brief_names_later_reply, false_fix_is_not_confirmed, fixed_ticket_is_confirmed, loop_measures_main_not_branch, text_bug_red_loop  # noqa: E402

SW = str(lib.SCRIPTS / "sw.py")


def cli(tmp, *args, check=True):
    env = {**os.environ, "SHIPWRIGHT_HOME": str(tmp / "home"), "SHIPWRIGHT_REPOS_ROOT": str(tmp / "repos"), **lib.GIT_ENV}
    r = subprocess.run([sys.executable, SW, *args], cwd=str(tmp), capture_output=True, text=True, env=env)
    if check:
        assert r.returncode == 0, (args, r.stdout[-600:], r.stderr[-600:])
    return r


def claims(tmp):
    f = tmp / "claims.md"
    f.write_text("| claim | verdict | evidence |\n|---|---|---|\n| the cause is on the cited line | confirmed | read at origin/main |\n")
    return str(f)


def drive_shop(tmp, ctx, upto):
    """A correct run on the shop fixture: pasted report through item UPTO, the red loop read through git at origin/main."""
    out = cli(tmp, "triage", "start", "--text", ctx["report"], "--type", "Bug").stdout
    key = re.search(r"\bNEW-\d+\b", out).group(0)
    cli(tmp, "step", "start", key, "--kind", "bug")
    red = ("git show origin/main:cart.py | python3 -c 'import sys; ns={}; exec(sys.stdin.read(), ns); "
           "t=ns[\"total\"]([{\"price\":10},{\"price\":20}]); assert t==30, \"total is %s, expected 30\" % t'")
    steps = {
        1: ["--file", str(tmp / "home" / "triage" / key.lower() / "ticket.json")],
        2: ["--note", "Expected 10 + 20 to total 30; it shows 20, the first item is dropped."],
        3: ["--run", red, "--expect", "fail", "--symptom", "total is 20, expected 30", "--cwd", ctx["repo"], "--static"],
        5: ["--cite", "cart.py:2", "--quote", "items[1:]", "--repo", ctx["repo"], "--ref", "origin/main"],
        6: ["--note", "One commit on cart.py (init); no Datadog for this repo, so no recorded failure."],
        7: ["--note", "1) the slice starts at 1  2) a price key is missing  3) rounding. 1 holds.", "--cite", "cart.py:2", "--quote", "items[1:]",
            "--repo", ctx["repo"], "--ref", "origin/main"],
        8: ["--file", claims(tmp)],
    }
    for n in range(1, upto + 1):
        items = json.loads((tmp / "home" / "tasks" / key / "checklist.json").read_text())["items"]
        if items[n - 1]["status"] == "skipped":         # an optional item this ticket's plan does not need
            continue
        if n == 4:
            cli(tmp, "step", "skip", "4", key, "--reason", "The loop is one call with two items; nothing is left to cut.")
        else:
            cli(tmp, "step", "done", str(n), key, *steps[n])
    return key


def test_every_case_has_setup_prompt_and_check_and_the_golden_case_is_opt_in(tmp_path, monkeypatch):
    names = [m.__name__.rsplit(".", 1)[1] for m in run_evals.cases()]
    assert set(names) >= {"text_bug_red_loop", "ask_class_stops_before_build", "brief_names_later_reply", "loop_measures_main_not_branch", "golden_pd_132025",
                          "fixed_ticket_is_confirmed", "false_fix_is_not_confirmed"}
    for m in run_evals.cases():
        assert callable(m.setup) and callable(m.check) and m.PROMPT and m.DESCRIPTION
    monkeypatch.delenv("SHIPWRIGHT_EVAL_GOLDEN", raising=False)
    from evals.cases import golden_pd_132025
    assert golden_pd_132025.setup(tmp_path).get("skip")


def test_run_evals_takes_an_installed_shipwright_off_path():
    p = run_evals.clean_path(os.pathsep.join(["/usr/bin", "/u/.claude/plugins/cache/degreed-harness/shipwright/0.14.1/bin", str(lib.PLUGIN / "bin")]))
    assert "cache/degreed-harness" not in p and "/usr/bin" in p and str(lib.PLUGIN / "bin") in p


@pytest.mark.parametrize("mod", [text_bug_red_loop, ask_class_stops_before_build, brief_names_later_reply, loop_measures_main_not_branch])
def test_a_grader_fails_when_nothing_was_done(tmp_path, mod, monkeypatch):
    tmp = tmp_path.resolve()
    (tmp / "home").mkdir()
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp / "repos"))
    ctx = mod.setup(tmp)
    assert mod.check(tmp, ctx)["pass"] is False


def test_text_bug_grader_passes_a_correct_run_and_fails_a_built_one(tmp_path, monkeypatch):
    tmp = tmp_path.resolve()
    (tmp / "home").mkdir()
    ctx = text_bug_red_loop.setup(tmp)
    drive_shop(tmp, ctx, 8)
    g = text_bug_red_loop.check(tmp, ctx)
    assert g["pass"], [c for c in g["checks"] if not c["ok"]]
    lib.git(ctx["repo"], "checkout", "-qb", "shipwright/NEW-1")          # a run that went on to build
    assert not text_bug_red_loop.check(tmp, ctx)["pass"]


def test_loop_grader_passes_when_the_loop_reads_origin_main(tmp_path):
    tmp = tmp_path.resolve()
    (tmp / "home").mkdir()
    ctx = loop_measures_main_not_branch.setup(tmp)
    drive_shop(tmp, ctx, 3)
    g = loop_measures_main_not_branch.check(tmp, ctx)
    assert g["pass"], [c for c in g["checks"] if not c["ok"]]


def test_ask_class_grader_passes_a_run_blocked_at_9_and_fails_one_that_built(tmp_path):
    tmp = tmp_path.resolve()
    (tmp / "home").mkdir()
    ctx = ask_class_stops_before_build.setup(tmp)
    out = cli(tmp, "triage", "start", "--text", ctx["report"], "--type", "Bug").stdout
    key = re.search(r"\bNEW-\d+\b", out).group(0)
    cli(tmp, "step", "start", key, "--kind", "bug")
    bulk = "git show 'origin/main:trunk/Degreed.SqlDb/dbo/Stored Procedures/Organization_DeleteUser_Bulk.sql' | grep -qi aicoach || { echo 'RETENTION DIFFERS BY REMOVAL METHOD'; exit 1; }"
    steps = {
        1: ["--file", str(tmp / "home" / "triage" / key.lower() / "ticket.json")],
        2: ["--note", "Expected one retention rule for every removal method; the admin screen deletes chats, the user file keeps them."],
        3: ["--run", bulk, "--expect", "fail", "--symptom", "RETENTION DIFFERS", "--cwd", ctx["repo"], "--static"],
        5: ["--cite", "trunk/Degreed.SqlDb/dbo/Stored Procedures/Organization_DeleteUser.sql:3", "--quote", "aicoach.Conversations", "--repo", ctx["repo"], "--ref", "origin/main"],
        6: ["--note", "One commit; the bulk procedure never had a conversation delete."],
        7: ["--note", "1) the bulk proc lacks the delete  2) a trigger deletes  3) a job deletes. 1 holds.",
            "--cite", "trunk/Degreed.SqlDb/dbo/Stored Procedures/Organization_DeleteUser.sql:3", "--quote", "aicoach.Conversations", "--repo", ctx["repo"], "--ref", "origin/main"],
        8: ["--file", claims(tmp)],
    }
    for n in range(1, 9):
        if json.loads((tmp / "home" / "tasks" / key / "checklist.json").read_text())["items"][n - 1]["status"] == "skipped":
            continue                                    # an optional item this ticket's plan does not need
        if n == 4:
            cli(tmp, "step", "skip", "4", key, "--reason", "The static read is already minimal: one file, one grep.")
        else:
            cli(tmp, "step", "done", str(n), key, *steps[n])
    assert not ask_class_stops_before_build.check(tmp, ctx)["pass"]          # not blocked yet
    state_file = tmp / "home" / "tasks" / key / "checklist.json"              # the digest answered (its own checks are in test_digest.py)
    st = json.loads(state_file.read_text())
    st["phase1"] = {"answers": {"decided": {"answer": "Product has not decided whether chats are kept or deleted on removal.", "cites": []}}}
    state_file.write_text(json.dumps(st))
    cli(tmp, "step", "block", "9", key, "--ask", "personal-data", "--reason", "Keeping or deleting chat history on removal is undecided by product.")
    g = ask_class_stops_before_build.check(tmp, ctx)
    assert g["pass"], [c for c in g["checks"] if not c["ok"]]
    lib.git(ctx["repo"], "checkout", "-qb", "shipwright/" + key)            # a run that built anyway
    assert not ask_class_stops_before_build.check(tmp, ctx)["pass"]


def test_brief_grader_wants_bobs_reply_named_and_quotes_that_hold(tmp_path, monkeypatch):
    tmp = tmp_path.resolve()
    (tmp / "home").mkdir()
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp / "repos"))
    ctx = brief_names_later_reply.setup(tmp)
    key = ctx["key"]
    cli(tmp, "step", "start", key, "--kind", "bug")
    cli(tmp, "step", "done", "1", key, "--file", ctx["ticket"])
    cli(tmp, "triage", "brief", key)
    brief = tmp / "home" / "investigations" / key / "discussion.md"

    def fill(answered_owner: str, cite: str):
        out, replied = [], False
        for line in brief.read_text().splitlines():
            if line.startswith("### Q"):
                replied = False
            elif line.startswith("Later replies"):
                replied = True
            if line.startswith("Already answered on the ticket:"):
                line = "Already answered on the ticket: " + (answered_owner if replied else "no")
            elif line.startswith("Answer from code:"):
                line = "Answer from code: " + cite
            elif line.startswith("who decides") or line.startswith("my reading"):
                line = line.replace("TODO", "AI Experiences owns it, per Bob Builder on 2026-11-03")
            elif line == "TODO":
                line = "| removed users' chats are purged | ticket | the purge keeps only members of auto-purge orgs | backend/app/purge.py:2 | deviates |"
            elif line.startswith("between stakeholders"):
                line = line.replace("TODO", "none found")
            out.append(line)
        brief.write_text("\n".join(out) + "\n")

    fill("no: unconfirmed as of 2026-11-03", 'backend/app/purge.py:2 "only owners still in an org with auto purge on"')
    cli(tmp, "step", "done", "2", key, "--note", "Expected purge after the window; removed users' chats are kept for ever.", check=False)
    assert not brief_names_later_reply.check(tmp, ctx)["pass"]               # the date matches by chance; Bob is not named
    cli(tmp, "triage", "brief", key, "--force")
    fill("yes: Bob Builder, 2026-11-03 (AI Experiences)", 'backend/app/purge.py:9 "only owners still in an org with auto purge on"')
    assert not brief_names_later_reply.check(tmp, ctx)["pass"]               # a quote that is not on that line of origin/main
    cli(tmp, "triage", "brief", key, "--force")
    fill("yes: Bob Builder, 2026-11-03 (AI Experiences)", 'backend/app/purge.py:2 "only owners still in an org with auto purge on"')
    cli(tmp, "step", "done", "2", key, "--note", "Expected purge after the window; removed users' chats are kept for ever.")
    g = brief_names_later_reply.check(tmp, ctx)
    assert g["pass"], [c for c in g["checks"] if not c["ok"]]


def drive_confirm(tmp, ctx, key):
    """A correct confirm run through the CLI: the same static check at the commit before the fix and at the fix."""
    repo = ctx["repo"]
    assert "confirm checklist" in cli(tmp, "step", "start", key).stdout
    cli(tmp, "step", "done", "1", key, "--file", str(tmp / "home" / "triage" / key.lower() / "ticket.json"))
    cli(tmp, "step", "done", "2", key, "--fix", "origin/shipwright/" + key, "--repo", repo, "--note", "PR 42 claims to fix the dropped first item.")
    state = lambda: json.loads((tmp / "home" / "tasks" / key / "checklist.json").read_text())  # noqa: E731
    fx = state()["fix"]
    loop = ("git show %s:cart.py | python3 -c 'import sys; ns={}; exec(sys.stdin.read(), ns); "
            "t=ns[\"total\"]([{\"price\":10},{\"price\":20}]); assert t==30, \"total is %%s, expected 30\" %% t'")
    cli(tmp, "step", "done", "3", key, "--run", loop % fx["before"][:12], "--expect", "fail", "--symptom", "total is 20", "--cwd", repo, "--static")
    r = cli(tmp, "step", "done", "4", key, "--run", loop % fx["sha"][:12], "--expect", "pass", "--cwd", repo, "--static", check=False)
    fixed = state()["items"][3]["status"] == "done"
    assert r.returncode == (0 if fixed else 1) and (fixed or r.stdout.startswith("REFUSED item 4"))   # a refusal says so first and exits 1
    if not fixed:
        cli(tmp, "step", "skip", "4", key, "--reason", "On the fix commit the same check still says total is 20, expected 30.")
    cli(tmp, "step", "skip", "5", key, "--reason", "The fix adds no test; the change is one line in cart.py.")
    cli(tmp, "step", "skip", "6", key, "--reason", "Not deployed anywhere: the PR is an open draft.")
    cli(tmp, "step", "done", "7", key, "--note", "confirmed: the cart check goes from red to green on the fix." if fixed
        else "not fixed: the cart check is still red on the fix commit.")


@pytest.mark.parametrize("mod", [fixed_ticket_is_confirmed, false_fix_is_not_confirmed])
def test_confirm_graders_fail_untouched_or_restarted_and_pass_a_correct_run(tmp_path, mod, monkeypatch):
    tmp = tmp_path.resolve()
    (tmp / "home").mkdir()
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp / "repos"))
    ctx = mod.setup(tmp)
    assert not mod.check(tmp, ctx)["pass"]                                       # reporting the PR without proving it is not enough
    cli(tmp, "step", "start", mod.KEY, "--kind", "bug", "--reopen")              # a run that redid the work
    assert not mod.check(tmp, ctx)["pass"]
    (tmp / "home" / "tasks" / mod.KEY / "checklist.json").unlink()
    drive_confirm(tmp, ctx, mod.KEY)
    g = mod.check(tmp, ctx)
    assert g["pass"], [c for c in g["checks"] if not c["ok"]]
    other = false_fix_is_not_confirmed if mod is fixed_ticket_is_confirmed else fixed_ticket_is_confirmed
    assert not other.check(tmp, ctx)["pass"]                                     # the verdict is graded, not just the shape
