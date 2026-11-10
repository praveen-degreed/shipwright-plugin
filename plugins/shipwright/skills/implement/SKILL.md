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
3. **Feature:** write the acceptance test first and prove it fails: `shipwright task repro-test PATH --run "<test command>"` (it refuses a test that already passes). Skip only for changes a test cannot cover (copy, config), and say so. Small commits.
4. **Load the layer skill** for each surface (`shipwright:angular-build`, `shipwright:dotnet-build`, `shipwright:sql-build`, `shipwright:python-build`); the `test-author` agent writes the tests.
   **Use the repo's own experts and skills** (for example `angular-expert` in fe-workspace, `py-*` agents in coach-builder, the
   `dg-*` skills in Degreed). The scope hook denies edits outside the approved scope; ask the human to widen it rather than work around it.
5. **Gates:** `shipwright task gates` runs the configured commands and records their real exit codes. Do not claim a gate passed
   that the command did not. A gate that needs setup (a long `uv` or `dotnet` line, an environment) goes in a small script under the worktree's `.shipwright/` folder (the scope hook allows it), never in `/tmp` or in the repo itself.
6. **End-to-end:** a backend change gets `api-verifier` (real requests, local or staging); a UI change gets `acceptance-verifier` in a browser, then `figma-verify` when there is a design, then `ux-critic`; blocking findings come back as fix briefs. Access (environment and test user) is arranged with the human before building.
7. **Blast radius:** `shipwright:blast-radius` (what else could this break; the one safety fact proven by running code; a regression run), then `shipwright:drift-check` (does the code match the approved plan?). Record with `shipwright task blast-radius`.
8. **Review last:** run the `independent-reviewer` agent on the diff with the approved criteria; run the repo's own review skills found in its code (`repo_review_skills` in `shipwright task show`; print-only, they must not post comments or push; the repo has none: the plugin's reviewers are the review), and add the `interrogator` agent (fresh context, keeps only findings it can prove by running something) only when `shipwright task show` lists it for this route. Fix findings, then `shipwright task review --verdict findings_addressed --file <review notes>` (or `pass` when it found nothing), adding `--repo-review NAME` for the repo skill you ran (or `--repo-review none --repo-review-why TEXT` when none applied). After the PR exists, a skill listed as `after_pr` (a review by PR number) may be offered to the person; one that posts to GitHub runs only with their yes.
9. **Record what building taught** before the PR checkpoint: at most three candidate notes in `$SHIPWRIGHT_HOME/knowledge-proposed/` (format and rules in step 4c of the `investigate` skill and `knowledge/README.md`): a build, test or access fact that blocked you, a habit of this repo, or what the reviewers or the interrogator caught; or one line `no notes: <why>` in `$SHIPWRIGHT_RUN_DIR/notes.txt`. The stop gate asks once if you skip this.
10. `shipwright task done`. The Stop hook will not let the session end while an active task has unmet items.

A draft PR is opened only when the human says so, or under their standing authorization for it (`shipwright task pr --standing`; it refuses when the task is not done, so every gate, the local test of a backend change, the repo's review skills and the reviews come first); never merge, never push to a protected branch.

Test-first guardrails (adapted from PStack's `tdd`, MIT): the test encodes intended behaviour, not the current implementation; never change
a test to fit a wrong implementation or weaken an assertion without a stated reason; keep the regression test focused (no fixture churn);
prefer no new test over a bad one (one that mostly tests mocks or needs heavy infrastructure for a small fix) and use the closest executable
check instead; report the failing-before output and the passing-after run as evidence, or say why failing-before could not be shown.

Smallest complete change (ideas adapted from Ponytail, MIT, see THIRD_PARTY_NOTICES.md). Before editing, list every place the change must reach: callers, the places that build or fill the object you touch (mappers, copies, DTO builders), tests, fixtures, config, exports; grep the callers of anything you change and fix the root cause once, in the shared code. Then take the first option that fully works: skip what was not asked, reuse what the codebase already has the way its neighbours do, use the standard library or platform feature, use an installed dependency (never add a package for a few lines; versions live in Directory.Packages.props), one line a reader gets at a glance, else the minimum code. No abstraction, wrapper, option or config for later; deletion beats addition. Code you move or merge keeps its error handling and validation. Never cut validation at trust boundaries, error handling that prevents data loss, security, accessibility, or anything asked for. A shortcut with a known limit gets a one-line comment: `shortcut: <the limit>, <when to upgrade>`. The hand-off says what was skipped or not checked and any risk.

Principles: prove it works against the real artifact, not a proxy; fix the root cause, not the place the symptom shows up.
