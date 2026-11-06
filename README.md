# Shipwright (degreed-harness marketplace)

A Claude Code plugin and a thin driver that take a ticket (epic, story, task or bug; one repo or several) to reviewed draft PRs with evidence, the way Degreed's engineers work. Hooks enforce the order,
checkers verify the evidence, and a human decides at every checkpoint. Nothing is merged, deployed or pushed to a protected branch.

It does two jobs. **Investigate** a ticket on its own, read-only, and stop at findings, a bug proposal and a solution proposal. **Deliver** a ticket through plan, build, verify and review to a draft PR, with a human at every checkpoint.

Design: `docs/design.md`. Diagrams: `docs/architecture-layered.html` (current) and `docs/architecture-compare.html`. Bug workflow audit: `docs/audit-bug.md`. Plans: `docs/standalone-plan.md`, `docs/journey-verification.md`. Open work: `TODO.md`.

## Install
```
claude plugin marketplace add praveen-degreed/shipwright-plugin
claude plugin install shipwright@degreed-harness
```
For development, or to run the current working copy: `claude --plugin-dir plugins/shipwright`. The driver (`shipwright-driver`) and the `shipwright` command ship inside the plugin and are on PATH while it is enabled. Outside Claude Code, put `plugins/shipwright/bin` on PATH.

Needs: the Jira CLI (`jira`, logged in) for ticket intake; `gh` (logged in) for draft PRs and for `shipwright checkout` of a repo you do not have locally (read-only, push disabled). Plain Python 3.9+ standard library; no install step.

## Use
**Investigate (autonomous, read-only):**
```
shipwright-driver investigate PD-12345 [--asof YYYY-MM-DD] [--observability none|staging|production] [--sub-model sonnet|opus] [--background]
shipwright-driver cost RUN_ID     # where the run's money went, by agent
```
It checks out the repos itself (read-only), searches, traces the request across UI, .NET and Python, looks up history and releases, and ends at one `proposal` checkpoint. It asks nothing mid-way. `--asof` rewinds the checkouts to a date, for replaying an old ticket. Observability is off unless you grant it.

**Deliver (plan, build, verify, review, draft PR):**
- Whole delivery with the coordinator: `claude --agent shipwright:chief`, then give it a ticket: `Deliver PD-12345. Stop for my approval at the plan and before any draft PR.`
- In a normal session: `/shipwright:ship KEY`.
- Unattended, with checkpoints: `shipwright-driver start "..."` (see `plugins/shipwright/driver/README.md`), optionally with the Slack bridge or Jira listener.
- Watch a run: `shipwright-driver tail RUN_ID --follow`.

## What is in it
18 skills, 15 agents, 5 hook types, the `shipwright` command, playbooks for fe-workspace, Degreed, degreed-coach-builder and degreed-assistant, and the driver. See `docs/design.md` for the table and the workflow.

Deterministic tools (no model calls) the agents use instead of spending turns:
- `shipwright scout KEY` ranked files, lines, history and routes for a ticket; `shipwright trace routes|find` the UI-to-.NET-to-Python chain
- `shipwright checkout NAME [--asof DATE]`, `checkout search TERM`, `lookup release|commit|history|before` read-only checkouts and history
- `shipwright capabilities` the agents and skills each repo carries in its own `.claude`, found at run time
- `shipwright proposal check FILE` the coverage checker for an investigation's proposal
- `shipwright bench cases|score|run` judge the investigation on merged bug fixes it was not tuned on (`run` costs money)

## State and configuration
`~/.shipwright/` (`SHIPWRIGHT_HOME` to change): triage, research, knowledge packs, surfaces, epics, runs, lessons, checkouts, investigations, bench. Per worktree: `.shipwright/task.json`. Repos are found under `~/Degreed` (`SHIPWRIGHT_REPOS_ROOT` to change).

## Principles
- The repo's own CLAUDE.md, skills and reviewers win; the plugin calls them and does not copy them.
- Rules live in hooks and code, not prompts.
- Approvals and answers are the human's own words, recorded with their name.
- Third-party ideas are adapted with attribution: `plugins/shipwright/THIRD_PARTY_NOTICES.md`.

## Test
`python3 -m pytest tests -q` (needs pytest; `uv run --no-project --with pytest python -m pytest tests -q` works too). `python3 tests/audit_bug.py` runs the executable audit of the bug workflow (22 probes, no model calls).

## Status
Honest limits are in `docs/audit-bug.md` and `docs/standalone-plan.md`: no run has had a real approver, the fix stage after a proposal is not built, and end-to-end verification on the local stack is designed but not wired.
