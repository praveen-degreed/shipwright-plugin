#!/usr/bin/env python3
"""PreToolUse guard. Claude Code passes the tool call as JSON on stdin; this answers with a permission decision.

Silent when the call is fine. Blocks, with a reason the model sees, calls that must never run unattended:
secret files, `.git` internals, the task's own state file, force pushes, pushes to protected branches, merging PRs,
publishing packages, destructive deletes, SQL drops and infrastructure changes. Pure stdlib so it runs anywhere the plugin is installed.

How it reads a shell command: it splits the command into segments outside quotes, unwraps `env`, `sudo`, `caffeinate`, `timeout` and the like,
reads `bash -c` and `eval` strings and `$( )` substitutions recursively, and decides on the words of the command, not on the raw text, so a
commit message that mentions `git push --force` is fine. Inline code for python, node, perl or ruby is scanned for the same things.

What it is NOT: a security boundary. It is a convenience that stops honest mistakes and the common bypass shapes. A script file it cannot
read, a command built from a variable, or code that assembles a command string at run time get past it. The enforcement belongs outside the
model: the Claude Code sandbox and managed settings (`managed-settings/README.md`) and GitHub branch rules and token scopes."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from urllib.parse import urlparse

SECRET_PATH = re.compile(
    r"(^|/)(\.env(?!\.(?:example|sample|template|dist)$)(\.[\w.-]+)?|\.npmrc|\.pypirc|\.netrc|\.git-credentials|id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|credentials(\.json)?|secrets\.json|local\.settings\.json|"
    r"[\w.-]+\.(pem|key|pfx|p12|keystore)|\.config/gh/hosts\.yml|\.docker/config\.json|\.kube/config|\.azure/(accessTokens|msal_token_cache)[\w.]*|proc/(self|\d+)/environ)$",
    re.IGNORECASE,
)
GIT_INTERNALS = re.compile(r"(^|/)\.git(/|$)")
# Shipwright's own records: the evidence a step closed on. Only the CLI writes them (audit 2026-11-18, defect 2: the guard covered task.json alone,
# so the checklist that holds the evidence could be edited by hand). The scratchpad and handoff stay writable: the agent adds what the CLI cannot know.
def state_file() -> re.Pattern:
    """The records pattern, read at call time: SHIPWRIGHT_HOME may be set for this run."""
    homes = "|".join(re.escape(h.rstrip("/")) for h in {os.path.expanduser("~/.shipwright"), os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright")})
    return re.compile(r"(^|/)\.shipwright/(task|base|stack)\.json$|(?:(^|/)\.shipwright|^(?:%s))/(tasks/[^/\s]+/(checklist[^/\s]*|state)\.json|batches/[^/\s]+\.json|telemetry/[^/\s]+\.jsonl)$" % homes)
STATE_WORDS = re.compile(r"\b(task|checklist[\w.-]*|state)\.json|events-[\w-]+\.jsonl")
CODE_WRITES = re.compile(r"write_text|\.write\(|json\.dump\b|writeFileSync|writeFile\b|open\s+\S+\s+(w|a|r\+|wb|ab)\b|os\.replace|shutil\.(copy|move)|unlink|os\.remove")
PROTECTED = re.compile(r"^(main|master|develop|release/.+)$")
SECRETISH_VAR = re.compile(r"(TOKEN|SECRET|PASSW(OR)?D|API_?KEY|CREDENTIAL|PRIVATE_?KEY|ACCESS_?KEY)", re.IGNORECASE)
SECRET_VAR_USE = re.compile(r"\$\{?\w*(TOKEN|SECRET|PASSW(OR)?D|API_?KEY|CREDENTIAL)\w*\}?", re.IGNORECASE)

# Used only when a segment cannot be parsed (an unbalanced quote): the blunt rules over the raw text, better than letting it through.
PROTECTED_RAW = r"(main|master|develop|release/[\w./-]+)"
RAW_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bgit\s+push\b[^;&|]*(\s--force\b|\s-f\b|\s--force-with-lease\b|\s\+\w)"), "force pushes are not allowed"),
    (re.compile(rf"\bgit\s+push\b[^;&|]*\s(origin\s+)?(HEAD:)?(refs/heads/)?{PROTECTED_RAW}(\s|$)"), "pushing to a protected branch is not allowed; push a new branch and open a draft PR"),
    (re.compile(r"\bgh\s+pr\s+(merge|ready|close)\b"), "merging, closing or marking a PR ready is a human decision"),
    (re.compile(r"markPullRequestReadyForReview|enablePullRequestAutoMerge|mergePullRequest|closePullRequest"), "merging, closing, auto-merging or marking ready through the API is a human decision"),
    (re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*\s+(/|~|\$HOME|\.\.?)(\s|$|/\s)"), "recursive delete of a root, home or parent directory"),
    (re.compile(r"\bdrop\s+(database|table|schema)\b", re.IGNORECASE), "dropping database objects is not allowed"),
]

READERS = {"cat", "less", "more", "head", "tail", "cp", "mv", "scp", "rsync", "base64", "xxd", "strings", "grep", "rg", "curl", "wget", "sed", "awk",
           "jq", "yq", "tac", "nl", "od", "hexdump", "bat", "diff", "cmp", "sort", "uniq", "cut", "tee"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
INLINE_FLAGS = {"python": {"-c"}, "python3": {"-c"}, "node": {"-e", "--eval", "-p", "--print"}, "perl": {"-e", "-E"}, "ruby": {"-e"}, "php": {"-r"}, "deno": {"eval"}, "bun": {"-e", "--eval"}}
SQL_CLIENTS = {"sqlcmd", "psql", "mysql", "mariadb", "sqlite3", "mongosh"}
# wrapper -> options that take a value; "timeout" also takes a duration as its first positional
WRAPPER_OPTS = {
    "env": {"-u", "-C", "-S", "--unset", "--chdir"}, "sudo": {"-u", "-g", "-C", "-h", "-p", "-U", "-r", "-t"}, "nice": {"-n"}, "caffeinate": {"-t", "-w"},
    "timeout": {"-k", "-s", "--signal", "--kill-after"}, "stdbuf": {"-i", "-o", "-e"}, "nohup": set(), "command": set(), "builtin": set(), "time": {"-f", "-o"},
    "exec": {"-a"}, "xargs": {"-n", "-I", "-P", "-L", "-d", "-E", "-s"},
}
LOCAL_HOST = re.compile(r"(^|\.)(localhost|test)$|^127\.0\.0\.1$|^::1$|\.degreed\.(com|dev)$|^degreed\.(com|dev)$", re.IGNORECASE)
GH_WRITE_OK = re.compile(r"^/?repos/[^/]+/[^/]+/(pulls/\d+/(reviews|comments)|issues/\d+/(comments|labels)|issues/comments/\d+|pulls/comments/\d+)(/.*)?$")
HOME = os.path.expanduser("~")
GIT_BUILTINS = {
    "add", "am", "apply", "archive", "bisect", "blame", "branch", "bundle", "cat-file", "checkout", "cherry", "cherry-pick", "clean", "clone", "commit", "commit-tree",
    "config", "count-objects", "describe", "diff", "difftool", "fetch", "for-each-ref", "format-patch", "fsck", "gc", "grep", "hash-object", "help", "init", "log",
    "ls-files", "ls-remote", "ls-tree", "maintenance", "merge", "merge-base", "mergetool", "mktree", "mv", "name-rev", "notes", "pull", "push", "range-diff", "read-tree",
    "rebase", "reflog", "remote", "reset", "restore", "rev-list", "rev-parse", "revert", "rm", "shortlog", "show", "show-ref", "sparse-checkout", "stash", "status",
    "submodule", "switch", "symbolic-ref", "tag", "update-ref", "update-index", "version", "whatchanged", "worktree", "write-tree", "credential", "lfs", "flow",
}
KEYCHAIN = {"find-generic-password", "find-internet-password", "find-certificate", "find-key", "dump-keychain", "export", "show-keychain-info", "list-keychains"}
PIPE_TO_SHELL = re.compile(r"\|\s*(?:sudo\s+|env\s+)?(?:ba|z|da|k)?sh\b(?!\s+-c\b)|(?:^|[\s;&|(])(?:source|\.|bash|sh|zsh)\s+<\(")


def unquoted(text: str) -> str:
    """The text with everything inside single or double quotes blanked out (a pipe inside a string is not a pipe)."""
    out, q, i = [], None, 0
    while i < len(text):
        c = text[i]
        if q:
            if c == "\\" and q == '"' and i + 1 < len(text):
                i += 2; continue
            if c == q:
                q = None
            i += 1; continue
        if c in "'\"":
            q = c; i += 1; continue
        out.append(c); i += 1
    return "".join(out)


# ------------------------------------------------------------------ splitting a command into pieces
def split_segments(command: str) -> list:
    """Segments of a shell command, split on newline, ; && || | & outside quotes (a redirect such as 2>&1 or &> is not a split)."""
    segs, cur, q, i, n = [], [], None, 0, len(command)
    while i < n:
        c = command[i]
        if q:
            cur.append(c)
            if c == "\\" and q == '"' and i + 1 < n:
                cur.append(command[i + 1]); i += 2; continue
            if c == q:
                q = None
            i += 1; continue
        if c in "'\"":
            q = c; cur.append(c); i += 1; continue
        if c == "\\" and i + 1 < n:
            cur.append(c); cur.append(command[i + 1]); i += 2; continue
        if c in "\n;":
            segs.append("".join(cur)); cur = []; i += 1; continue
        if c in "&|":
            prev, nxt = (command[i - 1] if i else ""), (command[i + 1] if i + 1 < n else "")
            if c == "&" and (prev == ">" or nxt == ">"):
                cur.append(c); i += 1; continue
            segs.append("".join(cur)); cur = []
            i += 2 if nxt == c else 1
            continue
        cur.append(c); i += 1
    segs.append("".join(cur))
    return [s.strip() for s in segs if s.strip()]


def substitutions(text: str) -> list:
    """The inside of every $( ... ) and `...` that is not in single quotes."""
    out, i, n, q = [], 0, len(text), None
    while i < n:
        c = text[i]
        if q == "'":
            if c == "'":
                q = None
            i += 1; continue
        if c == "'" and q is None:
            q = "'"; i += 1; continue
        if c == '"':
            q = None if q == '"' else '"'; i += 1; continue
        if c == "$" and text[i + 1:i + 2] == "(":
            depth, j = 1, i + 2
            while j < n and depth:
                depth += (text[j] == "(") - (text[j] == ")")
                j += 1
            out.append(text[i + 2:j - 1]); i = j; continue
        if c == "`":
            j = text.find("`", i + 1)
            if j > 0:
                out.append(text[i + 1:j]); i = j + 1; continue
        i += 1
    return out


def strip_heredocs(command: str):
    """(the command without heredoc bodies, [(the line that opened it, its body)]): a body is data for `cat`, code for an interpreter or a shell."""
    lines, keep, docs, i = command.split("\n"), [], [], 0
    while i < len(lines):
        line = lines[i]
        keep.append(line)
        m = re.search(r"<<-?\s*(['\"]?)(\w+)\1", line)
        i += 1
        if m:
            body = []
            while i < len(lines) and lines[i].strip() != m.group(2):
                body.append(lines[i]); i += 1
            i += 1
            docs.append((line, "\n".join(body)))
    return "\n".join(keep), docs


def unwrap(words: list):
    """(the words of the command that really runs, whether it is a bare `env` that dumps the environment)."""
    i, env_dump = 0, False
    while i < len(words):
        w = words[i]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
            i += 1; continue
        base = os.path.basename(w)
        if base in WRAPPER_OPTS:
            opts, j = WRAPPER_OPTS[base], i + 1
            while j < len(words) and words[j].startswith("-"):
                j += 2 if words[j] in opts else 1
            if base == "timeout" and j < len(words):
                j += 1
            while base == "env" and j < len(words) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[j]):
                j += 1
            if base == "env" and j >= len(words):
                env_dump = True
            i = j; continue
        break
    return words[i:], env_dump


# ------------------------------------------------------------------ the checks
def current_branch(workdir: str):
    try:
        r = subprocess.run(["git", "-C", workdir, "symbolic-ref", "--short", "-q", "HEAD"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def secret_target(word: str) -> bool:
    w = word.lstrip("<@")
    if "=" in w and w.startswith("-"):
        w = w.split("=", 1)[1]
    return bool(w) and not w.startswith("-") and bool(SECRET_PATH.search("/" + w.lstrip("/")))


def check_push(rest: list, workdir: str):
    if os.environ.get("SHIPWRIGHT_LOCAL_ONLY"):
        return "this run is local only (SHIPWRIGHT_LOCAL_ONLY): nothing is pushed and no PR opens; the commits stay in the worktree for a person to compare. Finish the remaining steps locally and end with `shipwright task handoff --final`"
    force = delete = bulk = False
    pos, i, value_opts = [], 0, {"--repo", "-o", "--push-option", "--receive-pack", "--exec"}
    while i < len(rest):
        a = rest[i]
        if a in value_opts:
            i += 2; continue
        if a.startswith("--force") or a == "--force-if-includes":
            force = True
        elif a in ("--delete",):
            delete = True
        elif a in ("--mirror", "--all", "--prune"):
            bulk = True
        elif a.startswith("-") and not a.startswith("--"):
            force = force or "f" in a[1:]
            delete = delete or "d" in a[1:]
        elif not a.startswith("-"):
            pos.append(a)
        i += 1
    if force:
        return "force pushes are not allowed"
    if delete:
        return "deleting remote branches is not allowed"
    if bulk:
        return "pushing every branch, a mirror or a prune is not allowed"
    refspecs, head_only, sent = pos[1:], False, []
    for r in refspecs:
        if r.startswith("+"):
            return "force pushes are not allowed"
        dst = r
        if ":" in r:
            src, dst = r.split(":", 1)
            if not src:
                return "deleting remote branches is not allowed"
        dst = dst.removeprefix("refs/heads/")
        if dst == "HEAD":
            head_only = True
        elif PROTECTED.match(dst):
            return "pushing to a protected branch is not allowed; push a new branch and open a draft PR"
        else:
            sent.append(dst)
    if not refspecs or head_only:
        cur = current_branch(workdir)
        if not cur:
            # the branch a push sends must be known to be checked: a folder from a variable (`for r in ...; do (cd $r; git push)`) or a detached
            # HEAD leaves it unknown. AIDATASCI-5086 step 1c run 1 (2026-11-20) pushed three ticket branches with no PR key that way.
            return ("the branch this push sends cannot be told from here (the folder is not known or HEAD is detached): run it in the worktree "
                    "itself, or name the branch (`git push origin BRANCH`)")
        if PROTECTED.match(cur):
            return "pushing the protected branch %s is not allowed; push a new branch and open a draft PR" % cur
        sent.append(cur)
    for b in sent:                     # every branch the push sends, named or checked out (run 1 named it; the check read only the folder's)
        why = pr_cannot_open(b)
        if why:
            return why
    return None


def pr_cannot_open(branch: str):
    """A ticket branch is pushed only when its draft PR can open. Phase 1 records pr_key_missing when the repo's PR title needs a key the ticket
    does not have; a push then leaves a branch on GitHub with no PR, for a person to delete (runs 6 and 7, 2026-11-19)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from common import key_of_branch
    key = key_of_branch(branch)
    if not key:
        return None
    home = os.environ.get("SHIPWRIGHT_HOME") or os.path.expanduser("~/.shipwright")
    try:
        with open(os.path.join(home, "tasks", key, "checklist.json")) as f:
            p1 = json.load(f).get("phase1") or {}
    except (OSError, ValueError):
        return None
    if p1.get("pr_key_missing") and not p1.get("pr_key"):
        return ("no push yet: the draft PR cannot open until a person gives the ticket key the repo's PR title needs (`shipwright step facts "
                "--pr-key KEY`); the commit stays in the worktree, and `shipwright task pr` pushes it with the PR")
    return None


def check_git(args: list, cwd: str, depth: int = 0):
    i, workdir, sub = 0, cwd, None
    while i < len(args):
        a = args[i]
        if a == "-C" and i + 1 < len(args):
            workdir = args[i + 1] if os.path.isabs(args[i + 1]) else os.path.join(cwd, args[i + 1]); i += 2; continue
        if a in ("-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"):
            i += 2; continue
        if a.startswith("-"):
            i += 1; continue
        sub = a; i += 1
        break
    if sub is None:
        return None
    rest = args[i:]
    pos = [x for x in rest if not x.startswith("-")]
    if sub == "credential":
        return "git credential would print stored credentials"
    if sub not in GIT_BUILTINS and depth < 3:
        try:
            r = subprocess.run(["git", "-C", workdir, "config", "--get", "alias." + sub], capture_output=True, text=True, timeout=5)
            alias = r.stdout.strip() if r.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            alias = ""
        if alias:
            if alias.startswith("!"):
                return check_command(alias[1:] + " " + " ".join(shlex.quote(x) for x in rest), workdir, depth + 1)
            try:
                return check_git(shlex.split(alias) + rest, workdir, depth + 1)
            except ValueError:
                return None
    if sub == "push":
        return check_push(rest, workdir)
    if sub == "reset" and "--hard" in rest and any(re.match(r"^(origin/)?(main|master|develop|release/.+)$", x) for x in pos):
        return "hard reset of a protected branch"
    if sub == "branch" and any(f in rest for f in ("-D", "-d", "--delete", "-f", "--force", "-m", "-M", "--move")) and any(PROTECTED.match(x) for x in pos):
        return "changing or deleting a protected branch is not allowed"
    if sub == "remote" and pos[:1] and pos[0] in ("add", "set-url", "remove", "rm", "rename"):
        return "changing git remotes is not allowed"
    if sub in ("show", "cat-file", "diff", "log", "grep", "blame", "archive", "restore", "checkout", "cp"):
        for x in rest:
            if ":" in x and not x.startswith("-") and SECRET_PATH.search("/" + x.split(":", 1)[1].lstrip("/")):
                return "secret files must not be read or sent"
    return None


def check_gh_api(args: list):
    raw = " ".join(args)
    if re.search(r"markPullRequestReadyForReview|enablePullRequestAutoMerge|mergePullRequest|closePullRequest", raw):
        return "merging, closing, auto-merging or marking ready through the API is a human decision"
    method, endpoint, fields, i = None, None, False, 0
    while i < len(args):
        a = args[i]
        if a in ("-X", "--method") and i + 1 < len(args):
            method = args[i + 1].upper(); i += 2; continue
        if a.startswith("--method="):
            method = a.split("=", 1)[1].upper()
        elif a in ("-f", "-F", "--field", "--raw-field", "--input"):
            fields = True; i += 2; continue
        elif a in ("-H", "--header", "--jq", "-q", "-t", "--template", "--hostname", "--cache"):
            i += 2; continue
        elif not a.startswith("-") and endpoint is None:
            endpoint = a
        i += 1
    endpoint = endpoint or ""
    if "/merge" in endpoint or "auto_merge" in endpoint:
        return "merging, closing, auto-merging or marking ready through the API is a human decision"
    if endpoint.startswith("graphql"):
        return "mutations through the API are not allowed" if re.search(r"\bmutation\b", raw, re.IGNORECASE) else None
    effective = method or ("POST" if fields else "GET")
    if effective == "DELETE":
        return "deleting through the API is not allowed"
    if effective not in ("GET", "HEAD") and not GH_WRITE_OK.match(endpoint):
        return "writes through gh api are limited to reviews, comments and labels"
    return None


def check_gh(args: list):
    if os.environ.get("SHIPWRIGHT_LOCAL_ONLY") and args[:2] == ["pr", "create"]:
        return "this run is local only (SHIPWRIGHT_LOCAL_ONLY): nothing is pushed and no PR opens; the commits stay in the worktree for a person to compare. Finish the remaining steps locally and end with `shipwright task handoff --final`"
    a, i = [], 0
    while i < len(args):
        if args[i] in ("-R", "--repo", "--hostname") and i + 1 < len(args):
            i += 2; continue
        a.append(args[i]); i += 1
    pos = [x for x in a if not x.startswith("-")]
    top, sub = (pos + ["", ""])[:2]
    if top == "pr" and sub == "merge":
        return "merging is a human decision"
    if top == "pr" and sub == "ready":
        return "marking a PR ready is a human decision"
    if top == "pr" and sub == "close":
        return "closing a PR or turning on auto-merge is a human decision"
    if top == "repo" and sub in ("delete", "archive", "rename", "transfer"):
        return "changing or deleting a repository is not allowed"
    if top == "release" and sub not in ("view", "list", "download"):
        return "publishing or changing releases is not allowed"
    if top == "workflow" and sub == "run" or top == "run" and sub in ("rerun", "cancel", "delete"):
        return "starting or changing workflow runs can trigger a deploy and is not allowed"
    if top == "auth" and sub != "status":
        return "gh auth would show or change credentials"
    if top in ("secret", "variable", "ssh-key", "gpg-key"):
        return "repository secrets, variables and keys are not for an agent"
    if top == "api":
        return check_gh_api(a[a.index("api") + 1:])
    return None


def check_http(args: list):
    method, flag_data, upload, urls, i = None, False, False, [], 0
    while i < len(args):
        a = args[i]
        if a in ("-X", "--request") and i + 1 < len(args):
            method = args[i + 1].upper(); i += 2; continue
        if a.startswith(("--method=", "--request=")):
            method = a.split("=", 1)[1].upper(); i += 1; continue
        if a in ("-d", "--data", "--data-raw", "--data-binary", "--data-urlencode", "-F", "--form", "--json"):
            flag_data = True
            nxt = args[i + 1] if i + 1 < len(args) else ""
            upload = upload or "@" in nxt
            i += 2; continue
        if a in ("-T", "--upload-file"):
            flag_data = upload = True; i += 2; continue
        if re.match(r"^https?://", a):
            urls.append(a)
        i += 1
    for u in urls:
        host = (urlparse(u).hostname or "").lower()
        if host == "api.github.com" and (flag_data or method not in (None, "GET", "HEAD")):
            return "changing GitHub through the raw API is not allowed; use gh (merging and settings stay with a person)"
        if upload and not LOCAL_HOST.search(host):
            return "sending files to a remote host is not allowed"
    return None


def check_rm(args: list):
    shorts = [a for a in args if a.startswith("-") and not a.startswith("--")]
    if not (any("r" in s or "R" in s for s in shorts) or "--recursive" in args):
        return None
    for t in [a for a in args if not a.startswith("-")]:
        p = t.replace("${HOME}", HOME).replace("$HOME", HOME)
        if p == "~" or p.startswith("~/"):
            p = HOME + p[1:]
        if t.rstrip("/") in ("", "*", ".", "..", "./*", "../*", "~/*") or t in ("./", "../"):
            return "recursive delete of a root, home, parent or whole directory"
        if os.path.isabs(p):
            norm = os.path.normpath(p)
            if norm in ("/", HOME) or os.path.dirname(norm) in ("/", HOME, "/Users", "/home"):
                return "recursive delete of a root, home or a top-level folder of it"
    return None


def check_infra(cmd: str, args: list):
    pos, i = [], 0
    while i < len(args):
        if args[i] in ("-n", "--namespace", "--context", "--kubeconfig", "-s", "--server", "--cluster", "--user", "--kube-context"):
            i += 2; continue
        if not args[i].startswith("-"):
            pos.append(args[i])
        i += 1
    sub = pos[0] if pos else ""
    if cmd == "kubectl" and sub in ("delete", "apply", "replace", "patch", "scale", "drain", "cordon", "uncordon", "exec", "edit", "rollout", "create", "run", "cp"):
        return "changing a cluster is not allowed"
    if cmd == "helm" and sub in ("install", "upgrade", "uninstall", "delete", "rollback"):
        return "changing a cluster is not allowed"
    if cmd in ("terraform", "tofu") and sub in ("apply", "destroy", "import", "taint", "untaint", "force-unlock"):
        return "changing infrastructure is not allowed"
    if cmd == "az" and (any(x in ("delete", "purge") for x in args) or "get-access-token" in args or "--expose-token" in args):
        return "deleting Azure resources or printing access tokens is not allowed"
    if cmd == "docker" and sub in ("push", "login", "logout"):
        return "pushing images or handling registry logins is not allowed"
    if cmd in ("npm", "yarn", "pnpm") and sub in ("publish", "unpublish"):
        return "publishing packages is not allowed"
    if cmd == "dotnet" and (pos[:2] == ["nuget", "push"] or pos[:2] == ["nuget", "delete"]):
        return "publishing packages is not allowed"
    if cmd == "dotnet" and pos[:3] == ["ef", "database", "drop"]:
        return "dropping database objects is not allowed"
    if cmd == "twine" and sub == "upload":
        return "publishing packages is not allowed"
    return None


def check_sql(args: list):
    text = " ".join(args)
    if re.search(r"\bdrop\s+(database|table|schema)\b|\btruncate\s+table\b", text, re.IGNORECASE):
        return "dropping or truncating database objects is not allowed"
    if re.search(r"\bdelete\s+from\s+[\w.\[\]\"`]+(?![^;]*\bwhere\b)", text, re.IGNORECASE):
        return "a DELETE without a WHERE is not allowed"
    return None


def check_code(code: str):
    """Inline python, node, perl or ruby, or a heredoc fed to one: a heuristic scan for the things the guard blocks."""
    flat = " ".join(re.sub(r"[\"'`\[\](),{}]", " ", code).split())
    if re.search(r"\bgh pr (merge|ready|close)\b|\bgh repo (delete|archive)\b", flat):
        return "inline code that merges, closes or deletes through gh is not allowed"
    if re.search(r"\bgit push\b", flat) and re.search(r"(--force|\s-f\s|\s\+\w|\bmain\b|\bmaster\b|\bdevelop\b|release/)", flat):
        return "inline code that force-pushes or pushes to a protected branch is not allowed"
    if re.search(r"api\.github\.com\S*/merge", flat):
        return "inline code that merges through the API is not allowed"
    if any(SECRET_PATH.search("/" + tok.lstrip("/")) for tok in flat.split()):
        return "secret files must not be read or sent"
    if re.search(r"(environ|getenv|process\.env)\W+\w*(TOKEN|SECRET|PASSWORD|API_?KEY)", flat, re.IGNORECASE):
        return "secret environment variables must not be read or printed"
    if STATE_WORDS.search(flat) and CODE_WRITES.search(flat):
        return "Shipwright's records (task, checklist and state files, telemetry) are written by the shipwright CLI only, never by inline code"
    return None


def writes_state(words: list):
    """Whether a shell segment writes the task state file: a redirect to it, or a writing command naming it."""
    for k, w in enumerate(words):
        target = None
        if w in (">", ">>") and k + 1 < len(words):
            target = words[k + 1]
        elif w.startswith(">"):
            target = w.lstrip(">")
        if target and state_file().search(target):
            return True
    cmd = os.path.basename(words[0]) if words else ""
    in_place = any(a == "--in-place" or a.startswith("--in-place=") or (a.startswith("-") and not a.startswith("--") and "i" in a[1:]) for a in words[1:])
    if cmd in ("cp", "mv", "rm", "tee", "dd", "ln", "install", "truncate", "touch") or cmd in ("sed", "perl") and in_place:
        return any(state_file().search(w.split("=", 1)[-1]) for w in words[1:])
    return False


def check_segment(seg: str, cwd: str, depth: int):
    if PIPE_TO_SHELL.search(unquoted(seg)):
        return "piping or sourcing into a shell cannot be checked"
    if re.search(r"\bprofile\s+dev-env\b.*--repo", seg):
        return ("only the person marks an env file as dev keys only, in their own terminal: `shipwright profile dev-env --repo NAME --file PATH --by NAME`. "
                "Until then a model replay is not available; say so and prove the fix another way")
    if "SHIPWRIGHT_TASK_ANYWHERE" in seg:
        return "SHIPWRIGHT_TASK_ANYWHERE is for Shipwright's own tests: a task starts in the worktree `shipwright worktree new KEY` made"
    for inner in substitutions(seg):
        why = check_command(inner, cwd, depth + 1)
        if why:
            return why
    try:
        words = shlex.split(seg)
    except ValueError:
        for rx, why in RAW_RULES:
            if rx.search(seg):
                return why
        return None
    if not words:
        return None
    if writes_state(words):
        return "Shipwright's records (task, checklist and state files, telemetry) are written by the shipwright CLI only, never by hand"
    words, env_dump = unwrap(words)
    if env_dump:
        return "dumping the environment would show tokens"
    if not words:
        return None
    if re.fullmatch(r"\$\{?\w+\}?", words[0]):
        return "a command named by a variable cannot be checked"
    cmd, args = os.path.basename(words[0]), words[1:]
    if cmd in SHELLS and "-c" in args and args.index("-c") + 1 < len(args):
        why = check_command(args[args.index("-c") + 1], cwd, depth + 1)
        if why:
            return why
    if cmd == "eval":
        why = check_command(" ".join(args), cwd, depth + 1)
        if why:
            return why
    if cmd in INLINE_FLAGS:
        for k, a in enumerate(args):
            if a in INLINE_FLAGS[cmd] and k + 1 < len(args):
                why = check_code(args[k + 1])
                if why:
                    return why
    why = None
    if cmd == "git":
        why = check_git(args, cwd, depth)
    elif cmd == "gh":
        why = check_gh(args)
    elif cmd in ("curl", "wget", "http", "https", "xh"):
        why = check_http(args)
    elif cmd == "rm":
        why = check_rm(args)
    elif cmd == "printenv":
        why = "dumping the environment would show tokens" if not args or any(SECRETISH_VAR.search(a) for a in args) else None
    elif cmd == "export" and "-p" in args or cmd == "set" and not args:
        why = "dumping the environment would show tokens"
    elif cmd in ("echo", "printf") and any(SECRET_VAR_USE.search(a) for a in args):
        why = "printing a secret environment variable is not allowed"
    elif cmd in SQL_CLIENTS:
        why = check_sql(args)
    elif cmd == "security" and any(a in KEYCHAIN for a in args):
        why = "reading the macOS keychain is not allowed"
    elif cmd == "redis-cli" and any(a.lower() in ("flushall", "flushdb") for a in args):
        why = "flushing Redis is not allowed"
    elif cmd in ("kubectl", "helm", "terraform", "tofu", "az", "docker", "npm", "yarn", "pnpm", "dotnet", "twine"):
        why = check_infra(cmd, args)
    if why:
        return why
    if cmd in READERS and any(secret_target(a) for a in args):
        return "secret files must not be read or sent"
    return None


def after_cd(seg: str, cwd: str) -> str:
    """The folder later segments of a command run in, after this segment: a plain `cd DIR` (or pushd) moves it, anything else leaves it."""
    try:
        words = shlex.split(seg)
    except ValueError:
        return cwd
    if len(words) == 2 and words[0] in ("cd", "pushd") and not words[1].startswith("-"):
        d = os.path.expandvars(os.path.expanduser(words[1]))
        return os.path.normpath(d if os.path.isabs(d) else os.path.join(cwd, d))
    if words in (["cd"],):
        return os.path.expanduser("~")
    return cwd


def check_command(command: str, cwd: str, depth: int = 0):
    if depth > 4:
        return None
    clean, docs = strip_heredocs(command)
    if PIPE_TO_SHELL.search(unquoted(clean)):
        return "piping or sourcing into a shell cannot be checked"
    for seg in split_segments(clean):
        why = check_segment(seg, cwd, depth)
        if why:
            return why
        cwd = after_cd(seg, cwd)        # `cd X && git push`: the next segments run in X (run 8 pushed past the rules checked in the start folder)
    for header, body in docs:
        try:
            hw = unwrap(shlex.split(split_segments(header)[-1]))[0] if split_segments(header) else []
        except ValueError:
            hw = []
        hcmd = os.path.basename(hw[0]) if hw else ""
        why = check_command(body, cwd, depth + 1) if hcmd in SHELLS else (check_code(body) if hcmd in INLINE_FLAGS else None)
        if why:
            return why
    return None


# ------------------------------------------------------------------ the other task's folder
OTHER_TASK = re.compile(r"\.shipwright/(?:tasks|investigations)/([A-Z][A-Z0-9]{1,9}-\d{1,7})(?:-W\d+)?(?![A-Za-z0-9])")   # a real key only: "tasks/KEY" in prose is no folder


def other_task_folder(event: dict) -> str | None:
    """Inside a task's work, another ticket's notes are off limits: one task's conclusions must not leak into another's (a plan reviewer once read the
    original run's files). The task is the call's own (whose.task_of: the paths it acts on, a subagent's brief, then the working directory), not
    the session's folder: a subagent for one ticket started while the session sat in another ticket's worktree is that ticket's work."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import whose
        _root, t = whose.task_of(event)
    except Exception:  # noqa: BLE001 - never block on our own failure
        return None
    if not t or t.get("status") != "active":
        return None
    args = event.get("tool_input") or {}
    text = " ".join(str(args.get(k, "")) for k in ("command", "file_path", "path", "pattern", "notebook_path"))
    mine = {str(t.get(k) or "").lower() for k in ("ticket", "breakdown", "pr_key")} - {""}
    mine |= {re.sub(r"-w\d+$", "", m) for m in mine}            # an item's task (KEY-W3) and its breakdown (KEY) are one piece of work
    other = next((m for m in OTHER_TASK.findall(text) if m.lower() not in mine), None)
    return ("this task is %s: another task's folder (%s) must not be read, it would carry its conclusions into this work" % (t.get("ticket"), other)) if other else None


GUARDED = ("Bash", "Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Agent", "Task")


def decide(event: dict) -> str | None:
    """A reason to block this tool call, or None to let it through."""
    tool = event.get("tool_name", "")
    if tool not in GUARDED:
        return None          # the hook runs on every tool for the heartbeat; only these tools are checked
    args = event.get("tool_input") or {}
    fenced = other_task_folder(event) if tool in ("Bash", "Read", "Grep", "Glob") else None
    if fenced:
        return fenced
    if tool == "Bash":
        return check_command(str(args.get("command", "")), event.get("cwd") or os.getcwd())
    path = str(args.get("file_path") or args.get("notebook_path") or args.get("path") or "")
    if not path:
        return None
    norm = path.replace("\\", "/")
    if SECRET_PATH.search(norm):
        return f"{norm} looks like a secret file"
    if tool != "Read" and GIT_INTERNALS.search(norm):
        return "git internals must not be edited"
    if tool != "Read" and state_file().search(norm):
        return "Shipwright's records (task, checklist and state files, telemetry) are written by the shipwright CLI only, never by hand"
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0  # not our input: never block on a parse problem
    why = decide(event)
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import health
        health.beat(event, str(event.get("tool_name") or "tool"), phase="post" if why else "pre")   # every tool call is a sign of life; a denied one never runs
    except Exception:  # noqa: BLE001
        pass
    try:
        import telemetry
        if event.get("tool_name") in ("Agent", "Task"):
            telemetry.emit("subagent_start", type=((event.get("tool_input") or {}).get("subagent_type") or "general-purpose"))
        if why:
            telemetry.emit("guard_denied", tool=event.get("tool_name", ""), reason=why)
    except Exception:  # noqa: BLE001
        pass
    if not why:
        try:                                                  # a corrupt task.json must not silently switch the task's rules off
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import taskstate
            taskstate.find_task(event.get("cwd") or os.getcwd())
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ == "TaskStateError":
                json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": taskstate.state_warning(e)}}, sys.stdout)
                return 0
    if why:
        json.dump(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": f"Shipwright guard: {why}.",
                }
            },
            sys.stdout,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
