# Local full-stack environment (setup notes, verified 2026-11-05)

Shipwright ships its own `local-stack` tool (`plugins/shipwright/tools/local-stack/stack.py`, a copy; see THIRD_PARTY_NOTICES.md) and never searches for another. Two environment variables place its files: `SHIPWRIGHT_STACK_ROOT` (the clones of the three repos and the stack worktrees, default `~/Degreed/local-stack`, i.e. `<SHIPWRIGHT_REPOS_ROOT>/local-stack`) and `SHIPWRIGHT_STACK_HOME` (state, logs and the secrets cache, default `~/.shipwright/local-stack`); `SHIPWRIGHT_LOCAL_STACK` can still point at a different copy of the tool. To keep stacks you already started, set the two variables to the folders they use. These are the steps that were actually run to prepare a Mac for it, what each needs, and what only a person can do.
The tool itself was read, not audited in full; its own verification table says text chat is proven and voice speech is not.

## What the tool expects
- `ROOT/Degreed`, `ROOT/fe-workspace` and `ROOT/degreed-coach-builder` **inside** the stack root. If your clones are siblings elsewhere, symlink them into the stack root, then add the three names to `.git/info/exclude` (the repo's `.gitignore` patterns have a trailing slash and do not match symlinks).
- A built frontend bundle in the primary Degreed clone (`trunk/Degreed.Web.vNext/scripts/deploy/dgapp/main.js`) for the fast `--fe shared` mode.
- A shared Python venv at `degreed-coach-builder/venv` that can import uvicorn and fastapi.

## Steps that need no credential and no sudo (done)
1. `.NET 8`: Microsoft's installer, `bash dotnet-install.sh --version 8.0.408 --install-dir ~/.dotnet --no-path` (read the script first; hosts are builds.dotnet.microsoft.com and ci.dot.net).
2. `PowerShell`: `dotnet tool install --global PowerShell --version 7.4.6` (the newest package is not a .NET 8 tool; 7.4.6 is). Then `pwsh -c 'Install-Module psake -Scope CurrentUser -Force'` (this needs PSGallery trusted: `Set-PSRepository PSGallery -InstallationPolicy Trusted`).
3. Shared venv: `uv venv --python 3.12 venv && uv pip install --python venv/bin/python -r backend/requirements.txt` inside the coach-builder clone (the folder is ignored by git; check `git status` is unchanged).
4. A container runtime without Docker Desktop (no admin): `brew install colima docker`, then `colima start --cpu 2 --memory 4 --disk 20`. Colima switches the Docker context to `colima`.
5. `python3 -I tools/local-stack/stack.py redis up` creates the shared Redis Stack container (plain 16379, TLS 16380, RediSearch) with a generated password in `~/.ai-native/secrets/redis.pw`.
6. `python3 -I tools/local-stack/stack.py doctor` (hide your own token and Azure login from it while you are only checking the machine: `env -u NODE_AUTH_TOKEN AZURE_CONFIG_DIR=/tmp/no-az ...`).

## Steps only the developer can do
- A classic GitHub PAT with `read:packages` and Degreed SSO authorised, in `<local-stack folder>/.env` as `NODE_AUTH_TOKEN=` (the NuGet feed restore fails without it).
- `az login` (Python reads Azure App Config with your login).
- `dotnet dev-certs https --trust` (asks for your password; cosmetic, the browser warns otherwise).
- Azure OpenAI keys in the same `.env` (`AZURE_GPT_5_1_*`, `AZURE_ADA_LARGE_*`) for a chat turn; `LIVEKIT_*` for voice.

## Using it with Shipwright
`shipwright stack up` (run in the task's worktree, as the person running it) does the hand-off: it refuses unless the task's work is committed locally, gives the stack's clone the task commit as a local ref (`shipwright/<ticket>`, nothing pushed), runs `stack.py up` with only that repo's layer from the branch, and records the stack URL as the task's access. `stack where|ls|status|down|rm --yes` manage it; set `SHIPWRIGHT_LOCAL_STACK` to the local-stack folder checkout if it is not in a usual place.

The access phase may offer it (see the repo playbook's `local_env`). The stack uses the SHARED remote Dev or Staging database, so verification is read-only unless the human allows writes; cookies are per host, not per port, so use one browser session per stack;
a stack checks out refs, so commit the task's work locally (nothing pushed) before `stack.py up <task> --py <branch>`; processes die with the session (`start <name>` brings a stack back).

## Verified end to end (2026-11-05)
Run on this Mac after the developer steps above (valid GitHub token with SSO, `az login`), with `stack.py` directly on `main` (no task, no Shipwright approver):

`python3 -I tools/local-stack/stack.py up sw-check --db dev --no-worker --timeout 900`

- Started in about 341 s: .NET `dg BuildvNext` (0 warnings, 0 errors, about 95 s), then Python with App Config secrets from the developer's `az` login.
- .NET at `https://localhost:44300`: `/` redirects to `/me`, then to `/account/login`; the log shows EF connecting to the shared `degreeddbdev`.
- Python at `http://localhost:8000`: `/docs` and `/openapi.json` return 200 (72 routes); `/health` and `/healthz` return 401 (auth required).
- Not covered: login, a chat turn, voice (no worker, no `LIVEKIT_*`), and a task branch (both layers were detached `main`).
- Harmless warnings seen: FastAPI duplicate operation IDs; `requirements.txt` differs from the shared venv's source.
- Gotcha: a token that is only exported in a shell profile is invisible to an already-running session. Source the profile (or put it in `<local-stack folder>/.env`) before running `doctor`.
- Stop with `stack.py down sw-check`; remove with `stack.py rm sw-check`.

## Undo
`rm -rf ~/.dotnet <local-stack folder> <coach-builder>/venv`; `colima stop && brew uninstall colima docker`; `docker context use default`.
