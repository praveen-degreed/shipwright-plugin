> Archived 2026-11-21: history, not current.

# Shipwright as a team: planned changes, layer by layer

Written 2026-11-18, after the NEW-1 run (the Protiviti live-transcript toggle) and the person's review of it. Nothing here is built yet.

## Why change the design, not patch it

The plugin has the parts of a team (a chief, experts, a reviewer, verifiers, a CLI that checks proof), but they run as a workflow: a fixed order, every helper every time, nobody judging what the ticket needs, and nobody owning the outcome. Each failure was then patched where it showed, and the next real run failed somewhere new.

NEW-1 in numbers: 69 main actions (27 of them bookkeeping), 4 subagents, 3 failed reviewer attempts, about 25 minutes, 243 turns, 12.9M cache-read tokens, and no PR. The cause was right; the fix landed on the symptom (it caught the backend's 403) instead of the cause (a gate that admits Ask-Maestro-only orgs). The person had already decided the right fix in another session: show Live Transcript and Animations only when `maestroGa` is on, and keep the AI consent row.

The plan: one design change around a team, judged by real runs on a fixed set of tickets, not by unit tests alone.

## The roles

| Role | Does | Does not |
|---|---|---|
| **Chief (the lead)** | Reads the facts, sizes the ticket, decides the route and who is needed, writes the one shared brief, does a small fix itself, stops and reports after a repeat failure | Run steps nobody needs; hand over without the reasons |
| **Specialists** (reproducer, repo expert, browser verifier, cause recheck) | One job each, called by the chief for a stated reason, with the shared brief | Run because "it is item N" |
| **Independent reviewer** | Reviews the diff against the brief and the criteria, in a clean context | Know the author's reasoning; see Shipwright's own hints |
| **CLI (the referee)** | Checks proof: red before, green after, gates, one review, the PR proof section; sets a floor from facts; records telemetry | Choose the route; decide who works |
| **Person** | Decides what only a person may decide; reads the PR | Answer questions mid-run |

## Layer by layer

### 1. Entry: `ship` and the bug and feature skills

**Change**
- `ship` starts a run and hands it to the chief; it stops being a long rulebook.
- The bug checklist stops being "the plan". It stays as the list of proof the referee checks, not the order the chief must walk.
- Load a short core (about 1,500 words: the roles, the floor, the proof rules) instead of about 8,500 words up front; each specialist's skill loads only when that specialist is called.
- A request can carry a decision the person already made: `shipwright triage start --decision "TEXT"` (or the ticket's own text), so the run uses it instead of deciding again.

**Why**
- The checklist made the chief a step-runner (`skills/bug/SKILL.md:8`: "The checklist is the plan … you do not keep the order in your head").
- NEW-1 started with about 40k tokens of context before any work, and grew to 130k.
- The person's decision on NEW-1 had no way in.

### 2. The chief (the lead)

**Change**
- The chief asks, at the start and again when facts change:
  1. How big is this (repos, layers, risk)?
  2. Where is the cause, and does the planned fix land there?
  3. Has the person decided, or does the request offer options that need a recorded decision?
  4. What proof does each criterion need, and is that environment ready?
  5. Who is needed? Usually: the chief, one reviewer, and a browser check when the screen is the proof.
  6. When to stop: after two failed attempts at the same step, report the blocker instead of looping.
- The chief may write a small fix itself. It calls an expert when the change is large, unfamiliar, or in a repo that has its own expert for that kind of change.
- The chief writes one **shared brief** (the cause with its cited lines, the person's decision, the fix design, the proof plan) and every helper gets it.
- The chief owns the outcome: a failure that repeats is reported with what was tried, not retried.

**Why**
- `agents/chief.md` already describes an owner, but for bugs it defers to the checklist and is not allowed to edit, so every fix needed an expert subagent with a brief and a handoff.
- "You do not implement" was there so the author would not check its own work. The CLI now runs and checks the proof itself, and an independent reviewer still reads the diff, so that reason is covered.
- NEW-1's fix went to the symptom because nothing carried "fix the gate" from the cause to the build, and its reviewer failed three times with nobody stepping back.

### 3. Specialists (agents)

**Change**
- Each agent has one job and is called by the chief with a reason, not by item number.
- The repo's own expert is used when the repo has one (fe-workspace `angular-expert` and `apollo-expert`); the plugin's `angular-nx-expert` is removed. The .NET and Python experts stay only as fallbacks for repos without their own.
- Copied repo rules are removed from the plugin's agents and knowledge notes; each agent reads the repo's own `CLAUDE.md` and standards.
- `ux-critic` and the interrogator are dropped as separate agents; their checks go into the single reviewer's prompt.

**Why**
- NEW-1 used the plugin's Angular expert although phase 1 listed fe-workspace's.
- The 4 subagents produced twice the main run's output (68k against 31k tokens), mostly for steps the main agent could do with the same evidence.
- Research: one writer plus a clean-context reviewer works; stacked reviewers add noise.

### 4. The CLI as referee (`shipwright step`, `task`, gates)

**Change**
- **Keep** every proof check: the bug confirmed (browser on staging, or a run), the test red on main's code (`--red-on-main`), the same commands green on the fix, gates judged against main, a test run on the changed code, one review the CLI started, CI on the PR head, and the PR proof section written by the CLI.
- **Add a floor from facts** (no judgment): a front-end cause needs a browser check; two or more repos, or auth, data, prompts or personal data, needs the full set; one repo, one layer, a cited cause and no open decision is "small". The chief may add effort; it needs a written reason to go below what the facts suggest.
- **Add the fix design** to `step facts`: the cause line comes from item 5's cites; the fix must change that line or state why not; options in the request become a recorded decision; the proof for each criterion follows from the cause layer.
- **Check the team against the plan**: the experts actually started (from telemetry) must match the owners phase 1 named.
- **Cut bookkeeping**: commands that only re-record what the CLI already saw are merged or removed (for example the task layer's own criteria, gates and review records that duplicate checklist items).

**Why**
- The CLI's checks were the part that worked; they stay as the referee.
- 27 of NEW-1's 69 actions (39%) were bookkeeping.
- "unit" was accepted as the proof for a front-end change; a fix away from the cause was accepted without a word.

### 5. Hooks: who the plugin governs

**Change**
- **Run ownership**: `step start` (or `ship`) writes a run record with the owning session. The guard's scope rules, the Stop hold and the next-step hints act only for that session.
- Every other session (the person chatting, the reviewer the CLI starts, someone watching) gets only the always-on safety rules: no merge, no production, no secrets, no pushing to protected branches.
- Read-only commands (`step list`, `step show`, `telemetry`) never take ownership. `resume KEY` passes ownership to the session that continues the run.
- The guard's inline-code rule matches the path a script writes, not every word in it.

**Why**
- NEW-1's reviewer, started by the CLI, loaded the plugin, read the "open NEW-1 work" hint and answered about the checklist; item 13 could not close.
- A session that only looked at the checklist, or whose shell was in the worktree, was held at every item.
- The person's interactive session got "not set up", resume prompts for another ticket and a delivery hint on a login command.
- The inline-code rule blocked legitimate edits of test files three times.

### 6. Environment: where proof runs (browser, local setup)

**Change**
- Phase 1 records the environment each criterion needs: the origin (served branch or local stack), the user, and any org capability the bug depends on.
- `browser ready` provides it: it carries the saved staging sign-in onto the served local origin; for a capability no test org has, it applies a declared network override in Playwright and says so in the evidence ("simulated: /maestropreferences returns 403").
- If an environment cannot be provided, `step facts` says so before the build, not at the end.
- The local stack set-up for .NET and Python (`docs/local-stack-setup.md`) is a one-time task for the person, named once by the probe.

**Why**
- NEW-1: staging was signed in, but the served branch on localhost was signed out, so every UI criterion ended unverified.
- No test org has only Ask Maestro, so the bug could not be shown in a browser; a network override would have shown it on the real page.
- `~/Degreed/local-stack` has no clones, so .NET and Python fixes cannot be checked locally.

### 7. Knowledge and observability

**Change**
- The handoff closes only with knowledge notes that pass the quote check, or a stated reason why there are none.
- `shipwright knowledge review` lists waiting notes for the person to accept or reject.
- After merge, `shipwright outcome` proposes notes from the PR and its review, and reruns the Datadog query from phase 1.
- Telemetry stays as it is (one line per event, tokens per session) and feeds the benchmark below.

**Why**
- Twelve proposed notes were waiting and none had been accepted; the bug path proposed none.
- Nothing checked a fix after merge.

### 8. How a change is judged: the benchmark

**Change**
- A fixed set of real tickets with known right answers, rerun after every design change:
  - NEW-1 (Protiviti toggle): the right fix is gating Live Transcript and Animations on `maestroGa`;
  - PD-138652 (the passing-score switch);
  - AIDATASCI-5083 (must stop for the schema decision);
  - one more front-end bug.
- For each: reached a PR or stopped for the right reason; the fix matches what the person would do; actions, tokens and minutes from telemetry.
- A change is done when the benchmark shows it, not when its unit tests pass. Unit tests only keep old fixes from breaking.
- When a real run fails, name the design gap first, and change a rule rather than add one. The same gap twice means the design is wrong.

**Why**
- Every stage today passed its unit tests, and every real run then found a new gap.
- Without a fixed benchmark there was no way to tell whether a change helped or only moved the failure.

## Order

1. **Hooks: run ownership** (layer 5). It unblocks the review and removes the holds and the noise.
2. **Chief and entry** (layers 1 and 2), with the **CLI floor and fix design** (layer 4). This is the change from workflow to team.
3. **Specialists** (layer 3): the repo's own experts, fewer agents.
4. **Environment** (layer 6): the local sign-in and the network override.
5. **Knowledge** (layer 7).

The benchmark (layer 8) is set up first and rerun after each step.

## Expected result

On a ticket like NEW-1: about 15 to 25 actions, one reviewer, a browser check only when the screen is the proof, the person's fix (the gate narrowed at the cause), a draft PR with the proof section, and a cost well under the earlier $2.82 run. Not promised: that no new gap appears. The difference is that each one is traced to the design before any code is written.
