# Shipwright: design

Shipwright is a Claude Code plugin plus a thin driver. It takes a ticket (an epic, story, task or bug; one repo or several) to reviewed draft PRs with evidence. The model does the thinking; hooks and
code enforce the order; a human decides at every checkpoint. Nothing is merged, deployed or pushed to a protected branch, and a PR is a draft a human asks for.

Diagram: `docs/architecture.html`. Research behind the choices: `docs/research/layers.md`. A recorded end-to-end simulation: `docs/e2e-simulation-2026-11-05.md`. Open work: `TODO.md`.

## Principles
1. **Layer, don't replace.** Each repo's own CLAUDE.md, skills, agents and reviewers win. Per-repo *playbooks* (gates, experts, rules, conformance checks, each cited to a file and line) point at them.
2. **Rules live in hooks and code, not prompts.** A prompt can be ignored; a blocking hook cannot (when the plugin is force-enabled).
3. **Humans decide the human things:** criteria, risk tier, access, answers, the PR. Their words are recorded with their name; the tools refuse to record an approval without a named person.
4. **Verify against the real thing.** Gates record real exit codes. A criterion passes only with evidence from a real request or a real browser. A checker verifies citations on disk.
5. **Fresh eyes.** Reviewers and verifiers run in a fresh context and never grade their own work.

## Parts
| Part | What it is |
|---|---|
| Hooks | `guard` (secrets, force push, protected-branch push, merge/ready/approve/close/auto-merge by CLI or API, publish, destructive deletes), `scope` (no edits in the wrong phase or outside the approved files), `finish gate` (cannot stop with open items), phase hints (SessionStart, every prompt, after each `task` command) |
| `shipwright` CLI | `scripts/sw.py` (stdlib, Python 3.9+): ticket intake and routing, `task` state and gates, report and pack checkers, `playbook`, `conform`, `design-compare`, `epic`, `delivery`, `lesson`, `checkpoint` |
| Skills | `ship`, `triage`, `research`, `understand`, `surface-map`, `plan`, `implement`, `angular-build`, `dotnet-build`, `sql-build`, `python-build`, `blast-radius`, `drift-check`, `figma-verify`, `pr-update` |
| Agents | `chief` (coordinates and verifies, never implements); `rca`, `claim-verifier`, `reproducer`; `researcher`; `repo-mapper`, `plan-reviewer`; `implementer`, `test-author`; `api-verifier`, `acceptance-verifier`, `design-verifier`, `ux-critic`; `independent-reviewer`, `interrogator` |
| Playbooks | `plugins/shipwright/playbooks/<repo>.json` for fe-workspace, Degreed, degreed-coach-builder, degreed-assistant |
| Driver | `plugins/shipwright/driver/swdriver.py` (command `shipwright-driver`) runs the chief headless with limits, stops at checkpoints, resumes with a named human's verbatim answer; `slack_bridge.py` and `jira_listener.py` start runs and relay checkpoints and answers (fail closed without approvers) |
| State | `.shipwright/task.json` per worktree; `~/.shipwright/` for triage, research, packs, surfaces, epics, runs, lessons |

## Workflow
The route comes from the ticket type (`shipwright triage start KEY`): a **bug** is triaged first; a **story, task or sub-task** is delivered (decomposed first if too big); an **epic** goes to program mode.

**Per task** (each phase is what `shipwright task show` reports; hooks refuse the work of a later phase):
1. **Triage (bugs):** `rca` -> `claim-verifier` -> one batched Q&A with the human -> `reproducer` on staging, read-only -> checked report. *Research (new ideas only, opt-in):* what the repo has, then validated outside options.
2. **Surface map** (repos with a playbook): cited knowledge pack (`repo-mapper`), surfaces (existing or new), work items with dependencies, open questions answered from code or handed to the human in one batch.
3. **Plan:** Alternatives Rule, Zero-Decision Rule, zoom-out check; a fresh-context `plan-reviewer` must pass before the human sees it. **The human approves numbered criteria in their own words.** The human may set the `small` risk tier.
4. **Access:** the human arranges the verification environment and test user (local or staging, never production; sign-in is theirs; no credential is stored).
5. **Build:** failing test first (`test-author`, red gate), then the `implementer` with the layer skill for each surface; gates and the repo's cited conformance rules run automatically.
6. **Verify:** backend criteria with real requests (`api-verifier`); UI criteria in a real browser (`acceptance-verifier`), design match against Figma values within a stated tolerance (`design-verifier`), `ux-critic`.
7. **Blast radius and drift:** the one safety fact proven by running code (how-sure ladder; unproven facts go to the human); plan against code.
8. **Review:** `independent-reviewer`, then `interrogator` (different model, proven findings only). Failures return as fix briefs (2 rounds, then the chief stops and tells the human).
9. **Finish and hand-off:** the finish gate needs every item above. A draft PR only when the human asks; `pr-update` refreshes the evidence block after fixes.

**Epic:** `epic init` reads the children and blockers from Jira; the chief checks readiness, proposes an order and scope; only a human approves scope; the driver delivers each approved child as its own chief session (concurrency and budget limits). **Cross-repo:** one plan and contract, one worktree and task per repo, repos in dependency order (`delivery`).

## Limits, stated plainly
- Hooks run with the user's rights and are not sandboxed; only managed settings make them non-bypassable.
- Citations, paths, recorded results and refusals are checked by code. A knowledge pack's completeness, a free-text claim's truth, and an agent's judgement are not; scored runs on real tickets are the only test.
- "Matches the design" is numbers and colours within a tolerance, not a promise about every pixel.
- Not built or not proven live: a UI change with a real Figma file, a cross-repo delivery, a real approver, a real ticket per repo, an always-on host with scoped tokens and a per-run sandbox.
- Not in scope: merging, deploying, production data, a bundled MCP server list.
