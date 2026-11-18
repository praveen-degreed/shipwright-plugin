# Audit: checklists, CLI and hooks against "Software factories compared"

Date: 2026-11-18. Scope: `plugins/shipwright/checklists/{bug,confirm}.json`, `plugins/shipwright/scripts/*.py` (the `shipwright` CLI), and `plugins/shipwright/hooks/hooks.json` with every script it runs. Read only. Nothing was changed.

Report: `docs/research/reports/Software factories compared.md` (below: "R"). Section names are cited as R § "name". Fit notes come from `research_notes/Software factories compared/our_needs.md` (below: "N", with the need number from its table "What our factory must handle").

Paths: `bug.json`, `confirm.json` are under `plugins/shipwright/checklists/`. Script paths are under `plugins/shipwright/scripts/`. `hooks.json` is under `plugins/shipwright/hooks/`.

Verdict words: KEEP gate, KEEP optional, CHANGE, MERGE, DROP.

---

## 1. Bug checklist (`bug.json`, 15 items)

| # | Part | What it does today | Research verdict | Fit with our repos | Verdict | Maps to |
|---|---|---|---|---|---|---|
| B1 | Read the ticket | Closes on `--file`; the CLI checks only that the file exists, has 20+ non-space chars (`bug.json:6-13`; `checklist.py:399-414`). It does not check that the file is the redacted `ticket.json` of this key. `triage start` writes the redacted ticket and runs `gh search prs` (`sw.py:2114-2144`) | Supported: P1 "quote of the redacted ticket text" (R § "What Phase 1 must produce"); G1 "ticket read" (R § "Nine mandatory gates") | Fits. Jira read-only (N9) | CHANGE: close on the CLI's own record (triage start writes a hash; the item checks key + hash), not on any file | G1, P1 |
| B2 | Expected and actual, in two lines | Note of 20+ chars (`checklist.py:590-592`) plus `triage brief --check` must pass (`bug.json:14-22`; `checklist.py:790-795, 838-851`) | Supported: P1 "expected and actual behaviour"; P10 decisions from the discussion (R § "What Phase 1 must produce") | Fits. Brief check is deterministic and quotes origin/main | MERGE into B1 as one P1 data point; keep the `--check` | P1, P10 |
| B3 | A command that goes red | `run:fail` with a symptom; the harness runs it (`checklist.py:363-396`); `on_main` refuses a run whose cwd HEAD is not origin/main (`checklist.py:813-835`). Skippable on a 20-char reason (`checklist.py:904`). `--static` allowed | Supported: G2 "red on main", the best-measured lever (R § "Proof that the harness runs", Agentless 27.0→32.0%) | Fits. Fallback is needed for UI behind sign-in and LLM bugs (N2, N3) | KEEP gate, CHANGE: (a) store output hash + tree hash; (b) close the bypass outside git (see § c); (c) replace the free-text skip with named fallback classes (browser-run, model-replay x3, unverified) | G2, P3 |
| B4 | Minimise the repro | `run:fail`, `on_main`, skippable (`bug.json:34-43`). No check that the command is smaller than or related to B3 | Process step, not outcome. R lists "Minimise and history" as optional (R § "Six optional steps") | Neutral | KEEP optional; trigger by rule (B3 needs more than one manual step, flaky, or "used to work") | Optional: Minimise and history |
| B5 | The code on the path | `cite` (quote on PATH:LINE ±2, read through `origin/main` before a worktree exists) (`bug.json:44-51`; `checklist.py:319-360`) | Process. R makes "code on the path" optional (R § "Six optional steps", text above the table) | Cites are cheap and catch wrong-branch reads (PD-138652) | KEEP optional; the cite check itself is good and is reused by P4/P5 | P4 (partly); optional |
| B6 | What changed and what was recorded | Note only (`bug.json:52-59`). The CLI does not run `lookup suspects` or the Datadog query | Process. R folds history into "Minimise and history" (optional) | Datadog is optional per machine | MERGE into B4 as one optional step; if kept, close on a CLI-run `lookup suspects` output, not a note | Optional: Minimise and history |
| B7 | Hypotheses, ranked | Note + cite (`bug.json:60-68`) | Process. R: "ranked hypotheses" becomes optional (R § "Six optional steps") | Neutral | KEEP optional (no rule needed: agent may add it) | none (optional) |
| B8 | Cause rechecked in a fresh context | `file` with words "claim" and "verdict", mtime after checklist start (`bug.json:69-82`; `checklist.py:748-751`). The agent writes the file | R: "Cause recheck" is optional, triggered when the G3 test is not at symptom level, the fix spans repos, or G7 fires (R § "Six optional steps"). R warns against stacked reviewers (R § "What not to build") | Cost: 8 subagents, $6.12 for a one-file fix (N16) | KEEP optional with that trigger | Optional: Cause recheck |
| B9 | Worktree from latest main | `worktree` check: branch not main, contains origin/main (`checklist.py:417-437`). Ask-class stop is a self-block (`bug.json:83-91`) | Worktree: supported as precondition of G2–G4 (R § "Nine mandatory gates", G2 "worktree of the latest main"). Ask-class: G7 says the CLI matches changed paths to `ask_classes`; here the agent decides | Fits. Playbooks already hold `ask_classes` (N9) | KEEP gate (worktree). CHANGE G7 part: the CLI matches the diff to playbook `ask_classes` (see § b) | G7 (partial), precondition |
| B10 | The bug's test goes red at a correct seam | `run:fail` + symptom, `executes` refuses `--static` (`bug.json:92-102`; `checklist.py:784-787`). Blockable. No hash of the test file. `task repro-test` records only a path; its red is any non-zero exit (`sw.py:1002-1012`) | Supported: reproduction test; ImpossibleBench "read-only tests" (R § "Proof that the harness runs"). G3 test lock not built | Jest/xUnit/pytest all fit; "No tests found" is red-for-wrong-reason and is caught (`checklist.py:56-57`) | KEEP gate, CHANGE: hash the test file on red (G3); any later edit reopens B10 and is listed in review | G3 (missing), G2 |
| B11 | Fix: test and original loop pass | Two `run:pass` with two different commands (`bug.json:103-118`; `checklist.py:652-664`). `fresh`: reopens on content change. The CLI does NOT check that the commands are B10's test and B3's loop | Supported: G4 "same G2 command and the G3 test pass on the final tree" | Fits | CHANGE: add `same_as` for B10 and B3 (the confirm checklist already does this, `confirm.json:43`; `checklist.py:768-772`) | G4 |
| B12 | Gates pass, debug code gone | `run:pass` + `clean` (`bug.json:119-129`). Hint runs `shipwright task gates`, which exits 0 even when a gate fails (`sw.py:1186-1218` falls through to `return 0` at `sw.py:1334`) | Supported: G5 baseline-aware gates (R § "Nine mandatory gates"); rank 5 gap | Baseline is pytest only (`sw.py:625-649`); Jest and xUnit not (N7) | KEEP gate, CHANGE: close on the recorded gate results in task.json (exit/baseline per required gate, tied to the tree hash), not on a run the agent picks; make `task gates` exit non-zero on failure | G5 |
| B13 | Reviewed on two axes | `file` with words "standards" and "spec" + `commit` (pushed, clean) (`bug.json:130-144`; `checklist.py:440-456`). The agent spawns the reviewers and writes the file | Partly supported: one fresh reviewer + the repo's review skill (G6). R: the CLI starts the reviewer headless and stores its output and tree hash; "do not stack reviewers" (R § "What not to build") | Reuse `fe-review`, `dg-pr-review`, `cb-pr-review` (N10); reviewer must check i18n, `data-dgat`, STE (N4) | CHANGE: one headless reviewer started by the CLI, output stored with the tree hash; then the repo review skill; max 2 fix rounds | G6 |
| B14 | Draft PR on the reviewed commit | `pr` check: open, draft, head = worktree HEAD (`checklist.py:459-484`). `task pr` refuses while gates or items are open (`sw.py:1571-1610`) | Supported: G8 (R § "Nine mandatory gates") | Fits. Draft only (N9, N15) | KEEP gate. CHANGE: CLI writes the proof section at PR open (today only `pr-update` writes it, `sw.py:1479-1508`; `task pr --body-file` uses agent text, `sw.py:1590-1606`) | G8 |
| B15 | Handoff written | `file`, 20+ chars (`bug.json:155-164`). `task handoff --final` renders from state (`sw.py:1031-1052, 1389-1411`), but any file closes the item | Supported: G9 "CLI builds it from the evidence store; agent adds only prose" | Fits | KEEP gate, CHANGE: close only on the CLI-rendered handoff (hash recorded by `task handoff --final`) | G9 |

## 2. Confirm checklist (`confirm.json`, 7 items)

| # | Part | What it does today | Research verdict | Fit | Verdict | Maps to |
|---|---|---|---|---|---|---|
| C0 | Auto-switch to confirm | `step start` routes a bug to `confirm` when a finished task, a commit on origin/main naming the key, or an open PR exists (`checklist.py:165-222`) | Supported: duplicates are 23% of rejections; 22.1% of unmerged fix PRs solved elsewhere (R § "Humans enter at the start", ranked gap 2) | Fits; read-only `git`/`gh` (N9). PD-135540, PD-138018 | KEEP gate | G1, P2 |
| C1 | Read the ticket | Same as B1 (`confirm.json:6-13`) | As B1 | As B1 | CHANGE as B1 | P1 |
| C2 | The fix to prove | `fix` check resolves the commit and its "before" commit, marks UI files (`checklist.py:517-541`) + note | Supported: "measure on main first" (R ranked gap 2) | Fits | KEEP gate | G1, P2 |
| C3 | Red without the fix | `run:fail` + symptom; `at: before` refuses a run not at the before commit (`checklist.py:552-564, 759-767`) | Supported: G2 pattern | Fits | KEEP gate | G2 |
| C4 | Green with the fix | `run:pass`; `same_as: 3` refuses a different command (`checklist.py:567-574, 768-772`) | Supported: G4 pattern | Fits | KEEP gate; copy `same_as` to B11 | G4 |
| C5 | The fix's own tests pass | `run:pass`, `executes`, skippable (`confirm.json:47-58`). Any passing command closes it | Partly: G5-like. No check that the command runs the fix's test files | Fits | CHANGE: check that the command names a test file in `git diff before..fix` | G5 (partial) |
| C6 | The fix in a real browser | `run:pass` + `file` (screenshot), `this_run`, cannot skip for a UI fix (`checklist.py:899-903`) | Supported: optional "Browser verification" (R § "Six optional steps"); harness-stored URL + screenshot hash (R § "Nine mandatory gates", fallback text) | Needs a staging sign-in (N2) | KEEP optional (trigger: UI files, already computed). CHANGE: store screenshot hash and URL | Optional: Browser verification |
| C7 | The verdict | Note must start with the verdict the CLI computes (`checklist.py:580-587, 773-783`) | Supported: verdict from evidence, not from the agent (R § "How evidence stays out") | Fits | KEEP gate (good model for the rest) | G9 |

## 3. CLI (`scripts/*.py`)

### 3.1 `shipwright step` (`checklist.py`)

| Part | What it does today | Research verdict | Fit | Verdict | Maps to |
|---|---|---|---|---|---|
| `step start` | Creates `checklist.json`, picks bug/confirm, keeps old checklist (`checklist.py:188-222`) | Supported (intake, C0) | Fits | KEEP | G1 |
| `step` / `step list` | Shows current item; claims the session for the Stop hook (`checklist.py:1060-1065`) | No evidence either way | Fits | KEEP | none |
| `step done` | Gathers evidence, checks each kind, closes in order (`checklist.py:606-634, 732-810`) | Supported: CLI-checked evidence (R § "Proof that the harness runs") | Fits | KEEP; CHANGE per § c | G2–G9 |
| `--cite/--quote` | Quote on line ±2, through git ref (`checklist.py:331-360`) | Supported for P3/P4/P5 "cites the CLI opens and compares" | Fits | KEEP | P3, P4, P5 |
| `--run/--expect/--symptom` | Runs command, 900 s timeout, rejects 124/126/127 and "did not run" output, needs symptom on fail (`checklist.py:363-396`) | Supported (harness runs it). Missing output hash and tree hash outside the worktree | Fits | KEEP, CHANGE: store output hash, tree hash always, ISO time | G2, G4 |
| `--static` | Marks a read-only "run"; refused where `executes` (`checklist.py:784-787`) | No evidence. R prefers execution | Fits for .NET procs | KEEP, but list it as an "unverified" class in the PR | G2 fallback |
| `--file` | Exists, ≥20 chars, has section words (`checklist.py:399-414`) | Contradicted as proof: agent-written (R ranked gap 1; METR) | — | CHANGE: accept only CLI-produced files (hash recorded at production) | none |
| `--worktree` | Branch not main, contains origin/main (`checklist.py:417-437`) | Supported | Fits | KEEP | precondition |
| `--commit` | Clean tree, HEAD on a remote branch (`checklist.py:440-456`) | Supported (G8 precondition) | Fits | KEEP | G8 |
| `--pr` | Open, draft, head = HEAD (`checklist.py:459-484`) | Supported (G8) | Fits | KEEP | G8 |
| `--clean` | No added line contains a pattern (`checklist.py:487-509`) | No evidence | Cheap | KEEP (inside G5) | G5 |
| `--fix` | Fix and before commit (`checklist.py:517-538`) | Supported | Fits | KEEP | P2 |
| `--note` | Any text ≥20 chars (`checklist.py:590-592`) | Contradicted as proof (agent-written) | — | KEEP only for prose; never as sole closure of a gate | none |
| `fresh` + `refresh` | Reopens fresh items when the worktree tree id changes (`checklist.py:300-316, 669-689`) | Supported: HAR tree identity (R ranked gap 1) | Fits | KEEP; extend tree id to task.json gates | G4, G5, G8 |
| `this_run` | Refuses a file older than checklist start (`checklist.py:748-751`) | Partly; mtime is agent-settable | — | KEEP as a weak check | none |
| `step verify` | Records a claim confirmed/refuted/unconfirmed; refuted can reopen items (`checklist.py:854-886`) | No direct evidence | Useful for claim-verify | KEEP optional | Optional: Cause recheck |
| `step skip` | Only skippable items; 20-char reason (`checklist.py:889-915`) | Partly: R wants a named fallback class, not free text (R § "Nine mandatory gates", fallback paragraph) | N2, N3 | CHANGE: `--class browser-run|model-replay|unverified` | G2/G4 fallback |
| `step block --ask CLASS` / `unblock` | Stops the flow for a person; asks only from item 9 (`checklist.py:906-908, 935-946`) | Supported: ask-class stop (G7); one batched stop (R § "Humans enter") | Gate policy (N9) | KEEP; CHANGE class list (see § d) | G7, P10 |
| `session_hold` | Stop hook holds a session with an open item before a task exists (`checklist.py:969-995`) | Supported: Stop hook keeps the turn open (R § "What makes Phase 2 safe") | PD-137117 (N12) | KEEP | Phase 2 control |

### 3.2 `shipwright task` (`sw.py:884-1334`, `taskstate.py`)

| Part | What it does today | Research verdict | Fit | Verdict | Maps to |
|---|---|---|---|---|---|
| `task init` | Creates `<wt>/.shipwright/task.json`; gates from playbook unless any `--gate` is given (`sw.py:894-931`); `--verify`, `--route` | Partly. R: the CLI inserts mandatory gates; the plan cannot remove them (R § "What Phase 1 must produce") | Playbook gates fit (N6) | CHANGE: always add playbook gates; `--gate` only adds; refuse a second init | P8, G5 |
| `task approve` | Records numbered AC; approver = "the run itself" in a session (`sw.py:946-974, 1524-1529`) | Supported: human plan approval only for ask-class/multi-repo/epic (R § "How each idea fits", "Flag") | Zero stops target (N9) | KEEP | P1, P6 (partial) |
| `task triage` / `claim-check` | Stores a path and a self-chosen verdict (`sw.py:975-1001`) | Agent-written (ranked gap 1) | — | MERGE into checklist B8 (optional) | Optional: Cause recheck |
| `task repro-test` | Stores the test path; any non-zero exit is "red" (`sw.py:1002-1012`) | Supports G3 only weakly: no hash, no symptom | — | MERGE into B10 + G3 hash | G3 |
| `task gates` | Runs playbook gates (playbook command wins, `sw.py:694-706`), pytest baseline, LLM evals, integrity (`sw.py:1186-1218`). Exits 0 on failure (`sw.py:1334`) | Supported: G5, harness-run (R § "Nine mandatory gates") | Baseline only pytest (N7); affected-only gates are not auto (`sw.py:902`) | KEEP gate, CHANGE: non-zero exit on fail; tree hash per result; keep history; baseline for Jest and xUnit | G5 |
| `integrity` gate | Flags removed asserts, skips, deleted tests, lowered coverage (`integrity.py:44-96`; `sw.py:569-585`); override with reason | Supported: read-only tests (ImpossibleBench); R: "Extends integrity.py" (G3) | Fits all stacks | KEEP; extend with G3 hash lock | G3, G5 |
| LLM evals in gates | Runs playbook `llm_evals` when ask-class paths change; missing creds = unverified (`sw.py:709-744`) | Supported: optional "Real-model evaluation" (R § "Six optional steps") | Needs deploy/keys (N3); one run, no `repeat` | KEEP optional, CHANGE: `repeat ≥3` | Optional: Real-model evaluation |
| `task fix-round` | Counts rounds per issue, max 2 (`sw.py:1020-1030`; `taskstate.py:415-425`) | Supported: cap of 2 (arXiv 2604.10508, R § "What makes Phase 2 safe") | fe failure loop (N6) | CHANGE: the CLI counts gate/review failures itself; today the agent must call it, and `bug.json` never names it | Phase 2 control |
| `task review` / `ux-review` / `plan-review` | Store a self-declared verdict; file optional for `review` (`sw.py:1120-1133, 1181-1185, 1229-1242`) | Contradicted as proof (R § "How evidence stays out"); stacked reviewers (R § "What not to build") | Repo review skills (N10) | CHANGE `review` to G6 headless; DROP `ux-review` as default (optional only); `plan-review` only for flagged plans | G6 |
| `task criteria-check` | Pass needs any existing file + env string; unverified needs a reason (`sw.py:1161-1180`) | Partly: R wants harness-started browser run with screenshot hash (G2 fallback) | N2 | CHANGE: record the run that produced the screenshot (hash, URL, time) | P6, optional browser |
| `task blast-radius` | Stores a file and a self-declared level 1–5 (`sw.py:1152-1160`) | Optional "Blast radius", triggered by shared lib/DTO/`data-dgat` paths (R § "Six optional steps") | N1, N4 | KEEP optional; trigger by path rule; today required whenever `verify` is set (`taskstate.py:278-279`) | Optional: Blast radius |
| `task surfaces` | Lints a surface file, suggests scope (`sw.py:1134-1151`) | Supported: P4 (R § "What Phase 1 must produce") | N1 | KEEP (feature + multi-repo bug) | P4 |
| `task figma` / `design-check` | URL; report with 0 mismatches (`sw.py:1078-1098`) | Optional "Design and privacy checks" | fe only | KEEP optional | Optional: Design |
| `task route` / `tier` / `route` cmd | Router class + escalation; tier small by human name (`sw.py:1099-1119`; `route.py`) | Supported: plan sized per ticket (ranked gap 4) | N16 | CHANGE: router outputs the plan (gates + triggered steps), not only a tier | Plan sizing |
| `task access` / `local-attempt` / `skip-verify` / `mark-ui` | Record access, a stack failure, a waiver, UI mode (`sw.py:1053-1077`) | Supported in spirit: P7 prerequisites (R § "What Phase 1 must produce") | N8 | MERGE into a P7 probe (`shipwright preflight`) | P7 |
| `task default` / `need-human` | Record decisions; ask-class needs evidence (`sw.py:1243-1296`) | Supported: P10 (R § "What Phase 1 must produce") | N9 | KEEP | P10 |
| `task title-check` | Title starts with key, matches pattern (`sw.py:1013-1019`) | No evidence | N15 | MERGE into `task pr` (already done there, `sw.py:1580-1585`) | G8 |
| `task pr` / `pr-update` | Draft PR, refuses others' PRs, applies template; `pr-update` writes evidence block bound to HEAD (`sw.py:1297-1310, 1440-1508, 1571-1610`) | Supported: G8 + proof section (R § "What proof the draft PR must carry") | N15 | KEEP gate; CHANGE: write the evidence block at open | G8 |
| `task handoff` | Appends notes; `--final` renders from state (`sw.py:1031-1052`) | Supported: G9 | Fits | KEEP gate | G9 |
| `task done` | Refuses with unmet items or undeclared UI files (`sw.py:1311-1322`; `taskstate.py:243-292`) | Supported: goal gate (Attractor, R § "Every serious factory") | Fits | KEEP | G4–G9 exit |
| `task show` / phase text | Phase + next step (`taskstate.py:346-412`) | No evidence | Fits | KEEP | none |

### 3.3 Other commands

| Part | What it does today | Research verdict | Fit | Verdict | Maps to |
|---|---|---|---|---|---|
| `triage start` (Jira / `--text`) | Redacted ticket, attachments, open PRs (`sw.py:2099-2144`; `redact.py`) | Supported: P1, G1 | Jira read-only (N9) | KEEP gate | G1, P1, P2 |
| `triage brief [--check]` | Discussion scaffold + deterministic check (`discussion.py`; `sw.py:2096-2098`) | Supported: P10 | Fits | KEEP (inside P1/P10) | P10 |
| `triage check` | Lints a triage JSON report (`sw.py:2148-2167`; `checks.py`) | Old pre-checklist path | — | DROP for bugs (checklist covers it); see § e | none |
| `outcome` | Reads PR state, edits after last push, writes into `state.json` (`sw.py:1613-1645, 2145-2147`) | Supported: merge rate is the outcome metric (R table: AIDev, METR) | Fits | KEEP, CHANGE (see § f): keep outcome outside `state.json`; run it on a schedule | Telemetry |
| `scout`, `trace`, `checkout`, `lookup`, `proposal check`, `resolve`, `capabilities`, `contract` | Deterministic reads at origin/main, no model calls (`scout.py`, `routemap.py`, `investigate.py`, `resolve.py`, `capabilities.py`, `contract.py`) | Supported: short map, less context (R § "Context works best") | N1, N10 | KEEP as Phase 1 tools (P4, P5, P9) | P4, P5, P9 |
| `worktree new/list/clean` | New worktree from fetched origin/main; refuses an existing branch or open PR (`worktree.py:32-83`) | Supported (G1 duplicate check, worktree) | Fits | KEEP | G1 |
| `stack *`, `serve *`, `browser ready/plan/check/login`, `profile *`, `doctor` | Local stack, branch dev server, sign-in preflight, test-user profiles, machine check (`sw.py:1945-1988, 399-562, 239-397`; `doctor.py`; `profiles.py`) | Supported: P7 "prerequisites proven now" | N2, N8 | MERGE into one P7 probe that runs before Phase 2 | P7 |
| `playbook check/show`, `conform`, `pack check/status`, `knowledge check`, `review-skills` | Lint cited repo rules; conformance gate on added lines (`sw.py:155-179, 2274-2330`) | Supported: scoped rules from main, not copies (R § "Context works best", "What not to build") | N4, N10, N14 | KEEP | G5 (conform), P9 |
| `design-compare` | Figma vs browser values within tolerance (`sw.py:204-236`) | Optional design check | fe only | KEEP optional | Optional: Design |
| `delivery init/status/contract/done` | One ticket across repos (`sw.py:2021-2063`) | Partly: P4 PR order; epics later (R § "How each idea fits", Missions "Flag") | N1 | KEEP, low priority | P4 |
| `lesson add/list` | Lessons read at session start (`sw.py:1708-1734`; `session_start.py:14-20`) | No evidence | — | KEEP (cheap) | none |
| `resume` | Finds unfinished work from disk; tells the session to continue (`resume.py`) | Partly: R ranked gap 8 wants a check for an existing PR and partial edits before redispatch. `resume` reports a PR only for finished tasks (`resume.py:59-74`), no dirty-tree check | N12 | CHANGE: add PR, dirty-tree and missing-output checks | Rank 8 |
| `status` | Reads `state.json` snapshots (`status.py`) | No evidence | Fits | KEEP | Telemetry (display) |
| `repos` | Lists clones (`sw.py:2399`) | — | — | KEEP | none |

## 4. Hooks (`hooks.json` and scripts)

| Part | What it does today | Research verdict | Fit | Verdict | Maps to |
|---|---|---|---|---|---|
| PreToolUse `guard.py` (`hooks.json:4-12`) | Blocks secrets, `.git` edits, writes to `.shipwright/task.json`, force push, push to protected branch, `gh pr merge/ready/close`, infra and SQL drops (`guard.py:26-48, 455-562, 586-605`) | Supported: "if it must happen every time, make it a hook" (R § "Every serious factory") | Gate policy (N9) | KEEP; CHANGE: also protect `$SHIPWRIGHT_HOME/tasks/KEY/*` (checklist.json, state.json, scratchpad.md) and evidence folder | G7, G8, evidence store |
| PreToolUse `scope.py` (`hooks.json:13-21`) | Denies edits outside worktree/scope; phase blocks: no edits before items 1–8, criteria, and the failing test (`scope.py:61-98`; `taskstate.py:327-343`) | Supported: deterministic frame (Stripe, Attractor) | Fits | KEEP gate | G3 order, G7 scope |
| Stop `finish_gate.py` (`hooks.json:23-32`) | Blocks the stop once while `unmet()` is non-empty; allows on `stop_hook_active`, `need-human stuck`, or a blocked item (`finish_gate.py:45-74`) | Supported: Spotify stop hook; "Stop hook keeps the turn from ending" (R § "What makes Phase 2 safe") | PD-137117 (N12) | KEEP gate; CHANGE: log each block (§ f); `stuck` escape needs evidence the CLI checks | Phase 2 control |
| SessionStart `session_start.py` (`hooks.json:33-42`) | Phase + next step, last 8 lessons, `knowledge/hot.md` (1500 chars), handoff tail; resume hint (`session_start.py:52-78`) | Partly: short map (R § "Context works best") | Fits | KEEP | none |
| UserPromptSubmit `prompt_hint.py` (`hooks.json:43-52`) | Routes "shipwright KEY" to `ship`; resume and confirm hints (`prompt_hint.py:49-95`) | No evidence | Fits | KEEP | none |
| PostToolUse `post_task.py` (Bash) (`hooks.json:54-62`) | After `shipwright task`, prints phase + next (`post_task.py:14-27`) | No evidence; same text as `task` output (`sw.py:1328-1333`) | — | DROP (duplicate of the CLI output) | none |
| PostToolUse `knowledge.py hook` (`hooks.json:63-71`) | Lints a knowledge note after an edit (`knowledge.py:100-112`) | No evidence | Plugin-internal | KEEP | none |
| `modules: live.tsx` (`hooks.json:74-76`) | Status line and pane from `shipwright status --json` and running agents (`hooks/live.tsx`) | No evidence | Display only | KEEP | Telemetry (display) |

---

## (a) Parts that already implement a report gate well

- **G1 intake / P2.** `step start` routes to the confirm checklist on a finished task, a commit on origin/main naming the key, or an open PR (`checklist.py:116-222`). `triage start` stores `open_prs.json` (`sw.py:2136-2143`). `worktree new` refuses an existing branch or PR (`worktree.py:32-47, 69-71`). `task pr` refuses beside other people's PRs (`sw.py:1554-1568, 1595-1601`). All are CLI-run and read-only.
- **Confirm checklist C3/C4/C7.** Red at the before commit, green at the fix commit with the same command, verdict computed by code (`checklist.py:552-587, 759-783`). This is the G2/G4/G9 shape the report asks for.
- **G2 run mechanics.** The harness runs the command, refuses "did not run" exits and outputs, and requires the symptom (`checklist.py:55-57, 363-396`); `on_main` refuses a run on another branch (`checklist.py:813-835`).
- **G8.** `--pr` checks open, draft, head = worktree HEAD (`checklist.py:459-484`); guard blocks merge/ready/close (`guard.py:43-44`); fresh items reopen on any content change (`checklist.py:669-689`).
- **Integrity gate.** Deterministic check for weaker tests, fails closed (`integrity.py:87-96`).
- **Gate commands from the playbook.** A playbook gate runs the playbook command even if task.json says otherwise (`sw.py:694-706`).
- **Stop hook.** Holds open work, scoped to the session that worked it (`finish_gate.py:21-74`; `checklist.py:969-995`).

## (b) Report gates and data points with NO implementation today (build list)

| Item | Status | What is missing |
|---|---|---|
| G3 test lock | Missing | No hash of the red test file. `task repro-test` stores a path only (`sw.py:1002-1012`). Integrity counts asserts only (`integrity.py:9`) |
| G4 tie to G2/G3 | Partial | Bug B11 does not check it reruns B3/B10 commands (`bug.json:103-118`) |
| G5 baseline for Jest/xUnit | Missing | `baseline_check` returns `None` unless "pytest" is in the command (`sw.py:628-629`) |
| G5 result bound to tree | Missing | Gate records hold `at` only, no tree hash (`sw.py:1202`); overwritten each run |
| G6 headless reviewer | Missing | Agent spawns reviewers and writes the file (B13); `task review` verdict is self-declared (`sw.py:1229-1242`) |
| G7 path-matched ask-class stop | Missing | `ask_classes` used only in surface lint (`checks.py:341-388`) and as a note in `need-human` (`sw.py:1290-1295`); no hook or gate matches the diff |
| G8 CI record | Missing | No read of CI checks on the PR head; no "local vs CI disagrees" flag (R § "How evidence stays out") |
| G9 rendered-only handoff | Partial | Renderer exists (`sw.py:1389-1411`) but B15 accepts any file |
| Proof section at PR open | Partial | Only `pr-update` writes it (`sw.py:1479-1508`); `task pr --body-file` uses agent text (`sw.py:1590-1606`) |
| P6 proof plan | Missing | No per-criterion "command or evidence class" record |
| P7 prerequisites probe | Partial | Tools exist (`doctor`, `browser ready`, `stack`), no Phase 1 gate that runs them together |
| P8 baseline on main before build | Missing | Baseline runs only after a gate fails, only pytest (`sw.py:1203-1206`) |
| P9 owners per work item (bug path) | Missing | `repo_experts_problem` checks only feature plans (`sw.py:671-684, 1120-1133`); bug briefs not checked |
| Plan JSON (`plan.json`) with gates the agent cannot remove | Missing | No plan file; router sets a tier only (`sw.py:908-919`) |
| Optional-step triggers by rule | Missing | B4–B8 run on every bug; only B3/B4 are skippable |
| Named fallback classes | Missing | `step skip` takes free text (`checklist.py:889-915`) |
| Resume contract (rank 8) | Partial | No PR/dirty-tree check before redispatch (`resume.py:59-74`) |
| Behaviour evals for items 9–15 (rank 7) | Missing | Not in this scope's code; N says no eval covers 9–15 |

## (c) Where the agent can still write its own evidence

1. **`checklist.json` is not guarded.** Guard protects only `.shipwright/task.json` (`guard.py:32, 489, 603`). `$SHIPWRIGHT_HOME/tasks/KEY/checklist.json` can be edited with Write/Edit to set `"status": "done"`. `scope.py:85` lets shell writes outside the worktree through.
2. **`task.json` via inline code.** `check_code` does not look for the state file (`guard.py:439-452`); `python3 -c "open('.shipwright/task.json','w')..."` passes. Guard docstring admits it (`guard.py:12-14`).
3. **`state.json` snapshot** is unguarded; the Stop hook's `recent_task` trusts its `status` and `updated` (`finish_gate.py:26-36`).
4. **B3 outside git.** `off_main` returns "" when the cwd is not a git checkout (`checklist.py:827-829`). `sh -c 'echo SYMPTOM; exit 1'` run from `/tmp` closes B3 and B4.
5. **Symptom chosen by the agent.** The fail check is "symptom text in output" (`checklist.py:385`); the agent picks both the command and the text.
6. **B11 any two passing commands** (`checklist.py:652-664`); not tied to B10/B3.
7. **B12 always passes** with the hinted command: `task gates` returns 0 on failure (`sw.py:1334`). Any other passing command also closes it.
8. **`--file` items B1, B8, B13, B15, C6:** content is checked only for size and section words (`checklist.py:399-414`). `this_run` uses mtime (`checklist.py:750`).
9. **Notes as sole closure:** B2 (plus brief check), B6, C2 (plus fix), C7 (verdict checked) (`checklist.py:590-592`).
10. **Self-declared verdicts and levels:** `task review`, `ux-review`, `plan-review`, `claim-check`, `blast-radius --level` (`sw.py:975-981, 1120-1133, 1152-1160, 1181-1185, 1229-1242`).
11. **Agent-chosen gates.** Any `--gate` at `task init` replaces all playbook gates (`sw.py:899-902`); a custom name is not overridden (`sw.py:701-704`). `--verify none` at init drops browser, surface, plan and blast-radius needs (`sw.py:903`; `taskstate.py:451-454`).
12. **Human names as strings.** `task tier --by`, `skip-verify --by`, `access --by`, `step unblock --decision` accept any text (`sw.py:1055-1077, 1113-1119`; `checklist.py:935-946`).
13. **Stop escapes:** `task need-human --class stuck` with any evidence text lets the turn end (`finish_gate.py:61-62`; `sw.py:1279-1289`); `step block N --ask stuck` likewise (`finish_gate.py:63-66`).
14. **`criteria-check --result pass`** needs only some existing file and an env string (`sw.py:1176-1177`).
15. **`task init` overwrite.** A second init resets gates, criteria and fix rounds (`sw.py:894-931`); `bug.json:86` warns but the CLI does not refuse.

## (d) Contradictions between parts

1. **Ask-class lists differ.** `checklist.py:59`: `personal-data, production, duplicate, stuck`. `taskstate.py:169-171`: `privacy, prod, stuck, access-unrecoverable`. `bug.json:86`: "personal data, production". `step block --ask privacy` and `task need-human --class personal-data` are both refused.
2. **B12 hint vs CLI exit code.** `bug.json:128` closes B12 on `shipwright task gates` exit 0; that command exits 0 on gate failure (`sw.py:1334`).
3. **B8 vs item order.** B8 says "record it with `shipwright task claim-check` once the task exists" (`bug.json:72`), but the task is created at B9, and `unmet()` ignores `claim_check` for checklist bugs (`taskstate.py:249-250`).
4. **B13 vs task state.** B13 tells the agent to record `shipwright task review` (`bug.json:133`), but `unmet()` skips the review check when a checklist exists (`taskstate.py:280-281`). The PR template tick still reads `t["review"]` (`sw.py:1374-1375`).
5. **Hidden required step.** `task approve` is not a checklist item, but `scope.py` blocks every edit until it runs (`taskstate.py:338-340`); `_bug_phase` inserts it between B9 and B10 (`taskstate.py:397-399`). The checklist claims to be "one ordered checklist" (`bug.json:3`).
6. **"No plan review for a bug" vs `verify` needs.** `bug.json:133` says no surface map or UX review for a bug; `task init --verify` still makes blast radius and browser criteria required (`taskstate.py:276-279`), and `ui_unmet` skips UX review only when a checklist exists (`taskstate.py:481`).
7. **Fix-round cap.** R and `taskstate.py:415` cap at 2, but no bug item calls `task fix-round`; the cap is not applied on the bug path.
8. **Docstring vs code.** `taskstate.py:3-4` says gate results are "never from what a model claims"; `effective_gate_cmds` says the state can drop a gate (`sw.py:697-698`), and `--gate` replaces playbook gates (`sw.py:899-902`).
9. **Dead branch.** `t["repo_review_skills"] = ...` sits after `pass` inside `except` (`sw.py:926-928`); it runs only when `base.json` is missing. `refresh_repo_review` (`taskstate.py:204-216`) masks it.

## (e) Dead or unused parts

- `sw.py:928`: misplaced line (see d.9).
- `post_task.py`: repeats the phase/next text that every `shipwright task` command already prints (`sw.py:1328-1333`).
- `triage check` + `lint_report` and `task triage REPORT.json` (`sw.py:2148-2167, 992-1001`): the pre-checklist triage path; B9 uses `task triage claims.md`.
- `task skip-verify` (`sw.py:1072-1077`): no skill or agent names it (grep over `skills/`, `agents/`).
- `outcome` stored in `state.json` is lost: `write_snapshot` rewrites the file on every task save without the `outcome` key (`taskstate.py:132-165`; `sw.py:1642-1644`). `outcome` is not in the `sw.py` docstring and nothing calls it; only `skills/ship/SKILL.md:26` mentions it.
- `task title-check` duplicates the check inside `task pr` (`sw.py:1013-1019` vs `1580-1585`).

## (f) Observability of Shipwright's own runs

### What is recorded today

| Store | What it holds | Where |
|---|---|---|
| `tasks/KEY/scratchpad.md` | One line per start, close, rejected evidence, skip, block, reopen, verify. Date only, no time, no session id | `checklist.py:263-267, 805-808, 913, 944` |
| `tasks/KEY/checklist.json` | `started` (date), `started_ts` (epoch), item `closed` (date only), every evidence piece including rejected ones with `why`, run `exit`, `seconds`, `tail`; `previous` attempts on reopen; last 10 session ids; verifications | `checklist.py:97-99, 215-217, 378, 682, 802, 871-873` |
| `<wt>/.shipwright/task.json` | Per gate: `cmd, exit, at, tail, baseline` (last run only, overwritten); `fix_rounds` per issue; `criteria_checks.at`; `need_human.at/answered_at`; `local_attempt.at`; `integrity_override.at`; session ids | `sw.py:1197-1206, 1020-1030`; `taskstate.py:66-68, 418-425` |
| `tasks/KEY/state.json` | Snapshot: phase, steps, gate status, `human_stops`, `defaults`, `unverified`, `updated`; `outcome` (lost on next save) | `taskstate.py:132-165`; `sw.py:1642-1644` |
| `handoff.md` | Notes with date and phase | `sw.py:1038-1044` |
| `.last-clean-stop` | Epoch of the last normal stop | `resume.py:159-165` |
| `evals/run_evals.py` | Seconds and `cost_usd` per eval case (evals only, not real runs) | `evals/run_evals.py:73, 86-91` |
| `live.tsx` | Running agents in the status line; not stored | `hooks/live.tsx` (session.start handler) |

### What is missing to answer the four questions

- **Time and cost per run and per step.** No token, cost, turn or model record for real runs (grep finds none in `scripts/`). Step closures carry a date, not a time (`checklist.py:802`). Only the check command's own `seconds` is kept (`checklist.py:378`). Subagent count is shown live but never stored.
- **Where runs fail or stall.** Stop-hook blocks are not logged (`finish_gate.py:77-91`). Guard and scope denials are not logged (`guard.py:608-634`; `scope.py:101-109`). No per-event timestamp, so a stall gap cannot be measured. Gate history is overwritten (`sw.py:1202`).
- **How often a gate rejects evidence.** Derivable by hand from `ok:false` evidence in `checklist.json` and "evidence rejected" scratchpad lines, but there is no reason code and no aggregate.
- **What merged.** `outcome` is manual, not scheduled, and its result is overwritten (see e).

### Minimal run-telemetry record

One JSON line per event, appended by the CLI and the hooks, never by the agent.

- **Where:** `$SHIPWRIGHT_HOME/telemetry/events-YYYY-MM.jsonl` (one file for all tickets, easy to aggregate), plus a guard rule that denies Write/Edit/redirects to `$SHIPWRIGHT_HOME/telemetry/` and `tasks/*/`. A `shipwright stats` reader prints per-run and per-step totals. Local only; nothing is sent.
- **Writers:** `checklist.journal()` and `save()` (step events), `task gates` (gate events), `finish_gate.py` (stop_block, clean_stop), `guard.py`/`scope.py` (deny), `session_start.py` (session_start), a Stop/SessionEnd pass that reads usage from the hook input's `transcript_path` (tokens, cost, turns, subagent count), `task pr` and `outcome` (pr events).
- **Fields:**

| Field | Example | Note |
|---|---|---|
| `v` | 1 | schema version |
| `ts` | `2026-11-18T14:03:22Z` | UTC, seconds |
| `run` | first 12 hex of sha256(session_id) | no raw id needed |
| `ticket` | `PD-138497` | project key, not text |
| `checklist` | `bug` / `confirm` / `feature` | |
| `plugin` | `0.14.9` | version |
| `event` | `step_open`, `step_close`, `step_skip`, `step_block`, `evidence_reject`, `gate_run`, `fix_round`, `review_run`, `stop_block`, `hook_deny`, `session_start`, `session_end`, `pr_open`, `outcome` | enum |
| `item` / `gate` | `3` / `lint` | |
| `result` | `ok`, `fail`, `baseline`, `skipped`, `blocked` | |
| `reason` | `symptom_missing`, `off_main`, `not_run`, `stale_file`, `ask:schema` | enum code, never free text |
| `exit`, `secs` | `1`, `42.3` | for runs |
| `tree` | git tree id | ties the event to code |
| `tokens_in`, `tokens_out`, `cost_usd`, `turns`, `subagents`, `model` | from transcript at `session_end` | |
| `pr_state` | `open` / `merged` / `closed`, `edited_after_push` | for `outcome` |

- **No personal data:** no ticket text, no command output, no file contents, no user names, no absolute home paths, no emails (run `redact.text` on anything string-valued as a second line of defence).
- **Answers:** duration and cost per run = sum by `run`; per step = gap between `step_open` and `step_close` plus cost share; stalls = largest `ts` gaps and `stop_block` counts; rejection rate = `evidence_reject` / (`evidence_reject` + `step_close`) per item and reason; merged = latest `outcome` per ticket.
