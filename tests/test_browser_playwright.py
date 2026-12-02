"""The browser is Playwright's playwright-cli (stage 3 of the redesign, 0.15): agent-browser is retired.

A person signs in once in a visible window on a persistent profile; runs reuse it headless; the plugin types nothing and stores no password."""

import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))

import browser  # noqa: E402
import sw  # noqa: E402
from test_sw import _VaultRunner as Fake  # noqa: E402


def test_a_signed_in_profile_is_ready_and_nothing_is_typed():
    run = Fake()
    ok, text = browser.check_one("https://staging.degreed.com", "stg", run)
    assert ok and "signed in" in text
    assert all(c[0] == "playwright-cli" and c[1] == "-s=stg" for c in run.calls)
    opened = next(c for c in run.calls if "open" in c)
    assert "--persistent" in opened and str(browser.profile_dir("stg")) in opened and "--headed" not in opened
    assert not any(x in c for c in run.calls for x in ("fill", "type", "press"))


def test_a_signed_out_profile_says_how_a_person_signs_in_once():
    ok, text = browser.check_one("https://staging.degreed.com", "stg", Fake(login_works=False))
    assert not ok and "SIGNED OUT" in text and "browser.env" in text and "shipwright browser login --host https://staging.degreed.com" in text


def test_an_origin_that_does_not_load_is_unreachable_not_signed_out():
    ok, text = browser.check_one("https://localhost:44330", "stg", Fake(landed="chrome-error://chromewebdata/"))
    assert not ok and "UNREACHABLE" in text and "Not a stop" in text
    assert sw._ready_status(ok, text) == "unreachable" and sw._ready_status(False, "ENV: SIGNED OUT on x") == "signed_out"


def test_login_opens_a_visible_window_on_the_profile_and_done_locks_it(tmp_path, monkeypatch):
    monkeypatch.setattr(sw, "list_profiles", lambda: [{"name": "p", "url": "https://staging.degreed.com", "session": "stg", "default": True}])
    run = Fake(login_works=False)
    out = sw.browser_login(run=run)
    assert out["ok"] and "visible window" in out["text"] and "types nothing" in out["text"]
    assert any("--headed" in c and "https://staging.degreed.com/account/login" in c for c in run.calls)
    browser.profile_dir("stg").mkdir(parents=True, exist_ok=True)
    (browser.profile_dir("stg") / "Cookies").write_text("x")
    done = sw.browser_login(done=True, run=Fake())
    assert done["ok"] and "locked" in done["text"]
    assert stat.S_IMODE(os.stat(browser.profile_dir("stg") / "Cookies").st_mode) == 0o600
    assert stat.S_IMODE(os.stat(browser.profile_dir("stg")).st_mode) == 0o700


def test_login_refuses_production_and_needs_a_host(monkeypatch):
    monkeypatch.setattr(sw, "list_profiles", lambda: [])
    assert "no profile" in sw.browser_login(run=Fake())["text"]
    assert "refusing" in sw.browser_login(host="https://www.degreed.com", run=Fake())["text"]


def test_a_local_dev_server_certificate_is_accepted_and_snapshots_stay_out_of_repos():
    cfg = browser.config_path().read_text()
    assert "--ignore-certificate-errors" in cfg
    run = Fake()
    browser.check_one("https://localhost:44330", "stg", run)
    assert str(browser.config_path()) in next(c for c in run.calls if "open" in c)
    assert browser.work_dir().is_relative_to(browser.base_dir())


def test_browser_ready_records_its_own_result_on_the_task(tmp_path):
    saved = {}
    t = {"ticket": "PD-1"}
    import taskstate
    orig = taskstate.save
    taskstate.save = lambda root, task: saved.update(task)
    try:
        res = {"ready": False, "origins": [{"origin": "https://localhost:44330", "status": "signed_out", "text": "ENV: SIGNED OUT"}]}
        assert sw.record_browser_ready(res, find=lambda cwd: (tmp_path, t))
    finally:
        taskstate.save = orig
    assert saved["browser_ready"]["origins"][0]["status"] == "signed_out" and not saved["browser_ready"]["ready"]
    assert not sw.record_browser_ready(res, find=lambda cwd: (tmp_path, None))
    assert sw._local_env({}, "https://localhost:44330/x") and not sw._local_env({}, "https://staging.degreed.com")
    assert sw._local_env({"stack": {"url": "https://dg.stack.local:5001"}}, "https://dg.stack.local:5001/me")


def test_done_reads_the_live_window_and_saves_its_sign_in_before_closing(monkeypatch):
    """Degreed's sign-in cookie lasts for the browser session: closing the window first (the first version did) lost it."""
    monkeypatch.setattr(sw, "list_profiles", lambda: [{"name": "p", "url": "https://staging.degreed.com", "session": "stg", "default": True}])
    run = Fake()
    assert sw.browser_login(done=True, run=run)["ok"]
    verbs = [c[2] for c in run.calls if len(c) > 2 and not c[2].startswith("--")]
    assert "open" not in verbs and verbs.index("state-save") < verbs.index("close")
    assert str(browser.state_file("stg")) in next(c for c in run.calls if "state-save" in c)


def test_a_fresh_check_loads_the_saved_sign_in(monkeypatch):
    browser.state_file("stg").parent.mkdir(parents=True, exist_ok=True)
    browser.state_file("stg").write_text("{}")
    run = Fake()
    ok, _ = browser.check_one("https://staging.degreed.com", "stg", run)
    order = [c[2] for c in run.calls if len(c) > 2 and c[2] in ("open", "state-load", "goto")]
    assert ok and order == ["open", "state-load", "goto"]


class _Login:
    """A scripted playwright-cli: a two-step login page (user name, Continue, password). Records the calls; `ok` says whether the password is accepted."""
    def __init__(self, ok=True, steps=True):
        self.calls, self.step, self.ok, self.steps = [], 0, ok, steps

    def __call__(self, cmd, **kw):
        import types
        args = cmd[2:]
        self.calls.append(list(args))
        out = ""
        if args[0] == "snapshot":
            out = ('- textbox "What is your email or username?" [active] [ref=e34]\n- button "Continue" [ref=e42]' if self.step == 0
                   else '- textbox "Password" [ref=e50]') if self.steps else '- heading "Single sign-on"'
        elif args[0] == "click":
            self.step = 1
        elif args[0] == "press":
            self.step = 2
        elif args[:2] == ["--raw", "eval"] or (args[0] == "eval" and "location.href" in args[1]):
            out = '"https://staging.degreed.com/me"' if self.step == 2 and self.ok else '"https://staging.degreed.com/account/login"'
        return type("R", (), {"returncode": 0, "stdout": out, "stderr": ""})()


def _env(tmp_path, monkeypatch, text="STAGING_DEGREED_COM_USER=testUser\nSTAGING_DEGREED_COM_PASSWORD=s3cret-value\nLOCALHOST_USER=l\nLOCALHOST_PASSWORD=p\n", mode=0o600):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    f = tmp_path / "browser.env"
    f.write_text(text)
    os.chmod(f, mode)
    return f


def test_creds_are_read_only_from_a_private_file_for_test_hosts(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    assert browser.creds("https://staging.degreed.com")[:2] == ("testUser", "s3cret-value")
    assert browser.creds("https://localhost:44334")[:2] == ("l", "p")                       # any local port
    assert browser.creds("https://www.degreed.com")[0] == "" and "only on localhost" in browser.creds("https://www.degreed.com")[2]
    assert browser.creds("https://production.degreed.com")[0] == ""
    _env(tmp_path, monkeypatch, mode=0o644)
    user, pw_, why = browser.creds("https://staging.degreed.com")
    assert (user, pw_) == ("", "") and "chmod 600" in why                                   # a loose file is refused, not read


def test_a_signed_out_host_with_stored_creds_signs_in_by_itself_and_never_prints_the_password(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    run = _Login()
    ok, said = browser.autologin("https://staging.degreed.com", "stg", run)
    assert ok and "s3cret-value" not in said and "testUser" not in said
    fills = [c for c in run.calls if c[0] == "fill"]
    assert [c[2] for c in fills] == ["testUser", "s3cret-value"]
    assert any(c[0] == "state-save" for c in run.calls)


def test_a_refused_password_changes_nothing_and_says_so(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    run = _Login(ok=False)
    ok, said = browser.autologin("https://staging.degreed.com", "stg", run)
    assert not ok and "did not sign in" in said and "s3cret-value" not in said
    assert not any(c[0] == "state-save" for c in run.calls)


def test_a_login_that_is_not_user_then_password_is_left_to_the_person(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    ok, said = browser.autologin("https://staging.degreed.com", "stg", _Login(steps=False))
    assert not ok and "sign in by hand" in said


def test_no_stored_user_means_no_typing(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    run = _Login()
    ok, said = browser.autologin("https://staging.degreed.com", "stg", run)
    assert not ok and "no " in said and not any(c[0] in ("fill", "press") for c in run.calls)
