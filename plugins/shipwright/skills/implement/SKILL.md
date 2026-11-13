---
name: implement
description: Implement an approved plan in a git worktree cut from the latest main with a failing test first for bugs, the repo's own experts, and recorded gates. Use after the plan is approved, or when the user says implement or fix it.
---

# Implement

Precondition: `shipwright task show` reports approved criteria (until then the hooks refuse edits). If not, go back to the plan skill.

1. **Worktree:** one per task, always from the latest main: `shipwright worktree new KEY --repo NAME`; never work on `main` or in the person's own checkout.
2. **Failing test first.** Bug: the test that shows it, failing for the reason in the triage report. Feature: the acceptance test. Run it, see it fail, then `shipwright task repro-test PATH --run "<test command>"` (it refuses a test that already passes). A bug test that passes before the fix means the diagnosis is wrong: stop and return to triage. Skip only for what a test cannot cover (copy, config) and say so.
3. **After every `git commit` check it worked** (`git log -1`): a failed hook prints an error but the shell may go on; never read a commit failure as a warning, and never use `--no-verify`.
3a. **Build with the plan's `Repo experts`.** The repo's own agent writes the code and its specs (in fe-workspace `angular-expert`; if the session cannot start it by type, start a general subagent told to read `.claude/agents/<name>.md` in the worktree and follow it); where the repo has none, `shipwright:angular-nx-expert`, `shipwright:dotnet-expert` or `shipwright:fastapi-expert`; `shipwright:implementer` and `test-author` only for what those do not cover. Every brief names the repo skills to load and the rule files to read. The scope hook denies edits outside the approved scope; do not work around it: if a file is really needed, record it with `shipwright task default --changes-scope` and widen the scope by running `shipwright task approve` again with the same criteria and the full wider `--scope` (the PR lists it).
4. **Gates:** `shipwright task gates` records real exit codes; never claim a gate the command did not pass. When a changed file is a prompt or guardrail path, `task gates` also runs the repo's `llm_evals` entry (see `shipwright playbook show`): a failure blocks `task done`; a missing credential or service records it `unverified` with the reason, lists it under "Needs you" in the handoff, and the run goes on. Never read or print a credential. A gate needing setup goes in a small script under the worktree's `.shipwright/` folder, not `/tmp` or the repo.
5. **End-to-end:** backend: `api-verifier` (real requests, on the local stack); UI: `acceptance-verifier` in a browser, then `figma-verify` when there is a design, then `ux-critic`. Blocking findings come back as fix briefs. Verification runs as the current user (`shipwright:local-verify`); a missing sign-in is recorded `unverified`, not asked for.
6. **Blast radius:** `shipwright:blast-radius`, then `shipwright:drift-check`; record with `shipwright task blast-radius`.
7. **Draft PR and the repo's review:** `shipwright:pr-review`.
8. **Record what building taught:** at most three candidate notes in `$SHIPWRIGHT_HOME/knowledge-proposed/` (format: step 4c of `investigate`, `knowledge/README.md`) or one line `no notes: <why>` in the scratchpad.
9. `shipwright task done`. The Stop hook will not end the session while an active task has unmet items.

The run is done when the PR is open as a draft, the repo's review is run and its findings are fixed and pushed. Marking the PR ready, merging and approving as the author stay with the person; never merge, never push to a protected branch.

**Tests:** encode intended behaviour, not the current code; never change a test to fit a wrong implementation or weaken an assertion without a stated reason; prefer no new test over one that mostly tests mocks. Report the failing-before and passing-after output, or say why failing-before could not be shown.

**Smallest complete change**: before editing, list every place the change must reach (callers, the code that builds or fills the object, tests, config) and fix the root cause once, in shared code. Then take the first option that fully works: skip what was not asked, reuse what neighbours do, use the platform or an installed dependency (never add a package for a few lines; versions live in Directory.Packages.props), else the minimum code. No abstraction or config for later. Never cut validation at trust boundaries, error handling that prevents data loss, security or accessibility. A shortcut with a known limit gets `shortcut: <the limit>, <when to upgrade>`. The hand-off says what was skipped or not checked.

**Leave the person's machine as you found it.** Do not install packages into a venv, `node_modules` or tool the person already uses, or change their settings, outside the worktree. If a gate needs a missing tool, use a throwaway environment (`uv run --with pkg`, a temp venv), or record the gate as not run with the reason. Writing files through the shell (a redirect, `tee`, `sed -i`) is held to the same scope as an edit; the scope hook refuses it, so use the Edit and Write tools.
