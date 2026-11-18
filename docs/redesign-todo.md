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
- [ ] Full test suite passes, version bumped, PR opened

## Stage 2: phase 1, data points and a plan for each ticket
- [ ] Phase 1 data points P1-P10 for bugs, one schema shared with `surface-map` and `change-proposal.md`
- [ ] Prerequisite probe at the start (P7): sign-in, staging, dev keys, local stack, Datadog
- [ ] Test baseline on main (P8) for Jest and xUnit, not only pytest
- [ ] Datadog data point: query, environment, window, count, first seen, trace id
- [ ] Docs this change makes stale (for example fe-workspace `kb/`) go in the same PR
- [ ] `plan.json` made by the CLI: 9 gates fixed, optional steps added by trigger rules, can grow, cannot shrink
- [ ] Bug items 4-8 become optional steps with trigger rules
- [ ] Rerun on one real ticket; compare cost and time from telemetry

## Stage 3: phase 2, gates and proof
- [ ] Test lock (G3): hash the red test; a later change to it is refused
- [ ] Gates judged against the main baseline (G5)
- [ ] One independent reviewer started by the CLI (G6)
- [ ] Ask-class stop matches changed paths (G7)
- [ ] Proof section in the PR body written by the CLI (red on main, green on head, tree hash, gates, reviewer, screenshots, CI, not verified)
- [ ] Cap of 2 fix rounds applied on the bug path
- [ ] Rerun on one real ticket

## Stage 4: trim
- [ ] Merge `implement` into `feature`, `test-author` into `implementer`, interrogator rule into `independent-reviewer`
- [ ] Use fe-workspace `angular-expert` and `apollo-expert` instead of `angular-nx-expert`
- [ ] Drop `ux-critic` and dead parts (check each first)
- [ ] Resolve the 14 instruction conflicts; cut repeated text
- [ ] Subagent cap in code

## Stage 5: knowledge and observability
- [ ] G9 handoff closes only with notes that pass `knowledge check`, or a reason
- [ ] `shipwright knowledge review` queue
- [ ] After merge, `shipwright outcome` proposes notes and reruns the Datadog query
- [ ] Stale-note check against main

## Later
- [ ] Ablation reruns: past tickets with one step off, before a step is retired
- [ ] Bake-off against dg-loop
