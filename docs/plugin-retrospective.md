# Plugin retrospective: what each part is, whether anything uses it, what to do (2026-11-10)

Evidence: command, agent and skill use counted from the 7 run logs that kept their raw output (of 17 driver runs; the rest kept only events), the usage and audit documents, and the runs themselves. Limits: a small sample; skills are loaded as instructions, so the log shows no `Skill` calls and skill use is unmeasured; UI and end-to-end stages never ran.

## Scale
About 5,500 lines of Python (sw.py 1,943; investigate.py 595; swdriver.py ~560; routemap.py 474; contract.py 263; scout.py 245; taskstate.py 232; bench.py 204; and smaller hooks), 19 skills, 15 agents, 319 tests, 17 driver runs, $39.55 reported.

## What the runs actually used
| Count | Command or agent | Reading |
|---|---|---|
| 14 | `triage check` | the report checker: heavily used, but it rewards form (audit and retrospective) |
| 13 | `lookup release` (git history and first release) | the recent-change question: used every time, clear value |
| 13 / 11 | `task show`, `checkpoint` | the state machine and the stop-for-a-human mechanism work |
| 10 | `trace` | route chain across repos; the payload comparison caught the SourceLanguage gap on one route |
| 8 | `proposal check` | checker for the proposal; same form-over-correctness caveat |
| 8 | `lesson` | lessons memory, read at start; value unmeasured |
| 8 / 7 | `task surfaces`, `task triage` | delivery flow steps |
| 5 / 4 | `checkout`, `scout` | `checkout` clearly useful (seconds, no fix leak); `scout` used, value unproven |
| 4 each | `task approve`, `repro-test`, `gates` | approval, failing-test-first, real exit codes: worked in the dry runs |
| 2 | `task plan-review`, `blast-radius` | plan review caught 3 blocking issues on PD-135551 |
| 1 | `knowledge check` | new; used once |
| agents | claim-verifier 5, test-author 3, implementer 3, rca 2, plan-reviewer 2, independent-reviewer 2, interrogator 2 | the investigate and build agents run; reproducer, researcher, repo-mapper, acceptance/api/design verifiers and ux-critic were not exercised in these logs |

## Verdict per part
| Part | Verdict | Why |
|---|---|---|
| Decision layer (`route.py`) | keep | cut cost; small |
| Safety hooks (`guard`, `scope`, `finish_gate`, `taskstate`) | keep | enforce never-push, scope, approvals, gates; the stop gate now also asks for notes |
| `checkout`, `lookup`, `triage start` | keep | cheap evidence access; attachments and comments now read |
| `trace` (+ `contract` payload comparison) | keep, watch | used 10 times; payload comparison proved on one route only |
| Knowledge layer (notes, check, hook, learn skill) | keep, measure | built this week; effect not measured |
| Driver (`swdriver`) | keep, fix | budget cap fixed (c12d0fa); still needs live cost and one flow |
| `proposal check`, `triage check` | simplify | keep "cited lines exist" and the independent claim-verifier; drop form rules that did not catch wrong answers |
| `scout`, `routemap` | review | regex readers; used but unproven; candidate to replace with a skill habit |
| `capabilities` | candidate to cut | never seen used in the logs |
| `bench` | run once or cut | built, never run |
| `jira_listener`, `slack_bridge` | park | never used |
| `sw.py` (1,943 lines) | split, started 2026-11-10 | ticket intake, checkers, profiles and shared constants moved out (now 1,323 lines); task state, PR, stack, delivery and main remain |
| Skills and agents | audited | 22 findings, 18 fixed (docs/audit-skills-agents.md); structural items open |
| UI and E2E agents and skills | unproven | not exercised; do not claim them |

## Recommended order
1. Finish the driver (live cost, one flow from approval to build), then publish 0.5.1.
2. Replace the form-only rules in the two checkers with the citation and quote checks.
3. One small measured run (held-out tickets, with and without the notes and payload comparison) to decide `scout`, `routemap`, `capabilities` and `bench`.
4. Split `sw.py` once the cuts are decided.
