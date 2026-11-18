"""The browser for verification: Playwright's `playwright-cli`, the same tool fe-workspace's browser-session and the QA plugins use. Stdlib only.

Sign-in: a person signs in once, as the staging TEST user, in a visible window that uses a persistent profile (`shipwright browser login --host URL`, then
`--done`). Later runs reuse that profile headless; the plugin types nothing and stores no password. When the site expires the session, the check says
SIGNED OUT and a person signs in again. Profiles live in $SHIPWRIGHT_HOME/browser/profiles/<session>, private to the user. Snapshots and screenshots the
CLI writes land in $SHIPWRIGHT_HOME/browser/work, never in a repo.

    pw(session, args)         run `playwright-cli -s=<session> ARGS` with the session's profile and config
    check_one(url, session)   (signed_in, text): open URL/me and read where it lands
    login(url, session, done) open the login page headed (done=False), or check it and close (done=True)"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from common import home

CLI = "playwright-cli"
SETUP = ("one-time sign-in by a person, as the staging TEST user (the password goes into the browser window, never to the plugin):\n"
         "  shipwright browser login --host %(url)s     (a visible window opens; sign in there)\n"
         "  shipwright browser login --done --host %(url)s\n"
         "after that every run uses the saved profile, until the site expires the session")


def base_dir() -> Path:
    return home() / "browser"


def profile_dir(session: str) -> Path:
    return base_dir() / "profiles" / session


def work_dir() -> Path:
    d = base_dir() / "work"
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path() -> Path:
    """A local dev server uses a self-signed certificate: the browser accepts it (fe-workspace's browser-session sets the same option)."""
    f = base_dir() / "cli.config.json"
    if not f.is_file():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"browser": {"launchOptions": {"args": ["--ignore-certificate-errors"]}}}, indent=1))
    return f


def available() -> bool:
    return bool(shutil.which(CLI))


def pw(session: str, args: list, run=subprocess.run, timeout: int = 90):
    return run([CLI, "-s=%s" % session] + list(args), cwd=str(work_dir()), capture_output=True, text=True, timeout=timeout)


def lock(session: str) -> int:
    """A saved sign-in is as sensitive as a password: the profile folder and its files are private to the user. Returns the number of files locked."""
    d = profile_dir(session)
    n = 0
    if d.is_dir():
        for p in [d] + [x for x in d.rglob("*")]:
            try:
                os.chmod(p, 0o700 if p.is_dir() else 0o600)
                n += 0 if p.is_dir() else 1
            except OSError:
                pass
    return n


def open_session(session: str, url: str, run=subprocess.run, headed: bool = False):
    profile_dir(session).mkdir(parents=True, exist_ok=True)
    pw(session, ["close"], run, timeout=30)                       # one browser per session: a stale one would keep an old page and profile lock
    args = ["open", url, "--persistent", "--profile", str(profile_dir(session)), "--config", str(config_path())] + (["--headed"] if headed else [])
    return pw(session, args, run)


def state_file(session: str) -> Path:
    """The saved sign-in (cookies and storage) of a session: a site's session cookies do not survive closing the browser, so `--done` saves them here."""
    return profile_dir(session) / "signin.json"


def current_url(session: str, run=subprocess.run) -> str:
    out = (pw(session, ["--raw", "eval", "() => location.href"], run, timeout=30).stdout or "").strip().splitlines()
    return out[-1].strip().strip('"') if out else ""


def check_one(url: str, session: str, run=subprocess.run, live: bool = False) -> tuple:
    """(signed_in, text) for one origin: open /me and see where it lands; only a /account/login URL means signed out. Never signs in, never types.
    `live`: look in the browser that is already open (the window the person signed in to) instead of opening a fresh one."""
    try:
        if live:
            pw(session, ["goto", url + "/me"], run)
        else:
            open_session(session, "about:blank", run)
            if state_file(session).is_file():
                pw(session, ["state-load", str(state_file(session))], run, timeout=30)
            pw(session, ["goto", url + "/me"], run)
        landed = current_url(session, run)
    except (OSError, subprocess.SubprocessError) as e:
        return False, "ENV: could not run %s (%s): install it (`npm i -g @playwright/cli`), or record every browser criterion unverified" % (CLI, type(e).__name__)
    if landed.startswith(("chrome-error:", "about:")) or not landed:
        return False, ("ENV: UNREACHABLE: %s did not load (the browser showed its own error page). Start the app on that origin first (a dev server or the local stack), "
                       "then check again. Not a stop: record the browser criteria unverified and go on." % url)
    if "/account/login" in landed:
        return False, ("ENV: SIGNED OUT on %s (session %s). Not a stop: record the browser criteria unverified and go on; never type a password. %s"
                       % (url, session, SETUP % {"url": url}))
    return True, "signed in on %s (session %s), landed on %s" % (url, session, landed)


def login(url: str, session: str, done: bool = False, run=subprocess.run) -> dict:
    """Without `done`: open the login page in a visible window on the session's persistent profile; a person signs in there. With `done`: check the session
    is signed in, close the browser (the profile keeps the cookies) and lock the profile to the user."""
    try:
        if not done:
            open_session(session, url + "/account/login", run, headed=True)
            return {"ok": True, "text": ("opened %s/account/login in a visible window (session %s).\nSign in there as the staging TEST user, never a real person's account. "
                                         "The plugin types nothing and stores no password.\nWhen the page shows you signed in, run: shipwright browser login --done --host %s"
                                         % (url, session, url))}
        ok, text = check_one(url, session, run, live=True)      # the window the person signed in to: closing it first would drop session cookies
        if not ok:
            return {"ok": False, "text": text}
        pw(session, ["state-save", str(state_file(session))], run, timeout=30)
        pw(session, ["close"], run, timeout=60)
        n = lock(session)
        return {"ok": True, "text": "%s\nsaved in the session's profile (%d file(s) locked to your user). It lasts until the site expires the session; run `shipwright browser login` again then."
                % (text, n)}
    except (OSError, subprocess.SubprocessError) as e:
        return {"ok": False, "text": "ENV: could not run %s (%s): install it (`npm i -g @playwright/cli`)" % (CLI, type(e).__name__)}
