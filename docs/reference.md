# Shipwright reference

The full detail behind the README: commands, hooks, state and configuration, layout. The README is the short version.

A Claude Code plugin that takes a Jira bug or feature the way a careful Degreed engineer would: **find the cause (or check what exists), look things up instead of asking, ask only the few decisions that are a person's, then fix or build in a worktree from the latest main, verify for real, and open a draft PR that follows the repo's own template and has been through the repo's own review.** It never merges or deploys. It is a set of skills and agents with a few small scripts and hooks. Everything runs in your Claude Code session, in the terminal. The marketplace is `degreed-harness`; the plugin is `shipwright`.

It does not replace Claude Code and it reuses what the repos already carry (their skills, agents, review skills, PR template). It adds what a stranger to Degreed lacks: the ticket with its attachments, tracing across the UI, .NET and Python repos, a worktree from the latest main, a local stack and a staging browser check, a guard against irreversible actions, and notes about how Degreed behaves.

## The two workflows

They are separate (one cannot conflict with the other) and share skills and agents.

```
bug      triage (cause, the recorded failure in Datadog, claim recheck) -> reproduce on staging if the code does not prove it
         -> worktree from latest main -> failing test first -> fix -> verify -> draft PR + the repo's review -> stop
feature  understand (resolve from the code first) -> what exists -> challenge -> design if big -> plan + fresh-context review
         -> worktree -> test first, unit by unit -> verify for real -> try to break it -> draft PR + the repo's review -> stop
```

- **Task folder:** from the moment a ticket is given, `~/.shipwright/tasks/KEY/` holds an append-only `scratchpad.md` of every decision (why, alternatives rejected, evidence) and the working documents (proposal, claims, plan, review, evidence), closed by `handoff.md`. The PR body carries a summary.
- **Resolve, don't ask:** a question is answered by looking (the code and its history, the ticket's comments, the repo's standards and the knowledge notes, then a run); `shipwright resolve "QUESTION" --repo NAME` does the first steps in one command. If looking does not settle it, the agent takes the most conservative reversible option, records it (`shipwright task default`) and goes on; the PR lists these under "Decisions made for you". Only a decision in an ask-class (authentication or authorization, schema or data migration, prompts or guardrails, personal data, production, deploy, merge, a product choice nothing decides) goes to you, once, in one message, with the work continuing on the default (`shipwright task need-human`). There are no approvals, and a signed-out browser is recorded and routed around, never waited on.
- **The ending:** the last message leads with the outcome (the PR), then the decisions made for you, then only what you must do. `shipwright task handoff --final` writes that from the task state into `handoff.md`; the verified checklist lives in the PR body.
- **Bugs and logs:** triage looks for the recorded failure in Datadog by default (read-only, through the repo's own `dg-datadog` skill): the error, the stack trace, the app, when it started and how often, as a count and a query, never raw user data.
- **Who writes the code:** the repo's own agent first (fe-workspace's `angular-expert`, its skills and standards files); where the repo has none, Shipwright's stack expert for .NET, FastAPI or Angular and Nx, which reads that repo's `CLAUDE.md` and standards at run time so it writes what the repo does; the generic `implementer` only for config, docs and scripts. Every plan has a `Repo experts:` line, and `shipwright task plan-review` refuses one without it. The repo's own review rules (its review skills' rule files, for example Degreed's `dg-pr-review` and `dg-maestro-review`) are read before writing, not only applied afterwards: the first diff must already follow them, and where a rule is stricter than a nearby file (comments, doc summaries) the rule wins. Comments are only for a non-obvious why, one short line, with no ticket keys or banners.
- **The PR** is opened as a draft in the repo's own template, with the repo's review skills run in analysis-only mode and their findings fixed and pushed. What was not verified is listed under "Not verified". Marking it ready and merging are yours.
- **Browser checks:** staging is always `https://staging.degreed.com` (it runs the latest main, so it shows the bug but not the fix); a UI fix is checked on the branch with the repo's dev server and the staging proxy. A session that is not signed in is recorded as unverified with the reason.

## Status (honest)
Version 0.10.0. The tests and CI pass, and the guard, gates, redaction, integrity check and handoff are covered by tests. **What the tests cannot show:**
- **Run on real tickets:** PD-135551 and PD-137738 (earlier versions, to a draft PR) and AIDATASCI-5195 and AIDATASCI-5116 (to a draft PR in fe-workspace). **Nothing since 0.9.1 has run on a real ticket:** the resolve-don't-ask wording, `shipwright resolve`, the Datadog step, the integrity gate, redaction and the final handoff are untried in real use.
- **Never run end to end:** the browser step done fully by the plugin, `figma-verify`, `api-verifier`, `local-verify`, the `feature` workflow, any use by someone other than the authors.
- The skill and agent text has no behavioural evals yet (the design is in the eval harness design (not built); it is not built).
- The plan and open decisions: the log of requests: `TODO.md`.

## Install
```
claude plugin marketplace add praveen-degreed/shipwright-plugin
claude plugin install shipwright@degreed-harness
```
Restart Claude Code after installing or updating (`claude plugin update shipwright@degreed-harness`). To run a working copy: `claude --plugin-dir plugins/shipwright`.

Needs: Python 3.9+ (standard library only; `shipwright doctor` checks all of this); the Jira CLI (`jira`, logged in, `JIRA_API_TOKEN` set); `gh` (logged in); for browser checks Playwright's `playwright-cli`; for the local stack docker or colima, `pwsh`, `az`.

## Use
First time on a machine: `/shipwright:setup` (checks it and walks you through the one-time steps; a fresh install suggests it). In a Claude Code session: `/shipwright:ship KEY` routes a bug to the `bug` workflow and a story or task to `feature`.

The work runs in your session, in the foreground, so every question and step is in front of you.

Helpers the workflows call (and you can):
```
shipwright worktree new KEY --repo NAME | list | clean [--yes]
shipwright checkout NAME (fetches main, prints how to read it through git; no folder) | lookup release|commit|history|suspects|before | scout KEY | trace routes|find
shipwright stack where|ls|status|use|main|up|down|release ...          # the local stack tool shipped in the plugin
shipwright profile add|list|use|remove                                  # the saved test user and staging URL (never a secret)
shipwright doctor [--json] [--mark-ready]                                          # is this machine ready: required and optional tools, logins, repo clones (never prints a secret)
shipwright resolve "QUESTION" --repo NAME [--terms a,b] [--ticket KEY]   # code, history, knowledge notes and ticket comments for the answer, before asking a person (reads only)
shipwright status [--json] [--all]                                       # where the deliveries stand (what the mod shows)
shipwright resume [KEY] [--json]                                       # unfinished or cut-off work (an API error, a closed terminal), where it stood and how to continue; the session start and prompt hooks resume cut-off work by themselves
shipwright browser plan [--profile NAME]                                # the origins to check up front (staging, and localhost when the profile has --serve-port)
shipwright browser check [--profile NAME] [--host URL ...]                # is the browser signed in, per host? Never signs in; signed out is not a stop (criteria go unverified)
shipwright task init|triage|approve|repro-test|gates|criteria-check|default|need-human|review|pr|pr-update|done ...
shipwright task integrity [--allow-weaker-tests --reason TEXT]       # did the change weaken the tests? (also runs inside `task gates`; an override is recorded and listed in the PR body)
shipwright task handoff --note TEXT | --final                              # --final writes the ending from the task state (outcome, decisions made for you, what needs you, what was verified) to handoff.md
```
Ticket text is redacted before the model reads it: `shipwright triage start KEY` replaces email addresses and tokens, strips hidden characters and HTML comments, and keeps the unredacted copy apart in `$SHIPWRIGHT_HOME/triage/<key>/raw/` (mode 0700). Names and other free-text personal data are not detected, screenshots and videos stay readable on purpose (bug triage needs them), and nothing redacts what the model reads from Datadog itself: the triage and bug skills say to report counts and a query, never raw values.

`shipwright task pr --title "KEY: ..." --body-file FILE` puts the write-up into the repo's PR template. The local stack: `docs/local-stack-setup.md`.

## What is inside
- **16 skills:** `setup` (first-run machine setup), the workflows `bug`, `feature` and the entry `ship`; `triage`, `claim-verify`, `investigate` (read-only check of a feature or task), `surface-map`, `plan`, `implement`, `blast-radius`, `drift-check`, `local-verify`, `figma-verify`, `pr-review` (the shared last step), `learn`.
- **16 agents:** `chief`, `reproducer`, `repo-mapper`, `plan-reviewer`, the stack experts `angular-nx-expert`, `dotnet-expert`, `fastapi-expert` and `llm-expert` (prompts, guardrails, agents, evals), `implementer`, `test-author`, `independent-reviewer`, `interrogator`, and the verifiers `api-verifier`, `acceptance-verifier`, `design-verifier`, `ux-critic`.
- **Hooks:** `guard` (blocks merge, close, mark-ready, auto-merge, force pushes and pushes to a protected branch; approving and commenting on reviews are allowed), `scope`, `finish_gate`, `session_start`, `prompt_hint`, `post_task`, and a check after an edit of a knowledge note. If a task's `task.json` cannot be read, every hook says the task is not being enforced instead of going quiet (writes are atomic, the last good copy is `task.json.bak`, and `shipwright task` commands take a lock).
- **A live view** (`plugins/shipwright/hooks/live.tsx`, a Claude Code mod, with its own tests): a status line (`ship AIDATASCI-5116 · verify-ui · AC 3/4 · 2 agents`) and `/shipwright-live`, a side pane that shows the delivery in this session: the steps (triage, plan, test first, build, verify, review, PR) with where it is now, each acceptance criterion with its result, the gates and reviews, the subagents working right now (from `$.agent.list()`), the last decisions from the scratchpad, the PR link and the next step. It reads `shipwright status --json`, which reads the snapshot every `shipwright task` command writes to `~/.shipwright/tasks/KEY/state.json`; The pane opens by itself the first time a task is seen working (once per task; closing it keeps it closed; a pane opened unasked needs a wide terminal, about 110 columns or more, otherwise `/shipwright-live` seats it). Claude Code asks once whether to turn mods on.
- **Scripts** (`plugins/shipwright/scripts`, standard library only): the CLI `sw.py` and its modules, the task state, the worktree and stack tools, the investigation helpers (checkout, lookup, scout and trace, which read your clones at origin/main through git), the checkers.
- **Knowledge notes** (`plugins/shipwright/knowledge/`): short, sourced notes about how Degreed behaves across repos; a note is a lead to check against the code. Runs only propose notes; a person accepts them.
- **Playbooks** for fe-workspace, Degreed, degreed-coach-builder and degreed-assistant: gates, the repo's own experts and review skills, and how to check a UI.

## Safety rules
- The `guard` hook is a convenience, not a security boundary: it reads shell commands structurally and stops honest mistakes and the common bypass shapes, but a script file, a command built at run time or an allowed tool can get past it. Enforcement belongs to the Claude Code sandbox and managed settings (`managed-settings/README.md`) and to GitHub branch rules and token scopes.
- Never merge, deploy, mark ready, or push to a protected branch; never production. Approving and commenting on reviews are allowed.
- A run works in a worktree of your own clone, cut from the freshly fetched `origin/main`; your clone's branch and files are not touched.
- Investigations are read-only; edits stay inside the approved scope; no Jira, Confluence or Slack writes.
- Credentials: the plugin never reads, prints or stores a token or password. A session you signed in, or the Playwright profile saved by `shipwright browser login`, is used as it is.
- The repo's own skills, reviewers and PR template win; the plugin calls them and does not copy them, and never writes into a product repo's `CLAUDE.md`.
- Nothing from a repo outside Degreed is used, except the credited ideas and the copied stack tool in `plugins/shipwright/THIRD_PARTY_NOTICES.md`.

## State and configuration
`~/.shipwright/` (`SHIPWRIGHT_HOME`): per-task folders (`tasks/KEY/`), investigation worktrees, lessons, saved profiles, proposed notes. Per worktree: `.shipwright/task.json` (with `task.json.bak` and a lock file) and `.shipwright/evidence/`. Your clones are found under `~/Degreed` (`SHIPWRIGHT_REPOS_ROOT`); worktrees go under `<repos root>/worktrees` (`SHIPWRIGHT_WORKTREE_ROOT`). The local stack keeps its clones and worktrees under `SHIPWRIGHT_STACK_ROOT` (default `<repos root>/local-stack`, never under `~/.shipwright`) and its state under `SHIPWRIGHT_STACK_HOME`. `SHIPWRIGHT_USER` names the person (default: git's user name).

## Repository layout
```
plugins/shipwright/     skills/ agents/ hooks/ scripts/ tools/local-stack/ bin/ knowledge/ playbooks/
tests/                  tests for the code (guard hook, checkers, worktree, stack wrapper) and the hygiene scan
docs/                   design, the local-stack setup notes, research
managed-settings/       example managed settings for an organisation rollout
TODO.md                 requests log
```

## Development
```
uv run pytest                        # the suite (uv reads pyproject.toml and uv.lock; no other setup)
claude plugin validate plugins/shipwright
claude plugin test plugins/shipwright    # the mod's own tests
shipwright doctor                    # is this machine ready to use the plugin
```
CI (`.github/workflows/ci.yml`) runs the suite on Python 3.9 and 3.12 for every PR and every push to `main`; make it a required check in the repo settings so a failing PR cannot merge. The suite tests the code, a hygiene scan (`tests/test_repo_hygiene.py`: no secret-shaped strings, real emails, customer names or org ids in tracked files; use `example.com` in tests) and a wording test (`tests/test_no_stop_wording.py`: the old stop-and-ask phrases must not come back, the resolve and log rules must stay). Whether Claude follows the skill and agent text is not tested yet. Stage new files before running the suite: the hygiene scan reads tracked files. To release: update this README and `docs/design.md` for what changed (new commands, files, behaviour), bump `version` in `.claude-plugin/marketplace.json` and `plugins/shipwright/.claude-plugin/plugin.json`, open a PR from a branch whose name is not `release/*`, merge it, then `claude plugin marketplace update degreed-harness` and `claude plugin update shipwright@degreed-harness`, and restart Claude Code.

## Docs
`docs/design.md` · `docs/local-stack-setup.md` · the eval harness design (not built) (proposal) · `docs/research/expert-agents.md` (the published expert agents compared with ours; the other research notes are in git history).

This repository is internal to Degreed's engineering work and is kept private.
