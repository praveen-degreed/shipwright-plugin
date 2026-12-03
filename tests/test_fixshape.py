import subprocess
import sys

import pytest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))
import fixshape  # noqa: E402
import sw  # noqa: E402
import taskstate  # noqa: E402

FACADE = "src/voice-facade.service.ts"
CHECKIN = "src/check-in.component.ts"

BASE_FACADE = """export class VoiceFacadeService {
  public stopVoiceCall(callDisconnectedBeforeConnect = false): void {
    this.voice.stopConversation(callDisconnectedBeforeConnect);
  }
}
"""
# the first PR 5031 fix, rejected: a second method beside the old one, a private wrapper and literal flags in a sibling component
REJECTED_FACADE = """export class VoiceFacadeService {
  public stopVoiceCall(callDisconnectedBeforeConnect = false): void {
    this.voice.stopConversation(callDisconnectedBeforeConnect);
  }

  public stopAnyVoiceCall(): void {
    const isConnecting = !this.callStarted() && this.voice.callInitiated();
    this.stopVoiceCall(isConnecting);
  }
}
"""
REJECTED_CHECKIN = """export class CheckInComponent {
  public ngOnDestroy(): void {
    this.stopAnyVoiceCall();
  }

  private stopAnyVoiceCall(): void {
    this.voiceFacade.stopVoiceCall(true);
  }

  public leave(): void {
    this.voiceFacade.stopVoiceCall(false);
  }
}
"""
# the accepted fix: one method decides, every caller makes one plain call
ACCEPTED_FACADE = """export class VoiceFacadeService {
  public stopVoiceCall(): void {
    const isConnecting = !this.callStarted() && this.voice.callInitiated();
    this.voice.stopConversation(isConnecting);
  }

  public startVoiceCall(): void {
    this.voice.startConversation();
  }

  public setOpen(isOpen: boolean): void {
    this.isOpen.set(false);
  }
}
"""
ACCEPTED_CHECKIN = """export class CheckInComponent {
  public ngOnDestroy(): void {
    this.voiceFacade.stopVoiceCall();
  }
}
"""


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *a], capture_output=True, text=True, check=True)


def make(tmp_path):
    repo = tmp_path / "r"
    (repo / "src").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / FACADE).write_text(BASE_FACADE)
    git(repo, "add", "."), git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "work")
    return repo


def write(repo, facade, checkin):
    (repo / FACADE).write_text(facade)
    (repo / CHECKIN).write_text(checkin)


def test_the_rejected_pr_5031_fix_is_caught(tmp_path):
    repo = make(tmp_path)
    write(repo, REJECTED_FACADE, REJECTED_CHECKIN)
    f = "\n".join(fixshape.check(repo, "main"))
    assert "%s:6 `stopAnyVoiceCall` added next to `stopVoiceCall` (:2)" % FACADE in f
    assert "%s:6 `stopAnyVoiceCall` wraps `stopVoiceCall` (:7)" % CHECKIN in f
    assert "%s:7 `stopVoiceCall(true|false)` called with a literal flag (also :11)" % CHECKIN in f


def test_the_accepted_pr_5031_fix_is_clean(tmp_path):
    repo = make(tmp_path)
    write(repo, ACCEPTED_FACADE, ACCEPTED_CHECKIN)
    assert fixshape.check(repo, "main") == []


def test_an_added_boolean_parameter_is_reported_but_not_on_an_unchanged_line(tmp_path):
    repo = make(tmp_path)
    (repo / FACADE).write_text(BASE_FACADE.replace("  }\n}", "  }\n\n  public endCall(wasConnecting: boolean): void {\n    this.done();\n  }\n}"))
    f = fixshape.check(repo, "main")
    assert f == ["%s:6 `endCall` takes a boolean parameter: if the method can read that fact itself, drop the parameter" % FACADE]


def test_specs_and_value_calls_are_not_reported():
    diff = ("+++ b/src/a.component.spec.ts\n@@ -0,0 +1,1 @@\n+    service.stopVoiceCall(true);\n"
            "+++ b/src/b.component.ts\n@@ -0,0 +1,2 @@\n+    this.isOpen.set(false);\n+    this.form.markAsTouched(true);\n")
    files = {"src/b.component.ts": "    this.isOpen.set(false);\n    this.form.markAsTouched(true);\n"}
    assert fixshape.analyze(diff, files.get) == []


def test_names_that_only_share_first_and_last_word_are_not_twins():
    assert fixshape.within("stopVoiceCall", "stopAnyVoiceCall")
    assert not fixshape.within("getUserName", "getCourseName")
    assert not fixshape.within("startVoiceCall", "stopVoiceCall")


def test_an_unresolvable_base_fails_closed(tmp_path):
    repo = make(tmp_path)
    f = fixshape.check(repo, "origin/nope")
    assert len(f) == 1 and "cannot be resolved" in f[0]


def test_task_gates_runs_fix_shape_and_an_override_is_recorded_and_listed(tmp_path, monkeypatch, capsys):
    repo = make(tmp_path)
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(sw, "playbook_for", lambda d: {"repo": "demo", "base_branch": "main", "gates": [{"name": "ok", "cmd": "true"}]})
    monkeypatch.chdir(repo)
    assert sw._task_cmd(["task", "init", "PD-78", "--kind", "bug"]) == 0
    write(repo, REJECTED_FACADE, REJECTED_CHECKIN)
    capsys.readouterr()
    sw._task_cmd(["task", "gates"])
    out = capsys.readouterr().out
    assert "fix-shape: FAIL" in out and "stopAnyVoiceCall" in out and "--allow --reason" in out
    t = taskstate.find_task(repo)[1]
    assert t["gates"]["fix-shape"]["exit"] == 1 and "fix-shape" in t["required_gates"]
    with pytest.raises(ValueError, match="--reason"):
        sw._task_cmd(["task", "fix-shape", "--allow"])
    assert sw._task_cmd(["task", "fix-shape", "--allow", "--reason", "the flag is the learner's choice"]) == 0
    capsys.readouterr()
    sw._task_cmd(["task", "gates"])
    assert "fix-shape: pass (overridden)" in capsys.readouterr().out
    t = taskstate.find_task(repo)[1]
    assert t["gates"]["fix-shape"]["exit"] == 0
    body = sw.pr_body(t)
    assert "Second entry point or caller flag kept on purpose" in body and "the learner's choice" in body
