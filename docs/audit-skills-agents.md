# Audit of skills and agents for misleading instructions (2026-11-10)

Method: a mechanical check of references (commands, skill and agent names, file paths), then an independent reviewer agent (fresh context, Sonnet) read all 19 skills and 15 agents and checked claims against `sw.py`, `taskstate.py`, `route.py`, `prompt_hint.py`, `guard.py`, `swdriver.py`. I re-verified the high findings in the code before fixing.

## Fixed in this commit
| # | Finding | Fix |
|---|---|---|
| 1 | `plan` told the model to run `task init` again, which overwrites recorded triage, research, surfaces and route | Step now says the task already exists; never re-run init |
| 2 | `triage` allowed signing in with credentials given in chat, against every other file | "never sign in, never take a password; wait until they have signed in" |
| 3 | `ship` (and the prompt hint) started a delivery for "investigate PD-1" | `ship` decides first: investigate-only goes to `shipwright:investigate`; hint updated |
| 4 | `implement` and `chief` ordered review/verify/blast-radius differently from the code | Both now follow the code: gates, verifiers, UX, blast-radius plus drift-check, review last |
| 5 | `triage` never said to run `shipwright task triage`, so every edit stayed refused for a bug | Final step records it once the human accepts the cause |
| 6 | `investigate` said to choose repos before and after tracing | Pick, check out, trace, then conclude |
| 7 | `triage` vs `investigate` unclear | Descriptions say which to use |
| 10 | `interrogator` "different model" claim is false (same model as the author) | Claim replaced with "fresh context" in interrogator, chief, implement |
| 11 | Interrogator run was unconditional in the skill, conditional in code | Only when `shipwright task show` lists it |
| 12 | `plan` never ran `plan-reviewer`, but `task approve` refuses without it | Plan-review step and command added |
| 13 | `plan` inputs omitted the surface map | Added |
| 14 | `plan` said repo skills win over anything, even the hard rules | "except the hard rules" |
| 15 | `research` description said "any feature", body said only new capabilities | Description matches the body |
| 18 | `repo-mapper` had an undocumented second job | Named in the description |
| 21 | `dotnet-build` pointed at `dg-jira-to-pr` | Removed; never use a repo skill that pushes, opens a PR or writes to Jira |
| 22 | Six agents told to "write" an output file while Write is disallowed | One line: the output file is the one permitted write, via a Bash redirect |
| 9 | `rca` is triage-shaped but also feeds investigate | Investigate-mode paragraph added |
| low | `chief` checkpoint kinds omitted `proposal` | Added |

## Not fixed yet (structural, needs a decision)
- #8 `investigate` is one 14 KB skill doing five jobs (bug proposal, change proposal, inventory, cross-layer dialogue, knowledge notes); split 4b and 4c out.
- #16 `triage` still uses the question tool in interactive mode and a checkpoint headless (now stated), but its flow is longer than the chief's.
- #17 who loads the layer skills (the chief puts their rules into the implementer brief?) is still implicit.
- #19 `understand` / `repo-mapper` / `surface-map` / the investigate change proposal overlap; #20 `figma-verify` and `design-verifier` both record the design check.
- Low: `rca.md:16-17` garbled sentence; reviewer/interrogator verdict words differ from `task review`; `drift-check` has a second job; `--route TICKET.md` source not stated.
