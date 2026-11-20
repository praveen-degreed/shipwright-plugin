# Shipwright

A Claude Code plugin that takes a Jira bug, story or epic to a reviewed **draft PR** across Degreed's repos (`fe-workspace`, `Degreed`, `degreed-coach-builder`, `degreed-assistant`). It finds answers in the code instead of asking, asks you only the few decisions that are yours, and builds in a worktree cut from the latest `main`. It builds on Claude Code and the repos' own skills and agents; it does not replace them.

## Architecture

![Shipwright architecture: a ticket enters the chief agent, which drives six stages of skills and agents; hooks and scripts enforce the rules; the plugin works with Jira, the repos, Datadog and GitHub](docs/architecture.svg)

Editable source: `docs/architecture.drawio` (open at app.diagrams.net).

- **Skills** are the workflow steps. **Agents** do the work in fresh contexts: workers write code, checkers only review and verify.
- **Code** (`plugins/shipwright/scripts`) holds the state and the rules, so they do not depend on the model remembering them: gates run from the repo playbook, ticket text is redacted, edits stay inside the approved scope.

## How a ticket flows

```
bug      triage (cause, Datadog, claim recheck) -> reproduce if unproven -> worktree -> failing test -> fix -> verify -> draft PR + review
feature  understand -> what exists -> plan + review -> worktree -> test first -> verify -> try to break it -> draft PR + review
epic     break down per repo and layer (criteria, dependencies) -> review the split -> deliver one item at a time
```

- **Resolve, don't ask.** Questions are answered from the code, history, ticket and repo standards. If that fails, a conservative default is recorded. Only auth, schema, prompts, privacy, prod, deploy, merge or product decisions go to you.
- **The ending.** The last message gives the outcome (the PR), the decisions made for you, and only what you must do. The checklist lives in the PR body.
- **Verification.** Gates and LLM evals run from the playbook; end-to-end checks use the local stack, and a missing sign-in or credential is recorded `unverified` rather than stopping the run.

## Install and use

```
claude plugin marketplace add praveen-degreed/shipwright-plugin
claude plugin install shipwright@degreed-harness
claude plugin update shipwright@degreed-harness     # then restart Claude Code
```

In a session: `/shipwright:ship KEY`. Check the machine with `shipwright doctor`. Needs Python 3.9+, the Jira CLI (logged in, `JIRA_API_TOKEN`), `gh` (logged in); for browser checks Playwright's `playwright-cli`; for the local stack docker or colima, `pwsh`, `az`.

## Safety

- Never merges, deploys, marks ready, pushes to a protected branch or touches production. No Jira, Confluence or Slack writes.
- The `guard` hook stops honest mistakes and common bypass shapes. It is a convenience, not a security boundary (the plugin is internal and run by its owner).
- Ticket text is redacted before the model reads it; credentials are never read, printed or stored.

## Status

Version 0.19.0. The tests and CI pass. A ticket that is already fixed or being fixed (a finished task, commits on main naming it, or open PRs in the org whose title names it) gets the confirm checklist instead of a new run: the same command red before the fix and green on it, then a verdict the evidence decides (confirmed, not fixed, unconfirmed). Bugs run as one guided checklist (`shipwright step`): each item closes only on evidence the CLI checks (a cited line, a command's exit and symptom, a pushed commit, a draft PR on that commit), items after the fix reopen when the code changes, and a fix only a person may decide stops the run (`step block --ask`, `step unblock --decision`). `/shipwright:ship` ran end to end on a real ticket (PD-132025) four times through items 1 to 9; each run's gaps are fixed. Behaviour evals (`evals/`, `python3 -m evals.run_evals`) run the skills headless on fixtures and grade what the CLI wrote: 4 of 4 passed on 2026-11-17 (about 4 minutes, $1 in all), and each grader is tested in CI to fail on an empty run. Items 1 to 15 ran end to end to a draft PR on PD-138497 (2026-11-18). Investigations and `task pr` see other people's open PRs for the ticket: a proposal must say what each one already covers, and a second PR waits for the person. A run on PD-138652 (2026-11-18) reached a draft PR; its gaps are fixed: a bug on its checklist is approved without a plan review, a plan review must match the reviewer's saved report, quoted `>` is not read as a redirect, and `stack use` says when no stack is set up. Stage 1 of the redesign (`docs/redesign-todo.md`, from the research in `docs/research/`) closes the proof holes the audit found: `task gates` fails on a red gate, the guard refuses hand or inline edits of every Shipwright record, a red run must drive real code, item 11 must rerun the very commands that went red with their files unchanged, one list of ask classes, and run telemetry (`shipwright telemetry`). Stage 2 gives each bug its own plan: `step probe` records whether a signed-in staging browser and a local stack are ready; item 3 confirms the bug in a browser on staging (`--repro`), or a run alone with a reason no screen shows it; items 4, 6, 7 and 8 run only when a recorded fact calls for them (`step need N` adds one back); and `step facts` records every data point the build needs before item 9. Stage 3a: the browser is Playwright (`playwright-cli`, a person signs in once on a persistent profile); a UI fix passes only in a browser on the local setup, and is unverified only when the CLI's own `browser ready` found it blocked; the bug's test may come after the fix, proven red on main's code with `--red-on-main`. Stage 3b: changed code must be run by a test (`task gates --tests`), failing gates are judged against main for pytest, Jest and dotnet test, item 13's review is started by the CLI (`task review-run`), failing CI on the PR head keeps item 14 open, two fix rounds at most, and the PR's evidence section shows the proof the CLI checked. A ticket closed earlier without a code change is no longer sent to the confirm checklist. Stage 4 (0.18.0, verified on the Protiviti Slack bug with `bench/run.py`, runs logged in `bench/RUNLOG.md`): before the build every bug answers a general question digest (`shipwright step questions`, `step facts --answers`), each answer citing code on main, including who reads the broken value, what the switch that shows it today turns on, and where the fix goes; item 11 refuses a fix outside that place; the CLI's reviewer checks the change against that decided design and a disputed answer goes back to the digest; the gates run as a CLI-owned job (`task gates --start`); phase 1 finds what each repo's PR title needs and a pasted report's missing key is asked for at once; `task init` runs only in the ticket's worktree; the guard follows `cd` within a command and refuses a push while the PR cannot open. Two unguided runs in a row reached the person's fix (gate on `maestroGa`) and kept it through the review. 0.19.0 (benchmarked on three more bugs, runs and learnings 24 to 46 in `bench/RUNLOG.md`, plan in `docs/reasoning-plan.md`): a model-behaviour bug is proven by replaying the real model with env files a person marks as dev keys only (`shipwright profile dev-env`), with a control run without the keys; a fix only in test code, fixtures or eval scenarios is never a decision for a person; the digest asks whether the report is valid ("not valid" ends the run with the finding) and what else is wrong, names the cited source of the wrong value, and the fix must change that source; a prompt that contradicts a decided rule is corrected, not asked; after `step facts`, `shipwright step source-check` starts a fresh reviewer that tries to prove the source and fix place wrong across every repo (one clone per repo), every place it lists gets a fix or a reason before it checks again, and what is left goes in the PR's first lines; a question that changes where the fix goes stops the run before building (`--ask clarify`); the guard checks every branch a push sends and item 13 no longer tells a run to push when no PR can open; `SHIPWRIGHT_LOCAL_ONLY` refuses every push and PR; telemetry records time, tokens and cost per item, whole refusal reasons, how the run reasoned and how it ended (`shipwright telemetry report`); the bench pins the model, stops at an item, caps time and builds its comparison table (`bench/report.py`). On the hardest case (AIDATASCI-5086) 1 of 3 runs reaches the person's fix; not yet the 2 of 3 bar. **Not shown yet:** no eval covers items 9 to 15. Not built: cross-repo verification on the combined stack, parallel delivery, creating Jira child tickets for an epic.

## More

`docs/reference.md` (commands, hooks, state, layout) · `docs/architecture.drawio` (editable diagram; open at app.diagrams.net) · `docs/design.md` · `docs/local-stack-setup.md` · `docs/research/expert-agents.md` · `managed-settings/` · `TODO.md`

Internal to Degreed's engineering; kept private.
