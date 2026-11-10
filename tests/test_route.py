import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "plugins" / "shipwright" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import route as rt  # noqa: E402
import taskstate as ts  # noqa: E402

SW = SCRIPTS / "sw.py"

H2H = ("Bug: the test backend/ask_maestro/tests/test_gemini_vertex_wiring.py::TestStartupGate::test_other_providers_unchanged "
       "passes on a developer's machine but fails when AZURE_GPT_5_1_DEPLOYMENT_NAME is set (as in CI). Make the test reliable.")


@pytest.mark.parametrize("kind,text,cls", [
    ("bug", H2H, "trivial-safe"),
    ("feature", "Fix a typo in the install section of docs/setup.md README", "trivial-safe"),
    ("bug", "Users can open another org's profile: the permission check in trunk/Degreed.Web.vNext/UserController.cs is missing", "high-risk"),
    ("bug", "Add a column migration with a stored procedure change", "high-risk"),
    ("bug", "Fix the coach-builder and the fe-workspace together", "high-risk"),
    ("feature", "Make the app faster", "standard"),
    ("feature", "Add a button to the pathways page, per Figma", "standard"),
    ("bug", "The flaky test in app/service.py fails; fix app/service.py", "standard"),
    ("bug", "the test src/a.spec.ts is flaky but the real fault is in src/a.ts", "standard"),
])
def test_class(kind, text, cls):
    assert rt.decide(kind, text)["class"] == cls


def test_unclear_never_lightens():
    for text in ("", "fix it", "something is broken somewhere", "improve tests"):
        assert rt.decide("bug", text)["class"] == "standard"


def test_ui_or_contract_in_a_test_ticket_is_not_light():
    assert rt.decide("bug", "Fix the flaky test tests/test_page.py for the angular component page")["class"] == "standard"
    assert rt.decide("bug", "Fix the flaky test tests/test_api.py for the endpoint response shape")["class"] == "standard"


def test_light_route_steps_and_budget():
    r = rt.decide("bug", H2H)
    s = r["steps"]
    assert (s["triage"], s["rca"], s["claim_verifier"], s["plan_review"], s["interrogator"], s["review"], s["verify"]) == ("light", False, False, False, False, "light", "none")
    assert r["tier"] == "small" and r["budget_usd"] < rt.BUDGET_USD["standard"] < rt.BUDGET_USD["high-risk"]


def test_high_risk_runs_everything():
    s = rt.decide("bug", "permission check missing in the API")["steps"]
    assert s["rca"] and s["claim_verifier"] and s["plan_review"] and s["interrogator"] and s["review"] == "full"


def test_escalate_only_upwards_and_restores_full_steps():
    r = rt.decide("bug", H2H)
    e = rt.escalate(r, "standard", "a production file must change")
    assert e["class"] == "standard" and e["tier"] == "standard" and e["steps"]["plan_review"] and e["steps"]["rca"]
    assert "escalated to standard" in e["reasons"][-1]
    with pytest.raises(ValueError):
        rt.escalate(e, "trivial-safe", "x")
    with pytest.raises(ValueError):
        rt.escalate(e, "standard", "same class")


def test_safe_scope():
    assert ts.safe_scope(["backend/tests/test_a.py", "docs/*"])
    assert not ts.safe_scope([]) and not ts.safe_scope(["*"]) and not ts.safe_scope(["backend/app/llm.py"])
    assert not ts.safe_scope(["backend/tests/test_a.py", "backend/app/llm.py"])


def run(args, cwd, **kw):
    return subprocess.run([sys.executable, str(SW), *args], cwd=cwd, capture_output=True, text=True, **kw)


@pytest.fixture
def task(tmp_path):
    (tmp_path / "ticket.md").write_text(H2H)
    r = run(["task", "init", "H2H-1", "--kind", "bug", "--route", "ticket.md"], tmp_path)
    assert r.returncode == 0, r.stderr
    return tmp_path


def test_init_applies_the_route(task):
    _, t = ts.find_task(task)
    assert t["route"]["class"] == "trivial-safe" and t["tier"] == "small" and t["tier_set_by"] == "router" and ts.verify_mode(t) == ""
    phase, how = ts.phase(t)
    assert phase == "triage" and "Light triage" in how and "rca" in how


def test_router_small_refuses_a_production_scope(task):
    r = run(["task", "approve", "--by", "someone", "--words", "ok", "--criteria", "AC1: the test passes", "--scope", "backend/app/llm.py"], task)
    assert r.returncode != 0 and "test or docs" in r.stderr
    ok = run(["task", "approve", "--by", "someone", "--words", "ok", "--criteria", "AC1: the test passes", "--scope", "backend/tests/test_a.py"], task)
    assert ok.returncode == 0, ok.stderr


def test_unmet_catches_a_widened_scope(task):
    _, t = ts.find_task(task)
    t["criteria"] = {"text": "AC1: x", "approved_by": "someone"}
    t["scope"] = ["backend/app/llm.py"]
    assert any("light route holds only" in u for u in ts.unmet(t))


def test_escalate_restores_the_full_pipeline(task):
    r = run(["task", "route", "--escalate", "standard", "--reason", "needs a production change"], task)
    assert r.returncode == 0, r.stderr
    _, t = ts.find_task(task)
    assert t["tier"] == "standard" and t["route"]["class"] == "standard" and not ts.routed_small(t)
    assert "shipwright:triage skill" in ts.phase(t)[1]
    assert run(["task", "route", "--escalate", "standard"], task).returncode != 0


def test_standard_ticket_keeps_the_human_only_tier(tmp_path):
    (tmp_path / "ticket.md").write_text("Make the app faster")
    assert run(["task", "init", "PD-1", "--kind", "feature", "--route", "ticket.md"], tmp_path).returncode == 0
    _, t = ts.find_task(tmp_path)
    assert t["tier"] == "standard" and "tier_set_by" not in t


def test_standalone_route_command(tmp_path):
    f = tmp_path / "t.md"
    f.write_text(H2H)
    r = run(["route", "--kind", "bug", "--text", str(f), "--json"], tmp_path)
    assert json.loads(r.stdout)["class"] == "trivial-safe"
    assert run(["route"], tmp_path).returncode == 1


def test_route_budget_is_recorded_for_the_driver_and_follows_an_escalation(tmp_path):
    import os
    rundir = tmp_path / "run"
    rundir.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    (work / "ticket.md").write_text(H2H)
    env = dict(os.environ, SHIPWRIGHT_RUN_DIR=str(rundir))
    assert run(["task", "init", "H2H-1", "--kind", "bug", "--route", "ticket.md"], work, env=env).returncode == 0
    assert json.loads((rundir / "budget.json").read_text())["tickets"] == {"H2H-1": rt.BUDGET_USD["trivial-safe"]}
    assert run(["task", "route", "--escalate", "high-risk", "--reason", "touches auth"], work, env=env).returncode == 0
    assert json.loads((rundir / "budget.json").read_text())["tickets"] == {"H2H-1": rt.BUDGET_USD["high-risk"]}
    # without the driver nothing is written and nothing breaks
    other = tmp_path / "other"
    other.mkdir()
    (other / "ticket.md").write_text(H2H)
    assert run(["task", "init", "H2H-2", "--kind", "bug", "--route", "ticket.md"], other, env={k: v for k, v in os.environ.items() if k != "SHIPWRIGHT_RUN_DIR"}).returncode == 0
