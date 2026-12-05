# Plan standards

Adapted from the Elephant-Goldfish Model (Apache-2.0, see THIRD_PARTY_NOTICES.md). A plan is checked against these before it is recorded and the build starts.

## The test
A competent engineer, or a fresh agent session, who does not know this codebase could read the plan and produce the right
change on the first attempt, without guessing, asking, or making design choices.

## Alternatives Rule (feature or design work)
Do not propose a single path. Show the other viable designs and why each was rejected, with concrete technical or scope reasons
(complexity, cost, performance, scalability). Do not blame a rejection on a named person unless you link their issue, discussion or PR.
Include: problem, goals and non-goals, proposed architecture, alternatives considered, risks and mitigations (failure modes,
security, scale limits). A small bug fix with an accepted triage report is exempt: its fix direction is the plan.

## Zero-Decision Rule (every plan)
The plan leaves no design or architecture choice to the implementer. If the implementer would have to pick a schema, design an
API path, choose a dependency or decide an edge case, the plan fails: decide it now and write it down as a default (`task default`), or use the person's answer from the one question round (an ask-class decision is asked there, before the plan is recorded); never leave it open.
The plan states: exact repo-relative files to create, modify or delete (this becomes the scope allowlist; a glob only for generated
output); the precise change per file; phases that each leave the code building and testable; the test cases (happy and edge)
that will be written; the new public names (inputs, outputs, selectors, exported symbols, i18n keys), checked against the repo's naming rule, with a name the rule does not settle asked in the question round (a rename after the push costs a new commit, since force push is blocked); and the checkable acceptance criteria.

## Zoom-out check (before approval)
- **Context:** can a reader tell what we are achieving and why? If not, resolve it from the ticket and the code, write it into the plan, or record the gap as a default.
- **Root problem:** the plan fixes the cause, not a local band-aid, and fits the project's stated architecture.
- **Simplicity:** no speculative features (YAGNI), no optimisation before a proven bottleneck, the fewest components on the data path,
  no architectural dead end.
- **Altitude:** architecture, interfaces and data flow at plan level, not helper functions or loop variables.
- **Placement:** the new logic lives in the right layer; prefer a structural fix in the root component over a clever workaround.
- **Reuse:** searched the codebase for existing utilities and patterns first; uses platform standards over bespoke code; flags
  known anti-patterns (bypassing auth, hard-coded deployment config).
