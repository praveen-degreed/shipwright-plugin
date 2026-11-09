# Retrospective: what failed this week, and who caused it (2026-11-09)

Purpose: ownership, not blame. For each failure: the evidence, who or what caused it, and what changes. "Claude" means the assistant that did the building; "direction" means how the work was steered; "environment" means things neither of us controls.

| # | What failed | Evidence | Cause | Change |
|---|---|---|---|---|
| 1 | Built machinery before a baseline | Benchmark (646 cases, scorer) built and never run; 18 skills, 15 agents, 300+ tests, yet one head-to-head showed plain Claude's PRs more complete (PD-137744) | Claude: kept adding features instead of measuring; direction: broad goal ("small to big, each layer") let scope grow | Measure on held-out tickets before adding anything |
| 2 | Rules shaped by one ticket | "restore" and "origin" rules written after PD-137545; the user warned this twice | Claude (did it despite the warning) | Judge every rule on tickets it was not written for |
| 3 | Checkers reward form, not correctness | Missed `QuizHelper` line passed every check; checks are citations, dates, required fields | Claude (design) | Keep only: cited lines exist, an independent claim-verifier |
| 4 | Wrong or unverified statements | Commit date used as production date; "never quantified" (it had been); "already delivered" guessed; "proven" for things tried once | Claude | Say what was measured and how; label guesses |
| 5 | Destructive shell mistake | `rm -rf /tmp/$3` with an empty variable wiped /tmp (zsh does not word-split); a similar slip later | Claude | Validate variables, mktemp; memory note saved |
| 6 | Rewound checkout took 10+ minutes on a 1.8 GB repo | PD-137744 first attempt; the user noticed, I did not | Claude (heavy design, never tried on the big repo); the investigator also spent turns reading files it did not need | Plain local `origin/main` checkout (9 s); put ticket and steps in the prompt |
| 7 | Ticket attachments and comments never read | `triage start` listed attachments "not downloaded" and ignored comments | Claude: treated a CLI limit as fixed instead of trying the REST login that was already configured | Fixed (download + comments + link details) |
| 8 | Too much planning and documentation | Scratchpad, gap lists W1-W10 and G1-G20, HTML architecture pages, a 9-stage questionnaire | Shared: the user asked to plan with discussion first; Claude turned that into long documents and a questionnaire instead of short decisions | Short decisions, then build and measure |
| 9 | Too many parallel threads | Voice mode, agent teams, EGM, research agent, Datadog, benchmark, feature runs | Shared: ideas were welcome, but Claude did not sequence or push back | One thread at a time; park the rest |
| 10 | Scripts that replicate Claude's own reading | scout, routemap, contract, capabilities: ~1,100 lines of regex readers, each covering one pattern | Claude (design) | Replace with short skill habits; keep only evidence access, decision layer, safety, measurement |
| 11 | No Degreed experience in the loop | The misses were repo habits (mappers drop fields, language is passed explicitly) | Design gap (nobody's fault, but Claude's to have seen earlier) | Look at similar past fixes and their review comments first (skill text, no code) |
| 12 | Success claims were too generous | "Right cause every time" while the recommended fix was wrong once; option C in the second run would not work | Claude (scoring only the cause) | Score cause, files, fields and a working fix separately |
| 13 | Cost visible only after a leg ended | Stopped run showed $0.00 | Claude (driver design) | Report progress and cost during long steps |
| 14 | Tools not available | Foundry blocks voice mode and the advisor; Datadog and Atlassian MCPs need sign-in | Environment | Work with what exists; ask the user to sign in only when needed |

## What the user's steering did well
- Caught tuning on one ticket, measurement bias, wasted tokens and the slow checkout before they cost more.
- Gave the right goal: a fellow developer that finds, proposes, asks, builds, reviews, tests and waits for the merge.

## What the user's steering made harder
- Wide, shifting scope (a rule per ticket type, then lifecycle, then tools) without a single success measure. Claude should have asked for one early: "right file and fields on N past tickets".

## Rule for next week
One measurable target, one thread at a time, no new script unless a measured miss needs it, and every claim says how it was checked.

## Update 2026-11-10: after the first full-cycle runs (PD-137744 dry run, PD-135551)

Evidence: PD-137744 dry run (investigate, approve, failing test, 2-line fix, gates, reviews; $5.44 vs $4 cap); PD-135551 (investigate $3.42, plan with 3 blocking plan-review findings fixed, build running); skills and agents audit (22 findings, docs/audit-skills-agents.md); usage across 17 driver runs, $39.55 reported.

### Gaps
| # | Gap | Fix | Status |
|---|---|---|---|
| G-a | Investigation and build are separate runs joined by hand | `swdriver build FROM_RUN --repo --by --text`: records the approval on the investigation, prepares an isolated local copy (no remote), carries the proposal, sets the build tools and citation root, starts the delivery; refuses without words, wrong state, non-approver or a second time | **fixed** (driver + 3 tests); first real use pending |
| G-b | Budget cap holds per leg, not per run ($5.44 vs $4) | `total_budget`: legs share the run's budget; a leg is capped to what is left; a run at its total asks the human | **fixed** (driver + test) |
| G-c | Cost and progress invisible until a leg ends | Driver writes `live` (estimated cost, tool calls, last action) every 15 s; `status` and `list` show `~$` while running; the real cost replaces it at leg end. Estimate checked against 6 real runs: -19% to +22% | **fixed** (driver + 2 tests) |
| G-d | `surface-map` writes into the real ~/.shipwright, breaking isolation | Skill text now uses $SHIPWRIGHT_HOME | **fixed in the skill; confirm what path the scripts read** |
| G-e | No real-model check for prompt or behaviour changes | Name an environment with a person, or a small eval harness; until then say "not run" in every PR | open |
| G-f | Production evidence (Datadog, DB) needs a person's sign-in | Keep emitting the exact query; wire the MCP when signed in | open |
| G-g | Structural skill issues from the audit (investigate split, understand/repo-mapper/surface-map overlap, layer-skill ownership) | Decide and split | open |
| G-h | Nothing measured (notes, payload comparison, Ponytail rules, benchmark) | Small held-out run | open |
| G-i | 7 local commits unpublished | Bump 0.5.1, push, update install | open |
| G-j | Only we have used it, on tickets we chose | A real ticket from someone else | open |

### Mistakes (Claude)
Built before measuring and tuned on single tickets; checkers rewarded form; unverified or wrong statements; 22 instructions contradicting the code (written and never audited until asked); silent runs (my watcher filtered only the chief's lines); heavy rewound checkout; the `rm -rf /tmp/$3` wipe; claimed Ponytail coverage of the implementer agent before doing it.

### Learnings
1. Claude reads code well; our value is access, history, cost control, safety, approvals and a record.
2. A stranger lacks experience: sourced notes checked against the code help more than extra process.
3. Verification must come from someone other than the author: an independent reviewer found 22 skill problems; plan review caught 3 blocking plan issues; the quote check caught a wrong quote.
4. For an unreproducible bug, an honest "cause medium confidence, call ending unknown, here is what a person must check" is the right output.
5. Product and privacy rules are the human's decision; the runs ask.
6. Environment blocks (NuGet token) cost real time: write them down once.
7. Visibility matters as much as accuracy.

### Fix order
1. G-d (one path in a skill), G-b and G-c (driver: total budget and live cost), then G-a (one flow), then G-i (publish).
2. G-g after a decision; G-h as one small measured run; G-e, G-f need a person.
