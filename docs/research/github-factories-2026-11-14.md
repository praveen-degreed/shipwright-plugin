# GitHub software factories: recovery and verification

Research date: 2026-11-14. This is a selective review of public repository documentation, not a benchmark, security review, license opinion, or proof that the described functionality works. Projects were selected for relevance to Shipwright's Claude Code workflow, interrupted runs, independent checks, and evidence. A listing here means recently discovered in this research; it does not establish when the project was first published.

## Shortlist

### 1. Open Software Factory — closest Claude plugin comparison

[Repository](https://github.com/achisolomon/open-software-factory) · AGPL-3.0 per repository.

The README describes a Claude Code plugin with a team lead, specialists, review and approval gates, GitHub issue/Project tracking, and command-output verification. It reports 31 behavior evaluations and 145 offline tests. It also describes persisting team state after each wave and a `/software-factory:resume` command that reconciles an in-flight table after restart or compaction. These are author claims, not independently verified results.

**For Shipwright:** Compare its resume skill and eval cases first: Shipwright already has specialist agents, skills, hooks, and phase state, so the potentially useful part is how the other plugin recovers in-flight work and tests its agent instructions. Test a partial agent response and edits left on disk; the README alone does not establish automatic recovery from a cut-off response or network error. Its approval model is more interactive than Shipwright's current foreground workflow. Review license and existing internal-only dependency policy before reusing any material.

### 2. Zeroshot — enforced graphs and checkpoint resume

[Repository](https://github.com/the-open-engine/zeroshot) · MIT per repository.

The README describes a reusable graph whose nodes include agents, deterministic scripts, reviewer verdicts, and bounded loops; it reports per-run SQLite, checkpoint resume, and resumable event streams. Its example permits merge, but delivery is configurable, including PR or local-only output. These are project descriptions, not independently tested guarantees.

**For Shipwright:** Inspect checkpoint invalidation, failed-node recovery, and whether partial agent output can be distinguished from success. Compare its engine-controlled transition pattern against Shipwright's foreground session and task hooks. A new graph engine would be a significant architectural and dependency change; first compare the concepts against the existing Degreed `dg-loop`.

### 3. Lvvphole/Software-Factory — verifier-owned completion

[Repository](https://github.com/Lvvphole/Software-Factory) · GPL-3.0 per repository.

The README describes an external verifier which checks artifacts, real test exit status, a nonempty diff, and security findings, rather than accepting the coding agent's self-assessment. It describes bounded retries on **test failures**, not a general solution to interrupted model responses. The project explicitly says it has no step-level checkpoint or crash-resume, and warns about possible orphan runs or duplicate PRs. Review and security scanning are heuristic checks and are not proof of correctness.

**For Shipwright:** The useful comparison is the contract between executor and verifier: record the exact command, exit status, diff identity, and explicit unverified items. Test recovery separately; a repair loop after failed tests does not establish recovery from a session termination. Its GPL license is relevant before copying implementation.

### 4. watt-mind/factory — independent verification and path ownership

[Repository](https://github.com/watt-mind/factory) · Apache-2.0 per repository; check individual components before reuse.

The README reports one ticket per worktree and agent, permits parallel work only for disjoint owned paths, and describes factory-run verification plus CI and review. It says its first commit landed on 2026-08-03 and calls the software young. Its offline demo checks the bundled example, not a user's own repository.

**For Shipwright:** Compare its independently executed verification and disjoint-path scheduling with the quality-evidence work and longer-term parallel delivery. Running checks from a controller does not by itself prove a task meets acceptance criteria or that results are tied to the final tree.

### 5. Symphony — retry and reconciliation specification

[Repository](https://github.com/openai/symphony) · [draft service specification](https://github.com/openai/symphony/blob/main/SPEC.md).

The specification describes a long-running service with issue polling, per-issue workspaces, transient-failure retries with exponential backoff, and restart recovery based on tracker/filesystem reconciliation. It explicitly states that exact in-memory scheduler state is not restored and that the specification does not mandate one sandbox or approval policy. A specification is a design to study, not proof a particular implementation handles partial Claude responses.

**For Shipwright:** Useful reference for separating transient errors, retry scheduling, workspace reuse, and external-state reconciliation. Shipwright intentionally runs in a user's foreground Claude session; adopting a daemon would change that design. A smaller manual or session-start resume flow may fit better.

### 6. SWE-AF — issue-level artifacts

[Repository](https://github.com/Agent-Field/SWE-AF).

Its README describes issue-level execution through planner, implementation, and verification and shows artifacts grouped into planning, execution/checkpoints, and acceptance-criteria results. It also describes asynchronous execution and per-execution progress notes.

**For Shipwright:** Compare its artifact layout and structured acceptance results with the planned evidence record. Artifact presence and an async API do not by themselves demonstrate reliable crash recovery or correct outcomes.

## Recommended next steps

1. Read Open Software Factory's resume workflow and behavior evaluations; compare specific cases with Shipwright's `session_start.py`, `taskstate.py`, and existing quality-evidence TODO.
2. Compare Zeroshot's documented checkpoint model and Symphony's reconciliation design against `Degreed/.claude/loops` before proposing an additional orchestrator.
3. Design tests for interrupted agent output, partial worktree edits, stale test/review evidence, and a network loss after PR creation. Verify actual behavior in a disposable repository; do not infer it from project descriptions.
4. Keep the existing quality-evidence implementation separate until it is integrated and verified; no project above establishes that a recorded review is truly independent or that a passing check proves correctness.

No third-party project was installed or run for this research. Availability, activity, and repository contents can change.

## Follow-up: implementation study

Reviewed after the initial shortlist. This is a targeted source and documentation study, not a live benchmark. In particular, no source here establishes automatic recovery of an interrupted foreground Claude session.

### Evidence: HAR

HAR's [change-batch implementation](https://github.com/os-factory/har/blob/main/src/core/change-batch.ts) creates a worktree snapshot using a temporary Git index. Its [validation records](https://github.com/os-factory/har/blob/main/src/core/validations.ts) associate verification with a tree identity, and its [hook implementation](https://github.com/os-factory/har/blob/main/src/core/hooks.ts) compares validation with the staged tree before commit. Its hooks are optional or bypassable, and local records are not tamper-proof. The inspected code did not establish pre- and post-verification snapshot comparison. Its [run service](https://github.com/os-factory/har/blob/main/src/core/run-service.ts) can return a verification result without proof after hashing fails, though some completion paths require proof.

**Implication for Shipwright:** compare the code tested with the staged or committed tree, especially for partial staging. Snapshot before and after the check to detect changes during execution; treat missing identity as unverified. The experimental Shipwright fingerprint currently hashes effective worktree files, not the staged tree, so do not integrate it as final proof until staged-versus-working-tree and Git filter behavior are designed and tested. A tree hash detects drift, not dishonest or forged evidence.

### Recovery: Open Software Factory and Zeroshot

Open Software Factory [documents](https://github.com/achisolomon/open-software-factory#commands) a user-invoked resume after restart or compaction, which reconciles an in-flight table. This is a recovery protocol, not evidence that a terminated session restarts itself. Zeroshot [documents](https://github.com/the-open-engine/zeroshot/blob/main/AGENTS.md) graph-governed retries and reconciliation of external actions after lost responses. Relevant implementation files could not be retrieved for this study; treat these as project claims.

**Implication for Shipwright:** record a stage's intent and expected artifacts before dispatch. On explicit resume, inspect the existing task, actual worktree, branch and PR before redispatch; distinguish incomplete output from a failed test and from a request for human input. Do not overwrite partial edits. Automatic recovery after the foreground session dies would need a supervisor outside that session.

### Supervision and ambiguous results: Symphony and watt-mind

Symphony's [specification](https://github.com/openai/symphony/blob/main/SPEC.md) describes bounded retry scheduling, tracker refresh and reconciliation. Its [orchestrator](https://github.com/openai/symphony/blob/main/elixir/lib/symphony_elixir/orchestrator.ex) handles worker exits and schedules continuation or retry; this is a separate long-running service. Restart uses tracker and workspace state, not restoration of the exact previous live session or scheduler memory. Its [workflow](https://github.com/openai/symphony/blob/main/elixir/WORKFLOW.md) checks for an existing PR before continuing.

A [watt-mind issue](https://github.com/watt-mind/factory/issues/2170) reports successful-looking runs classified as failures because the result file was not at the expected location, including cases where a PR already existed. The report proposes run-specific absolute paths and checks against stale artifacts; the fix's shipping status was not verified.

**Implication for Shipwright:** use run- and attempt-specific artifacts with an explicit expected location, and treat a missing response as an unknown outcome. Check for an existing PR before retrying creation. Test a lost response after a successful external action and a stale artifact from a prior attempt.

### Updated priorities

1. Define a validation record and compare the tested worktree with the actual staged or committed tree, with before/after checks and explicit unknown results.
2. Add a manual resume/reconciliation contract and tests for partial output, partial edits and an already-created PR.
3. Add agent-behavior evaluations based on known failures; distinguish documented behavior from measured results.
4. Only consider an external supervisor and automatic retries if unattended recovery is a requirement; compare the existing `dg-loop` first.

Third-party licenses and Shipwright's internal dependency policy must be reviewed before copying or incorporating code; the above are architectural observations.
