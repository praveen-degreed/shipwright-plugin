"""The browser for verification: Playwright's `playwright-cli`, the same tool fe-workspace's browser-session and the QA plugins use. Stdlib only.

Sign-in: a person signs in once, as the staging TEST user, in a visible window that uses a persistent profile (`shipwright browser login --host URL`, then
`--done`). Later runs reuse that profile headless. The plugin stores no password. The one way it types one is a file the PERSON made for a TEST user,
$SHIPWRIGHT_HOME/browser.env (private to the user, never in a repo, never written, printed or logged by the plugin): see `creds()`. When the site expires
the session and that file has an entry for the host, the check signs in again by itself; without one it says SIGNED OUT and a person signs in again. Profiles live in $SHIPWRIGHT_HOME/browser/profiles/<session>, private to the user. Snapshots and screenshots the
CLI writes land in $SHIPWRIGHT_HOME/browser/work, never in a repo.

    pw(session, args)         run `playwright-cli -s=<session> ARGS` with the session's profile and config
    check_one(url, session)   (signed_in, text): open URL/me and read where it lands
    login(url, session, done) open the login page headed (done=False), or check it and close (done=True)"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from common import home

CLI = "playwright-cli"
SETUP = ("one-time sign-in by a person, as the staging TEST user (the password goes into the browser window, never to the plugin):\n"
         "  shipwright browser login --host %(url)s     (a visible window opens; sign in there)\n"
         "  shipwright browser login --done --host %(url)s\n"
         "after that every run uses the saved profile, until the site expires the session.\n"
         "or, so nobody is asked again: make %(file)s yourself (chmod 600) with a TEST user per host, and the plugin signs in by itself:\n"
         "  STAGING_DEGREED_COM_USER=...   STAGING_DEGREED_COM_PASSWORD=...   (also used by a front-end dev server on localhost: it proxies to staging)\n"
         "  LOCALSTACK_USER=...   LOCALSTACK_PASSWORD=...   (a full local stack on localhost)")


def base_dir() -> Path:
    return home() / "browser"


def profile_dir(session: str) -> Path:
    return base_dir() / "profiles" / session


def work_dir() -> Path:
    d = base_dir() / "work"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)             # snapshots and console logs written here can hold the user name of a sign-in
    except OSError:
        pass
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


PROFILE_IN_USE = re.compile(r"in use|SingletonLock|ProcessSingleton|already running|being used by another|profile.*locked|lock.*profile", re.I)
_DEADLINE = []          # the end of the current check: every call within it gets only the time left


def budget_s() -> int:
    """How long one origin's check may take in all (SHIPWRIGHT_BROWSER_TIMEOUT_S, default 300): each playwright-cli call takes tens of seconds on
    some machines (0.1.24 took about 25 s even for --version on 2026-11-30), so a check is bounded as a whole and says where it stood."""
    try:
        return max(30, int(os.environ.get("SHIPWRIGHT_BROWSER_TIMEOUT_S") or 300))
    except ValueError:
        return 300


def pw(session: str, args: list, run=subprocess.run, timeout: int = 90):
    """Run playwright-cli. Its stdin is closed (a prompt it shows must never wait on a person who cannot see it: `browser check` hung), and its time
    is capped by the running check's deadline. Says on stderr what it runs, so a slow check is visibly working."""
    if _DEADLINE:
        left = int(_DEADLINE[-1] - time.time())
        if left <= 0:
            raise subprocess.TimeoutExpired([CLI] + list(args), 0)
        timeout = min(timeout, left)
    print("browser: playwright-cli %s ..." % " ".join(str(x) for x in args[:2]), file=sys.stderr, flush=True)
    return run([CLI, "-s=%s" % session] + list(args), cwd=str(work_dir()), capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)


def _failed(r) -> str:
    """The CLI's own failure, as the ENV line to report, or "" when the call worked."""
    if r is None or getattr(r, "returncode", 0) == 0:
        return ""
    out = " ".join(((getattr(r, "stderr", "") or "") + " " + (getattr(r, "stdout", "") or "")).split())
    if PROFILE_IN_USE.search(out):
        return ("ENV: PROFILE IN USE: another process holds this browser profile (another run's browser, or a window left open). The host was not "
                "checked. Close that browser (`playwright-cli -s=SESSION close`, or the window), then check again: %s" % out[:160])
    return "ENV: playwright-cli failed (exit %s): %s" % (getattr(r, "returncode", "?"), out[:200] or "no output")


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
    pw(session, ["close"], run, timeout=60)                       # one browser per session: a stale one would keep an old page and profile lock
    args = ["open", url, "--persistent", "--profile", str(profile_dir(session)), "--config", str(config_path())] + (["--headed"] if headed else [])
    return pw(session, args, run)


def state_file(session: str) -> Path:
    """The saved sign-in (cookies and storage) of a session: a site's session cookies do not survive closing the browser, so `--done` saves them here."""
    return profile_dir(session) / "signin.json"


def current_url(session: str, run=subprocess.run) -> str:
    out = (pw(session, ["--raw", "eval", "() => location.href"], run, timeout=30).stdout or "").strip().splitlines()
    return out[-1].strip().strip('"') if out else ""


def creds_path() -> Path:
    return home() / "browser.env"


TEST_HOSTS = ("staging.degreed.com", "degreed.dev", "localhost", "127.0.0.1", "::1")      # the same list as sw.ALLOWED_BROWSER_HOSTS: a host or a parent domain


def origin(url: str) -> str:
    """scheme://host[:port] of a plain origin, or "" for anything else. Python's urlparse and the browser read some strings differently
    (`https://evil.com\\@staging.degreed.com` is host evil.com in a browser and staging.degreed.com in urlparse), so an input with a backslash, user
    info, a space or a control character is refused, and the origin the plugin checks is the one it rebuilds and then opens."""
    u = (url or "").strip()
    if not u or re.search(r"[\\@\s\x00-\x1f]", u):
        return ""
    try:
        p = urlparse(u)
        port = p.port
    except ValueError:
        return ""
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or not host or p.username or p.password or (p.path not in ("", "/")) or p.query or p.fragment:
        return ""
    return "%s://%s%s" % (p.scheme, "[%s]" % host if ":" in host else host, ":%d" % port if port else "")


def cred_host_ok(url: str) -> bool:
    """The only hosts the plugin ever types a password on: localhost, staging and *.degreed.dev (never production). Judged on the rebuilt origin."""
    o = origin(url)
    host = (urlparse(o).hostname or "").lower() if o else ""
    return bool(host) and "production" not in o and any(host == h or host.endswith("." + h) for h in TEST_HOSTS)


def _dev_server_up(url: str) -> bool:
    """Is a front-end dev server (`shipwright serve up`, which proxies to the staging API and database) running on this origin? Its record lives in
    $SHIPWRIGHT_HOME/serve/*.json with the process id; a record whose process is gone is old and does not count."""
    o = origin(url)
    d = home() / "serve"
    try:
        for f in d.glob("*.json"):
            rec = json.loads(f.read_text())
            if origin(str(rec.get("url") or "")) != o:
                continue
            try:
                os.kill(int(rec.get("pid")), 0)
                return True
            except (OSError, TypeError, ValueError):
                continue
    except (OSError, ValueError):
        pass
    return False


def _cred_key(url: str) -> str:
    """The browser.env entry for a host: STAGING_DEGREED_COM for https://staging.degreed.com; a dot is `_` and a hyphen `__`, so qa.degreed.dev and
    qa-degreed.dev never share. On localhost the entry depends on what is behind it: a front-end dev server proxies to the STAGING API and database, so it
    signs in as the staging user; anything else on localhost is a full LOCAL STACK, with its own user (LOCALSTACK; LOCALHOST is read when LOCALSTACK is absent)."""
    host = (urlparse(origin(url)).hostname or "").lower()
    if host in ("localhost", "127.0.0.1", "::1"):
        return "STAGING_DEGREED_COM" if _dev_server_up(url) else "LOCALSTACK"
    return re.sub(r"[^A-Za-z0-9_]", "_", host.replace("-", "__").replace(".", "_")).upper()


def _env_value(raw: str) -> str:
    v = raw.strip()
    m = re.match(r"""^(["'])(.*?)\1(?:\s+#.*)?$""", v)
    if m:
        return m.group(2)                               # a quoted value is taken whole, a # inside it is part of it; a comment may follow it
    return re.split(r"\s+#", v, 1)[0].strip()          # an unquoted value ends at ` #` (dotenv and shell do the same)


def creds(url: str, as_host: str = "") -> tuple:
    """(user, password, why): the TEST user the person put in browser.env for this host. `why` says what is wrong when there is none. The file must be
    private to the user (no group or other access): a loose file is refused, not read. The values are returned to autologin only and never printed.
    `as_host` names the entry to use (a dev server on localhost that proxies to staging signs in as the staging user); it must be a test host too."""
    f = creds_path()
    if not cred_host_ok(url) or (as_host and not cred_host_ok(as_host)):
        return "", "", "no stored sign-in for %s: the plugin signs in by itself only on localhost, staging and *.degreed.dev" % (url or "that host")
    if not f.is_file():
        return "", "", "no %s" % f
    try:
        if f.stat().st_mode & 0o077:
            return "", "", "%s is readable by others: run `chmod 600 %s`; it was not read" % (f, f)
        text = f.read_text()
    except (OSError, ValueError) as e:                  # ValueError: a file that is not UTF-8
        return "", "", "could not read %s (%s)" % (f, type(e).__name__)
    vals = {}
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            vals[k.strip().removeprefix("export ").strip()] = _env_value(v)
    key = _cred_key(as_host or url)
    user, pw_ = vals.get(key + "_USER", ""), vals.get(key + "_PASSWORD", "")
    if key == "LOCALSTACK" and not (user and pw_):             # the first name of this entry was LOCALHOST
        user, pw_ = vals.get("LOCALHOST_USER", ""), vals.get("LOCALHOST_PASSWORD", "")
    if not (user and pw_):
        return "", "", "%s has no %s_USER and %s_PASSWORD" % (f, key, key)
    return user, pw_, ""


def _refused_path() -> Path:
    return base_dir() / "autologin-refused.json"


def _file_stamp() -> str:
    try:
        st = creds_path().stat()
        return "%d:%d" % (st.st_mtime_ns, st.st_size)
    except OSError:
        return ""


def refused_before(url: str, as_host: str = "") -> bool:
    """True when this credential entry was refused and browser.env has not changed since: the same password is not tried again (a lockout is worse than waiting).
    The marker is per ENTRY (a local stack's entry covers every port), not per origin: a dev server on a new port must not retry a wrong password."""
    try:
        return json.loads(_refused_path().read_text()).get(_cred_key(as_host or url)) == _file_stamp()
    except (OSError, ValueError, AttributeError):
        return False


def _note_refused(url: str, as_host: str = ""):
    try:
        d = json.loads(_refused_path().read_text())
    except (OSError, ValueError):
        d = {}
    d[_cred_key(as_host or url)] = _file_stamp()
    try:
        _refused_path().parent.mkdir(parents=True, exist_ok=True)
        _refused_path().write_text(json.dumps(d))
    except OSError:
        pass


def _mask(text: str, *secrets) -> str:
    for x in sorted((x for x in secrets if x), key=len, reverse=True):
        text = re.sub(re.escape(x), "***", text, flags=re.I)
    return text


def _textboxes(snapshot: str) -> list:
    """[(name, ref)] of the text boxes in a Playwright snapshot."""
    return [(m.group(1) or "", m.group(2)) for m in re.finditer(r'textbox(?: "([^"]*)")?(?: \[active\])? \[ref=(e\d+)\]', snapshot)]


def _button(snapshot: str, word: str) -> str:
    m = re.search(r'button "%s[^"]*"(?: \[[a-z]+\])* \[ref=(e\d+)\]' % re.escape(word), snapshot, re.I)
    return m.group(1) if m else ""


def _settle(session: str, run, seconds: int = 5):
    pw(session, ["eval", "() => new Promise(r => setTimeout(r, %d))" % (seconds * 1000)], run, timeout=seconds + 30)


def _snap(session: str, run) -> str:
    return (pw(session, ["snapshot"], run, timeout=60).stdout or "")


def _wait_for(session: str, run, want, tries: int = 15) -> tuple:
    """(snapshot, textboxes): poll the page every 3 s until `want(textboxes)` finds a field: a local stack renders its login page slowly the first time
    (a fixed 5 s wait saw an empty page on 2026-12-02)."""
    snap, boxes = "", []
    for _ in range(tries):
        _settle(session, run, 3)
        snap = _snap(session, run)
        boxes = _textboxes(snap)
        if want(boxes):
            break
    return snap, boxes


def _origin_of(landed: str) -> str:
    try:
        p = urlparse(landed)
        return "%s://%s" % (p.scheme, p.netloc.lower()) if p.scheme and p.netloc else ""
    except ValueError:
        return ""


def _on_origin(session: str, run, o: str) -> bool:
    """Is the page still on the origin that was checked? The password is typed only if it is: a redirect to another origin (single sign-on, a proxy) gets nothing."""
    return _origin_of(current_url(session, run)) == o.lower()


def autologin(url: str, session: str, run=subprocess.run, as_host: str = "") -> tuple:
    """(ok, text): sign in as the TEST user of browser.env on the host's own login page (user name, Continue, password, Enter), save the session and lock
    the profile. The password goes only into that form, and only while the page is on the origin that was checked: it is not printed, not put in the text
    returned, not logged. Never production. A refused password is not tried again until browser.env changes."""
    o = origin(url)
    if not o:
        return False, "%r is not a plain origin (scheme://host[:port]): the plugin signs in only on one" % url[:80]
    user, password, why = creds(o, as_host)
    if not user:
        return False, why
    if refused_before(o, as_host):
        return False, "a sign-in on %s was refused with this browser.env: change the file, then check again (the same password is not tried twice)" % o
    _DEADLINE.append(time.time() + 2 * budget_s())      # a slow first render, then two page steps: each playwright-cli call can take tens of seconds
    saved = False
    try:
        r = open_session(session, o + "/account/login", run)
        if _failed(r):
            return False, _failed(r)
        _, boxes = _wait_for(session, run, lambda b: any(re.search(r"email|user", n, re.I) for n, _r in b))
        field = next((ref for name, ref in boxes if re.search(r"email|user", name, re.I)), "")
        if not field:
            return False, "the login page of %s shows no user name field: sign in by hand (`shipwright browser login --host %s`)" % (o, o)
        if not _on_origin(session, run, o):
            pw(session, ["close"], run, timeout=60)
            return False, "the login page of %s moved to another origin (%s): nothing was typed" % (o, _origin_of(current_url(session, run)) or "unknown")
        one_page = next((ref for name, ref in boxes if re.search(r"password", name, re.I)), "")     # user name and password on one form
        if _failed(pw(session, ["fill", field, user], run, timeout=30)):
            return False, "the user name could not be filled on %s: sign in by hand (`shipwright browser login --host %s`)" % (o, o)
        if one_page:
            pwd = one_page
        else:
            nxt = ""
            for _ in range(6):         # the button reads "Loading" (disabled) until the page's scripts are ready: click it only when it is enabled
                snap = _snap(session, run)
                nxt = _button(snap, "Continue") or _button(snap, "Next")
                if nxt:
                    break
                _settle(session, run, 3)
            pw(session, ["click", nxt] if nxt else ["press", "Enter"], run, timeout=30)
            _, boxes = _wait_for(session, run, lambda b: any(re.search(r"password", n, re.I) for n, _r in b), tries=8)
            pwd = next((ref for name, ref in boxes if re.search(r"password", name, re.I)), "")
            if not pwd:
                return False, "the sign-in of %s did not reach a password field (single sign-on or another step): sign in by hand (`shipwright browser login --host %s`)" % (o, o)
            if not _on_origin(session, run, o):
                pw(session, ["close"], run, timeout=60)
                return False, "the sign-in of %s moved to another origin (%s): the password was not typed" % (o, _origin_of(current_url(session, run)) or "unknown")
        if _failed(pw(session, ["fill", pwd, password], run, timeout=30)):
            return False, "the password could not be filled on %s: sign in by hand (`shipwright browser login --host %s`)" % (o, o)
        pw(session, ["press", "Enter"], run, timeout=30)
        _settle(session, run, 6)
        landed = current_url(session, run)
        if "/account/login" in landed:                 # a slow page: look again before calling it a refusal
            _settle(session, run, 8)
            landed = current_url(session, run)
        if not landed or "/account/login" in landed or landed.startswith(("chrome-error:", "about:")):
            seen = " | ".join(l.strip(" -") for l in _snap(session, run).splitlines() if re.search(r"alert|error|incorrect|invalid|locked|expired", l, re.I))
            pw(session, ["close"], run, timeout=60)
            if landed and "/account/login" in landed and seen:       # refused only when the page says so: a page that is still loading is not a refusal
                _note_refused(o, as_host)
            shown = _mask(urlparse(landed).geturl().split("?")[0].split("#")[0] if landed else "nothing", password, user)
            says = _mask(seen, password, user)[:200]
            return False, ("the stored TEST user did not sign in on %s (landed on %s%s): check browser.env; nothing was changed"
                           % (o, shown, "; the page says: " + says if says else ""))
        pw(session, ["state-save", str(state_file(session))], run, timeout=30)
        pw(session, ["close"], run, timeout=60)
        lock(session)
        saved = True
        return True, "signed in on %s as the TEST user of browser.env (session %s)" % (o, session)
    except subprocess.TimeoutExpired:
        return False, "ENV: the automatic sign-in on %s did not finish in time" % o
    except (OSError, subprocess.SubprocessError) as e:
        return False, "ENV: could not run %s (%s)" % (CLI, type(e).__name__)
    finally:
        if not saved:                                   # an early return must not leave a headless browser with the user name typed in it
            try:
                pw(session, ["close"], run, timeout=30)
            except (OSError, subprocess.SubprocessError):
                pass
        _DEADLINE.pop()


def check_one(url: str, session: str, run=subprocess.run, live: bool = False, auto: bool = True) -> tuple:
    """(signed_in, text) for one origin: open /me and see where it lands; only a /account/login URL means signed out. Signs in by itself only from a person's browser.env (see `autologin`).
    `live`: look in the browser that is already open (the window the person signed in to) instead of opening a fresh one."""
    _DEADLINE.append(time.time() + budget_s())
    try:
        if live:
            r = pw(session, ["goto", url + "/me"], run)
        else:
            r = open_session(session, "about:blank", run)
            if not _failed(r) and state_file(session).is_file():
                pw(session, ["state-load", str(state_file(session))], run, timeout=30)
            if not _failed(r):
                r = pw(session, ["goto", url + "/me"], run)
        if _failed(r):
            return False, _failed(r)            # the browser never got to the host: that says nothing about the host (it was read as UNREACHABLE)
        landed = current_url(session, run)
    except subprocess.TimeoutExpired:
        return False, ("ENV: the browser check of %s did not finish within %ss (playwright-cli is slow or stuck on this machine; "
                       "SHIPWRIGHT_BROWSER_TIMEOUT_S sets the limit). Not a stop: record the browser criteria unverified and go on." % (url, budget_s()))
    except (OSError, subprocess.SubprocessError) as e:
        return False, "ENV: could not run %s (%s): install it (`npm i -g @playwright/cli`), or record every browser criterion unverified" % (CLI, type(e).__name__)
    finally:
        _DEADLINE.pop()
    if landed.startswith(("chrome-error:", "about:")) or not landed:
        return False, ("ENV: UNREACHABLE: %s did not load (the browser showed its own error page). Start the app on that origin first (a dev server or the local stack), "
                       "then check again. Not a stop: record the browser criteria unverified and go on." % url)
    if "/account/login" in landed:
        if auto and not live and creds(url)[0]:
            ok, said = autologin(url, session, run)
            if ok:
                return check_one(url, session, run, auto=False)
            return False, "ENV: SIGNED OUT on %s (session %s) and the automatic sign-in failed: %s" % (url, session, said)
        return False, ("ENV: SIGNED OUT on %s (session %s). Not a stop: record the browser criteria unverified and go on. %s"
                       % (url, session, SETUP % {"url": url, "file": creds_path()}))
    return True, "signed in on %s (session %s), landed on %s" % (url, session, landed)


def login(url: str, session: str, done: bool = False, run=subprocess.run) -> dict:
    """Without `done`: open the login page in a visible window on the session's persistent profile; a person signs in there. With `done`: check the session
    is signed in, close the browser (the profile keeps the cookies) and lock the profile to the user."""
    try:
        if not done:
            open_session(session, url + "/account/login", run, headed=True)
            return {"ok": True, "text": ("opened %s/account/login in a visible window (session %s).\nSign in there as the staging TEST user, never a real person's account. "
                                         "The plugin types nothing in this window and stores no password.\nWhen the page shows you signed in, run: shipwright browser login --done --host %s"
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
