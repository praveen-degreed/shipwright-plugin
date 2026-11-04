---
name: plan
description: Turn a ticket (or an approved triage report) into a plan the human can approve with nothing left to decide. Use before implementing any feature or non-trivial bug fix, or when the user says plan, design, or how should we do this.
---

# Plan

Inputs: the ticket, and for a bug the accepted triage report (`~/.shipwright/triage/<key>/triage.md`).

1. **Zoom out first.** Name the user-visible goal, the other callers/consumers of what you will touch, and what must not change.
2. **Alternatives Rule (features).** Give two or three real approaches with the trade-off of each and your recommendation.
   A small bug fix with an accepted triage report skips this: the fix direction in the report is the plan.
3. **Zero-Decision Rule.** Before showing the plan, resolve every open choice from the code or the repo's own rules. What the
   code cannot answer goes to the human as one batched list of questions. The plan you present has no "or we could" left in it.
4. **Plan content:** files/areas in scope (becomes the scope hook's globs), the tests that will prove it (for a bug, the failing
   test comes first), risks, and the exact acceptance criteria as checkable sentences.
5. **Stop for approval.** The human approves the criteria in their own words. Only then run
   `shipwright task init KEY --kind bug|feature --scope GLOB... --gate name=command...` in the worktree, and
   `shipwright task approve --by <their name> --criteria "<their words>"`. Never approve on their behalf; if they changed
   the criteria, record their version.

The repo's own `CLAUDE.md`, skills and reviewers win over anything here.
