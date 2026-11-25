# Shipwright: design

Direction: leverage Claude Code and organize it for Degreed development; do not rebuild it. Skills and agents hold the steps; scripts and hooks exist only where a result must be exact or an action irreversible.

## Principles
1. **Reuse what the repos carry.** Their skills, agents, review skills and PR template are found in the worktree (cut from main) and called; the plugin does not copy them or write into a product repo's `CLAUDE.md`.
2. **Look first, then ask once.** A question is answered by looking (the code and its history, the ticket's comments, the repo's standards and the knowledge notes, then a run; `shipwright resolve` does the first steps). What looking cannot settle is asked in one question round before any work begins (`shipwright ask open|answer|close`), each question with a default. After the round nothing is asked: a later doubt takes the conservative reversible option, recorded with `task default` and listed in the PR. No approvals; a signed-out browser is routed around, never waited on.
3. **Read main through git, work in a worktree from the latest main.** Before the cause is confirmed the person's own clone is read at the fetched `origin/main` with `git grep`, `git show` and `git log`: no checkout folder, no copy, their branch untouched. The one folder made is the worktree for the fix, cut from the latest main, never in their own checkout.
4. **Verify for real, on the local stack, and say what was not verified.** Failing test first, the gates, then each criterion on the local stack or the served branch (never staging) with the verifier agents; a check that could not be done is recorded `unverified` only with an allowed reason (`needs-keys:`, `needs-deploy:`, `external-service:`, `needs-person-sign-in:`, `ENV:`) and listed in the PR.
5. **Irreversible actions are blocked by a hook, not by an instruction:** merge, close, mark ready, auto-merge, force pushes, pushes to a protected branch.
6. **No dependency outside Degreed's repos.** The local stack tool is copied into the plugin with its credit; borrowed ideas are adapted and credited (`THIRD_PARTY_NOTICES.md`).
7. **Every decision can be checked later.** Each task keeps a folder (`~/.shipwright/tasks/KEY/`) from the moment the ticket is given to the handoff: an append-only scratchpad of decisions with their reasons, rejected alternatives and evidence, plus the working documents. `task handoff --final` writes the ending from the state: outcome, decisions made for the person, what needs them, what was verified.
8. **The repo's experts write the code.** The plan names who writes and reviews the change: the repo's own agent and skills first (its `lifecycle.md` delegates implementation to them), else Shipwright's stack expert (`angular-nx-expert`, `dotnet-expert`, `fastapi-expert`), which grounds itself in the repo's `CLAUDE.md` and standards at run time. A generic helper is the last resort, and a plan without a `Repo experts:` line is refused.
9. **Complete, item by item.** Work that spans repos is split into per-repo items that land as stacked PRs or one whole PR per repo; each item is built and verified on the local stack before the next starts, and the ticket ends with an end-to-end check of the whole, not with a list of blocked items.

## Parts
| Part | What |
|---|---|
| Workflows | `ship` is the only entry point (the chief's role is in `agents/chief.md`); `bug` and `feature` are separate skills; shared `pr-review` (the review first, then the draft PR in the repo's template) |
| Bug steps | `triage` (find the code on main across the repos, recent changes, the recorded failure in Datadog (read-only, via the repo's `dg-datadog` skill), in use, cause with confidence, past-decision check), `claim-verify` (recheck every claim in a fresh context), `reproducer` (staging browser), `implement`, `local-verify`, `blast-radius` |
| Feature steps | `surface-map` (with the breakdown and `pr_strategy`), challenge and design, `plan` with `plan-reviewer`, `implement` test-first by unit, `drift-check`, `blast-radius`, `interrogator`, `api-verifier`, `acceptance-verifier`, `ux-critic`, `figma-verify` |
| Hooks | `guard`, `scope` (edits inside the recorded scope, failing test first), `finish_gate`, `session_start`, `prompt_hint`, `post_task`, a check after an edit of a knowledge note |
| Scripts | `sw.py` (CLI), `checklist.py` (the bug checklist), `journey.py` (the question round and breakdown items), task state (atomic writes, a lock, a warning from every hook when it is unreadable) and checkers, `integrity.py` (weakened tests), `redact.py` (ticket text), `resolve.py`, `doctor.py`, `worktree.py`, the bundled `tools/local-stack`, the investigation helpers (the clones read through git at the fetched origin/main with no checkout folder, lookup, scout, trace) |
| Knowledge | cited notes (`knowledge/`), proposed by runs and accepted by a person; playbooks per repo |

## Flow
The flow is written once, in `plugins/shipwright/skills/ship/SKILL.md`:
- **Bug:** the checklist (`shipwright step`): reproduce (staging, before the fix), the cause with the recorded failure from Datadog, the claim recheck, the question digest -> the question round at item 9 -> worktree -> failing test -> fix -> gates -> verify on the local stack -> review -> draft PR.
- **Feature:** understand -> what exists (surface map) -> the question round -> challenge -> design if big -> plan and fresh-context review -> worktree -> test-first units -> verify on the local stack -> try to break it -> review -> `task done` -> draft PR.
- **Breakdown** (an epic, or a story or task split into items): surface map with per-repo items and `pr_strategy` -> plan-reviewer -> `surface review` -> the question round -> one item at a time (`surface next`, build, verify on the stack with every repo's newest finished branch, `surface done`) -> the whole-ticket check (`surface verify`).

## Not built or not proven
The one-question-round flow and the breakdown items are covered by the suite and the bench (`bench/LEARNINGS.md`), not yet by runs on many real tickets. Not built: parallel delivery of items, creating Jira child tickets for an epic. Whether Claude follows the skill text is measured by the behaviour evals in `evals/` and the bench, not by the suite.
