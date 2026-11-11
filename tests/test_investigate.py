import copy
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "plugins" / "shipwright" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import investigate as inv  # noqa: E402

_spec = importlib.util.spec_from_file_location("sw", SCRIPTS / "sw.py")
sw = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("sw", sw)
_spec.loader.exec_module(sw)

_dspec = importlib.util.spec_from_file_location("swdriver_i", ROOT / "plugins" / "shipwright" / "driver" / "swdriver.py")
drv = importlib.util.module_from_spec(_dspec)
sys.modules["swdriver_i"] = drv
_dspec.loader.exec_module(drv)


def git(cwd, *a, env=None):
    e = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t", **(env or {}))
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, env=e, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "src" / "svc"
    r.mkdir(parents=True)
    git(r, "init", "-q", "-b", "main")
    (r / "usage.py").write_text("def flush():\n    for t in turns:\n        post(t)\n")
    git(r, "add", "."); git(r, "commit", "-qm", "per turn rows", env={"GIT_AUTHOR_DATE": "2025-02-01T10:00:00", "GIT_COMMITTER_DATE": "2025-02-01T10:00:00"})
    (r / "usage.py").write_text("def flush():\n    post(sum(turns))\n")
    git(r, "commit", "-qam", "one row at shutdown", env={"GIT_AUTHOR_DATE": "2026-08-31T10:00:00", "GIT_COMMITTER_DATE": "2026-08-31T10:00:00"})
    bad = git(r, "rev-parse", "--short", "HEAD")
    git(r, "tag", "v1.2.33", env={"GIT_COMMITTER_DATE": "2026-10-09T10:00:00"})
    (r / "other.py").write_text("x = 1\n")
    git(r, "add", "."); git(r, "commit", "-qm", "later")
    git(r, "tag", "v1.2.34")
    git(r, "update-ref", "refs/remotes/origin/main", "HEAD")
    return r, bad


def test_release_info_finds_the_first_tag_and_refuses_to_invent_a_deploy_date(repo):
    r, bad = repo
    info = inv.release_info(r, bad)
    assert info["first_release_tag"] == "v1.2.33" and info["commit_date"] == "2026-08-31" and info["tags_containing"] == 2
    assert info["deploy_date"] is None and "not a release date" in info["note"]
    with pytest.raises(ValueError):
        inv.release_info(r, "deadbeef")


def test_history_and_before_show_what_the_code_did_previously(repo):
    r, bad = repo
    assert [h[2] for h in inv.history(r, "usage.py")] == ["one row at shutdown", "per turn rows"]
    assert inv.history(r, "usage.py", since="2026-01-01")[0][2] == "one row at shutdown" and len(inv.history(r, "usage.py", since="2026-01-01")) == 1
    out = inv.before(r, bad, "usage.py")
    assert "post(t)" in out and "post(sum" not in out
    with pytest.raises(ValueError):
        inv.before(r, bad, "other.py")


def test_checkout_is_a_worktree_of_the_local_clone_at_the_freshly_fetched_main_and_never_touches_the_original(repo, tmp_path):
    r, bad = repo
    before_head = git(r, "rev-parse", "HEAD"); before_status = git(r, "status", "--short"); before_branch = git(r, "branch", "--show-current")
    c = inv.checkout("svc", base=r.parent, dest_root=tmp_path / "co")
    d = Path(c["path"])
    assert (d / "usage.py").exists() and "read-only worktree of your clone" in c["source"]
    assert (d / ".git").is_file()                                                                    # a worktree sharing the clone's objects, not a second copy of the repo
    assert git(r, "rev-parse", "HEAD") == before_head and git(r, "status", "--short") == before_status and git(r, "branch", "--show-current") == before_branch
    origin = str(tmp_path / "origin.git")                                                             # a real remote; someone pushes to its main after this checkout was made
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", origin], check=True)
    git(r, "remote", "add", "origin", origin)
    git(r, "push", "-q", "origin", "HEAD:refs/heads/main")
    inv.checkout("svc", base=r.parent, dest_root=tmp_path / "co")                                    # now it follows the real origin/main
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", origin, str(other)], check=True)
    (other / "newer.py").write_text("x = 1\n")
    for cmd in (["add", "-A"], ["commit", "-qm", "newer main"], ["push", "-q", "origin", "HEAD:refs/heads/main"]):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *cmd], cwd=other, check=True, capture_output=True)
    again = inv.checkout("svc", base=r.parent, dest_root=tmp_path / "co")
    assert "updated" in again["source"] and (d / "newer.py").exists()                                 # the next call moves it to the latest main: never stale
    assert git(r, "rev-parse", "HEAD") == before_head and not (r / "newer.py").exists()               # the person's own checkout still has not changed
    fresh = inv.checkout("svc", base=r.parent, dest_root=tmp_path / "co", fresh=True)
    assert Path(fresh["path"]).is_dir() and (Path(fresh["path"]) / "newer.py").exists()
    with pytest.raises(ValueError):
        inv.checkout("../evil", base=r.parent, dest_root=tmp_path / "co")


def test_checkout_clones_from_github_when_there_is_no_local_copy_with_push_disabled(tmp_path):
    calls = []
    remote = tmp_path / "remote"
    remote.mkdir()
    git(remote, "init", "-q", "-b", "main")
    (remote / "m.sql").write_text("select 1\n")
    git(remote, "add", "."); git(remote, "commit", "-qm", "m")

    def fake_run(cmd, **k):
        calls.append(cmd)
        if cmd[:3] == ["gh", "repo", "clone"]:
            return subprocess.run(["git", "clone", "-q", str(remote), cmd[4]], capture_output=True, text=True)
        return subprocess.run(cmd, **k)

    c = inv.checkout("degreed-dbt", base=tmp_path / "none", dest_root=tmp_path / "co", run=fake_run)
    assert calls[0][:4] == ["gh", "repo", "clone", "degreed/degreed-dbt"] and "--depth" in calls[0]
    assert (Path(c["path"]) / "m.sql").exists() and "read-only" in c["source"]
    push = subprocess.run(["git", "remote", "get-url", "--push", "origin"], cwd=c["path"], capture_output=True, text=True).stdout.strip()
    assert push == "/dev/null"

    def failing(cmd, **k):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="not found")

    with pytest.raises(ValueError, match="gh repo clone"):
        inv.checkout("nope", base=tmp_path / "none", dest_root=tmp_path / "co2", run=failing)


def test_search_org_filters_and_orders_active_first(tmp_path):
    data = [{"name": "degreed-dbt", "description": "snowflake models", "pushedAt": "2026-11-06T00:00:00Z", "isArchived": False},
            {"name": "dbt-azuresa", "description": "dbt adapter", "pushedAt": "2020-03-06T00:00:00Z", "isArchived": True},
            {"name": "unrelated", "description": "", "pushedAt": "2026-01-01T00:00:00Z", "isArchived": False}]
    run = lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(data), stderr="")  # noqa: E731
    got = inv.search_org("dbt", run=run)
    assert [g["name"] for g in got] == ["degreed-dbt", "dbt-azuresa"]


# ------------------------------------------------------------------ the proposal checker
def good(tmp_path):
    (tmp_path / "svc").mkdir(exist_ok=True)
    (tmp_path / "svc" / "usage.py").write_text("a\nb\nc\nd\n")
    ref = {"repo": "svc", "path": "usage.py", "line": 2}
    return {
        "ticket": "PD-1", "summary": "voice minutes are short",
        "findings": [{"text": "the report spans first to last timestamp", "how_sure": 4, "evidence": [ref]}],
        "repos_considered": [{"name": n, "status": "read" if n == "svc" else "not_read", "note": "on the path" if n == "svc" else "not on this path: no call crosses to it"} for n in inv.CODE_REPOS],
        "evidence_sources": [{"name": n, "status": "checked", "note": "read it"} for n in ("code", "git history", "release or deploy", "route trace")] + [
            {"name": "observability logs", "status": "not_checked", "note": "no log tool in the session; query: [VOICE_USAGE] for org 100"},
            {"name": "production data", "status": "not_checked", "note": "needs database access; tried: none available"}],
        "dates": [{"what": "change", "date": "2026-08-31", "kind": "commit"}, {"what": "first release tag", "date": "2026-10-09", "kind": "release"}],
        "bug": {"what": "usage rows no longer span the call", "cause": "one row at shutdown", "confidence": "medium", "where": [dict(ref, role="writer")],
                "origin": dict(ref, why="the writer produces one row at shutdown, nothing earlier is wrong"),
                "liveness": [{"path": "usage.py", "status": "alive", "static": "called by the voice shutdown hook (usage.py:2)", "runtime": "VOICE_USAGE logs seen in production last 7 days"}],
                "competing_explanations": ["the report sums durations"],
                "decision": {"next": "reproduce", "why": "the shutdown write is read, but nothing shows the report uses it", "reproduce": {"steps": ["run a 394 s voice session on the main stack", "open the usage report"], "expect": "one row, not per-turn rows; per-turn rows refute the cause"}},
                "regression": {"is_regression": True, "commit": "abc", "previous_behaviour": "one row per response", "intent": "post the usage once so the startup race cannot lose turns"}},
        "failure_modes": [{"text": "a failed shutdown post loses the session", "status": "possible", "evidence": [ref]}],
        "solution": {"options": [{"name": "restore per-turn rows", "summary": "s", "trade_offs": "t", "risks": "r", "first_test": "a 394 s session spans 394 s", "layer": "origin", "restores_previous": True,
                                  "restores": "re-applies the per-response write from commit 37d513c30", "reintroduces": "register the writer before the session starts so early turns are not missed"},
                                 {"name": "start anchor row", "summary": "s", "trade_offs": "t", "risks": "r", "first_test": "x", "layer": "origin", "why_not": "adds a new mechanism where an earlier one existed"}],
                     "recommended": "restore per-turn rows", "why": "w", "decisions_for_human": ["pricing"]},
        "open_items": [{"question": "rows for org 100", "needs": "someone with data access", "tried": ["no database tool in the session"]}],
    }


def lint(p, tmp_path):
    return inv.lint_proposal(p, {"svc": str(tmp_path / "svc")}, sw._check_ref)


def test_a_high_confidence_cause_may_go_straight_to_a_fix_and_the_proposal_says_so(tmp_path):
    p = good(tmp_path)
    p["bug"].update(confidence="high", decision={"next": "fix", "why": "the writer is read, the report reads it, and a test shows it"})
    assert not any("decision" in x for x in lint(p, tmp_path))
    md = inv.render(p)
    assert "**Next step:** fix." in md and "worktree from the latest main" in md
    q = good(tmp_path)
    assert "reproduce on main first" in inv.render(q) and "1. run a 394 s voice session on the main stack" in inv.render(q)


def test_a_complete_proposal_is_accepted_and_renders(tmp_path):
    p = good(tmp_path)
    assert lint(p, tmp_path) == []
    md = inv.render(p)
    assert "Solution proposal" in md and "restores the previous behaviour" in md and "deploy" not in md.split("### Dates")[1].split("##")[0].lower().replace("evidence", "")


@pytest.mark.parametrize("mutate,expect", [
    (lambda p: p["findings"][0].update(evidence=[{"repo": "svc", "path": "ghost.py", "line": 1}]), "does not exist"),
    (lambda p: p["findings"][0].pop("evidence"), "cites no evidence"),
    (lambda p: p["evidence_sources"].pop(), "production data"),
    (lambda p: p["evidence_sources"].pop(0), "was checked"),
    (lambda p: p["repos_considered"].pop(), "repos_considered must say whether"),
    (lambda p: p["repos_considered"][0].update(note=""), "repos_considered"),
    (lambda p: p["solution"]["options"][1].pop("why_not"), "say why not"),
    (lambda p: p["evidence_sources"][3].update(note=""), "needs status"),
    (lambda p: p["dates"].append({"what": "prod", "date": "2026-10-21", "kind": "deploy"}), "deploy date needs the evidence"),
    (lambda p: p["dates"].append({"what": "x", "date": "2026-10-21", "kind": "production"}), "needs kind"),
    (lambda p: p["bug"].update(confidence="high") or p["findings"][0].update(how_sure=3), "confidence is high"),
    (lambda p: p["bug"].pop("competing_explanations"), "no competing explanation"),
    (lambda p: p["bug"].pop("decision"), "bug.decision is missing"),
    (lambda p: p["bug"]["decision"].update(next="fix"), "only a high confidence cause goes straight"),
    (lambda p: p["bug"]["decision"].pop("reproduce"), "reproduce.steps"),
    (lambda p: p["bug"]["decision"]["reproduce"].update(expect=""), "reproduce.expect"),
    (lambda p: p["bug"]["decision"].update(next="maybe"), "next must be fix or reproduce"),
    (lambda p: p["bug"].pop("where"), "bug.where"),
    (lambda p: p["bug"]["regression"].pop("previous_behaviour"), "what the code did before"),
    (lambda p: p.pop("failure_modes"), "no failure-mode scan"),
    (lambda p: p["solution"]["options"].pop(), "at least two options"),
    (lambda p: p["solution"]["options"][1].update(first_test=""), "missing 'first_test'"),
    (lambda p: p["solution"].update(recommended="nothing"), "recommended must name"),
    (lambda p: [o.pop("restores_previous", None) for o in p["solution"]["options"]], "restore the previous behaviour"),
    (lambda p: p["open_items"][0].update(tried=[]), "lists nothing that was tried"),
])
def test_each_coverage_rule_fires(tmp_path, mutate, expect):
    p = good(tmp_path)
    mutate(p)
    assert any(expect in x for x in lint(p, tmp_path)), lint(p, tmp_path)


def test_a_regression_may_leave_release_unchecked_only_with_a_reason(tmp_path):
    p = good(tmp_path)
    p["dates"] = [d for d in p["dates"] if d["kind"] != "release"]  # a regression with no release date and the source marked checked
    assert any("release or deploy date" in x for x in lint(p, tmp_path))
    for s in p["evidence_sources"]:
        if s["name"] == "release or deploy":
            s.update(status="not_checked", note="no release record reachable; tried git tags (none contain it)")
    assert lint(p, tmp_path) == []


def test_cli_proposal_check_and_lookup_usage(tmp_path, repo):
    r, bad = repo
    env = dict(os.environ, SHIPWRIGHT_HOME=str(tmp_path / "h"))
    p = good(tmp_path)
    f = tmp_path / "proposal.json"
    f.write_text(json.dumps(p))
    ok = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "proposal", "check", str(f), "--root", "svc=%s" % (tmp_path / "svc")], capture_output=True, text=True, env=env)
    assert ok.returncode == 0 and (tmp_path / "proposal.md").exists(), ok.stderr
    p["solution"]["options"].pop()
    f.write_text(json.dumps(p))
    bad_run = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "proposal", "check", str(f), "--root", "svc=%s" % (tmp_path / "svc")], capture_output=True, text=True, env=env)
    assert bad_run.returncode == 1 and "at least two options" in bad_run.stderr
    rel = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "lookup", "release", bad, "--repo", str(r)], capture_output=True, text=True, env=env)
    assert json.loads(rel.stdout)["first_release_tag"] == "v1.2.33"


def test_the_driver_investigate_prompt_is_read_only_autonomous_and_ends_at_a_proposal(tmp_path, monkeypatch):
    t = drv.investigate_prompt("PD-9")
    assert "PD-9" in t and "shipwright checkout" in t
    assert "read-only" in t and "Do not stop to ask the human anything" in t and "--kind proposal" in t and "Never use a token or login" in t
    assert "proposal" in drv.HEADLESS


def test_a_restore_option_must_name_the_earlier_commit_it_reapplies(tmp_path):
    p = good(tmp_path)
    p["solution"]["options"][0]["restores"] = "brings back the old behaviour"
    p["solution"]["options"][0]["reintroduces"] = "x"
    assert any("names no commit" in x for x in lint(p, tmp_path))
    p["solution"]["options"][0]["restores"] = ""
    assert any("names no commit" in x for x in lint(p, tmp_path))


def test_lookup_commit_lists_the_files_a_revert_would_touch(repo):
    r, bad = repo
    c = inv.commit_files(r, bad)
    assert c["subject"] == "one row at shutdown" and [f["file"] for f in c["files"]] == ["usage.py"] and c["files"][0]["deleted"] == "2"
    with pytest.raises(ValueError):
        inv.commit_files(r, "deadbeef")


def test_checkout_asof_contains_nothing_later_than_the_date(repo, tmp_path):
    r, bad = repo
    c = inv.checkout("svc", base=r.parent, dest_root=tmp_path / "co", asof="2026-09-30")
    d = Path(c["path"])
    assert d.name == "svc@2026-09-30" and "rewound" in c["source"]
    log = subprocess.run(["git", "log", "--all", "--format=%s"], cwd=d, capture_output=True, text=True).stdout.splitlines()
    assert log == ["one row at shutdown", "per turn rows"]  # the later commit does not exist here
    assert not (d / "other.py").exists()
    tags = subprocess.run(["git", "tag"], cwd=d, capture_output=True, text=True).stdout.split()
    assert tags == ["v1.2.33"]  # v1.2.34 is after the date
    with pytest.raises(ValueError):
        inv.checkout("svc", base=r.parent, dest_root=tmp_path / "co2", asof="2020-01-01")
    with pytest.raises(ValueError):
        inv.checkout("svc", base=r.parent, dest_root=tmp_path / "co3", asof="yesterday")
    with pytest.raises(ValueError):
        inv.checkout("nolocal", base=tmp_path / "none", dest_root=tmp_path / "co4", asof="2026-09-30")


def test_the_replay_prompt_pins_the_date():
    t = drv.investigate_prompt("PD-9", "2026-10-01")
    assert "--asof 2026-10-01" in t and "Do not look for a later fix" in t and "--asof" not in drv.investigate_prompt("PD-9")


# ------------------------------------------------------------------ scout and the cost meter
import scout as sc  # noqa: E402


def test_extract_terms_takes_identifiers_headers_paths_and_phrases():
    text = ('The AiUsageMetrics table and rpt_maestro_credit rows; header X-Maestro-Chat-Id is missing; see /api/ask/orchestrator/connect. '
            'The "Credit Detailed" report shows SESSION_DURATION wrong. Maestro Credit Detailed users in the org.')
    terms = sc.extract_terms(text)
    low = [t.lower() for t in terms]
    assert "aiusagemetrics" in low and "rpt_maestro_credit" in low and "x-maestro-chat-id" in low and "/api/ask/orchestrator/connect" in low
    assert "session_duration" in low and "creditdetailed" in low
    assert not any(t in low for t in ("users", "report", "the"))
    assert len(sc.extract_terms("word " * 100 + " ".join("FooBar%dBaz" % i for i in range(60)), limit=10)) == 10


def test_scout_ranks_files_by_rare_terms_and_skips_tests_and_lockfiles(tmp_path):
    r = tmp_path / "svc"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    (r / "usage.py").write_text("def build_usage_payloads():\n    return AiUsageMetrics\n")
    (r / "other.py").write_text("AiUsageMetrics = 1\n")
    (r / "tests").mkdir()
    (r / "tests" / "test_usage.py").write_text("build_usage_payloads AiUsageMetrics\n")
    (r / "package-lock.json").write_text("build_usage_payloads\n")
    git(r, "add", "."); git(r, "commit", "-qm", "init")
    out = sc.scan({"svc": str(r)}, ["build_usage_payloads", "AiUsageMetrics"])
    files = [f for _, f, _ in out["svc"]["files"]]
    assert files[0] == "usage.py" and "tests/test_usage.py" not in files and "package-lock.json" not in files
    text = sc.brief("see build_usage_payloads and AiUsageMetrics", {"svc": str(r)}, with_routes=False)
    assert "`usage.py`" in text and "log: " in text and "Checkouts: svc@" in text and len(text) < 9100


def test_scout_cli_reads_the_ticket_and_the_checkouts(tmp_path):
    home = tmp_path / "h"
    (home / "triage" / "pd-9").mkdir(parents=True)
    (home / "triage" / "pd-9" / "ticket.md").write_text("The build_usage_payloads function is wrong\n")
    d = home / "checkouts" / "svc"
    d.mkdir(parents=True)
    git(d, "init", "-q", "-b", "main")
    (d / "u.py").write_text("def build_usage_payloads(): pass\n")
    git(d, "add", "."); git(d, "commit", "-qm", "x")
    r = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "scout", "PD-9", "--out", str(tmp_path / "scout.md")], capture_output=True, text=True, env=dict(os.environ, SHIPWRIGHT_HOME=str(home)))
    assert r.returncode == 0 and "u.py" in (tmp_path / "scout.md").read_text(), r.stderr
    bad = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "scout", "PD-1"], capture_output=True, text=True, env=dict(os.environ, SHIPWRIGHT_HOME=str(home)))
    assert bad.returncode == 1


def test_cost_report_splits_main_from_subagents_and_flags_waste(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path))
    d = tmp_path / "runs" / "r1"
    d.mkdir(parents=True)
    ev = []
    ev.append({"type": "assistant", "message": {"usage": {"cache_read_input_tokens": 1000, "output_tokens": 10}, "content": [
        {"type": "tool_use", "id": "A1", "name": "Agent", "input": {"subagent_type": "shipwright:rca"}}]}})
    for i in range(130):  # a sub-agent with many turns, reading the same big file twice
        ev.append({"type": "assistant", "parent_tool_use_id": "A1", "message": {"usage": {"cache_read_input_tokens": 50000, "output_tokens": 100}, "content": [
            {"type": "tool_use", "id": "T%d" % i, "name": "Read", "input": {"file_path": "/x/big.py" if i < 2 else "/x/f%d.py" % i}}]}})
        ev.append({"type": "user", "parent_tool_use_id": "A1", "message": {"content": [{"type": "tool_result", "tool_use_id": "T%d" % i, "content": "x" * (20000 if i == 0 else 100)}]}})
    ev.append({"type": "result", "total_cost_usd": 4.0})
    (d / "raw.jsonl").write_text("\n".join(json.dumps(e) for e in ev))
    out = drv.cost_report("r1")
    assert "$4.00 total" in out and "rca" in out and "main chief" in out and "waste signals" in out
    assert "more than 120 turns" in out and "over 15k chars" in out and "more than once" in out
    with pytest.raises(ValueError):
        drv.cost_report("nope")


def test_agents_are_turn_capped_and_the_prompt_can_pick_the_sub_model():
    base = ROOT / "plugins" / "shipwright" / "agents"
    assert not (base / "rca.md").exists() and not (base / "claim-verifier.md").exists()   # the cause analysis and the recheck are skills now
    assert "model: sonnet" in drv.investigate_prompt("PD-9", sub_model="sonnet") and "model: " not in drv.investigate_prompt("PD-9")


# ------------------------------------------------------------------ the repo capability index
import capabilities as cap  # noqa: E402


def make_repo(root, name, agents=(), skills=(), commands=()):
    r = root / name
    for n, d in agents:
        (r / ".claude" / "agents").mkdir(parents=True, exist_ok=True)
        (r / ".claude" / "agents" / (n + ".md")).write_text("---\nname: %s\ndescription: %s\ntools: Read\n---\nbody\n" % (n, d))
    for n, d in skills:
        (r / ".claude" / "skills" / n).mkdir(parents=True, exist_ok=True)
        (r / ".claude" / "skills" / n / "SKILL.md").write_text("---\nname: %s\ndescription: %s\n---\nbody\n" % (n, d))
    for n, d in commands:
        (r / ".claude" / "commands").mkdir(parents=True, exist_ok=True)
        (r / ".claude" / "commands" / (n + ".md")).write_text("---\ndescription: %s\n---\nbody\n" % d)
    return r


def test_frontmatter_handles_inline_quoted_and_folded_descriptions():
    t = '---\nname: a-skill\ndescription: >\n  Use this when a webhook is not delivered,\n  and the signature is invalid.\nmodel: sonnet\n---\nbody'
    fm = cap.parse_frontmatter(t)
    assert fm["name"] == "a-skill" and fm["description"] == "Use this when a webhook is not delivered, and the signature is invalid." and fm["model"] == "sonnet"
    assert cap.parse_frontmatter('---\ndescription: "quoted text"\n---\n')["description"] == "quoted text"
    assert cap.parse_frontmatter("no frontmatter") == {} and cap.parse_frontmatter("---\nname: x\n") == {}


def test_scan_finds_agents_skills_and_commands_and_strips_the_asof_suffix(tmp_path):
    make_repo(tmp_path, "svc@2026-10-01", agents=[("rev", "reviews python code")], skills=[("webhooks-investigate", "diagnose webhook delivery and signature failures")],
              commands=[("ship-it", "ship the thing")])
    caps = cap.scan({"svc@2026-10-01": str(tmp_path / "svc@2026-10-01")})
    assert {(c["repo"], c["kind"], c["name"]) for c in caps} == {("svc", "agent", "rev"), ("svc", "skill", "webhooks-investigate"), ("svc", "command", "ship-it")}
    assert cap.scan({"none": str(tmp_path / "missing")}) == []


def test_match_ranks_by_shared_rare_words_and_needs_two(tmp_path):
    make_repo(tmp_path, "a", skills=[("webhooks-investigate", "Diagnose inbound webhook delivery, signature and HMAC failures"),
                                      ("sql-approval-tests", "Create SQL approval tests for stored procedures"),
                                      ("dg-datadog", "Datadog logs and metrics for deployed environments")])
    caps = cap.scan({"a": str(tmp_path / "a")})
    got = cap.match(caps, "The webhook signature fails validation, HMAC mismatch on inbound delivery", limit=3, min_overlap=2)
    assert got and got[0]["name"] == "webhooks-investigate" and {"webhook", "signature"} <= set(got[0]["matched"]) | {"webhook", "signature"}
    assert all(g["name"] != "sql-approval-tests" for g in got)
    assert cap.match(caps, "totally unrelated words here") == [] and cap.match([], "x") == []


def test_capabilities_cli_and_the_scout_brief_list_matching_repo_skills(tmp_path):
    home = tmp_path / "h"
    co = home / "checkouts"
    co.mkdir(parents=True)
    r = make_repo(co, "svc", skills=[("webhooks-investigate", "Diagnose inbound webhook delivery signature failures")])
    git(r, "init", "-q", "-b", "main"); (r / "a.py").write_text("def handle_webhook_signature(): pass\n"); git(r, "add", "."); git(r, "commit", "-qm", "x")
    ticket = tmp_path / "t.md"
    ticket.write_text("Inbound webhook signature validation fails (handle_webhook_signature)")
    env = dict(os.environ, SHIPWRIGHT_HOME=str(home))
    out = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "capabilities", "--match", str(ticket)], capture_output=True, text=True, env=env)
    assert out.returncode == 0 and "webhooks-investigate" in out.stdout
    brief = sc.brief(ticket.read_text(), {"svc": str(r)}, with_routes=False)
    assert "Repo skills and agents" in brief and "webhooks-investigate" in brief
    empty = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "capabilities"], capture_output=True, text=True, env=dict(os.environ, SHIPWRIGHT_HOME=str(tmp_path / "none")))
    assert empty.returncode == 1


def test_observability_is_off_by_default_and_explicit_when_granted():
    off = drv.investigate_prompt("PD-9")
    assert "observability: none." in off and "Datadog tool already in this session" not in off
    st = drv.investigate_prompt("PD-9", observability="staging")
    assert "staging only" in st and "read-only" in st and "production" not in st.split("observability: staging.")[1].replace("no writes", "")
    assert "staging, release and production" in drv.investigate_prompt("PD-9", observability="production")
    with pytest.raises(ValueError):
        drv.investigate_prompt("PD-9", observability="everything")


def test_generic_ticket_words_do_not_match_and_aids_list_investigation_skills_of_repos_in_play(tmp_path):
    make_repo(tmp_path, "a", skills=[("dg-jira-search", "Searches Jira tickets for the user description steps"), ("de-dbt-explain-model", "Explain what a dbt model does: its grain and lineage"),
                                      ("de-gh-pr-ship", "Ship the branch as a pull request"), ("de-dbt-new-model", "Scaffold a new dbt model"),
                                      ("webhooks-investigate", "Diagnose inbound webhook delivery signature failures"), ("dg-datadog", "Datadog logs and metrics")])
    caps = cap.scan({"a": str(tmp_path / "a")})
    assert cap.match(caps, "ticket jira user description expected actual behaviour steps to reproduce environment severity") == []
    names = [c["name"] for c in cap.aids(caps, {"a"}, "inbound webhook signature")]
    assert names[0] == "webhooks-investigate"  # ordered by how likely it fits the ticket
    assert "de-dbt-explain-model" in names and "webhooks-investigate" in names and "dg-datadog" in names and "de-gh-pr-ship" not in names and "de-dbt-new-model" not in names
    assert cap.aids(caps, {"other"}) == []


def test_recommending_against_a_restore_needs_a_cited_reason(tmp_path):
    p = good(tmp_path)
    p["solution"]["recommended"] = "start anchor row"           # not the restoring option
    p["solution"]["options"][0]["why_not"] = "it undoes deliberate changes and risks double billing"
    p["solution"]["options"][1].pop("why_not")
    assert any("specific citation" in x for x in lint(p, tmp_path))
    p["solution"]["options"][0]["why_not"] = "realtime.py:1331 still posts the summed row, so restoring would bill twice"
    assert lint(p, tmp_path) == []
    q = good(tmp_path)                                           # recommending the restore needs no such citation
    assert lint(q, tmp_path) == []


def test_the_origin_is_named_and_fixes_belong_at_it(tmp_path):
    p = good(tmp_path)
    p["bug"].pop("origin")
    assert any("bug.origin must name" in x for x in lint(p, tmp_path))
    p = good(tmp_path)
    p["bug"]["origin"]["path"] = "ghost.py"
    assert any("does not exist" in x for x in lint(p, tmp_path))
    p = good(tmp_path)
    p["solution"]["options"][1].pop("layer")
    assert any("needs layer" in x for x in lint(p, tmp_path))
    # recommending a downstream compensation needs a cited reason
    p = good(tmp_path)
    p["solution"]["options"][1]["layer"] = "downstream"
    p["solution"]["recommended"] = "start anchor row"
    p["solution"]["options"][0]["why_not"] = "usage.py:2 still posts the summed row, so restoring would bill twice"
    p["solution"]["options"][1].pop("why_not")
    assert any("not the origin" in x for x in lint(p, tmp_path))
    p["solution"]["why"] = "the origin cannot change: usage.py:3 is generated code"
    assert lint(p, tmp_path) == []


def test_every_bug_states_whether_a_recent_change_caused_it(tmp_path):
    p = good(tmp_path)
    p["bug"].pop("regression")
    assert any("must be true or false" in x for x in lint(p, tmp_path))
    p = good(tmp_path)
    p["bug"]["regression"] = {"is_regression": False}
    assert any("what recent history you examined" in x for x in lint(p, tmp_path)) or any("regression.checked" in x for x in lint(p, tmp_path))
    p["bug"]["regression"]["checked"] = "last 60 days of usage.py: 3 commits, none touch the write path"
    assert lint(p, tmp_path) == []
    p = good(tmp_path)
    p["bug"]["regression"].pop("intent")
    assert any("what that commit was meant to fix" in x for x in lint(p, tmp_path))
    p = good(tmp_path)
    p["solution"]["options"][0].pop("reintroduces")
    assert any("reintroduces" in x for x in lint(p, tmp_path))


def test_suspects_rank_recent_commits_that_touch_the_files_and_the_terms(repo):
    r, bad = repo
    s = inv.suspects(r, ["usage.py"], days=900)
    assert [c["subject"] for c in s][0] == "one row at shutdown" and all("usage.py" in c["files"] for c in s)
    t = inv.suspects(r, ["usage.py"], days=900, terms=["post(sum"])
    assert t[0]["terms"] == ["post(sum"] and t[0]["subject"] == "one row at shutdown"
    assert inv.suspects(r, ["nothing.py"], days=900) == []
    assert inv.commit_files(r, bad)["author"] == "t"


def test_scout_lists_recent_changes_to_the_top_files(repo, tmp_path):
    r, bad = repo
    text = sc.brief("the build_usage_payloads flush is wrong", {"svc": str(r)}, with_routes=False)
    assert "Recent changes to the top files" in text


# ------------------------------------------------------------------ change proposals (feature, task, check what is available)
def change(tmp_path, **kw):
    (tmp_path / "svc" / "app").mkdir(parents=True, exist_ok=True)
    (tmp_path / "svc" / "app" / "ctx.py").write_text("a\nb\nc\nd\n")
    (tmp_path / "svc" / "app" / "api.py").write_text("x\ny\nz\n")
    ref = {"repo": "svc", "path": "app/ctx.py", "line": 2}
    r = {"kind": "change", "ticket": "FEAT-1", "summary": "team context for Maestro", "request_kind": "feature", "verdict": "partial",
         "repos_considered": [{"name": n, "status": "read" if n == "svc" else "not_read", "note": "on the path" if n == "svc" else "no call crosses to it"} for n in inv.CODE_REPOS],
         "evidence_sources": [{"name": n, "status": "checked", "note": "read it"} for n in inv.CHANGE_SOURCES],
         "available": [dict(ref, what="the team context hydrator", status="delivered")], "gaps": ["direct reports are not included"],
         "dependencies": [dict(ref, relation="called_by", why="the prompt builder reads it")],
         "surfaces": [{"layer": "api", "repo": "svc", "path": "app/ctx.py", "change": "modify", "why": "add direct reports", "cite": {"path": "app/ctx.py", "line": 2}},
                      {"layer": "test", "repo": "svc", "path": "app/test_new.py", "change": "create", "why": "cover it"}],
         "work_items": [{"id": "W1", "title": "add direct reports", "surfaces": [0, 1], "depends_on": []}],
         "verify_areas": [{"area": "existing team context output", "how": "run the prompt builder tests"}]}
    r.update(kw)
    return r


def lint_c(p, tmp_path):
    return inv.lint_change(p, {"svc": str(tmp_path / "svc")}, sw._check_ref, sw.lint_surfaces)


def test_a_complete_change_proposal_is_accepted_and_renders(tmp_path):
    p = change(tmp_path)
    assert lint_c(p, tmp_path) == []
    md = inv.render_change(p)
    assert "What is already there" in md and "Proposed changes" in md and "What to verify" in md and "direct reports" in md


@pytest.mark.parametrize("mutate,expect", [
    (lambda p: p.pop("verdict"), "verdict must be"),
    (lambda p: p.update(request_kind="epic"), "request_kind"),
    (lambda p: p["repos_considered"].pop(), "repos_considered must say"),
    (lambda p: p["evidence_sources"].pop(), "evidence_sources must say"),
    (lambda p: p["available"][0].update(path="ghost.py"), "does not exist"),
    (lambda p: p.update(gaps=[]), "needs gaps"),
    (lambda p: p.update(surfaces=[], work_items=[]), "needs the list of changes"),
    (lambda p: p.update(dependencies=[]), "dependencies: list what this depends on"),
    (lambda p: p["dependencies"][0].pop("why"), "needs relation and why"),
    (lambda p: p.update(verify_areas=[]), "verify_areas"),
    (lambda p: p["surfaces"][0].update(path="app/nope.py"), "does not exist"),
    (lambda p: p["surfaces"][1].update(path="app/api.py"), "already exists"),
    (lambda p: p["work_items"][0].update(depends_on=["W9"]), "depends on W9"),
    (lambda p: p.update(open_items=[{"question": "q", "needs": "someone", "tried": []}]), "lists nothing that was tried"),
])
def test_each_change_proposal_rule_fires(tmp_path, mutate, expect):
    p = change(tmp_path)
    mutate(p)
    assert any(expect in x for x in lint_c(p, tmp_path)), lint_c(p, tmp_path)


def test_already_delivered_needs_cited_evidence_and_no_gaps_and_no_changes_are_required(tmp_path):
    p = change(tmp_path, verdict="already_delivered", gaps=[], surfaces=[], work_items=[], verify_areas=[])
    assert lint_c(p, tmp_path) == []
    p["available"] = []
    assert any("already_delivered needs at least one cited" in x for x in lint_c(p, tmp_path))
    p = change(tmp_path, verdict="already_delivered", surfaces=[], work_items=[], verify_areas=[])           # gaps left in
    assert any("that is partial" in x for x in lint_c(p, tmp_path))


def test_inventory_only_and_new_have_their_own_rules(tmp_path):
    inv_ok = change(tmp_path, verdict="inventory_only", request_kind="analysis", gaps=[], surfaces=[], work_items=[], verify_areas=[])
    assert lint_c(inv_ok, tmp_path) == []
    inv_bad = change(tmp_path, verdict="inventory_only", request_kind="analysis", gaps=[], verify_areas=[])  # still lists changes
    assert any("lists changes" in x for x in lint_c(inv_bad, tmp_path))
    new = change(tmp_path, verdict="new", available=[])
    assert any("needs `searched`" in x for x in lint_c(new, tmp_path))
    new["searched"] = ["team context", "teamcontext"]
    assert lint_c(new, tmp_path) == []


def test_cli_checks_a_change_proposal_and_writes_markdown(tmp_path):
    p = change(tmp_path)
    f = tmp_path / "change.json"
    f.write_text(json.dumps(p))
    env = dict(os.environ, SHIPWRIGHT_HOME=str(tmp_path / "h"))
    ok = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "proposal", "check", str(f), "--root", "svc=%s" % (tmp_path / "svc")], capture_output=True, text=True, env=env)
    assert ok.returncode == 0 and "Proposed changes" in (tmp_path / "change.md").read_text(), ok.stderr
    p["verdict"] = "nonsense"
    f.write_text(json.dumps(p))
    bad = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), "proposal", "check", str(f), "--root", "svc=%s" % (tmp_path / "svc")], capture_output=True, text=True, env=env)
    assert bad.returncode == 1 and "verdict must be" in bad.stderr


def test_plain_language_requests_are_searched_with_name_variants(tmp_path):
    text = "# FEAT-1: Maestro needs access to team context\n\nAs a learner I want Maestro to know about my team so it can answer questions about my team."
    terms = sc.extract_terms(text)
    tc = [t for t in terms if t.startswith("team context")]
    assert tc and set(tc[0].split("|")) == {"team context", "teamcontext", "team_context", "team-context"}
    r = tmp_path / "svc"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    (r / "TeamContext.cs").write_text("class TeamContext {}\n")
    (r / "unrelated.py").write_text("x = 1\n")
    git(r, "add", "."); git(r, "commit", "-qm", "x")
    brief = sc.brief(text, {"svc": str(r)}, with_routes=False)
    assert "`TeamContext.cs`" in brief and "unrelated.py" not in brief            # found by a request written in plain words
    assert "team context" in brief.split("Terms searched:")[1].split("\n")[0]


# ------------------------------------------------------------------ the chief relays between UI and backend
def cross_change(tmp_path, **kw):
    p = change(tmp_path)
    for c in p["repos_considered"]:
        if c["name"] in ("svc", "fe-workspace"):
            c.update(status="read", note="on the path")
    p["repos_considered"] = [c if c["name"] != "Degreed" else dict(c, name="Degreed", status="read", note="the backend that offers it") for c in p["repos_considered"]]
    ref = {"repo": "svc", "path": "app/ctx.py", "line": 2}
    p["contract"] = [{"need": "GET team context returns direct reports", "needed_by": ref, "offered_by": ref, "verdict": "mismatch", "resolution": "surface 0"}]
    p["dialogue"] = [{"round": 1, "from": "chief", "to": "backend", "kind": "ask", "text": "what exists for team context?"},
                     {"round": 1, "from": "backend", "to": "chief", "kind": "answer", "text": "the hydrator returns manager and peers", "cites": [ref]},
                     {"round": 1, "from": "chief", "to": "frontend", "kind": "ask", "text": "the backend offers manager and peers; what does the UI need?"},
                     {"round": 1, "from": "frontend", "to": "chief", "kind": "answer", "text": "the tab reads the setting only", "cites": [ref]}]
    p.update(kw)
    return p


def lint_x(p, tmp_path):
    return inv.lint_change(p, {"svc": str(tmp_path / "svc")}, sw._check_ref, sw.lint_surfaces)


def test_a_cross_layer_proposal_with_a_relayed_exchange_is_accepted_and_renders(tmp_path):
    p = cross_change(tmp_path)
    assert lint_x(p, tmp_path) == []
    md = inv.render_change(p)
    assert "Cross-layer contract" in md and "relayed by the chief" in md and "round 1, chief to backend (ask)" in md


@pytest.mark.parametrize("mutate,expect", [
    (lambda p: p.pop("contract"), "list each thing the UI needs"),
    (lambda p: p.pop("dialogue"), "the chief must relay between the layers"),
    (lambda p: p["dialogue"].__setitem__(1, dict(p["dialogue"][1], cites=[])), "answer with no citation"),
    (lambda p: p["dialogue"].append({"round": 2, "from": "backend", "to": "frontend", "kind": "ask", "text": "do you need F?"}), "goes straight between the layers"),
    (lambda p: p["dialogue"].append({"round": 3, "from": "chief", "to": "backend", "kind": "ask", "text": "again"}), "round must be 1 or 2"),
    (lambda p: p["dialogue"][0].update(kind="chat"), "kind ask|answer"),
    (lambda p: p["contract"][0].update(verdict="maybe"), "verdict must be exists | missing | mismatch"),
    (lambda p: p["contract"][0].pop("offered_by"), "cite where the producing side offers it"),
    (lambda p: p["contract"][0].pop("resolution"), "say how it is resolved"),
    (lambda p: p["contract"][0].update(offered_by={"repo": "svc", "path": "app/ghost.py", "line": 1}), "does not exist"),
])
def test_each_cross_layer_rule_fires(tmp_path, mutate, expect):
    p = cross_change(tmp_path)
    mutate(p)
    assert any(expect in x for x in lint_x(p, tmp_path)), lint_x(p, tmp_path)


def test_single_layer_requests_do_not_need_an_exchange_and_missing_needs_no_offer(tmp_path):
    assert lint_c(change(tmp_path), tmp_path) == []                         # only one repo read: no relay required
    p = cross_change(tmp_path)
    p["contract"] = [{"need": "a new endpoint for direct reports", "verdict": "missing", "resolution": "surface 0"}]
    assert lint_x(p, tmp_path) == []


def test_the_layer_investigator_is_capped_and_the_skill_describes_the_relay():
    base = ROOT / "plugins" / "shipwright"
    assert "maxTurns: 40" in (base / "agents" / "repo-mapper.md").read_text() and "Layer ask mode" in (base / "agents" / "repo-mapper.md").read_text()
    sk = (base / "skills" / "investigate" / "SKILL.md").read_text()
    ref = (base / "skills" / "investigate" / "change-proposal.md").read_text()            # the relay protocol lives in the change-proposal reference
    assert "the chief relays between them" in sk and "never talk directly" in sk and "change-proposal.md" in sk
    assert "the chief relays between the layers" in ref and "never talk directly" in ref and "`dialogue`" in ref and "`contract`" in ref


def test_a_ticket_file_stands_in_for_jira(tmp_path, monkeypatch):
    monkeypatch.setenv("SHIPWRIGHT_HOME", str(tmp_path / "h"))
    t = drv.investigate_prompt("FEAT-1", ticket_path="/x/ticket.md")
    assert "already saved at /x/ticket.md" in t and "do not run shipwright triage start" in t and "already saved" not in drv.investigate_prompt("FEAT-1")


def test_a_bug_proposal_must_say_the_code_is_really_in_use(tmp_path):
    p = good(tmp_path)
    roots = {"svc": str(tmp_path / "svc")}
    ck = lambda: inv.lint_proposal(p, roots, sw._check_ref)   # noqa: E731
    assert not any("liveness" in x for x in ck())
    del p["bug"]["liveness"]
    assert any("bug.liveness is missing" in x for x in ck())
    p["bug"]["liveness"] = [{"path": "other.py", "status": "alive", "static": "x", "runtime": "y"}]
    assert any("no entry for usage.py" in x for x in ck())                                           # the origin must be covered
    p["bug"]["liveness"] = [{"path": "usage.py", "status": "maybe", "static": "", "runtime": " "}]
    msgs = " ".join(ck())
    assert "status must be alive|legacy|unreachable|unknown" in msgs and "in static" in msgs and "in runtime" in msgs
    p["bug"]["liveness"] = [{"path": "usage.py", "status": "legacy", "static": "the old page redirects away", "runtime": "python-requests only, no browser, none in production"}]
    assert any("needs a note on why the bug or the fix still matters" in x for x in ck())
    p["bug"]["liveness"][0]["note"] = "an API client still calls it"
    assert not any("liveness" in x for x in ck())
