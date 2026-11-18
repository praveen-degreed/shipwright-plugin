# In-house software factories: Stripe Minions, Spotify Honk, StrongDM, Ramp Inspect, and others

Research date: 2026-11-18. Every source is dated where the date was visible. "Company states" means the company's own post. "Independent" means a third party. Most numbers below come from the companies themselves; very little independent evidence exists.

Source list, with dates:
- Stripe, "Minions: Stripe's one-shot, end-to-end coding agents" (Part 1), Alistair Gray, 2026-02-09: https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents
- Stripe, same title, Part 2, Alistair Gray, 2026-02-19: https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2
- Spotify, "1,500+ PRs Later ... (Honk, Part 1)", Max Charas and Marc Bruggmann, 2025-11-06: https://engineering.atspotify.com/2025/11/spotifys-background-coding-agent-part-1
- Spotify, "Background Coding Agents: Context Engineering (Honk, Part 2)", 2025-11-24: https://engineering.atspotify.com/2025/11/context-engineering-background-coding-agents-part-2
- Spotify, "Feedback Loops (Honk, Part 3)", 2025-12-09: https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3
- StrongDM AI, "Software Factories And The Agentic Moment", Justin McCarthy, 2026-02-06: https://factory.strongdm.ai/ ; techniques page (undated): https://factory.strongdm.ai/techniques
- StrongDM Attractor repo (NLSpecs, undated, about 1.3k stars when read): https://github.com/strongdm/attractor ; spec: https://raw.githubusercontent.com/strongdm/attractor/main/attractor-spec.md
- Simon Willison, notes on StrongDM (independent), 2026-02-07: https://simonwillison.net/2026/Feb/7/software-factory/
- Ramp, "Why we built our background agent" (no date on the page): https://builders.ramp.com/post/why-we-built-our-background-agent ; Modal case study: https://modal.com/blog/how-ramp-built-a-full-context-background-coding-agent-on-modal
- Uber, uReview blog (August 2025 per search snippet): https://www.uber.com/us/en/blog/ureview/ ; Pragmatic Engineer, "How Uber uses AI for development" (secondary, 2026): https://newsletter.pragmaticengineer.com/p/how-uber-uses-ai-for-development
- Airbnb, "Accelerating Large-Scale Test Migration with LLMs", Charles Covey-Brandt (March 2025; the Medium copy returned 403 to me): https://airbnb.tech/?p=366 ; InfoQ coverage, 2025-03: https://www.infoq.com/news/2025/03/airbnb-llm-test-migration/
- Google, "Migrating Code At Scale With LLMs At Google", arXiv 2504.09691, 2025-04-13, FSE 2025 industry track: https://arxiv.org/abs/2504.09691

## 1. How each one structures the work, and what decides which steps a task gets

### Takeaway
Most of these systems are a fixed deterministic frame (environment set-up, lint, push, CI, PR) around one or two agent loops. Stripe calls the frame a "blueprint". It is written in code and chosen per kind of work, not planned per task by the agent. Spotify narrows the agent until it only edits files and calls verifiers. StrongDM goes furthest toward configurable workflows: Attractor pipelines are DOT graphs with LLM, tool, human-gate and conditional nodes, plus goal gates. In every case code decides which steps run. The agent decides only what happens inside an agentic node. None of them describes a free agent writing its own per-ticket plan as the control structure.

### Cited Findings
**Stripe Minions**
- A minion run goes from a Slack message to a CI-passing PR with no human interaction in between. The agent loop is a fork of Block's goose, customised so that agent loops interleave with deterministic steps (git operations, linters, tests). The stated reason: deterministic code guarantees required steps always run, while agent loops supply the creativity. — [Stripe Part 1, 2026-02-09](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents)
- "Blueprints" are workflows defined in code that combine fixed steps with agent loops. Agentic nodes include "Implement task" and "Fix CI failures". Deterministic nodes include "Run configured linters" and "Push changes" and never call an LLM. A blueprint can constrain tools, adjust system prompts or trim context for each subtask. Teams build custom blueprints, for example for LLM-assisted migrations that codemods can't handle. — [Stripe Part 2, 2026-02-19](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- The post describes no runtime logic for choosing steps per task. The node sequence is predefined per blueprint, and the LLM decides actions only inside agentic nodes. — [Stripe Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Stripe forked goose in late 2024 and removed human-facing features (interruptibility, human-triggered steering) because minions run fully unattended. — [Stripe Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Lesson stated: "putting LLMs into contained boxes" compounds into system-level reliability. Deterministic code for predictable decisions, such as always linting at the end, saves tokens and CI and reduces agent error. — [Stripe Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)

**Spotify Honk**
- Honk plugs an agent into Fleet Management, the existing system that applies code transformations across thousands of components as containerised jobs that open PRs. The agent replaces only the deterministic transformation script. Targeting repos, opening PRs, review and merge stay unchanged. Since mid-2024, about half of Spotify's PRs have come from Fleet Management. — [Spotify Part 1, 2025-11-06](https://engineering.atspotify.com/2025/11/spotifys-background-coding-agent-part-1)
- An internal CLI wraps the agent: prompt execution, formatting and linting via MCP, LLM diff evaluation, log upload, MLflow tracing. Agents and LLMs can be swapped. An interactive agent first gathers task details from Slack or GitHub Enterprise, then hands a prompt to the coding agent. Separate agents plan, generate and review. — [Spotify Part 1](https://engineering.atspotify.com/2025/11/spotifys-background-coding-agent-part-1)
- Evolution: Goose and Aider were impressive on a single prompt but hard to make reliably produce mergeable PRs across thousands of repos. A homegrown loop (10 turns per session, 3 session retries, files picked by git-grep) handled small edits but failed on cascading multi-file changes and lost the task when its context filled. Claude Code is now the top performer: about 50 migrations, and most of the merged background-agent PRs. — [Spotify Part 2, 2025-11-24](https://engineering.atspotify.com/2025/11/context-engineering-background-coding-agents-part-2)
- Prompt lesson: the homegrown agent needed strict step-by-step instructions, while Claude Code works better given a described end state. One change per prompt. State preconditions and when not to act. — [Spotify Part 2](https://engineering.atspotify.com/2025/11/context-engineering-background-coding-agents-part-2)
- The agent's scope is narrow: read the codebase, edit files, run verifiers. Pushing, Slack and prompt authoring belong to the surrounding infrastructure. — [Spotify Part 3, 2025-12-09](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3)

**StrongDM software factory / Attractor**
- Rules: "Code must not be written by humans" and "code must not be reviewed by humans". Guideline: spend at least $1,000 on tokens per human engineer per day. The team was founded 2025-07-14 by Justin McCarthy (CTO), Jay Taylor and Navan Chauhan. — [StrongDM factory, 2026-02-06](https://factory.strongdm.ai/)
- Attractor is described as a "non-interactive Coding Agent sufficient for use in a Software Factory". The repo holds no code, only NLSpecs (attractor-spec.md, coding-agent-loop-spec.md, unified-llm-spec.md) that you hand to Claude Code or Codex to implement. — [Attractor repo](https://github.com/strongdm/attractor); [Willison, 2026-02-07](https://simonwillison.net/2026/Feb/7/software-factory/)
- In Attractor a pipeline is a directed graph in a restricted Graphviz DOT subset: "nodes are tasks, edges are transitions". Node types by shape: codergen LLM task (box), tool/command (parallelogram), human gate (hexagon, `wait.human`), conditional (diamond), parallel fan-out and fan-in, start and exit, and a manager loop that supervises a child pipeline. — [attractor-spec.md](https://raw.githubusercontent.com/strongdm/attractor/main/attractor-spec.md)
- Edge selection is deterministic, with a five-step priority: matching condition, then preferred label, then suggested next IDs, then weight, then lexical order. Nodes marked `goal_gate=true` must end in SUCCESS or PARTIAL_SUCCESS before the pipeline may exit; otherwise the run jumps to a retry target or fails. Each node has `max_retries` and backoff. A checkpoint is saved after every node so a run can resume. A CSS-like "model stylesheet" sets model, provider and reasoning effort per node or class. — [attractor-spec.md](https://raw.githubusercontent.com/strongdm/attractor/main/attractor-spec.md)
- The "Shift Work" technique lets agents run end to end without back-and-forth when specs, tests or existing apps fully define the intent. — [StrongDM techniques](https://factory.strongdm.ai/techniques)

**Others**
- Ramp Inspect is an open-ended background agent built on OpenCode in Modal VMs. It has no published fixed step pipeline. Follow-up prompts are queued, sessions can be stopped, and agents can spawn child sessions. A plugin blocks file edits until the base-branch sync finishes. — [Ramp](https://builders.ramp.com/post/why-we-built-our-background-agent)
- Airbnb's Enzyme-to-RTL migration ran each file through validation steps, with LLM repair on failure and retry loops using progressively richer prompts. Reported here from secondary summaries, because the primary returned 403 to me. — [InfoQ, 2025-03](https://www.infoq.com/news/2025/03/airbnb-llm-test-migration/); primary: [airbnb.tech](https://airbnb.tech/?p=366)
- Google's pipeline: find the locations to change (Kythe references), have the LLM generate edits, validate them through several checkpoints, then send passing changes to human review. — [arXiv 2504.09691, 2025-04](https://arxiv.org/abs/2504.09691); summarised by [getdx](https://getdx.com/research/migrating-code-at-scale-with-llms-at-google/)
- Uber's uReview is a prompt chain of four fixed sub-tasks: generate comments, filter, validate, deduplicate. — [Uber uReview blog](https://www.uber.com/us/en/blog/ureview/)

### Inferences
- The industry pattern is "deterministic skeleton, agentic leaves". The skeleton is chosen per work type (a blueprint per kind of task at Stripe, a pipeline graph at StrongDM, a migration job at Spotify), never improvised per ticket by the agent. That is close to Shipwright's fixed checklist. The proposed per-ticket todo plan would move Shipwright toward Ramp's open-ended style, which is the one system here with no published verification gate.
- Attractor's goal gates are the nearest public analogue to Shipwright's evidence-closed items. They make certain nodes mandatory to exit, while the graph decides routing. A hybrid such as "the plan picks optional steps, goal gates stay mandatory" has precedent.
- Spotify found that a strong model works better with an end-state description than with step-by-step instructions. This argues for defining evidence for outcomes rather than prescribing how the agent gets there.

### Gaps
- No source describes per-task step selection inside a blueprint at Stripe. How a run picks a blueprint (by entry point or by team) is not stated.
- StrongDM publishes no factory throughput numbers (PRs, products, failure rates).

## 2. How each one verifies

### Takeaway
Every system puts deterministic checks inside the loop before a PR opens: lints and tests at Stripe, verifier tools plus a stop hook at Spotify. They cap the CI rounds (two at Stripe). Spotify adds an LLM judge that vetoes about 25% of sessions. StrongDM replaces in-repo tests with scenarios held outside the codebase, judged by an LLM against digital twins and scored as probabilistic "satisfaction". Apart from StrongDM, all of them keep human review of every PR as the final gate.

### Cited Findings
- Stripe: on each push, an automated tool selects and runs the relevant lints in under 5 seconds. "Shift left": any lint that would fail in CI should fail in the IDE or on push. CI picks from over 3 million tests. Many failures get autofixes, and the rest go back to the minion. At most two CI rounds, because further rounds bring diminishing returns and cost tokens, compute and time. — [Stripe Part 1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents)
- Stripe: minions loop locally on a subset of linters (a deterministic node) before pushing. After the second push and CI run, the branch goes to the human operator. — [Stripe Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Spotify: deterministic verifiers (format, build, test) switch on automatically from what a component contains, for example a Maven verifier when `pom.xml` sits at the root. The agent sees only an MCP abstraction and "doesn't know what the verification does and how". Verifiers use regexes to surface only the relevant errors. — [Spotify Part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3)
- Spotify: a Claude Code stop hook runs all relevant verifiers before a PR opens. If any fails, no PR is opened. — [Spotify Part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3)
- Spotify: after the verifiers, an LLM judge compares the diff with the original prompt to catch overreach, such as refactoring or disabling flaky tests. It vetoes about a quarter of "thousands" of sessions. Agents course-correct about half the time after a veto. Spotify has no evals for the judge yet. — [Spotify Part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3)
- Spotify: the stated aim is to define a verifiable end state, ideally as tests. Vague goals fail. — [Spotify Part 2](https://engineering.atspotify.com/2025/11/context-engineering-background-coding-agents-part-2)
- StrongDM: tests stored in the codebase can be rewritten to match the code, or the code changed to pass them trivially. "Scenarios" are end-to-end user stories stored outside the codebase, like a holdout set, and validated flexibly by an LLM. Success is "satisfaction": the fraction of observed trajectories that likely satisfy the user, not a boolean pass. — [StrongDM factory](https://factory.strongdm.ai/)
- StrongDM Digital Twin Universe: behavioural clones of Okta, Jira, Slack, Google Docs, Drive and Sheets, used to run thousands of scenarios per hour without rate limits and to test dangerous failure modes. The method: feed public API docs to the agent, build a self-contained Go binary imitation, and target 100% compatibility with popular public SDK clients (Jay Taylor). — [StrongDM factory](https://factory.strongdm.ai/); [Willison](https://simonwillison.net/2026/Feb/7/software-factory/)
- Ramp: backend changes are checked by running tests, reviewing telemetry and querying feature flags. Frontend changes get visual checks with screenshots, live previews, and before/after screenshots in the PR. Integrations: Sentry, Datadog, LaunchDarkly, Braintrust, Buildkite. — [Ramp](https://builders.ramp.com/post/why-we-built-our-background-agent)
- Uber uReview: the best configuration paired Claude-4-Sonnet as generator with o4-mini-high as grader. — [Uber uReview](https://www.uber.com/us/en/blog/ureview/)

### Inferences
- The two-axis review and "fresh-context cause recheck" in Shipwright line up with Spotify's LLM judge, which is scoped to "did it do what was asked and nothing more". Spotify's 25% veto rate is evidence such a check catches real overreach.
- StrongDM's argument that the agent can game tests it can see bears on Shipwright's "failing test then fix" items. A red repro written before the fix is a weak holdout. A scenario hidden from the fixing agent would be a stronger one.
- No system gives the agent unlimited CI retries. Explicit caps are the norm.

### Gaps
- Stripe publishes no merge rate or rejection rate for minion PRs.
- Spotify's judge has no published precision or false-veto rate.
- StrongDM's satisfaction scores are not published.

## 3. What tasks they target and what they avoid

### Takeaway
Stripe targets many small, well-scoped engineering tasks (Slack-thread asks, flaky tests, on-call fixes). Spotify, Airbnb and Google target migrations with a clear source and target state. Ramp is general purpose. StrongDM claims to build whole products. Spotify is the most explicit about what it avoids: multi-part changes, vague goals, and repos where the requested change is impossible.

### Cited Findings
- Stripe: small internal-tool changes started from Slack threads, flaky-test fixes launched from CI-created tickets with a button, and many small issues handled during on-call. Engineers often run several minions in parallel. Other entry points: CLI, web UI, docs platform, feature flag platform, ticketing UI. — [Stripe Part 1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents)
- Stripe: custom blueprints serve migrations that deterministic codemods can't handle. — [Stripe Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Spotify task types: language modernisation (Java value types to records), upgrades with breaking changes (Scio), UI component migrations (Backstage's new frontend system), and YAML or JSON config changes that must follow schemas. Other uses: capturing ADRs from Slack, and product managers proposing simple changes. — [Spotify Part 1](https://engineering.atspotify.com/2025/11/spotifys-background-coding-agent-part-1)
- Spotify avoids or warns against prompts with several changes, "make this code better" goals, and migrations impossible at a repo's language level. They say to state when not to act. — [Spotify Part 2](https://engineering.atspotify.com/2025/11/context-engineering-background-coding-agents-part-2)
- Airbnb: about 3,500 Enzyme test files migrated to React Testing Library in 6 weeks, against a manual estimate of about 1.5 engineering years (secondary). Secondary sources note it suited automation because of its well-defined source and target and clear validation (tests pass). — [InfoQ](https://www.infoq.com/news/2025/03/airbnb-llm-test-migration/); [Pragmatic Engineer, The Pulse](https://blog.pragmaticengineer.com/the-pulse-we-need-to-talk-about-migrations-with-ai/)
- Google: 32-bit to 64-bit identifier migrations in the monorepo, among others. — [arXiv 2504.09691](https://arxiv.org/abs/2504.09691)
- Uber: AI is aimed at "boring" work such as upgrades and migrations, through Shepherd for end-to-end migrations, alongside Code Inbox, uReview and Autocover (secondary). — [Pragmatic Engineer](https://newsletter.pragmaticengineer.com/p/how-uber-uses-ai-for-development)
- StrongDM: whole software built by agents; the DTU twins and CXDB (about 16k lines of Rust, 9.5k Go, 6.7k TypeScript) are examples of output. — [Willison](https://simonwillison.net/2026/Feb/7/software-factory/)

### Inferences
- The best-documented successes are migrations and small, well-scoped changes with a mechanical definition of done. Bug fixing from tickets, Shipwright's case, is less documented. Only Stripe (flaky tests, on-call issues) and Ramp touch it, and neither reports bug-specific success rates.

### Gaps
- No company reports success rates broken down by task type, such as bugs against features.

## 4. When humans are involved

### Takeaway
At Stripe, Spotify, Ramp, Google, Airbnb and Uber, humans write the request and review and merge every PR. They are absent in between. StrongDM removes human code review on purpose and puts human judgment into scenarios and specs. Attractor supports explicit human-gate nodes.

### Cited Findings
- Stripe: no interaction between the Slack trigger and the PR. Engineers then request review from another engineer, send more instructions (the minion pushes to the branch), or finish a partially correct run by hand. Humans review every change. The PRs contain no human-written code. — [Stripe Part 1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents); [Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Spotify: engineers define tasks, and PRs go through human review and merge. — [Spotify Part 1](https://engineering.atspotify.com/2025/11/spotifys-background-coding-agent-part-1)
- Ramp: the PR is opened with the requesting user's own GitHub token, so authors cannot approve their own change. Sessions are multiplayer, with each prompt attributed to its author. — [Ramp](https://builders.ramp.com/post/why-we-built-our-background-agent)
- Google: changes that pass validation go to human review. — [getdx summary](https://getdx.com/research/migrating-code-at-scale-with-llms-at-google/)
- StrongDM: no human writes or reviews code. Attractor has `wait.human` hexagon nodes and an Interviewer interface (auto-approve, console, callback, queue, recording), with timeouts that fall back to a default choice. — [StrongDM](https://factory.strongdm.ai/); [attractor-spec.md](https://raw.githubusercontent.com/strongdm/attractor/main/attractor-spec.md)
- Independent view: Simon Willison questions how "code must not be reviewed by humans" can be sensible given LLMs' "inhuman mistakes". His central interest is how agents can prove their code works without line-by-line review. — [Willison, 2026-02-07](https://simonwillison.net/2026/Feb/7/software-factory/)

### Inferences
- Shipwright's "draft PR plus handoff" matches the mainstream pattern: a human at the start and at merge, unattended in the middle.

### Gaps
- None of these systems documents mid-run human checkpoints, apart from Attractor's gate nodes.

## 5. How they give the agent context

### Takeaway
Stripe and Ramp use a full pre-warmed developer environment (a devbox or a Modal VM snapshot) with the same rules files humans use, scoped by directory, and a curated subset of a central MCP tool server. Spotify deliberately gives the agent less: no code search or docs tools, just a strict tool allowlist and context condensed into the prompt. StrongDM relies on specs, the filesystem as memory, and multi-level summaries.

### Cited Findings
- Stripe devboxes are AWS EC2 instances, the same ones engineers use, from pre-warmed pools ready in about 10 seconds with repo clones and Bazel and type-check caches. They run in a QA environment with no real user data, no production access and no arbitrary egress, so minions run with full permissions and no confirmation prompts. This removes the need for worktrees, which Stripe says would not scale for it. Engineers often run about six devboxes at once. — [Stripe Part 1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents); [Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Stripe rules: global rules are used sparingly. Most are scoped to a subdirectory or file pattern and attach as the agent moves through the filesystem. Stripe standardised on Cursor's rule format and syncs it for Claude Code. — [Stripe Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Stripe Toolshed: a central MCP server with more than 400 tools (Part 1), nearly 500 (Part 2). Minions get a small curated default set, and engineers add themed sets. Before a run starts, MCP tools run deterministically over likely links to "hydrate" context. A security control framework blocks destructive actions. — [Stripe Part 1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents); [Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Spotify tools: a verify tool (build config encoded in MCP, not AGENTS.md), a restricted git tool (no push or origin changes, standard commit format), and bash with a strict allowlist. Code search and documentation tools are deliberately not exposed. — [Spotify Part 2](https://engineering.atspotify.com/2025/11/context-engineering-background-coding-agents-part-2)
- Spotify sandbox: a container with limited permissions and few binaries. Verifiers run only on Linux x86. — [Spotify Part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3)
- Ramp: a per-repo image rebuilt every 30 minutes and snapshotted, so code is at most 30 minutes stale. A snapshot is taken at the end of a session for follow-ups. A Slack classifier picks the repo. The agent can read its own source code. It sends DOM trees rather than screenshots to save tokens. — [Ramp](https://builders.ramp.com/post/why-we-built-our-background-agent)
- StrongDM: "The Filesystem" (on-disk state as memory), "Pyramid Summaries" (multi-level zoom), "Gene Transfusion" (reference examples from other codebases), and CXDB as an immutable DAG store for context. — [StrongDM techniques](https://factory.strongdm.ai/techniques); [Willison](https://simonwillison.net/2026/Feb/7/software-factory/)

### Inferences
- Both Stripe and Spotify report that narrowing tools and context per step improves results. A per-ticket plan that widens the agent's freedom runs against both findings unless each step still limits what the agent can use.

### Gaps
- No quantitative comparison of rules-file strategies has been published.

## 6. Measured results, failures and lessons

### Takeaway
The numbers are company-stated and mostly about volume: Stripe 1,000 then 1,300+ merged minion PRs a week, Spotify 1,500+ merged PRs and 60-90% time saved on migrations, Ramp about 30% of merged PRs, Google about 50% migration time saved, Airbnb about 3.5k files in 6 weeks. Merge rates against attempts are almost never given. The most honest failure data is Spotify's: a 25% judge veto rate and a ranking of failure modes in which "passes CI but wrong" is the worst.

### Cited Findings
- Stripe: over 1,000 merged minion-only PRs a week (2026-02-09), then over 1,300 a week (2026-02-19). The codebase is hundreds of millions of lines and processes over $1 trillion a year in payments. — [Part 1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents); [Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Stripe describes no specific failures, only trade-offs (CI completeness against cost). — [Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Spotify: more than 1,500 merged agent PRs, hundreds of developers, 60-90% time saved on migrations against manual work (2025-11). One deterministic Maven updater script had grown past 20,000 lines before agents. — [Part 1](https://engineering.atspotify.com/2025/11/spotifys-background-coding-agent-part-1)
- Spotify failure modes, in rising severity: no PR; a PR that fails CI; a PR that passes CI but is functionally wrong, which erodes trust. Causes: low test coverage, scope creep, an agent unable to run builds. — [Part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3)
- Spotify open problems: prompts evolve by trial and error with no evals, and it is unclear whether a merged PR actually solved the original problem. — [Part 2](https://engineering.atspotify.com/2025/11/context-engineering-background-coding-agents-part-2)
- Ramp: about 30% of PRs merged to its frontend and backend repos were written by Inspect within a couple of months. — [Ramp](https://builders.ramp.com/post/why-we-built-our-background-agent). Secondary sources disagree: some say about 40%, and Linear's customer page says three in four. — [search summary of zenml / Linear](https://linear.app/customers/ramp). Treat the higher figures as unverified.
- Google: 39 migrations, 3 developers, 12 months, 595 code changes, 93,574 edits. 74.45% of changes and 69.46% of edits were LLM-generated. Developers estimated about 50% less total migration time. — [arXiv 2504.09691](https://arxiv.org/abs/2504.09691)
- Airbnb: about 3.5k files in 6 weeks, against about 1.5 engineering years estimated by hand. 97% automated and 3% by hand, per secondary sources. — [InfoQ](https://www.infoq.com/news/2025/03/airbnb-llm-test-migration/)
- Uber (company-stated): uReview analyses over 90% of about 65,000 weekly diffs. 75% of comments are marked useful and over 65% are addressed. — [Uber uReview](https://www.uber.com/us/en/blog/ureview/). Uber (secondary): 92% of developers use agents monthly, 11% of PRs are opened by agents, and AI costs are up 6x since 2024. — [Pragmatic Engineer](https://newsletter.pragmaticengineer.com/p/how-uber-uses-ai-for-development)
- StrongDM: cost guideline of $1,000 per engineer per day, about $20k a month (Willison's arithmetic). Willison calls the business-model question the open one. — [Willison](https://simonwillison.net/2026/Feb/7/software-factory/)

Lessons the companies state:
- Stripe: tools good for humans are good for agents; shift lints left; cap CI rounds; constrain each agent's tools and context. — [Part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Spotify: design for predictability from the start; a narrower agent is more predictable and safer; without feedback loops agents produce code that doesn't work; keep build noise out of the context. — [Part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3)
- Ramp: pre-build everything into the image, queue follow-ups, open PRs with the user's token, drive adoption through Slack rather than a mandate. — [Ramp](https://builders.ramp.com/post/why-we-built-our-background-agent)

### Inferences
- No organisation publishes outcome data that would tell Shipwright whether a fixed checklist or a per-ticket plan gives better PRs. The closest signals are Spotify's (judge veto, recovery rate, failure taxonomy) and Stripe's design choice to keep mandatory steps in deterministic code.

### Gaps
- Not researched within the tool budget, so no claims are made: Shopify (Roast), Coinbase, LinkedIn, Meta, and Block's internal goose usage numbers. These remain open.
- I could not read Airbnb's primary post (403). Its numbers here are secondary.
- Ramp's post date is not shown on the page.
- No independent audit verifies any company's PR counts or time savings.
