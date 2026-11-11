---
name: implement
description: Implement an approved plan in a git worktree cut from the latest main with a failing test first for bugs, the repo's own experts, and recorded gates. Use after the plan is approved, or when the user says implement or fix it.
---

# Implement

Precondition: `shipwright task show` reports approved criteria (until then the hooks refuse edits). If not, go back to the plan skill.

1. **Worktree:** one per task, always from the latest main: `git fetch origin`, then `git worktree add -b <branch> <path> origin/main`; never work on `main` or in the person's own checkout.
2. **Failing test first.** Bug: the test that shows it, failing for the reason in the triage report. Feature: the acceptance test. Run it, see it fail, then `shipwright task repro-test PATH --run "<test command>"` (it refuses a test that already passes). A bug test that passes before the fix means the diagnosis is wrong: stop and return to triage. Skip only for what a test cannot cover (copy, config) and say so.
3. **Build:** use the repo's own skills and agents the brief names (found with `shipwright capabilities --local`); the `test-author` agent writes tests. The scope hook denies edits outside the approved scope; ask the human to widen it, do not work around it.
4. **Gates:** `shipwright task gates` records real exit codes; never claim a gate the command did not pass. A gate needing setup goes in a small script under the worktree's `.shipwright/` folder, not `/tmp` or the repo.
5. **End-to-end:** backend: `api-verifier` (real requests, on the local stack); UI: `acceptance-verifier` in a browser, then `figma-verify` when there is a design, then `ux-critic`. Blocking findings come back as fix briefs. Access is arranged with the human before building.
6. **Blast radius:** `shipwright:blast-radius`, then `shipwright:drift-check`; record with `shipwright task blast-radius`.
7. **Open the PR, then review it as the repo does.** Once the gates and the local check pass, open a draft PR: `shipwright task pr --title "KEY: ..."` (it pushes the branch and opens a draft; the title starts with the ticket key and follows the repo's PR template). Then review the PR with the repo's own review skills, as they are on main (this worktree is cut from main): `repo_review_skills` in `shipwright task show` lists them (`shipwright review-skills`), for example `dg-pr-review` in Degreed, `fe-review` in fe-workspace, and for a Maestro change the Maestro-specific ones (`dg-maestro-review`, `maestro-reviewer`). Run them in analysis-only mode: print the findings, post nothing to the PR. Fix every valid finding (challenge a finding against the code before acting on it; drop the ones that do not hold), commit, push to the same branch, and run the review once more. Record it: `shipwright task review --verdict findings_addressed|pass --file <review notes> --repo-review NAME`, then refresh the PR evidence with `shipwright task pr-update --push`. `interrogator` runs only when `shipwright task show` lists it for this route.
8. **Record what building taught:** at most three candidate notes in `$SHIPWRIGHT_HOME/knowledge-proposed/` (format: step 4c of `investigate`, `knowledge/README.md`) or one line `no notes: <why>` in `$SHIPWRIGHT_RUN_DIR/notes.txt`.
9. `shipwright task done`. The Stop hook will not end the session while an active task has unmet items.

The run is done when the PR is open as a draft, the repo's review is run and its findings are fixed and pushed. Marking the PR ready, merging and approving as the author stay with the person; never merge, never push to a protected branch.

**Tests:** encode intended behaviour, not the current code; never change a test to fit a wrong implementation or weaken an assertion without a stated reason; prefer no new test over one that mostly tests mocks. Report the failing-before and passing-after output, or say why failing-before could not be shown.

**Smallest complete change**: before editing, list every place the change must reach (callers, the code that builds or fills the object, tests, config) and fix the root cause once, in shared code. Then take the first option that fully works: skip what was not asked, reuse what neighbours do, use the platform or an installed dependency (never add a package for a few lines; versions live in Directory.Packages.props), else the minimum code. No abstraction or config for later. Never cut validation at trust boundaries, error handling that prevents data loss, security or accessibility. A shortcut with a known limit gets `shortcut: <the limit>, <when to upgrade>`. The hand-off says what was skipped or not checked.
