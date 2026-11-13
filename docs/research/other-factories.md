# Three public projects reviewed (2026-11-13)

Read-only reviews by subagents of three repositories you sent. Nothing was cloned, installed or run. Marks: **FACT** = stated by a source the reviewer read (paths and URLs below); **INFER** = the reviewer's inference. Several source files were not read; each section lists them.

## zeroshot (https://github.com/the-open-engine/zeroshot)
- **What it is (FACT, README):** a multi-agent graph engine, "build your own software factory". You define a graph of writer, fresh-context reviewers, checks and loops; the engine routes on structured verdicts. MIT, 2,153 stars, created 2025-12-25, last commit 2026-11-12.
- **Architecture (FACT, docs/concepts/execution.md):** the graph is JSON with step and verifier nodes and `par` (concurrent branches), `map` (bounded over arrays) and `loop` (bounded). Agents never message each other: each returns a value on a declared channel, the engine validates it and routes. State is one SQLite ledger per run, resumable. Parallel agents share one workspace unless `--worktree` isolates them. Pre-run validation rejects unbounded loops and unreachable branches.
- **Gates (FACT, docs/guides/review-loop.md):** one worker, two parallel fresh reviewers, at most 4 passes, then a distinct failed state. Reviewers are "told not to edit", an instruction and not a filesystem restriction. No general human-approval gate; with `--pr` you merge yourself.
- **Security (FACT):** no sandbox described for local runs; worktree is the only isolation; named credentials kept out of the graph and logs; no telemetry from zeroshot; no egress restriction; no PII control (INFER).
- **Maturity (FACT):** four releases on one day (v13.1.0 to v15.0.0 on 2026-11-10), fast churn on core robustness. Not read: the source code, tests, SECURITY.md and the linked benchmark.
- **Borrow:** schema-checked outputs, bounded loops and distinct terminal states; validate the graph before running; one worktree per repo or work item; the engine, not the agent, decides the next step; a per-run ledger as the audit source. **Avoid:** adopting it wholesale; reusing native user auth for agents; no egress control.

## superplane (https://github.com/superplanehq/superplane)
- **What it is (FACT, README and docs/design/factory.md):** a Go and React workflow engine described as an open source factory for one-shot engineering: backlog issues to verified PRs for human review. The "factory" feature is behind an experimental flag. About 10,039 stars, created 2025-05-07, v1.0.0 on 2026-10-27. Apache 2.0 outside `/ee`, which has a separate enterprise license; GitHub reports NOASSERTION.
- **Architecture (FACT):** Postgres, RabbitMQ, gRPC; work orders (draft, open, closed with a result) with an append-only event log and typed artifacts; "lines" of steps that run in order and stop if a step fails; ephemeral single-task runners with single-use registration tokens. Parallelism is many independent work orders on many runners. No agent-to-agent protocol seen.
- **Gates (FACT):** approval nodes, a separate "merge confidence" report; no rollback beyond not merging.
- **Security (FACT):** an HTTP egress blocklist for the platform's own outbound calls (not an agent sandbox); a secrets provider; telemetry to Sentry and OTel, and PostHog if a key is set. INFER: agents run as CLIs with full tool access, no per-task egress allowlist or PII redaction seen. Not read: the agent code, `pkg/secrets`, the tests.
- **Borrow:** the work-order state machine with an append-only event log; "next step only if the previous passed"; ephemeral runners with single-use tokens; a separate merge-confidence review; never logging prompts or repo names in analytics. **Avoid:** a heavy platform (Postgres, RabbitMQ, a runner fleet) for a team workflow.

## loki-mode (https://github.com/asklokesh/loki-mode)
- **What it is (FACT):** an autonomous agent (mostly shell, npm `loki-mode`) that turns an issue or spec into a PR and ends with a locally Ed25519-signed receipt. One company, one maintainer (9,547 of the commits), about 8 releases in a week, 1,118 stars.
- **License (FACT):** BSL 1.1, production use limited to non-commercial or internal business; converts to Apache 2.0 on 2030-03-19. Get legal review before any reuse. Re-implement ideas; do not copy code.
- **Architecture (FACT):** a Reason, Act, Reflect, Verify, Close loop; "agents" are 41 prompt roles in `agents/types.json`; state in `.loki/` files. `--parallel`, `--worktree` and `--sandbox` are refused on the default engine (docs/KNOWN-ISSUES.md).
- **Gates (FACT):** checks written before implementing; a behavior change needs a fail-to-pass test or the verdict is PARTIAL; eight quality gates and a blind 3-reviewer council; outcome states map to PR state (a verified run gives a ready PR, partial gives a draft). If the contract cannot be met it stops and asks one question.
- **Security (FACT):** an OS sandbox exists but is off by default and does not restrict network egress; anonymous telemetry on by default for ordinary installs.
- **Claims versus evidence (FACT, benchmarks/h2h/RESULTS.md and the changelog):** its own benchmark shows no accuracy gain over plain Claude on the synthetic set (48 of 48 each); the hard set was 3 of 24 versus 5 of 24 with overlapping intervals; the cost claim comes from a 20-task tuning bench; a held-out bench had it behind plain models; learning-loop pilots showed no separation. Treat speed and cost claims as tuning-set results.
- **Borrow:** derive acceptance checks before coding and stop with one question when they cannot be met; outcome states mapped to PR state with a partial result always a draft; a receipt of deterministic facts (diff SHA, test exit codes) kept apart from model opinions; a probe that a secret path is unreadable before trusting a sandbox. **Avoid:** sandbox off by default, no egress control, ready-PR output without a human, default-on telemetry, a self-overriding review council.

## What all three have in common (and what they lack)
- They coordinate agents with files, a ledger or a database, not agent-to-agent chat. Parallelism is independent units or independent runners.
- None controls network egress or redacts personal data for the agent. For Degreed's repos that stays your job (W1, W7).
- None has a human-gated learning loop that works; loki-mode's own pilots found no benefit.

## Where it feeds the plan
W15 (parallel delivery): zeroshot's bounded `par` and `map` with schema-checked outputs, one worktree per unit, and a graph validated before it runs; superplane's one work order per ticket and repo. W14 (plan-time impact gate): loki-mode's contract derived before coding. W2 and W10: zeroshot's ledger and superplane's append-only event log as the audit trail; loki-mode's receipt of deterministic facts. W11: nothing to copy; design the human gate yourselves.
