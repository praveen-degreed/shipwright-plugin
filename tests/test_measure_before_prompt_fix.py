"""A prompt or guardrail change is measured on main before it is designed, and grant text needs a measured need."""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "plugins" / "shipwright"


def norm(rel):
    return re.sub(r"\s+", " ", (PLUGIN / rel).read_text())


def test_plan_requires_a_replay_on_main_and_the_narrowest_edit():
    t = norm("skills/plan/SKILL.md")
    for need in ("4. **A prompt, guardrail or model-behaviour change", "measured before it is designed", "narrow a definition or a scope", "text that GRANTS new behaviour", "ask-class decision with the measurement as its evidence", "If `main` already behaves correctly in the replay", "five times the source lines", "Existing PRs for the same ticket do not set the scope"):
        assert need in t, need


def test_triage_never_calls_model_behaviour_high_confidence_from_reading():
    t = norm("skills/triage/SKILL.md")
    assert "12. **Behaviour of a model" in t and "never \"high confidence\" from reading" in t and "the cause is not established" in t


def test_chief_and_llm_expert_measure_first():
    c, e = norm("agents/chief.md"), norm("agents/llm-expert.md")
    assert "replay on `main`" in c and "Verify the replay yourself" in c
    for need in ("Measure on the base BEFORE you design the edit", "GRANTS new behaviour", "no change shown to be needed", "An existing PR for the ticket does not set the scope"):
        assert need in e, need
