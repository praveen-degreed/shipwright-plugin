# Planning record: how a human delivers, and what Shipwright must do about it (2026-11-08)

Status: **open discussion, no code changes pending.** This file records what was said and decided, the gaps found, and the questions still to answer. We finalize the plan from it, then fix the gaps in code in small, reviewed steps.
Sections marked *decided* came from the user. Sections marked *proposal* are Claude's and are open to change.

## 1. Where things stand (verified)
- Plugin `shipwright` 0.4.0, pushed to the private repo `praveen-degreed/shipwright-plugin` (head `6041c30`) and installed in the user's Claude Code. 18 skills, 15 agents, 303 tests passing, `claude plugin validate` clean.
- Two jobs: **investigate** (autonomous, read-only, ends at one proposal) and **deliver** (plan, build, verify, review, draft PR; human at each checkpoint). Never merges, deploys or pushes to a protected branch.
- Proven on real work: the investigation (bugs, plus feature and task change proposals). Not proven: delivery on real repos, any run with a real approver, end-to-end verification on the local stack.
- Measured: investigation cost $1.4 to $3.0 per ticket (down 27 to 40% from the first version). On four bug tickets scored against the real fix PRs it found the right cause and files every time and recommended the wrong fix once (PD-137545). Team-context request: verdict `partial`, claims verified in code. Skip-level request (FEAT-2): `partial`, found a silent-drop blocker in SQL (confirmed), $1.91.

## 2. Directions given by the user (decided)
1. Cost matters: do not burn tokens. Use deterministic tools and skills before model turns.
2. This is a **common tool, not tuned to one ticket**. Rules must be judged on tickets they were not written for.
3. Find the **accurate root cause and fix it at the code that calculates the wrong value**, not downstream.
4. For a bug, first ask **"did someone change this code recently?"**. Bugs are mostly recent changes (the PD-137545 case: a change on Aug 31 broke it; the real fix restored per-turn rows).
5. For a feature or task: **find the dependencies first and prepare the list of changes, as a developer proposes first.** Some tasks are just "check what is available".
6. Agents should work **through the chief**: the backend investigator reports to the chief, the chief asks the front-end investigator, and so on. The layers do not talk directly.
7. Use each repo's **own agents and skills**; do not copy them.
8. Record **each step** so it can be reviewed, verified and corrected.
9. **Plan with discussion before any further changes.**
10. Approvals and answers are only a human's own words, recorded with their name. Never merge, deploy, push to a protected branch, or store credentials.

## 3. Gap register
Priority is for the user to set. "Evidence" is what was observed.

| ID | Gap | Evidence | Candidate fix |
|---|---|---|---|
| G1 | **No fix stage**: nothing turns an approved proposal into failing test, code, gates and a diff | Investigation stops at the proposal; delivery redoes surface mapping | Hand the approved change proposal to the delivery flow; implement in worktrees; choose between options by running tests |
| G2 | **No audit trail or targeted correction**: no readable run log; findings do not link to the step that produced the evidence; no step-level correction; proposals not versioned | A finished run leaves proposal.md, scout.md, ticket.md, routes.json and an unreadable 644 KB raw trace | Step ledger and `run-report.md`; evidence viewer (cited lines); `correct --step N` that resumes and writes v2 with a diff; same ledger for delivery |
| G3 | **Benchmark built but not run** | 646 cases mined, 10 held-out chosen, scorer built, about $25 to run | Run once as baseline; judge every later rule on held-out cases |
| G4 | **No run with a real approver** | All recorded runs used a simulated approver | A watched real run |
| G5 | **End-to-end verification weak**: local stack starts and answers; no repeatable journey; `full-stack` mode not built; a UI pass rests on a screenshot | Audit rows 15, docs/journey-verification.md | Playwright journey script run by a command that records the exit code; CDP attach to the signed-in browser; `shipwright setup` installs it |
| G6 | **No authorization-risk rule**: a proposal that changes who can see whose data must say so and name a reviewer | FEAT-2 proposal never mentions authorization though it acts with the direct manager's key | Checker rule plus a required reviewer field for permission-sensitive changes |
| G7 | **No boundary check for "what already exists"** (depth, filters, flags, roles, opt-outs) | The team-context run listed "direct reports" as delivered and missed that skip-level is not covered | Each `available` entry states its boundary; compare with what the request needs |
| G8 | **Cross-layer exchange is thin**: one round, the backend answer came from the chief's own reading, the built-in explorer was used instead of `repo-mapper`; the checker cannot tell who answered | FEAT-2 dialogue | Record the answering agent; require an independent answer per layer |
| G9 | **No observability evidence in headless runs** | PD-137545's proof came from Datadog logs; `dg-datadog` is a guide that needs a Datadog MCP | Optional, permission-gated read-only source; otherwise the exact query for a person |
| G10 | **No production data, by design**; `dg-db-query` exists in Degreed but is not enabled | | User decides if and how |
| G11 | **The chief is 60 to 87% of each run's cost** | Meter output on four runs | A/B a cheaper chief; a proposal template to cut checker rounds; consistent delegation |
| G12 | **No learning loop**: no record of outcomes; lessons are saved but never measured | | Outcome record per run; proposals for rule changes approved by a human; judged by the benchmark |
| G13 | **`shipwright setup` not built** (repos, tools, credential presence, Playwright) | | Read-only check first; installs only on yes |
| G14 | **Route trace is shallow**: path strings only; no SQL, Redis, SSE or GraphQL; 201 of 1,021 front-end calls unresolved; one hop is a naming guess | Real-repo stats | Better call resolution; flag unresolved hops (done) |
| G15 | **No same-pattern search; no layer-by-layer API probe** | Audit rows 16 and 9 | After the cause is found, search for the same fault; probes on the local stack |
| G16 | **Triage quality not measured automatically** | Audit row 20 | The benchmark (G3) |
| G17 | **Overfitting risk**: the restore and origin rules were shaped by PD-137545 | | Keep only if held-out results improve |
| G18 | **Epic path untested for real** | `epic run` covered only by a fake `claude` | A small real epic, watched |
| G19 | **Repo hygiene**: no CI; `sw.py` is one large file; some architecture docs stale | | CI running the tests and the audit; split the module |
| G20 | **Trust model not documented**: `gh` login used for checkouts, repo skills are instruction text, allowed-tools list per run | | Write the permissions table; keep it default-deny |

## 4. Open decisions (the user's)
- D1. What "done" means for the tool: for one person or a team; propose only, or deliver and open PRs; how far to trust it unattended.
- D2. When a human is involved: plan approval and before any PR (today), or a check per work item, or only at the end.
- D3. Priority among G1, G2, G3, G5, G6, G11 (and the rest).
- D4. How code is written and kept safe (worktrees off local clones, branch naming, never pushed, what it may touch: dev database read-only, `gh`, Datadog).
- D5. What counts as verified (unit tests and gates, or also a repeatable journey; who supplies the test user and data).
- D6. How we judge it is good (benchmark with held-out cases, real features judged by the user, who labels).
- D7. The skip-level feature (FEAT-2) product decisions: member cap and selection rule, member-level detail versus aggregates for indirect reports, depth (full tree up to 30 levels or fixed), and whether to deliver it as the first real run.
- D8. The name to record for approvals, and the environment for verification.

## 5. Sequencing options (proposal, open)
- **Trust first**: step ledger and evidence viewer (free, deterministic), then one small watched delivery slice, then the benchmark. Safer, slower to show value.
- **Value first**: deliver one real slice (first work item of FEAT-2) with the user watching. Faster, riskier without G2.
- **Measure first**: run the benchmark, then decide.
Claude's leaning: trust first, small. Not decided.

## 6. The lifecycle questionnaire (answer in any order; "we do not do that" is valid)
Why: the plugin should mirror how a person delivers from the first message to the last. Starred items matter most. Each answer feeds a plugin component, shown in section 7.

### 1. Getting the work
- ★ Where does work arrive (Jira only, Slack, conversation)? Who writes the ticket? Is it usually clear enough to start?
  Answer:
- Is there a point where you decide "too big, split it"? Who decides, where is it recorded?
  Answer:
- Do you check "does this already exist?" before starting? How?
  Answer:

### 2. Understanding before touching code
- ★ What do you read first (code, linked docs, past PRs, Confluence)? How do you find the other repos or teams it touches?
  Answer:
- Who do you ask when something is unclear? What do you do while waiting?
  Answer:
- Do you write anything down at this stage (notes, spec, design doc)?
  Answer:

### 3. Proposing the approach
- ★ Does a developer share an approach before coding, and with whom (Jira comment, short doc, design review)? What does it contain?
  Answer:
- Which changes need design review or sign-off (data, permissions, API contracts, customer-visible)? Who signs?
  Answer:
- How do you size or estimate, and does it change the plan?
  Answer:

### 4. Setting up to build
- ★ Branch naming, where you build (clone, worktree, cloud), rules about `main`?
  Answer:
- Do you plan feature flags, org settings or migrations up front?
  Answer:

### 5. Building
- ★ Test first or after? The minimum test for a bug fix and for a feature?
  Answer:
- Cross-repo changes (UI, .NET, Python): producer first? How is the contract agreed with the other side?
  Answer:
- Which team rules would a reviewer reject you for? Where are they written?
  Answer:

### 6. Checking it works yourself
- ★ Before a PR, what do you run (unit tests, local stack, browser)? Who provides the test user and data?
  Answer:
- What proof of "works end to end" goes into the PR?
  Answer:

### 7. Review and merge
- ★ Who reviews, how long does it take, what do they usually ask for? Do you run `dg-pr-review` or `cb-pr-review` first?
  Answer:
- Who may merge, and what must pass (CI, Cypress, approvals)?
  Answer:
- How do you answer review comments and re-request review?
  Answer:

### 8. Releasing and watching
- ★ After merge: who deploys, what does staging check (Cypress, manual QA), who signs off a release?
  Answer:
- How do you confirm in staging or production that it worked (Datadog, a customer check)? What would make you roll back, and who decides?
  Answer:

### 9. Closing the loop
- What do you update when done (Jira status, comment for the reporter, docs, release notes)? Who tells the customer?
  Answer:
- When something breaks after release, how does it get back to the original developer?
  Answer:

### Across everything
- Where does a human get stuck or slow today (waiting, unclear tickets, flaky tests, environments)?
  Answer:
- What would you never let a tool do without asking first?
  Answer:

## 7. How answers will change the plugin (proposal)
| Stage | Plugin component it informs |
|---|---|
| 1 Getting the work | intake, the router, the "already exists" check, split-or-not checkpoint |
| 2 Understanding | scout, trace, `capabilities`, repo selection, the question policy |
| 3 Proposing | the change and bug proposals, required sign-off fields (G6), reviewer routing |
| 4 Setting up | worktree and branch rules in the delivery flow, flags and migrations in the proposal |
| 5 Building | test-first rules, producer-before-consumer order, the cross-layer relay, playbook rules |
| 6 Checking | gates, the local stack, journey scripts (G5), the PR evidence block |
| 7 Review and merge | review agents and repo review skills, PR template, what is left to humans |
| 8 Releasing | out of scope today; define the hand-off and what Shipwright must not do |
| 9 Closing the loop | hand-off note, Jira comment drafts (never auto-posted), the outcome record (G12) |

## 8. Artifacts and where they live (so nothing is lost)
- Plugin repo: `~/Degreed/shipwright-plugin` (docs: `docs/audit-bug.md`, `docs/standalone-plan.md`, `docs/journey-verification.md`, `docs/experiments/h2h-1/`).
- Runs: `~/.shipwright-replays/<stamp>/<name>/` (FEAT-1 `20261108-101830/feat1`, FEAT-2 `20261108-103303/feat2`; earlier PD-137545 and replay runs in the other stamps). Mined benchmark cases: `~/.shipwright/bench/cases.json`.
- Memory lesson: never `rm -rf` an unvalidated variable (zsh does not word-split); a wipe of `/tmp` happened on 2026-11-06, with no repo or home data lost.

## 9. How we finalize
1. The user answers section 6 (starred first) and section 4 (D1 to D8).
2. Claude updates this file with the answers and turns the gap register into an ordered plan with acceptance checks per gap.
3. Implement one gap at a time, each its own small commit with tests, judged on held-out cases where it affects quality.
4. Keep this file current: it is the single place to see what was decided and why.
