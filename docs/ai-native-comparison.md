# ai_native compared with Shipwright (2026-11-05)

Source: `dfranklin07/ai_native` at main (merge of PR #42, commit 35a2df3), cloned read-only and read: README, AGENTS.md, CONTEXT.md, `.claude/settings.json`, all five hooks, the pipeline rules file (644 lines), `scripts/phase-verify.sh`,
the agents' front matter, and the skill and command lists. **Not read:** the bodies of most of the 55 skills, the test-tool code under `tools/`, the onboarding flow, and the conductor agent beyond its header. Where a claim below is tested, it says so.

## What ai_native is
The shared Claude Code configuration for the **Maestro** platform, in two personas (a Developer builds features across the repos; an Experience Builder creates and tests Maestro experiences). It holds:
- **55 skills**: per-stack skills (.NET, frontend, coach-builder, assistant, data science, Flutter, design system), a feature-builder pipeline (intake, research, ADR, implement, review, SDD, test, deploy, monitor), about 20 live test skills for Maestro experiences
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
