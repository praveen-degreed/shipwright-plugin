"""Repo capability index: the agents, skills and commands each repo carries in its own `.claude` folder, discovered at run time from the
clones read at origin/main (never from a hand-written list, so it cannot go stale), plus a deterministic match against a ticket. No model calls. Stdlib only.

    shipwright capabilities [--repos NAME,...] [--local] [--user] [--reviews] [--match TICKET.md|KEY] [--limit N] [--json]
        --user adds the person's own skills and agents (~/.claude); --reviews keeps only those that review code

It reads each of your clones at the fetched origin/main through git (no checkout folder); `--local` scans the clones in ~/Degreed instead (their
working branch, which may differ). The text of a skill is instructions: read it before following it, and what it may do is bounded by the tools the run allows."""

from __future__ import annotations

import json
import math
import os
import re
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gitref  # noqa: E402

KINDS = (("agents", "agent", "*.md"), ("commands", "command", "*.md"), ("skills", "skill", "*/SKILL.md"))
STOP = set("""the and for with that this from have has not are was were but all any can will use used using when where which while what how also only more most some such very your you
their there them they than then into onto over under about after before above below between because during further here these those through until once each other""".split())


def parse_frontmatter(text: str) -> dict:
    """name, description and a few simple fields from a `---` block. Handles quoted values and folded/literal blocks (`>`, `|`); no YAML library."""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    out, key, buf, mode = {}, None, [], None
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if m and not line.startswith((" ", "\t")):
            if key:
                out[key] = (" ".join(buf)).strip()
            key, val = m.group(1), m.group(2).strip()
            if val in (">", "|", ">-", "|-", ">+", "|+"):
                buf, mode = [], "block"
            else:
                buf, mode = [val.strip("\"'")], "inline"
        elif key and line.strip():
            buf.append(line.strip().strip("\"'"))
    if key:
        out[key] = (" ".join(buf)).strip()
    return out


def scan(repos: dict) -> list:
    """repos: name -> a gitref.Tree (read at origin/main through git) or a path (a plain folder). Every agent, skill and command under <repo>/.claude."""
    found = []
    for name, p in repos.items():
        tree = gitref.as_tree(p)
        for sub, kind, pat in KINDS:
            base = ".claude/%s/" % sub
            depth = pat.count("/") + 1
            files = [f for f in tree.paths() if f.startswith(base) and f.count("/") == base.count("/") + depth - 1
                     and (f.endswith("/SKILL.md") if pat.endswith("SKILL.md") else f.endswith(".md"))]
            texts = tree.read_all(files)
            for f in files:
                fm = parse_frontmatter(texts.get(f, ""))
                fp = PurePosixPath(f)
                nm = fm.get("name") or (fp.parent.name if fp.name == "SKILL.md" else fp.stem)
                found.append({"repo": name.split("@")[0], "kind": kind, "name": nm, "description": (fm.get("description") or "")[:220],
                              "path": f, "checkout": tree.root, "ref": tree.ref or ""})
    return found


def scan_user(base: Path = None) -> list:
    """The person's own skills and agents (`~/.claude/skills`, `~/.claude/agents`): not part of any repo, so no checkout holds them."""
    root = base or Path.home() / ".claude"
    found = []
    for sub, kind, pat in (("agents", "agent", "*.md"), ("skills", "skill", "*/SKILL.md")):
        d = root / sub
        if not d.is_dir():
            continue
        for f in sorted(d.glob(pat)):
            try:
                fm = parse_frontmatter(f.read_text(errors="replace"))
            except OSError:
                continue
            nm = fm.get("name") or (f.parent.name if f.name == "SKILL.md" else f.stem)
            found.append({"repo": "(your own)", "kind": kind, "name": nm, "description": (fm.get("description") or "")[:220], "path": str(f), "checkout": str(root)})
    return found


BEFORE_PR = re.compile(r"wip[-_ ]?review|self[-_ ]?review|local[-_ ]?review|branch[-_ ]?review|fe[-_]review|maestro[-_]review|review[-_ ]?(wip|local|diff)", re.I)
BEFORE_PR_TEXT = re.compile(r"before (opening|you open|raising|a) (a )?pr|branch delta|local diff|uncommitted|your changes", re.I)
AFTER_PR = re.compile(r"pr[-_ ]?review|review[-_ ]?prs?\b|by (pr )?number|github pr", re.I)


def review_kind(c: dict) -> str:
    """'before_pr' for a skill that reviews a branch or local diff, 'after_pr' for one that needs a pull request, '' for anything else. Decided from its name and description."""
    text = c["name"] + " " + c["description"]
    if re.match(r"(install|setup|set-up|configure)", c["name"], re.I):          # an installer of a review skill is not a review
        return ""
    if not (REVIEW_WORDS.search(c["name"]) or REVIEW_WORDS.search(c["description"][:120])):
        return ""
    if BEFORE_PR.search(c["name"]) or (BEFORE_PR_TEXT.search(c["description"]) and not AFTER_PR.search(c["name"])):
        return "before_pr"
    return "after_pr" if AFTER_PR.search(text) else ""


REVIEW_WORDS = re.compile(r"review|findings", re.I)


def reviews(caps: list) -> list:
    """Capabilities whose name or description says they review code, from the repos and from the person's own skills."""
    return [c for c in caps if REVIEW_WORDS.search(c["name"]) or REVIEW_WORDS.search(c["description"][:120])]


# words that appear in nearly every ticket and every skill description: they say nothing about which skill fits
GENERIC = set("""ticket tickets jira issue issues user users description expected actual behavior behaviour steps reproduce environment severity priority attachments links root cause
problem report reports specific always level changes rather everything read text runs back fresh agent question image high page degreed maestro check checks create creates generate
generates review reviews fix fixes bug bugs work works working based both either need needs needed make makes making should would could does done following include includes including
case cases example examples something someone anyone whether given gives take takes takes show shows shown shows list lists find finds finding step steps untrusted came everything below""".split())
AID_NAME = re.compile(r"investigat|triage|explain|lineage|debug|rca|datadog|db-query|knowledge|backend|impact|diagnos", re.I)
NOT_AID = re.compile(r"cypress|speckit|nuget|format|deployment|postman|sprint|new-|scaffold|pr-ship|pr-watch|close-ticket|stale|start-db|add-env|fix-vuln|bug-raise|test-plan", re.I)


def _tokens(s: str) -> set:
    return {w for w in re.findall(r"[a-z][a-z0-9]{3,}", s.lower()) if w not in STOP and w not in GENERIC}


def aids(caps: list, repos_in_play: set, ticket_text: str = "", per_repo: int = 10) -> list:
    """Investigation and explanation capabilities of the repos being read, whether or not a ticket word hits them, the likelier ones first.
    Matching words to short descriptions is weak, so this is a catalog for the investigator to choose from, not a verdict."""
    pool = [c for c in caps if c["repo"] in repos_in_play and c["kind"] != "command" and AID_NAME.search(c["name"]) and not NOT_AID.search(c["name"])]
    tt = _tokens(ticket_text)
    out, count = [], {}
    for c in sorted(pool, key=lambda c: (-len(tt & _tokens(c["name"].replace("-", " ") + " " + c["description"])), c["repo"], c["name"])):
        if count.get(c["repo"], 0) < per_repo:
            count[c["repo"]] = count.get(c["repo"], 0) + 1
            out.append(c)
    return out


def match(caps: list, ticket_text: str, limit: int = 6, min_overlap: int = 3) -> list:
    """Capabilities whose name or description share rare words with the ticket. Rarity (across all capabilities) weighs each shared word."""
    if not caps:
        return []
    docs = [_tokens(c["name"].replace("-", " ") + " " + c["description"]) for c in caps]
    df = {}
    for d in docs:
        for t in d:
            df[t] = df.get(t, 0) + 1
    n = len(caps)
    tt = _tokens(ticket_text)
    rare = max(3, int(0.08 * n))
    ranked = []
    for c, d in zip(caps, docs):
        name_t = _tokens(c["name"].replace("-", " "))
        common = {t for t in tt & d if df[t] <= rare}            # only words that few capabilities share
        if len(common) < min_overlap and not (common & name_t and len(tt & d) >= min_overlap):
            continue
        score = sum(math.log((1 + n) / (1 + df[t])) * (2.0 if t in name_t else 1.0) for t in common)
        ranked.append((score, c, sorted(common, key=lambda t: df[t])[:5]))
    ranked.sort(key=lambda x: -x[0])
    return [dict(c, score=round(s, 2), matched=m) for s, c, m in ranked[:limit]]


def _home() -> Path:
    import os
    return Path(os.environ.get("SHIPWRIGHT_HOME") or Path.home() / ".shipwright")


def _review_cfg_file() -> Path:
    return _home() / "review-skills.json"


def review_skills_config() -> dict:
    try:
        return json.loads(_review_cfg_file().read_text())
    except (OSError, ValueError):
        return {}


def review_skills_set(repo: str, before_pr: list, after_pr: list, by: str) -> dict:
    """Which review skills a person says apply to a repo. They may live in the repo, or be the person's own (~/.claude/skills): only they know. Recorded with who and when."""
    if not by.strip() or not re.fullmatch(r"[A-Za-z0-9._-]+", repo):
        raise ValueError("review-skills set REPO --before-pr A,B --after-pr C --by NAME (the person choosing; REPO is a repo name)")
    cfg = review_skills_config()
    cfg.setdefault("repos", {})[repo] = {"before_pr": before_pr, "after_pr": after_pr, "set_by": by, "at": int(__import__("time").time())}
    _review_cfg_file().parent.mkdir(parents=True, exist_ok=True)
    _review_cfg_file().write_text(json.dumps(cfg, indent=2))
    return cfg["repos"][repo]


def repo_review_skills(pb: dict, root=None) -> list:
    """The repo's own skills for reviewing a branch before a PR: those its playbook names and those found in the repo's own `.claude` now (a self-review of the branch
    delta, a local diff review, a surface-specific review), plus any the person added with `review-skills set`. A PR-number review runs after the PR and is not listed.
    Nothing found means the plugin's own reviewers (independent-reviewer, interrogator) are the review; that is the fallback, not a gap."""
    if root:     # what the repo's own code carries now, found at the time of use: a skill that is not in this worktree (not committed, or removed) is not required
        found = [c["name"] for c in scan({pb.get("repo", "repo"): str(root)}) if review_kind(c) == "before_pr"]
    else:        # no worktree to look in: the playbook's own list is the best guess
        found = [e["name"] for e in pb.get("experts", []) if isinstance(e, dict) and re.search(r"wip-review|fe-review|maestro-review", e.get("name", ""))]
    chosen = (review_skills_config().get("repos") or {}).get(pb.get("repo", ""), {}).get("before_pr", [])      # the person's own choice, including skills outside the repo
    return found + [x for x in chosen if x not in found]



def repo_pr_review_skills(pb: dict, root) -> list:
    """The repo's own skills that review a pull request by number (`dg-pr-review`): not required before the PR, but a person or the pr-review skill may run one
    on the branch's diff in print-only mode, and `task review --repo-review NAME` records it."""
    return [c["name"] for c in scan({pb.get("repo", "repo"): str(root)}) if review_kind(c) == "after_pr"] if root else []


def main(a: list, home: Path, find_repos) -> int:
    def arg(flag, default=None):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default

    only_user = "--user" in a and "--local" not in a
    if "--local" in a:
        repos = find_repos()                                                       # the clones' own working files, whatever branch is out
    else:
        repos = {n: gitref.Tree(p) for n, p in find_repos().items()}              # each clone read at the fetched origin/main through git
    if arg("--repos"):
        want = set(arg("--repos").split(","))
        repos = {n: p for n, p in repos.items() if n.split("@")[0] in want}
    if not repos and not only_user:
        print("no clones of the known repos under %s (set SHIPWRIGHT_REPOS_ROOT)" % os.environ.get("SHIPWRIGHT_REPOS_ROOT", "~/Degreed"), file=sys.stderr)
        return 1
    caps = scan(repos) if repos else []
    if "--user" in a:
        caps += scan_user()
    if "--reviews" in a:
        caps = reviews(caps)
    m = arg("--match")
    if m:
        f = Path(m)
        if not f.is_file():
            f = home / "triage" / m.lower() / "ticket.md"
        if not f.is_file():
            print("--match needs a ticket file or a KEY already read with shipwright triage start", file=sys.stderr)
            return 1
        caps = match(caps, f.read_text(), int(arg("--limit", "6")))
    if "--json" in a:
        print(json.dumps(caps, indent=1))
        return 0
    if not caps:
        print("no matching agents or skills")
        return 0
    for c in caps:
        extra = "  [matched: %s]" % ", ".join(c["matched"]) if c.get("matched") else ""
        print("%-22s %-7s %-34s %s%s" % (c["repo"], c["kind"], c["name"], c["description"][:90], extra))
    print("\n%d capabilities from %d repo(s); read a SKILL.md/agent file before following it: git -C CLONE show origin/main:PATH" % (len(caps), len({c["repo"] for c in caps})))
    return 0
