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
# the first PR 5031 fix, rejected: a second method beside the old one, and a sibling component with its own copy of the decision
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
    const isConnecting = !this.voiceFacade.callStarted() && this.voiceFacade.callInitiated();
    this.voiceFacade.stopVoiceCall(isConnecting);
  }

  public leave(): void {
    this.voiceFacade.stopVoiceCall(false);
  }

  public restart(): void {
    this.voiceFacade.stopVoiceCall();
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


def make(tmp_path, files=None):
    repo = tmp_path / "r"
    (repo / "src").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    for p, text in (files or {FACADE: BASE_FACADE}).items():
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        (repo / p).write_text(text)
    git(repo, "add", "."), git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "work")
    return repo


def write(repo, files):
    for p, text in files.items():
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        (repo / p).write_text(text)


def found(repo):
    return "\n".join(fixshape.check(repo, "main"))


def test_the_rejected_pr_5031_fix_is_caught_three_ways(tmp_path):
    repo = make(tmp_path)
    write(repo, {FACADE: REJECTED_FACADE, CHECKIN: REJECTED_CHECKIN})
    f = found(repo)
    assert "REPEAT %s:3 the decision `!this.voiceFacade.callStarted() && this.voiceFacade.callInitiated()` is also written at %s:7" % (CHECKIN, FACADE) in f
    assert "MODE %s:8 callers choose `stopVoiceCall`'s mode ((left out) at %s:12, false at %s:8)" % (CHECKIN, CHECKIN, CHECKIN) in f
    assert "TWIN %s:6 `stopAnyVoiceCall` added next to `stopVoiceCall` (:2) and picks its argument" % FACADE in f


def test_the_accepted_pr_5031_fix_is_clean(tmp_path):
    repo = make(tmp_path)
    write(repo, {FACADE: ACCEPTED_FACADE, CHECKIN: ACCEPTED_CHECKIN})
    assert fixshape.check(repo, "main") == []


def test_a_copy_under_a_different_name_is_still_the_same_decision(tmp_path):
    repo = make(tmp_path, {FACADE: ACCEPTED_FACADE})
    write(repo, {"src/roleplay/roleplay.component.ts": """export class RoleplayComponent {
  public haltCall(): void {
    if (!this.conversation.callStarted() && this.conversation.callInitiated()) {
      this.conversation.hangUp();
    }
  }
}
"""})
    assert "REPEAT src/roleplay/roleplay.component.ts:3 the decision `!this.conversation.callStarted() && this.conversation.callInitiated()` is also written at %s:3" % FACADE in found(repo)


def test_an_enum_mode_counts_when_the_method_branches_on_it_and_not_when_it_is_a_value(tmp_path):
    session = """export class SessionService {
  public endSession(kind: EndKind): void {
    if (kind === EndKind.Early) {
      this.discard();
    }
  }

  public trackEvent(type: EventType): void {
    this.analytics.send(type);
  }
}
"""
    repo = make(tmp_path, {"src/session.service.ts": session, "src/a.component.ts": "this.session.endSession(EndKind.Normal);\nthis.session.trackEvent(EventType.Open);\n"})
    write(repo, {"src/b.component.ts": "this.session.endSession(EndKind.Early);\nthis.session.trackEvent(EventType.Close);\n"})
    f = found(repo)
    assert "MODE src/b.component.ts:1 callers choose `endSession`'s mode (EndKind.Early at src/b.component.ts:1, EndKind.Normal at src/a.component.ts:1)" in f
    assert "trackEvent" not in f


def test_one_caller_passing_a_literal_is_not_a_mode(tmp_path):
    repo = make(tmp_path, {FACADE: ACCEPTED_FACADE})
    write(repo, {"src/home.component.ts": "export class Home {\n  public leave(): void {\n    this.router.exitToHome(true);\n  }\n}\n"})
    assert fixshape.check(repo, "main") == []


def test_python_repeat_and_keyword_mode(tmp_path):
    svc = "class Voice:\n    def stop_call(self, connecting=False):\n        if not self.started and self.initiated:\n            self.hang_up()\n        if connecting:\n            self.drop()\n"
    repo = make(tmp_path, {"app/voice.py": svc, "app/a.py": "voice.stop_call()\n"})
    write(repo, {"app/b.py": "def leave(voice):\n    if not voice.started and voice.initiated:\n        voice.stop_call(connecting=True)\n"})
    f = found(repo)
    assert "REPEAT app/b.py:2 the decision `not voice.started and voice.initiated` is also written at app/voice.py:3" in f
    assert "MODE app/b.py:3 callers choose `stop_call`'s mode ((left out) at app/a.py:1, true at app/b.py:3)" in f


def test_csharp_repeat(tmp_path):
    a = "public class A {\n    public void Stop() {\n        if (!_call.IsStarted && _call.IsInitiated) { Drop(); }\n    }\n}\n"
    repo = make(tmp_path, {"Svc/A.cs": a})
    write(repo, {"Svc/B.cs": "public class B {\n    public void Leave() {\n        var early = !this.call.IsStarted && this.call.IsInitiated;\n    }\n}\n"})
    assert "REPEAT Svc/B.cs:3 the decision `!this.call.IsStarted && this.call.IsInitiated` is also written at Svc/A.cs:3" in found(repo)


def test_tests_and_value_calls_are_not_reported(tmp_path):
    repo = make(tmp_path, {FACADE: ACCEPTED_FACADE})
    write(repo, {"src/a.component.spec.ts": "it('x', () => { if (!a.callStarted() && a.callInitiated()) {} service.stopVoiceCall(true); });\n",
                 "src/b.component.ts": "this.isOpen.set(false);\nthis.form.markAsTouched(true);\n"})
    assert fixshape.check(repo, "main") == []


def test_names_that_only_share_first_and_last_word_are_not_twins():
    assert fixshape.within("stopVoiceCall", "stopAnyVoiceCall")
    assert fixshape.within("stop_call", "stop_voice_call")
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
    write(repo, {FACADE: REJECTED_FACADE, CHECKIN: REJECTED_CHECKIN})
    capsys.readouterr()
    sw._task_cmd(["task", "gates"])
    out = capsys.readouterr().out
    assert "fix-shape: FAIL" in out and "REPEAT" in out and "--allow --reason" in out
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


def test_a_private_worker_behind_named_entry_points_is_one_way_in(tmp_path):
    base = "export class Tab {\n  private openDrawer(index?: number): void {\n    this.drawer.open(index);\n  }\n}\n"
    repo = make(tmp_path, {"src/tab.component.ts": base})
    write(repo, {"src/tab.component.ts": base.replace("  private openDrawer", "  public openEditDrawer(index: number): void {\n    this.openDrawer(index);\n  }\n\n  private openDrawer")})
    assert fixshape.check(repo, "main") == []


def test_code_that_was_already_there_is_not_new(tmp_path):
    base = "export class A {\n  public go(): void {\n    if (!this.f.callStarted() && this.f.callInitiated()) { this.f.stopVoiceCall(true); }\n  }\n}\n"
    other = "export class B {\n  public go(): void {\n    if (!this.f.callStarted() && this.f.callInitiated()) { this.f.stopVoiceCall(false); }\n  }\n}\n"
    repo = make(tmp_path, {"src/a.ts": base, "src/b.ts": other})
    write(repo, {"src/a.ts": base.replace("    if (", "    // moved\n    if (")})       # the line moves; nothing in it is new
    assert fixshape.check(repo, "main") == []


def test_a_fallback_default_is_not_a_decision():
    assert not fixshape.conditions("const name = this.coachName || 'Coach';", "ts")
    assert not fixshape.conditions("if (key === 'Enter' || key === ',') {", "ts")
    assert not fixshape.conditions("const page = Math.min(this.pageIndex || 1, this.maxPage);", "ts")
    assert not fixshape.conditions('    request.coach_description or "(not stated)",', "py")
    assert fixshape.conditions("const early = !this.f.callStarted() && this.f.callInitiated();", "ts")


def test_library_calls_constructors_and_value_enums_are_not_modes(tmp_path):
    repo = make(tmp_path, {"app/a.py": "data = model.model_dump(exclude_none=True)\ncfg = TimeoutConfig(retry=False)\n",
                           "src/a.ts": "export class A {\n  public load(): void {\n    this.settings.getOrgSetting(Setting.AllowReset);\n  }\n  public getOrgSetting(key: Setting): void {\n    this.api.get(key);\n  }\n}\n"})
    write(repo, {"app/b.py": "data = model.model_dump(exclude_none=False)\ncfg = TimeoutConfig(retry=True)\n",
                 "src/b.ts": "this.settings.getOrgSetting(Setting.AllowSso);\n"})
    assert fixshape.check(repo, "main") == []


def test_a_near_identical_name_alone_is_not_a_twin(tmp_path):
    repo = make(tmp_path, {"app/rows.py": "def save_with_rows(rows):\n    db.save(rows)\n"})
    write(repo, {"app/rows.py": "def save_rows(rows):\n    return save_with_rows(rows)\n\ndef save_with_rows(rows):\n    db.save(rows)\n"})
    assert fixshape.check(repo, "main") == []
