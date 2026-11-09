---
name: plan
description: Turn a ticket (or an approved triage report) into a plan the human can approve with nothing left to decide. Use before implementing any feature or non-trivial bug fix, or when the user says plan, design, or how should we do this.
---

# Plan

Before showing the plan, check it against `standards.md` in this folder (Alternatives Rule, Zero-Decision Rule, zoom-out check; adapted from EGM, see THIRD_PARTY_NOTICES.md).

Inputs: the ticket; for a bug the accepted triage report (`~/.shipwright/triage/<key>/triage.md`); for a new idea the research report (`shipwright:research`); a routine feature needs neither.

1. **Zoom out first, cheaply.** Read the repo's CLAUDE.md and only the files and direct callers the change touches (grep, not a repo sweep). Name the user-visible goal, the other callers/consumers of what you will touch, every place that builds or fills the objects involved (mappers, copies, DTO builders, fixtures, config), and what must not change.
2. **Alternatives Rule (features).** Start from the research report's candidates and its recommendation; give two or three real approaches with the trade-off of each and your recommendation; the first candidate is always "skip it or reuse what exists", and say why it is or is not enough.
   A small bug fix with an accepted triage report skips this: the fix direction in the report is the plan.
3. **Zero-Decision Rule.** Before showing the plan, resolve every open choice from the code or the repo's own rules. What the
   code cannot answer goes to the human as one batched list of questions. The plan you present has no "or we could" left in it.
4. **Plan content:** files/areas in scope (becomes the scope hook's globs), the tests that will prove it (for a bug, the failing
   test comes first), risks, and the exact acceptance criteria as numbered, checkable lines (`AC1: ...`), one observable each; for a UI change each one must be something a person can see in a browser.
5. **Start the task before planning:** in the worktree run `shipwright task init KEY --kind bug|feature --gate name=command...`
   (the repo's playbook sets the verification mode: `ui` for fe-workspace, `api` for the backend repos; override with `--verify ui|api|full-stack|none`). Until the criteria are approved the scope hook refuses every file edit, which is the plan phase.
6. **Stop for approval.** The human approves the criteria in their own words. Then run
   `shipwright task approve --by <their name> --criteria "<their words>" --scope GLOB...` (the scope is the files from step 4).
   Never approve on their behalf; if they changed the criteria, record their version.

The repo's own `CLAUDE.md`, skills and reviewers win over anything here.
