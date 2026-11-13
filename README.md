# Shipwright

A Claude Code plugin that takes a Jira bug or feature the way a careful Degreed engineer would: **find the cause (or check what exists), ask the few questions only a person can answer, then fix or build in a worktree from the latest main, verify for real, and open a draft PR that follows the repo's own template and has been through the repo's own review.** It never merges or deploys. It is a set of skills and agents with a few small scripts and hooks. Everything runs in your Claude Code session, in the terminal. The marketplace is `degreed-harness`; the plugin is `shipwright`.

It does not replace Claude Code and it reuses what the repos already carry (their skills, agents, review skills, PR template). It adds what a stranger to Degreed lacks: the ticket with its attachments, tracing across the UI, .NET and Python repos, a worktree from the latest main, a local stack and a staging browser check, a guard against irreversible actions, and notes about how Degreed behaves.

## The two workflows

They are separate (one cannot conflict with the other) and share skills and agents.

```
bug      triage (cause, claim recheck, questions once) -> reproduce on staging if the code does not prove it
         -> worktree from latest main -> failing test first -> fix -> verify -> draft PR + the repo's review -> stop
feature  understand (questions once) -> what exists -> challenge -> design if big -> plan + fresh-context review
         -> worktree -> test first, unit by unit -> verify for real -> try to break it -> draft PR + the repo's review -> stop
```

- **Task folder:** from the moment a ticket is given, `~/.shipwright/tasks/KEY/` holds an append-only `scratchpad.md` of every decision (why, alternatives rejected, evidence) and the working documents (proposal, claims, plan, review, evidence), closed by `handoff.md`. The PR body carries a summary.
- **Questions** are asked once: at triage for a bug, at the start for a feature (a past decision whose intent is unknown, a product, privacy or scope choice). After that there are no questions and no approvals; where it must assume, the PR body says so.
- **Who writes the code:** the repo's own agent first (fe-workspace's `angular-expert`, its skills and standards files); where the repo has none, Shipwright's stack expert for .NET, FastAPI or Angular and Nx, which reads that repo's `CLAUDE.md` and standards at run time so it writes what the repo does; the generic `implementer` only for config, docs and scripts. Every plan has a `Repo experts:` line, and `shipwright task plan-review` refuses one without it.
- **The PR** is opened as a draft in the repo's own template, with the repo's review skills run in analysis-only mode and their findings fixed and pushed. What was not verified is listed under "Not verified". Marking it ready and merging are yours.
- **Browser checks:** staging is always `https://staging.degreed.com` (it runs the latest main, so it shows the bug but not the fix); a UI fix is checked on the branch with the repo's dev server and the staging proxy. A session that is not signed in is recorded as unverified with the reason.

## Status (honest)
- **Run on real tickets:** PD-135551 and PD-137738 (earlier versions, to a draft PR) and AIDATASCI-5195 (`deliver`, to a draft PR in fe-workspace; the browser check was then done by hand with the same steps).
- **Not proven:** the browser step run fully by the plugin itself, the `feature` workflow, any use by someone other than the authors.
- Open work and decisions: `TODO.md`.

## Install
```
claude plugin marketplace add praveen-degreed/shipwright-plugin
claude plugin install shipwright@degreed-harness
```
Restart Claude Code after installing or updating (`claude plugin update shipwright@degreed-harness`). To run a working copy: `claude --plugin-dir plugins/shipwright`.

Needs: Python 3.9+ (standard library only; `shipwright doctor` checks all of this); the Jira CLI (`jira`, logged in, `JIRA_API_TOKEN` set); `gh` (logged in); for browser checks `agent-browser`; for the local stack docker or colima, `pwsh`, `az`.

## Use
In a Claude Code session: `/shipwright:ship KEY` routes a bug to the `bug` workflow and a story or task to `feature`.

The work runs in your session, in the foreground, so every question and step is in front of you.

Helpers the workflows call (and you can):
```
shipwright worktree new KEY --repo NAME | list | clean [--yes]
shipwright checkout NAME (fetches main, prints how to read it through git; no folder) | lookup release|commit|history|suspects|before | scout KEY | trace routes|find
shipwright stack where|ls|status|use|main|up|down|release ...          # the local stack tool shipped in the plugin
shipwright profile add|list|use|remove                                  # the saved test user and staging URL (never a secret)
shipwright status [--json] [--all]                                       # where the deliveries stand (what the mod shows)
shipwright browser plan [--profile NAME]                                # the origins to check up front (staging, and localhost when the profile has --serve-port)
shipwright browser check [--profile NAME] [--host URL ...]                # is the browser signed in, per host? Never signs in; signed out is not a stop (criteria go unverified)
shipwright task init|triage|approve|repro-test|gates|criteria-check|default|review|pr|pr-update|done ...

Ticket text is redacted before the model reads it: `shipwright triage start KEY` replaces email addresses and tokens, strips hidden characters and HTML comments, and keeps the unredacted copy apart in `$SHIPWRIGHT_HOME/triage/<key>/raw/` (mode 0700). Names and other free-text personal data are not detected.
shipwright task integrity [--allow-weaker-tests --reason TEXT]       # did the change weaken the tests? (also runs inside `task gates`; an override is recorded and listed in the PR body)
shipwright task handoff --note TEXT | --final                              # --final writes the ending from the task state (outcome, decisions made for you, what needs you, what was verified) to handoff.md
```
`shipwright task pr --title "KEY: ..." --body-file FILE` puts the write-up into the repo's PR template. The local stack: `docs/local-stack-setup.md`.

## What is inside
- **15 skills:** the workflows `bug`, `feature` and the entry `ship`; `triage`, `claim-verify`, `investigate` (read-only check of a feature or task), `surface-map`, `plan`, `implement`, `blast-radius`, `drift-check`, `local-verify`, `figma-verify`, `pr-review` (the shared last step), `learn`.
- **15 agents:** `chief`, `reproducer`, `repo-mapper`, `plan-reviewer`, the stack experts `angular-nx-expert`, `dotnet-expert` and `fastapi-expert`, `implementer`, `test-author`, `independent-reviewer`, `interrogator`, and the verifiers `api-verifier`, `acceptance-verifier`, `design-verifier`, `ux-critic`.
- **Hooks:** `guard` (blocks merge, close, mark-ready, auto-merge, force pushes and pushes to a protected branch; approving and commenting on reviews are allowed), `scope`, `finish_gate`, `session_start`, `prompt_hint`, `post_task`, and a check after an edit of a knowledge note.
- **A live view** (`plugins/shipwright/hooks/live.tsx`, a Claude Code mod, with its own tests): a status line (`ship AIDATASCI-5116 · verify-ui · AC 3/4 · 2 agents`) and `/shipwright-live`, a side pane that shows the delivery in this session: the steps (triage, plan, test first, build, verify, review, PR) with where it is now, each acceptance criterion with its result, the gates and reviews, the subagents working right now (from `$.agent.list()`), the last decisions from the scratchpad, the PR link and the next step. It reads `shipwright status --json`, which reads the snapshot every `shipwright task` command writes to `~/.shipwright/tasks/KEY/state.json`; The pane opens by itself the first time a task is seen working (once per task; closing it keeps it closed; a pane opened unasked needs a wide terminal, about 110 columns or more, otherwise `/shipwright-live` seats it). Claude Code asks once whether to turn mods on.
- **Scripts** (`plugins/shipwright/scripts`, standard library only): the CLI `sw.py` and its modules, the task state, the worktree and stack tools, the investigation helpers (checkout, lookup, scout and trace, which read your clones at origin/main through git), the checkers.
- **Knowledge notes** (`plugins/shipwright/knowledge/`): short, sourced notes about how Degreed behaves across repos; a note is a lead to check against the code. Runs only propose notes; a person accepts them.
- **Playbooks** for fe-workspace, Degreed, degreed-coach-builder and degreed-assistant: gates, the repo's own experts and review skills, and how to check a UI.

## Safety rules
- The `guard` hook is a convenience, not a security boundary: it reads shell commands structurally and stops honest mistakes and the common bypass shapes, but a script file, a command built at run time or an allowed tool can get past it. Enforcement belongs to the Claude Code sandbox and managed settings (`managed-settings/README.md`) and to GitHub branch rules and token scopes.
- Never merge, deploy, mark ready, or push to a protected branch; never production. Approving and commenting on reviews are allowed.
- A run works in a worktree of your own clone, cut from the freshly fetched `origin/main`; your clone's branch and files are not touched.
- Investigations are read-only; edits stay inside the approved scope; no Jira, Confluence or Slack writes.
- Credentials: the plugin never reads, prints or stores a token or password. A session you signed in, or a login saved with `agent-browser auth save`, is used as it is.
- The repo's own skills, reviewers and PR template win; the plugin calls them and does not copy them, and never writes into a product repo's `CLAUDE.md`.
- Nothing from a repo outside Degreed is used, except the credited ideas and the copied stack tool in `plugins/shipwright/THIRD_PARTY_NOTICES.md`.

## State and configuration
`~/.shipwright/` (`SHIPWRIGHT_HOME`): per-task folders (`tasks/KEY/`), investigation worktrees, lessons, saved profiles, proposed notes. Per worktree: `.shipwright/task.json` and `.shipwright/evidence/`. Your clones are found under `~/Degreed` (`SHIPWRIGHT_REPOS_ROOT`); worktrees go under `<repos root>/worktrees` (`SHIPWRIGHT_WORKTREE_ROOT`). The local stack keeps its clones and worktrees under `SHIPWRIGHT_STACK_ROOT` (default `<repos root>/local-stack`, never under `~/.shipwright`) and its state under `SHIPWRIGHT_STACK_HOME`. `SHIPWRIGHT_USER` names the person (default: git's user name).

## Repository layout
```
plugins/shipwright/     skills/ agents/ hooks/ scripts/ tools/local-stack/ bin/ knowledge/ playbooks/
tests/                  tests for the code (guard hook, checkers, worktree, stack wrapper) and the hygiene scan
docs/                   design, the local-stack setup notes, research
managed-settings/       example managed settings for an organisation rollout
TODO.md                 requests log and pending work
```

## Development
```
uv run pytest                        # the suite (uv reads pyproject.toml and uv.lock; no other setup)
claude plugin validate plugins/shipwright
claude plugin test plugins/shipwright    # the mod's own tests
shipwright doctor                    # is this machine ready to use the plugin
```
CI (`.github/workflows/ci.yml`) runs the suite on Python 3.9 and 3.12 for every PR and every push to `main`; make it a required check in the repo settings so a failing PR cannot merge. The suite tests the code only, plus a hygiene scan (`tests/test_repo_hygiene.py`: no secret-shaped strings, real emails, customer names or org ids in tracked files). Skill and agent text is not policed by tests. To release: update this README and `docs/design.md` for what changed (new commands, files, behaviour), bump `version` in `.claude-plugin/marketplace.json` and `plugins/shipwright/.claude-plugin/plugin.json`, open a PR from a branch whose name is not `release/*`, merge it, then `claude plugin marketplace update degreed-harness` and `claude plugin update shipwright@degreed-harness`, and restart Claude Code.

## Docs
`docs/design.md` · `docs/local-stack-setup.md` · `docs/research/` (tools considered per layer, how software factories are built).

This repository is internal to Degreed's engineering work and is kept private.
