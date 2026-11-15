"""The repo's review rules are read BEFORE writing, and the comment rule is stated where code is written (PD-137191: a Maestro review rule was applied only after the diff, and only in part)."""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "plugins" / "shipwright"


def text(rel):
    return re.sub(r"\s+", " ", (PLUGIN / rel).read_text()).lower()


def test_the_stack_experts_treat_the_repo_review_rules_as_write_rules():
    for name in ("dotnet-expert", "fastapi-expert", "angular-nx-expert"):
        t = text("agents/%s.md" % name)
        assert "the repo's review rules are write rules" in t and "read their rule files before you write" in t, name
        assert "the rule wins over the sibling" in t, name
        assert "no ticket keys, no section banners" in t and "no xml or doc summary on a method" in t, name
        assert "comment density and" not in t, name                       # matching a sibling's comment density is what produced the noise


def test_the_other_writers_and_the_briefs_carry_the_comment_rule():
    for name in ("test-author", "implementer"):
        t = text("agents/%s.md" % name)
        assert "no ticket keys, no section banners" in t and "review rule files the brief names" in t, name
    impl = text("skills/implement/SKILL.md")
    assert "names the repo's review skills and their rule files" in impl and "the first diff must already follow them" in impl
    chief = text("agents/chief.md")
    assert "names the repo's review skills with their rule files" in chief and "no ticket keys, banners or method-level xml summaries" in chief
