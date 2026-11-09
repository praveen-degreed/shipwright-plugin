# Scratchpad (working notes, edit freely)

Purpose: a working list we keep adding to and removing from until the plan is final. The stable record of decisions is `2026-11-08-delivery-lifecycle-discussion.md`. When this is complete, fold it into the final plan and delete it.

How to use: add anything; mark done with `[x]`; remove with ~~strike-through~~ plus a reason (do not silently delete, until the final cleanup); date each change in the log at the bottom.

Last updated: 2026-11-09. Status: **discussion only, no code changes pending.**

## 1. Goal (one line)
A reliable assistant that works a Jira ticket like a good developer: locate the cause by tracing, verify it, propose the change, and leave a record the human can check and correct.

## 2. How the user works a bug today (their answers, paraphrased)
- Bugs arrive as a Jira ticket, usually with almost all details and sometimes screenshots.
- Repos are checked out locally; verify against main.
- **Method depends on the bug type** (not every bug has a UI or network trace):
  - UI behaviour: follow the repro steps by hand, note API responses and UI behaviour, declare the bug.
  - API: verify the response against what is expected.
  - Data or reporting (often no repro steps): check database entries and recent code changes.
  - Background or async: Datadog logs (via an MCP) by failure, session id, conversation id.
  - Often the cause is a recent change: look at the last few commits (who touched it, when).
- Start at the layer where the symptom shows (often the front end) and follow it only as far as needed; not every request touches every repo.
- UI reproduction uses agent-browser or the Playwright MCP.
- Release reasoning: they know release dates and latest versions; the customer is usually "current release minus" something.
- Not reproducible: declare "not reproducible" and ask the reporter for specific steps.
- Notes while tracing: a running log of the steps taken and the data collected; the RCA is written into the Jira ticket.

## 3. Verification of the plugin against that workflow (2026-11-09)
| Stage | Verdict | Note |
|---|---|---|
| Read the Jira ticket | built, tested | read-only; attachments listed, not downloaded |
| Check main, find code | proven | checkout, scout (plain-words too), trace, repo skills catalog |
| **Bug type first, pick the tracing method** | **missing** | only a hint for data bugs |
| Recent commits | built, tested | scout section, `lookup suspects`, regression assessment required |
| UI reproduction | partial | `reproducer` + agent-browser, read-only; no real run; no Playwright MCP |
| API check | partial | `api-verifier` is post-fix; no layer-by-layer probe |
| **Database entries** | **missing** | reads `.sql` definitions, never rows; `dg-db-query` exists in the repo, not wired |
| **Datadog by session/conversation/failure** | partial | permission flag and pointer to `dg-datadog` only |
| **Customer's release** | partial | commit to first tag and date only; no env to release map |
| Verify the cause | proven | `claim-verifier` refutes, up to 2 rounds |
| Not reproducible: ask the reporter | partial | verdicts exist; no drafted request |
| **Findings as steps while tracing** | **missing** | raw trace only |
| **Jira RCA comment (draft)** | **missing** | Jira writes are off by design; a draft file is the safe form |
| Fix, test, review, PR | built, unproven on real work | |
Executable audit: 14 pass, 5 partial, 3 missing, 0 fail. Two bug flows are not merged: `triage` (reproduction + human Q&A) and `investigate` (scout, trace, checker, proposal).

## 4. Gap list
Workflow gaps (from the user's description) are the priority. Mark `[x]` when done.

- [ ] **W1** `bug-classify` step: type (UI, API, data, log, recent change) chooses the tracing method; recorded in the proposal
- [ ] **W2** `data-trace`: read-only look at stored rows for the reported ids vs what the code computes (needs DB access rules: D4/D10)
- [ ] **W3** `log-trace`: Datadog via MCP by session/conversation/failure; reuse `dg-datadog` (ask environment first, `source:`, `@seid`, UTC); record the exact query and window
- [ ] **W4** `release-map`: environment to release to "contains this commit"; "current minus N" (needs a data source for what is deployed)
- [ ] **W5** reporter-request drafter for not-reproducible / needs-data (saved as a file, never posted)
- [ ] **W6** findings ledger: numbered steps with data, evidence-to-step links, evidence viewer (cited lines), corrections at a step, versioned proposals (same as G2)
- [ ] **W7** RCA comment drafter for Jira (cause, evidence, scope, proposed fix, culprit commit and author), saved as a file
- [ ] **W8** UI reproduction with the Playwright MCP as well as agent-browser; first real run
- [ ] **W9** layer-by-layer API probe; same-pattern search
- [ ] **W10** merge the `triage` and `investigate` flows into one bug flow

Earlier gaps (ids from the planning record):
- [ ] G1 fix stage after an approved proposal
- [ ] G3 run the benchmark (about $25)
- [ ] G4 a run with a real approver
- [ ] G5 repeatable end-to-end journey; `full-stack` mode
- [ ] G6 authorization-risk rule for permission-sensitive changes
- [ ] G7 boundary check for "what already exists" (depth, filters, flags, roles)
- [ ] G8 cross-layer exchange: independent answers, record who answered
- [ ] G11 chief cost (A/B a cheaper model; proposal template)
- [ ] G12 outcome record and learning loop
- [ ] G13 `shipwright setup`
- [ ] G14 trace depth (SQL, Redis, SSE, GraphQL; unresolved front-end calls)
- [ ] G17 rules shaped by one ticket: judge on held-out cases
- [ ] G19 CI for the plugin repo; split `sw.py`
- [ ] G20 write the trust and permissions table

## 5. Environment facts (verified)
- Datadog MCP (`datadog-mcp`) is configured for `~/Degreed/fe-workspace` only, and **needs authentication** (user login). Not available in this session or the Degreed folder.
- Playwright MCP is configured and connected in `fe-workspace`.
- Atlassian, Figma and Amplitude MCPs need authentication; Slack is connected.
- Claude Code runs through Azure Foundry (`~/.zshrc`), so built-in voice dictation is not available. macOS dictation works as a stand-in.
- `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` is enabled in the user's settings: agent teams exist in interactive sessions, not in headless runs (our driver).
- `dg-datadog` (Degreed repo) is a guide to using the Datadog MCP, not a client. Other repo skills that rely on it: `dg-sdet-fix-verification-enterprise-pod1`, `dg-integrations-bug-raise`, `dg-jira-outbound-investigate`.
- Plugin 0.4.0 pushed and installed; 18 skills, 15 agents, 303 tests.

## 6. Open questions for the user
- [ ] What is the "minus" in "customer is on current release minus ..." (one behind, two?), and where do you read what is in beta and production?
- [ ] Is there a standard list of "special steps" you ask a reporter for, or does it depend on the bug?
- [ ] Step 3 (confirming the cause): how do you confirm; where do you look at data (dev, staging, replica, Snowflake) and who may query production; how do you prove a recent change is the cause; do you stop at the first plausible cause or look for competing ones; where do session and conversation ids come from; when do you declare "cannot reproduce"; what does the Jira RCA contain, and is the author of the breaking change told?
- [ ] D1 to D8 from the planning record (what done means, when a human is involved, priority, how code is written and kept safe, what counts as verified, how we judge it, the skip-level feature decisions, approver name and environment)
- [ ] Skip-level team context (FEAT-2): member cap and selection rule; member-level detail for indirect reports or aggregates only; depth (full tree or fixed levels)
- [ ] The lifecycle questionnaire stages 4 to 9 (setting up, building, checking, review and merge, releasing, closing the loop)

## 7. Decisions so far (the user's)
Spend tokens carefully; keep the tool general; fix at the origin of the wrong value; ask "what changed recently?" first; propose the list of changes before any code; the chief relays between layers (no direct agent-to-agent talk); use each repo's own skills; record every step so it can be reviewed and corrected; approvals only in a human's own words; plan with discussion before more changes.

## 8. Parking lot (ideas, not decided)
- Agent teams for big cross-layer features in an interactive session (costly, not headless)
- Pass the producer's real interface into the consumer's brief in delivery
- Sign-in for Datadog, Atlassian and Figma MCPs when we reach those steps
- A harmless connection test for Datadog once signed in (a small staging query)

## 9. Next steps (proposal)
1. Keep answering questions step by step (this file records the answers).
2. When the user says so: order the gaps, add acceptance checks per gap, and build one at a time as small commits with tests.

## 10. Direction reset (2026-11-09, after PD-137744)
- Goal restated by the user: **not to beat Claude, but to make Claude better with Degreed-specific tools and skills that find the right place for bugs and features.** Judge the tools by whether Claude lands on the right files and fields sooner, not by process or tidy output.
- PD-137744 run (local checkout, $1.69, about 10 min): right cause and right place; missed that `SourceLanguage` is on the .NET quiz but not on the Python `Quiz` model (both real PRs add it). Plain Claude's PRs were more complete (code, tests, SourceLanguage payload); Shipwright added competing explanations and open items.
- Fundamental problem named: machinery built before a baseline; checkers reward form not correctness; never measured; tuned on single tickets. Heavy parts (router, checker, gates) are optional; stop investing.
- **Next:** (1) `trace` shows fields crossing each hop and flags one-sided fields (deterministic, general, helps features too); (2) baseline on about 20 mined held-out cases, tools vs no tools, scored on right files/fields; (3) fix the tool behind each miss, re-run.
- Open: what "herd", "omp", "magpie" are (user asked; not looked up). EGM (Google) = memory idea, useful later for G12, not for finding places.
- Fact: `triage start` lists Jira attachments but does not download them (the Jira CLI cannot); screenshots are therefore unread.

### Tools and agents per step (what exists / missing)
| Step | Tools (no model) | Agents / skills | Missing |
|---|---|---|---|
| 1 Read ticket | `triage start` | triage | attachment download |
| 2 Classify, route | `route` | chief | bug-type step |
| 3 Get code | `checkout` | none | none |
| 4 Find where | `scout`, `capabilities` | understand, repo-mapper | none |
| 5 Follow across layers | `trace` | surface-map | field comparison per hop |
| 6 Recent change, release | `lookup commit/history/before/suspects/release` | rca | env-to-release map |
| 7 Reproduce | none | reproducer | Playwright MCP, API probe, DB rows, Datadog |
| 8 Name cause | `proposal check` | rca, claim-verifier, investigate | none |
| 9 Feature: what exists | trace, scout, capabilities | researcher, chief, investigate | field comparison |
| 10 Propose | `proposal check` | plan, plan-reviewer | none |
| 11 Build | none | implementer, test-author, *-build skills | unproven |
| 12 Check | blast-radius, drift-check, local-verify | independent-reviewer, interrogator, api/acceptance/design-verifier, ux-critic | unproven |
| 13 PR | none | pr-update, ship | draft on request only |
| Measure | `bench`, `swdriver cost` | none | never run |
Focus for quality: steps 4-6 and the benchmark.

### Update 2026-11-09 (later)
- **Dry run PD-137744 end to end (approve, failing test, 2-line fix, gates, reviews) finished at a local PR checkpoint, nothing pushed.** Same core change as the real Degreed PR; QuizHelper line and Python guard not in scope (option A only). Cost $5.44 against a $4 cap: **the cap holds per leg, not across the run (driver gap)**. The run was blocked ~20 min on an expired NuGet token until the driver was started from a shell that had sourced ~/.zshrc.
- **Knowledge layer built (inspired by the Second Brain article, saved in ~/.shipwright-replays/article/):** `plugins/shipwright/knowledge/` (README format, hot.md, index.md, 5 sourced notes), `scripts/knowledge.py` + `shipwright knowledge check` (front matter, verbatim quotes against the checkouts, stale when the cited file changed after `updated`), a PostToolUse hook that checks a note after an edit, hot.md at session start while a task is active, `investigate` step 0 (read notes first) and 4c (propose at most 3 notes to $SHIPWRIGHT_HOME/knowledge-proposed/, a person accepts). Never writes into a repo or its CLAUDE.md.
- Decisions: notes are leads not answers; runs only propose; a person accepts by PR; feature-internal knowledge stays in the repos' own skills (read, never edited).
- Not measured yet: whether the notes change an investigation's result.
- Open: fix the cross-leg budget cap; end-of-run Stop-hook check that proposals were written; not pushed, no version bump.

### Decision to discuss after Phase 1 (2026-11-10)
- D1 autonomy by ticket class: bugs and tasks with a clear cause run start to end and open a draft PR with a link; stop for a person only for big features, product/privacy/authorization questions, missing evidence, low confidence, high blast radius or budget. Needs a standing authorization for pushing. See docs/planning/2026-11-10-fix-plan.md, Decision D1.

## Change log
- 2026-11-09: created from the discussion so far (bug workflow answers, plugin verification, Datadog and environment facts, gap list).
- 2026-11-09: added section 10 (direction reset after PD-137744, tools and agents per step).
- 2026-11-09: dry run result, knowledge layer, budget-cap gap.
- 2026-11-10: D1 recorded (autonomy by ticket class); G-c done.
- 2026-11-10: R1 remote content check recorded (private, personal account, no secrets; org id 775 in a test; 8 lines of private source quoted in notes). L1 post-work learning: stop gate now also fires at the `pr` checkpoint; outcome record and review-feedback learning still open.
