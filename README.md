# Shipwright

A Claude Code plugin that takes a Jira bug, story or epic to a reviewed **draft PR** across Degreed's repos (`fe-workspace`, `Degreed`, `degreed-coach-builder`, `degreed-assistant`). It finds answers in the code instead of asking, asks you only the few decisions that are yours, and builds in a worktree cut from the latest `main`. It builds on Claude Code and the repos' own skills and agents; it does not replace them.

## Architecture

```mermaid
flowchart TB
  T([Ticket key or request]) --> S
  subgraph P [Shipwright plugin, one Claude Code session]
    S[Skills<br/>ship, bug, feature, triage, plan, implement] --> C[Chief agent<br/>coordinates and verifies]
    C --> W[Workers<br/>repo experts, test-author]
    C --> K[Independent checkers<br/>reviewers, verifiers]
    C --> H[Code that enforces the rules<br/>task state, guard, scope, gates, redaction]
    W --> H
    K --> H
  end
  H --> J[(Jira<br/>read only)]
  H --> R[(Four repos<br/>worktree per task)]
  H --> D[(Datadog<br/>read only)]
  H --> G[(GitHub<br/>draft PR, never merge)]
```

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

In a session: `/shipwright:ship KEY`. Check the machine with `shipwright doctor`. Needs Python 3.9+, the Jira CLI (logged in, `JIRA_API_TOKEN`), `gh` (logged in); for browser checks `agent-browser`; for the local stack docker or colima, `pwsh`, `az`.

## Safety

- Never merges, deploys, marks ready, pushes to a protected branch or touches production. No Jira, Confluence or Slack writes.
- The `guard` hook stops honest mistakes and common bypass shapes. It is a convenience, not a security boundary (the plugin is internal and run by its owner).
- Ticket text is redacted before the model reads it; credentials are never read, printed or stored.

## Status

Version 0.11.0. The tests and CI pass. **Not shown by tests:** nothing since 0.9.1 has run on a real ticket, and there are no behaviour evals for the skill text. Not built: cross-repo verification on the combined stack, parallel delivery, creating Jira child tickets for an epic.

## More

`docs/reference.md` (commands, hooks, state, layout) · `docs/architecture.drawio` (editable diagram; open at app.diagrams.net) · `docs/design.md` · `docs/local-stack-setup.md` · `docs/research/` · `managed-settings/` · `TODO.md`

Internal to Degreed's engineering; kept private.
