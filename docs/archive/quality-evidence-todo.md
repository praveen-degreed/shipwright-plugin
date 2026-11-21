> Archived 2026-11-21: history, not current.

# TODO: Evidence of quality

Status: proposed. Baseline: Shipwright 0.13.2 (`d4e534b`, the locally recorded `origin/main` when this plan was written). Implement from a fresh worktree based on the current `origin/main`; check for newer changes first.

## Goal

Make a delivery's verification and review evidence inspectable, honest about gaps, and tied to the actual code checked. Follow this with a small repeatable evaluation of factory behavior.

## Delivery evidence

- [ ] **Q1 — Define the evidence contract.** Inventory the existing task state, gate results, review records, acceptance checks and PR evidence. Define a backward-compatible record with the criterion or check, outcome (`pass`, `fail`, `unverified`, `stale` or `not run`), command or review artifact where applicable, reason for gaps, timestamp, and identity of the code checked. Specify which existing fields remain authoritative and how older tasks are handled.
  - Done when: the contract distinguishes recorded claims from tool-produced results and can represent every existing workflow without silently converting missing evidence into a pass.
- [ ] **Q2 — Fingerprint the work checked.** Design and implement a deterministic worktree fingerprint covering tracked modifications, staged changes, deletions, renames and relevant untracked files, while excluding Shipwright's own generated state and evidence. Define treatment of ignored files, submodules and generated inputs; fail explicitly when the fingerprint cannot be computed. Avoid making ordinary commits or evidence writes invalidate unchanged content.
  - Done when: the same effective code produces the same fingerprint, meaningful edits change it, and limitations are documented.
- [ ] **Q3 — Bind gate results to code.** Record the fingerprint for gate runs; detect changes during a run. Mark results stale if the current code differs, and require the appropriate checks again before reporting them as current. Record skipped checks as skipped, with a reason, rather than implying they ran.
  - Done when: a passing check followed by an edit cannot appear as a current pass; unchanged code retains valid results.
- [ ] **Q4 — Bind review evidence to code.** Require a review artifact or an explicit, honest indication that the review did not complete; record the fingerprint and verdict. Detect changes after review and require another review when the relevant code changes. Decide how existing repo-review waivers are represented without implying a review occurred.
  - Done when: a missing or interrupted review cannot be recorded as a clean completed review, and changes after review make that evidence stale. An artifact alone must not be described as proof of reviewer independence.
- [ ] **Q5 — Report evidence in status and PR.** Render current, failed, stale, skipped, unverified and missing checks distinctly, including reasons and the code identity. Refresh the PR evidence after fixes; clearly state what remains unverified. Preserve the repo's existing PR template.
  - Done when: a reviewer can determine what was checked on the final code without reading agent logs, and a stale result is never presented as current.
- [ ] **Q6 — Add meaningful tests.** Cover staged, unstaged, deleted and untracked changes; unchanged content after commit; generated state excluded from fingerprints; an edit during a gate; incomplete review output; stale evidence after a review fix; old task records; and fingerprint failures. Test the existing draft-PR-before-repo-review flow and subsequent update.
  - Done when: targeted tests and the full plugin suite pass, and the tests exercise observable behavior rather than only internal helpers.
- [ ] **Q7 — Document the trust boundary.** Update the reference and workflow instructions to explain evidence, stale results, older tasks and recovery. Task state remains agent-writable unless a separate access boundary is implemented; fingerprints and recorded artifacts detect ordinary drift, not deliberate tampering or proof of independent review.
  - Done when: user-facing claims match what the code enforces and the limits are explicit.

## Factory evaluation follow-up

- [ ] **Q8 — Prepare a small frozen evaluation set.** Choose representative past bug and feature tasks with fixed starting revisions and independently specified expected outcomes. Include a clean control, a seeded review defect, missing or incomplete reviewer output, stale checks after a code edit, and a task with an unverified browser or API check. Record data-handling constraints before including ticket material.
- [ ] **Q9 — Run and grade the workflow.** Provide a repeatable command or documented procedure to run cases in isolated worktrees and record correctness, criteria met, evidence accuracy, human interventions, time and available cost data. Grade outcomes independently of the implementing agent.
- [ ] **Q10 — Add interruption cases.** Simulate a partial agent response, transient failure, stopped session and an ambiguous PR-creation result. Record actual behavior and add recovery work based on what the tests expose. This item evaluates recovery; implementing a full retry and resume engine is a separate workstream.

## Scope and dependencies

- Q1 precedes Q2–Q5. Q2 precedes Q3 and Q4; Q5 consumes their results. Q6 and Q7 accompany implementation.
- Q8–Q10 follow the delivery-evidence work and should reuse the existing evaluation-harness design if it is still applicable.
- Do not introduce automatic merging or deployment. Do not claim sandboxing, tamper resistance or independent review solely because a record or fingerprint exists.
- Keep the existing untracked `TASKS.md` and `docs/bake-off.md` intact; reconcile this list with the current task list when implementation begins.
