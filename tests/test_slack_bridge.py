import importlib.util
import json
import stat
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "driver"))
spec = importlib.util.spec_from_file_location("slack_bridge", ROOT / "plugins" / "shipwright" / "driver" / "slack_bridge.py")
sb = importlib.util.module_from_spec(spec)
sys.modules["slack_bridge"] = sb
spec.loader.exec_module(sb)
drv = sb.drv

FAKE = (ROOT / "tests" / "test_driver.py").read_text().split('FAKE = """')[1].split('"""')[0]


class FakeSlack:
    def __init__(self):
        self.history, self.replies, self.posted, self.n = [], [], [], 0

    def __call__(self, url, data, token):
        from urllib.parse import parse_qs

        m, p = url.rsplit("/", 1)[1], {k: v[0] for k, v in parse_qs(data.decode()).items()}
        if m == "conversations.history":
            return {"ok": True, "messages": [x for x in self.history if float(x["ts"]) > float(p["oldest"])]}
        if m == "conversations.replies":
            return {"ok": True, "messages": self.replies}
        if m == "chat.postMessage":
            self.n += 1
            ts = "%d.%06d" % (2000000000 + self.n, self.n)
            self.posted.append({"ts": ts, **p})
            return {"ok": True, "ts": ts}
        return {"ok": False, "error": "unknown_method"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    fake = tmp_path / "claude"
    fake.write_text(FAKE)
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    for k, v in {"SHIPWRIGHT_HOME": str(tmp_path / "home"), "SHIPWRIGHT_CLAUDE": str(fake), "SLACK_BOT_TOKEN": "xoxb-test",
                 "SHIPWRIGHT_SLACK_CHANNEL": "C1", "SHIPWRIGHT_SLACK_APPROVERS": "U1=Praveen,U2=Madhuri", "SHIPWRIGHT_SLACK_CWD": str(tmp_path)}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("SHIPWRIGHT_NOTIFY_CMD", raising=False)
    monkeypatch.delenv("SHIPWRIGHT_APPROVERS", raising=False)
    (tmp_path / "home").mkdir()
    sb._save_state({"cursor": "1000000000.000000"})
    return tmp_path


def test_only_an_approver_message_starting_with_ship_starts_a_run(env):
    s = FakeSlack()
    s.history = [{"ts": "1500000000.000001", "user": "U1", "text": "ship PD-1 add farewell()"},
                 {"ts": "1500000001.000001", "user": "U9", "text": "ship PD-2 evil"},
                 {"ts": "1500000002.000001", "user": "U1", "text": "just chatting"}]
    acted = sb.poll_once(s, background=False)
    assert len(acted) == 1 and acted[0].startswith("start ")
    run = drv.load(acted[0].split()[1])
    assert "PD-1" in run["prompt"] and "Requested in Slack by Praveen" in run["prompt"] and "PD-2" not in run["prompt"]
    assert run["slack"]["thread_ts"] == "1500000000.000001"  # the trigger message is the thread
    assert s.posted[0]["thread_ts"] == "1500000000.000001"


def test_fail_closed_without_approvers_or_token(env, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_SLACK_APPROVERS", "")
    s = FakeSlack()
    s.history = [{"ts": "1500000000.000001", "user": "U1", "text": "ship x"}]
    assert sb.poll_once(s) == [] and not s.posted
    monkeypatch.setenv("SHIPWRIGHT_SLACK_APPROVERS", "U1=Praveen")
    monkeypatch.delenv("SLACK_BOT_TOKEN")
    with pytest.raises(ValueError, match="SLACK_BOT_TOKEN"):
        sb.poll_once(None)


def test_checkpoint_is_posted_then_only_a_later_approver_reply_answers(env):
    s = FakeSlack()
    s.history = [{"ts": "1500000000.000001", "user": "U1", "text": "ship PD-1 add farewell()"}]
    run_id = sb.poll_once(s, background=False)[0].split()[1]
    run = drv.load(run_id)
    assert run["status"] == "awaiting_human"
    sb.relay_checkpoint(run, s)
    awaiting = drv.load(run_id)["slack"]["awaiting_ts"]
    assert "needs you" in s.posted[-1]["text"] and s.posted[-1]["thread_ts"] == "1500000000.000001"
    old = {"ts": "1500000000.500000", "user": "U1", "text": "an OLD message before the checkpoint"}
    outsider = {"ts": "%.6f" % (float(awaiting) + 1), "user": "U9", "text": "approved!"}
    bot = {"ts": "%.6f" % (float(awaiting) + 2), "user": "U1", "bot_id": "B1", "text": "bot echo"}
    s.replies = [old, outsider, bot]
    s.history = []
    assert sb.poll_once(s, background=False) == []  # stale, unauthorized and bot messages never answer
    s.replies.append({"ts": "%.6f" % (float(awaiting) + 3), "user": "U2", "text": "skip research, one-liner"})
    acted = sb.poll_once(s, background=False)
    assert acted == ["answer %s by Madhuri" % run_id]
    rec = json.loads((drv.runs_dir() / run_id / "answers.jsonl").read_text().splitlines()[0])
    assert rec["by"] == "Madhuri" and rec["text"] == "skip research, one-liner"
    assert drv.load(run_id)["status"] == "done"


def test_notify_line_posts_status_changes_in_the_thread(env):
    s = FakeSlack()
    run = drv.new_run("x", str(env), dict(drv.DEFAULT_LIMITS))
    run["slack"] = {"channel": "C1", "thread_ts": "1500000000.000001"}
    run["status"] = "failed"
    drv.save_meta(run)
    sb.notify_line("[2026-11-05 10:00:00] %s: failed: error_max_turns" % run["id"], s)
    assert s.posted[0]["thread_ts"] == "1500000000.000001" and "failed" in s.posted[0]["text"]
    sb.notify_line("garbage", s)
    assert len(s.posted) == 1


def test_slack_errors_surface():
    with pytest.raises(ValueError, match="channel_not_found"):
        import os
        os.environ["SLACK_BOT_TOKEN"] = "x"
        sb.api("chat.postMessage", {}, lambda u, d, t: {"ok": False, "error": "channel_not_found"})
