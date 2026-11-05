"""The decision layer: which steps a ticket needs, decided before any of them is paid for. Stdlib only, no model calls.

It only ever lightens a task on positive evidence (the ticket names test or docs files and shows no risk trigger).
Anything unclear gets the full pipeline. The route is recorded with its reasons, and the chief may escalate it, never lower it."""

from __future__ import annotations

import re
from pathlib import Path

import taskstate as ts

CLASSES = ("trivial-safe", "standard", "high-risk")
BUDGET_USD = {"trivial-safe": 0.75, "standard": 4.0, "high-risk": 8.0}  # initial guesses; tune from measured runs

TRIGGERS = {
    "sql": r"\b(sql|migrations?|stored proc\w*|schema|dbup|ef core|entity framework)\b|\.sql\b",
    "security": r"\b(auth\w*|permissions?|rbac|security|secrets?|tokens?|credentials?|passwords?|pii|gdpr|encrypt\w*|vulnerab\w*|sso|oauth|cve)\b",
    "data": r"\b(production|prod data|backfill|data fix|purge|delete[sd]? (?:all|data|records))\b",
    "infra": r"\b(deploy\w*|pipelines?|terraform|helm|kubernetes|infra\w*|github actions)\b",
    "contract": r"\b(api contract|breaking change|endpoints?|graphql|openapi|webhooks?|public api|response shape|dto)\b",
    "ui": r"\b(ui|angular|components?|templates?|css|scss|figma|screens?|pages?|buttons?|modal|layout|a11y|accessib\w*|responsive)\b",
}
RISKY = ("sql", "security", "data", "infra")  # these alone make a task high-risk
REPOS = {
    "fe-workspace": r"fe-workspace|\bfrontend\b|\bangular\b",
    "degreed-coach-builder": r"coach-builder|coach builder",
    "degreed-assistant": r"degreed-assistant",
    "Degreed": r"\.net\b|\btrunk/|\bbackend monolith\b|Degreed\.Web",
}
RESEARCH_WORDS = r"\b(integrat\w+|third[- ]party|library|vendor|build vs buy|new service|sdk|options?|evaluate)\b"
PATH_RE = re.compile(r"[\w./\\-]+\.(?:py|ts|tsx|js|cs|sql|html|scss|css|md|rst|txt|json|ya?ml)\b")
TEST_WORDS = r"\b(tests?|specs?|flaky|unit tests?|assertions?|fixtures?)\b"
DOC_WORDS = r"\b(readme|docs?|documentation|typo|comment|changelog)\b"


def named_paths(text: str) -> list:
    out = []
    for m in PATH_RE.finditer(text or ""):
        p = m.group(0).replace("\\", "/").split("::")[0]
        if "/" in p or "." in p:
            out.append(p)
    return sorted(set(out))


def decide(kind: str, text: str, paths=(), repos=()) -> dict:
    low = (text or "").lower()
    hits = {k: bool(re.search(rx, low)) for k, rx in TRIGGERS.items()}
    named = sorted(set(named_paths(text)) | set(paths))
    prod = [p for p in named if not (ts.is_test_path(p) or ts.is_doc_path(p))]
    repos_hit = sorted(set(repos) | {r for r, rx in REPOS.items() if re.search(rx, low)})
    reasons = []
    for k in RISKY:
        if hits[k]:
            reasons.append("%s signal in the ticket" % k)
    if len(repos_hit) >= 2:
        reasons.append("touches more than one repo (%s)" % ", ".join(repos_hit))
    high = bool(reasons)
    safe_paths = bool(named) and not prod
    safe_topic = bool(re.search(TEST_WORDS, low) or re.search(DOC_WORDS, low))
    if high:
        cls = "high-risk"
    elif safe_paths and safe_topic and not hits["ui"] and not hits["contract"]:
        cls = "trivial-safe"
        reasons.append("only test or docs files are named (%s) and no risk trigger appears" % ", ".join(named[:3]))
    else:
        cls = "standard"
        if prod:
            reasons.append("names production files (%s)" % ", ".join(prod[:3]))
        elif not named:
            reasons.append("no files named, so the scope is unknown")
        else:
            reasons.append("no positive evidence that the change is test or docs only")
    light = cls == "trivial-safe"
    steps = {
        "triage": ("light" if light else "full") if kind == "bug" else "none",
        "rca": kind == "bug" and not light,
        "claim_verifier": kind == "bug" and not light,
        "research": kind == "feature" and bool(re.search(RESEARCH_WORDS, low)) and not light,
        "plan_review": not light,
        "interrogator": cls == "high-risk" or hits["contract"],
        "ux_review": hits["ui"] and not light,
        "review": "light" if light else "full",
        "verify": "none" if light else "per-playbook",
    }
    return {
        "by": "router", "version": 1, "class": cls, "tier": "small" if light else "standard", "reasons": reasons,
        "signals": [k for k, v in hits.items() if v], "named_paths": named, "repos": repos_hit,
        "steps": steps, "budget_usd": BUDGET_USD[cls],
        "escalate_if": ["a non-test, non-docs file must change", "the failing test does not reproduce", "a risk trigger turns up during the work"],
    }


def escalate(route: dict, to: str, reason: str) -> dict:
    """Raise the class (never lower it): the route is rebuilt from the chosen class with the reason recorded."""
    if to not in CLASSES or CLASSES.index(to) <= CLASSES.index(route.get("class", "standard")):
        raise ValueError("a route can only be escalated to a higher class (%s); lowering it is the human's call" % " < ".join(CLASSES))
    r = dict(route)
    r["class"], r["budget_usd"] = to, BUDGET_USD[to]
    s = dict(route["steps"])
    s.update({"plan_review": True, "review": "full", "verify": "per-playbook", "triage": "full" if s["triage"] != "none" else "none"})
    s["rca"] = s["claim_verifier"] = s["triage"] == "full"
    s["interrogator"] = to == "high-risk" or s["interrogator"]
    r["steps"], r["tier"] = s, "standard"
    r["reasons"] = list(route["reasons"]) + ["escalated to %s: %s" % (to, reason)]
    return r


def summary(r: dict) -> str:
    on = [k for k, v in r["steps"].items() if v and v not in ("none",)]
    off = [k for k, v in r["steps"].items() if not v or v == "none"]
    lines = ["route: %s (tier %s, budget about $%.2f)" % (r["class"], r["tier"], r["budget_usd"])]
    lines += ["  why: " + x for x in r["reasons"]]
    lines.append("  runs: " + ", ".join("%s=%s" % (k, r["steps"][k]) if isinstance(r["steps"][k], str) else k for k in on))
    lines.append("  skips: " + (", ".join(off) or "nothing"))
    return "\n".join(lines)
