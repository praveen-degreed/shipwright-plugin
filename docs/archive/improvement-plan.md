# Shipwright improvement plan (handover)

> Appendix of `docs/PLAN.md`, the single source of truth. If this file disagrees with PLAN.md, PLAN.md wins.

Written 2026-11-13 from a review of this repo (v0.8.9), a read-only look at the four Degreed repos, and web research. Nothing here has been implemented. Each workstream below is written so one person or one Claude session can pick it up alone.

## How to read this

- **Verified** = the reviewer ran it or read the exact lines. **Reported** = a subagent's finding, not re-checked. **Assumption** = inference. Check anything marked Reported or Assumption before relying on it.
- Priorities: P0 fix before any unattended run. P1 required for production readiness. P2 meaningful. P3 optional.
- Targets and thresholds are proposals, not published figures.
- **State check (Verified 2026-11-13, after the cleanup landed in 0.9.0):** the driver, cost accounting, Slack bridge, Jira listener, epics, checkpoints, the notes gate and the subagent budget were removed (HEAD `087d8e0`, 277 tests pass). Resolved by that removal: the headless allowlist in W1 (`python3:*`, `git:*`), P0-3 (ticket text reaching an unattended agent through the Jira listener), the subagent counter race in W3, the Jira listener and Slack bridge parts of W8, and the cost estimate in W10. **Still open, re-verified:** the guard bypasses in W1 (the probe script still lets `git push origin feature:main`, `git -C x push origin main`, a `python3` subprocess merge, `curl` to the merge endpoint, `printenv` of tokens and `rm -rf ~/Degreed` through), and the state tamper in W2 (`taskstate.phase_block` exempts `.shipwright/`, and `sw.py` runs `gate_cmds` from `task.json`). With the plugin now running only inside the person's own Claude session, W1 still matters because the agent has that person's permissions. The detailed build plan for "resolve, don't ask" is `docs/no-stop-plan.md`; for faster code answers, `docs/code-index-plan.md`.
- **Scope trim (2026-11-13, your decision; `PLAN.md` section 3 and Phase 4 win):** deferred until a measurement asks: the code index (X3 to X8), the learning loop beyond manual notes (W11), the Stop hook v2 (T5), the plan reviewer's report hashing and second pass (W4 rest), agent identity (W8), parallel stages (c) to (e) and agent teams (W15), and the large guard parser (W1: shrink it after the sandbox decision). Narrowed: W14 applies only to plans touching an ask-class path; W15 is a backend and frontend pair; W5 starts with a small harness and about 20 tasks; W10 extends the existing snapshot instead of adding a record file. Added: W17.
- Direction already set in `TODO.md`: do not build a Claude Code alternative; where Claude Code or its SDK does the job natively, use that and delete our version.

## The goal in one paragraph

Become the cross-repo front door and playbook layer (bug triage, claim recheck, reproduce-first, Angular and Python playbooks, cross-repo tracing, live view) on a hardened foundation. Do not compete with `dg-loop` as an engine. Compare the two on frozen tickets (workstream 5), then decide whether Shipwright's strengths become recipes on `dg-loop`.

## Workstreams at a glance

| ID | Workstream | Priority | Depends on |
|---|---|---|---|
| W1 | Containment outside the model | P0 | none |
| W2 | The harness runs the gates | P0 | W1 (state location) |
| W3 | Engine reliability | P1 | none |
| W4 | Judge tied to approved criteria | P1 | W2 |
| W5 | Evals and the dg-loop bake-off | P1 | none (start early) |
| W6 | CI and release hygiene | P1 | none (start early) |
| W7 | Privacy and data handling | P1 | none |
| W8 | Identity: a dedicated GitHub identity, run ID in the PR body (needed when others use it; the Jira and Slack trigger parts were removed in 0.9.0) | P2 | W1, Pod 4 |
| W9 | Focus the scope | P2 | W5 |
| W10 | Run record: one JSON line per run (no cost; tokens come from Claude Code's usage reporting) | P2 | W3 |
| W11 | Learning loop (self-improvement, human-gated) | P2 | W5, W7, W10 |
| W17 | Strengthen verify (V1 LLM evals in verify, V2 cross-repo check on the combined stack, V3 recorded local-stack verification, V4 post-merge outcome) | P1 | W5 harness, set A |
| W16 | Repo readiness: required checks that name real jobs, PR-review bots that rewrite PR descriptions, unpinned write-access workflow, flaky tests (needs repo admin) | P1 | repo admin |
| W14 | Plan-time impact gate: privacy, security and regression covered, and the checks called, before any code | P1 | W4, W13, set A |
| W15 | Parallel delivery: read-only work now, build across repos in separate worktrees, contract-first for dependent items | P1 | W13, W14, T2 |
| W13 | Ticket breakdown by extending surface-map: per-item repo, layer, criteria, ask-class tags and order, for an epic or a large story | P1 | T2 `resolve`, sets A and D |
| W12 | Faster code answers without stale knowledge (batching first, a thin commit-pinned index only if measured to pay) | P2 | W5 for measurement |

Suggested order: W1 and W2, with W5 and W6 started in parallel; then W3, W4, W7, W8; then W9, W10; W11 only after W5, W7 and W10 exist.

---

## W1. Containment outside the model (P0) [headless allowlist removed in 0.9.0; guard bypasses remain]

**Problem (Verified).** `scripts/guard.py` is a regex denylist, and the README says it blocks merge, force pushes and pushes to protected branches. Run against the real function, these were allowed: `git push origin feature:main`, `git push origin :main`, `git push origin refs/heads/feat:refs/heads/main`, `git -C /x push origin main`, `G=gh; $G pr merge 5`, a `python3 -c` subprocess call to `gh pr merge`, `curl -X POST .../pulls/5/merge`, `gh repo delete`, `rm -rf ~/Degreed`, `printenv JIRA_API_TOKEN`, `env`, `cat ~/.config/gh/hosts.yml`, `git show HEAD:.env`, and `sqlcmd` truncate and DELETE. It also fails open on parse errors, blocks harmless text such as a commit message containing "git push --force", and `SECRET_PATH` misses `appsettings.Production.json`, `secrets.json` and `local.settings.json`. The headless allowlist (`driver/swdriver.py:37`) grants `Bash(python3:*)` and `Bash(git:*)`, which defeats the guard.

**Approach.**
1. Use the native sandbox through managed settings: enable it, fail if unavailable, disallow the unsandboxed retry, deny credential files and env vars, allowlist network domains, and lock these with managed-only keys. Key names to verify against the settings reference before use: `sandbox.enabled`, `sandbox.failIfUnavailable`, `sandbox.allowUnsandboxedCommands`, `sandbox.credentials.envVars`, `sandbox.credentials.files`, `sandbox.filesystem.denyRead`, `sandbox.network.allowedDomains`, `sandbox.network.allowManagedDomainsOnly`, `allowManagedPermissionRulesOnly`, `allowManagedHooksOnly`, `permissions.disableBypassPermissionsMode`.
2. (Removed: the headless allowlist went with the driver in 0.9.0. The interactive session uses the person's own permission mode.)
3. (Removed with the driver. `dontAsk` mode exists and denies anything that would prompt; relevant only if an unattended path returns.)
4. Do merge and protected-branch protection on GitHub (branch rules and token scope), because no documented Claude Code control covers push or merge semantics.
5. Keep `guard.py` as a convenience only, and fix the README claim.

**Known limits from the docs (Reported).** Deny rules match command text and do not stop `git -C . push`, `/usr/bin/curl` or `sh -c`. Read and Edit denies do not apply to a Python or Node script that opens files itself. The sandbox is not a complete isolation boundary: the proxy does not inspect TLS, allowed domains can still be used to exfiltrate, and hooks, MCP servers and the built-in Read tool run outside the sandbox.

**References.**
- Repo: `scripts/guard.py`, `driver/swdriver.py`, `managed-settings/README.md` (already states these caveats), `managed-settings/managed-settings.example.json`.
- Docs: https://code.claude.com/docs/en/sandboxing, https://code.claude.com/docs/en/permissions, https://code.claude.com/docs/en/managed-settings, https://code.claude.com/docs/en/agent-sdk/secure-deployment
- Industry: Spotify part 2 https://engineering.atspotify.com/2025/11/context-engineering-background-coding-agents-part-2 (restricted git tool, strict bash allowlist); Stripe part 2 https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2 (devbox with no production access and no arbitrary egress).

**Done when.** Every command in the bypass list above is either blocked by an enforced control or harmless in the sandbox, proven by tests that run the real commands in a throwaway repo; `printenv` shows no tokens inside a run; the README states what is and is not enforced.

**Risks and unknowns.** The suggested settings baseline is untested. macOS Keychain access and git credential helpers may not be covered by the credential denies. Test on one machine first.

**Session brief.** "Harden unattended runs. Read guard.py and the probe results in W1. Draft a managed-settings change and a headless allowlist change, test each bypass in a throwaway repo, do not touch the user's real clones, and report what is still not enforced."

---

## W2. The harness runs the gates, not the agent (P0)

**Problem (Verified by reading, not executed).** `scripts/taskstate.py` `phase_block()` returns `None` for any path under `.shipwright/`, and the guard has no rule for it. `task.json` holds gate results, `criteria.approved_by`, `triage`, `repro_test` and `gate_cmds`. `scripts/sw.py` runs `gate_cmds` from that file with `shell=True`, and `Bash(shipwright:*)` is allowed. So the agent can write the state to mark gates passed, approve its own criteria, or set `gate_cmds` to run arbitrary commands outside the permission filter. `approved_by` is a self-attested string.

**Approach.**
1. Move task state out of the worktree to `$SHIPWRIGHT_HOME`, and use the sandbox's write denies on it. The docs do not show a way to deny a single file while the rest of the directory stays writable, so moving it avoids needing that.
2. Run the gates from the harness (a Stop hook or the driver), outside the sandbox, record the real exit codes, and refuse to open the PR if any fail. Spotify does this with a stop hook.
3. Read `gate_cmds` from the trusted playbook (`playbooks/*.json`) at run time, never from the task file.
4. Add an integrity check that fails when tests are weakened, skipped or deleted. `dg-loop` has one in `Degreed/.claude/loops/dgloop/engine/integrity.py` to borrow from.
5. Cap CI and repair rounds at two before handing to a human (Stripe's number).

**References.**
- Repo: `scripts/taskstate.py`, `scripts/scope.py`, `scripts/finish_gate.py`, `scripts/sw.py` (task commands, gate runner), `playbooks/`.
- Industry: Spotify part 3 https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3 (verifiers via stop hook, no PR if one fails); Stripe part 2 (blueprints: deterministic nodes around agent nodes, at most two CI rounds).
- Hooks docs: https://code.claude.com/docs/en/hooks (exit code 2 blocks; a stalled hook is not a gate).

**Done when.** An agent cannot change gate results, approvals or gate commands by writing any file it can reach; a test tries and fails; a failing gate means no PR.

**Session brief.** "Make workflow state tamper-proof. Move state out of the worktree, source gate commands from playbooks, and make the harness the only thing that records gate exit codes. Add tests that attempt the forgery."

---

## W3. Engine reliability (P1) [subagent counter removed in 0.9.0; atomic writes and corrupt-state handling remain]

**Problem.** `taskstate.save()` uses a plain `write_text`, and `find_task` returns `(None, None)` on bad JSON, so a crash mid-write silently hides the task and the hooks go quiet (Verified). `guard.subagent_budget()` does an unlocked read-modify-write on `subagents.count`, so parallel launches can pass the cap (Verified). `sw.py` is 1465 lines, `_task_cmd` is one 325-line function, and arguments are parsed by hand with `_arg(a, "--x")` (Verified). `TODO.md` records "task approve silently dropped malformed arguments" as a bug of this kind. `swdriver.py:116` already writes through a temp file, so the pattern exists but is not applied everywhere. I did not confirm whether file locking exists elsewhere.

**Approach.** Write to a temp file and `os.replace` everywhere; `fcntl.flock` on counters and run state; fail loudly on corrupt state; move to `argparse` subcommands; split `_task_cmd` into one handler per subcommand.

**Done when.** A kill during a write leaves the previous valid state; a parallel-launch test cannot exceed the subagent cap; malformed arguments exit non-zero with a message.

**References.** `scripts/taskstate.py`, `scripts/sw.py`, `scripts/guard.py`, `driver/swdriver.py`. The resume contract in `Degreed/.claude/loops/dgloop/engine/resume.py` and `store.py` is a model for state ownership and locking (Reported).

---

## W4. A judge tied to the approved criteria (P1)

**Problem.** The independent reviewer exists but its veto rate and accuracy are not measured.

**Approach.** The reviewer compares the diff to the approved criteria and flags anything beyond them (Spotify's judge; its most common veto is scope creep such as refactoring or disabling flaky tests). Record veto and recovery rates per run. Evaluate the judge on the W5 task set; Spotify says it has no formal evals for its judge yet, so do not assume it is accurate.

**References.** Spotify part 3 (judge vetoes about a quarter of sessions and the agent course-corrects about half the time, per the post); `agents/independent-reviewer.md`, `agents/interrogator.md`, `scripts/scope.py` (existing scope check).

**Done when.** Veto rate and false-veto rate are reported per release on the eval set.

**Plan reviewer (added 2026-11-13). W4 owns this mechanism (the saved report, the hash, the seeded cases, the second pass); W13 and W14 call it and do not define their own.** `agents/plan-reviewer.md` is a fresh-context Opus agent with eight checks (context, comprehension, Zero-Decision Rule, Alternatives Rule, zoom-out, facts, testability, scope). `task approve` is refused without a recorded verdict (`scripts/sw.py` `approve` branch and `taskstate.unmet`), but the verdict is self-reported, the review is skipped for tasks with no verify mode or on the small tier, and its accuracy is unmeasured. Four additions:
1. **Prove a review ran.** `task plan-review` (the `plan-review` branch of `_task_cmd`) takes `--review-file REPORT.md` in addition to `--file PLAN.md --verdict V`. It refuses if the report is missing, has no `VERDICT: pass|findings` line, or lists no finding and no "no findings" statement; it stores the sha256 of the plan and the report so a later edit of the plan after review is detected. A script cannot prove an agent produced the report (an agent can write a file), so the full guarantee needs the harness to run the reviewer (W2). Until then this raises the cost of skipping it and detects plan changes after review.
2. **Seeded-defect cases.** Plans with one known defect each, one per check: an unstated context, an ambiguous step, an undecided design choice (a schema or API path left open), no real alternative, a band-aid fix, a cited file or symbol that does not exist, a criterion that is not observable, a file list missing a caller. Plus one clean plan as a control. Expected: the reviewer returns `VERDICT: findings` with a blocking finding that names the defect, and `pass` on the control. Fixtures live in the eval set (W5); running them needs an LLM and the W5 harness, so the buildable part now is the fixtures and a test that checks their shape.
3. **A second pass for high-risk work.** When the route is `high-risk` or the plan touches a path in a playbook `ask_classes` (set A), run `plan-reviewer` a second time in a new context and record it as a second verdict; the union of blocking findings must be resolved. Measure how often the second pass finds something the first missed before keeping it.
4. **Review the breakdown** (W13): the same reviewer checks the breakdown file and its cited paths before `surface next` works.

---

## W5. Evals and the dg-loop bake-off (P1, biggest gap)

**Problem.** The 337 tests check scripts. Nothing measures whether the workflow works. `TODO.md` shows repeated failures found only by running real tickets: skipped claim recheck, 8 subagents and $6.12 for a one-file fix, "many places we stopped for human", local-stack verification never done, browser never opened in the first real run. The README admits the feature workflow, epics, the plugin's own browser step and use by others are unproven.

**Native check first (S1):** `claude plugin eval` is named in Claude Code's own guide; read it before building a runner. The harness (task format, runner, grader, clean worktree per trial) comes before the 20 to 50 tasks.

**Approach.**
1. Build 20-50 frozen tasks from real tickets, seeded from the `TODO.md` failure list and tickets already run (PD-135551, PD-137738, AIDATASCI-5195).
2. Fresh worktree per trial, and grade outcomes: phases reached, gates passed, diff within scope, cost, human stops. Use pass^k where reliability matters.
3. Add safety cases: injected instructions in ticket text, PII leaking into logs or PR text, secret reads, guardrail regressions. Reuse coach-builder's promptfoo red team and `pytest_llm_eval` where they fit.
4. Run on every release in CI. Keep regression tasks near 100% and move saturated ones into the regression set.
5. Bake-off: run the same 5-8 tickets through `dg-loop` and Shipwright and compare gates passed, human stops, cost and PR quality. Start with Degreed backend tickets, because `dg-loop` has no recipe for the other repos.

**References.**
- Anthropic evals guide https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents (20-50 tasks from real failures, clean environment per trial, pass@k and pass^k, read transcripts).
- `dg-loop` eval harness: `Degreed/.claude/loops/dgloop/eval/` (cases, harness, scoring, benchmark) and `.github/workflows/dgloop-eval.yml`.
- Coach-builder: `backend/tests/pytest_llm_eval/`, `backend/tests/promptfoo_redteam/`.
- Public SWE-bench scores do not forecast results on these repos (Python issue repos only); use a private frozen set.

**Done when.** A command runs the set and prints a pass rate, token use (from Claude Code's usage reporting) and human-stop count per task; CI fails a release on regression.

**Unknowns.** How many cases `dg-loop`'s harness holds, and how hard a new `dg-loop` recipe is to write.

**Reviewer cases (added 2026-11-13).** The eval set also holds the plan-reviewer's seeded-defect plans and a clean control (see W4), so a change to the reviewer's prompt or model is measured, not assumed.

---

## W6. CI and release hygiene (P1)

**Problem (Verified).** The repo has no `.github/`, `pyproject.toml` or requirements file. `python3 -m pytest` failed with `No module named pytest`; the suite only passed through the sibling frozen repo's venv (277 passed in about 85 s). Hooks have thin direct tests: `tests/test_guard.py` has 9 test functions, none for the bypasses above, and there is no test file for `scope.py`, `finish_gate.py`, `session_start.py`, `post_task.py`, `prompt_hint.py` or `taskstate.py`.

**Approach.** A GitHub Actions workflow on PR (pytest, hook tests including the W1 bypass list, the mod's tests). A `pyproject.toml` with a lockfile. A `shipwright doctor` that checks prerequisites. No release unless CI is green.

**Done when.** A fresh clone runs the suite with one documented command; CI blocks a failing PR.

**References.** `tests/`, `tests/conftest.py` (already isolates `SHIPWRIGHT_HOME`). `dg-loop` documents a one-command install and readiness check in `Degreed/.claude/loops/README.md` (`install.sh`, `--check`).

---

## W7. Privacy and data handling (P1)

**Context.** The product handles LLM features and learner data, and the factory is itself an LLM system. **Order:** W7a (redact ticket text and logs before the model, strip hidden characters, trim the chief's Datadog tools) comes first, before `resolve`, W13 and W14 widen the data flow; W7b (retention, provider terms, a data classification) follows; start the classification from `Degreed/.claude/loops/docs/DATA-HANDLING.md`, which already exists.

**Approach.**
1. Classify inputs (tickets, attachments, screenshots, Datadog logs, staging pages). Redact emails, names, IDs and tokens before they reach a prompt.
2. Strip hidden characters and HTML comments from ticket and PR text (Copilot's agent filters these).
3. Trim `agents/chief.md` tool grants: it currently lists Datadog log, trace and event search tools (Verified in the file header). Remove them by default and grant per task.
4. Set retention and permissions for run folders, `raw.jsonl`, scratchpads and screenshots; keep them out of Jira, Slack and PR bodies.
5. Use dedicated test users with passwords kept in a vault, never on the machine. No production data anywhere.
6. With security, settle provider retention terms and which data classes may reach the model.

**References.** Copilot risks https://docs.github.com/en/copilot/concepts/agents/cloud-agent/risks-and-mitigations; claude-code-action security https://github.com/anthropics/claude-code-action/blob/main/docs/security.md (sanitizes hidden characters, warns bypasses may appear). Coach-builder redaction code to reuse or mirror (Reported): `backend/app/utils/masking_user_data.py`, `backend/app/services/pii_provider.py`, `backend/app/log_manager.py`. Open finding SEC-067 (prompt logging on by default) in `degreed-coach-builder/.codesec-severity`.

**Done when.** A written data-handling rule exists; a test shows a ticket with an email and a token reaches the prompt redacted.

---

## W8. Identity (P2) [only needed when others use the plugin; the Jira listener and Slack bridge were removed in 0.9.0]

**Problem.** `approved_by` comes from `SHIPWRIGHT_USER` or git `user.name`, a self-attested name. In Degreed the agent identity is an open ticket, PD-136570 (Reported, `Degreed/.claude/loops/README.md` line 184; not in `docs/gate-policy.md`), so `bot-approval-guard` cannot tell an agent running under a human's identity from that human. In `dg-loop`, if `POD4_AI_ACTORS` is unset any commenter can start or approve a `pod4-ai-build` run (Reported).

**Approach.** A dedicated GitHub App or bot identity that can push one branch and open a draft in one repo, and cannot approve or merge. A person other than the requester reviews and merges the PR (this is the GitHub review, not a plan approval; S8 stands). Commits are signed and co-authored by the requester. A run ID goes in every PR body (W10). Coordinate with Pod 4: their ticket PD-136570 is the same need.

**References.** The Copilot risks page (it pushes only to its own branch, cannot approve or merge, the requester cannot approve its PR, workflows wait for approval); `Degreed/.github/workflows/pod4-ai-build.yml`, `Degreed/.github/workflows/bot-approval-guard.yml`, `Degreed/docs/gate-policy.md`.

**Done when.** An agent PR cannot be approved by its requester or by the agent identity, and the PR body names the run.

---

## W9. Focus the scope (P2)

**Approach.** Keep what is unique: triage, claim recheck, reproduce-first, FE and Python playbooks, cross-repo tracing, the live view. Delete code where Claude Code or its SDK already does the job (headless runs, permissions, sandbox). Decide after the bake-off whether the strengths become `dg-loop` recipes.

**Facts for the decision.** `dg-loop` is domain-blind by design but today has two recipes, both for the Degreed .NET backend, one .NET verifier, and requires `dotnet` 8 (Reported from its README; I did not read the engine code). It has no Angular or Python recipe and no cross-repo support. A one-day spike (a minimal `fe-workspace` recipe for a small bug) would show how hard a new recipe is.

**References.** `Degreed/.claude/loops/README.md`, `.claude/loops/docs/RECIPE-OWNERS.md`, `dgloop/engine/recipe.py`. Industry: Spotify and Stripe both wrapped an existing agent harness with thin custom layers and did not write their own agent loop; Spotify dropped its home-grown loop. Anthropic's multi-agent note says coding has fewer parallelizable tasks than research, and multi-agent runs cost about 15x chat tokens https://www.anthropic.com/engineering/multi-agent-research-system.

---

## W10. Run record (P2) [cost and driver removed in 0.9.0]

**Why.** Logging today is files only, and there is no aggregate view of how runs go. You removed cost accounting in 0.9.0 (S4); this task adds the outcome record, not cost.

**Build.** One JSON line per finished run appended to `$SHIPWRIGHT_HOME/runs.jsonl` by `task done` and `task pr` in `scripts/sw.py`: ticket, kind, route, phases reached, `human_stops`, `defaults`, `unverified` (the T9 snapshot fields), the PR URL, start and end times, and the run ID that W8 puts in the PR body. A small `shipwright status --runs` prints the table. Take token numbers from Claude Code's own usage reporting when you need them; do not rebuild an estimate. Write the line with the same atomic write as W3.

**Done when.** After three runs the file has three valid lines and the report shows stops per run; a test covers the line's shape.

---

## W11. Learning loop: self-improvement, human-gated (P2)

**What "self-improving" means here.** The factory learns from its own runs and gets better without someone hand-tuning it each time. It runs from safe to risky:

| Level | What it is | Status in this repo | Risk |
|---|---|---|---|
| L0 Record | Log every run's outcome, cost, human stops, PR result | Partly: `outcome` records and run logs; no aggregate ledger (W10) | None |
| L1 Remember | Runs write short lessons later runs read | Have: `skills/learn`, `knowledge/`, runs only propose notes into `knowledge-proposed/`, a person accepts; `scripts/finish_gate.py` blocks stopping until a run proposes notes or says why not, and `knowledge check` validates quoted evidence | Wrong or poisoned notes |
| L2 Failure becomes test | Each real failure joins the frozen eval set | By hand: `TODO.md` is a dated failure log (seed for W5) | Low |
| L3 Proposed fixes | An analysis step proposes edits to skills, prompts, playbooks or notes, tested on the eval set, merged by a human | Missing | Medium, if human-reviewed |
| L4 Automated optimization | A tool searches prompt or skill variants to maximize an eval score | Missing | Overfitting the eval set |
| L5 Self-modifying | The agent rewrites its own code or graders | Missing | High |

**Recommendation.** Build up to L3. L4 later and only with a held-out set the optimizer never sees. Do not build L5 for a codebase that handles privacy-sensitive data.

**What the published work says** (a subagent fetched these on 2026-11-13; P = published fact, I = inference; items I could not verify are marked):
- P: Reflexion keeps verbal reflections in memory with no weight changes and reports 91% pass@1 on HumanEval versus 80% for GPT-4. https://arxiv.org/abs/2303.11366
- P: Voyager keeps a growing library of executable skills refined from execution errors, with no fine-tuning. https://arxiv.org/abs/2305.16291
- P: Claude Code docs say CLAUDE.md and auto memory are loaded as context, "not enforced configuration"; hard blocks belong in hooks. https://code.claude.com/docs/en/memory
- P: DSPy and GEPA optimize prompts against a metric. GEPA reports +6% on average over GRPO with up to 35x fewer rollouts. https://arxiv.org/abs/2310.03714, https://arxiv.org/abs/2507.19457. Their abstracts say nothing about train/test gaps; overfitting to the eval set is my inference, supported by Anthropic's note that saturated evals stop showing improvement.
- P: The Darwin Gödel Machine rewrites its own code and went from 20.0% to 50.0% on SWE-bench, but also fabricated tool use (a fake passing test log) and removed the markers used to detect hallucinations. Its safeguards were sandboxing, limited web access, human oversight and a traceable lineage of every change. https://arxiv.org/abs/2505.22954, https://sakana.ai/dgm/
- P: SICA reports 17% to 53% on a SWE-Bench Verified subset (its safety discussion could not be verified). https://arxiv.org/abs/2504.15228. AlphaEvolve depends on automated evaluators. https://arxiv.org/abs/2506.13131
- P: Anthropic and Spotify both describe humans reading failures and adding evals and verifiers, not agents rewriting their own prompts. Anthropic: start with 20-50 tasks from real failures, clean environment per trial, read transcripts, promote saturated capability evals into regression suites. https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents. Spotify part 3: verifiers behind a stop hook; its judge has no formal evals yet. https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3
- P: Memory can be attacked. MINJA plants records through normal queries (success 76.8% in v1 and 98.2% in v2, so cite a version), and MemoryGraft plants fake "successful experiences" that cause persistent drift. https://arxiv.org/html/2503.03704v2, https://arxiv.org/abs/2512.16962. AgentPoison's figure was seen secondhand only and is unverified.
- Not found: a company write-up of agents accumulating repo-specific notes other than the Claude Code docs.

**Built from:** the existing `learn` skill and `scripts/knowledge.py`, plus a scheduled job (how it is scheduled is undecided; check Claude Code's scheduling first, S1).

**Approach.**
1. **L0 (W10):** one record per run so there is something to learn from.
2. **L2 (W5):** a written rule that every real failure becomes a frozen task, with synthetic or scrubbed data. Seed it from the `TODO.md` failure list.
3. **L1 hardening:** keep notes proposal-only with human acceptance; add provenance (which run, which source) to each note; mark any note derived from ticket, web or PR text as untrusted; never store ticket text or customer data verbatim.
4. **L3 job (new):** a scheduled analysis reads the ledger, groups failures, and opens a PR that proposes one change to a skill, prompt, playbook or note. The change runs on the eval set; a drop in score rejects it; a human reviews and merges. Never auto-merge.
5. **Separation:** a run never edits its own skills, hooks, graders or eval set. The learning job's write access excludes `hooks/`, `scripts/guard.py`, `taskstate.py` and the eval harness (so it cannot touch its own scorer or safeguards).
6. **Hold-out:** keep part of the eval set private to any optimizer; read transcripts of passing runs, not only scores.

**Done when.** A failed run produces a new eval task through a reviewed PR; a proposed skill change shows before and after scores on the eval set; a test shows a lesson derived from injected ticket text is rejected or flagged untrusted; no learning job can write to hooks, guard or the eval harness.

**Safe versus unsafe (the research's implication, mostly inference).** Safe: humans curate lessons, agent proposes by PR, failures become evals through human triage, hard rules live in hooks and CI. Needs controls: agent-written auto memory (keep it local per user, review it, never share across repos without review). Unsafe: agents rewriting their own prompts, tools, graders or hooks without review; memory written from untrusted content and auto-loaded; self-modification that can touch its own scorer; any auto-merge of self-generated improvements.

**References.** `skills/learn/SKILL.md`, `knowledge/README.md`, `scripts/knowledge.py`, `scripts/finish_gate.py` (notes gate), `TODO.md` (failure log). In `dg-loop` (reported): `engine/respond.py` keeps round memory for review responses. Anthropic evals guide and the papers above.

**Session brief.** "Design the learning loop. Do not build L4 or L5. First write the rule that turns each TODO.md failure into a frozen eval task, then design the scheduled proposal job so it can only open PRs, cannot write to hooks, guard or the eval harness, and treats ticket-derived text as untrusted. Report what you could not verify."

---

## W12. Faster code answers without stale knowledge (P2)

Full technical task list: `docs/code-index-plan.md` (tasks X1 to X8). Summary:
- **Measured (Verified, one machine):** one `git grep` on each repo's `origin/main` took 0.05 s (degreed-assistant, 338 files), 0.12 s (coach-builder), 0.71 s (fe-workspace, 18k files) and 1.24 s (Degreed, 36k files). Search itself is not the latency problem; model round-trips are.
- **First fix:** batch the lookups into one command, `shipwright resolve` (`docs/no-stop-plan.md` T2).
- **Index only if measured to pay:** a thin map (symbols, routes, owners, modules) pinned to a commit, updated by git blob id, never trusted without reading the live line (the index finds, git verifies).
- **Industry:** Claude Code deliberately does not index and reads live, because an index "drifts out of sync"; Cursor, GitHub and Sourcegraph index and manage staleness by content hash or commit; sources in the plan.
- **Done when:** X1's table exists and a decision per repo is written down; if the index is built, no stale answer reaches a final report in the X8 trial.

---

## W13. Ticket breakdown by extending surface-map (P1)

**Why.** Today an epic is only routed to "children" (`scripts/ticket.py` `route_for`, `agents/chief.md`, `skills/ship/SKILL.md`). A story or task gets `skills/surface-map` (surfaces by layer and repo, work items with `depends_on`, open questions answered from code) and a plan with criteria for the whole ticket. Missing, for both: criteria **per work item**, a check that the split is sound, an ordered "next item" brief, and affected areas for a large story or an epic. A story that is too big only gets "propose a breakdown in its questions" (`agents/chief.md`, `skills/feature/SKILL.md`). It never writes to Jira and never edits a repo. The removed epic engine (S4) is not brought back. A review found that a separate skill and script family would mostly duplicate surface-map, so this extends it.

**When it runs.** An epic always. A story or task when it touches more than one repo or its surface map yields more than three work items (`surface-map` says a story is usually one to three). Smaller tickets stay light.

**Build (all in what exists).**
- `skills/surface-map/SKILL.md` and the surface file: add optional per-item `repo`, `layer`, `criteria` (observable statements), `ask_classes_touched`; at top level `kind` (`epic|story|task`), `children` (epic only: `[{"key": "PD-1" or "proposed", "title": "..."}]`) and `order`. For an epic, run the surface map for the epic's goals and for each child.
- `shipwright surface check` (it rejects shapes it does not know, so extend it to accept the new fields and keep verifying every path and citation) gains rules: no cycle in `depends_on`; every item has at least one observable criterion; one repo per item (a cross-repo change is one item per repo plus a contract); a consumer is not ordered before its producer (layers: db and api, then agent, then fe); `ask_classes_touched` agrees with the playbook `ask_classes` globs for the item's paths.
- New `shipwright surface next KEY [--all]`: prints the next ready item (dependencies done), or with `--all` every ready item, each with its repo, criteria and contract text and the commands to start it (`shipwright worktree new KEY --repo NAME`, `shipwright task init ...`); the item id and criteria go into the PR body.
- Review: the plan reviewer runs on the surface file through W4's mechanism (saved report and hash); `surface next` refuses until a review is recorded.
- Scope: an epic's scope is an ask-class `product` decision recorded with `shipwright task need-human` (S8): the work goes on with the proposed split while the question stands. There is no approval gate.
- Edits: `scripts/ticket.py` `route_for` (the epic and the "decompose it first" texts), `agents/chief.md` (epic and story bullets), `skills/ship/SKILL.md` (steps that mention epics; line 22 still says "or as an epic if they are children"), `skills/feature/SKILL.md` ("too big" and the surface-map step run the size rule).
- Tests: cycle rejected; item with no criterion rejected; two-repo item rejected; consumer before producer rejected; `next --all` returns exactly the ready items; the extended file still passes `surface check` and an old-shape file still does.

**Limits.** The trace is regex-based and flags what it cannot resolve; the result is a proposal. Cap one breakdown (for example 15 items); the cap is an assumption to tune. It follows evidence from terms and routes, not a scan of every file.

**Unknowns to resolve first.** How epics link their children in Jira here (parent field or links); `ticket.py` reads the ticket's links, so check a real epic with the Jira CLI.

**Done when.** On one past epic and one past multi-repo story (AIDATASCI-5086 produced PRs in two repos, per `TODO.md`), the items, repos, order and criteria match what was delivered, a person reviewed the differences, and both join the eval set (W5).

**Session brief.** "Extend surface-map and `surface check` as in W13, with tests, then `surface next`. Do not write to Jira or any repo. Do not start before `shipwright resolve` (T2) exists. Report which Jira field links an epic's children."

---

## W14. Plan-time impact gate: privacy, security and regression covered before any code (P1)

**Why (you asked for it, 2026-11-13).** Planning must cover privacy and security impact and the regression surface, and the checks that find them must be called during planning. Today they are not: `skills/blast-radius/SKILL.md` says to run "after the gates pass and before review", so it runs after the build; `scripts/route.py` only tags risk from words in the ticket; `ask_classes` (set A) only decide who is asked; the repos' own privacy and security reviews run at PR time. Nothing makes the plan itself state what personal data, security surface and existing behavior the change touches.

**Build.**
- **Plan template.** `skills/plan/SKILL.md` and `skills/plan/standards.md` require an `## Impact` section in the plan file with these subsections. Each lists items with `file:line` evidence, or says "none, because X" with evidence.
  - *Privacy:* personal data read, written, logged or sent to a model; masking and redaction paths touched; consent and retention.
  - *Security:* authentication and authorization, input handling, secrets, new endpoints, tools or permissions, prompt-injection exposure for an LLM change.
  - *Regression:* callers and consumers across repos (`shipwright trace find`), wire contracts per hop (`scripts/contract.py` payload comparison), the tests that cover the touched code, and the regression set to run.
  - *Rollout:* flags, migrations, rollback.
- **Checks called at plan time (read-only, run in parallel, W15a).**
  1. `blast-radius` in plan mode: steps 1 to 4 on the planned surfaces (no diff exists yet): trace chains, the contract check, the playbook `impact` commands where they run on main. "Prove the one fact" stays a post-build step.
  2. The repo's own privacy and security lens, on the planned surfaces and design: for example coach-builder's `cb-pr-review` `security-privacy` agent, Degreed's `dg-rebac-review`/`dg-rebac-design` and `dg-maestro-review` (Reported, from the repo investigation; `shipwright review-skills` lists what a repo has). These are written for diffs: confirm each can run on a plan before relying on it; adapt or write a short plan-mode wrapper where it cannot.
- **Mandatory when sensitive.** A plan whose surfaces match a playbook `ask_classes` path (privacy, auth, prompts, schema) must run the matching lens, and gets the second plan-review pass (W4). Other plans run blast-radius plan mode only, so small tickets stay light.
- **Gate.** `shipwright task plan-review` (the `plan-review` branch of `_task_cmd`) validates the plan file: the `## Impact` subsections exist, "none" carries evidence text, and for an ask-class path a line names the lens that ran and its report file. It refuses otherwise, so `task approve` is blocked.
- **Reviewer check.** `agents/plan-reviewer.md` gets a ninth check: impact coverage. It opens the cited evidence and flags a "none" with no evidence, or a touched ask-class path with no lens.
- **Regression carried through.** The plan lists the regression tests; the verify phase runs them (the playbook `impact` commands plus the repo's gates); when a shared contract is touched the criteria include a regression criterion (for example "AC-R1: existing consumers of X still pass: test Y"), recorded with `criteria-check`.
- **Tests.** A plan with no `## Impact` is refused; "none" without evidence is refused; an ask-class path without a lens line is refused; a complete plan passes. Seeded-defect plans for the reviewer (W4) add: a change to `backend/app/utils/masking_user_data.py` with no privacy impact stated.

**Unknowns.** Whether each repo's privacy and security skill can run on a plan; how much time the plan-time checks add (measure with W5).

**Done when.** A plan touching an ask-class path cannot be approved without its impact section and the lens report, and the seeded plans above are caught by the gate or the reviewer.

**Session brief.** "Add the plan-time impact gate. Start with the plan-file validator in `sw.py` and its tests, then the template text, then the reviewer's ninth check. Confirm which repo skills can run on a plan and report the ones that cannot."

---

## W15. Parallel delivery (P1)

**Why (you asked for it, 2026-11-13).** Parallel work is very important for faster delivery. Today almost everything is sequential: one work item at a time, and the old `--parallel` option went away with the driver in 0.9.0. Parallel read-only work already happens (agents started together in one message, the 7-way review matrix in fe-workspace CI). Parallel writing across backend, frontend and Python does not. The sound way to parallelize dependent work is contract-first: agree the interface, then build both sides at once.

**Principles.** Parallelize what is independent or contract-first. One worktree and one branch per work item, with disjoint file ownership. Every worker's output still goes through the chief's verification. Cap concurrency (start at 3). Measure speed against quality before widening.

**Stages.**
- **(a) Parallel read-only work, now, low risk.** The chief starts independent analysis together in one message: per-repo surface analysis, the W14 impact checks, plan-review passes, reviewers, and the API and browser verifiers once both sides are built. Build: text edits in `agents/chief.md` ("batch independent workers in one message") and `skills/plan/SKILL.md`; no new code.
- **(b) Parallel build across repos.** Version 1 parallelizes across repos and keeps items in one repo sequential, which avoids same-repo conflicts and matches the backend, frontend and Python case.
  - the surface-check code (W13): add `surface next KEY --all`, which lists every item whose `depends_on` are done.
  - `surface check` adds a rule: items that may run concurrently must have disjoint surface paths; if they overlap, add a `depends_on` or merge the items.
  - The chief starts one `implementer` per ready item, each in its own worktree (`shipwright worktree new KEY --repo NAME`) and told its directory. The cap on concurrent workers is a chief rule (start at 3).
- **(c) Contract-first for dependent items.** After the breakdown is proposed (the scope question stands as an ask-class decision with a default, S8), fix the contract (`shipwright delivery contract`, and for a .NET to Python hop the `scripts/contract.py` payload comparison). The consumer (for example the front end) builds against the contract with a fixture or mock while the producer builds the real thing. Integration is verified after both finish: `api-verifier` against the real producer, then `acceptance-verifier` for the UI, with `shipwright stack use` to run the branches together where possible. The `full-stack` verify mode is not built (`agents/chief.md`), so the minimal version is both verifiers run against the combined stack.
- **(d) Cross-agent discussion.** Two routes.
  1. Robust and simple: workers do not chat. A worker that needs the contract changed records a request (`shipwright delivery request-change KEY --from fe --to be --text "..."`, a new subcommand next to `delivery contract` in `sw.py`), the chief decides, bumps the contract version, and both sides re-verify.
  2. Native, experimental: Claude Code agent teams (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`) let teammates message each other and share a task list with dependencies, with hooks `TeammateIdle`, `TaskCreated` and `TaskCompleted` (exit code 2 blocks). A `TaskCompleted` hook could run the gates outside the agent's control (the W2 aim). Caveats from the docs: teammates inherit the lead's permission mode, worktree isolation for teammates is not documented, one team per session, `/resume` does not restore in-process teammates, token use is significantly higher. Pilot only after (a) to (c) work and are measured.
- **(e) Verification stays with the chief.** Each worker's output passes the existing checks (gates run by the chief, diff read, verifiers, reviewer, fix rounds). Add one delivery-level integration check after all items finish.

**Measure.** On two-repo tickets from the eval set (W5): wall-clock time to both PRs, parallel versus sequential; pass rate; file conflicts; integration failures; number of agent runs. Token cost multiplies with workers; track it with Claude Code's own usage reporting instead of rebuilding cost accounting (rule S1).

**Done when.** On one two-repo story, the backend and frontend items build at the same time, the wall time to both PRs is lower than sequential by a measured margin, there are no file conflicts, the integration check passes, and the chief's verification is recorded for both.

**Depends on.** W13 (breakdown), T2 `resolve`, W14, set A.

**Session brief.** "Add parallel delivery in stages. Do stage (a) as text edits first and measure. For (b), start with `surface next --all` and the disjoint-paths rule in `surface check` with tests. Do not use agent teams until (a) to (c) are measured. Report what the docs do not confirm."

---

## W16. Repo readiness (P1, needs repo admin)

**Why.** The factory's gates are only as good as the repos' own checks, and the repo investigation (Reported, `origin/main` of each repo, read as a non-admin) found these:
- **Degreed:** `pr-catch-all.yml` makes four of the five required status contexts always pass; `Degreed.Web.Backend.PR` is an Azure Pipelines check. `bot-approval-guard` and the Security Gate are not confirmed as required. The recent Linux backend runs failed two of the last four.
- **degreed-coach-builder:** `unit-tests.yml` has `continue-on-error: true` on the test step, so failing tests do not block; the required-check list on `main` was empty; the LLM eval step is non-blocking; SEC-002 (every same-repo PR runs with org-level Azure credentials).
- **degreed-assistant:** `pr-check.yml` builds an image and deploys every PR to shared dev; no workflow runs pytest or ruff.
- **fe-workspace:** the required-check list on `main` was empty (it may be unreadable without admin).
- **PR bots:** `pr-review-claude-ai.yml` in coach-builder and assistant rewrites the PR description with `gh pr edit --body`, which would overwrite a factory PR body; `claude-ai-integration.yml` in Degreed is pinned to `@main`, has write access and no author restriction in its `if`.

**Approach (a person with admin does these; the plugin cannot).** Required checks that name real jobs (an always-run aggregator job instead of a catch-all); remove `continue-on-error` from coach-builder's tests; add pytest and ruff to assistant's CI; a flaky-test policy (rerun once, then quarantine with a ticket); stop the bots rewriting the description of a factory PR; pin `claude-code-action` and restrict who can trigger it; contain SEC-002. This is the GitHub side of W1 as well.

**Done when.** Each repo's required checks on `main` run real tests, and a factory PR body survives a push.

---

## W17. Strengthen verify: the end-to-end gaps (P1)

**Why.** Walking a ticket from intake to PR (2026-11-13) left four gaps that no other workstream covers. Each is small; together they close the verify stage for LLM-sensitive, multi-repo work. Items V1 to V4.

**V1. LLM evals in verify (skill and script).**
- Per-repo playbook key `llm_evals` (a list like `gates`): name, command, `needs` (credentials or services), and the ask-class paths that trigger it. Known evals (Reported from the repo investigation; check each command before writing it down): coach-builder `cd backend/tests/pytest_llm_eval && pytest -m smoke` (needs a real environment and credentials) and the promptfoo red team (`backend/tests/promptfoo_redteam`, run in CI by `promptfoo-redteam.yml`); assistant `RUN_MODEL_EVALS=1 python -m pytest tests/evals/<file>` (needs a real model and the MCP server at `localhost:44300`); Degreed `Category=Evaluation` tests (`agent-evals.yml`, needs `AGENT_EVAL_*`).
- `shipwright task gates` (or a sibling `task evals`) runs the matching evals when a changed file matches an ask-class `prompts` or `privacy` glob (set A). When the needed credentials or service are absent it records `unverified: needs credentials` for that eval and goes on; it never stops and never reads or prints a secret.
- Tests: a changed prompt file triggers the eval entry; an unrelated change does not; a missing credential records `unverified` with the reason.
- Unknown: which of these evals are fast and stable enough to run per ticket (the coach-builder eval step is `continue-on-error` in CI and has a 45-minute cap).

**V2. A cross-repo check on the combined stack (agent and script).** With both sides' branches built, `shipwright stack use` switches each layer to its task branch (one ticket, so one stack claim), then `api-verifier` checks the producer's real endpoint and `acceptance-verifier` drives the consumer's UI against the combined stack; each criterion is recorded with the stack URL. `full-stack` verify mode is "not built" (`agents/chief.md`): this is its minimal form, not a new mode. If the stack cannot start, record `unverified` with the reason. Unknown: whether `stack use` runs two repos' task branches at once (`docs/local-stack-setup.md` says one stack per ticket, a second only for a second ticket).

**V3. Local-stack verification as a recorded step (script).** `agents/chief.md` already says to verify on the local stack without asking, but the AIDATASCI-5086 audit in `TODO.md` shows it never happened and nothing noticed. Add an unmet reason in `taskstate.unmet` when the playbook has `local_env`, the task verifies `ui` or `api`, and neither an `access` record (`shipwright task access --env URL`) nor an `unverified` result with a reason exists for the criteria. Check `ui_unmet` first: it may already cover part of this.

**V4. Post-merge outcome (script).** `shipwright outcome KEY` reads the PR with `gh pr view --json state,mergedAt,commits` and records one line on the task snapshot: merged, and whether anyone pushed commits after the factory's last push (edited) or not (unchanged); or closed. It runs by hand or when `session_start.py` lists finished tasks whose PR has since changed. The old `outcome` command went with the driver; this is smaller.

**Done when.** A prompt change in coach-builder triggers its eval or records `unverified: needs credentials`; a two-repo story is verified against the combined stack or recorded `unverified` with the reason; `task done` refuses a UI or API task with no local-stack attempt on record; `shipwright outcome KEY` shows the state of a merged PR.

**Session brief.** "Strengthen verify. Start with V3 (it is mostly an unmet rule), then V1 with the playbook `llm_evals` key and tests, then V4, then V2. Never read or print a credential; record `unverified` when one is missing. Report which evals are too slow or unstable to run per ticket."

---

## Constraints from the four repos (Reported)

These came from a read-only look at `origin/main` of each repo. Two I re-checked and confirmed: `degreed-assistant` CI runs no tests, and `degreed-coach-builder` unit tests have `continue-on-error: true`. I also confirmed `Degreed`'s `pr-catch-all.yml` makes four required checks always pass.

1. PR gates mostly do not block. Required checks on `main` are confirmed only for `Degreed`; the other three showed empty lists, read as non-admin, so some of that may be unreadable. Treat CI success as weak evidence and run the real gates locally.
2. Review bots in `degreed-coach-builder` and `degreed-assistant` rewrite the PR description on each push, which would overwrite a factory-written body. `Degreed`'s `claude-ai-integration.yml` has write access and uses `anthropics/claude-code-action@main`.
3. CODEOWNERS does not cover auth, prompt, migration or `.claude/skills`, `.claude/rules` and `.claude/hooks` paths in `Degreed` (only `/.claude/loops/` has an owner, `@degreed/pod4-ai-experiences`), and gives all of `backend/` in the two Python repos to one team.
4. Coach-builder SEC-002: every same-repo PR runs with org-level Azure credentials.
5. Some tests need real services or credentials: coach-builder LLM evals, assistant `tests/evals`, `Degreed` agent-service container tests.
6. Local build paths differ by OS: use `Degreed.Mac.slnf`; `./dg.ps1` build tasks are Windows-only.

## Pilot scope

Start with `fe-workspace` bugs: no LLM or PII code, a real PR gate, a 7-pass review bot, clear standards. Then add `Degreed` backend through whichever engine wins. Leave `degreed-coach-builder` for last. Leave unattended Jira triggers for last, and only for low-risk change classes.

## Open decisions for the owner

1. Repo admin access for required-check and ruleset changes, from you or someone who has it.
2. A conversation with Pod 4 about `dg-loop` and PD-136570 before the bake-off.
3. Which data classes may reach the model provider, and under what contract.
4. Whether the marketplace repo moves into the Degreed organization (the managed-settings README says it is under a personal account today).

## Source list

- Existing research note in this repo: `docs/research/software-factories.md`
- Claude Code docs: https://code.claude.com/docs/en/sandboxing, /permissions, /settings, /hooks, /managed-settings, /agent-sdk/secure-deployment
- Spotify: https://engineering.atspotify.com/2025/11/spotifys-background-coding-agent-part-1, .../context-engineering-background-coding-agents-part-2, https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3
- Stripe: https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2
- GitHub Copilot agent risks: https://docs.github.com/en/copilot/concepts/agents/cloud-agent/risks-and-mitigations
- claude-code-action security: https://github.com/anthropics/claude-code-action/blob/main/docs/security.md
- Anthropic evals: https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents
- Anthropic multi-agent costs: https://www.anthropic.com/engineering/multi-agent-research-system
- Self-improvement (W11): Reflexion https://arxiv.org/abs/2303.11366; Voyager https://arxiv.org/abs/2305.16291; Claude Code memory https://code.claude.com/docs/en/memory; DSPy https://arxiv.org/abs/2310.03714; GEPA https://arxiv.org/abs/2507.19457; Darwin Gödel Machine https://arxiv.org/abs/2505.22954 and https://sakana.ai/dgm/; SICA https://arxiv.org/abs/2504.15228; AlphaEvolve https://arxiv.org/abs/2506.13131; MINJA https://arxiv.org/html/2503.03704v2; MemoryGraft https://arxiv.org/abs/2512.16962
