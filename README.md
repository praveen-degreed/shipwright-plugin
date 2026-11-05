# Shipwright (degreed-harness marketplace)

A Claude Code plugin and a thin driver that take a ticket (epic, story, task or bug; one repo or several) to reviewed draft PRs with evidence, the way Degreed's engineers work. Hooks enforce the order,
checkers verify the evidence, and a human decides at every checkpoint. Nothing is merged, deployed or pushed to a protected branch.

Design: `docs/design.md`. Diagram: `docs/architecture.html`. Open work: `TODO.md`.

## Install
```
claude plugin marketplace add praveen-degreed/shipwright-plugin
claude plugin install shipwright@degreed-harness
```
For development: `claude --plugin-dir plugins/shipwright`. The driver (`shipwright-driver`) ships inside the plugin, so an installed plugin has it. Needs the Jira CLI (`jira`, logged in) for ticket intake and `gh` for PRs. Plain Python 3.9+ standard library; no install step.

## Use
- Whole delivery with the coordinator: `claude --agent shipwright:chief`, then give it a ticket: `Deliver PD-12345. Stop for my approval at the plan and before any draft PR.`
- In a normal session: `/shipwright:ship KEY`.
- Unattended, with checkpoints: `shipwright-driver start "..."` (see `plugins/shipwright/driver/README.md`), optionally with the Slack bridge or Jira listener.
- Watch a run: `shipwright-driver tail RUN_ID --follow`.

## What is in it
15 skills, 15 agents, 5 hook types, the `shipwright` command, playbooks for fe-workspace, Degreed, degreed-coach-builder and degreed-assistant, and the driver. See `docs/design.md` for the table and the workflow.

## State and configuration
`~/.shipwright/` (`SHIPWRIGHT_HOME` to change): triage, research, knowledge packs, surfaces, epics, runs, lessons. Per worktree: `.shipwright/task.json`. Repos are found under `~/Degreed` (`SHIPWRIGHT_REPOS_ROOT` to change).

## Principles
- The repo's own CLAUDE.md, skills and reviewers win; the plugin calls them and does not copy them.
- Rules live in hooks and code, not prompts.
- Approvals and answers are the human's own words, recorded with their name.
- Third-party ideas are adapted with attribution: `plugins/shipwright/THIRD_PARTY_NOTICES.md`.

## Test
`python3 -m pytest tests -q` (needs pytest; `uv run --no-project --with pytest python -m pytest tests -q` works too).
