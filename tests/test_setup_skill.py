"""The setup skill must stay a hand-over of safe steps: it names the real commands and never asks for a secret."""
import re
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "skills" / "setup" / "SKILL.md"


def text():
    return re.sub(r"\s+", " ", SKILL.read_text())


def test_setup_names_the_real_commands():
    t = text()
    for need in ("shipwright doctor", "shipwright profile add", "shipwright browser check", "agent-browser auth save", "--password-stdin", "claude plugin update shipwright@degreed-harness"):
        assert need in t, need


def test_setup_never_handles_a_secret():
    t = text()
    for need in ("never ask them to paste a secret", "install nothing", "sign in to nothing"):
        assert need in t, need
    assert "wait for" not in t.lower()


def test_browser_verify_lists_the_extra_evidence_commands():
    t = re.sub(r"\s+", " ", (SKILL.parent.parent / "browser-verify" / "SKILL.md").read_text())
    for need in ("## 4b.", "agent-browser a11y".replace("agent-browser ", ""), "diff screenshot --baseline", "network requests", "never a raw query string"):
        assert need in t, need
