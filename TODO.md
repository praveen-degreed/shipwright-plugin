# Shipwright: todo

> **Standing rule (user, 2026-11-10): whatever the user asks is added here**, with a date and a status, whether it is done at once or later. Newest first. Update the status when it changes; never drop a line.

## Requests log
Status: `done` (built and checked), `partial`, `open` (nothing yet), `decision` (waiting for the user), `access` (needs the user's sign-in or an environment).

| Date | Request | Status | Where |
|---|---|---|---|
| 11-10 | (found) Skills still hardcode `~/.shipwright/...` (triage, plan, implement): a run writes into the real home, not SHIPWRIGHT_HOME | open | replace with `$SHIPWRIGHT_HOME` and add a drift-guard test; do after the PD-137738 build run ends |
| 11-10 | Why does Shipwright keep waiting for a human? Backend changes must be tested locally before the PR, with PR review all done before the PR | partial | answered (hard plan gate; plan asks questions it could default; D1 recorded not built); building now: standing authorization (stated once in the person's words, scoped), plan defaults, stop conditions, local-test rule for backend changes; D1 moves from `decision` to `in progress` |
| 11-10 | Create the fix for PD-137738 and post it to Sudharsan (the PR author of the change that caused it) | partial | build started through `swdriver build` from the investigation run (approval recorded in the user's words); posting (PR with them as reviewer and/or Slack) waits for the fix and the user's choice of medium |
| 11-10 | Draft the RCA of PD-137738 as a Jira comment (file only) | done | `jira-rca-comment.md` in the run folder (`~/.shipwright-replays/pd137738/`), now with the timeline of how it happened (merged 10-29, staging failing since 10-29 11:31Z, release since 11-07 03:54Z, beta and production not yet); nothing posted to Jira |
| 11-10 | Verify PD-137738 live in staging, and write the SOP for how we trace a bug | done | SOP written (`docs/sop-trace-a-bug.md`); live staging reproduction done 11-10 in the user's signed-in session (org 100290): the fill call returned 500 and Datadog (env:staging) shows chat turns under server id e659c3c0 while fill sent browser id bc5d3445, tied by one trace id; evidence in the run folder. Next: build the fix, then repeat the reproduction on the fixed build |
| 11-10 | Take another task that needs Datadog logs (to exercise the log-trace path) | partial | the official Datadog plugin is installed, set to us1 and signed in by the user (read-only: the server reports no write permission); ticket PD-137738 given; in-session log lookups done (evidence in the run folder: last success 22:14Z, first 409 at 03:54Z, coach-builder says Create_Coach did not run, no tracked deploy); the investigation finished ($3.27; cause: .NET fill sends the raw browser session id, confirmed by logs and by pod revisions: web rollout at 22:20Z); found and fixed why the run could not use Datadog (agent tools lists lacked ToolSearch and the MCP tools); open: re-run an investigation with logs to prove the path end to end (about $3), and the decisions on the proposal |
| 11-10 | Use the review skills already in the repo's code; if none, use the plugin's own review skills (they differ per repo; some are not in the codebase) | done | precedence implemented: the repo's own review skills are found in the task's own worktree at each decision, not frozen at the start (a scan of the repo's `.claude`, classified before-PR or after-PR by name and description; a skill that is untracked in someone's working copy, like fe-workspace's `maestro-reviewer` today, is not used until it is committed, and one removed later stops being required) and are a gate before `done` (`--repo-review NAME`, or `none` with a reason); a repo with none uses the plugin's `independent-reviewer` and `interrogator`; no question to the user. Found in committed code (origin/main) on 11-10: fe-workspace `fe-review` (not `maestro-reviewer`: untracked); Degreed `dg-wip-review`, `dg-maestro-review`; coach-builder `cb-wip-review`; degreed-assistant none (the plugin's reviewers). Optional: the person's own skills (`capabilities --user --reviews`, `review-skills set`). Open: wiring the response to review comments after the PR |
| 11-10 | Design principle: keep skills small and targeted so agents work with a directed goal | partial | `investigate` 14.4 KB -> 9.5 KB with `bug-proposal.md` and `change-proposal.md` as references; next: the same for `triage` (5.3 KB), `implement` (5.3 KB), the `chief` agent (8.7 KB) and `rca` (5.2 KB) |
| 11-10 | Does it ask the user to set up local (Mac) before starting, so Python and .NET can be tested end to end, with a local setup skill? | done (skill built, not yet used on a real run) | `skills/local-setup`: read-only checks per repo and runtime, one table, asks only for what is missing, decides the verification level and says it; the chief and the access hint run it before the access checkpoint. Still open: the full Python + .NET stack has never been brought up for real (G5) |
| 11-10 | Once all done: push to the repo and make a clean README | done | README rewritten (guarded by a test so it cannot drift); 0.5.2 pushed and installed |
| 11-10 | Always add whatever I ask to the todo | done | this file; saved as a standing instruction |
| 11-10 | Fix the things that do not need my input, one by one | partial | done: G-a one flow, G-b budget, G-c live cost, G-d isolation, I9 setup issues, checker evidence, hygiene guard, outcome record, sw.py split (first part); open: the items that need a decision or access (see Pending) |
| 11-10 | Install the latest plugin | done | 0.5.3 pushed and installed 11-10 (restart Claude Code) |
| 11-10 | Record the usage report, pending todos, PD-135551 record in the repo | done | `docs/usage-report.md`, `docs/runs/PD-135551.md`, fix plan |
| 11-10 | Check whether the remote has code other than plugin code | partial | checked and recorded (R1); decisions open: where the repo lives, org id in history, quote policy, secret scanning |
| 11-10 | Post-work learning recorded in the knowledge notes | done | notes proposed at the proposal and PR checkpoints; `swdriver outcome` records verdict and PR feedback; `learn` reads it (L1); open: the user's verdict on PD-135551 and 137744 runs |
| 11-10 | Decide how much human input is really needed (bugs and tasks run to a draft PR with a link; stop for big features and questions) | decision | D1 in the fix plan; needs a standing authorization and the open questions answered |
| 11-10 | Retrospective about the plugin, and a plan to fix the retrospective | done | `docs/plugin-retrospective.md`, `docs/planning/2026-11-09-retrospective.md`, `docs/planning/2026-11-10-fix-plan.md` |
| 11-10 | What was our usage report of the plugin | done | `docs/usage-report.md` |
| 11-10 | Check quality and issues; record everything in the PD-135551 full cycle | done | run record, ISSUES log I1-I11 (open issues listed there) |
| 11-10 | Full cycle on PD-135551 (investigate, decide, build, test, review, PR) | partial | draft PR degreed-coach-builder#1737; open: LLM evals, review by the user, hotfix or release |
| 11-10 | Make sure no skill has misleading instructions and each has one clear job | partial | 19 of 22 fixed + drift-guard test; `investigate` split into small references; still open: overlap of `understand`/`repo-mapper`/`surface-map`, `figma-verify` vs `design-verifier` double recording, who loads the layer skills |
| 11-09 | Ponytail: add its ideas in the respective layers | done | implement, plan, implementer, independent-reviewer, third-party notice |
| 11-09 | Pre-session and post-session knowledge | done | pre-session (hot.md at session start, investigate step 0); post-session (stop gate at proposal and PR checkpoints); outcome record (`swdriver outcome`) |
| 11-09 | Knowledge notes from the Second Brain article; `learn` skill; seed the Maestro area | done | `plugins/shipwright/knowledge/`, `skills/learn`; accepting the 7 proposed notes: decision |
| 11-09 | Revisit each script (confusing), claude does the reading; keep decision layer, verification, questions, evidence, build, test | partial | retrospective gives keep/fix/cut; cuts (scout, routemap, capabilities, bench) wait for the measured run |
| 11-09 | Add trace field comparison (what is sent vs what Python declares) | done | `scripts/contract.py`, `trace find --terms` |
| 11-09 | Investigate PD-137744 fresh with a local checkout; compare with the PRs | done | misses recorded; payload step found the Python side |
| 11-09 | Download attachments, read comments in triage | done | `triage start` |

## Pending, in the order I plan to do them
1. ~~Open I9 issues~~ done 11-10: `--scope` accepts a comma list (braces kept), implement skill says gate helper scripts live under `.shipwright/`, not `/tmp`; `build` already sets SHIPWRIGHT_REPOS_ROOT.
2. ~~Simplify the two checkers~~ changed 11-10 after counting which rules fired in 7 real run logs: the citation and regression rules are the ones that fire and they caught real problems (lines past the end of a file, missing files, missing regression assessment); no form-only rule was seen firing, so nothing is cut. Added instead: an optional `quote` on a finding's evidence, verified within 3 lines of the cited line (`_check_ref`). Open: measure how often runs include it; make it required only if they do.
3. ~~Drift guard for secrets and customer ids~~ done 11-10: `tests/test_repo_hygiene.py` (secrets, real emails, customer names, org ids; it can fail).
4. ~~Rest of L1~~ done 11-10: `swdriver outcome RUN [--pr URL] [--by --verdict --text]` and `outcomes`; PR state and human feedback read with gh (read-only); the `learn` skill reads `outcomes.jsonl`. First record: PD-135551's PR (open, ready for review, 0 human comments yet). The user's verdict on that run is still to be recorded.
5. First real use of `swdriver build` on a real ticket. (needs a ticket)
6. ~~Split `sw.py`~~ partly done 11-10: ticket intake, the checkers, profiles and shared constants moved to `ticket.py`, `checks.py`, `profiles.py`, `common.py` (sw.py 1,970 -> 1,323 lines; sw.py re-exports every name so nothing else changed; 340 tests pass, static undefined-name check clean). Left in sw.py: the task state commands (281 lines), PR helpers, stack and delivery, main. Further split waits for the cuts (scout, routemap, capabilities, bench) decided by the measured run.
7. ~~Publish 0.5.2~~ done 11-10 on the user's instruction ("once all done push it"). 0.5.3 (the `local-setup` skill) published and installed 11-10.
Decisions waiting for the user: D1 autonomy, R1 where the repo lives, structural audit items, accept or reject the 7 proposed notes, the measured run (about $10).
Access waiting: a real-model check for PD-135551 (Azure, Gemini evals), Datadog and DB sign-in, a ticket from someone else.

## Older open items
### Needs a person, or a real run
- [ ] Real runs, scored, with a REAL approver: a UI change with a real Figma file (fe-workspace), a .NET change (needs the dotnet SDK), a real PR on a real ticket. (Done with a simulated approver: a real bug in a real coach-builder clone with its playbook, a backend feature, a UI feature, a cross-repo full-stack feature.) (Two simulations, a backend change and a UI change in a real browser, are in `docs/e2e-simulation-2026-11-05.md`.)
- [ ] Figma plan, seat and rate limit; the pixel tolerance to enforce
- [ ] Slack app and bot token (`plugins/shipwright/driver/slack-app-manifest.yaml`); approver lists for Slack and Jira; run both listeners against the real services
- [ ] Always-on host, scoped tokens, per-run sandbox. Managed-settings pack and guide are written (`managed-settings/`); to do: move the marketplace repo into the Degreed GitHub org, test on one machine (is Shipwright a `command`-source plugin?), pilot
- [ ] Install the Anthropic LSP plugins (typescript-lsp, pyright-lsp, csharp-lsp); check csharp-ls on the full Degreed solution
- [ ] Playbook review by each repo's owners; refresh when repo files change
- [ ] `claude plugin eval` on the agents and skills; a plugin icon
- [ ] Legal reads if proposed: Serena (GPL-3.0), Taskmaster (MIT with Commons Clause); vendor-data decisions (Codex review, ultrareview)
- [ ] Not enforceable by a checker: completeness of a knowledge pack, truth of free-text invariants, quality of agent judgement (needs scored runs)

## Planned, not built
- [ ] Watches: scheduled read-only investigations (Sentry, logs) and post-deploy monitoring
- [ ] Full-stack setup: this machine is prepared up to the credentials (.NET 8, PowerShell and psake, shared venv, colima with Docker, shared Redis Stack running; see `docs/local-stack-setup.md`); `shipwright stack up|ls|status|down|rm` drives it (tested against a fake tool; never run for real); still needs the developer's GitHub PAT, `az login`, the dev cert trust and Azure OpenAI keys before the first `up`. The optional `local_env` provider (dfranklin07/ai_native `local-stack`, PR #42) is described in the playbooks and offered in the access phase; NOT run (this machine lacks dotnet, pwsh and Docker, and it needs the developer's GitHub PAT, az login and Azure keys). Decide whether to vendor it or move it into the org first
- [ ] UI detection beyond fe-workspace (only it has `ui_paths`)
- [ ] Pull more from EGM and PStack: EGM review stages and brainstorm/draft/resolve; PStack `in-your-own-words`, `correct`/`reflect`, `show-me-your-work`
- [ ] Cleanup candidates (see the plugin audit): merge `delivery` into `epic`, drop the two per-turn hooks, trim `chief.md`, split `sw.py`, drop the `profile` commands

- [ ] From the ai_native deep read, candidates to adopt (internal repo, read 2026-11-05): an Existing Pattern Inventory step in surface-map; the Cross-Project Dependency Impact Matrix and Database Migration Risk checklist in blast-radius and sql-build; a User Directive Conflict Gate; multi-model scoring of plan alternatives

## Done
Terminal entry point (mention Shipwright with a ticket or request; tested live in a plain session). Driver ships inside the plugin (`shipwright-driver`).
Guard, scope and finish hooks; phase model and task state; triage (rca, claim-verifier, reproducer, checked report); research (opt-in, checked report); understand and surface-map (cited packs, surfaces, work
items, open questions); plan with EGM standards and a fresh-context plan-reviewer; access phase; layer build skills and test-author; red gate; gates with cited conformance rules; api, browser and design verification;
ux-critic; blast radius and drift check; independent-reviewer and interrogator; risk tier; PR creation and evidence update; guard for every merge/close/ready path; repo playbooks (four repos); engineering-head
routing and epic mode; lessons file; driver (limits, checkpoints, notifications, tail, epic run), Slack bridge and Jira listener (tested against fakes); architecture diagram; research of fit per layer
(`docs/research/layers.md`); adapted skills from EGM and PStack with attribution; an end-to-end simulation and three live runs that found and fixed seven bugs.
