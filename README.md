# Shipwright

A Claude Code plugin that takes a Jira bug, story or epic to complete, reviewed **draft PRs** across Degreed's repos (`fe-workspace`, `Degreed`, `degreed-coach-builder`, `degreed-assistant`). It builds on Claude Code and the repos' own skills and agents; it does not replace them.

## How a ticket flows

1. **Triage** reads the ticket and every repo it touches for the details. What the code, its history, the ticket and the repo standards can answer is not asked.
2. **One question round.** Everything still open is asked once, before any work begins (bugs too), with a default for each (`shipwright ask open`). Nothing is asked after that.
3. **The whole journey, without stopping:** plan -> plan review -> split into per-repo items (frontend, .NET, Python), landing per repo as stacked PRs or one whole PR -> build each item test first -> verify it on the local stack with the verifier agents before the next item starts -> repeat until the whole ticket is complete, then check it end to end.

A bug follows its own checklist (`shipwright step`): reproduce, find and recheck the cause, then the question round at item 9, then the fix, gates, review and a draft PR. The end is full completion, not a list of blocked items; only a build that fails after every attempt, or an access that cannot be had, stops an item.

The one entry point is `/shipwright:ship KEY`. The flow is written in `plugins/shipwright/skills/ship/SKILL.md`.

## Install and use

```
claude plugin marketplace add praveen-degreed/shipwright-plugin
claude plugin install shipwright@degreed-harness
claude plugin update shipwright@degreed-harness     # then restart Claude Code
```

First time on a machine: `/shipwright:setup`, or `shipwright doctor`. Needs Python 3.9+, the Jira CLI (logged in, `JIRA_API_TOKEN`), `gh` (logged in); for browser checks Playwright's `playwright-cli`; for the local stack docker or colima, `pwsh`, `az` (`docs/local-stack-setup.md`).

## Parts

- **Skills** are the steps (`ship` is the entry; `bug` and `feature` are the workflows; the rest are internal steps they call). **Agents** do the work in fresh contexts: workers write code, checkers review and verify.
- **Code** (`plugins/shipwright/scripts`) holds the state and the rules so they do not depend on the model remembering them: the checklist, the question batch, the breakdown items, gates from the repo playbook, redaction of ticket text, edits kept inside the approved scope.
- **Hooks** guard irreversible actions, keep edits in scope, and hold the session until the work is complete.

## Safety

- Never merges, deploys, marks ready, pushes to a protected branch or touches production. No Jira, Confluence or Slack writes.
- Verification runs on the local stack or the served branch, never staging (staging only reproduces a bug before the fix).
- The `guard` hook stops honest mistakes and common bypass shapes. It is a convenience, not a security boundary.
- Ticket text is redacted before the model reads it; credentials are never read, printed or stored.

## Status

Version 0.20.2: the one-question-round flow (see `CHANGELOG.md`). The tests and CI pass on Python 3.9 and 3.12. Benchmark runs on real tickets are logged in `bench/RUNLOG.md`.

## More

`docs/reference.md` (commands, hooks, state, layout) · `docs/design.md` · `docs/local-stack-setup.md` · `docs/reasoning-plan.md` · `CHANGELOG.md` · `docs/archive/` (old plans and logs) · `managed-settings/`

Internal to Degreed's engineering; kept private.
