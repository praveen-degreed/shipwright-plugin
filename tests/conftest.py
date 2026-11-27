import pytest


@pytest.fixture(autouse=True)
def _isolated_shipwright_home(tmp_path_factory, monkeypatch):
    """No test may write into the person's real ~/.shipwright (task snapshots, lessons, runs): every test gets its own home unless it sets one."""
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path_factory.mktemp("sw_home")))
    monkeypatch.setenv("SHIPWRIGHT_REPOS_ROOT", str(tmp_path_factory.mktemp("no_repos")))   # never search the person's real clones
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)   # a test run inside a Claude session is not a Shipwright run
    monkeypatch.setenv("SHIPWRIGHT_GH_ORG", "")                     # never search GitHub for open PRs
    monkeypatch.setenv("SHIPWRIGHT_TASK_ANYWHERE", "1")             # fixtures start tasks in plain temp folders; test_digest checks the real rule
    monkeypatch.setenv("SHIPWRIGHT_WATCH", "off")                   # never start the run watcher from a test
