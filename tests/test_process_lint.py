"""Process lint: the skills and agents must not name commands, skills or agents that do not exist, and the rules that were found in conflict must stay stated once.
Found by the conflict audit of 2026-11-16 (about twenty contradictions between ship, chief, bug, feature, plan, triage and the hooks)."""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "plugins" / "shipwright"
DOCS = sorted((PLUGIN / "skills").glob("**/*.md")) + sorted((PLUGIN / "agents").glob("*.md"))
SCRIPTS = "\n".join(p.read_text() for p in (PLUGIN / "scripts").glob("*.py"))
SW = (PLUGIN / "scripts" / "sw.py").read_text()
TEXT = {p: re.sub(r"\s+", " ", p.read_text()) for p in DOCS}


def test_every_shipwright_command_named_in_a_skill_or_agent_exists():
    bad = []
    for p, t in TEXT.items():
        for m in re.finditer(r"`shipwright ([a-z][a-z-]*)(?: ([a-z][a-z-]*))?", t):
            first, second = m.group(1), m.group(2)
            if '"%s"' % first not in SCRIPTS:
                bad.append((p.name, "shipwright " + first))
            elif first == "task" and second and '"%s"' % second not in SW:
                bad.append((p.name, "shipwright task " + second))
    assert bad == [], bad


def test_every_skill_and_agent_referenced_exists():
    names = {p.parent.name for p in (PLUGIN / "skills").glob("*/SKILL.md")} | {p.stem for p in (PLUGIN / "agents").glob("*.md")}
    missing = [(p.name, n) for p, t in TEXT.items() for n in re.findall(r"shipwright:([a-z][a-z-]*)", t) if n not in names]
    assert missing == [], missing


BANNED = [
    "Or tell the human what is blocking", "two clean rounds", "five rounds", "at triage for a bug, at the start", "Ask only at triage", "Ask only in step 1",
    "apply the answer when it arrives", "fold the answer in when it arrives", "a product or privacy choice, a scope call", "local stack or staging", "(local or staging)",
    "task pr-update --push` refreshes", "triage/<key>/triage.md", "stop and ask", "leave the rest as listed gaps", "Per repo, in its own worktree",
]


def test_the_phrases_found_in_conflict_do_not_come_back():
    hay = {p.name: t for p, t in TEXT.items()}
    hay["finish_gate.py"] = (PLUGIN / "scripts" / "finish_gate.py").read_text()
    hay["prompt_hint.py"] = (PLUGIN / "scripts" / "prompt_hint.py").read_text()
    hits = [(n, b) for n, t in hay.items() for b in BANNED if b in t]
    assert hits == [], hits


def test_each_rule_is_stated_once_where_it_belongs():
    ship, plan, bug, feature = (TEXT[PLUGIN / "skills" / s / "SKILL.md"] for s in ("ship", "plan", "bug", "feature"))
    chief = TEXT[PLUGIN / "agents" / "chief.md"]
    assert "exactly once" in ship and "worktree and `task init` first" in ship                       # the order of worktree and task init
    assert "in the final message after the draft PR is open, never mid-run" in ship                  # when an ask-class question is written
    assert "one plan review, then at most two fix rounds" in plan                                    # the plan-review limit
    assert "shipwright:plan" in feature and "five" not in feature.split("Review the design and plan")[1][:900]
    assert "not staging" in TEXT[PLUGIN / "agents" / "api-verifier.md"]                              # API checks run on the local stack
    assert "task init" in bug and "exactly once" in bug or "Record the task, once" in bug
    assert "`task need-human`" in chief or "task need-human" in chief
