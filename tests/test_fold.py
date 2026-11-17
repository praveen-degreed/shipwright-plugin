"""A bug worked through its checklist has one order. PD-138497 ran the checklist and the older task machine side by side: a surface map, a plan review,
a UX review and a second review on top of items 10 to 15 for a one-line fix, and the two disagreed about what was next ("run task done" with items 11 to 15
open). The checklist now holds the order; the task adds only the criteria, the gates, the acceptance of each criterion and blast radius."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checklist as cl  # noqa: E402
import taskstate as ts  # noqa: E402

KEY = "PD-55"


def close_to(n):
    s = cl.load(KEY)
    for it in s["items"]:
        if it["id"] < n:
            it["status"] = "done"
    cl.save(KEY, s)


def task():
    t = ts.new_task(KEY, "bug", [], {"unit": "true"}, ui=True)
    t["verify"] = "ui"
    return t


def test_the_checklist_holds_the_order_of_a_bug():
    cl.start(KEY, "bug", reopen=True)
    t = task()
    u = "\n".join(ts.unmet(t))
    for gone in ("surface map", "plan-reviewer", "triage proposal", "claims of the triage", "independent review", "UX review"):
        assert gone not in u, gone
    assert ts.phase(t)[0] == "checklist" and "item 1 " in ts.phase(t)[1]
    close_to(10)
    assert ts.phase(t)[0] == "criteria"                                   # the criteria come from item 2, before the failing test; no plan document
    t["criteria"] = {"text": "AC1: Fix opens Build", "approved_by": "the run itself"}
    assert ts.phase(t)[0] == "checklist" and "item 10 " in ts.phase(t)[1]
    close_to(11)
    assert "a bug needs a failing test" not in "\n".join(ts.unmet(t))      # item 10 proves the failing test
    close_to(13)
    t["gates"] = {"unit": {"exit": 0}}
    assert ts.phase(t)[0] == "verify-ui"                                  # acceptance after the gates, before the review
    t["criteria_checks"] = {"1": {"result": "pass", "evidence": "shot.png", "env": "https://localhost:44300"}}
    assert ts.phase(t)[0] == "blast-radius"
    t["blast_radius"] = {"file": "b.md", "level": 2}
    assert ts.phase(t)[0] == "checklist" and "item 13 " in ts.phase(t)[1]  # then the review, the PR and the handoff, from the checklist
    assert ts.phase(t)[1] != "Run `shipwright task done`."


def test_a_feature_keeps_the_full_task_order():
    t = ts.new_task("PD-56", "feature", [], {}, ui=True)
    t["verify"] = "ui"
    u = "\n".join(ts.unmet(t))
    assert "surface map" in u and "independent review" in u


def test_an_edit_waits_for_the_cause_then_the_failing_test():
    cl.start(KEY, "bug", reopen=True)
    t = task()
    t["criteria"] = {"text": "AC1: x", "approved_by": "the run itself"}
    assert "items 1 to 8" in (ts.phase_block("src/a.ts", t) or "")
    close_to(9)
    assert "failing test first" in (ts.phase_block("src/a.ts", t) or "") and ts.phase_block("src/a.spec.ts", t) is None
    close_to(11)
    assert ts.phase_block("src/a.ts", t) is None
