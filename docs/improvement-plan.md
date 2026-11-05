# Shipwright improvement plan (written 2026-11-05, after two days of work)

Based on: five recorded runs (`docs/e2e-simulation-2026-11-05.md`), the plugin audit, the ai_native comparison (`docs/ai-native-comparison.md`), and the research (`docs/research/layers.md`).
Every item names the evidence that motivated it, what changes, and how we will know it worked.

## Where we honestly are
- **Proven:** the hooks enforce order under Claude Code's real protocol; reports and citations are machine-checked; four full deliveries and a live terminal trigger ran; about ten real bugs were found by running it and fixed.
- **Not proven:** any real person using it on a real ticket (every approval so far was simulated); the Angular and .NET layers on their real repos; the Figma path with a real file; a full local stack; the Slack and Jira listeners against the real services.
- **Weak spots:** cost (about $2 to $5 for a two-line change with every agent running), prompt weight (agents and skills about 85,000 characters; `chief.md` alone 13,000), one 1,786-line `sw.py`, no CI on the repo, no measurement of which agents earn their cost, and citations that can drift from the repos they cite.

## Principles for the next phase
1. **Measure before adding.** No new agent or skill until a scorecard says what the current ones cost and catch.
2. **Real use beats more features.** Every wave ends with a real run, not a unit test.
3. **Cut as much as we add.** Anything unused in the scorecard is merged or removed.
4. **Nothing is silently trusted.** Citations, line numbers, costs and "verified" claims must be re-checkable.

## Wave 1: measurement and hygiene (no dependency on anyone; about a week)
| # | Item | Evidence | Done when |
|---|---|---|---|
| 1.1 | **Scorecard**: `shipwright scorecard` reads each task's state and run files and reports per task: phases and time, cost, turns, agents spawned (and which findings each produced), fix rounds, gates, human interventions, approvals | The earlier design promised it; we have no data on which of 15 agents matter | One report for the last 5 runs; usage table per agent and skill |
| 1.2 | **Usage telemetry**: record every agent and skill invocation per task (a hook or run-stream parser) | Cost and prompt weight cannot be tuned blind | Telemetry appears in the scorecard |
| 1.3 | **CI for the plugin repo**: a workflow running the tests, `claude plugin validate`, a JSON and playbook check, and a version-agreement check | There is no `.github` at all; a broken push would go unnoticed | Red CI on a deliberately broken commit; green on main |
| 1.4 | **Guard red-team**: a test suite of 50 or more bypass attempts (quoting tricks, `sh -c`, aliases, `gh api`, env var paths, here-docs) against `guard.py` | The guard is the only non-bypassable-by-model layer; its regexes have only been tested on a handful of cases | Known bypasses either fixed or listed as limits in `design.md` |
| 1.5 | **Playbook freshness**: a scheduled check that re-verifies every citation and quote against `origin/main` and opens a report when a line moves | A citation was already off by one (line 97 vs 98) | Report lists stale entries; quotes required for rules and gates, not only conformance |
| 1.6 | **Remove overlap**: merge `delivery` into `epic`; drop the unused `profile` commands; trim `chief.md` to what only it knows (phase text lives in `taskstate.phase()`) | Audit items 8, 7 and 12 | `chief.md` under 8,000 characters; tests still pass |
| 1.7 | **Split `sw.py`** into modules (tickets, tasks, reports, playbooks, design, epic, stack) behind the same CLI | 1,786 lines mixing seven concerns | Same 180 tests pass unchanged |

**Wave 1 exit check:** the scorecard exists and CI is green.

## Wave 2: real use (needs people and access; this decides whether the project is worth continuing)
| # | Item | Needs | Done when |
|---|---|---|---|
| 2.1 | **Five real tickets, three repos, real approvers**, run through the terminal trigger (`Use shipwright on KEY`) | You choose tickets; approvers do the approving | Scorecard for all five; each approver says what slowed them down |
| 2.2 | **Local stack run for real** (`shipwright stack up` then browser verification) | The four credential steps | One UI change verified against a real local stack; the shared-database caution observed |
| 2.3 | **Real Figma file** through `figma-verify` | Figma plan, seat, tolerance | Design check on a real component, with the rate limit measured |
| 2.4 | **Managed-settings pilot** | Marketplace repo moved into the org; one pilot machine | The plugin cannot be disabled; the `command`-source question answered |
| 2.5 | **Slack and Jira listeners against the real services** | Slack token, approver lists, a test channel and label | A ticket label starts a run and a thread reply answers a checkpoint |

**Wave 2 exit check:** targets for v1.0 below are measured, not assumed.

## Wave 3: improve what Wave 2 shows (decided by the scorecard, not by guesses)
Candidates already supported by evidence:
- **Cost:** model tiering per agent (for example reviewers on Sonnet unless the tier is standard), a lighter default path for tiny changes, and caching knowledge packs across tasks. Target below.
- **Adopt from ai_native** (read, judged useful): existing-pattern inventory in `surface-map`; a dependency-impact matrix and migration-risk checklist in `blast-radius` and `sql-build`; a user-directive conflict gate; multi-model scoring of plan alternatives.
- **Use ai_native's experience test skills** as the acceptance check for Maestro work once a stack runs (playbook entries exist, not yet run).
- **Parallel competing approaches** in the plan phase, only if real tickets show the need.
- **Pack completeness**: a second fresh agent samples a pack against the code (the one gap no checker can close).
- **Watches** (scheduled read-only investigation and post-deploy monitoring), only if asked for.
- **Safety**: a per-run sandbox (container or restricted worktree) for unattended runs; a short threat model.

## Targets for calling it v1.0
- At least 5 real tickets across at least 3 repos, each with a real approver, ending in a reviewed draft PR.
- Median cost for a small change at or below $1.50 and for a standard change at or below $5, measured by the scorecard.
- No hook or guard bypass in the red-team suite that is not documented as a known limit.
- At least 80 percent of fix loops resolved within the 2-round limit; every unresolved one escalated to a human with evidence.
- Every agent and skill that stays has a measured catch or use; the rest are removed.
- CI green, the plugin installable from a marketplace, and a "first 30 minutes" guide that a new developer followed without help.

## What I would do first
1.1 and 1.2 (the scorecard and telemetry), then 1.3 (CI), then 1.4 (guard red-team): together about two days, no one else needed, and they tell us what to cut. In parallel, you pick the first real ticket for 2.1.

## Risks to the plan
- The scorecard may show most agents are rarely decisive; that is the point, but it means removing work we are proud of.
- Real approvers may find the checkpoints too heavy; if so the fix is fewer checkpoints, not more tooling.
- The strongest verification needs an environment that only some machines have; that limits who can run the full flow.
