"""The executable audit must agree with docs/audit-bug.md. When a missing step gets built, its probe flips and this test fails until the doc is updated."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("audit_bug", ROOT / "tests" / "audit_bug.py")
audit = importlib.util.module_from_spec(spec)
sys.modules["audit_bug"] = audit
spec.loader.exec_module(audit)


def test_every_probe_runs_and_none_fails_or_disagrees_with_the_doc():
    rows = audit.run_all()
    assert len(rows) == 22
    assert not [r for r in rows if r["verdict"] == "FAIL"], [r for r in rows if r["verdict"] == "FAIL"]
    assert not [r for r in rows if not r["agrees"]], [(r["step"], r["claimed"], r["verdict"]) for r in rows if not r["agrees"]]
