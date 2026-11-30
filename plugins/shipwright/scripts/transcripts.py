#!/usr/bin/env python3
"""What a run's Claude Code transcripts say about it: time spent, models and tokens, cost, errors, and where its activity went.

Telemetry events only exist since the plugin recorded them; the transcripts Claude Code keeps for every session ($CLAUDE_CONFIG_DIR or ~/.claude,
projects/<folder>/<session>.jsonl, with the subagents' own transcripts under <session>/subagents/) hold all of it for every run, older ones too.
Only counts, model names, tool names and the first words of an error are read out; nothing is written anywhere but a local cache of those counts
($SHIPWRIGHT_HOME/telemetry/transcripts-cache.json). Standard library only."""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import home  # noqa: E402

TOKENS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
SCAN_VERSION = "6"             # change it when scan() reads something new: cached scans of the old shape are read again
ACTIVE_GAP_S = 5 * 60          # a gap longer than this between two transcript lines, with no command running, is time nobody was working
KEY_IN = re.compile(r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]{1,9}-\d{1,7})(?![0-9])")
SOURCES = ((re.compile(r"Shipwright guard"), "Shipwright guard"), (re.compile(r"Shipwright scope"), "Shipwright scope"),
           (re.compile(r"auto mode classifier|classifier gave no verdict"), "auto-mode classifier"),
           (re.compile(r"doesn't want to proceed|rejected"), "you declined"), (re.compile(r"hook error"), "another hook"),
           (re.compile(r"<tool_use_error>"), "Claude Code"), (re.compile(r"^Exit code \d+"), "command failed"))


def claude_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"))


def find(session: str) -> tuple:
    """(the main transcript or None, the session's folder of subagent transcripts or None). Either may be missing on this machine."""
    sid = "".join(c for c in (session or "") if c.isalnum() or c == "-")
    if len(sid) < 8:
        return None, None
    root = claude_dir() / "projects"
    main = sorted(root.glob("*/%s*.jsonl" % sid))
    subs = sorted(p for p in root.glob("*/%s*/subagents" % sid) if p.is_dir() and next(p.glob("*.jsonl"), None))   # a folder of .meta.json alone holds no transcript
    if not main and not subs:       # a session run under another Claude config folder (a bench, a second profile): where its hooks saw it
        try:
            import telemetry
            seen = telemetry.remembered(sid, "transcript")
        except Exception:  # noqa: BLE001
            seen = ""
        if seen and Path(seen).name.startswith(sid) and Path(seen).suffix == ".jsonl":
            sub = Path(seen).with_suffix("") / "subagents"
            main = [Path(seen)] if Path(seen).is_file() else []
            subs = [sub] if sub.is_dir() and next(sub.glob("*.jsonl"), None) else []
    return (main[0] if main else None), (subs[0] if subs else None)


def _ts(s) -> float:
    import datetime
    try:
        return datetime.datetime.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _text(c) -> str:
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return " ".join(str(x.get("text") or "") for x in c if isinstance(x, dict))
    return ""


def _source(text: str) -> str:
    return next((name for rx, name in SOURCES if rx.search(text)), "other")


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def scan(path: Path) -> dict:
    """The transcript as compact records: times, replies (model and tokens, each reply once), errors, tool calls and how long each command ran.
    A line it cannot read is skipped; one bad line never hides the rest."""
    times, replies, api, tool_err, calls, started, spans, prompts = [], {}, [], [], [], {}, [], []
    brief = None
    try:
        fh = open(path, errors="replace")
    except OSError:
        return {}
    with fh:
        for line in fh:
            try:
                d = json.loads(line)
                if not isinstance(d, dict):
                    continue
                t = _ts(d.get("timestamp"))
                if t:
                    times.append(t)
                m = d.get("message") if isinstance(d.get("message"), dict) else {}
                if brief is None and d.get("type") == "user" and m.get("role") == "user":
                    brief = KEY_IN.findall(_text(m.get("content"))[:4000])               # the tickets its first prompt names: only the keys are kept
                if t and _is_prompt(d, m):
                    prompts.append(t)                                                # the person spoke: the gap before it was a wait on them
                if d.get("isApiErrorMessage"):
                    msg = " ".join(_text(m.get("content")).replace("API Error:", "").split())
                    api.append((t, re.split(r"(?<=[.!?])\s", msg)[0][:80]))          # its first sentence
                    continue
                u = m.get("usage") if isinstance(m.get("usage"), dict) else None
                if m.get("role") == "assistant" and u and m.get("model") and m.get("model") != "<synthetic>":
                    replies[m.get("id") or d.get("uuid")] = (t, str(m["model"]), [_int(u.get(k)) for k in TOKENS])   # one reply spans lines
                for b in m.get("content") if isinstance(m.get("content"), list) else []:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use":
                        inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                        name = str(b.get("name") or "?")
                        if name in ("Agent", "Task"):
                            name = "agent %s" % (inp.get("subagent_type") or "general-purpose")
                        elif name == "Skill":
                            name = "skill %s" % (inp.get("skill") or "?")
                        calls.append((t, name))
                        if b.get("id") and t:
                            started[b["id"]] = t
                    elif b.get("type") == "tool_result":
                        t0 = started.pop(b.get("tool_use_id"), None)
                        if t0 and t and t > t0:
                            spans.append((t0, t))                                     # a command was running: work, however long
                        if b.get("is_error"):
                            txt = " ".join(_text(b.get("content")).split())
                            tool_err.append((t, _source(txt), txt[:90]))
            except Exception:  # noqa: BLE001
                continue
    return {"times": times, "replies": list(replies.values()), "api": api, "tool_err": tool_err, "calls": calls, "spans": spans, "prompts": prompts,
            "brief_keys": sorted(set(brief or []))}


def _is_prompt(d: dict, m: dict) -> bool:
    """A message the person typed: Claude Code marks it origin kind "human"; older transcripts carry no origin, so there it is a user line
    that is not a tool result, not meta (hook feedback, skill text) and not a tag Claude Code wrote."""
    if d.get("type") != "user" or d.get("isMeta"):
        return False
    origin = d.get("origin")
    if isinstance(origin, dict):
        return origin.get("kind") == "human"
    c = m.get("content")
    if isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return False
        c = _text(c)
    return isinstance(c, str) and bool(c.strip()) and not c.lstrip().startswith("<")


def _key(p: Path) -> str:
    st = p.stat()
    return "%s|%s|%d|%d" % (SCAN_VERSION, p, st.st_size, int(st.st_mtime))


def _cached(path: Path, cache: dict) -> dict:
    k = _key(path)
    if k not in cache:
        cache[k] = scan(path)
    return cache[k]


def _cache_file() -> Path:
    return home() / "telemetry" / "transcripts-cache.json"


def _load_cache() -> dict:
    try:
        c = json.loads(_cache_file().read_text())
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_cache(cache: dict) -> None:
    """Every session's scans are kept; only a scan whose file is gone, changed since or read by an older reader is dropped."""
    keep = {}
    for k, v in cache.items():
        parts = k.split("|")
        if len(parts) != 4 or parts[0] != SCAN_VERSION:
            continue
        try:
            if _key(Path(parts[1])) == k:
                keep[k] = v
        except OSError:
            continue
    try:
        f = _cache_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp%d" % os.getpid())
        tmp.write_text(json.dumps(keep))
        os.replace(tmp, f)
    except OSError:
        pass


def _union(intervals: list) -> float:
    total, end = 0.0, None
    for a, b in sorted(intervals):
        if end is None or a > end:
            total += b - a
            end = b
        elif b > end:
            total += b - end
            end = b
    return total


def _clip_to(intervals: list, lo: float, hi: float) -> list:
    return [(max(a, lo), min(b, hi)) for a, b in intervals if min(b, hi) > max(a, lo)]


def owners(sub_dir: Path, known, cache: dict) -> dict:
    """agent file -> the ticket it worked on, for a session that worked several tickets: the one ticket among KNOWN its brief names, else its
    parent agent's, else "" (shared: it is nobody's alone)."""
    out, parent = {}, {}
    for f in sorted(sub_dir.glob("*.jsonl")) if sub_dir else []:
        try:
            ks = [k for k in _cached(f, cache).get("brief_keys") or [] if k in known]
        except OSError:
            ks = []
        out[f] = ks[0] if len(ks) == 1 else ("" if ks else None)
        try:
            parent[f] = sub_dir / ("agent-%s.jsonl" % (json.loads(f.with_suffix(".meta.json").read_text()).get("parentAgentId") or "-"))
        except (OSError, ValueError, AttributeError):
            parent[f] = None
    for f in out:
        g, n = f, 0
        while out.get(g) is None and parent.get(g) and n < 4:
            g, n = parent[g], n + 1
        out[f] = out.get(g) or ""
    return out


def stats(session: str, start: float = 0, end: float = 0, price=None, detail: bool = False, key: str = "", known=()) -> dict:
    """Time, models, tokens, cost, errors and activity of a session between start and end (epoch seconds; 0 = open). {} when no transcript.

    Time inside a window is split three ways, each second in one: working (a transcript line within ACTIVE_GAP_S of the last, the session's or a
    subagent's, or a command running), waiting on the person (a longer gap that ends with the person typing, minus any work in it) and idle (the
    rest). Working never exceeds the window. With DETAIL, the errors are listed one by one (time, kind, source, first words) and every subagent
    that ran in the window is listed with its own span, replies and cost."""
    main_path, sub_dir = find(session)
    if not main_path and not sub_dir:
        return {}
    cache = _load_cache()
    lo, hi = start or 0, end or float("inf")
    inside = lambda t: lo - 60 <= t <= hi + 60  # noqa: E731
    files = ([main_path] if main_path else []) + (sorted(sub_dir.glob("*.jsonl")) if sub_dir else [])
    shared = bool(key) and len(set(known)) > 1
    if shared:
        # several tickets in one session: a ticket's numbers are its own subagents' (by their brief). The session's own thread worked them
        # all and is nobody's alone, so it is left out here rather than counted under each (2026-11-30, nine tickets in one session)
        own = owners(sub_dir, set(known), cache)
        files = [f for f in files if f != main_path and own.get(f) == key]
    times, work, prompts = [], [], []
    replies, sub_replies = Counter(), Counter()
    tok, sub_tok = defaultdict(lambda: [0, 0, 0, 0]), defaultdict(lambda: [0, 0, 0, 0])
    api, tool_err, calls, agents = Counter(), Counter(), Counter(), 0
    errors, agent_list = [], []
    for f in files:
        try:
            s = _cached(f, cache)
        except OSError:
            continue
        is_main = f == main_path
        ft = [t for t in s.get("times") or [] if inside(t)]
        if not ft:
            continue
        pts = sorted(ft)
        if is_main:
            times = pts
            prompts = sorted(t for t in s.get("prompts") or [] if inside(t))
        else:
            agents += 1
        work += [(a, b) for a, b in zip(pts, pts[1:]) if b - a <= ACTIVE_GAP_S]
        work += [(a, b) for a, b in s.get("spans") or [] if inside(a)]
        a_tok = defaultdict(lambda: [0, 0, 0, 0])
        for t, model, u in s.get("replies") or []:
            if inside(t):
                (replies if is_main else sub_replies)[model] += 1
                bucket = tok if is_main else sub_tok
                bucket[model] = [x + y for x, y in zip(bucket[model], u)]
                a_tok[model] = [x + y for x, y in zip(a_tok[model], u)]
        api.update(x for t, x in s.get("api") or [] if inside(t))
        tool_err.update(src for t, src, txt in s.get("tool_err") or [] if inside(t))
        calls.update(name for t, name in s.get("calls") or [] if inside(t))
        if detail:
            who = "session" if is_main else f.stem
            errors += [(t, "api", "API", x, who) for t, x in s.get("api") or [] if inside(t)]
            errors += [(t, "tool", src, txt, who) for t, src, txt in s.get("tool_err") or [] if inside(t)]
            if not is_main:
                agent_list.append({"id": f.stem.replace("agent-", "", 1), "start": pts[0], "end": pts[-1], "type": _agent_type(f),
                                   "replies": sum(1 for t, _, _ in s.get("replies") or [] if inside(t)),
                                   "tokens": {m: dict(zip(TOKENS, u)) for m, u in a_tok.items()}})
    _save_cache(cache)

    def usd(per_model):
        if price is None:
            return None
        tot, known = 0.0, False
        for model, u in per_model.items():
            v = price(dict(zip(TOKENS, u)), model)
            if v is not None:
                tot, known = tot + v, True
        return round(tot, 2) if known else None
    all_tok = defaultdict(lambda: [0, 0, 0, 0])
    for src in (tok, sub_tok):
        for model, u in src.items():
            all_tok[model] = [x + y for x, y in zip(all_tok[model], u)]
    windowed = bool(start and end)
    if windowed:
        work = _clip_to(work, lo, hi)
    working = _union(work)
    span = (hi - lo) if windowed else ((times[-1] - times[0]) if len(times) > 1 else working)
    waiting = 0.0
    pts = sorted(times + ([lo, hi] if windowed else []))
    for a, b in zip(pts, pts[1:]):
        if b - a > ACTIVE_GAP_S and any(abs(p - b) <= 2 for p in prompts):     # the gap ended with the person typing: the run waited on them
            covered = _union(_clip_to(work, a, b))
            waiting += max(0.0, (b - a) - covered)
    working = min(working, span)
    waiting = min(waiting, max(0.0, span - working))
    out = {"transcript": str(main_path or sub_dir), "main": bool(main_path), "wall_min": round((times[-1] - times[0]) / 60, 1) if len(times) > 1 else 0,
           "window_min": round(span / 60, 1), "active_min": round(working / 60, 1), "waiting_min": round(waiting / 60, 1),
           "idle_min": round(max(0.0, span - working - waiting) / 60, 1),
           "replies": dict(replies), "sub_replies": dict(sub_replies), "agents": agents,
           "tokens": {m: dict(zip(TOKENS, u)) for m, u in all_tok.items()}, "usd": usd(all_tok), "usd_agents": usd(sub_tok),
           "usd_by_model": {m: usd({m: u}) for m, u in tok.items()}, "usd_agents_by_model": {m: usd({m: u}) for m, u in sub_tok.items()},
           "api_errors": dict(api), "tool_errors": dict(tool_err), "calls": dict(calls), "own_agents_only": shared}
    if detail:
        out["errors"] = sorted(errors)
        for ag in agent_list:
            ag["usd"] = usd({m: [ag["tokens"][m][k] for k in TOKENS] for m in ag["tokens"]})
        out["agent_list"] = sorted(agent_list, key=lambda x: x["start"])
    return out


def _agent_type(f: Path) -> str:
    """The subagent's type from the .meta.json Claude Code writes next to its transcript, or ""."""
    try:
        meta = json.loads(f.with_suffix(".meta.json").read_text())
        return str(meta.get("agentType") or meta.get("subagent_type") or meta.get("type") or "")[:60] if isinstance(meta, dict) else ""
    except (OSError, ValueError):
        return ""


def _m(n: float) -> str:
    return "%.1fM" % (n / 1e6) if n >= 1e6 else ("%dk" % round(n / 1e3) if n >= 1e3 else str(int(n)))


def money(v: float) -> str:
    return "$%.2f" % v if v < 10 else "$%.0f" % v


def lines(s: dict) -> list:
    """The stats as plain report lines; a line with nothing in it is left out."""
    if not s:
        return []
    out = []
    if not s.get("main"):
        out.append("(only the subagents' transcripts are on this machine%s: the session's own time and replies are unknown)" % (
            "" if s.get("agents") else ", and none of them ran during this run"))
    if s.get("wall_min"):
        out.append("time: %.1f h from first to last message, %.1f h of it working (the session, its subagents or a command running)" % (
            s["wall_min"] / 60, s["active_min"] / 60))
    if s.get("tokens"):
        tot = [sum(u.get(k, 0) for u in s["tokens"].values()) for k in TOKENS]
        models = ["%s (%d replies)" % kv for kv in sorted(s["replies"].items(), key=lambda kv: -kv[1])]
        models += ["%s (%d replies in subagents)" % kv for kv in sorted((s.get("sub_replies") or {}).items(), key=lambda kv: -kv[1])]
        out.append("model: %s%s; tokens %s in, %s out, %s cache written, %s cache read%s" % (
            ", ".join(models) or ", ".join(s["tokens"]), "; %d subagent(s)" % s["agents"] if s.get("agents") else "",
            _m(tot[0]), _m(tot[1]), _m(tot[2]), _m(tot[3]),
            "; about %s%s" % (money(s["usd"]), " (subagents %s of it)" % money(s["usd_agents"]) if s.get("usd_agents") else "") if s.get("usd") is not None else ""))
    errs = []
    if s.get("api_errors"):
        errs.append("%d API error(s): %s" % (sum(s["api_errors"].values()), "; ".join("%s (%d)" % kv for kv in sorted(s["api_errors"].items(), key=lambda kv: -kv[1])[:3])))
    if s.get("tool_errors"):
        errs.append("%d tool call(s) refused or failed: %s" % (sum(s["tool_errors"].values()), ", ".join("%s %d" % kv for kv in sorted(s["tool_errors"].items(), key=lambda kv: -kv[1]))))
    if errs:
        out.append("errors: " + "; ".join(errs))
    if s.get("calls"):
        out.append("most activity: " + ", ".join("%s %d" % kv for kv in Counter(s["calls"]).most_common(6)))
    return out
