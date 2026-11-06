# H2H-1: one bug, four runs (2026-11-05)

A test-isolation bug in degreed-coach-builder (`test_other_providers_unchanged` fails when Azure settings are in the environment). Same ticket (`TICKET.md`), same answers (`ANSWERS.md`), same base commit (`BASE_SHA`). Approvals in the Shipwright runs came from a labelled simulated approver, `sim-approver`.

| Run | Cost | Time | Agents | Diff |
|---|---|---|---|---|
| Plain Claude Code (C) | $0.14 | 48 s | none | `diff-C.patch` |
| ai_native `/build-feature` (B, pipeline not used) | $0.22 | 54 s | none | `diff-B.patch` |
| Shipwright before the router (A) | $5.93 | about 33 min | rca, claim-verifier, plan-reviewer, implementer, independent-reviewer, interrogator | `diff-A.patch` |
| Shipwright with the router (A2) | $0.88 | 12 min | implementer, independent-reviewer | `diff-A2.patch` |

`verify.py <clone>` is the independent check (changed files, the target test in four environment states, mutation check, original assertions kept, conformance). All four passed it.
A stricter pollution test (all of `LLM_OPENAI_API_KEY`, `LLM_ANTHROPIC_API_KEY`, `LLM_GOOGLE_API_KEY` and both Azure deployment names set) separated them: A and A2 passed the whole file; B failed 2 tests and C failed 3.

Limits: one ticket I wrote, one run per arm, a simulated approver, ai_native without its MCP servers and without using its own pipeline, and the verifier was written by the same person who built Shipwright and missed the `LLM_*` pollution case at first. Treat this as indicative only; see `docs/standalone-plan.md` (workstream G) for a fair benchmark.
