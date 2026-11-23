# Backlog

The open items left from the redesign to-do (2026-11-18). Everything else in it was built and is in `CHANGELOG.md`; the old plans, audits and research are in git history.

## Proof
- Test lock: hash the red test (browser script or unit test) and refuse a later change to it.
- An ask-class stop matches the changed paths.

## Trim
- Merge `implement` into `feature`, `test-author` into `implementer`, and the interrogator's rule into `independent-reviewer`.
- Use fe-workspace's `angular-expert` and `apollo-expert` instead of `angular-nx-expert`.
- Drop `ux-critic` and other dead parts, checking each one first.
- Resolve the instruction conflicts between skills and cut repeated text.
- Cap subagents in code.
- The guard's inline-code rule refuses any script that names `task.json` and writes something, even a test file; match the written path, not the whole script.
- Clean old base copies (`$SHIPWRIGHT_HOME/base-copies`, made by `--red-on-main`) with their worktree.

## Knowledge and observability
- A handoff closes only with notes that pass `knowledge check`, or a reason.
- A `shipwright knowledge review` queue.
- After merge, `shipwright outcome` proposes notes and reruns the Datadog query.
- A stale-note check against main.

## Later
- Ablation reruns: past tickets with one step off, before a step is retired.
- A bake-off against dg-loop.
