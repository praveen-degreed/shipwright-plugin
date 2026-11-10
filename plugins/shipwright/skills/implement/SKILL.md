---
name: implement
description: Implement an approved plan in an isolated worktree with a failing test first for bugs, the repo's own experts, and recorded gates. Use after the plan is approved, or when the user says implement or fix it.
---

# Implement

Precondition: `shipwright task show` reports approved criteria (until then the hooks refuse edits). If not, go back to the plan skill.

1. **Worktree:** one per task, from the repo's base commit (`git worktree add`), never on `main`.
2. **Failing test first.** Bug: the test that shows it, failing for the reason in the triage report. Feature: the acceptance test. Run it, see it fail, then `shipwright task repro-test PATH --run "<test command>"` (it refuses a test that already passes). A bug test that passes before the fix means the diagnosis is wrong: stop and return to triage. Skip only for what a test cannot cover (copy, config) and say so.
3. **Build:** load the layer skill per surface (`shipwright:angular-build`, `shipwright:dotnet-build`, `shipwright:sql-build`, `shipwright:python-build`); the `test-author` agent writes tests. Use the repo's own experts and skills (`angular-expert`, `py-*` agents, `dg-*` skills). The scope hook denies edits outside the approved scope; ask the human to widen it, do not work around it.
4. **Gates:** `shipwright task gates` records real exit codes; never claim a gate the command did not pass. A gate needing setup goes in a small script under the worktree's `.shipwright/` folder, not `/tmp` or the repo.
5. **End-to-end:** backend: `api-verifier` (real requests, on the local stack); UI: `acceptance-verifier` in a browser, then `figma-verify` when there is a design, then `ux-critic`. Blocking findings come back as fix briefs. Access is arranged with the human before building.
6. **Blast radius:** `shipwright:blast-radius`, then `shipwright:drift-check`; record with `shipwright task blast-radius`.
7. **Review last:** `independent-reviewer` on the diff with the approved criteria; the repo's own review skills (`repo_review_skills` in `shipwright task show`; print-only, no comments or pushes); `interrogator` only when `shipwright task show` lists it for this route. Fix findings, then `shipwright task review --verdict findings_addressed|pass --file <notes>` with `--repo-review NAME` (or `none --repo-review-why TEXT`). After the PR exists, an `after_pr` skill that posts to GitHub runs only with the person's yes.
8. **Record what building taught:** at most three candidate notes in `$SHIPWRIGHT_HOME/knowledge-proposed/` (format: step 4c of `investigate`, `knowledge/README.md`) or one line `no notes: <why>` in `$SHIPWRIGHT_RUN_DIR/notes.txt`.
9. `shipwright task done`. The Stop hook will not end the session while an active task has unmet items.

A draft PR is opened only when the human says so, or under their standing authorization (`shipwright task pr --standing`; it refuses until the task is done). Never merge, never push to a protected branch.

**Tests:** encode intended behaviour, not the current code; never change a test to fit a wrong implementation or weaken an assertion without a stated reason; prefer no new test over one that mostly tests mocks. Report the failing-before and passing-after output, or say why failing-before could not be shown.

**Smallest complete change** (ideas adapted from Ponytail, MIT, see THIRD_PARTY_NOTICES.md): before editing, list every place the change must reach (callers, the code that builds or fills the object, tests, config) and fix the root cause once, in shared code. Then take the first option that fully works: skip what was not asked, reuse what neighbours do, use the platform or an installed dependency (never add a package for a few lines; versions live in Directory.Packages.props), else the minimum code. No abstraction or config for later. Never cut validation at trust boundaries, error handling that prevents data loss, security or accessibility. A shortcut with a known limit gets `shortcut: <the limit>, <when to upgrade>`. The hand-off says what was skipped or not checked.
