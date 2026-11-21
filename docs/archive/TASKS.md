> Archived 2026-11-21: history, not current.

# TASKS: what is left to build in the Shipwright plugin

Updated 2026-11-14 (the plugin is at 0.11.0). Short on purpose: this file is enough to decide what to do. Status values: `open`, `blocked` (name the owner decision), `in progress`, `merged`.

## Rules for whoever works on these

1. Take the first `open` task whose dependencies are merged. One task at a time.
2. Work in a worktree, never in the main checkout: `git worktree add ~/Degreed/worktrees/shipwright-plugin-<id> -b <branch> origin/main`.
3. Tests: `~/Degreed/shipwright/.venv/bin/python -m pytest -q -p no:cacheprovider` from the worktree. Run the full suite before calling a task done and list what you did not verify.
4. Never read, print or store a token, password or key. Never write to Jira, Confluence or Slack unless a task says so and the owner runs the command. Never merge, never mark a PR ready, never push to a protected branch.
5. If a task needs an owner decision, set it `blocked` with the question and take the next one. Commits and pull requests only when the owner says so.
6. Keep the plugin simple: fewer lines, and what Claude Code already does natively. Do not widen a task.
7. When a task is done: set its status here and add a dated row to `TODO.md` (newest first).

## Done and merged (0.9.0 to 0.11.0)

Guard rewrite and gates from the playbook; atomic state and locking; ticket redaction; weakened-test check; `shipwright resolve` and the resolve-don't-ask text; ask-classes with `need-human` and recorded defaults; browser host checks; `handoff --final` and stop counts; CI, `pyproject.toml` and `shipwright doctor`; stale-wording cleanup; LLM evals in verify (V1); recorded local-stack attempt (V3); post-merge outcome (V4); epic and large-story breakdown with `surface review|done|next` (W13, no Jira writes); README, architecture diagram and `docs/reference.md`.

## Owner decisions

- **Sandbox: not adopting** (decided 2026-11-13). The plugin is internal and run by its owner; the guard and ticket redaction are the controls. Revisit if others or CI run it, or it reads tickets outsiders can write into.
- **Chief's Datadog tools:** keep the full list (triage step 4a needs them) or narrow it to logs, traces and metrics.
- **Data classes** that may reach the model provider.
- **Bake-off** with `dg-loop` and Pod 4: about 3 tickets to start (`docs/bake-off.md`).
- **Repo admin access** for GitHub branch rules and required checks.

## T-09 Small eval harness
- **Status:** open. The design (use `claude plugin eval`) is on the unmerged branch `docs/t09-eval-harness-design`; merge it first.
- **Steps:** a task format (ticket text, starting commit, expected outcome), a clean worktree per trial, grading by phases reached, gates passed, scope and human stops, one command that prints a pass rate. First set: about 20 real failures from `TODO.md`, safety cases (injected instructions in a ticket, PII reaching a log or PR text, a secret read), about 8 plans with one known defect each plus a clean control.
- **Done when:** one command runs the set and prints a pass rate; CI can run it.

## T-10 Baseline benchmark
- **Status:** open. Run after T-09 so results are comparable.
- **Steps:** for each of the four repos time `git grep` on `origin/main` for 10 terms (3 specific identifiers, 3 common words, 4 concept words from real past tickets); count model turns past runs spent on code lookup where scratchpads exist; write a decision per repo on whether a code index is needed. Put it in `docs/code-index-results.md`.

## Not built (do not start without the owner)

- **Create Jira child tickets for an epic:** `shipwright epic create KEY` as a dry run, real creation behind `--apply` that the guard blocks for the agent so the owner runs it. Children link by the parent field. First Jira write in the plugin.
- **V2:** a cross-repo check on the combined stack (`stack use` for each repo's branch, then `api-verifier` and `acceptance-verifier` against it). Unknown: whether two repos' task branches can run at once.
- **Parallel delivery** (read-only parallel work first, then a backend and frontend pair), after the eval harness shows it helps.
- **Deferred:** the Stop hook v2, the code index, the learning loop, reviewer report hashing, agent identity, repo readiness (needs repo admin), retention and provider terms.
