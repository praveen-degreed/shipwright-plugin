# Shipwright redesign: to-do

Started 2026-11-18. Source: [research report](research/reports/Software%20factories%20compared.md) and [audit](research/audit-2026-11-18.md).
Goal: collect every data point before the build (phase 1), then run without a stop to a draft PR with proof that the agent cannot write (phase 2).
Rule: each item is checked (a test, or a rerun on a real ticket) before it is marked done. Write the evidence on the line.

## Stage 1: proof the agent cannot fake
- [x] `shipwright task gates` exits non-zero when a required gate fails (audit defect 1) (done 2026-11-18; tests/test_proof_holes.py::test_task_gates_exits_non_zero_when_a_required_gate_fails)
- [x] The guard protects every Shipwright state file: `checklist.json`, `state.json`, `task.json`, telemetry (defect 2) (done 2026-11-18; test_the_guard_refuses_hand_edits_of_every_shipwright_record, test_the_guard_refuses_shell_and_inline_writes_to_the_records)
- [x] Item 3 "red on main": a run outside a git checkout is not accepted as a measure of main without a reason (defect 3) (done 2026-11-18; test_a_red_run_outside_git_that_drives_nothing_is_not_a_measure_of_main, test_a_loop_that_sets_its_own_folder_is_refused)
- [x] Item 11 runs the same test as item 10, not any two passing commands (done 2026-11-18; test_item_11_must_rerun_the_commands_that_went_red, test_a_changed_test_file_is_not_the_same_loop)
- [x] One list of ask classes for the checklist and the task (defect 4) (done 2026-11-18; test_one_list_of_ask_classes_with_both_spellings)
- [x] Fixes A and B from the PD-138652 rerun have tests (cite reads origin/main before the worktree; macOS `sed -i ''`) (done 2026-11-18; test_a_cite_before_the_worktree_reads_origin_main_not_the_checkout, test_the_scope_hook_reads_macos_sed_in_place)
- [x] Run telemetry: one JSON line per event in `$SHIPWRIGHT_HOME/telemetry/events-YYYY-MM.jsonl`, written by the CLI and hooks only (done 2026-11-18; test_telemetry_records_steps_rejections_and_gates_and_summarises_them, test_session_usage_is_read_from_the_transcript, test_a_subagent_start_and_a_guard_denial_are_recorded)
- [x] Full test suite passes, version bumped, PR opened (done 2026-11-18; praveen-degreed/shipwright-plugin#78 merged, version 0.14.15)

## Testing order (decided 2026-11-18 by the person)
"unit test can happen after writing fix. real browser is the key, basically it starts with staging server test first. once fix is done it will be done in local verify and local setup"
1. Before any fix: reproduce the bug in a real browser on staging (the staging test profile; a person signs in, no password is stored). This is the red proof.
2. Write the fix, then the unit tests. The CLI still runs each new unit test against origin/main's version of the changed files, so a test that passes without the fix is refused.
3. After the fix: verify every criterion in a real browser on the local setup (local stack, or the branch served locally). This is the green proof.
4. Screenshots of both go in the PR proof section.

The person's expectation for the browser check, in their words (2026-11-18):
"1. if it bug open staging.degreed.com login and verify and confirm it exist end to end
2. Once confirmed write a fix and verify with local setup be it .NET fix or python fix or fe fix"
And: "for feature verofy it use just Localsetup" (a feature has nothing to reproduce on staging; it is verified on the local setup only).
So: a bug is confirmed end to end on https://staging.degreed.com (signed in) before any fix; every fix, in any layer (.NET, Python, frontend), is verified on the local setup (the local stack with that layer on the branch).

The steps already exist as skills: `shipwright:browser-verify` (staging reproduces the bug, the served branch checks the fix, `shipwright browser ready`), `shipwright:local-verify` (local stack), and fe-workspace's own `browser-session` and `playwright`. The redesign writes no new how-to: the CLI makes these steps required and checks their output (PD-138652 never ran `browser ready` and closed every criterion "unverified" on a sentence).

## Stage 2: phase 1, data points and a plan for each ticket
- [x] Browser repro on staging is the red proof for a UI bug (item 3 takes browser evidence: a script, the staging URL, a screenshot hash) (done 2026-11-18; --repro and the browser-first rule; tests/test_stage2_plan.py::test_item_3_takes_a_browser_reproduction_on_staging, test_a_run_alone_needs_a_reason_no_screen_shows_the_bug)
- [x] Sign-in probe at the start: a signed-in browser session on staging exists, or the run asks the person once, before any work (done 2026-11-18; `shipwright step probe`; test_a_probe_that_found_staging_blocked_lets_a_run_confirm_the_bug, test_a_ready_probe_records_the_stack_clones)
- [x] Phase 1 data points P1-P10 for bugs, one schema shared with `surface-map` and `change-proposal.md` (done 2026-11-18; `shipwright step facts`, item 9 waits for it; test_phase_1_lists_every_missing_data_point_and_item_9_waits_for_it, test_phase_1_checks_what_the_agent_names, test_phase_1_stops_on_an_undecided_person_decision. Own schema for now; sharing it with surface-map is left)
- [x] Prerequisite probe at the start (P7): sign-in, staging, dev keys, local stack, Datadog (done 2026-11-18; staging browser and local stack; dev keys and Datadog reach are not probed yet)
- [x] Test baseline on main (P8) for Jest and xUnit, not only pytest (moved to stage 3 with the gates) (done 2026-11-18; a failing Jest or dotnet gate is rerun on a copy of the base; tests/test_stage3b.py::test_failing_tests_are_read_from_jest_pytest_and_dotnet)
- [x] Datadog data point: query, environment, window, count, first seen, trace id (done 2026-11-18; `step facts --datadog` with query, env, window, count (or --datadog-none with a reason); trace id optional)
- [x] Docs this change makes stale (for example fe-workspace `kb/`) go in the same PR (done 2026-11-18; `step facts --docs REPO:PATH` checked on origin/main, or --docs-none)
- [~] `plan.json` made by the CLI: 9 gates fixed, optional steps added by trigger rules, can grow, cannot shrink (2026-11-18: the plan lives in the checklist and `step list` shows it; a separate plan.json is not built)
- [x] Bug items 4-8 become optional steps with trigger rules (done 2026-11-18; items 4, 6, 7, 8 by rule; `step need`; a refuted claim brings them back; test_a_fast_executed_red..., test_regression_words..., test_a_static_red..., test_the_plan_can_grow..., test_a_refuted_claim...)
- [ ] Rerun on one real ticket; compare cost and time from telemetry

## Stage 3: phase 2, gates and proof
- [x] Retire agent-browser; use Playwright (`npx playwright cli`), as fe-workspace `browser-session`/`playwright` and maestro-qa do. Sign-in: a person signs in once, `state-save` keeps the session, no password in the plugin. Rewrite `browser ready` in sw.py, `browser-verify`, the reproducer, acceptance-verifier, design-verifier, setup, doctor and the fe-workspace playbook. Replace the agent-browser extras: console (`console`), network (`run-code` with request events), accessibility (axe-core through `run-code`), video and trace (built in); screenshot diff only if a criterion needs it. (done 2026-11-18; browser.py on playwright-cli with a persistent profile per session; browser ready, check, login, doctor, skills and agents switched; tests/test_browser_playwright.py)
- [x] Unit tests after the fix: the CLI runs each new test against origin/main's files and refuses a test that passes there (done 2026-11-18; `step done 10 --red-on-main CMD --test PATH`; test_a_test_written_after_the_fix_is_proven_red_on_mains_code, test_a_test_that_passes_on_mains_code_is_refused)
- [x] Local browser verify is the green proof for a UI fix; "unverified" only when the CLI's own attempt failed, never on a written reason (done 2026-11-18; criteria-check: a UI pass only on localhost or the task's stack; unverified only with browser ready's own blocked result on the task; test_criteria_check_cli_rules)
- [ ] Test lock (G3): hash the red test (browser script or unit test); a later change to it is refused
- [x] Gates judged against the main baseline (G5) (done 2026-11-18; pytest by export, Jest and dotnet test on the base copy; plus `tests-for-change`: changed code must be run by a test (`task gates --tests`))
- [x] One independent reviewer started by the CLI (G6) (done 2026-11-18; `shipwright task review-run`; item 13 takes only its stamped review of the current code; test_the_cli_starts_the_reviewer..., test_item_13_takes_only...)
- [ ] Ask-class stop matches changed paths (G7) (not built in stage 3b)
- [x] Proof section in the PR body written by the CLI (red on main, green on head, tree hash, gates, reviewer, screenshots, CI, not verified) (done 2026-11-18; evidence block: how the bug was confirmed, the test red on main, green on the fix, steps left out, local browser, covering tests, gates, CI state on item 14)
- [x] Cap of 2 fix rounds applied on the bug path (done 2026-11-18; an item reopened by code changes more than twice must be blocked --ask stuck; test_after_two_fix_rounds_the_item_is_handed_over)
- [ ] Rerun on one real ticket

## Stage 4: trim
- [ ] Merge `implement` into `feature`, `test-author` into `implementer`, interrogator rule into `independent-reviewer`
- [ ] Use fe-workspace `angular-expert` and `apollo-expert` instead of `angular-nx-expert`
- [ ] Drop `ux-critic` and dead parts (check each first)
- [ ] Resolve the 14 instruction conflicts; cut repeated text
- [ ] Subagent cap in code
- [ ] The guard's inline-code rule refuses any script that names `task.json` and writes something, even a test file (2026-11-18: it blocked an edit of tests/test_sw.py); match the written path, not the whole script
- [ ] Old base copies (`$SHIPWRIGHT_HOME/base-copies`, made by `--red-on-main`) are cleaned with their worktree

## Stage 5: knowledge and observability
- [ ] G9 handoff closes only with notes that pass `knowledge check`, or a reason
- [ ] `shipwright knowledge review` queue
- [ ] After merge, `shipwright outcome` proposes notes and reruns the Datadog query
- [ ] Stale-note check against main

## Later
- [ ] Ablation reruns: past tickets with one step off, before a step is retired
- [ ] Bake-off against dg-loop
