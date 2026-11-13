# Shipwright: design

Direction: leverage Claude Code and organize it for Degreed development; do not rebuild it. Skills and agents hold the steps; scripts and hooks exist only where a result must be exact or an action irreversible.

## Principles
1. **Reuse what the repos carry.** Their skills, agents, review skills and PR template are found in the worktree (cut from main) and called; the plugin does not copy them or write into a product repo's `CLAUDE.md`.
2. **Resolve, don't ask.** A question is answered by looking (the code and its history, the ticket's comments, the repo's standards and the knowledge notes, then a run; `shipwright resolve` does the first steps). If looking does not settle it, the conservative reversible option is taken and recorded (`task default`), and the PR lists it under "Decisions made for you". Only an ask-class decision (authentication or authorization, schema or data migration, prompts or guardrails, personal data, production, deploy, merge, a product choice nothing decides) goes to the person, once and recorded (`task need-human`), while the work continues on the default. No approvals; a signed-out browser is routed around, never waited on.
3. **Read main through git, work in a worktree from the latest main.** Before the cause is confirmed the person's own clone is read at the fetched `origin/main` with `git grep`, `git show` and `git log`: no checkout folder, no copy, their branch untouched. The one folder made is the worktree for the fix, cut from the latest main, never in their own checkout.
4. **Verify for real, and say what was not verified.** Failing test first, the gates, the local stack, a real browser; a check that could not be done is recorded `unverified` with its reason and listed in the PR.
5. **Irreversible actions are blocked by a hook, not by an instruction:** merge, close, mark ready, auto-merge, force pushes, pushes to a protected branch.
6. **No dependency outside Degreed's repos.** The local stack tool is copied into the plugin with its credit; borrowed ideas are adapted and credited (`THIRD_PARTY_NOTICES.md`).
7. **Every decision can be checked later.** Each task keeps a folder (`~/.shipwright/tasks/KEY/`) from the moment the ticket is given to the handoff: an append-only scratchpad of decisions with their reasons, rejected alternatives and evidence, plus the working documents. `task handoff --final` writes the ending from the state: outcome, decisions made for the person, what needs them, what was verified.
8. **The repo's experts write the code.** The plan names who writes and reviews the change: the repo's own agent and skills first (its `lifecycle.md` delegates implementation to them), else Shipwright's stack expert (`angular-nx-expert`, `dotnet-expert`, `fastapi-expert`), which grounds itself in the repo's `CLAUDE.md` and standards at run time. A generic helper is the last resort, and a plan without a `Repo experts:` line is refused.

## Parts
| Part | What |
|---|---|
| Workflows | `bug` and `feature` (separate skills), entry `ship`; shared `pr-review` (draft PR in the repo's template, the repo's review, fixes, push) |
| Bug steps | `triage` (find the code on main across the repos, recent changes, the recorded failure in Datadog (read-only, via the repo's `dg-datadog` skill), in use, cause with confidence, past-decision check), `claim-verify` (recheck every claim in a fresh context), `reproducer` (staging browser), `implement`, `local-verify`, `blast-radius` |
| Feature steps | `surface-map`, challenge and design, `plan` with `plan-reviewer`, `implement` test-first by unit, `drift-check`, `blast-radius`, `interrogator`, `acceptance-verifier`, `ux-critic`, `figma-verify` |
| Hooks | `guard`, `scope` (edits inside the recorded scope, failing test first), `finish_gate`, `session_start`, `prompt_hint`, `post_task`, a check after an edit of a knowledge note |
| Scripts | `sw.py` (CLI), task state (atomic writes, a lock, a warning from every hook when it is unreadable) and checkers, `integrity.py` (weakened tests), `redact.py` (ticket text), `resolve.py`, `doctor.py`, `worktree.py`, the bundled `tools/local-stack`, the investigation helpers (the clones read through git at the fetched origin/main with no checkout folder, lookup, scout, trace) |
| Knowledge | cited notes (`knowledge/`), proposed by runs and accepted by a person; playbooks per repo |

## Flow
- **Bug:** triage (with the recorded failure from Datadog) -> (reproduce on staging when the code does not prove the cause) -> worktree -> failing test -> fix -> gates and local or staging-branch check -> draft PR in the repo's template -> the repo's review, fix, push -> stop.
- **Feature:** understand (resolve from the code first) -> what exists -> challenge -> design if big -> plan and fresh-context review loop -> worktree -> test-first units -> verify -> try to break it -> draft PR and review -> stop.

## Not built or not proven
Nothing since 0.9.1 has run on a real ticket (resolve, the Datadog step, the integrity gate, redaction, the final handoff). Also: the browser step run fully by the plugin itself, the `feature` workflow on a real ticket, use by someone other than the authors, a measured comparison with plain Claude, and any test of whether Claude follows the skill text (a proposal is in `docs/eval-harness.md`). See `TASKS.md`.
