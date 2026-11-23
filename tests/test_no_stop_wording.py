"""The old wording that made the agent stop and ask must not come back (through a merge or a copy), and the new rule must stay in place."""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "plugins" / "shipwright"
BANNED = ["wait for their reply", "wait for the answers", "stop for the person to sign in", "ask the human how to run it", "stop and tell the human what still fails",
          "STOP and report", "Stop and report to the human", "what was verified and what was not",
          # the run-on-defaults wording the one question round replaced (2026-11-21)
          "Resolve, don't ask", "Ask nothing mid-run", "ask nothing mid-run", "keep working on the default", "after the draft PR is open, never mid-run",
          "applied by the next session", "claude --agent shipwright:chief", "delivery init"]


def texts():
    files = list((PLUGIN / "skills").glob("*/SKILL.md")) + list((PLUGIN / "agents").glob("*.md")) + [PLUGIN / "scripts" / "taskstate.py", PLUGIN / "scripts" / "sw.py"]
    return {f: re.sub(r"\s+", " ", f.read_text()) for f in files}


def test_the_old_stopping_phrases_are_gone():
    hits = [(f.name, b) for f, t in texts().items() for b in BANNED if b.lower() in t.lower()]
    assert hits == []


def test_the_question_round_and_the_final_message_rule_are_in_the_ship_skill():
    t = re.sub(r"\s+", " ", (PLUGIN / "skills" / "ship" / "SKILL.md").read_text())
    for need in ("One question round, before any work begins", "shipwright ask open", "shipwright ask answer", "shipwright ask close", "AskUserQuestion",
                 "If the AskUserQuestion tool is not available (a headless run)", "SHIPWRIGHT_UNATTENDED", "shipwright resolve", "shipwright task default",
                 "## Final message", "Never end a turn to ask"):
        assert need in t, need


def test_the_workflows_ask_once_through_the_question_round():
    for name in ("ship", "bug", "feature"):
        t = re.sub(r"\s+", " ", (PLUGIN / "skills" / name / "SKILL.md").read_text())
        assert "shipwright ask open" in t and "shipwright ask close" in t and "If the AskUserQuestion tool is not available" in t, name


def test_triage_checks_hosts_and_does_not_stop_on_a_signed_out_browser():
    t = re.sub(r"\s+", " ", (PLUGIN / "skills" / "triage" / "SKILL.md").read_text())
    assert "shipwright browser plan" in t and "SIGNED OUT is not a stop" in t and "Resolve, then ask once" in t


def test_the_other_workflows_point_at_the_rule():
    for name in ("bug", "feature"):
        t = re.sub(r"\s+", " ", (PLUGIN / "skills" / name / "SKILL.md").read_text())
        assert "Resolve before you ask" in t, name


def test_bug_triage_looks_for_the_recorded_failure_in_datadog_by_default():
    t = re.sub(r"\s+", " ", (PLUGIN / "skills" / "triage" / "SKILL.md").read_text())
    assert "10. **Find the recorded failure" in t and "`dg-datadog`" in t and "read-only" in t
    assert "this is not a stop and not a question" in t and "Never guess a customer region" in t
    assert "only when the prompt says it is permitted" not in t

def test_triage_and_bug_keep_raw_log_values_out_of_notes_and_prs():
    for name in ("triage", "bug"):
        t = re.sub(r"\s+", " ", (PLUGIN / "skills" / name / "SKILL.md").read_text())
        assert "other people's data" in t and ("never a raw" in t or "never copy a raw value" in t), name


STALE = ["The driver stops", "Never approve a child's plan", "stops for the human at checkpoints", "ask which child tickets", "approvals only in a named human's own words",
         "Access is arranged with the human", "ask the human to widen", "go to the human in one checkpoint", "the only checkpoint is"]


def test_leftover_driver_and_approval_wording_is_gone():
    hits = [(f.name, s) for f, t in texts().items() for s in STALE if s.lower() in t.lower()]
    for f in (PLUGIN / "scripts" / "scope.py", PLUGIN / "skills" / "plan" / "SKILL.md"):
        hits += [(f.name, s) for s in STALE if s.lower() in re.sub(r"\s+", " ", f.read_text()).lower()]
    assert sorted(set(hits)) == []



def test_the_plan_names_privacy_security_and_regression_checks_for_ask_class_scope():
    t = re.sub(r"\s+", " ", (PLUGIN / "skills" / "plan" / "SKILL.md").read_text())
    assert "Impact checks" in t and "privacy:" in t and "security:" in t and "regression:" in t and "ask_classes" in t


def test_implement_explains_llm_evals_without_stopping():
    t = re.sub(r"\s+", " ", (PLUGIN / "skills" / "implement" / "SKILL.md").read_text())
    assert "llm_evals" in t and "unverified" in t and "Never read or print a credential" in t


def test_local_verify_explains_the_local_stack_attempt_record():
    t = re.sub(r"\s+", " ", (PLUGIN / "skills" / "local-verify" / "SKILL.md").read_text())
    assert "task local-attempt" in t and "It is a record, not a question" in t


def test_ship_mentions_the_outcome_record():
    t = re.sub(r"\s+", " ", (PLUGIN / "skills" / "ship" / "SKILL.md").read_text())
    assert "shipwright outcome KEY" in t


def test_epics_are_broken_down_not_asked_about():
    for rel in (("skills", "ship", "SKILL.md"), ("agents", "chief.md"), ("skills", "surface-map", "SKILL.md")):
        t = re.sub(r"\s+", " ", PLUGIN.joinpath(*rel).read_text())
        assert "surface next" in t or "surface-map" in t, rel
    assert "ask which child tickets" not in (PLUGIN / "scripts" / "ticket.py").read_text()
    assert "all open children" not in re.sub(r"\s+", " ", (PLUGIN / "agents" / "chief.md").read_text())
