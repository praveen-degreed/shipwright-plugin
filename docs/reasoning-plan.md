# Plan: Shipwright reasons like a person before it builds

Status (2026-11-21): partly shipped in 0.19.0. Built: change 1 (the digest's `valid` question), 3 (`else`), 3b (the cited `source`, a fix place that changes it, and `step source-check`), 7 (telemetry per item and how a run ended); change 2 has no question of its own (`history` is not in the digest). Change 4 (a stronger `reach`) is not checked here. Change 5 (a phase 1 for features) is partly covered by the feature workflow's one question round, and the "Next" section became the per-repo breakdown items verified on the local stack (see `CHANGELOG.md`). Written 2026-11-20 from the benchmark runs in `bench/RUNLOG.md` (Protiviti toggle, AIDATASCI-5423, AIDATASCI-5086).

## Goal

When a bug or a feature is given, Shipwright reasons about it the way a careful developer does, end to end, before it writes code:

1. **Is it valid?** Is the request right, and is its premise true?
2. **What and why?** What goes wrong, and why does it happen?
3. **Who?** Who owns this code, who reads its value, what turns it on?
4. **When, and for what reason?** Which change introduced it, and what was that change for?
5. **What else?** Other symptoms, other causes, other places with the same flaw.
6. **Impact.** What the change could break, and who is affected, end to end.

Each answer rests on code or history it cites (checked by the CLI on origin/main), never on the ticket's word alone. The same six steps apply to bugs and to features.

**The reasoning layer is the crux of the real work** (the person, 2026-11-20): bug triage and feature brainstorming must ask the best possible questions and find each answer, before anything is built. Building, gates and the PR follow from it. So:

- **Ask the questions a senior developer asks**, from one digest per workflow (bug: `checklists/fix-questions.json`; feature: a brainstorm digest, change 5).
- **Find the answer; don't assume it.** In this order: the code and its history, the ticket and linked tickets, the repo's docs and past decisions, then a run. Each answer cites what it rests on, and the CLI checks the cites.
- **Each question says what a non-answer looks like** (a restated ticket, a cite that doesn't support the claim, "should be fine"), and the CLI refuses what it can detect.
- **What no source can answer is a person's decision:** an ask-class question with a default, or a drafted question for the team that owns it. Never a guess presented as found.
- **A question stays only if it changes outcomes** (the A/B rule below). The aim is the best questions, not the most.

**The plugin must be self-sufficient** (the person, 2026-11-20): anyone installs it fresh, so everything it needs is in the plugin or found by it, never on the author's machine.

- **Every lesson lands in the plugin as something that runs**: a skill step, an agent, a digest question or a CLI check. A `knowledge/` note counts only when a skill or agent loads it at the step that needs it. A note nothing loads is inert, like a memory note. `bench/RUNLOG.md` and the author's memory are the record of why, never the place a user's run gets its ability from.
- **Audit (2026-11-20), the author's memory notes against the plugin:**
  - Already in the plugin: staging first then local verify (`bug` checklist, `browser-verify`, `local-verify`); fix the cause, not the symptom (`fix_place`, independent-reviewer); dev keys only for model replays (`triage`, item 3); caffeinate for long jobs (`sw.py`).
  - Correctly per user, asked for by setup: the staging test-user profile.
  - About developing the plugin, so they stay with the author: record every learning, self-sufficiency.
  - Gaps: setup does not ask for the dev-keys mark; the person's answers are not guaranteed to be recorded verbatim by `step unblock --decision` and `task need-human` answers; RUNLOG learnings 12 (local sign-in not provisioned) and 20 (hooks act for any session) are still open.
- **Answers come from sources any user has**: the code through git, `gh`, Jira, CODEOWNERS and repo docs. The feature `deps` owner, for example, comes from CODEOWNERS or the repo's metadata, not from someone's memory.
- **What only a person can provide is asked for by setup**, once, with the exact command: the staging sign-in (exists), clones (exists), and the dev-keys mark for model replays (`shipwright profile dev-env`, not in setup or doctor today). Missing optional tools degrade with a stated reason: Datadog (used in triage, not checked by doctor today), the repos' own plugins (Shipwright's own experts are the fallback).
- **The bench is not a fresh install today.** `bench/run.py` copies the author's `profiles.json` (with the dev-keys mark) and staging sign-in into the fresh home, uses existing clones, and keeps the Datadog and fe-workspace plugins. A fresh-install mode is needed: an empty home with nothing copied, the run starting from `shipwright setup` and `doctor`, recording what the run could not do and whether it said so.

## Where we are

The question digest (`checklists/fix-questions.json`, stage 4 and 5) already covers steps 2 and 3 well:

| Step | Digest question today | Strength |
|---|---|---|
| 1. Valid | none | missing |
| 2. What and why | `symptom`, `origin`, `kind`, `model` | enforced, cited |
| 3. Who | `purpose` (from the value and from the switch, whole condition, per member) | enforced, cited |
| 4. When and reason | none (item 6 "What changed" is often planned out) | missing |
| 5. What else | none | missing |
| 6. Impact | `reach` (1 cite), the blast-radius skill | thin |

## Evidence: what the gaps cost

| Run | What happened | Gap |
|---|---|---|
| 5086 run 1 | Took "capped at 4" as given; never checked that 4 is the rule anywhere but the editor | 1. Valid |
| 5086 run 1 | Ticket labelled Regression; never asked when it regressed or which change caused it | 4. When and reason |
| Protiviti runs | Runs that found commit 242c656cdf and its intent (load consent for Ask Maestro) kept consent; that intent is what settled the fix, found by luck | 4. When and reason |
| 5086 run 1 | "Intermittent" never questioned; "I did not check or change the backend that returned the fifth prompt": fixed where the symptom shows, not where the bad value comes from | 5. What else |
| 5423 runs | The Ending rule that conflicts with the call-back was found by some runs, not others | 5. What else |
| 5086 run 1 | Other ways to create starters (backend API, MCP authoring, chat author) not considered; the fix silently drops a saved coach's fifth starter, recorded as a default instead of called out | 6. Impact |

## The changes

### 1. Is it valid? (new digest question `valid`)

**Ask:** Is the expected behaviour right, and how do you know? Cite the rule, doc, test or decision that says what correct is. Say plainly if the report's premise is wrong, if it works as designed, if it is already fixed on main, or if other work already covers it (open PRs, linked tickets).

**Cites:** 1 (the source of "correct").
**CLI:** an answer starting "not valid" (works as designed, already fixed, duplicate, premise wrong) ends the run at item 9 with that finding as the deliverable: no build, the evidence and the reason in the final message. Existing ask classes (product) still apply when the right behaviour is genuinely undecided.
**Why general:** every ticket carries a claim about what correct is; the run must find where that claim comes from.

### 2. When, and for what reason? (new digest question `history`)

**Ask:** When did the behaviour start, and which change introduced it? What was that change trying to do, and does the fix keep that intent? When the code was always this way, say so and show the search.

**Cites:** 1 commit (sha and subject, checked to exist on origin/main) or the search that found none.
**CLI:** checks the sha is on origin/main and touches a file the `origin` or `fix_place` answer cites. Item 6 stops being planned out when the ticket says regression or the `history` answer names a commit; the person reads the intent in the PR.
**Why general:** the intent of the change that introduced a bug is what tells a person how to fix it without undoing something else.

### 3. What else? (new digest question `else`)

**Ask:** Is the reported symptom the whole problem? If it is intermittent or only some cases fail, why those? Where does the bad value come from, upstream of where it shows? Does the same cause break anything else, and does the same flaw exist in sibling code (the other paths that write the same data, the other gates built the same way)?

**Cites:** 1 (the upstream source of the value, or the sibling checked).
**CLI:** when `else` names an upstream source in another layer or repo, `fix_place` must either include it or say why not; item 11's at-fix-place rule then covers each place.
**Why general:** fixing where a symptom shows leaves its source producing it.

### 3b. Fix the source the run found (after step 1's A/B)

Step 1's A/B on 5086: with `else`, runs found where the bad value comes from (B3 found the author prompt that asks for "4–5 starters ... (max 4)"), then two of three still clamped where it shows, "whatever they send". The person's answer: **"Source and prompt"**.

**Rule:** when `else` names the source that produces the wrong value, `fix_place` fixes that source. A clamp or check where the value shows may be added as well, never instead. A run that leaves the source unchanged says why, and the reason must be one the CLI accepts: the source is outside the repos Shipwright can change, or changing it is an undecided ask-class decision (then the run blocks with that ask, as today; it does not ship the downstream clamp as the fix).
**CLI:** `else` gets a field for the source (`source: PATH:LINE` with its repo); `fix_place` must cite that file, or name one of the accepted reasons. The check reads cites and the named reason, so naming the source in prose without citing it (B2) no longer passes.

**A prompt that contradicts a decided rule is a correction, not a product decision.** B3 left the author prompt as a "prompts" ask. Rule: a prompt change that only makes the prompt agree with a rule the `valid` answer cites as decided (here: the stated maximum of 4) is built on its default and the PR shows it; a prompt change that sets new behaviour stays ask-class. The run says which, citing the rule.
**Proof:** case 3 again (A = step 1's B, B = this), judged against the person's answer: the generator capped on every path that produces starters, the author prompt corrected, an editor clamp at most in addition.

### 4. Impact, end to end (strengthen `reach`)

**Ask:** List every consumer of what the fix changes, across repos and surfaces (UI, .NET, Python, mobile, MCP, reports) and existing stored data. For each: does its behaviour change? Then say who is affected in people's terms (which users, roles, orgs or plans see what difference) and what happens to data already saved.

**Cites:** at least 2, one per consumer named.
**CLI:** a change to stored or shown data (truncating, migrating, hiding saved values) cannot be recorded as a plain default: it is called out in the PR's first lines, and an irreversible data change is ask-class (privacy or schema) as today.
**PR:** a short "Who is affected" section written from the `reach` answer, for the person and the reviewer.
**Reviewer:** gets `reach` with the decided design and is asked whether a consumer is missing.

### 5. Feature brainstorming: a phase 1 for features

Today the feature workflow is prose in `skills/feature/SKILL.md`; only the bug workflow has a checklist with CLI-checked evidence (`checklists/` holds `bug.json` and `confirm.json`). Features get a brainstorm digest, answered and checked before the plan, the way bug phase 1 is checked before the build. It follows how the person works a feature (2026-11-20): find the areas of work, find the other teams' and modules' dependencies, read that code or ask its owners to add it, audit whether our setup takes the feature or must be extended first, then break the work into backend, frontend and DevOps, including what DevOps must provide.

| Question | Ask | Non-answer |
|---|---|---|
| `problem` | What problem, for whom, and what shows it exists? What is not asked? | The ticket's sentence restated |
| `valid` | Is it needed, and is its premise true? Already built, partly built, or covered by other work? | "Yes, it's needed" with no cite |
| `success` | How will we know it works: the observable result per criterion, and any measure | "It works as described" |
| `areas` | Which repos, layers and modules it touches, each cited | A layer named without a file |
| `deps` | For each dependency: the owning team or module, whether it exists on main (cite), the contract we need from it | "The API exists" without the endpoint |
| `missing` | Each dependency that doesn't exist yet: the question for its owner (drafted, not posted), and what we can build without it | Building on a guessed contract |
| `setup` | Does our setup take this as it is, or must something be extended first (a shared component, a model, config, a pattern)? Cite what decides it | "Fits" with no cite |
| `approach` | Two or three approaches, the chosen one, and why each other lost | One approach |
| `reach` | Who and what is affected end to end: other repos and surfaces, existing data, orgs, plans, roles | "No impact" |
| `rollout` | Flag or not, migration, compatibility with old clients and saved data, deploy order | Left out |
| `devops` | What DevOps must provide: config and secrets per environment, pipelines, infra, flags, deploy order | Left out |
| `breakdown` | Work items for backend, frontend and DevOps, each with criteria and `depends_on`; any `setup` extension first | One item for everything |
| `decided` | What only a person can decide (ask class, default) | — |

**CLI:** cites checked on origin/main, as in bug phase 1. A `missing` dependency blocks the work items that need it, and the run builds the rest; the drafted question goes in the final message for the person to post. A `setup` answer of "extend first" becomes the first work item. A `devops` need that touches prod or deploy is ask-class, as today. The plan is refused while a question is unanswered.
**Epics:** the same digest at the epic level drives the split (`breakdown` = the stories). At the end, one check that the delivered stories together meet the epic's `success`; nothing checks the whole today.
**Bench:** no feature case exists yet; every run so far was a bug. One story and one epic from real tickets come first, run on today's feature workflow as A.

### 6. The digest gets shorter, not longer

Ten questions is a lot. Merge where the answers overlap: `symptom` into `valid` (what is wrong and what correct is), `kind` into `origin` (where and which kind). Target eight questions. Each answer stays at least a sentence and cited.

### 7. Telemetry that shows where a run spent its effort and why it failed

The A/B comparisons above have to be read run by run today. Telemetry (`$SHIPWRIGHT_HOME/telemetry/*.jsonl`, `shipwright telemetry`) records where a run is and why the CLI refused evidence, but not what each part cost or what the run decided. Seen in case 3's B1 run (2026-11-20): 37 events, tokens only as one session total, a subagent's start but not its end, reasons cut at about 80 characters, and the model (`claude-sonnet-5-5`) visible only there.

| Gap | Change | Why it matters |
|---|---|---|
| Tokens and cost are one total per session | Record tokens (input, output, cache read, cache write) and turns per checklist item and per phase (triage 1 to 8, phase 1, build 9 to 12, review and PR 13 to 15), from the session's usage at each `step done`, `skip` and `block` | Shows which item eats the budget, so a question or step that costs much and changes nothing can be cut |
| Subagents: start only | Record each subagent's end: type, the item it served, its tokens, its duration, and whether its result closed the item | The reproducer, claim recheck and experts are a large share of a run; today they are invisible |
| No time per item | Record each item's duration (open to closed) and wait time inside it (gates job, replays) | Separates slow thinking from slow tools |
| Reasons cut at about 80 characters | Keep each reason whole (redacted, capped at 500 characters) | A rejected cite's reason ended mid-path |
| The reasoning is not in telemetry | At phase 1, record the digest's verdicts in short form: `valid` or `not valid`, `model` yes or no, the repos and files `fix_place` cites, whether `else` named an upstream source, the proof kinds | Lets a cross-run view compare where fixes landed without reading each checklist |
| No outcome record | At the end, one `run_result` event: the furthest item closed, why it stopped (PR, blocked and its class, stuck, budget), the PR URL, the total cost | One line per run answers "how far, why it stopped, what it cost" |
| Model not pinned | The bench passes `--model` and records it in the run's meta; the plugin records the model each item ran on | Every bench run so far ran on the machine's default model (Sonnet); comparisons need the model fixed and stated |
| No cross-run view | `shipwright telemetry report [--case NAME] [--since DATE]` and `bench/report.py`: per case and plugin version, the rate each item is rejected and why, tokens and minutes per item, where fixes landed, how runs ended | Turns the run log's hand-made tables into a report, and is what the A/B check reads |

Telemetry stays local (`$SHIPWRIGHT_HOME`), holds no ticket text, code or secret values (shapes, counts, paths and reasons only, redacted as today), and never leaves the machine.

## How it is proven

No change merges without real runs (`bench/run.py`, fresh, unguided), the same rule as stages 4 and 5:

| Case | What must change |
|---|---|
| 5086 (pasted) | `valid` finds where 4 is defined; `else` finds the source of the fifth starter; `reach` lists every path that creates starters and the saved-data effect; the fix enforces the cap where the rule lives |
| 5423 (pasted) | No regression: same cause, fix and replay; `history` names commit 2b2d9003e and its intent |
| Protiviti | No regression: `maestroGa` gate; `history` names 242c656cdf and its intent (consent) |
| One new case | A bug whose premise is wrong (works as designed), to show `valid` ends a run correctly |

Each run's changes, result and learnings go in `bench/RUNLOG.md` as before.

### A/B: each question earns its place

The model already reasons; a question is worth adding only if it changes outcomes. For each new or changed question:

1. **A:** run the case 3 times, fresh and unguided, with the digest as it is.
2. **B:** run it 3 times with the new question added, nothing else changed.
3. **Compare** on what matters: did the fix land where the rule lives, did the run catch what the question is for (a wrong premise, the upstream source, a missing consumer, the introducing commit), did the fix survive the review, and the minutes and dollars per run.
4. **Keep it** only when B is right more often than A (or catches something A misses) at an acceptable cost. A question that changes nothing is dropped, however sensible it sounds.

The A runs are shared across questions when nothing else changed. Results go in `bench/RUNLOG.md` with both sides' numbers.

## Risks

- **Overfitting:** the questions are drafted from three bugs. The new case and a feature run are the check.
- **Cost and time:** more questions mean more reading; the merge in change 6 offsets it. Watch minutes and dollars per run against the runs logged so far.
- **Answers satisfied loosely** (learning 4): each new question says what a non-answer looks like, and the CLI checks what it can (commit on main, cites on main, a consumer count).

## Order

1. `valid` and `else` (the largest gaps in 5086), with their CLI checks and tests. Done on the branch; A/B on 5086: keep (better understanding at +12% cost), but the fix place did not improve.
1b. Fix the source the run found, and prompt corrections (3b), with the model pinned in the bench first so both sides run on the same stated model. Done on the branch; A/B on 5086: keep (fewer wrong fixes reach done, lower cost), still not the person's fix (learnings 37 to 39 in `bench/RUNLOG.md`).
1c and 1d. Done on the branch: a fresh reviewer the CLI starts rechecks the source and fix place across every repo (it found the contradicting prompt where the run's own doubts did not); 1d fixed its read permissions, empty verdicts, model-made values, one clone per repo, and opens the build after 2 rounds with the rest listed in the PR. A/B on 5086: 1 of 3 reached "Source and prompt" cleanly (learnings 40 to 45). Next, 1e: every place the first recheck lists needs a response (fixed, or a stated reason) before the second round counts.
1c (original plan). From 1b's A/B: (a) the digest's `source` and `fix_place` get the fresh-context falsify pass the triage claims get, tracing every producer of the value across all clones (learnings 37, 39); (b) the `prompts` ask class is defined, everywhere it is listed, as a prompt change that sets behaviour no decided rule covers, so a correction is built (learning 38), replacing the string check on `--undecided` if that check adds nothing. A/B on 5086 again, A = 1b.
2. `history`, and item 6 no longer planned out on regression.
3. `reach` strengthened, the PR's "Who is affected" section, the reviewer's impact check.
4. The digest merge (change 6).
5. The feature skill on the same digest.
6. Telemetry (change 7): the per-item tokens and time, subagent ends, whole reasons, the digest's verdicts and the `run_result` event first, then the model pin in the bench, then the cross-run report. The model pin goes in before the next A/B, so both sides run on the same stated model.
7. Bench runs after each step, with the A/B check for every new question; commit only after the person reviews the results.

## Next: one operator per repo, verifying each other (the person, 2026-11-21)

Once the plan (the breakdown) is designed and reviewed, delivery runs in parallel, one operator per repo, instead of one session building every item in turn:

- **A coordinator** (the session that made the breakdown) owns the plan: the items, their dependencies, the contracts between repos (the token header Degreed sends, the MCP layer's error shape, the events the UI reads), and the questions. It starts the operators and merges their results into the breakdown's progress.
- **One operator per repo**, each in its own worktree, takes that repo's ready items in dependency order: plan, tests, build, gates, review, handoff, `surface done`. Independent repos run at the same time; items in the same repo stay in order on that repo's branch.
- **They verify each other across the contract.** A consumer's operator checks the producer's side against the agreed contract (coach-builder checks the header Degreed now sends; the frontend checks the events coach-builder emits), with a contract test in the consumer's repo that runs against the producer's branch. A mismatch goes back to the producer's operator as a finding, not a silent fix on the consumer side.
- **The end-to-end check** runs once the producers and consumers of a flow are all done: the items' combined branches on the local stack (`shipwright stack up` with each repo's layer from its branch), the criteria checked on the running app.

Built on what exists: `surface next --all` (the ready items), per-repo worktrees, the item tasks, the Stop hold (it holds the coordinator while operators run). Needs: a worktree and branch per item where a repo has items that can run apart, a contract file in the breakdown, contract tests as evidence, and the local stack set up by a person. Measured like everything else: a bench run against the one-at-a-time run on the same epic (time, cost, items done and verified).
