---
name: plan
description: Turn a ticket (or an approved triage report) into a plan the human can approve with nothing left to decide. Use before implementing any feature or non-trivial bug fix, or when the user says plan, design, or how should we do this.
---

# Plan

Before showing the plan, check it against `standards.md` in this folder (Alternatives Rule, Zero-Decision Rule, zoom-out check; adapted from EGM, see THIRD_PARTY_NOTICES.md).

Inputs: the ticket; the surface map (`shipwright:surface-map`, the plan's scope comes from its surfaces); for a bug the accepted triage report (`~/.shipwright/triage/<key>/triage.md`); for a new idea the research report (`shipwright:research`); a routine feature needs no research.

1. **Zoom out first, cheaply.** Read the repo's CLAUDE.md and only the files and direct callers the change touches (grep, not a repo sweep). Name the user-visible goal, the other callers/consumers of what you will touch, every place that builds or fills the objects involved (mappers, copies, DTO builders, fixtures, config), and what must not change.
2. **Alternatives Rule (features).** Start from the research report's candidates and its recommendation; give two or three real approaches with the trade-off of each and your recommendation; the first candidate is always "skip it or reuse what exists", and say why it is or is not enough.
   A small bug fix with an accepted triage report skips this: the fix direction in the report is the plan.
3. **Zero-Decision Rule.** Before showing the plan, resolve every open choice from the code or the repo's own rules. What the
   code cannot answer goes to the human as one batched list of questions. The plan you present has no "or we could" left in it.
4. **Plan content:** files/areas in scope (becomes the scope hook's globs), the tests that will prove it (for a bug, the failing
   test comes first), risks, and the exact acceptance criteria as numbered, checkable lines (`AC1: ...`), one observable each; for a UI change each one must be something a person can see in a browser.
5. **The task already exists** (the ship skill, the chief or the research skill started it). Check with `shipwright task show`; never run `shipwright task init` again, it overwrites the recorded triage, research, surfaces and route. If there is no task, stop and use `shipwright:ship`. Until the criteria are approved the scope hook refuses every file edit, which is the plan phase.
   **Plan review:** write the plan to a file, spawn the `plan-reviewer` agent (fresh context), fix its blocking findings, then `shipwright task plan-review --file PLAN.md --verdict pass|findings_addressed`. `task approve` is refused without it, so do it before showing the plan to the human.
6. **Stop for approval.** The human approves the criteria in their own words. Then run
   `shipwright task approve --by <their name> --criteria "<their words>" --scope GLOB...` (the scope is the files from step 4).
   Never approve on their behalf; if they changed the criteria, record their version.

The repo's own `CLAUDE.md`, skills and reviewers win over anything here, except the hard rules (never merge, deploy or push to a protected branch, no writes to Jira, Confluence or Slack, approvals only in a named human's own words).
