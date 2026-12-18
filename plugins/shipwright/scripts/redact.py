#!/usr/bin/env python3
"""Redact what a model should not read from ticket text: email addresses, tokens, and the hidden characters and comments that can carry instructions.

    text(s)                 one string
    ticket(t)               a parsed ticket (every string in it; ids, keys and URLs are left alone)
    redact_file(path, raw)  a text attachment: the original moves to `raw`, the redacted text takes its place

Idempotent: redacting twice gives the same text. Standard library only. Names and free-text personal data are NOT detected: this removes what a pattern can
recognise (emails, secrets) and the hidden-instruction tricks; it is a first line, not a guarantee.
"""

from __future__ import annotations

import re
from pathlib import Path

EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,}")
TOKEN = re.compile(
    r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"                                   # a JWT
    r"|(?i:bearer)\s+[A-Za-z0-9._~+/\-]{20,}=*"                                                        # an Authorization header value
    r"|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[bpas]-[0-9A-Za-z\-]{10,}|AKIA[0-9A-Z]{16}|\bsk-[A-Za-z0-9]{20,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"
    r"|(?i:(?:api[_-]?key|token|password|passwd|secret|client[_-]?secret))[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9/+_.\-]{12,}[\"']?")
HIDDEN = re.compile("[​-‏⁠﻿‪-‮⁦-⁩]")
HTML_COMMENT = re.compile(r"<!--[\s\S]*?(?:-->|$)")
SKIP_KEYS = {"key", "id", "url", "saved", "skipped", "size", "mime", "created", "updated", "type", "status", "accountId"}
TEXT_SUFFIXES = {".txt", ".log", ".json", ".csv", ".md", ".xml", ".html", ".htm", ".yml", ".yaml", ".sql", ".har", ".tsv", ".ini", ".cfg", ".conf"}


def text(s: str) -> str:
    if not s:
        return s
    s = HTML_COMMENT.sub("", HIDDEN.sub("", s))
    s = TOKEN.sub("[token]", s)
    return EMAIL.sub("[email]", s)


def ticket(node, key: str = ""):
    """A copy of a parsed ticket with every string redacted (fields named in SKIP_KEYS are kept as they are)."""
    if isinstance(node, str):
        return node if key in SKIP_KEYS else text(node)
    if isinstance(node, list):
        return [ticket(x, key) for x in node]
    if isinstance(node, dict):
        return {k: ticket(v, k) for k, v in node.items()}
    return node


def is_text_file(name: str) -> bool:
    return Path(name).suffix.lower() in TEXT_SUFFIXES


def redact_file(path: Path, raw_dir: Path) -> str:
    """Redact a saved text attachment in place; the original goes to raw_dir. Returns "redacted", "unchanged" or "not text"."""
    path = Path(path)
    if not is_text_file(path.name):
        return "not text"
    try:
        original = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "not text"
    clean = text(original)
    if clean == original:
        return "unchanged"
    raw_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    (raw_dir / path.name).write_text(original, encoding="utf-8")
    (raw_dir / path.name).chmod(0o600)
    path.write_text(clean, encoding="utf-8")
    return "redacted"
