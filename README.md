# Shipwright

A Claude Code plugin that works a Jira ticket the way a careful Degreed engineer would: **find the cause, propose, ask for the decisions only a person can make, then build, test, review and open a draft PR.** It never merges or deploys. It is a plugin (skills, agents, hooks, a small CLI) plus a thin driver for unattended runs. The marketplace is `degreed-harness`; the plugin is `shipwright`.

It is not a replacement for Claude. Claude reads and reasons; Shipwright gives it what a stranger to Degreed lacks: access (ticket, attachments, fresh checkouts, git history), a cost limit, safety rules, approvals recorded in a person's own words, checks that cited code really says what is claimed, and notes about how Degreed actually behaves.

## What it does

```
ticket  ->  investigate  ->  you decide  ->  plan + plan review  ->  you approve
        ->  failing test first -> change -> gates -> independent review -> blast radius
        ->  PR checkpoint  ->  you review and merge
```

| Stage | Who | Notes |
|---|---|---|
| Read the ticket: description, comments, links, attachments (downloaded) | Shipwright | `shipwright triage start KEY` |
| Investigate: check out the repos, trace the request across UI, .NET and Python, ask "who changed this recently", verify the claim with a second agent | Shipwright | read-only; ends at one proposal |
| Decide: product, privacy and scope questions the code cannot answer | **a person** | recorded verbatim, with the name |
| Plan, plan review, build, test, review | Shipwright | stops for approval at the plan |
| Open a draft PR | Shipwright, when you say so | the PR text says what was not verified |
| Merge, deploy | **a person** | never done by the plugin |

## Status (honest)
- **Proven on real tickets:** investigation (cause, history, claim check, proposal), the decision points, plan review, failing-test-first, gates, independent review, and one full cycle to a draft PR (see `docs/runs/PD-135551.md`).
- **Not proven:** the UI/browser and end-to-end API stages, a real-model check for prompt changes, any use by someone other than the authors.
- **Measured so far:** 17 driver runs, $39.55 (`docs/usage-report.md`); an investigation costs about $1.4 to $3.4.
- Open work: `TODO.md` (a requests log and the pending order).

## Install
```
claude plugin marketplace add praveen-degreed/shipwright-plugin
claude plugin install shipwright@degreed-harness
```
Restart Claude Code after installing or updating (`claude plugin update shipwright@degreed-harness`). To run a working copy: `claude --plugin-dir plugins/shipwright`.

Needs: Python 3.9+ (standard library only, no install step); the Jira CLI (`jira`, logged in, with `JIRA_API_TOKEN` set) for ticket intake; `gh` (logged in) for checkouts of repos you do not have and for PR state.

## Use
**Investigate** (autonomous, read-only, stops at a proposal):
```
shipwright-driver investigate PD-12345 [--ticket-file FILE] [--asof YYYY-MM-DD] [--observability none|staging|production] [--max-budget-usd N] [--background]
```
**Deliver a bug or feature end to end** (at most one set of questions, then autonomous to the draft PR and its repo review, stopping at the PR):
```
shipwright-driver deliver KEY [--max-budget-usd N] [--background]
```
**Build** the approved fix in a git worktree of your own clone, always cut from the latest `origin/main` (fetched first; your clone's branch and files are not touched; pushing and the PR stay with you):
```
shipwright-driver build RUN_ID --repo NAME --by "Your Name" --text "approval in your own words" [--max-budget-usd 4] [--test-cmd "..."]
shipwright-driver answer RUN_ID --by "Your Name" --text "..."       # answer a checkpoint (plan, questions, access)
```
**Worktrees:** `shipwright worktree new KEY --repo NAME` makes one from the latest main; `shipwright worktree clean [--yes]` removes the finished ones (merged PR, no changes); `clean --checkouts` removes the read-only investigation worktrees.
**Watch and record:**
```
shipwright-driver status RUN_ID | list | tail RUN_ID --follow | cost RUN_ID | stop RUN_ID
shipwright-driver outcome RUN_ID [--pr URL] [--by NAME --verdict right|partly|wrong --text "..."]   # how it turned out; feeds learning
shipwright-driver outcomes
```
While a leg runs, `status` and `list` show an estimated cost (`~$`), tool calls and the last action; the real cost replaces it when the leg ends. The `--max-budget-usd` of a run is a total for all its legs.

In a normal Claude Code session: `/shipwright:ship KEY` (delivery) or ask to investigate a ticket (read-only). Details for unattended runs, the Slack bridge and the Jira listener: `plugins/shipwright/driver/README.md`.

## What is inside
- **16 skills**, each with one job: the workflows `bug` and `feature` (separate, sharing skills and agents), the shared `pr-review`, `claim-verify` (recheck every claim of a triage), `investigate` (plus `bug-proposal.md` and `change-proposal.md` references), `triage`, `plan`, `implement`, `ship`, `epic`, `surface-map`, `blast-radius`, `drift-check`, `local-verify`, `figma-verify`, `learn`, `local-verify` (checks the machine before building and asks only for what is missing).
- **12 agents**: `chief` (coordinator; layers talk through it, not to each other), `reproducer`, `repo-mapper`, `plan-reviewer`, `implementer`, `test-author`, `independent-reviewer`, `interrogator`, and the verifiers `api-verifier`, `acceptance-verifier`, `design-verifier`, `ux-critic`.
- **Hooks** (`plugins/shipwright/hooks/hooks.json`): `guard` and `scope` (allow or block a tool call, keep edits inside the approved scope), `finish_gate` (a task is not finished with unmet gates; a run must propose notes before it hands over), `session_start`, `prompt_hint`, `post_task`, and a check after any edit of a knowledge note.
- **Tools with no model cost** the agents call instead of spending turns: `shipwright checkout`, `lookup release|commit|history|suspects`, `scout`, `trace routes|find` (the UI to .NET to Python chain, plus which fields a .NET send carries that the Python model does not declare), `capabilities`, `proposal check`, `knowledge check`, `task ...` (the state machine), `route` (the cost and risk decision).
- **Knowledge notes** (`plugins/shipwright/knowledge/`): short, sourced notes about how Degreed behaves across repos. A note is a lead to check against the code, never the answer. Each cited quote is verified against the code, and a note is flagged stale when the code it cites changed. Runs only *propose* notes; a person accepts them.
- **Playbooks** for fe-workspace, Degreed, degreed-coach-builder and degreed-assistant.

## Safety rules
- Never merge, deploy or push to a protected branch. A draft PR only when a person asks for it. Commenting on a review and approving one are allowed; marking ready, merging and closing are never allowed.
- Approvals and answers are a named person's own words, recorded verbatim.
- Investigations are read-only. Edits stay inside the approved scope. No Jira, Confluence or Slack writes.
- Never writes into a product repo's `CLAUDE.md`. The repo's own skills and reviewers win; the plugin calls them and does not copy them.
- Never uses, stores or prints a token or password; a person signs in.
- Third-party ideas are adapted with attribution (`plugins/shipwright/THIRD_PARTY_NOTICES.md`).

## State and configuration
`~/.shipwright/` (`SHIPWRIGHT_HOME` to change): runs, investigations, triage, checkouts, builds, lessons, outcomes, proposed notes. Per worktree: `.shipwright/task.json`. Repos are found under `~/Degreed` (`SHIPWRIGHT_REPOS_ROOT` to change). Approvers: `SHIPWRIGHT_APPROVERS` (comma-separated; unset means any named person).

## Repository layout
```
plugins/shipwright/     the plugin: skills/ agents/ hooks/ scripts/ driver/ bin/ knowledge/ playbooks/
  scripts/              sw.py (CLI entry), ticket.py, checks.py, profiles.py, common.py, taskstate.py, route.py,
                        investigate.py, scout.py, routemap.py, contract.py, knowledge.py, capabilities.py, hooks
  driver/               swdriver.py (runs, checkpoints, build, outcome), Slack bridge, Jira listener
tests/                  the test suite for the code (guard hook, driver, checkers, stack wrapper) and the hygiene scan
docs/                   design, architecture diagrams, audits, retrospectives, plans, usage report, run records
managed-settings/       example managed settings for an organisation rollout
TODO.md                 requests log and pending work
```

## Development
```
uv run --no-project --with pytest python -m pytest tests -q     # the suite
claude plugin validate plugins/shipwright
```
The suite tests the code only (the guard hook, the driver, the checkers, the stack wrapper) plus **the hygiene scan** (`tests/test_repo_hygiene.py`: no secret-shaped strings, real emails, customer names or org ids in tracked files). Skill and agent text is not policed by tests.

## Docs
`docs/design.md` (design) · `docs/architecture-layered.html` (diagram) · `docs/audit-bug.md` and `docs/audit-skills-agents.md` (audits) · `docs/plugin-retrospective.md` and `docs/planning/` (retrospectives, the fix plan, decisions) · `docs/sop-trace-a-bug.md` (how we trace a bug) · `docs/usage-report.md` · `docs/runs/` (one record per full run) · `docs/research/layers.md` (tools considered per layer).

This repository is internal to Degreed's engineering work and is kept private.
