# Shipwright plugin: todo

Learnings from PStack and EGM mapped to layers (see docs/design.md). Status as of this file.

- [x] Guard hook (secrets, force push, merge, publish, destructive deletes)
- [x] Intake: Jira CLI reader, untrusted text
- [x] Triage: RCA (how-sure ladder), independent claim verifier, human Q&A, reproducer, report checker
- [x] Task state `.shipwright/task.json` (scope, approved criteria, gates, review, bug repro test)
- [x] Finish gate (Stop hook, loop guard): cannot stop an active task with unmet gates
- [x] Scope hook (PreToolUse): edits outside the approved scope are denied
- [x] `shipwright task` commands: init, approve, repro-test, gates (records real exit codes), review, show, done
- [x] Plan skill: Alternatives Rule + Zero-Decision Rule + zoom-out (features), human approves criteria
- [x] Implement skill: failing test first for bugs (PStack), repo's own experts
- [x] Ship skill: the end-to-end flow tying the phases together
- [x] Independent reviewer subagent: fresh context, sees diff + criteria only (EGM goldfish)
- [x] SessionStart context hook (reports the active task and what is still needed)
- [x] UI evidence (`task init --ui`, `task evidence`) and `task pr` (draft only, needs done task, named human, ticket-keyed title, non-protected branch)
- [x] Phase order enforced by hooks (no edits before approval; bug test first) and ticket-key prompt hint
- [x] Phase model: triage, plan, test-first, implement, verify-ui, review, finish, handoff; each hook (SessionStart, every prompt, after each task command, Stop) names the skill or agent for the current phase
- [x] Research phase for features: researcher agent (repo first, then open-source and paid options, validated with a how-sure level), `research check` linter, new dependency or paid service needs human approval, skipping is the human's recorded call
- [x] Live run 1 (scratch repo, claude -p): plugin loads, SessionStart fires, Claude auto-picks shipwright:ship, task init runs, research phase blocks edits, Claude stops and asks the human instead of skipping
- [x] Chief agent (coordinates and verifies, never implements), implementer agent, bounded verify-and-fix loop (`task fix-round`, 2 rounds then escalate), handoff file shown at session start, red gate (`repro-test --run` must fail), cross-repo delivery record (`delivery init|status|contract|done`)
- [x] Verification checklist, prove-a-positive, real-artifact and root-cause principles in the reviewer and chief; `interrogator` agent (different model, keeps only proven findings); red gate for features in the implement skill; lessons file (`lesson add|list`, shown at session start)
- [ ] Driver ideas from neo: state-change notifications, one Slack thread per task, previous-message capture, execution-time rechecks, keep raw stream-json per run, keep unknown events
- [ ] Watches: scheduled read-only investigations with keyed findings, post-deploy monitoring (later)
- [x] Driver v1 (`driver/swdriver.py`): start/answer/list/stop/watch, per-run files with raw output kept, budget/turn/time limits, status-change notifications (log + `SHIPWRIGHT_NOTIFY_CMD`), approver list, answers recorded verbatim with name; `shipwright checkpoint` stops a headless chief at a decision. Live-tested once on a scratch repo (plan checkpoint, $0.12)
- [x] Slack bridge (`driver/slack_bridge.py`): `ship ...` message starts a run, one thread per task, checkpoint posted in the thread, only a later approver reply answers, fails closed. Tested against a fake Slack API only
- [x] Browser verification of every approved criterion (`acceptance-verifier`, `task criteria-check`: a pass needs a screenshot and a non-production URL) and `ux-critic`; a UI task cannot finish without both; `task done` checks the diff against the playbook's `ui_paths` so a UI change cannot skip them. Not yet run live in a browser
- [x] Verification mode per repo (playbook `verify_mode`: fe-workspace ui, the three backend repos api); `access` phase before building (environment, test user, signed-in session; no credentials stored, never production); `api-verifier` agent for backend changes; `skip-verify` is the human's recorded call. Not yet run live
- [ ] Full-stack setup (frontend and backend running together) for UI changes that need a backend change: not built; the chief asks the human how to run it
- [ ] UI detection beyond fe-workspace (only fe-workspace has `ui_paths`; the other repos have no UI)
- [x] Engineering-head routing: `triage start` prints a route by ticket type (bug: triage, story/task: deliver, epic: program); epic mode: `epic init|status|approve|next|set` (children and blockers from Jira, human approves scope), `swdriver epic run` (each approved child as its own chief session, dependency order, concurrency and budget limits). Not yet run live on a real epic
- [ ] Create the Slack app and bot token, run the bridge against real Slack
- [x] Jira listener (`driver/jira_listener.py`): label starts a run, one run per ticket, checkpoints as comments, only a later approver comment answers, fails closed. Tested against a fake Jira CLI only
- [ ] Always-on host, scoped tokens, per-run sandbox, managed settings
- [ ] Live run of the chief on a real ticket
- [ ] Live run 2: the later phases (skip-research, approve, implement, gates, review, finish) with the human's own words
- [x] Repo playbooks for fe-workspace, Degreed, degreed-coach-builder, degreed-assistant (gates, experts, rules, never, PR title rule, each cited to a file and line; `playbook check` verifies citations on disk and warns when a gate is not near its cited line; `task init` loads safe gates; `task pr` enforces the PR title rule). Drafted by read-only agents from each repo's own files; humans should review them.
- [ ] Playbook review by each repo's owners, and refresh when repo files change
- [ ] Evaluate the reviewer and skills with `claude plugin eval`
- [ ] Managed-settings pack + install guide
- [ ] Triage end to end on a real bug on staging (AIDATASCI-5418 waiting on the human's answers)
- [ ] One real ticket per repo, scored
- [ ] Plugin icon (cosmetic)


## Autonomous engineering agent: layered skills and agents (planned 2026-11-05)
Aim: pick up any work item, understand it with repo knowledge, find surfaces and work items, answer open questions from code (ask the human once for the rest), plan per work item (FE, backend, tests), build, verify with proof, review, check blast radius and regressions, fix, update the PR, stop.
- [x] Research first: which existing skills, agents and tools fit our codebases best for each layer; recorded in docs/research-layers.md with a consolidated adopt/adapt/build table. Open: Figma plan and rate limit, pixel tolerance, legal reads (Serena GPL, Taskmaster), vendor data decisions
- [ ] `understand` skill + `repo-mapper` agent: cited per-repo knowledge pack (architecture, conventions, owners)
- [ ] `surface-map` skill: which FE, API, DB and test surfaces a ticket touches, each cited
- [ ] `decompose` skill: work items with dependencies; what exists vs new
- [ ] `open-questions` skill: answer from code with citations; one batched ask for the rest
- [ ] `plan-item` skill: per work item, FE/backend/test steps and checkable criteria; one approval
- [ ] Layer build skills: `angular-build` (angular-expert, apollo-expert), `dotnet-build`, `python-build`, `sql-build`, using each playbook's rules
- [ ] `test-author` agent per layer (fails before, passes after)
- [ ] Rule-conformance checks per repo (design tokens for FE; standards for backend)
- [ ] `figma-verify` skill + agent: Figma MCP design, token-level comparison and screenshot diff with an agreed tolerance (100% by screenshot is not literally achievable; decide the tolerance with the human)
- [x] (partly) `blast-radius` skill adapted from PStack (how-sure ladder, prove the one fact by running code) with `task blast-radius` gate; `drift-check` skill adapted from EGM; EGM plan standards (Alternatives Rule, Zero-Decision Rule, zoom-out) in `skills/plan/standards.md`; PStack test-first guardrails and interrogate rules folded in; THIRD_PARTY_NOTICES.md. Still to do: wire `nx affected` / `dotnet affected` / testmon commands per repo playbook, and run it live
- [ ] (original item) `blast-radius` skill + agent: callers and consumers found, targeted tests and regression run, proven not asserted
- [ ] `pr-update` skill: update an existing PR (body, evidence, checklist) and stop
- [ ] A real run on one ticket per repo, scored

### Still to pull (read, vet, adapt with attribution)
- [x] EGM `egm-bootstrap` -> `understand` skill + `repo-mapper` agent + `pack check|status`; `surface-map` skill + `surface check` + `task surfaces` (surfaces, existing vs new, work items with dependencies and cycle check, open questions answered from code or handed to the human); surface-map is a phase before the plan for playbook repos. Not yet run live on a real ticket
- [ ] Install/adopt the Anthropic LSP plugins (typescript-lsp, pyright-lsp, csharp-lsp) where available and check csharp-ls on the full Degreed solution
- [ ] EGM review stages (fresh-context goldfish reviewers: comprehension test, critic, implementation-readiness) -> plan review before approval
- [ ] EGM `egm-brainstorm` / `egm-draft` / `egm-resolve` for feature design docs (decide which fit)
- [ ] PStack `in-your-own-words` (restate intent), `correct` / `reflect` (lessons), `show-me-your-work` (proof artifacts)
- [x] Live-tested `repo-mapper` on a real area (degreed-assistant app entry): checker accepted; found gaps and fixed those a checker can enforce (a "None" needs `lines_read` >= file length; `route` verified near its line; `cross_repo` ends cited and verified; `not_read` and env-dependent behaviour fields). Still not enforceable: completeness of a pack (a mapper can omit things) and that a free-text invariant is true

## Built on 2026-11-05 (goal: all layers)
- [x] Plan review (`plan-reviewer`, fresh context; `task plan-review`; `task approve` refuses without it for playbook repos)
- [x] Layer build skills `angular-build`, `dotnet-build`, `sql-build`, `python-build` grounded in each playbook's cited rules; `test-author` agent
- [x] Conformance engine: cited mechanical rules per repo, checked on the branch's added lines, 13 rules each proven on a violation and on clean code; an automatic gate
- [x] Design verification: `design-compare` (Figma values vs browser-computed values within a stated tolerance, optional pixel signal), `design-check`, `design-verifier`, `figma-verify`; a UI task with a Figma link cannot finish without it
- [x] `pr-update`: evidence block bound to the commit, replaced in place; guard blocks merge, close, ready, approve, auto-merge by CLI or API
- [x] Impact commands per repo in the playbooks (inferred ones flagged); `blast-radius` uses them
- [x] Integration test: one task walks every phase through the real CLI
- [ ] Needs the human: Figma plan/rate limit and pixel tolerance; Slack app token; approver list; a real ticket per repo to score; legal reads; install the Anthropic LSP plugins
- [ ] Cannot be enforced by a checker: completeness of a knowledge pack, truth of free-text invariants, quality of an agent's judgement (needs scored runs)
- [x] Live run 2 (real chief, clone of degreed-assistant with playbook, $0.96, 20 turns): task init loaded playbook gates incl. conformance, repo-mapper pack checked, surfaces recorded, stopped at a questions checkpoint. Found and fixed: `task init --help` created a task keyed `--help`; `surface check` used the clean clone while `task surfaces` used the worktree
- [x] End-to-end simulation (docs/e2e-simulation-2026-11-05.md): real chief and real agents took a small feature from `task init` to `task done` in a throwaway repo; result verified independently. Found and fixed three bugs. Cost about $2.29
- [ ] Risk tier: trim verification for tiny changes (a two-line change cost about $2.29 with every agent running)
- [ ] Real runs still needed: a real repo with a playbook to a finished change; a UI change (browser, Figma, UX); a cross-repo delivery; a real approver
