---
name: local-verify
description: Verify a change end to end on a local full stack, reusing one that is already running, instead of waiting on a remote environment. Use when the repo playbook has a local_env entry and the change needs end-to-end verification.
---

# Local stack
Applies when `shipwright playbook show` has a `local_env` entry. The stack tool ships with this plugin; `shipwright stack where` shows the tool and the root folder that holds the clones and worktrees (`SHIPWRIGHT_STACK_ROOT`, `SHIPWRIGHT_STACK_HOME`; the person sets them to keep stacks they already started).

- Cookies are per host: check every origin up front with `shipwright browser plan` (staging and, when the profile has a `serve_port`, localhost), then `shipwright browser check --host A --host B`. A signed-out origin is not a stop: record those criteria `unverified` and go on.
- It runs as the current user with their own credentials (their `az` login and the token in the stack's own `.env`); the plugin never reads, prints or stores them.
- Do not stop to ask for an OK to verify: starting or reusing a stack is part of the task. It uses the SHARED remote Dev or Staging database, so verify read-only (writes only if the task needs them and it is Dev), and say so in the PR. Cookies are per host (one browser session per stack), and the work must be committed locally first (nothing pushed).
- **Reproducing a bug before a fix** (no worktree yet): use staging in a real browser (always https://staging.degreed.com), which runs the latest main. Only when staging cannot show it, `shipwright stack main --ticket KEY` reuses a free main stack or starts one, and claims it for the ticket.
- **Reuse first.** `shipwright stack ls` lists the stacks. Most verification fits a stack that is already running: `shipwright stack use` switches its layer for this repo to the task's branch (it never forces over someone's uncommitted work), claims it for this ticket, and records its URL as the task's access. When the check is done, `shipwright stack release NAME`.
- **Only a second feature verified at the same time needs a second stack.** When `stack use` says no running stack is free (all claimed by another ticket, or none answering), run `shipwright stack up`. `shipwright stack status`, `down NAME` and `rm NAME --yes` manage stacks.
- **A UI fix is checked on the branch, not on staging.** Staging runs main, so it can show the bug but not the fix. Serve the branch: `shipwright stack use` switches the stack's frontend layer to the task's branch (it builds that frontend: slow, `npm ci` and several GB the first time), or run `shipwright serve up` (the repo's own dev server from the playbook `dev_server`, on a free port, with the proxy port set; `shipwright serve stop` when done). Before recording a browser criterion unverified, open the saved profile's URL with `agent-browser` and check for the login page (see the `reproducer` agent); record unverified only when a login page or a failed start really blocks it.
- Make the real request against the recorded URL and record each criterion with that URL: a local label is not evidence.

**Machine check before the first use** (read-only; never print a token, check that it is set; install nothing without the person's yes; tell the person once about what is missing):

| For | Check | Common fix |
|---|---|---|
| Degreed (.NET) | `dotnet --list-sdks` has the version in `global.json` (`~/.dotnet/dotnet` if not on PATH); `NODE_AUTH_TOKEN` is set (GitHub Packages for the NuGet restore) | run through a shell that has sourced `~/.zshrc`; put `~/.dotnet` on PATH and set `DOTNET_ROOT`; the person refreshes the token (read:packages, SSO-authorized) |
| Python repos | `uv --version`; `python3 --version` (3.12 for coach-builder); one test file of the area runs | `brew install uv` |
| fe-workspace and any UI check | `node --version`; the package manager the repo's CLAUDE.md names; a signed-in browser session (never sign in for them) | install node; the person signs in |
| The local stack | `docker info` or `colima status`; `pwsh --version` | start colima; `brew install powershell`; see `docs/local-stack-setup.md` |
| Always | `jira version` and `JIRA_API_TOKEN` set; `gh auth status`; a git identity | the person logs in |

**Every UI or API task in a repo with a local stack needs a record that the stack was tried**: `shipwright stack use` or `up` records it as the task's access; if the machine check fails or the stack will not start, run `shipwright task local-attempt --reason "what you tried and what stopped it"` (no credential in it). `task done` refuses without one of the two. It is a record, not a question.

If a check fails and cannot be fixed, verification stays at unit tests, gates and review, and the PR text says no end-to-end check was possible and why. Record each criterion that could not be checked `--result unverified --reason TEXT` (an expired token, no running service) and go on to the PR; the run never waits for a person for it. A person-only step (a token to refresh, a sign-in) is listed once in the PR body and the final report. The knowledge note `env/build-degreed-locally.md` holds what we learned about building Degreed on a Mac.
