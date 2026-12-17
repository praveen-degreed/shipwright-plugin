"""A stacked breakdown item's branch and PR title carry the Jira ticket it delivers, not Shipwright's internal key (NEW-11, 2026-12-17):
`shipwright/NEW-11-W2` has no Jira key and the repo's PR title rule wants one."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import checks  # noqa: E402
import common  # noqa: E402
import journey  # noqa: E402
import sw  # noqa: E402


def _breakdown(home, key="NEW-11"):
    d = home / "surfaces"
    d.mkdir(parents=True, exist_ok=True)
    (d / ("%s.json" % key)).write_text(json.dumps({"work_items": [
        {"id": "W1", "repo": "r", "tickets": ["PD-141459"]},
        {"id": "W2", "repo": "r", "tickets": ["PD-141797"]},
        {"id": "W3", "repo": "r", "tickets": ["PD-1", "PD-2"]},
        {"id": "W4", "repo": "r"},
    ]}))


def test_an_item_with_one_jira_ticket_is_named_for_it_and_the_others_keep_the_old_name(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    _breakdown(tmp_path)
    jira = journey.item_jira_of
    assert jira("NEW-11", "W2") == "PD-141797" and jira("NEW-11", "W1") == "PD-141459"
    assert jira("NEW-11", "W3") == "" and jira("NEW-11", "W4") == "" and jira("NEW-11", "W9") == "" and jira("NEW-12", "W1") == ""
    assert common.branch_for("NEW-11", "W2", jira="PD-141797") == "shipwright/PD-141797"
    assert common.branch_for("NEW-11", "W3") == "shipwright/NEW-11-W3"            # several tickets: the old name
    assert common.branch_for("PD-5", "W1") == "shipwright/PD-5-W1"
    assert journey.item_branch("NEW-11", "W2", "stacked", "PD-141797") == "shipwright/PD-141797"
    assert journey.item_branch("NEW-11", "W2", "whole", "PD-141797") == "shipwright/NEW-11"   # one branch for the repo's items
    assert common.key_of_branch("shipwright/PD-141797") == "PD-141797"


def test_worktree_new_for_an_item_uses_the_ticket_branch(tmp_path, monkeypatch):
    import worktree
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    _breakdown(tmp_path)
    seen = []
    monkeypatch.setattr(worktree, "preflight", lambda clone, key, branch, **k: seen.append(branch) or ["stop"])
    monkeypatch.setattr(worktree, "_git", lambda *a, **k: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    monkeypatch.setattr(worktree, "repos_root", lambda: tmp_path)
    (tmp_path / "r" / ".git").mkdir(parents=True)
    for item in ("W2", "W3"):
        with pytest.raises(ValueError):
            worktree.new("r", "NEW-11", item=item)
    assert seen == ["shipwright/PD-141797", "shipwright/NEW-11-W3"]


def test_the_item_worktree_check_accepts_the_ticket_branch(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    _breakdown(tmp_path / "home")
    import subprocess
    g = lambda *a, cwd=tmp_path: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)  # noqa: E731
    main = tmp_path / "main"
    main.mkdir()
    g("init", "-q", cwd=main)
    g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x", cwd=main)
    wt = tmp_path / "wt"
    g("worktree", "add", "-q", "-b", "shipwright/PD-141797", str(wt), cwd=main)
    assert sw.not_its_worktree(wt, "NEW-11", item="W2") == ""
    assert sw.not_its_worktree(wt, "NEW-11", item="W1") != ""      # W1 delivers another ticket
    assert sw.not_its_worktree(wt, "NEW-11") != ""


def test_the_pr_title_may_start_with_the_items_jira_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    _breakdown(tmp_path)
    monkeypatch.setattr(sw, "pr_key", lambda t: t["ticket"])
    t = {"ticket": "NEW-11", "item": "W2", "breakdown": "NEW-11"}
    sw.title_key_check(t, "PD-141797: add the route")
    sw.title_key_check(t, "[PD-141797] add the route")
    sw.title_key_check(t, "NEW-11: add the route")
    with pytest.raises(ValueError, match="PD-141797"):
        sw.title_key_check(t, "PD-141459: wrong ticket")
    with pytest.raises(ValueError):                                  # an item with several tickets has no Jira key to accept
        sw.title_key_check(dict(t, item="W3"), "PD-1: x")


def test_only_real_jira_keys_name_a_branch():
    assert common.item_jira({"tickets": ["PD-1"]}) == "PD-1" and common.item_jira({"tickets": ["pd-1"]}) == "PD-1"
    assert common.item_jira({"tickets": ["NEW-3"]}) == "" and common.item_jira({"tickets": "PD-1"}) == "" and common.item_jira({}) == ""
    assert common.item_jira({"tickets": ["PD-1", "PD-1"]}) == "PD-1"          # the same ticket twice is one ticket
