"""Constants and helpers shared by the plugin CLI modules (sw.py, ticket.py, checks.py, profiles.py). Stdlib only."""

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


KEY_RE = re.compile(r"^[A-Z][A-Z0-9]{1,9}-\d{1,7}$")


MAX_VERIFIER_ROUNDS = 2


HOW_SURE = {1: "said so", 2: "pointed at the line", 3: "showed the bad case cannot happen", 4: "ran it", 5: "reproduced it in the running app"}


VERDICTS = ("reproduced", "not_reproduced", "cannot_reproduce", "not_a_bug", "needs_data")


REPRO_STATUS = ("reproduced", "not_reproduced", "blocked", "not_attempted")


CONFIDENCE = ("high", "medium", "low")


SECRET_WORDS = ("password", "passwd", "secret", "token", "apikey")


NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


def home() -> Path:
    return Path(os.environ.get("SHIPWRIGHT_HOME") or Path.home() / ".shipwright")
