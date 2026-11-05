# ai_native compared with Shipwright (2026-11-05)

Source: `dfranklin07/ai_native` at main (merge of PR #42, commit 35a2df3), cloned read-only and read: README, AGENTS.md, CONTEXT.md, `.claude/settings.json`, all five hooks, the pipeline rules file (644 lines), `scripts/phase-verify.sh`,
the agents' front matter, and the skill and command lists. **Not read:** the bodies of most of the 55 skills, the test-tool code under `tools/`, the onboarding flow, and the conductor agent beyond its header. Where a claim below is tested, it says so.

## What ai_native is
The shared Claude Code configuration for the **Maestro** platform, in two personas (a Developer builds features across the repos; an Experience Builder creates and tests Maestro experiences). It holds:
- **52 skills** (the directory listing also holds an index, a README and a shared folder): per-stack skills (.NET, frontend, coach-builder, assistant, data science, Flutter, design system), a feature-builder pipeline (intake, research, ADR, implement, review, SDD, test, deploy, monitor), about 20 live test skills for Maestro experiences
  (coach chat and voice, forms, roleplay, skill check-in, guided conversations, Ask Maestro, assistant), PR-environment deploys, Datadog monitoring, `local-stack`, `onboarding`.
- **7 agents** (conductor, researcher, implementer, reviewer, critic, doc, triage), **9 commands** (`/build-feature`, `/onboard`, `/test-and-fix`, ...), **5 hooks**, one **rules file** (the pipeline, 644 lines), `scripts/wt.sh` for task worktrees across repos, and test harnesses under `tools/`.
- Domain material: CONTEXT.md (cross-repo architecture), GLOSSARY.md, ADRs, plans and build trackers in `docs/`.
- Its pipeline is driven by an orchestrating agent, posts each phase to Jira, writes ADRs, runs **several competing implementation approaches in parallel worktrees**, then deploys to a PR environment and tests live.

## What I found by testing, not reading
**Its PreToolUse security hook does not block anything under Claude Code's real hook protocol.** The hook reads `CLAUDE_TOOL_NAME` and `CLAUDE_TOOL_INPUT` from environment variables. Claude Code delivers the tool call as JSON on stdin (I verified earlier in this session, on this machine's Claude Code, that those variables are not set).
Fed `{"tool_name":"Bash","tool_input":{"command":"rm -rf ~"}}` on stdin, the hook exits 0 (allowed); the same for a force push to main. It blocks only when called with the environment variables it was written for. The plan-discipline hook and the SubagentStop validator use the same variables, so they are inert the same way
(the validator only warns anyway). The `UserPromptSubmit` and skill-log hooks are advisory.
A fix is small (read stdin with `jq`); it would be a change in someone else's repo, so none was made.

## Side by side
| Dimension | ai_native | Shipwright |
|---|---|---|
| Purpose | Maestro workspace: how to build, test and deploy Maestro features, plus onboarding | The delivery process for any Degreed repo, from any ticket type to a verified draft PR |
| Domain knowledge | Deep: CONTEXT, glossary, ADRs, UI patterns, Apollo rules, per-experience test tools | Thin: per-repo playbooks with cited rules; no Maestro domain material |
| How the order is kept | Prose rules ("STOP AND WAIT after every phase", mandatory worktrees, always opus); a tracker file checked after the fact by `phase-verify.sh` | A task state machine; hooks refuse the work of a later phase; the finish gate blocks stopping with open items |
| Is the enforcement real? | Mostly prompt-level. Hooks are inert under the real protocol (tested above). `phase-verify.sh` is real but checks tracker claims, not the code | Hooks use stdin JSON (tested live); gates record real exit codes; checkers verify citations on disk. 177 unit tests cover the harness; four full runs and a live hook session exercised it |
| Approvals | The user approves at checkpoints in chat; nothing records who approved what | Only a named human can record an approval; the tools refuse otherwise; answers kept verbatim with name and time |
| Verification | Strong domain tests run against a real environment (live chat, voice, forms, roleplay); phase-verify for process claims | Generic: API requests, a real browser, design values vs Figma within a tolerance, UX critic, mutation-checked tests, blast radius with a how-sure ladder |
| Independent review | A reviewer and a critic agent | Fresh-context plan-reviewer, independent-reviewer, an interrogator on a different model that keeps only proven findings |
| Ticket handling | Jira epic in, phases posted back to Jira and Confluence (fixed cloud and space IDs) | Any ticket type routed (bug: triage, story or task: deliver, epic: program mode with a runner); reads Jira, never writes |
| Alternatives | Runs several implementation approaches in parallel worktrees from an ADR | One plan with alternatives documented and the human approving; no parallel competing builds |
| Environments | Deploy to PR environments, smoke tests, Datadog monitoring, `local-stack` | None: it consumes a stack (it can drive `local-stack`); it never deploys or merges |
| Repo-specific rules | Written in rules and stack skills as prose | Cited per-repo rules, 15 mechanical conformance checks, change-scoped gates, impact commands |
| Cost control | "Always opus", no limits stated | Risk tier, per-run budget, turn and time limits, a driver with resume |
| Distribution | Clone the repo, run `/onboard`; hooks and skills live in the project folder | A Claude Code plugin from a marketplace; a managed-settings pack to force it on |
| Autonomy | Interactive, user-driven pipeline | Interactive or headless with checkpoints (driver, epic runner, optional Slack and Jira listeners) |

## Overlap and where they would clash if both were loaded
- Both define a research, plan, implement, review flow with their own researcher, reviewer and critic agents; two playbooks would compete for the same prompt.
- ai_native's rules say "STOP AND WAIT after every phase", "always use opus" and "always post to Jira"; Shipwright decides models by role and never writes to Jira.
- Both want to own worktree creation (`wt.sh` task folders vs per-task worktrees).

## What each has that the other lacks
**ai_native has, Shipwright lacks:** the Maestro domain knowledge, the live experience test tools, the local stack, deploy and monitor phases, parallel competing implementations, ADR and Jira/Confluence write-back, onboarding for non-developers (Experience Builders).
**Shipwright has, ai_native lacks:** working enforcement, recorded approvals, evidence that is machine-checked, independent verification, ticket-type routing and epic mode, risk tiers, change-scoped gates, conformance rules, an unattended driver, a managed-settings pack, tests of the harness itself.

## Recommendation
Do not run them as two competing pipelines. Use Shipwright as the process and enforcement layer and ai_native as the Maestro knowledge and test layer:
1. Keep ai_native's domain skills, glossary, CONTEXT and the `test-*` tools; Shipwright's playbooks already point at the test skills and at `local-stack` (not yet run for real).
2. In a Shipwright session, do not load ai_native's pipeline rules file and conductor; use only its skills and tools. Otherwise the two flows give conflicting instructions.
3. Offer the owner a small fix for the inert hooks (read stdin JSON instead of environment variables), or let Shipwright's guard cover that job.
4. If parallel competing approaches matter, add them to Shipwright's plan phase later; it is the one ai_native idea Shipwright does not have.

## Caveats
Everything above about ai_native's skills beyond their descriptions is unread. The hook finding applies to this machine's Claude Code; a version that exports those variables would change it. Neither tool has delivered a real ticket with a real approver.


---

# Second pass: a deeper read (same day)

Read this time: the inventory and size of all 52 skills, the section structure of the four pipeline skills (`feature-builder` 906 lines, `feature-approaches` 1,228, `feature-research` 1,202, `feature-review` 650), the conductor agent, the self-enforcement section, `phase-verify.sh`, and the hooks. **Still not read:** about 40 other skills in detail, the test-tool code under `tools/`, and the onboarding body.

## Size and shape
- 52 skills, **17,057 lines** in total. The four pipeline skills alone are about 4,000 lines of prose, loaded into the model's context when used. There are 7 agents, 9 commands and one 644-line rules file.
- The conductor (Sonnet) runs nine phases (intake, research, ADR, multi-approach implementation, review, SDD on Confluence, test skill generation, deploy, live test, Datadog) and **spawns a critic after every phase** before it shows a checkpoint. ADR scoring uses a multi-model tool (`mcp__pal__*`); cross-session learning uses `claude-mem`.

## What it claims versus what holds
- It says the pipeline is "self-enforcing ... enforced by hooks and `phase-verify.sh`". The hooks do not run their checks under Claude Code's real protocol (tested, first section). `phase-verify.sh` is a real script that checks the build tracker's claims (research has five or more sources, PRs exist, branch naming, deploy smoke test, test pass rate), but the agent runs it by its own instruction ("refuse to advance if exit != 0"): an honour system, and it reads the tracker, not the code.

## Defects found in the content (verified)
1. **Stale framework version.** "Angular 20" is hard-coded in 7 places across 6 skills (`feature-approaches`, `feature-review` x3, `feature-research`, `feature-document`, `feature-builder`). fe-workspace is on `@angular/core` **22.1.0**. `feature-review` uses that number as its compliance baseline.
2. **Examples that contradict the repo's own standard.** `skills/shared/a11y-patterns.md` and `feature-approaches` show `*ngIf` and `*ngFor`. fe-workspace's standard (`kb/repo-instructions/standards/angular.md`, line 98 on main) says to use native control flow instead; 1,008 template files use `@if`, only 5 still use `*ngIf`. An implementer following those examples produces non-compliant code.
3. Facts are repeated in many long prompts instead of being read from the repo, which is how they go stale.

## Worth adopting (read and judged useful)
- **Existing Pattern Inventory** ("mandatory before any architecture proposal"): list similar features and decide reuse versus new. Maps to Shipwright's surface-map, which records existing versus new surfaces but does not ask for similar features.
- **Cross-Project Dependency Impact Matrix** and **Database Migration Risk Detection** in research: checklists Shipwright's blast-radius and `sql-build` skills only partly cover.
- **"Hallucination prevention" verification** in research and the **critic after every phase** (adversarial review each time): strong, but costly.
- **User Directive Conflict Gate** (never derive a requirement that contradicts a verbatim user directive) and **Intake Modes** (greenfield versus continuation).
- Multi-model scoring of options through a tool, which Shipwright does not do.

## What this changed in Shipwright
- fe-workspace's conformance rules now include `no-legacy-structural-directives` (cited to `angular.md:98`), so Shipwright catches `*ngIf`, `*ngFor` and `*ngSwitch` that an ai_native example would introduce.
- **A weakness in Shipwright's own citations, found while doing it:** my first citation said line 97 because I read an older branch; on `main` the rule is on line 98. The checker only proved a line existed. Conformance rules now carry a `quote` that the checker must find at the cited line, and all 16 existing rules were re-verified against `origin/main`.

## What to tell the ai_native owner
1. The hooks read environment variables Claude Code does not set; read the JSON on stdin instead (a few lines with `jq`), and re-test with the destructive examples above.
2. Replace the hard-coded "Angular 20" with a read from the repo, and update the `*ngIf` and `*ngFor` examples to native control flow.
3. Consider splitting the 900 to 1,200 line pipeline skills so less prompt is loaded per phase.
