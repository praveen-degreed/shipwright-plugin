import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "scripts"))
import doctor  # noqa: E402


def fake_run(gh_ok=True):
    def run(cmd, **k):
        return subprocess.CompletedProcess(cmd, 0 if (cmd[:2] != ["gh", "auth"] or gh_ok) else 1, stdout="", stderr="")
    return run


def test_a_machine_with_everything_is_ready_and_a_secret_is_never_printed(tmp_path):
    for r in doctor.KNOWN_REPOS:
        (tmp_path / "repos" / r / ".git").mkdir(parents=True)
    env = {"JIRA_API_TOKEN": "s3cr3t-value-123", "SHIPWRIGHT_REPOS_ROOT": str(tmp_path / "repos"), "SHIPWRIGHT_HOME": str(tmp_path / "home")}
    rows = doctor.checks(env=env, which=lambda n: "/usr/bin/" + n, run=fake_run(), py=(3, 12, 1))
    text = doctor.render(rows)
    assert all(r["state"] == "ok" for r in rows) and text.rstrip().endswith("READY")
    assert "s3cr3t-value-123" not in text and "s3cr3t-value-123" not in json.dumps(rows)              # only "set" / "not set"
    assert [r["detail"] for r in rows if r["name"] == "JIRA_API_TOKEN"] == ["set"]


def test_a_missing_required_tool_makes_it_not_ready_and_an_optional_one_only_warns(tmp_path):
    env = {"SHIPWRIGHT_REPOS_ROOT": str(tmp_path / "none"), "SHIPWRIGHT_HOME": str(tmp_path / "home")}
    rows = doctor.checks(env=env, which=lambda n: None, run=fake_run(), py=(3, 8, 0))
    by = {r["name"]: r for r in rows}
    assert by["python 3.9+"]["state"] == "missing" and by["git"]["state"] == "missing" and by["repo clones"]["state"] == "missing"
    assert by["jira CLI"]["state"] == "warn" and by["pwsh"]["state"] == "warn"                          # optional: limits a workflow, does not block
    assert "NOT READY" in doctor.render(rows) and by["git"]["fix"]


def test_gh_installed_but_not_logged_in_is_missing_with_a_fix(tmp_path):
    env = {"SHIPWRIGHT_REPOS_ROOT": str(tmp_path), "SHIPWRIGHT_HOME": str(tmp_path / "h")}
    rows = doctor.checks(env=env, which=lambda n: "/x/" + n, run=fake_run(gh_ok=False), py=(3, 11, 0))
    gh = next(r for r in rows if r["name"] == "gh logged in")
    assert gh["state"] == "missing" and "gh auth login" in gh["fix"] and gh["detail"] == "installed, not logged in"
