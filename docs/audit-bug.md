# Audit: what a senior engineer does on a bug, and what Shipwright has (2026-11-06)

Purpose: stop finding gaps one question at a time. This lists every step of handling a bug, marks each as built and proven, built but unproven, or missing, and names the file that implements it. Same audit to follow for task, story and epic once this one is agreed.

Status key
- **Proven**: it ran on real code in a recorded run, with a simulated approver (no run has had a real approver) and passed an independent check.
- **Built**: code exists and unit tests pass, but it has not run on a real ticket in a real environment.
- **Partial**: some of the step exists; the missing part is named.
- **Missing**: nothing implements it.

"Proven" here means H2H-1 (a test-isolation bug, one file) or the earlier real coach-builder bug, both single-repo. **No bug that crosses repos has been run.**

## The steps

| # | Step | Status | Implemented by | What is missing or weak |
|---|---|---|---|---|
| 1 | Read the ticket (type, steps, expected vs actual, attachments); treat the text as untrusted | Built | `fetch_ticket`, `triage start` in `scripts/sw.py` (Jira CLI, read-only) | Exercised with a fake Jira CLI in tests and for a read-only epic read; attachments are listed, not downloaded |
| 2 | Decide how much process the ticket needs | Proven (n=1) | `route_for`, `scripts/route.py`, driver budget | Measured on one ticket (H2H-1: $5.93 to $0.88). Classes and budgets are guesses; a vague ticket stays standard |
| 3 | Decide which repos are involved | Built | `skills/triage` step 2 (the model decides; asks you if unclear), `find_repos` | Wired 2026-11-06: triage runs the route map on the checkouts and `rca` starts from its chains. Not yet proven on a real ticket |
| 4 | Trace the request end to end (UI call, .NET action, route constant, Python route, store) | **Partial, new** | `scripts/routemap.py`, `shipwright trace routes|find` (uncommitted, no unit tests yet) | Joins by path strings only. Wired into triage and `rca` (2026-11-06), not yet proven on a real ticket. Does not follow DB, Redis, SSE streams or GraphQL. FE: 201 of 1,021 calls unresolved. assistant: 2 of 20 routes unresolved. The .NET controller-to-orchestrator hop is a naming guess |
| 5 | List candidate causes, ranked, each with evidence | **Partial** | `agents/rca.md` (at least two competing explanations, a 1-5 "how sure" ladder); `lint_report` refuses a root cause with no competing explanation | No ranked candidate list across repos and layers, and it does not start from the trace. No "recent change on these files since the report" step |
| 6 | Have someone try to refute the leading cause | Proven | `agents/claim-verifier.md`, at most 2 rounds (`MAX_VERIFIER_ROUNDS`) | Ran in the recorded bug runs. Only as good as the claim it was given |
| 7 | Ask the human what the code cannot answer, once, in their words | Built | `skills/triage` step 5; `lint_report` refuses an answer without a named person | Never run with a real human |
| 8 | Reproduce it | **Partial** | `agents/reproducer.md` (browser through agent-browser, API call, or a test; read-only; a session a person signed in) | Test-level reproduction proven. Browser and API reproduction of a real bug on staging or a local stack: not run |
| 9 | Probe the API path layer by layer to find where behaviour first diverges | **Missing** | none (`api-verifier` runs only after a fix) | Designed in `docs/standalone-plan.md` and the trace discussion; needs the local stack and the dev login |
| 10 | Write the triage report and have it checked | Proven | `lint_report` (cited files and lines must exist, verdict must match the reproduction, high confidence needs evidence) | It proves citations exist, not that the right place was found. That is why step 20 matters |
| 11 | Write the failing test first | Proven | `agents/test-author.md`; `task repro-test` refuses a passing test; `phase_block` limits edits to test files until it is recorded | Same-layer only: a bug that needs a cross-repo test is not covered |
| 12 | Plan, have it reviewed, get the human's approval | Proven (simulated approver) | `skills/plan`, `agents/plan-reviewer.md`, `task approve` | Skipped on the light route by design |
| 13 | Fix, inside the approved scope | Proven | `agents/implementer.md`, briefs, the scope hook | none known |
| 14 | Check the fix: gates, diff, conformance rules | Proven | `task gates`, `conformance_violations`, 16 cited rules | Rules cover only what was written; a red baseline is handled by change-scoped gates |
| 15 | Verify end to end in a running environment | **Partial** | `agents/api-verifier.md`, `agents/acceptance-verifier.md`, `skills/local-verify`, `stack_up` | The local stack starts and answers; a verifier has not run on it. A UI pass today rests on a screenshot |
| 16 | Search for the same fault elsewhere | Built | instructions in `implement`, `plan` and the reviewer (list every place the change must reach; check callers; only change code shown to be alive) | An instruction only: nothing checks that the search was done. The proposal checker now requires a liveness entry for the origin and each named location |
| 17 | Blast radius and regression | Built | `skills/blast-radius`, `skills/drift-check`, `task blast-radius` | Static reachability only; cross-repo contract drift is not detected |
| 18 | Independent review | Proven | `agents/independent-reviewer.md`; `agents/interrogator.md` on high-risk | Reviews the diff, not the trace |
| 19 | Hand off and open a draft PR on request | **Partial** | `open_draft_pr`, `pr_update`, `evidence_block` | A draft PR needs a named human (probed). The evidence block has no "how to test locally" section (probed); never merged or deployed by design |
| 20 | Know whether triage found the right place | **Missing** | none | Needs the closed-bug replay below. This is the measurement we lacked |
| 21 | Stop and ask when stuck or over budget | Built | `task fix-round` (2 rounds, then escalate), driver budget checkpoint | Per-leg cost cap only |
| 22 | Remember what went wrong | Built | `shipwright lesson add|list` | Nothing checks the lessons change behaviour |

## Counts (22 steps)
- **Proven: 8** (steps 2, 6, 10, 11, 12, 13, 14, 18). All single-repo, all with a simulated approver; step 2 is one ticket.
- **Built, unproven: 6** (steps 1, 3, 7, 17, 21, 22).
- **Partial: 5** (steps 4, 5, 8, 15, 19).
- **Missing: 3** (steps 9, 16, 20).

## How these statuses were checked
Each row has an executable probe in `tests/audit_bug.py` (run `python3 tests/audit_bug.py`; `AUDIT_REAL=1` adds counts from the real clones; `--write docs/audit-bug-probe.md` saves the table). It runs on fixtures with the real CLI and checkers, no model calls, and `tests/test_audit_bug.py` fails if a probe and this table disagree. Probing changed this doc once: step 19 was "Built" and is Partial because the PR evidence block has no how-to-test section.
What the probes do not show: that a step works on a real ticket, or how good its output is. "Proven" still means the recorded single-repo runs, not the probes.

## What this says
The expensive, visible machinery (approvals, gates, citations, reviews) is the proven part. The investigation steps that find the cause (3, 4, 5, 8, 9, 16) are the weakest, and there is no measure of whether they succeed (20). That is the order to fix.

## Proposed order
1. **Step 20 first, as a measurement.** Replay closed bugs whose fix is already merged: give only the ticket and the pre-fix commit, run triage, and check whether the file that was actually fixed is in the top 3 candidates. Include at least 3 cross-repo bugs and 3 single-repo bugs. Needs: a list of closed bug tickets with their fix commits (the user or the repos' history can supply them). Without it, the steps below are guesses.
2. **Steps 3, 4, 5:** unit-test `routemap.py`, feed the trace into triage, and have `rca` rank candidates from it. Keep it deterministic where possible, so the cost stays near zero.
3. **Steps 9, 15, 8:** boundary probes and verification on the local stack, with the dev login you allowed for local runs.
4. **Step 16:** a same-pattern search.
5. **Step 19:** the "how to test locally" PR section.

## Decisions needed
1. Which closed bug tickets, with their fix PRs, to use for the replay (at least 6; mix of cross-repo and single-repo).
2. Agree this audit's rows and statuses, then repeat it for task, story and epic.
