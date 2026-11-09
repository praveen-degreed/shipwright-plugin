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
