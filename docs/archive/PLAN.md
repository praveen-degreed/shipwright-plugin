# Shipwright master plan (single source of truth)

Written 2026-11-13, revised twice the same day: after a fresh-context review of the whole plan, and again to **trim speculative machinery and strengthen the end-to-end gaps** (your decision). This file replaces the need to read the other plan documents in order. They remain as detailed appendices. **If any appendix disagrees with this file, this file wins.** IDs are unchanged: D0, W1 to W17, V1 to V4, T1 to T11, X1 to X8. Standing rules are **S1 to S14** (section 1); the R1 to R5 in `docs/no-stop-plan.md` are behavior rules for the agent, and `TODO.md` has its own labels.

## 0. How to use this file (and how not to confuse an agent)

- **An agent doing the work uses `/TASKS.md` at the repo root, not this file.** This file is the why and the bigger picture; `TASKS.md` is the ordered list of what to build, written so it can be followed without reading the plan.
- Read sections 1 to 5 first. Open an appendix only for the task you are building.
- The plugin itself never loads anything under `docs/` (checked: no skill, agent or script reads these plans), so these documents cannot change how a run behaves.
- One change set per branch or worktree. Re-read the anchor text of a task before editing: files move.
- Evidence labels: **Verified** = read in the code or run by the author. **Reported** = a subagent's finding, not re-checked. **Assumed** = inference. Check anything Reported or Assumed before relying on it.
- **Native first (S1).** Before building a task in section 5, check whether Claude Code or the repo already does it (section 5b).
- **Evidence before machinery.** Do not build anything in Phase 4 until a measurement from Phase 2 asks for it.
- After finishing a task, update its status in section 5 and add a row to `TODO.md`; say what was not verified.
- Never put a password, token or real learner data in any of these files.

## 1. What we are building, and the rules already set

A Claude Code plugin for Degreed's four repos (`fe-workspace`, `Degreed`, `degreed-coach-builder`, `degreed-assistant`) that takes a Jira ticket to a reviewed draft PR with evidence. It never merges or deploys.

**Standing rules** (from `TODO.md`, saved notes and your messages; not up for re-debate unless you change them):

| # | Rule | Source |
|---|---|---|
| S1 | Do not build a Claude Code alternative. If Claude Code does it natively, use that and delete ours. Keep only Degreed-specific organization: which repo skills and agents to call, playbooks, review order, safety rules, Jira and Datadog context | TODO 11-11 |
| S2 | Depend only on Degreed repos and refer to them (the local-stack script was copied into the plugin for this reason) | TODO 11-11 |
| S3 | Use each repo's own agents and skills first; ours are the fallback for .NET, FastAPI and Angular/Nx | TODO 11-11, 11-12 |
| S4 | Terminal first. No headless or unattended side and no cost accounting: driver, cost calculation, Slack bridge, Jira listener, epics and checkpoints were removed in 0.9.0. When numbers are needed, use Claude Code's own usage reporting | TODO 11-13 |
| S5 | Always work in a worktree cut from the freshly fetched `origin/main`; never in the person's own clone; no checkout copies | TODO 11-11 |
| S6 | Bugs: triage first (trace across repos, check recent commits and comments), recheck every claim, reproduce on staging when the code does not prove the cause, failing test first | TODO 11-11 |
| S7 | Open a draft PR only, in the repo's PR template, after the repo's own review skills ran in analysis-only mode | TODO, README |
| S8 | Approvals were removed. The plugin records the plan's criteria itself and asks only what is a real decision of the person (an ask-class decision, recorded with `need-human` while the work continues). There is no plan-approval step | TODO 11-11 |
| S9 | Jira CLI first; one plugin layered on the repo skills | saved note |
| S10 | Never store a password; the staging test user is `testPraveen` in org 100290 (ask if another user is wanted) | saved note |
| S11 | Relay your answers to Shipwright questions verbatim, never add constraints under your name | saved note |
| S12 | Wrap long jobs in `caffeinate`; check the sleep log before blaming code | saved note |
| S13 | Planning must cover privacy, security and regression impact, and the checks that find them are called during planning | you, 2026-11-13 |
| S14 | Parallel delivery is very important for speed | you, 2026-11-13 |

**What you asked for in this session** (all folded into the plan): a brutally honest review; what a software factory needs; research of how others build it; a comparison with `dg-loop`; privacy and LLM constraints; a human-gated self-improving loop; no stops at browser validation (resolve from the code, end with outcome and decisions, not a checklist); faster code answers without a stale index; epics and large stories broken into per-repo work with criteria and order; parallel delivery; concrete, buildable tasks; and now: trim the over-engineering and strengthen the end-to-end gaps. If by "customer instructions" you meant something else (for example customer-facing product requirements), tell me and I will add it here.

## 2. Where we are (Verified 2026-11-13)

- Plugin version **0.9.0** on branch `chore/remove-driver-cost-slack-jira-epics`, HEAD `087d8e0`: 277 tests pass. Run with `~/Degreed/shipwright/.venv/bin/python -m pytest -q` (no declared dev environment yet, see W6).
- **Built, uncommitted, in two worktrees** (they merge cleanly; each has its own `TODO.md` row):
  - `~/Degreed/worktrees/shipwright-plugin-seta`, branch `feat/no-stop-set-a`, 281 tests: change set A (T8 `ask_classes` in the four playbooks, T3 decision records, T4 `task need-human`).
  - `~/Degreed/worktrees/shipwright-plugin-w12`, branch `feat/w1-w2-guard-gates`, 403 tests: the structural guard (W1), gate commands from the playbook (W2), managed-settings templates, a GitHub admin checklist.
- The README lists three real tickets run (PD-135551, PD-137738, AIDATASCI-5195). `TODO.md` shows more runs and audits (AIDATASCI-5086, AIDATASCI-5116, the redo runs). Not proven end to end by the plugin alone: the browser step, the feature workflow, use by anyone other than the authors.
- The frozen engine `~/Degreed/shipwright` is superseded and kept for reference only.
- These plan files are uncommitted in the main checkout (`~/Degreed/shipwright-plugin/docs`); the two worktree branches do not contain them.
- Two fresh-context reviews found errors; the docs and some built code were corrected. The specs for everything not built have not been built or tested.

## 3. Honest assessment

**Score 5/10 at the start of the review: a good prototype, not production-ready.** Strong: bug triage with a claim recheck, reproduce-first, the four repo playbooks, cross-repo tracing, the live view, small readable skills, a candid README. Weak, as of `087d8e0` (Verified):

- The guard was a regex denylist with common bypasses; the W1 worktree closes them, but a script file, an encoding trick or an unknown tool still gets past it (it is not a security boundary and says so).
- Workflow state is agent-writable (`taskstate.phase_block` exempts `.shipwright/`); gate commands now come from the playbook, the state is still writable.
- No CI for the plugin repo; thin direct tests for hooks.
- No evals: the workflow is checked only by running real tickets.
- The agent still stops and waits for you in places (`ship`, `chief`, `triage`; STOP rules in the reproducer; a Stop hook that blocks once and then allows).

**Compared with `dg-loop`** (the in-repo factory in `Degreed/.claude/loops`; files and activity Verified, internals Reported from its README): the more rigorous engine (a fixed state machine, bounded repair loops, resume, an anti-reward-hacking check, 76 `test_*.py` files counted on `origin/main`, an eval harness, a team owning it), but only the Degreed .NET backend (two recipes, one .NET verifier, needs a .NET 8 SDK). Shipwright covers all four repos, bug triage, reproduce-first and playbooks, but is weaker as an engine. I cannot tell from reading which should be the base; that is the bake-off (section 4).

**What we trimmed, and why (your decision, 2026-11-13).** The first plan was bigger than the evidence behind it (three real runs, one author). Moved to Phase 4, to be built only if a measurement asks for them:

| Cut or deferred | Why |
|---|---|
| Code index (X3 to X8) | A `git grep` takes 0.05 to 1.24 s; the cost is model turns, which `resolve` removes |
| Learning loop beyond notes (W11) | No evals to test a proposed change against yet |
| Stop hook v2 (T5) | Brittle (an assumed transcript format); count real stops after sets A to D first |
| Reviewer report hashing and second pass (W4) | A script cannot prove an agent wrote the report; keep only seeded-defect plans |
| Agent identity (W8) | Needed only when others use it |
| Parallel stages (c) to (e), agent teams (W15) | Experimental and costly; build the minimal pair first |
| A large guard parser (W1) | The sandbox and GitHub rules are the real enforcement; shrink the guard once the sandbox decision is made |
| Extra plan documents and label ceremony | Reading cost |

## 4. The decision gate: which engine

**Bake-off (task D0, protocol in `docs/bake-off.md`, not yet run):** start with 3 tickets you have already shipped (widen to 5 to 8 if it is close), Shipwright and `dg-loop` on the Degreed backend ones, compared on gates passed, human stops, PR quality against the real fix, anything forged or skipped, wall time and tokens (Claude Code's usage reporting). A one-day spike of a minimal `fe-workspace` recipe on `dg-loop` shows how hard a new recipe is.

**Outcomes:** `dg-loop` wins the backend: Shipwright becomes the front door and playbook layer, with its triage, claim recheck, reproduce-first and FE and Python playbooks as recipes or skills there. Shipwright holds: continue, borrowing `dg-loop`'s state ownership, resume and integrity check. Either way the Phase 0 and 1 work helps both.

## 5. Roadmap (one list, in build order)

Status: `built` = done in a worktree branch, not merged; `partly built`; `open`; `deferred` = only if a measurement asks. Types: skill, agent, hook, script, config, test, process. Details are in the appendix named in the last column (A = `docs/improvement-plan.md`, B = `docs/no-stop-plan.md`, C = `docs/code-index-plan.md`).

### Phase 0: decide, make it safe, make state trustworthy
| ID | Task | Type | Priority | Status | Detail |
|---|---|---|---|---|---|
| D0 | Bake-off with `dg-loop`, light (3 tickets first) | process | P1 | **protocol written, not run**: needs a clean Degreed `main` clone, the ticket list, a shell with `~/.dotnet` first on PATH, a valid `NODE_AUTH_TOKEN`, and Pod 4 | `docs/bake-off.md` |
| W1 | Containment: the sandbox decision, managed settings, GitHub merge and push protection, honest README; then shrink the guard to what the sandbox does not cover | config, script | P0 | **partly built** (W1/W2 worktree): structural guard with bypass tests, README line, templates, GitHub admin checklist. Open: the sandbox decision, the GitHub settings (admin), the shrink | A W1 |
| W2 | Gates run from the playbook (done); state out of the agent's reach and an integrity check (need the sandbox); a hook that runs the gates (not `finish_gate.py`) | hook, script | P0 | **partly built**: gate commands from the playbook. Open: the rest | A W2 |
| W6 | CI for the plugin repo, `pyproject.toml`, `shipwright doctor`, hook tests including the bypass list | test, process | P1 | open | A W6 |
| W3 | Atomic writes and locking, fail loudly on corrupt state, before any new writer of state | script | P1 | open | A W3 |
| W7a | Privacy at intake: redact ticket text and logs before the model, strip hidden characters, trim the chief's Datadog tools; before `resolve` and W13 widen the data flow | script, agent | P1 | open | A W7 |

### Phase 1: stop the stops (fixes to existing behavior)
| Set | Tasks | Type | Status |
|---|---|---|---|
| A | T8 ask_classes, T3 decision records, T4 `task need-human` | config, script, test | **built** (seta worktree) |
| B | T6 script part: multi-origin `browser check`, `serve_port`, `browser plan` | script, test | open |
| C | T2 `shipwright resolve` (code, history, notes, ticket in one command) | script, test | open |
| D | T1 rule text in `ship`, `chief`, `triage`, `bug`, `feature`, `pr-review`; T6 agent text; T10 banned-wording test | skill, agent, test | open |
| F | T7 handoff and ending format, T9 stop and decision counts (T11 scenarios are a spec plus unit tests until the harness exists) | script, skill, test | open |
| E | T5 Stop hook v2 | hook, test | **deferred** until the counts from set F show stops continue |

Detail: B.

### Phase 2: measure
| ID | Task | Type | Priority | Status | Detail |
|---|---|---|---|---|---|
| W5 | A small eval harness first (task format, runner, grader, clean worktree per trial), then about 20 frozen tasks, the safety cases (injection, PII leak, secret read) and about 8 seeded-defect plans for the plan reviewer; run per release in CI. Check `claude plugin eval` first (5b) | test, process | P1 | open | A W5 |
| W10 | Extend the existing snapshot with the T9 counts and the post-merge outcome (V4); no new record file, no cost | script | P2 | open | A W10 |
| X1 | Baseline benchmark: grep latency, turns spent on code lookup | script | P2 | open | C X1 |

### Phase 3: strengthen verify, big work, parallel delivery (after D0 and the W5 harness)
| ID | Task | Type | Priority | Status | Detail |
|---|---|---|---|---|---|
| W17 / V1 | Run the repo's own LLM evals in verify when a change touches an ask-class prompt or guardrail path (coach-builder `pytest_llm_eval` and promptfoo, assistant `tests/evals`, Degreed `Category=Evaluation`); record `unverified: needs credentials` instead of stopping | skill, script | P1 | open | A W17 |
| W17 / V2 | A cross-repo check: with both sides built, run `api-verifier` and `acceptance-verifier` against the combined local stack | agent, script | P1 | open | A W17 |
| W17 / V3 | Make the local-stack verification after the PR a recorded step: `task done` needs a pass or an `unverified` with a reason when the playbook has `local_env` | script | P1 | open | A W17 |
| W17 / V4 | A one-line post-merge outcome record (merged unchanged, edited, closed) | script | P2 | open | A W17 |
| W13 | Ticket breakdown by **extending surface-map**: per-work-item repo, layer, criteria, ask-class tags and order; `surface check` gains graph and criteria rules; `surface next [--all]` prints the next ready item(s). No new skill. No Jira writes. The epic scope is an ask-class decision with a default (S8) | skill, script, test | P1 | open | A W13 |
| W14 | Plan-time impact: a required `## Impact` section (privacy, security, regression, rollout) **only when the plan touches an ask-class path**, with the repo's privacy and security lens called at plan time; `task plan-review` refuses such a plan without it | skill, script, test | P1 | open | A W14 |
| W15 | Parallel delivery, minimal: (a) parallel read-only work (text edits, can start with Phase 1); (b) backend and frontend built in two worktrees with one contract file, then the V2 check, each worker verified by the chief | skill, agent, script, test | P1 | open | A W15 |
| W16 | Repo readiness (needs repo admin): required checks that name real jobs, coach-builder's non-blocking tests, assistant's missing CI, PR bots that rewrite PR descriptions, the unpinned write-access workflow, flaky tests | process, config | P1 | open | A W16 |
| W7b | Retention, provider terms and a data classification (start from `Degreed/.claude/loops/docs/DATA-HANDLING.md`) | process | P1 | open | A W7 |
| W4 | The plan reviewer: seeded-defect plans only (the plans live in W5) | test | P2 | open | A W4 |

### Phase 4: deferred (build only if a measurement from Phase 2 asks)
| ID | Task | Why deferred |
|---|---|---|
| T5 (set E) | Stop hook v2 | count stops first |
| X3 to X8 | Thin commit-pinned code index | X1 will show whether searching is the problem |
| W11 | Learning loop beyond manual notes | needs the eval set |
| W4 rest | Review report hashing, second pass | not provable by a script |
| W8 | Agent identity | only when others use it (blocked on `dg-loop`'s PD-136570) |
| W15 (c) to (e) | Contract-first for dependent items, change requests, agent teams | experimental and costly; measure the minimal pair first |
| W3b | `argparse`, splitting `_task_cmd` (325 lines at HEAD) | not blocking |
| W9 | Narrow the scope after the bake-off; delete what Claude Code does natively | needs D0 |

### 5b. Native-first checks (S1): look before building
| Planned | Native candidate | Status |
|---|---|---|
| W5 eval runner | `claude plugin eval` (named in the Claude Code guide; not read) | to check |
| T5 ask detector | hook handler types `prompt` and `agent` (listed in the settings reference) | to check, if T5 returns |
| W15(b) worktrees | subagent `isolation: worktree` next to `shipwright worktree new` | to check |
| W15 later stages | agent teams (experimental, `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`) | read, pilot later |
| W11 memory | Claude Code auto memory and CLAUDE.md | to check, if W11 returns |
| T2 `resolve` | the built-in Explore subagent and Grep; `resolve` adds history, notes and ticket | keep, but check |

## 6. Decisions

**Settled:** W1 and W2 go first (you chose, 2026-11-13). Trim the speculative machinery and strengthen the end-to-end gaps (you chose, 2026-11-13).

**Open:**
1. **The sandbox (W1).** The plugin's own commands need tokens inside it (`shipwright triage start` reads `JIRA_API_TOKEN`; `gh pr create` uses the GitHub login). Deny them and the workflow breaks; exclude those commands and they run with full access. Which trade-off?
2. **Repo admin access** for W16 and the GitHub side of W1.
3. **Pod 4:** `dg-loop`, `.claude/loops/docs/RECIPE-OWNERS.md` and the agent-identity ticket PD-136570.
4. **Data classes** that may reach the model provider, and under what contract (W7b).
5. **Marketplace repo:** it lives under a personal account; the managed-settings README says it must move into the Degreed organization before a team rollout.
6. **Customer instructions:** confirm what you meant (section 1).
7. **Breakdown (W13):** confirm the size rule (more than one repo, or more than three work items), and tell me how epics link their children in Jira here.
8. **S8 and scope:** W13 treats the epic scope as an ask-class decision with a default, not an approval. Confirm.
9. **Bake-off tickets and who runs it** (`docs/bake-off.md`).

## 7. Appendices

- `docs/improvement-plan.md`: the review, workstreams W1 to W17 with problem, approach, references, done-when and a session brief each. Items that section 5 defers say so here and in their headings.
- `docs/no-stop-plan.md`: tasks T1 to T11, change sets A to F, with files, exact behavior, hook and script specs, tests.
- `docs/code-index-plan.md`: the measured grep timings, the industry research on index freshness, tasks X1 to X8 (X3 to X8 deferred).
- `docs/bake-off.md`: the bake-off protocol, scoring sheet and machine checks.
- `docs/research/software-factories.md`, `expert-agents.md`, `layers.md`: earlier research notes. `docs/research/other-factories.md`: reviews of superplane, zeroshot and loki-mode.
- `docs/design.md`, `docs/local-stack-setup.md`: current design and local stack setup.

## 8. Change log of this file

- 2026-11-13: extracted `TASKS.md` (repo root), the short ordered work list for agents: T-00 to T-10, with the rest listed as Later.
- 2026-11-13 (trim and strengthen): moved the code index, learning loop, Stop hook v2, reviewer hashing and second pass, agent identity, later parallel stages and the guard shrink to Phase 4; narrowed W14 to ask-class paths and W15 to a minimal backend and frontend pair; made the bake-off start with 3 tickets; added W17 (V1 to V4: LLM evals in verify, a cross-repo check on the combined stack, recorded local-stack verification, a post-merge outcome record) from the end-to-end gap walk.
- 2026-11-13 (revision after the whole-plan review): renamed the standing rules S1 to S14; reordered the roadmap; folded W13 into surface-map; made W4 the single owner of the reviewer mechanism; added W16 and the native-first list; removed cost recording and unattended leftovers; corrected wrong claims.
- 2026-11-13: bake-off protocol written; its first draft wrongly said .NET SDK 8 was missing (it is at `~/.dotnet`).
- 2026-11-13: W1 and W2 first, as you chose; reviewed superplane, zeroshot and loki-mode.
- 2026-11-13: added S13 and S14, W14 and W15; plan-reviewer hardening; W13; no-stop tasks rewritten after a fresh-context read; created, consolidating the plan documents, research, the `dg-loop` comparison and the standing rules.
