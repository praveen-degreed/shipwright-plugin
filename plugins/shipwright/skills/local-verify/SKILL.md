---
name: local-verify
description: Verify a change end to end on a local full stack, reusing one that is already running, instead of waiting on a remote environment. Use when the repo playbook has a local_env entry and the change needs end-to-end verification.
---

# Local stack
Applies when `shipwright playbook show` has a `local_env` entry. The stack tool ships with this plugin; `shipwright stack where` shows the tool and the root folder that holds the clones and worktrees (`SHIPWRIGHT_STACK_ROOT`, `SHIPWRIGHT_STACK_HOME`; the person sets them to keep stacks they already started).

- It runs as the current user with their own credentials (their `az` login and the token in the stack's own `.env`); the plugin never reads, prints or stores them.
- Say it uses the SHARED remote Dev or Staging database (read-only verification unless they allow writes), that cookies are per host (one browser session per stack), and that the work must be committed locally first (nothing pushed).
- **Reproducing a bug before a fix** (no worktree yet): use staging in a real browser, which runs the latest main. Only when staging cannot show it, `shipwright stack main --ticket KEY` reuses a free main stack or starts one, and claims it for the ticket.
- **Reuse first.** `shipwright stack ls` lists the stacks. Most verification fits a stack that is already running: `shipwright stack use` switches its layer for this repo to the task's branch (it never forces over someone's uncommitted work), claims it for this ticket, and records its URL as the task's access. When the check is done, `shipwright stack release NAME`.
- **Only a second feature verified at the same time needs a second stack.** When `stack use` says no running stack is free (all claimed by another ticket, or none answering), run `shipwright stack up`. `shipwright stack status`, `down NAME` and `rm NAME --yes` manage stacks.
- Make the real request against the recorded URL and record each criterion with that URL: a local label is not evidence.

**Machine check before the first use** (read-only; never print a token, check that it is set; install nothing without the person's yes; tell the person once about what is missing):

| For | Check | Common fix |
|---|---|---|
| Degreed (.NET) | `dotnet --list-sdks` has the version in `global.json` (`~/.dotnet/dotnet` if not on PATH); `NODE_AUTH_TOKEN` is set (GitHub Packages for the NuGet restore) | run through a shell that has sourced `~/.zshrc`; put `~/.dotnet` on PATH and set `DOTNET_ROOT`; the person refreshes the token (read:packages, SSO-authorized) |
| Python repos | `uv --version`; `python3 --version` (3.12 for coach-builder); one test file of the area runs | `brew install uv` |
| fe-workspace and any UI check | `node --version`; the package manager the repo's CLAUDE.md names; a signed-in browser session (never sign in for them) | install node; the person signs in |
| The local stack | `docker info` or `colima status`; `pwsh --version` | start colima; `brew install powershell`; see `docs/local-stack-setup.md` |
| Always | `jira version` and `JIRA_API_TOKEN` set; `gh auth status`; a git identity | the person logs in |

If a check fails and cannot be fixed, verification stays at unit tests, gates and review, and the PR text says no end-to-end check was possible and why. The knowledge note `env/build-degreed-locally.md` holds what we learned about building Degreed on a Mac.
