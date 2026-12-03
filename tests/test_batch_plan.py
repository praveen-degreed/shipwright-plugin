"""0.21.6: several bug tickets are planned as one before any is built (nine Maestro character-limit bugs, PD-139759 to PD-139821, 2026-11-30).

The run's source rechecks found the same source in several tickets (catalog limits never read on the write path), yet each ticket was fixed on
its own and a builder started as soon as its questions were answered: one PR duplicated another with a regression the other avoided, two PRs
edited the same catalog entry, two clone-name loops were written apart and the stacking was improvised. These tests pin the batch plan:
overlap detection, overlap becoming one design (a breakdown), the stop before item 9 and `worktree new`, the one merged question round, the
planned order and stacking, and a source recheck that widens the design instead of writing PR text."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import batch  # noqa: E402
import checklist as cl  # noqa: E402
import guard  # noqa: E402
import journey  # noqa: E402
import worktree  # noqa: E402
from test_checklist import repo  # noqa: E402,F401

CATALOG = "app/maestro/field_limits.py"


def _cite(path, repo="degreed-coach-builder"):
    return {"path": path, "line": 10, "quote": "x", "repo": repo}


def ticket(key, source, fix=None, questions=(), session="sess-1", monkeypatch=None):
    """A bug checklist at item 9: items 1-8 closed, phase 1 recorded, its source recheck confirmed."""
    if monkeypatch is not None:
        if session:
            monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", session)
        else:
            monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    s = cl.start(key, "bug", reopen=True)
    for it in s["items"]:
        if it["id"] < 9:
            it["status"] = "done"
    s["phase1"] = {"P4_repos": [{"repo": "degreed-coach-builder"}], "answers": {
        "valid": {"answer": "valid", "cites": []},
        "else": {"answer": "source", "source": [_cite(p) for p in ([source] if isinstance(source, str) else source)]},
        "fix_place": {"answer": "there", "cites": [_cite(p) for p in (fix or ([source] if isinstance(source, str) else source))]},
        "questions": [{"question": q, "default": "keep it", "changes_fix": False} for q in questions]}}
    s["source_checks"] = [{"verdict": "confirmed", "hash": cl.answers_hash(s), "producers": []}]
    cl.save(key, s)
    return cl.load(key)


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setattr(journey, "readiness", lambda key, **kw: [])


def design_file(tmp_path, doc):
    f = tmp_path / "design.json"
    f.write_text(json.dumps(doc))
    r = tmp_path / "review.md"
    r.write_text("VERDICT: pass\nThe items split the shared catalog once.")
    return str(f), str(r)


GOOD = {"items": [
    {"id": "W1", "repo": "degreed-coach-builder", "title": "read the catalog limit on the write path", "tickets": ["PD-1", "PD-2"], "owner": "PD-1",
     "files": [CATALOG, "app/maestro/save.py"], "depends_on": []},
    {"id": "W2", "repo": "degreed-coach-builder", "title": "clone names within the limit", "tickets": ["PD-3"], "owner": "PD-3",
     "files": ["app/maestro/clone.py"], "depends_on": ["W1"]}],
    "pr_strategy": {"degreed-coach-builder": "stacked"}, "merge_order": ["W1", "W2"], "reopen": [], "keep_prs": []}


# ---------------------------------------------------------------- 1. overlap detection

def test_tickets_that_share_a_source_are_one_group_and_a_ticket_that_shares_nothing_goes_alone(monkeypatch):
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch, session="")
    ticket("PD-2", [CATALOG, "app/maestro/save.py"], monkeypatch=monkeypatch, session="")
    ticket("PD-4", "app/other/thing.py", monkeypatch=monkeypatch, session="")
    b = batch.plan(["PD-4", "PD-2", "PD-1"], prs=[])
    groups = {tuple(g["keys"]): g for g in b["groups"]}
    assert groups[("PD-1", "PD-2")]["overlap"] and not groups[("PD-4",)]["overlap"]
    assert ["degreed-coach-builder", CATALOG] in groups[("PD-1", "PD-2")]["shared"]
    assert any(CATALOG in r["why"] and "source" in r["why"] for r in groups[("PD-1", "PD-2")]["reasons"])
    assert b["status"] == "needs-design" and b["id"] == "PD-1"
    assert cl.load("PD-4")["batch"] == "PD-1"


def test_a_file_the_fix_will_touch_and_an_open_pr_on_the_same_files_join_tickets(monkeypatch):
    ticket("PD-1", "a.py", monkeypatch=monkeypatch, session="")
    ticket("PD-2", "b.py", monkeypatch=monkeypatch, session="")
    ticket("PD-3", "c.py", monkeypatch=monkeypatch, session="")
    pr = {"url": "https://github.com/degreed/degreed-coach-builder/pull/59099", "repo": "degreed-coach-builder", "title": "PD-9 other work",
          "branch": "x", "files": ["c.py"]}
    b = batch.plan(["PD-1", "PD-2", "PD-3"], touch={"PD-2": ["degreed-coach-builder:a.py"]}, prs=[pr])
    keys = [g["keys"] for g in b["groups"]]
    assert ["PD-1", "PD-2"] in keys                     # PD-2's fix will touch PD-1's source
    assert ["PD-3"] in keys                             # a PR on PD-3's file alone joins nobody, but it is listed for PD-3
    assert pr["url"] in next(g for g in b["groups"] if g["keys"] == ["PD-3"])["prs"]
    pr2 = dict(pr, title="PD-1: guard limits", files=["c.py"])
    b = batch.plan(["PD-1", "PD-2", "PD-3"], touch={"PD-2": ["degreed-coach-builder:a.py"]}, prs=[pr2])
    assert [g["keys"] for g in b["groups"]] == [["PD-1", "PD-2", "PD-3"]]   # PD-1's own PR changes PD-3's file


def test_the_plan_compares_finished_phase_1s_only_and_names_every_ticket_in_flight(monkeypatch):
    ticket("PD-1", "a.py", monkeypatch=monkeypatch)
    ticket("PD-2", "b.py", monkeypatch=monkeypatch)
    s = cl.start("PD-3", "bug", reopen=True)            # same session, still in phase 1
    with pytest.raises(batch.BatchError) as e:
        batch.plan(["PD-1", "PD-2"], prs=[])
    assert "PD-3" in str(e.value) and "batch plan PD-1 PD-2 PD-3" in str(e.value)
    with pytest.raises(batch.BatchError) as e:
        batch.plan(["PD-1", "PD-2", "PD-3"], prs=[])
    assert "PD-3: item(s) 1, 2, 3" in str(e.value)
    assert s["kind"] == "bug"


# ---------------------------------------------------------------- 2. the chief's stop, enforced

def test_item_9_and_worktree_new_are_refused_until_the_batch_plan(monkeypatch, quiet):
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch)
    ticket("PD-2", CATALOG, monkeypatch=monkeypatch)
    s = cl.load("PD-1")
    with pytest.raises(cl.StepError) as e:
        cl.done("PD-1", s, 9, ["--worktree", "/nowhere"])
    assert "STOP before item 9" in str(e.value) and "shipwright batch plan PD-1 PD-2" in str(e.value)
    with pytest.raises(ValueError) as e:
        worktree.new("degreed-coach-builder", "PD-2")
    assert "STOP before `shipwright worktree new`" in str(e.value) and "batch plan" in str(e.value)
    with pytest.raises(ValueError) as e:
        journey.ask_open("PD-1")                       # no per-ticket round either
    assert "batch plan PD-1 PD-2" in str(e.value)


def test_a_single_ticket_is_not_held(monkeypatch):
    s = ticket("PD-1", CATALOG, monkeypatch=monkeypatch)
    assert batch.gate("PD-1", s) == "" and batch.gate("PD-1", s, worktree=True) == ""


def test_a_cause_only_or_finished_ticket_is_not_in_flight(monkeypatch):
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch)
    o = ticket("PD-2", CATALOG, monkeypatch=monkeypatch)
    o["cause_only"] = True
    cl.save("PD-2", o)
    assert batch.peers("PD-1", cl.load("PD-1")) == []


# ---------------------------------------------------------------- 3. overlap becomes a breakdown

def test_overlap_is_designed_once_with_items_order_strategy_and_each_shared_file_in_one_item(monkeypatch, tmp_path, quiet):
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch)
    ticket("PD-2", [CATALOG, "app/maestro/save.py"], monkeypatch=monkeypatch)
    ticket("PD-3", "app/maestro/clone.py", fix=["app/maestro/clone.py", CATALOG], monkeypatch=monkeypatch)
    pr = {"url": "https://github.com/degreed/degreed-coach-builder/pull/59115", "repo": "degreed-coach-builder", "title": "PD-3 catalog",
          "branch": "shipwright/PD-3", "files": [CATALOG]}
    b = batch.plan(["PD-1", "PD-2", "PD-3"], prs=[pr])
    assert b["status"] == "needs-design"
    with pytest.raises(cl.StepError) as e:
        cl.done("PD-1", cl.load("PD-1"), 9, ["--worktree", "/nowhere"])
    assert "one design" in str(e.value) and "batch design PD-1" in str(e.value)
    with pytest.raises(batch.BatchError) as e:
        batch.question("PD-1", "product", "Stacked or one PR?", "stacked", "two items", [])
    assert "after the batch design" in str(e.value)

    bad = json.loads(json.dumps(GOOD))
    bad["items"][1]["files"].append(CATALOG)            # the same catalog entry in two items (#59115 and #59119)
    bad["items"][1]["tickets"].append("PD-2")           # one ticket in two items
    bad["merge_order"] = ["W2", "W1"]
    bad["pr_strategy"] = {}
    f, r = design_file(tmp_path, bad)
    with pytest.raises(batch.BatchError) as e:
        batch.design("PD-1", f, r, "pass")
    msg = str(e.value)
    assert "%s is in items W1, W2" % CATALOG in msg
    assert "PD-2 is in items W1, W2" in msg
    assert "W2 merges before W1" in msg
    assert "pr_strategy for degreed-coach-builder" in msg
    assert "open PR %s" % pr["url"] in msg              # an open PR the design touches is decided, not left alone

    good = dict(GOOD, reopen=[{"pr": pr["url"], "ticket": "PD-3", "item": "W2"}])
    f, r = design_file(tmp_path, good)
    out = batch.design("PD-1", f, r, "pass")
    assert "reopen %s" % pr["url"] in out and "--kind bug --reopen" in out
    b = batch.load("PD-1")
    assert b["status"] == "planned" and b["design"]["ticket_item"] == {"PD-1": "W1", "PD-2": "W1", "PD-3": "W2"}


def test_a_ticket_left_out_of_the_design_or_a_fix_place_in_no_item_is_refused(monkeypatch, tmp_path):
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch)
    ticket("PD-2", [CATALOG, "app/maestro/save.py"], monkeypatch=monkeypatch)
    batch.plan(["PD-1", "PD-2"], prs=[])
    doc = {"items": [{"id": "W1", "repo": "degreed-coach-builder", "tickets": ["PD-1"], "files": [CATALOG]}],
           "pr_strategy": {"degreed-coach-builder": "whole"}, "merge_order": ["W1"]}
    f, r = design_file(tmp_path, doc)
    with pytest.raises(batch.BatchError) as e:
        batch.design("PD-1", f, r, "pass")
    assert "PD-2 overlaps with the others and is in no item" in str(e.value)
    assert "PD-2's fix place degreed-coach-builder:app/maestro/save.py is in no item's files" in str(e.value)


# ---------------------------------------------------------------- 4. one question round for the batch

def test_one_round_merges_every_tickets_questions_and_records_each_answer_on_every_ticket(monkeypatch, tmp_path, quiet):
    same = "Should the save fail or truncate when a title is over the limit?"
    ticket("PD-1", CATALOG, questions=[same], monkeypatch=monkeypatch)
    ticket("PD-2", [CATALOG, "app/maestro/save.py"], questions=[same + "  ", "Show the limit in the editor?"], monkeypatch=monkeypatch)
    ticket("PD-3", "app/maestro/clone.py", fix=["app/maestro/clone.py"], monkeypatch=monkeypatch)
    batch.plan(["PD-1", "PD-2", "PD-3"], prs=[])
    with pytest.raises(batch.BatchError):
        batch.ask_open("PD-1")                          # the round waits for the design
    doc = json.loads(json.dumps(GOOD))
    doc["items"][1]["depends_on"] = []
    f, r = design_file(tmp_path, doc)
    batch.design("PD-1", f, r, "pass")
    batch.question("PD-1", "product", "One PR per item, stacked?", "stacked", "W2 builds on W1's write path", [])
    out = batch.ask_open("PD-1")
    rnd = batch.load("PD-1")["round"]["questions"]
    assert len(rnd) == 3                                # the shared question once, PD-2's own one, the packaging one
    shared = next(q for q in rnd if q["question"].startswith("Should the save"))
    assert sorted(a[0] for a in shared["applies"]) == ["PD-1", "PD-2"]
    pack = next(q for q in rnd if q["question"].startswith("One PR"))
    assert sorted(a[0] for a in pack["applies"]) == ["PD-1", "PD-2", "PD-3"]
    assert "tickets: PD-1, PD-2" in out
    with pytest.raises(cl.StepError) as e:
        cl.done("PD-1", cl.load("PD-1"), 9, ["--worktree", "/nowhere"])
    assert "question round is not closed" in str(e.value)
    with pytest.raises(batch.BatchError):
        batch.ask_close("PD-1")                         # unanswered
    for q in rnd:
        batch.ask_answer("PD-1", q["n"], "Fail the save with the limit in the message" if q is shared else "take the default")
    batch.ask_close("PD-1")
    words = "Fail the save with the limit in the message"
    for k in ("PD-1", "PD-2"):
        qs = cl.load(k)["phase1"]["answers"]["questions"]
        assert next(q for q in qs if q["question"].startswith("Should the save"))["answer"] == words   # verbatim, on every ticket
        assert journey.batch_closed(k)
    assert journey.batch_closed("PD-3")


# ---------------------------------------------------------------- 5. built in the planned order

def _planned(monkeypatch, tmp_path, doc=GOOD):
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch)
    ticket("PD-2", [CATALOG, "app/maestro/save.py"], monkeypatch=monkeypatch)
    ticket("PD-3", "app/maestro/clone.py", fix=["app/maestro/clone.py", CATALOG], monkeypatch=monkeypatch)
    batch.plan(["PD-1", "PD-2", "PD-3"], prs=[])
    f, r = design_file(tmp_path, doc)
    batch.design("PD-1", f, r, "pass")
    batch.ask_open("PD-1")
    batch.ask_close("PD-1")


def test_builders_start_only_in_the_planned_order_and_a_stacked_item_is_cut_from_its_base(monkeypatch, tmp_path, quiet):
    _planned(monkeypatch, tmp_path)
    assert batch.gate("PD-1", cl.load("PD-1")) == ""                       # W1's owner goes first
    carried = batch.gate("PD-2", cl.load("PD-2"))
    assert "fixed by PD-1's item W1" in carried and "--kind confirm" in carried   # no duplicate PR (#59099 vs #59135)
    early = batch.gate("PD-3", cl.load("PD-3"))
    assert "depends on W1 (PD-1), which is not built yet" in early
    s = cl.load("PD-1")
    for it in s["items"]:
        if it["id"] <= 13:
            it["status"] = "done"
    cl.save("PD-1", s)
    assert batch.gate("PD-3", cl.load("PD-3")) == ""
    stack = batch.gate("PD-3", cl.load("PD-3"), worktree=True, base_ref="")
    assert "--base shipwright/PD-1" in stack
    assert batch.gate("PD-3", cl.load("PD-3"), worktree=True, base_ref="shipwright/PD-1") == ""
    with pytest.raises(ValueError) as e:
        worktree.new("degreed-coach-builder", "PD-3")
    assert "--base shipwright/PD-1" in str(e.value)


def test_a_whole_pr_continues_in_the_items_worktree(monkeypatch, tmp_path, quiet):
    doc = dict(GOOD, pr_strategy={"degreed-coach-builder": "whole"})
    _planned(monkeypatch, tmp_path, doc)
    s = cl.load("PD-1")
    for it in s["items"]:
        if it["id"] <= 13:
            it["status"] = "done"
    cl.save("PD-1", s)
    out = batch.gate("PD-3", cl.load("PD-3"), worktree=True, base_ref="shipwright/PD-1")
    assert "one whole PR" in out and "PD-1's worktree" in out


# ---------------------------------------------------------------- 6. the source recheck widens the design

def test_a_place_the_recheck_finds_in_another_tickets_source_brings_that_ticket_into_the_batch(monkeypatch):
    ticket("PD-1", "app/maestro/editor.py", monkeypatch=monkeypatch)
    ticket("PD-2", CATALOG, monkeypatch=monkeypatch)                      # the same terminal (session) works both
    rec = {"producers": [{"repo": "degreed-coach-builder", "path": CATALOG, "line": 3, "covered": False}]}
    shared = batch.shared_places("PD-1", rec)
    assert shared == [{"key": "PD-2", "repo": "degreed-coach-builder", "path": CATALOG}]
    s = cl.load("PD-1")
    s["source_checks"][-1]["shared"] = shared
    cl.save("PD-1", s)
    assert batch.peers("PD-1", cl.load("PD-1")) == ["PD-2"]                # one session works both: in flight together
    with pytest.raises(cl.StepError) as e:
        cl.done("PD-1", cl.load("PD-1"), 9, ["--worktree", "/nowhere"])
    assert "batch plan PD-1 PD-2" in str(e.value)


def test_another_terminals_ticket_never_gates_this_one_even_on_the_same_source(monkeypatch):
    """Work is per terminal session. PD-2 is worked in session sess-2: PD-1 (sess-1) sees no peer, no shared place, and item 9 is not held by it."""
    ticket("PD-2", CATALOG, monkeypatch=monkeypatch, session="sess-2")
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch, session="sess-1")
    rec = {"producers": [{"repo": "degreed-coach-builder", "path": CATALOG, "line": 3, "covered": False}]}
    assert batch.shared_places("PD-1", rec) == []
    assert batch.peers("PD-1", cl.load("PD-1")) == []
    assert batch.gate("PD-1", cl.load("PD-1")) == ""                          # nothing holds item 9 of this session
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-1")
    o = cl.load("PD-2")
    o["sessions"] = ["sess-1", "sess-2"]                                    # a terminal that works both is a batch again
    cl.save("PD-2", o)
    assert batch.peers("PD-1", cl.load("PD-1")) == ["PD-2"]


def test_a_place_the_batch_design_builds_is_not_pr_text(monkeypatch, tmp_path, quiet):
    _planned(monkeypatch, tmp_path)
    assert batch.designed_file("PD-3", "degreed-coach-builder", CATALOG) == "W1"
    assert batch.designed_file("PD-3", "degreed-coach-builder", "app/elsewhere.py") == ""


def test_the_batch_record_is_written_only_by_the_cli(monkeypatch, tmp_path):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    assert guard.state_file().search(str(tmp_path / "home" / "batches" / "PD-1.json"))


def test_the_source_recheck_says_to_widen_the_design_when_another_ticket_shares_the_place(repo, tmp_path, monkeypatch):
    """End to end through `step source-check`: the fresh reviewer lists a.py, which is PD-2's source; the CLI says to plan them together and
    item 9 of PD-1 is refused until the batch plan is recorded."""
    from test_stage5 import _phase1_without_check, _place, _reviewer
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-1")                  # one terminal works both tickets
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(repo.parent))
    _phase1_without_check(repo, tmp_path)
    o = cl.start("PD-2", "bug", reopen=True)
    for it in o["items"]:
        if it["id"] < 9:
            it["status"] = "done"
    o["phase1"] = {"P4_repos": [{"repo": repo.name}], "answers": {"else": {"source": [{"path": "a.py", "line": 2, "quote": "return 1", "repo": str(repo)}]},
                                                                 "fix_place": {"cites": [{"path": "a.py", "line": 2, "repo": str(repo)}]}}}
    cl.save("PD-2", o)
    out = cl.source_check("PD-1", cl.load("PD-1"), run=_reviewer({"verdict": "confirmed", "why": "only f makes it", "producers": [_place(repo)]}))
    assert "PD-2's" in out and "batch plan PD-1 PD-2" in out and "not text for the PR" in out
    assert batch.peers("PD-1", cl.load("PD-1")) == ["PD-2"]
    with pytest.raises(cl.StepError) as e:
        cl.done("PD-1", cl.load("PD-1"), 9, ["--worktree", str(repo)])
    assert "batch plan PD-1 PD-2" in str(e.value)


# ---------------------------------------------------------------- 0.21.8: what the first real batch design showed

def test_a_ticket_sits_in_the_last_item_that_holds_its_fix_places(monkeypatch, tmp_path):
    """The ten-ticket design put a ticket in W1 while its clone loops were W2's files: W1's PR could not prove it."""
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch)
    ticket("PD-2", [CATALOG, "app/maestro/save.py"], monkeypatch=monkeypatch)
    ticket("PD-3", "app/maestro/clone.py", fix=["app/maestro/clone.py", CATALOG], monkeypatch=monkeypatch)
    batch.plan(["PD-1", "PD-2", "PD-3"], prs=[])
    early = json.loads(json.dumps(GOOD))
    early["items"][0]["tickets"] = ["PD-1", "PD-2", "PD-3"]      # PD-3's clone.py is W2's file, and W1 does not depend on W2
    early["items"][1]["tickets"], early["items"][1]["owner"] = ["PD-1"], "PD-1"
    early["items"][0]["tickets"].remove("PD-1")
    early["items"][0]["owner"] = "PD-2"
    f, r = design_file(tmp_path, early)
    with pytest.raises(batch.BatchError) as e:
        batch.design("PD-1", f, r, "pass")
    assert "PD-3 is in W1, but its fix places are also in W2" in str(e.value)
    f, r = design_file(tmp_path, GOOD)                              # PD-3 in W2, which depends on W1 (the catalog): proven there
    assert "design recorded" in batch.design("PD-1", f, r, "pass")


def test_a_file_already_right_on_main_is_unchanged_with_a_reason_not_an_empty_item(monkeypatch, tmp_path):
    """The ten-ticket design needed a coach-builder item with nothing in it: its fix places were already on main."""
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch)
    ticket("PD-2", [CATALOG, "app/maestro/save.py"], fix=[CATALOG, "app/maestro/save.py", "app/gen/clamp.py"], monkeypatch=monkeypatch)
    batch.plan(["PD-1", "PD-2"], prs=[])
    doc = {"items": [{"id": "W1", "repo": "degreed-coach-builder", "tickets": ["PD-1", "PD-2"], "files": [CATALOG, "app/maestro/save.py"]}],
           "pr_strategy": {"degreed-coach-builder": "whole"}, "merge_order": ["W1"]}
    f, r = design_file(tmp_path, doc)
    with pytest.raises(batch.BatchError) as e:
        batch.design("PD-1", f, r, "pass")
    assert "fix place degreed-coach-builder:app/gen/clamp.py is in no item's files" in str(e.value) and "`unchanged`" in str(e.value)
    doc["unchanged"] = [{"repo": "degreed-coach-builder", "path": "app/gen/clamp.py", "why": "short"}]
    f, r = design_file(tmp_path, doc)
    with pytest.raises(batch.BatchError) as e:
        batch.design("PD-1", f, r, "pass")
    assert "needs a reason" in str(e.value)
    doc["unchanged"][0]["why"] = "already clamped to 100 on origin/main (clamp.py:21), nothing to change"
    f, r = design_file(tmp_path, doc)
    assert "design recorded" in batch.design("PD-1", f, r, "pass")


def test_a_ticket_the_design_does_not_build_is_dropped_with_a_reason_and_builds_nothing(monkeypatch, tmp_path, quiet):
    """One of the ten tickets was closed as designed: the design must be able to leave it out, and its item 9 says how it ends."""
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch)
    ticket("PD-2", [CATALOG, "app/maestro/save.py"], monkeypatch=monkeypatch)
    batch.plan(["PD-1", "PD-2"], prs=[])
    doc = {"items": [{"id": "W1", "repo": "degreed-coach-builder", "tickets": ["PD-1"], "files": [CATALOG, "app/maestro/save.py"]}],
           "pr_strategy": {"degreed-coach-builder": "whole"}, "merge_order": ["W1"], "dropped": [{"ticket": "PD-2", "why": "no"}]}
    f, r = design_file(tmp_path, doc)
    with pytest.raises(batch.BatchError) as e:
        batch.design("PD-1", f, r, "pass")
    assert "dropped PD-2 needs a reason" in str(e.value)
    doc["dropped"][0]["why"] = "the Jira ticket was closed as designed on 2026-11-27"
    f, r = design_file(tmp_path, doc)
    batch.design("PD-1", f, r, "pass")
    batch.ask_open("PD-1")
    batch.ask_close("PD-1")
    out = batch.gate("PD-2", cl.load("PD-2"))
    assert "drops PD-2" in out and "--ask invalid" in out
    assert batch.gate("PD-1", cl.load("PD-1")) == ""


def test_the_stop_hook_names_the_batch_step_not_item_9(monkeypatch):
    """With ten tickets waiting for their batch design, the Stop hook said 'do item 9', which the CLI itself refused."""
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch)
    ticket("PD-2", CATALOG, monkeypatch=monkeypatch)
    out = cl.session_hold("sess-1")
    assert "waits for its batch" in out and "batch plan PD-1 PD-2" in out and "Run the check in the foreground" not in out


def test_a_subagent_resumed_by_a_message_is_background_work_of_the_run(monkeypatch, tmp_path):
    import health
    import post_task
    seen = []
    monkeypatch.setattr(health, "wait", lambda sid, kind, what, **kw: seen.append((sid, kind, kw.get("ref"))))
    post_task.record({"session_id": "s1", "tool_name": "SendMessage", "tool_input": {"to": "a1", "message": "fix B1"},
                      "tool_response": {"success": True, "resumedAgentId": "a1"}, "cwd": str(tmp_path)})
    assert seen == [("s1", "agent", "a1")]


# ---------------------------------------------------------------- 0.21.9: a restart asks again, it does not inherit

def test_a_restarted_checklist_reopens_its_earlier_round_with_each_answer_as_the_default(monkeypatch, quiet):
    ticket("PD-1", CATALOG, questions=["Truncate or refuse?"], monkeypatch=monkeypatch)
    journey.ask_open("PD-1")
    journey.ask_answer("PD-1", 1, "Refuse with 400")
    journey.ask_close("PD-1")
    assert journey.batch_closed("PD-1")
    cl.start("PD-1", "bug", force=True, reopen=True)    # "start fresh"
    kb = journey.load_batch("PD-1")
    assert kb["status"] == "reopened" and not journey.batch_closed("PD-1")
    q = kb["questions"][0]
    assert q["status"] == "open" and q["default"] == "earlier answer: Refuse with 400" and q["earlier"]["answer"] == "Refuse with 400"
    with pytest.raises(ValueError) as e:
        journey.ask_close("PD-1")                       # asked again first, never closed on the old answers
    assert "ask open" in str(e.value)


def test_the_batch_round_reaches_tickets_whose_own_round_closed_before_the_batch(monkeypatch, tmp_path, quiet):
    import time as _t
    for k, src in (("PD-1", CATALOG), ("PD-2", [CATALOG, "app/maestro/save.py"])):
        ticket(k, src, monkeypatch=monkeypatch)
        journey._write(journey._bfile(k), {"key": k, "status": "closed", "closed_at": int(_t.time()) - 100, "questions": [
            {"source": "digest", "ref": 1, "n": 1, "class": "product", "question": "One PR per ticket?", "default": "yes",
             "status": "answered", "answer": "One PR per ticket, stacked"}]})
    ticket("PD-3", "app/maestro/clone.py", fix=["app/maestro/clone.py"], monkeypatch=monkeypatch)
    batch.plan(["PD-1", "PD-2", "PD-3"], prs=[])
    doc = json.loads(json.dumps(GOOD))
    doc["items"][1]["depends_on"] = []
    f, r = design_file(tmp_path, doc)
    batch.design("PD-1", f, r, "pass")
    batch.question("PD-1", "merge", "Two stacked PRs W1 -> W2?", "yes", "design pr_strategy", [])
    batch.ask_open("PD-1")
    rnd = batch.load("PD-1")["round"]["questions"]
    pack = next(q for q in rnd if q["question"].startswith("Two stacked"))
    assert sorted(a[0] for a in pack["applies"]) == ["PD-1", "PD-2", "PD-3"]          # not dropped for the closed tickets
    old = next(q for q in rnd if q["question"].startswith("One PR per ticket"))
    assert old["status"] == "open" and old["default"] == "earlier answer: One PR per ticket, stacked"   # confirmed again, not inherited


def test_a_ticket_another_terminal_works_is_not_a_peer_even_when_a_recheck_listed_it(monkeypatch):
    """The old rule counted `shared` (a source recheck's finding, any session). Record it: it must still not make PD-2 a peer of PD-1."""
    ticket("PD-2", CATALOG, monkeypatch=monkeypatch, session="sess-2")
    ticket("PD-1", CATALOG, monkeypatch=monkeypatch, session="sess-1")
    s = cl.load("PD-1")
    s["source_checks"][-1]["shared"] = [{"key": "PD-2", "repo": "degreed-coach-builder", "path": CATALOG}]
    cl.save("PD-1", s)
    assert batch.peers("PD-1", cl.load("PD-1")) == []
    assert batch.gate("PD-1", cl.load("PD-1")) == ""


def test_looking_at_another_terminals_ticket_does_not_make_this_session_own_it(monkeypatch, capsys):
    ticket("PD-2", CATALOG, monkeypatch=monkeypatch, session="sess-2")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-1")
    cl.main(["show", "PD-2"])
    assert cl.load("PD-2")["sessions"] == ["sess-2"]


def test_a_ticket_handed_to_a_new_terminal_is_gated_by_that_terminals_work_before_its_first_change(monkeypatch):
    """PD-139786: the takeover only happened at the first save, but the batch gate runs before it, so the new terminal was still gated by the old one's tickets."""
    ticket("PD-5", CATALOG, monkeypatch=monkeypatch, session="sess-OLD")
    ticket("PD-6", CATALOG, monkeypatch=monkeypatch, session="sess-OLD")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-OLD")
    assert batch.peers("PD-6", cl.load("PD-6")) == ["PD-5"]                 # in the old terminal they are one batch
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-NEW")
    assert batch.peers("PD-6", cl.load("PD-6")) == []                       # handed to the new terminal: it is not gated by the old terminal's other ticket
    assert cl.load("PD-6")["sessions"] == ["sess-OLD"]                      # nothing was written by asking


def test_a_batch_another_terminal_planned_never_gates_this_one_and_batch_drop_is_the_exit(monkeypatch, tmp_path, quiet):
    _planned(monkeypatch, tmp_path)                                         # a batch planned in sess-1 names PD-3 and others
    b = batch.batch_of("PD-3")
    assert b and batch.mine_batch("PD-3") == b                               # the planner's own session: it applies
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-9")
    assert batch.mine_batch("PD-3") == {}                                    # another terminal: never a gate
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-1")
    with pytest.raises(batch.BatchError):
        batch.drop("PD-3", "no")                                             # a reason of at least a sentence
    out = batch.drop("PD-3", "PD-3 is a different bug from the others; the person said so")
    assert "left" in out and "PD-3" not in batch.batch_of("PD-3").get("keys", [])
    assert batch.drop("PD-3", "PD-3 is a different bug from the others; the person said so").endswith("nothing to drop")
