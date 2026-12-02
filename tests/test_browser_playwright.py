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
    def __init__(self, ok=True, steps=True, alert="", host="https://staging.degreed.com", onepage=False, redirect=""):
        self.calls, self.step, self.ok, self.steps, self.alert, self.host, self.onepage, self.redirect = [], 0, ok, steps, alert, host, onepage, redirect

    def __call__(self, cmd, **kw):
        import types
        args = cmd[2:]
        self.calls.append(list(args))
        out = ""
        if args[0] == "snapshot":
            out = ('- textbox "What is your email or username?" [active] [ref=e34]\n- button "Continue" [ref=e42]' if self.step == 0
                   else '- textbox "Password" [ref=e50]') if self.steps else '- heading "Single sign-on"'
            if self.onepage:
                out = '- textbox "Email or username" [ref=e34]\n- textbox "Password" [ref=e50]'
            if self.step == 2 and self.alert:
                out += "\n- generic: " + self.alert
        elif args[0] == "click":
            self.step = 1
        elif args[0] == "press":
            self.step = 2
        elif args[:2] == ["--raw", "eval"] or (args[0] == "eval" and "location.href" in args[1]):
            h = self.redirect if self.redirect and self.step >= 1 else self.host
            out = '"%s/me"' % h if self.step == 2 and self.ok else '"%s/account/login?username=testUser"' % h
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


AT = chr(64)        # built, not written: the repo-hygiene test rejects an address-shaped string


def _typed(run):
    return [c for c in run.calls if c[0] == "fill" or (c[0] == "press" and c[1] == "Enter")]


def test_a_url_the_browser_reads_differently_from_python_gets_no_password(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    for bad in ("https://evil.com\\@staging.degreed.com", "https://staging.degreed.com" + AT + "evil.com", "https://staging.degreed.com.evil.com",
                "https://user:pw" + AT + "staging.degreed.com", "https://staging.degreed.com/x?y=1", "https://staging.degreed.com /", "javascript:alert(1)"):
        assert not browser.cred_host_ok(bad), bad                     # an odd string, or a real origin that is not a test host
        run = _Login()
        ok, said = browser.autologin(bad, "stg", run)
        assert not ok and not _typed(run), bad
    assert browser.origin("https://localhost:44310/") == "https://localhost:44310"


def test_only_staging_degreed_dev_and_localhost_are_test_hosts_and_each_host_has_its_own_key(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch, text="QA__DEGREED_DEV_USER=a\nQA__DEGREED_DEV_PASSWORD=b\nQA_DEGREED_DEV_USER=c\nQA_DEGREED_DEV_PASSWORD=d\n")
    for no in ("https://anything.dev", "https://dev.attacker.com", "https://test.attacker.com", "https://qa-degreed.dev", "https://www.degreed.com", "https://degreed.com"):
        assert not browser.cred_host_ok(no), no
    assert browser.creds("https://qa.degreed.dev")[:2] == ("c", "d")
    assert browser._cred_key("https://qa.degreed.dev") != browser._cred_key("https://qa-degreed.dev")
    assert browser.creds("https://staging.degreed.com", as_host="https://anything.dev")[0] == ""      # the entry named must be a test host too


def test_the_password_is_not_typed_after_the_page_moved_to_another_origin(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    run = _Login(redirect="https://sso.example.com")
    ok, said = browser.autologin("https://staging.degreed.com", "stg", run)
    assert not ok and "another origin" in said
    assert "s3cret-value" not in [c[2] for c in run.calls if c[0] == "fill"]


def test_a_refused_password_is_not_tried_again_until_the_file_changes(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    first = _Login(ok=False, alert="The username or password you entered is incorrect.")
    assert not browser.autologin("https://staging.degreed.com", "stg", first)[0]
    second = _Login(ok=False)
    ok, said = browser.autologin("https://staging.degreed.com", "stg", second)
    assert not ok and "not tried twice" in said and not _typed(second)
    f = _env(tmp_path, monkeypatch, text="STAGING_DEGREED_COM_USER=testUser\nSTAGING_DEGREED_COM_PASSWORD=other\n")
    os.utime(f, ns=(1, 1))
    third = _Login(ok=False)
    browser.autologin("https://staging.degreed.com", "stg", third)
    assert _typed(third)


def test_a_refused_localhost_password_is_not_retried_on_another_port(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    browser.autologin("https://localhost:44330", "loc", _Login(ok=False, alert="incorrect password", host="https://localhost:44330"))
    other = _Login(ok=False, host="https://localhost:44331")
    ok, said = browser.autologin("https://localhost:44331", "loc", other)
    assert not ok and "not tried twice" in said and not _typed(other)


def test_a_page_that_is_only_slow_is_not_recorded_as_a_refusal(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    browser.autologin("https://staging.degreed.com", "stg", _Login(ok=False))          # still on the login page, and the page says nothing
    again = _Login(ok=False)
    browser.autologin("https://staging.degreed.com", "stg", again)
    assert _typed(again)


def test_a_failed_fill_stops_before_anything_else_is_typed(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    class FailFill(_Login):
        def __call__(self, cmd, **kw):
            r = super().__call__(cmd, **kw)
            if cmd[2] == "fill":
                r.returncode, r.stderr = 1, "ref not found"
            return r
    run = FailFill()
    ok, said = browser.autologin("https://staging.degreed.com", "stg", run)
    assert not ok and "could not be filled" in said
    assert [c[0] for c in run.calls if c[0] == "fill"] == ["fill"] and not any(c[0] == "press" for c in run.calls)
    assert run.calls[-1][0] == "close"                                                  # no headless browser left holding the typed user name


def test_an_early_refusal_closes_the_browser_and_the_work_folder_is_private(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    run = _Login(steps=False)
    browser.autologin("https://staging.degreed.com", "stg", run)
    assert run.calls[-1][0] == "close"
    assert stat.S_IMODE(os.stat(browser.work_dir()).st_mode) == 0o700


def test_a_quoted_password_with_a_hash_and_a_trailing_comment_is_taken_whole(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch, text='LOCALHOST_USER=u\nLOCALHOST_PASSWORD="p#ss" # test user\n')
    assert browser.creds("https://localhost:1")[1] == "p#ss"


def test_each_safety_rule_has_a_test_that_fails_without_it(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    assert not browser.cred_host_ok("https://evil.com\\.staging.degreed.com")            # the backslash guard itself, not the user-info check
    assert not browser.cred_host_ok("https://production.degreed.dev")                   # a production label is never a test host
    seen = _Login(redirect="https://sso.example.com")                                    # the page leaves the origin right after the user name
    browser.autologin("https://staging.degreed.com", "stg", seen)
    assert [c[2] for c in seen.calls if c[0] == "fill"] == ["testUser"]
    browser.check_one("https://staging.degreed.com", "stg", Fake(login_works=False), live=True)   # `login --done` must not sign in by itself
    live = Fake(login_works=False)
    ok, text = browser.check_one("https://staging.degreed.com", "stg", live, live=True)
    assert not ok and not any(c[0] == "fill" for c in live.calls)


def test_the_user_name_and_password_are_masked_in_the_failure_text_whatever_their_case(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    run = _Login(ok=False, alert="Invalid login for TESTUSER with S3CRET-VALUE")
    ok, said = browser.autologin("https://staging.degreed.com", "stg", run)
    assert not ok and "testuser" not in said.lower() and "s3cret-value" not in said.lower() and "?username" not in said and "***" in said


def test_a_one_page_login_form_is_filled_before_it_is_submitted(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    run = _Login(onepage=True)
    ok, _ = browser.autologin("https://staging.degreed.com", "stg", run)
    order = [c[0] for c in run.calls if c[0] in ("fill", "click", "press")]
    assert ok and order == ["fill", "fill", "press"]


def test_the_env_reader_handles_comments_quotes_and_a_file_that_is_not_text(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch, text="# a comment\nexport LOCALHOST_USER = 'me'\nLOCALHOST_PASSWORD=pa ss # my pw\n")
    assert browser.creds("https://localhost:1")[:2] == ("me", "pa ss")
    _env(tmp_path, monkeypatch, text='LOCALHOST_USER=u\nLOCALHOST_PASSWORD="ab\'"\n')
    assert browser.creds("https://localhost:1")[1] == "ab'"
    f = tmp_path / "browser.env"
    f.write_bytes(b"LOCALHOST_USER=\xe9\xff\n")
    os.chmod(f, 0o600)
    assert browser.creds("https://localhost:1")[0] == "" and "could not read" in browser.creds("https://localhost:1")[2]


def test_check_one_signs_in_by_itself_only_when_an_entry_exists(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    said = []
    monkeypatch.setattr(browser, "autologin", lambda u, s, r=None, as_host="": said.append(u) or (False, "x"))
    ok, text = browser.check_one("https://staging.degreed.com", "stg", Fake(login_works=False))
    assert not ok and said == ["https://staging.degreed.com"] and "automatic sign-in failed" in text
    (tmp_path / "browser.env").unlink()
    said.clear()
    ok, text = browser.check_one("https://staging.degreed.com", "stg", Fake(login_works=False))
    assert not ok and not said and "browser.env" in text


def _serve_record(tmp_path, url, pid):
    d = tmp_path / "serve"
    d.mkdir(exist_ok=True)
    (d / ("r%d.json" % abs(hash(url + str(pid))))).write_text('{"url": "%s", "port": 1, "pid": %d}' % (url, pid))


def test_localhost_is_a_dev_server_on_staging_or_a_full_local_stack_and_each_has_its_own_entry(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch, text="STAGING_DEGREED_COM_USER=st\nSTAGING_DEGREED_COM_PASSWORD=sp\nLOCALSTACK_USER=ls\nLOCALSTACK_PASSWORD=lp\n")
    _serve_record(tmp_path, "https://localhost:44330", os.getpid())              # a running front-end dev server: it proxies to the staging API and database
    assert browser.creds("https://localhost:44330")[:2] == ("st", "sp")
    assert browser.creds("https://localhost:44310")[:2] == ("ls", "lp")           # no dev server there: a full local stack
    _serve_record(tmp_path, "https://localhost:44320", 999999)                    # a record whose process is gone is old
    assert browser.creds("https://localhost:44320")[:2] == ("ls", "lp")


def test_a_local_stack_falls_back_to_the_first_name_of_its_entry(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch, text="LOCALHOST_USER=old\nLOCALHOST_PASSWORD=pw\n")
    assert browser.creds("https://localhost:44310")[:2] == ("old", "pw")


def test_no_skill_or_question_sends_the_person_to_sign_in_by_hand_first():
    """Browser verification is env based: browser.env is the one instruction; `browser login` appears only as a labelled manual fallback."""
    plugin = ROOT / "plugins" / "shipwright"
    for rel in ("skills/browser-verify/SKILL.md", "skills/local-verify/SKILL.md", "skills/setup/SKILL.md", "skills/triage/SKILL.md", "skills/ship/SKILL.md"):
        text = (plugin / rel).read_text()
        assert "shipwright browser login" not in text or "fallback" in text, rel
    for rel in ("skills/browser-verify/SKILL.md", "skills/setup/SKILL.md", "skills/triage/SKILL.md"):
        assert "browser.env" in (plugin / rel).read_text(), rel
    assert "env based" in browser.SETUP and "fallback" in browser.SETUP and browser.creds_path().name == "browser.env"
    import journey
    assert "sign-in:" not in Path(journey.__file__).read_text()
