# TASKS: the one list for the Shipwright plugin

This is the only plan. The earlier plan documents are in `docs/archive/` for reference; **do not read them to decide what to do**. Open one only where a task below points to it for exact text. `TODO.md` stays as the dated log of requests and what was done.

Updated 2026-11-13. Status: `merged`, `in PR` (open pull request), `built` (on a local branch, no PR), `open`, `blocked` (needs an owner decision), `dropped`.

## What we are building
A Claude Code plugin for Degreed's four repos (`fe-workspace`, `Degreed`, `degreed-coach-builder`, `degreed-assistant`) that takes a Jira ticket to a reviewed draft PR with evidence, in the terminal, inside the person's own session. It never merges or deploys.

## Rules that are already decided
1. **Native first.** If Claude Code does it, use that and delete ours. Keep only Degreed-specific organization: which repo skills and agents to call, playbooks, review order, safety rules, ticket and log context.
2. **Terminal first.** No unattended side and no cost accounting (removed in 0.9.0).
3. **The repo's own agents and skills first;** ours (`angular-nx-expert`, `dotnet-expert`, `fastapi-expert`) are the fallback.
4. **Always a worktree from the fresh `origin/main`;** never the person's own clone; no checkout copies.
5. **Bugs:** triage first, recheck every claim, reproduce when the code does not prove the cause, failing test first.
6. **Draft PR only,** in the repo's template, after the repo's own review ran in analysis-only mode.
7. **Resolve by looking, then record a default;** stop only for a real decision of the person (auth, schema, prompts, privacy, production, deploy, merge, product).
8. Never store a password; never write to Jira, Confluence or Slack; never push to a protected branch; commits and PRs follow the owner's go-ahead.

## Done and merged
Per-task scratchpad and the live pane (#9 to #15); repo and stack experts (#12, #13); autonomy and redo-run fixes (#11, #16 to #18); cleanup of the unattended side (#19 to #21, version 0.9.0).

## In flight
| Item | State |
|---|---|
| **#22** CI, `pyproject.toml` with a lockfile, `shipwright doctor` | in PR (draft). Python 3.9 and 3.12, green. |
| **Set A** (`ask_classes` in the playbooks, decision records on `task default`, `task need-human`) | built: branch `feat/no-stop-set-a`, commit `bc5f67d`, local only |
| **W1/W2** (structural guard with bypass tests, gate commands from the playbook, managed-settings templates) | built: branch `feat/w1-w2-guard-gates`, commit `344edb9`, local only |

The two built branches **conflict with each other** in `plugins/shipwright/scripts/sw.py` and `tests/test_sw.py` (and `TODO.md`), so they need a real merge, not a fast one.

## Next, in order (highest value first)
1. **T-00 Land the two built branches.** One integration branch from `main`, merge both, resolve the `sw.py` and `tests/test_sw.py` conflicts, full suite green, one draft PR. *Why: the guard bypasses and the decision records are the plan's first priority and are not landed.*
2. **T-05 Browser sign-in across hosts** (profile `serve_port`, `browser check` over several hosts, `browser plan`). *Why: the localhost sign-in stop is the one stop we keep hitting.* Exact spec: `docs/archive/no-stop-plan.md` T6, "Script changes".
3. **T-06 `shipwright resolve`** (code, history, notes and ticket comments in one command). *Why: T-07's text sends the agent to it instead of asking.* Keep it small. Exact spec: `docs/archive/no-stop-plan.md` T2.
4. **T-07 "Resolve, don't ask" text** in `ship`, `chief`, `triage`, `bug`, `feature`, `pr-review`, the browser agents, plus a wording test. *Why: the stops you complain about come from this text.* Exact texts: `docs/archive/no-stop-plan.md` T1, T6 and T10.
5. **T-04 Integrity check for weakened tests** (removed assertions, new skips, deleted test files, a lowered coverage threshold, an override that is recorded). *Why: an agent can make a gate pass by weakening the test, and nothing checks that.*
6. **T-03 Redaction at ticket intake** (emails, tokens, hidden characters, HTML comments; raw copy kept apart; the chief loses its Datadog tools by default). *Why: privacy; this must land before anything widens the data flow.*
7. **T-02 Atomic writes and locking** (temp file and rename, a lock around load-modify-save, a corrupt state file fails loudly and every hook says so). *Why: a crash mid-write silently hides the task.*
8. **T-08 Final handoff format and counts** (`task handoff --final`, the snapshot counts human stops and open needs). *Why: it shows whether the stops actually went down.*
9. **T-09 Small eval harness**, design first: decide between `claude plugin eval` and a minimal runner, then about 20 frozen tasks from real failures plus safety cases. *Why: today the workflow is proven only by running real tickets.* Write `docs/eval-harness.md` first.

T-01 (CI and doctor) is #22; it differs from the old spec in two places on purpose: Python 3.9 stays the minimum, because that is what the machine and the plugin use, and the Jira CLI is optional in `doctor` because a ticket can be pasted.

## Blocked on the owner
- **Sandbox (W1/W2):** the plugin's own commands need tokens inside the sandbox (`shipwright triage start` reads `JIRA_API_TOKEN`; `gh pr create` uses the GitHub login). Deny them and the workflow breaks; exclude them and they run with full access.
- **Repo admin access:** make the `ci` check required on `main`; branch rules; the problems in the other repos' PR gates.
- **Pod 4:** the `dg-loop` conversation and the bake-off tickets.
- **Data classes** that may reach the model provider, and under what contract.
- **The marketplace repo** lives under a personal account; a team rollout needs it in the Degreed organization.

## Dropped or deferred (do not start)
- **Dropped:** the baseline benchmark for a code index (T-10); the code index itself (X3 to X8): a `git grep` takes about a second, the cost is model turns, which `resolve` addresses.
- **Deferred until a measurement asks:** Stop hook v2, the learning loop beyond notes, reviewer report hashing, agent identity, parallel delivery beyond a minimal backend-and-frontend pair, `argparse` and splitting `sw.py` (1,469 lines), the bake-off with `dg-loop` (needs Pod 4).
- **Later, needs the owner or the evals:** LLM evals inside verify, a cross-repo check on the combined local stack, ticket breakdown by extending `surface-map`, plan-time impact for ask-class paths, repo readiness (admin), retention and provider terms.

## Working rules for whoever does these
1. One task at a time; take the first `open` one whose dependencies are done.
2. Use a worktree: `git worktree add ~/Degreed/worktrees/shipwright-plugin-<task> -b <branch> origin/main`.
3. Run the suite with `uv run pytest`; do not call a task done with a red suite, and say what you did not verify.
4. Re-read the text you are about to change: files move.
5. Do not widen a task and do not build what is under "Dropped" or "Deferred".
6. When a task is done: update its status here and add a dated row to `TODO.md`.
7. Keep it simple: fewer lines, and what Claude Code already does.
