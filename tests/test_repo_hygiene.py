"""Nothing that must not be in this repo may be committed: secret-shaped strings, real email addresses, customer names or org ids.
Scans every tracked file. The repo is private but lives outside the company org (see the project history in TODO.md and git2026-11-10-fix-plan.md, item R1)."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELF = "tests/test_repo_hygiene.py"
SECRET = re.compile(
    r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[bpas]-[0-9A-Za-z-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|"
    r"Bearer [A-Za-z0-9._-]{25,}|\bsk-[A-Za-z0-9]{20,}|(?:api[_-]?key|token|password|secret)[\"']?\s*[:=]\s*[\"'][A-Za-z0-9/+_.-]{16,}[\"']")
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+(com|net|org|io|dev|ai)\b")
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.invalid", "users.noreply.github.com", "noreply.anthropic.com", "anthropic.com", "t.t")
# customer and person identifiers, written so this file does not match itself
CUSTOMERS = re.compile("|".join(["p" + "nc", "credit " + "agricole", "alle" + "gis", "c\\." + "obrien", "org[ -]?7" + "75\\b", "org[ -]?12" + "07\\b"]), re.I)


def _tracked_text_files():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    for rel in out:
        if rel == SELF or rel.endswith((".png", ".jpg", ".lock", ".pyc")):
            continue
        p = ROOT / rel
        try:
            yield rel, p.read_text(errors="strict")
        except (UnicodeDecodeError, OSError):
            continue


def test_no_secret_shaped_strings_are_committed():
    hits = [(rel, m.group(0)[:30]) for rel, t in _tracked_text_files() for m in SECRET.finditer(t)]
    assert not hits, hits[:5]


def test_no_real_email_addresses_are_committed():
    bad = []
    for rel, t in _tracked_text_files():
        for m in EMAIL.finditer(t):
            if not any(m.group(0).lower().endswith(d) for d in ALLOWED_EMAIL_DOMAINS):
                bad.append((rel, m.group(0)))
    assert not bad, bad[:5]


def test_no_customer_names_or_org_ids_are_committed():
    hits = [(rel, m.group(0)) for rel, t in _tracked_text_files() for m in CUSTOMERS.finditer(t)]
    assert not hits, hits[:5]


def test_the_scan_can_fail(tmp_path):
    assert SECRET.search("token = \"" + "a" * 20 + "\"") and SECRET.search("ghp_" + "A" * 24)
    assert EMAIL.search("someone@company.com") and not EMAIL.search("n@router.get")
    assert CUSTOMERS.search("org 7" + "75") and CUSTOMERS.search("P" + "NC")
