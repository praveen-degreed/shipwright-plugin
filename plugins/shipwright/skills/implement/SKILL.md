---
name: implement
description: Implement an approved plan in an isolated worktree with a failing test first for bugs, the repo's own experts, and recorded gates. Use after the plan is approved, or when the user says implement or fix it.
---

# Implement

Precondition: `shipwright task show` reports approved criteria (until then the hooks refuse edits). If not, go back to the plan skill.

1. **Worktree:** one per task, from the repo's base commit (`git worktree add`), never on `main`.
2. **Bug: failing test first.** Write the test that shows the bug, run it, see it fail for the reason in the triage report, then
   `shipwright task repro-test PATH`. Only then change production code. If the test passes before the fix, the diagnosis is
   wrong: stop and return to triage.
3. **Feature:** tests alongside the code, small commits.
4. **Use the repo's own experts and skills** (for example `angular-expert` in fe-workspace, `py-*` agents in coach-builder, the
   `dg-*` skills in Degreed). The scope hook denies edits outside the approved scope; ask the human to widen it rather than work around it.
5. **Gates:** `shipwright task gates` runs the configured commands and records their real exit codes. Do not claim a gate passed
   that the command did not.
6. **Review:** run the `independent-reviewer` agent on the diff with the approved criteria. Fix findings, then
   `shipwright task review --verdict findings_addressed --file <review notes>` (or `pass` when it found nothing).
7. `shipwright task done`. The Stop hook will not let the session end while an active task has unmet items.

A draft PR is opened only when the human says so; never merge, never push to a protected branch.
