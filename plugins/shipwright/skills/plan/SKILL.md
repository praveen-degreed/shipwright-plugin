---
name: plan
description: Turn a ticket (or an approved triage report) into a plan the human can approve with nothing left to decide. Use before implementing any feature or non-trivial bug fix, or when the user says plan, design, or how should we do this.
---

# Plan

Before showing the plan, check it against `standards.md` in this folder (Alternatives Rule, Zero-Decision Rule, zoom-out check).

Inputs: the ticket; the surface map (`shipwright:surface-map`, the plan's scope comes from its surfaces); for a bug the accepted triage report (`$SHIPWRIGHT_HOME/triage/<key>/triage.md`); for a new idea the research report (`shipwright:research`); a routine feature needs no research.

0. **Only change code that is alive.** Before a file goes into the scope, the investigation's `liveness` (or your own check: callers, route, screen, flag, traffic) must say it is used. Legacy or unreachable code stays out of the change and becomes a follow-up unless the person says otherwise.
1. **Zoom out first, cheaply.** Read the repo's CLAUDE.md and only the files and direct callers the change touches (grep, not a repo sweep). Name the user-visible goal, the other callers/consumers of what you will touch, every place that builds or fills the objects involved (mappers, copies, DTO builders, fixtures, config), and what must not change.
2. **Alternatives Rule (features).** Give two or three real approaches with the trade-off of each and your recommendation; the first candidate is always "skip it or reuse what exists", and say why it is or is not enough.
   A small bug fix with an accepted triage report skips this: the fix direction in the report is the plan.
3a. **Defaults, not questions.** Every choice with a sensible default (release timing, an optional extra, how to hand the work over) is decided in the plan and listed under "Defaults I chose"; do not ask it. List a question as **blocking** only when the code cannot answer it and a wrong answer is costly: a product, privacy, authorization or data rule, or missing evidence. State the count: `Blocking questions: N`.
3. **Zero-Decision Rule.** Before showing the plan, resolve every open choice from the code or the repo's own rules. What the
   code cannot answer goes to the human as one batched list of questions. The plan you present has no "or we could" left in it.
4. **Plan content:** files/areas in scope (becomes the scope hook's globs), the tests that will prove it (for a bug, the failing
   test comes first), risks, and the exact acceptance criteria as numbered, checkable lines (`AC1: ...`), one observable each; for a UI change each one must be something a person can see in a browser.
4a. **Repo experts, a line the plan must have.** Who writes and reviews the change, in this order: (1) the repo's own agent that fits (`shipwright capabilities --repos NAME --local --match KEY`, and `shipwright playbook show`: in fe-workspace `angular-expert` writes Angular and its specs, `apollo-expert` plans and reviews Apollo components; the repo's `lifecycle.md` delegates implementation to them), with the repo's own skills for the surface and the rule files to read (for example `kb/repo-instructions/standards/angular.md`, a nested `CLAUDE.md`, `.claude/rules/*.md`); (2) where the repo has no agent of its own, Shipwright's stack expert: `shipwright:angular-nx-expert` (Angular 22 and Nx), `shipwright:dotnet-expert` (the .NET monolith), `shipwright:fastapi-expert` (the Python services); they ground themselves in that repo's `CLAUDE.md` and standards at run time, so they write what the repo does, not generic code; (3) `shipwright:implementer` only for work no stack expert covers (config, docs, scripts). Write it as `Repo experts: <names> (skills: ...; rules: ...)` or `Repo experts: none fit: <why>`; `shipwright task plan-review` refuses a plan without it.
5. **The task already exists** (the ship skill or the chief started it). Check with `shipwright task show`; never run `shipwright task init` again, it overwrites the recorded triage, surfaces and route. If there is no task, stop and use `shipwright:ship`. Until the criteria are approved the scope hook refuses every file edit, which is the plan phase.
   **Plan review:** write the plan to a file, spawn the `plan-reviewer` agent (fresh context), fix its blocking findings, then `shipwright task plan-review --file PLAN.md --verdict pass|findings_addressed`. `task approve` is refused without it, so do it before showing the plan to the human.
6. **Record the plan and go on.** Run `shipwright task approve --criteria "AC1: ..." --scope GLOB...` once the plan-reviewer has passed it. There is no approval step and no question here: every question was asked at triage. Where the plan needs an assumption, make the simplest one that fits the repo's pattern and record it, to go in the PR body. Then run

The repo's own `CLAUDE.md`, skills and reviewers win over anything here, except the hard rules (never merge, deploy or push to a protected branch, no writes to Jira, Confluence or Slack, approvals only in a named human's own words).
