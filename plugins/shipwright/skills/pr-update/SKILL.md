---
name: pr-update
description: Refresh the evidence in an existing PR after fixes (criteria results, gates, blast radius, design match, reviews) bound to the current commit, then stop. Use after the verify and fix loop, when the human has a PR open for the branch.
---

# PR update

Adapted pattern from the PR-update research (see docs/research-layers.md): `gh` only, an idempotent evidence block, never merge.

1. Preconditions: the task has no open items (`shipwright task show`), the PR already exists for this branch (`shipwright task pr` opened it, only when the human asked), and the human asked for the update.
2. `shipwright task pr-update --by <their name> [--push]`:
   - rebuilds the evidence block from recorded facts only (approved criteria, per-criterion results with environment and evidence, gate exit codes, blast-radius level and whether it is unproven, design match, review verdicts);
   - replaces the previous `shipwright:evidence` block in place, so a rerun never duplicates it, and leaves the human's text untouched;
   - pushes the branch only with `--push` (never forced, never a protected branch);
   - never marks the PR ready, never merges, never approves, never changes draft state. The guard hook blocks those commands.
3. Stop. Report the PR link, what changed in the evidence, any UNPROVEN blast-radius fact, and what was not verified. Merging stays with the human.
