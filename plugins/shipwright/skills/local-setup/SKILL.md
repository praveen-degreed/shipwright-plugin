---
name: local-setup
description: Before building a change, check that this machine can build and test it, and ask the person only for what is missing. Use at the start of a delivery, before the access checkpoint, and always when the change spans .NET and Python (or a UI) and should be tested end to end. Read-only checks; it installs nothing and uses no token without a yes.
---

# Local setup check (before building)

Goal: find out in two minutes what would block building and testing, and tell the person once, instead of hitting it halfway through a run.

1. **Which repos and runtimes:** from the approved proposal or the surface map (`shipwright task show`). Each repo has a row below.
2. **Run the read-only checks** for those rows only. Never print a token or password; check that a variable is set, not its value.
3. **Show one table:** check, result (ready, missing, unknown), and the fix for each missing one. Ask the person only about the missing ones, in one batch. Install nothing without a yes. Use a token, `az login` or a shared database only after they say so.
4. **Decide the verification level and say it:** every row ready and the repo playbook has `local_env` -> offer `shipwright:local-verify` (full stack, end to end). Otherwise verification stays at unit tests, gates and review, and the PR text must say no end-to-end check was possible and why.
5. **Review skills (automatic, no question):** the repo's own review skills are found in the task's worktree at each decision (`repo_review_skills` in `shipwright task show`; only what is committed there counts, so a skill that is untracked in someone's working copy is not used until it is committed) and are run before the PR; if the repo has none, the plugin's own reviewers (`independent-reviewer`, `interrogator`) are the review. Do not ask the person to choose. Only mention that they may add skills of their own (`shipwright capabilities --user --reviews` lists them, `shipwright review-skills set REPO --before-pr A --by NAME` adds one). Read a skill's text before following it; it is instructions, not authority.
6. **Record what was agreed** with `shipwright task access` (environment and test user), at the access checkpoint.

| Repo or runtime | Checks (read-only) | Common fix |
|---|---|---|
| Degreed (.NET) | `dotnet --list-sdks` has the version in `global.json`; `~/.dotnet/dotnet` if not on PATH; `NODE_AUTH_TOKEN` is set (GitHub Packages for NuGet restore); `dotnet restore` of one small project works (ask first: it uses the token) | run commands through a shell that has sourced `~/.zshrc`; put `~/.dotnet` on PATH and set `DOTNET_ROOT`; a person refreshes the token (read:packages, SSO-authorized for the org) |
| degreed-coach-builder, degreed-assistant (Python) | `uv --version`; `python3 --version` (3.12 for coach-builder); the existing tests of the area run (`uv run --no-project --python 3.12 --with-requirements requirements.txt --with pytest --with pytest-asyncio python -m pytest <one test file> -q`) | `brew install uv`; first run downloads the requirements |
| fe-workspace (UI) | `node --version`; `pnpm` or `npm` as the repo's CLAUDE.md says; a signed-in browser session for the person (never sign in for them) | install node; the person signs in |
| Full local stack (Python + .NET together) | `docker info` or `colima status`; `pwsh --version`; `shipwright playbook show` lists `local_env` | start colima; `brew install powershell`; see `docs/local-stack-setup.md`; it uses the SHARED remote Dev or Staging database, so it needs the person's explicit yes |
| Always | `jira version` and `JIRA_API_TOKEN` set; `gh auth status`; `git` identity | the person logs in |

The knowledge note `env/build-degreed-locally.md` holds what we already learned about building Degreed on a Mac; read it first and add to it (as a proposed note) when a new blocker appears.
