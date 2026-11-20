"""Test-user profiles (name, URL, user name, org; never a password) kept under $SHIPWRIGHT_HOME. Stdlib only."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from common import (KEY_RE, MAX_VERIFIER_ROUNDS, HOW_SURE, VERDICTS, REPRO_STATUS, CONFIDENCE, SECRET_WORDS, NAME_RE, home)  # noqa: F401


class ProfileError(Exception):
    pass


def _profiles_path() -> Path:
    return home() / "profiles.json"


def _read_profiles() -> dict:
    try:
        return json.loads(_profiles_path().read_text())
    except (OSError, ValueError):
        return {"default": None, "profiles": {}}


def _write_profiles(data: dict) -> None:
    _profiles_path().parent.mkdir(parents=True, exist_ok=True)
    _profiles_path().write_text(json.dumps(data, indent=2, sort_keys=True))


def add_profile(name, url, user, org="", session="", note="", make_default=False, serve_port="") -> None:
    if not NAME_RE.match(name):
        raise ProfileError("profile name must be lowercase letters, digits and dashes")
    if not url.startswith("https://"):
        raise ProfileError("the environment URL must be https")
    if not user.strip():
        raise ProfileError("a profile needs the user name to sign in as")
    if any(w in ("%s %s %s" % (user, note, session)).lower() for w in SECRET_WORDS):
        raise ProfileError("profiles hold no secrets: leave passwords and tokens out (sign in through the browser session)")
    if session and not re.match(r"^[A-Za-z0-9_-]+$", session):
        raise ProfileError("session names use letters, digits, dashes and underscores")
    if serve_port and not (str(serve_port).isdigit() and 1024 <= int(serve_port) <= 65535):
        raise ProfileError("serve_port is a port number between 1024 and 65535")
    data = _read_profiles()
    data["profiles"][name] = {"name": name, "url": url, "user": user, "org": org, "session": session, "note": note}
    if serve_port:
        data["profiles"][name]["serve_port"] = str(serve_port)
    if make_default or data.get("default") is None:
        data["default"] = name
    _write_profiles(data)


def list_profiles() -> list:
    data = _read_profiles()
    return [dict(v, default=(k == data.get("default"))) for k, v in sorted(data["profiles"].items())]


def use_profile(name) -> None:
    data = _read_profiles()
    if name not in data["profiles"]:
        raise ProfileError("no profile %r" % name)
    data["default"] = name
    _write_profiles(data)


def remove_profile(name) -> None:
    data = _read_profiles()
    if name not in data["profiles"]:
        raise ProfileError("no profile %r" % name)
    del data["profiles"][name]
    if data.get("default") == name:
        data["default"] = next(iter(sorted(data["profiles"])), None)
    _write_profiles(data)


def mark_dev_env(repo: str, path: str, by: str, when: str) -> dict:
    """The person's statement that a repo's local env file holds dev keys only, so a run may replay with the real model using it. Records the repo,
    the path, who and when; never the file's values. Set by the person in their own terminal: the guard refuses it from a run."""
    if not re.match(r"^[A-Za-z0-9._-]+$", repo or ""):
        raise ProfileError("--repo is a clone name, e.g. degreed-coach-builder")
    if not path or path.startswith("/") or ".." in path.split("/"):
        raise ProfileError("--file is a path inside the repo, e.g. backend/.env")
    if not by.strip():
        raise ProfileError("--by NAME: who says these are dev keys")
    data = _read_profiles()
    data.setdefault("dev_envs", {})[repo] = {"file": path, "by": by, "at": when}
    _write_profiles(data)
    return data["dev_envs"][repo]


def dev_envs() -> dict:
    """{repo: {file, by, at}}: the env files a person marked as dev keys only."""
    return _read_profiles().get("dev_envs") or {}
