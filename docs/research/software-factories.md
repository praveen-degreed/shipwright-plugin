# Research: software factories on GitHub (issue to merged code)

Compiled 2026-11-11 by a read-only research agent. Sources are primary only: each project's repo, docs, paper abstract or engineering blog, plus the GitHub REST API (`gh api repos/<r>` and `/releases/latest`) for licence and release dates. Every page below was read on 2026-11-11 unless a cell says otherwise. "not verified" means I could not confirm it from a primary source; it is not a fact. Nothing was installed or run. Star counts left out on purpose. Several doc pages were summarised by the fetch tool and not read in full, so quotes are short and paraphrase is marked.

Scope note: the user asked for "any first-party write-up of a team running an issue-to-PR pipeline in production". Found two: Stripe Minions and Spotify Honk (both below). Neither is an epic pipeline.

## Q1 and Q2: architecture, and how an issue becomes tasks

| System | Architecture | Issue/ticket/epic to tasks | Source (read 2026-11-11) |
|---|---|---|---|
| OpenHands | Agent platform; an Agent Server runs agents, an Automation Server triggers them on schedule or event; the paper mentions multi-agent coordination but the abstract gives no detail | Issue resolver: label `fix-me` (old flow) or `@openhands` / `openhands` label (current docs) starts one conversation with issue or PR context. No epic decomposition documented. README names "automatically decomposing GitHub issues into tasks" only as an example automation | [README](https://github.com/OpenHands/OpenHands), [paper abstract](https://arxiv.org/abs/2407.16741), [resolver blog 2024-10-10](https://www.openhands.dev/blog/open-source-coding-agents-in-your-github-fixing-your-issues), [GitHub integration docs](https://docs.openhands.dev/enterprise/integrations/github) |
| SWE-agent | Single agent with a custom agent-computer interface (ACI) | Takes one issue text; no decomposition | [paper abstract](https://arxiv.org/abs/2405.15793), [docs](https://swe-agent.com/latest/) |
| mini-swe-agent | Single agent, about 100 lines, bash only, no tool-calling API | One task text; no decomposition | [README](https://github.com/SWE-agent/mini-swe-agent) |
| Aider | Single agent in a chat loop, edits files, runs lint/test on request or automatically | One chat request; benchmark harness feeds the issue text as the first message | [lint/test docs](https://aider.chat/docs/usage/lint-test.html), [SWE-bench Lite post](https://aider.chat/2024/05/22/swe-bench-lite.html) |
| Sweep | Now a JetBrains assistant; the old issue-to-PR bot behaviour is not described on the page I read | not verified | [README](https://github.com/sweepai/sweep) |
| Agentless | Fixed pipeline, no agent: localization, repair, patch validation; the LLM does not choose next actions | One issue; pipeline stages only | [paper abstract](https://arxiv.org/abs/2407.01489) |
| AutoCodeRover | Single agent with structure-aware code search (classes, methods); test-based fault localisation when tests exist | One issue | [paper abstract](https://arxiv.org/abs/2404.05427) |
| MetaGPT | Role agents on an assembly line with Standard Operating Procedures | Task broken into subtasks across roles (abstract level only) | [paper abstract](https://arxiv.org/abs/2308.00352) |
| ChatDev | Role agents guided by a "chat chain" (design, code, test) | Phases, not tickets; roles not named on the abstract | [paper abstract](https://arxiv.org/abs/2307.07924) |
| Cline | Single agent with Plan and Act modes; `/deep-planning` maps files, drafts a plan, asks questions first | Plan mode produces the plan; task size guidance: small = Act only, large = `/deep-planning` | [Plan and Act docs](https://docs.cline.bot/features/plan-and-act) |
| Roo Code | Orchestrator mode splits a task into subtasks, each in an isolated context and often a specialised mode; only a summary returns to the parent | Orchestrator proposes the split | [Boomerang docs](https://roocodeinc.github.io/Roo-Code/features/boomerang-tasks) |
| Claude Code GitHub Action | Runs Claude Code on a GitHub event: interactive (`@claude` mention) or automation (`prompt` input) | One comment, issue or schedule per run; no built-in epic logic | [docs](https://code.claude.com/docs/en/github-actions), [usage.md](https://github.com/anthropics/claude-code-action/blob/main/docs/usage.md) |
| Claude Agent SDK | Library with the Claude Code loop, built-in tools, hooks, subagents, permissions, sessions | You write the orchestration | [overview](https://code.claude.com/docs/en/agent-sdk/overview), [headless](https://code.claude.com/docs/en/headless) |
| GitHub Copilot coding agent | Background agent in a cloud environment; one branch at a time, one PR per task | Starts from GitHub entry points (issue, chat); assignment steps are on a page I did not read | [about](https://docs.github.com/en/copilot/concepts/agents/cloud-agent/about-cloud-agent), [risks](https://docs.github.com/en/copilot/concepts/agents/coding-agent/risks-and-mitigations) |
| Factory Droids | `droid exec` headless mode; `--mission` multi-agent orchestration; `--use-spec` plans first. Code Droid report: planner decomposes into subtasks, multi-model sampling, tests pick the patch | Ticket (Jira/Linear) intake: not verified | [droid exec](https://docs.factory.com/cli/droid-exec/overview), [Code Droid report](https://factory.com/news/code-droid-technical-report) |
| Anthropic "Building effective agents" | Names orchestrator-workers (subtasks decided at runtime) and evaluator-optimizer; says pick the simplest design | Orchestrator "dynamically breaks down tasks" | [article](https://www.anthropic.com/engineering/building-effective-agents) |
| Stripe Minions (first-party, production) | "Blueprints": a state machine mixing deterministic nodes (lint, push) with agent nodes (implement, fix CI); isolated devbox per run | Mostly a Slack thread tagged to the app, also internal tools and a flaky-test ticket button; one task, one run | [part 1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents), [part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2) |
| Spotify Honk (first-party, production) | Claude Agent SDK in Spotify's own harness (2026-06 post), sandboxed containers; Fleet tooling picks targets, agent edits code | Fleet-wide migration from a natural-language prompt; ad hoc from Slack or GitHub via an interactive agent that writes the prompt | [part 1](https://engineering.atspotify.com/2025/11/spotifys-background-coding-agent-part-1), [part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3), [2026-06 post](https://engineering.atspotify.com/2026/6/code-with-claude-coding-is-no-longer-the-constraint) (summary from search result, post not read in full) |

Finding: none of the sources documents an epic-to-code flow with children in dependency order. The nearest are Cline `/deep-planning`, Roo Orchestrator, Factory `--mission` (details not read), and Anthropic's orchestrator-workers pattern. Anthropic's own multi-agent write-up says coding has "fewer truly parallelizable tasks than research" ([source](https://www.anthropic.com/engineering/multi-agent-research-system)).

## Q3 and Q4: where humans approve, how correctness is verified

| System | Human approval | Correctness check | Source |
|---|---|---|---|
| OpenHands resolver | Output is a PR or a "could not fix" message with a branch of partial work; no formal gate described | Not described on the pages read | [blog](https://www.openhands.dev/blog/open-source-coding-agents-in-your-github-fixing-your-issues) |
| SWE-agent / mini-swe-agent | Research tools; mini default config has `mode: confirm` (meaning not explained on the page) | Benchmarks (SWE-bench) | [mini.yaml](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/config/mini.yaml) |
| Aider | You review in normal use; the author says running an agent unsupervised on a codebase is "probably unwise" | Lint after every edit by default; `--auto-test` with your test command (can be `dotnet build && dotnet test`); benchmark harness retries up to 6 times | [lint/test](https://aider.chat/docs/usage/lint-test.html), [SWE-bench post](https://aider.chat/2024/05/22/swe-bench-lite.html) |
| Agentless / AutoCodeRover | None (research) | Agentless: patch validation stage; AutoCodeRover: test-based fault localisation; both scored on SWE-bench Lite | abstracts above |
| Cline | Per tool call, unless Auto Approve categories or YOLO mode are on; checkpoints for rollback | Not described on the pages read | [auto-approve](https://docs.cline.bot/features/auto-approve) |
| Roo Code | Approve creation and completion of each subtask by default | Not described | [Boomerang](https://roocodeinc.github.io/Roo-Code/features/boomerang-tasks) |
| Claude Code GitHub Action | Triggering user needs write access; bots rejected unless listed; docs say "review Claude's changes before merging"; the page does not say whether it merges | Whatever CI and your prompt run | [docs](https://code.claude.com/docs/en/github-actions) |
| Copilot coding agent | PRs start as drafts; it cannot mark Ready, approve or merge; the requester cannot approve it either; workflows stay paused until someone with write access clicks "Approve and run workflows"; pushes only to its own `copilot/` branch | Runs tests and linters in its environment; docs say to review and test output | [risks and mitigations](https://docs.github.com/en/copilot/concepts/agents/coding-agent/risks-and-mitigations) |
| Factory Droid | `droid exec` is read-only by default; `--auto low/medium/high` unlock edits, commits (medium blocks `git push`), remote writes; exit 0 means "finished", not "succeeded" | Sandbox, static analysis (DroidShield), tests select among up to 3 candidate patches | [droid exec](https://docs.factory.com/cli/droid-exec/overview), [Code Droid report](https://factory.com/news/code-droid-technical-report) |
| Anthropic article | Pause "for human feedback at checkpoints"; "human review remains crucial" | "Code solutions are verifiable through automated tests"; agents need ground truth from the environment each step | [article](https://www.anthropic.com/engineering/building-effective-agents) |
| Stripe Minions | Humans review all minion PRs; a branch returns to its operator after the second CI run | Lint on push, then full CI with autofixes; no human permission prompts inside the devbox | [part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2) |
| Spotify Honk | Review and merge unchanged from the existing Fleet process (part 1) | Deterministic verifiers (format, build, test) behind a stop hook: if one fails "the PR isn't opened"; then an LLM judge compares diff to the original prompt and vetoes scope creep | [part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3) |

## Q5 and Q6: cost and runaway control, failure modes the authors state

| System | Cost / loop control | Stated failure modes | Source |
|---|---|---|---|
| mini-swe-agent | Benchmark config sets `step_limit: 250`, `cost_limit: 3.` (currency not stated on the page), `timeout: 60`; the default config has `step_limit: 0`, `cost_limit: 0.` | README gives no limitations section | [swebench.yaml](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/config/benchmarks/swebench.yaml), [default.yaml](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/config/default.yaml) |
| Aider | Retry cap of 6 in the benchmark harness; cost not reported | Benchmark differs from real use (auto-accepted edits, retries); repos with failing tests block "plausible" patches | [post](https://aider.chat/2024/05/22/swe-bench-lite.html) |
| OpenHands | Not found on the pages read | Works best on "reasonably sized and reasonably well defined" tasks; agent server has full filesystem access unless sandboxed | [blog](https://www.openhands.dev/blog/open-source-coding-agents-in-your-github-fixing-your-issues), [README](https://github.com/OpenHands/OpenHands) |
| Claude Code GitHub Action | `--max-turns` in `claude_args`, workflow timeouts, concurrency controls, specific requests; bots cannot trigger it (stops loops); beta status stated | Feature is beta, "Features and APIs may change"; CI does not run on commits made with the default `GITHUB_TOKEN` | [docs](https://code.claude.com/docs/en/github-actions), [usage.md](https://github.com/anthropics/claude-code-action/blob/main/docs/usage.md) |
| Claude Code headless / Agent SDK | `--max-budget-usd` cap is referenced; `--output-format json` returns `total_cost_usd` (client-side estimate, can differ from the bill); `--permission-prompts none` denies anything that would prompt; `--bare` for reproducible CI | Hooks in project settings and `.mcp.json` run under `-p` even in an untrusted folder unless `--bare` | [headless](https://code.claude.com/docs/en/headless) |
| Copilot coding agent | Actions sessions capped at 59 minutes, cannot be extended; compute draws on a monthly allowance (amounts not on the page) | "Can produce incorrect or suboptimal code, including code that contains security vulnerabilities"; no custom compute or self-hosted runners | [about](https://docs.github.com/en/copilot/concepts/agents/cloud-agent/about-cloud-agent) |
| Factory Droid | Autonomy levels bound actions; Code Droid report: no explicit time or token limits were set | Report: 8% target file never analysed, 8% analysed but not ranked top 5, 6% ranked but not edited | [report](https://factory.com/news/code-droid-technical-report) |
| Anthropic multi-agent research system | Agents about 4x and multi-agent about 15x the tokens of chat; "only economic sense for high-value tasks" | Over-spawning (50 subagents for simple queries), vague delegation, compounding errors, hard debugging | [post](https://www.anthropic.com/engineering/multi-agent-research-system) |
| Anthropic "Building effective agents" | "include stopping conditions (such as a maximum number of iterations)" | Compounding errors; framework abstractions hide prompts; relative file paths broke after the agent changed directory (fixed by requiring absolute paths) | [article](https://www.anthropic.com/engineering/building-effective-agents) |
| Stripe Minions | Standard blueprint allows 2 CI rounds at most because CI costs tokens, compute and time; curated MCP tool subset per agent; isolated devbox, no production or internet access | Hard codebase (Ruby with Sorbet, homegrown libraries); context window limits; partly correct runs still need engineer work | [part 1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents), [part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2) |
| Spotify Honk | Notes "significant computational expense" and LLM quotas; no dollar figures; the article lists no step or retry limits | Three failure tiers: no PR, PR fails CI, PR passes CI but is wrong ("most serious"); causes: weak test coverage, agent going beyond the prompt, agent unable to run build/tests | [part 1](https://engineering.atspotify.com/2025/11/spotifys-background-coding-agent-part-1), [part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3) |
| Cline, Roo, Sweep, MetaGPT, ChatDev, Agentless, AutoCodeRover | No limit or failure-mode statements found on the pages read | not verified | |

## Q7: licence and last release (GitHub API, read 2026-11-11)

| System | Repo | Licence (API) | Latest release | Last push |
|---|---|---|---|---|
| OpenHands | OpenHands/OpenHands | MIT | v1.38.0, 2026-11-10 | 2026-11-11 |
| SWE-agent | SWE-agent/SWE-agent | MIT | v1.1.0, 2025-05-22; docs say maintenance-only, superseded by mini-swe-agent | 2026-11-09 |
| mini-swe-agent | SWE-agent/mini-swe-agent | MIT | v2.4.6, 2026-07-23 | 2026-11-09 |
| Aider | Aider-AI/aider | Apache-2.0 | v0.86.0, 2025-08-09 | 2026-05-22 |
| Sweep | sweepai/sweep | NOASSERTION (check the file) | only `sweep-sandbox-v1`, 2023-09-11 | 2025-09-18 |
| Agentless | OpenAutoCoder/Agentless | MIT | v1.5.0, 2024-10-29 | 2024-12-22 |
| AutoCodeRover | AutoCodeRoverSG/auto-code-rover (moved from nus-apr) | NOASSERTION (check the file) | v1.1.0, 2024-09-10 | 2026-11-01 |
| MetaGPT | FoundationAgents/MetaGPT | MIT | v0.8.1, 2024-04-22 | 2026-01-21 |
| ChatDev | OpenBMB/ChatDev | Apache-2.0 | v2.2.0, 2026-03-23 | 2026-11-06 |
| Cline | cline/cline | Apache-2.0 | v4.1.26, 2026-10-26 | 2026-11-11 |
| Roo Code | RooCodeInc/Roo-Code | Apache-2.0 | v3.54.0, 2026-05-15; repo is archived | 2026-05-15 |
| Claude Code Action | anthropics/claude-code-action | MIT | v1.0.271, 2026-11-10 (floating tag `v1` also exists) | 2026-11-10 |
| Claude Agent SDK | anthropics/claude-agent-sdk-python (and -typescript) | MIT (Python); TypeScript repo shows none in the API; docs say use is governed by Anthropic's Commercial Terms | Python v0.2.180, 2026-11-09; TS v0.3.322, 2026-11-10 | 2026-11-10 |
| Copilot coding agent | GitHub-hosted service, no repo | Proprietary (not verified) | n/a | n/a |
| Factory Droids | Closed product; CLI docs only | not verified | n/a | n/a |

## Published numbers (cost, success rate, time) and their conditions

All SWE-bench figures are for Python issue repos, with the full set drawn from 12 Python projects ([Code Droid report](https://factory.com/news/code-droid-technical-report)). None is for .NET, Angular or an epic.

| Number | Value | Conditions | Source |
|---|---|---|---|
| Agentless | 32.00% on SWE-bench Lite (96 of 300), cost $0.70 (the abstract does not state the unit; per issue is my reading). Repo README, July 2024, v1.0: 27.3%, $0.34 per issue | Fixed pipeline, Lite | [abstract](https://arxiv.org/abs/2407.01489), [README](https://github.com/OpenAutoCoder/Agentless) |
| AutoCodeRover | 19% of 300 Lite issues; about $0.43 per issue on average; no time figure | Lite | [abstract](https://arxiv.org/abs/2404.05427) |
| Aider | 26.3% (79 of 300) on Lite, unhinted pass@1; cost not reported | Up to 6 retries alternating GPT-4o and Opus, auto-accepted edits, lint plus existing tests | [post](https://aider.chat/2024/05/22/swe-bench-lite.html) |
| SWE-agent | 12.5% pass@1 on SWE-bench (subset not stated on the abstract page) and 87.7% on HumanEvalFix | Paper v3, Nov 2024 | [abstract](https://arxiv.org/abs/2405.15793) |
| mini-swe-agent | ">74%" on SWE-bench Verified, README gives no model or run conditions; docs page says 65% on 2025-07-24 | Bash-only; the per-model leaderboard page did not load for me | [README](https://github.com/SWE-agent/mini-swe-agent), [docs](https://swe-agent.com/latest/) |
| Code Droid | 19.27% Full (2,294 issues); 31.67% Lite pass@1, 37.67% pass@2, 42.67% pass@6. Time 5 to 20 minutes per patch, slowest 136 minutes. Tokens under 2 million per patch on average, up to 13 million. No dollar figure | Problem statement only, no hints, no internet, up to 3 patches per task, no limits set | [report](https://factory.com/news/code-droid-technical-report) |
| Droid on Terminal-Bench | 58.75% (Opus 4.1, no thinking) | Core v0.1.1, 80 tasks, 5 runs per model, sandbox, permissions skipped, 2025-09-25. Factory-reported | [post](https://factory.com/news/terminal-bench) |
| Stripe | 1,300+ minion PRs merged per week, all human-reviewed (1,000+ in part 1) | Stripe's own repos; no success rate, cost or time per task | [part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2) |
| Spotify | 1,500+ agent PRs merged; migrations 60-90% time saving (no baseline or sample size); LLM judge vetoes about a quarter of sessions and the agent recovers half the time; 240 dataset-migration PRs, about 10 engineering weeks saved (search-result summary of the 2026-04 post, not read in full) | Internal, migrations | [part 1](https://engineering.atspotify.com/2025/11/spotifys-background-coding-agent-part-1), [part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3) |
| Token multiplier | Agents about 4x chat, multi-agent about 15x chat | Anthropic research system, not coding | [post](https://www.anthropic.com/engineering/multi-agent-research-system) |
| Copilot coding agent | 59-minute cap per Actions session; success rate, cost per task: no published figure on the pages read | | [about](https://docs.github.com/en/copilot/concepts/agents/cloud-agent/about-cloud-agent) |
| OpenHands, Cline, Roo, Sweep, MetaGPT, ChatDev, Claude Code Action | no published figure found for cost, success rate or time per task on the pages read (ChatDev and MetaGPT full papers not read: not verified) | | |
| Any system on an epic, or on .NET/Angular | no published figure | | |

## Answer for Shipwright

Shipwright today: investigate, plan, build, test, review, open a DRAFT PR, never merge; headless driver; epic mode never run on a real epic; .NET, Angular, Python targets.

### Minimal epic-to-code flow in the best examples

Nobody documents a full one. The consistent shape across Stripe, Spotify, Copilot and Anthropic is: one human-approved unit of work, then an isolated run, then deterministic checks, then a bounded repair loop, then a PR that a human reviews. For an epic, the only primary support is a plan step before work (Cline, Roo, Factory `--use-spec`) and orchestrator-workers (Anthropic, with its own warning on coding). A minimal flow built from those parts:

1. Human approves a short list of child tasks and their order (scope checkpoint).
2. Per child: fresh isolated worktree, one agent, a written plan.
3. Deterministic gates (build, lint, targeted tests), bounded repair rounds.
4. Independent diff-versus-criteria check (Spotify judge, Anthropic evaluator-optimizer).
5. Draft PR, human reviews and merges (Copilot and Stripe model).

### ADOPT, ADAPT, AVOID

| Verdict | Idea | Why (source) |
|---|---|---|
| ADOPT | Draft PR only, agent cannot approve or merge, requester is not the approver | Copilot does exactly this ([risks](https://docs.github.com/en/copilot/concepts/agents/coding-agent/risks-and-mitigations)); Shipwright already does |
| ADOPT | Hard cap on repair rounds, stated as a number | Stripe 2 CI rounds ([part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)); Anthropic "maximum number of iterations"; `--max-turns` for the Action |
| ADOPT | Hard budget and turn caps in the driver, and record `total_cost_usd` per task | [headless docs](https://code.claude.com/docs/en/headless): `--max-budget-usd`, JSON cost; this gives us our own numbers because none are published |
| ADOPT | Gate before the PR opens: failing verifier means no PR | Spotify stop-hook gate ([part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3)) |
| ADOPT | `--bare` plus an explicit `--settings`, `--mcp-config` and `--permission-prompts none` for unattended runs | [headless docs](https://code.claude.com/docs/en/headless): project hooks and `.mcp.json` run under `-p` otherwise |
| ADAPT | Stripe "blueprint": deterministic nodes around agent nodes. Our phases and gates already look like this; make the non-agent steps (lint, build, push, PR template) code, not prompt | [Stripe part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2) |
| ADAPT | LLM judge that vetoes diff beyond the ticket's approved criteria; our independent reviewer is the equivalent. Spotify says it has no evals for the judge yet, so measure ours | [Spotify part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3) |
| ADAPT | Aider-style test command per repo (`dotnet build && dotnet test`, Jest, pytest) as the gate command in each playbook | [Aider docs](https://aider.chat/docs/usage/lint-test.html) |
| AVOID | Parallel multi-agent workers for epic children by default: about 15x tokens, and "most coding tasks involve fewer truly parallelizable tasks" | [Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system). Run children one at a time in dependency order until a pilot shows a reason not to |
| AVOID | Auto-approve or YOLO modes, `--skip-permissions-unsafe`, and bot-triggered loops outside a sandbox | [Cline](https://docs.cline.bot/features/auto-approve), [Factory](https://docs.factory.com/cli/droid-exec/overview), [Action docs](https://code.claude.com/docs/en/github-actions) (bots rejected to stop loops) |
| AVOID | Treating SWE-bench scores as a forecast of our success rate: Python only, issue-sized, and published scores differ by harness and retries | [Code Droid report](https://factory.com/news/code-droid-technical-report), [Aider post](https://aider.chat/2024/05/22/swe-bench-lite.html) |

### Recommended list (10)

1. Keep DRAFT-PR-only and human merge; add a rule that the person who started the run does not self-approve (Copilot model).
2. Put a numeric cap on repair rounds per task (start at 2, Stripe) and on turns and spend in the driver; fail the task and hand to a human when hit.
3. Record cost, turns and wall time per task from the driver's JSON output from day one; there is no published figure for our stack, so ours are the only evidence.
4. Make gates code: build, lint, targeted tests per repo run before the PR opens; failing gate means no PR (Spotify).
5. Keep the independent reviewer checking diff against approved criteria and flag anything outside them; track its veto rate (Spotify reports about a quarter).
6. Run epic children sequentially in a fresh worktree each, in dependency order, with the scope checkpoint before child 1; no parallel workers until measured.
7. Pilot epic mode on one real small epic (3 to 5 children) and write down cost, time, number of human interventions; until then treat it as untested.
8. Run unattended jobs with `--bare`, an explicit settings and MCP config, and no permission prompts; sandbox or worktree only.
9. Start with well-defined tasks (config, dependency, small refactor, bounded bugs); OpenHands, Stripe's coverage and Spotify all say vague or large tasks do worse (Stripe claim for config/refactor tasks came from a third-party report, not verified from primary).
10. Do not adopt a framework wholesale (OpenHands, Roo, MetaGPT, ChatDev); Roo Code is archived and SWE-agent is maintenance-only per their own pages. Borrow patterns instead.

## Could not verify

- Sweep's original issue-to-PR behaviour, licence file type, and whether the product is retired.
- MetaGPT and ChatDev time and cost numbers (only abstracts read), AutoCodeRover run time and licence file type.
- Current OpenHands SWE-bench score; the README did not state one.
- mini-swe-agent score conditions (model, step limit) and the bash-only leaderboard page, which did not load.
- Copilot issue-assignment steps and any success rate; Factory Jira/Linear intake, pricing units and licence.
- The Spotify 2026-04 and 2026-06 posts were seen as search-result summaries only.
- Whether `--max-budget-usd` takes effect in the Action: the headless page mentions it, the Action docs list `--max-turns` only.
