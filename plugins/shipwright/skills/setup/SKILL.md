---
name: setup
description: One-time machine setup for Shipwright: check what is ready, fix what can be fixed safely, and tell the person the exact commands for what only they can do (logins, tokens, installs). Use when the person says setup, first time, "is my machine ready", or when `shipwright doctor` shows MISSING or a browser check is signed out.
---

# Setup (run once per machine, safe to run again)

You change nothing outside `~/.shipwright`, install nothing and sign in to nothing for the person. You check, do the safe steps, and hand over the rest as exact commands. Never read, print or store a token or a password (a secret is only ever "set" or "not set"). Never run a command that asks for a password: the person runs it with the `!` prefix so it happens in their own terminal.

1. **Check.** `shipwright doctor`. Read every line: `MISSING` means the plugin cannot work, `warn` means one workflow is limited. Say in two lines what is ready and what is not.
2. **Required items first** (python, git, `gh` logged in, repo clones, `SHIPWRIGHT_HOME` writable). For each one that is MISSING, give the one fix the doctor prints. A missing clone goes under `~/Degreed` (or `SHIPWRIGHT_REPOS_ROOT`); do not clone for the person unasked.
3. **Browser.** Playwright's `playwright-cli` is the browser tool (`npm i -g @playwright/cli`). If doctor says it is found:
   - `shipwright profile list`. No profile: `shipwright profile add staging --url https://staging.degreed.com --user TEST_USER --default` (the staging TEST user, never a real person's account; add `--serve-port N` when UI changes are checked on a served branch).
   - `shipwright browser plan`, then `shipwright browser check --host https://staging.degreed.com`. Signed in: done. Signed out with no `browser.env` entry is not a failure: tell the person the one-time step, typed in their own terminal (never in chat): make `~/.shipwright/browser.env` once (`chmod 600`) with a TEST user: `STAGING_DEGREED_COM_USER` and `STAGING_DEGREED_COM_PASSWORD` (a front-end dev server on localhost uses this entry too), and `LOCALSTACK_USER` and `LOCALSTACK_PASSWORD` for a full local stack. The plugin then signs in by itself on every run. Nobody is asked to sign in, and no model ever sees the password.
   - Not found: say browser checks will be recorded unverified until it is installed.
4. **Tokens and logins** (optional, each limits one workflow): `JIRA_API_TOKEN` and the `jira` CLI (tickets can be pasted instead), `NODE_AUTH_TOKEN` for the Degreed NuGet restore, `az login` for the local stack. Report each as set or not set and give the fix as a line the person runs themselves; never ask them to paste a secret into the chat.
5. **Toolchains for the repos they work in:** Node for fe-workspace; for Degreed the .NET SDK that `global.json` pins (`~/.dotnet` first on PATH; Homebrew's `dotnet` may be a newer major); `uv` for the Python repos; colima or docker and `pwsh` only for the local stack. Mention only the ones for the repos they have cloned.
6. **Plugin version.** If the installed version is behind the marketplace: `claude plugin marketplace update degreed-harness`, then `claude plugin update shipwright@degreed-harness`, then restart Claude Code (the person runs these).
7. **Finish.** Run `shipwright doctor --mark-ready` (it records that setup is done, so a new session stops suggesting it, only when nothing required is missing) and end with the result: `READY`, or the short list of what only the person can do, each with its exact command. No question, no "shall I continue".
