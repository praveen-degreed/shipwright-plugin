import importlib.util
import json
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "driver"))
spec = importlib.util.spec_from_file_location("jira_listener", ROOT / "plugins" / "shipwright" / "driver" / "jira_listener.py")
jl = importlib.util.module_from_spec(spec)
sys.modules["jira_listener"] = jl
spec.loader.exec_module(jl)
drv = jl.drv

FAKE = (ROOT / "tests" / "test_driver.py").read_text().split('FAKE = """')[1].split('"""')[0]


class FakeJira:
    def __init__(self):
        self.issues, self.comments, self.posted = {}, {}, []

    def __call__(self, cmd, **k):
        a = cmd[1:]
        if a[:2] == ["issue", "list"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="\n".join(self.issues), stderr="")
        if a[:2] == ["issue", "view"]:
            raw = {"key": a[2], "fields": dict(self.issues[a[2]], comment={"comments": self.comments.get(a[2], [])})}
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(raw), stderr="")
        if a[:3] == ["issue", "comment", "add"]:
            self.posted.append((a[3], a[4]))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="unexpected")


@pytest.fixture
def env(tmp_path, monkeypatch):
    fake = tmp_path / "claude"
    fake.write_text(FAKE)
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    for k, v in {"SHIPWRIGHT_HOME": str(tmp_path / "home"), "SHIPWRIGHT_CLAUDE": str(fake), "SHIPWRIGHT_JIRA_PROJECT": "PD",
                 "SHIPWRIGHT_JIRA_APPROVERS": "Praveen Kumar=Praveen,Madhuri Patil=Madhuri", "SHIPWRIGHT_JIRA_CWD": str(tmp_path)}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("SHIPWRIGHT_NOTIFY_CMD", raising=False)
    monkeypatch.delenv("SHIPWRIGHT_APPROVERS", raising=False)
    (tmp_path / "home").mkdir()
    return tmp_path


def test_only_a_labelled_ticket_owned_by_an_approver_starts_a_run(env):
    j = FakeJira()
    j.issues = {"PD-1": {"reporter": {"displayName": "Praveen Kumar"}, "assignee": None},
                "PD-2": {"reporter": {"displayName": "Mallory"}, "assignee": {"displayName": "Someone Else"}},
                "PD-3": {"reporter": {"displayName": "Mallory"}, "assignee": {"displayName": "Madhuri Patil"}}}
    acted = jl.poll_once(j, background=False)
    assert sorted(a.split()[1] for a in acted) == ["PD-1", "PD-3"]  # PD-2 has no approver attached
    run = drv.load([a.split()[2] for a in acted if "PD-1" in a][0])
    assert "PD-1" in run["prompt"] and "requested through Jira by Praveen" in run["prompt"] and run["jira"]["key"] == "PD-1"
    assert any(k == "PD-1" and "Started" in t for k, t in j.posted)
    assert jl.poll_once(j, background=False) == []  # already started: not started twice


def test_fail_closed_without_approvers_or_project(env, monkeypatch):
    j = FakeJira()
    j.issues = {"PD-1": {"reporter": {"displayName": "Praveen Kumar"}}}
    monkeypatch.setenv("SHIPWRIGHT_JIRA_APPROVERS", "")
    assert jl.poll_once(j) == [] and not j.posted
    monkeypatch.setenv("SHIPWRIGHT_JIRA_APPROVERS", "Praveen Kumar=Praveen")
    monkeypatch.setenv("SHIPWRIGHT_JIRA_PROJECT", "")
    assert jl.poll_once(j) == []


def test_checkpoint_comment_then_only_a_later_approver_comment_answers(env):
    j = FakeJira()
    j.issues = {"PD-1": {"reporter": {"displayName": "Praveen Kumar"}}}
    run_id = jl.poll_once(j, background=False)[0].split()[2]
    meta = drv.load(run_id)
    assert meta["status"] == "awaiting_human"
    jl.relay_checkpoint(meta, j)
    posted = [t for k, t in j.posted if "Needs you" in t]
    assert posted and posted[0].startswith("[shipwright %s]" % run_id) and "3 questions" in posted[0]
    after = time.time() + 5
    stamp = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S.000+0000", time.localtime(t))  # noqa: E731
    j.comments["PD-1"] = [
        {"created": stamp(after - 3600), "author": {"displayName": "Praveen Kumar"}, "body": "an OLD comment before the checkpoint"},
        {"created": stamp(after), "author": {"displayName": "Mallory"}, "body": "approved!"},
        {"created": stamp(after + 1), "author": {"displayName": "Praveen Kumar"}, "body": "[shipwright %s] the bot's own comment" % run_id},
    ]
    assert jl.poll_once(j, background=False) == []  # stale, unauthorized and the bot's own comment never answer
    j.comments["PD-1"].append({"created": stamp(after + 2), "author": {"displayName": "Madhuri Patil"}, "body": "skip research, one-liner"})
    acted = jl.poll_once(j, background=False)
    assert acted == ["answer %s by Madhuri" % run_id]
    rec = json.loads((drv.runs_dir() / run_id / "answers.jsonl").read_text().splitlines()[0])
    assert rec["by"] == "Madhuri" and rec["text"] == "skip research, one-liner"


def test_notify_line_comments_status_changes_on_the_ticket(env):
    j = FakeJira()
    run = drv.new_run("x", str(env), dict(drv.DEFAULT_LIMITS))
    run["jira"], run["status"] = {"key": "PD-9"}, "failed"
    drv.save_meta(run)
    jl.notify_line("[2026-11-05 10:00:00] %s: failed: error_max_turns" % run["id"], j)
    assert j.posted and j.posted[0][0] == "PD-9" and "failed" in j.posted[0][1]
    jl.notify_line("garbage", j)
    assert len(j.posted) == 1
