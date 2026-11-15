"""The LLM expert exists, measures instead of claiming, and is wired into the plan and the chief."""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "plugins" / "shipwright"


def norm(rel):
    return re.sub(r"\s+", " ", (PLUGIN / rel).read_text())


def test_llm_expert_rules():
    t = norm("agents/llm-expert.md")
    assert t.startswith("--- name: llm-expert")
    for need in ("str.format", "measure, do not claim", "15 per prompt", "read every reply", "benign controls", "Never write \"fixed\" for something you only reworded", "never print or store a key", "py-agent-graph-reviewer"):
        assert need in t, need


def test_plan_and_chief_route_prompt_surfaces_to_it():
    assert "llm-expert" in norm("skills/plan/SKILL.md") and "llm-expert" in norm("agents/chief.md")
