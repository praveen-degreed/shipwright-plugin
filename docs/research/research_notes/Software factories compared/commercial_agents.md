# Commercial autonomous coding agents: ticket to PR (Devin, Factory Droids, Jules, Cursor cloud agents, GitHub Copilot coding agent)

Research date: 2026-11-18. Sources fetched this session unless marked "(search snippet)", which means the claim came from a search-result summary and the page itself was not opened. "Vendor claim" = stated by the vendor; "Measured (independent)" = third-party data. No source older than 2025 is relied on except where flagged.

Context for the reader: Shipwright today runs every bug through a fixed 15-step checklist with CLI-checked evidence per step; the team is considering a per-ticket todo plan instead. None of the five products uses a fixed per-ticket pipeline for general work; all of them use an agent-written plan per task, and most put a human approval gate on that plan as an option rather than a requirement.

## 1. How each turns a ticket into a plan (fixed pipeline vs agent plan vs approved plan vs spec)

### Takeaway
All five generate a per-task plan written by the agent. Jules and Factory (Spec Mode, Missions) make plan approval a first-class step; Devin offers optional "Interactive Planning"; Cursor has agent todo lists and a plan mode that can hand off to the cloud; Copilot's coding agent works straight from the issue, and GitHub described "planning before coding" as future work as of Feb 2026. The only "fixed" structure anywhere is Factory Missions' milestone/validation skeleton and Devin's human-written Playbooks, which are reusable procedures for a task class, not a pipeline every ticket must walk.

### Cited Findings
- **Jules**: the user writes a prompt, optionally adds environment setup scripts, clicks "Give me a plan"; Jules generates a plan the user reviews and approves before any code changes; it notifies in the browser when it "needs your input" (docs, undated) — [Jules docs: Getting started](https://jules.google/docs)
- **Jules**: after VM setup Jules presents its plan for review/feedback — [Jules docs: Reviewing plans](https://jules.google/docs/review-plan/) (search snippet)
- **Jules**: plan approval is not unconditional: a third-party analysis reports web plans eventually auto-approve, and the API exposes a `requirePlanApproval` setting (secondary source, unverified against official docs) — [rywalker.com research on Jules](https://rywalker.com/research/jules) (search snippet)
- **Factory Droid Spec Mode**: user describes outcome, constraints and how Droid should verify the work; Droid researches read-only (may ask clarifying questions, must not edit, commit, or start services), then calls `ExitSpecMode` to request approval. User approves (into Normal Mode or at Low/Medium/High autonomy) or keeps iterating; approved plans can be saved as Markdown to `.factory/docs/YYYY-MM-DD-slug.md`. Org admins can cap max autonomy (undated docs) — [Factory docs: Specification mode](https://docs.factory.com/cli/user-guides/specification-mode)
- **Factory Missions** (larger work): plan covers features, ordering, milestones, skills, and how work gets validated; Droid "pushes back, asks questions, and iterates" until the plan is solid; user approves the plan; orchestrator can add fix features mid-run when validation finds issues (undated docs) — [Factory docs: Missions planning](https://docs.factory.com/missions/planning)
- **Factory + Linear**: tagging/assigning a Linear issue to Factory makes Droids pull issue context, plan, change code and open a PR, posting progress back to Linear (vendor/integration page) — [Linear: Factory integration](https://linear.app/integrations/factory) (search snippet)
- **Devin**: "Interactive Planning" is recommended for complex tasks, unfamiliar code, or to check Devin's understanding before coding; third-party guides describe it as review-and-approve before code is written — [Devin docs: Interactive planning](https://docs.devin.ai/work-with-devin/interactive-planning.md) (search snippet; direct fetch returned an index page, details unverified)
- **Devin**: connected to Jira/Linear, Devin analyzes tickets and gives confidence scores to help prioritize which to delegate — [Devin docs: SDLC integration](https://docs.devin.ai/essential-guidelines/sdlc-integration) (search snippet)
- **Devin**: Playbooks = step-by-step procedures for specific task types; Knowledge = general tips/conventions across sessions — [Devin docs: SDLC integration](https://docs.devin.ai/essential-guidelines/sdlc-integration) (search snippet)
- **Devin** (2025-11-14): Cognition says Devin "handles upfront scoping well but performs worse when more requirements are added after it starts", so engineers must scope carefully up front; it cannot take ambiguous projects end to end — [Cognition: Devin's 2025 Performance Review](https://cognition.com/blog/devin-annual-performance-review-2025)
- **Cursor**: agent to-do lists ("plan ahead with structured to-do lists" for long-horizon tasks) added in Cursor 1.2 (July 2025) — [Cursor changelog 1.2](https://cursor.com/changelog/1-2) (search snippet)
- **Cursor**: plan mode plans can be sent to be implemented in the cloud — [Cursor blog: cloud agents](https://cursor.com/blog/cloud-agents) (search snippet)
- **Cursor cloud agents** start from Cursor Web/iOS/Desktop, `@cursor` in Slack, Linear, GitHub/Bitbucket issues or PR comments, or the API (undated docs; formerly "Background Agents") — [Cursor docs: Cloud agents](https://cursor.com/docs/cloud-agent)
- **Copilot coding agent**: you assign an issue to Copilot or create a task in the Agents panel; it works in the background and returns with a PR; "planning before coding" listed as upcoming work (2026-02-26) — [GitHub blog: What's new with Copilot coding agent](https://github.blog/ai-and-ml/github-copilot/whats-new-with-github-copilot-coding-agent/)
- **Copilot (new "Copilot in the cloud", from 2026-10-28)**: Copilot can examine a repo, outline changes and carry them out; you can review proposed changes and request refinements before a PR is created, or ask for a PR in the prompt — [GitHub docs: About Copilot coding agent](https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-coding-agent)

### Inferences
- Industry convention: the plan is agent-written per task, visible, and (for Jules, Factory, Devin-interactive, Cursor plan mode) editable/iterable before execution. Process rigour is pushed into (a) a verification step after coding and (b) reusable procedure files (Playbooks, custom agents, skills), not into a mandatory step list per ticket.
- Factory's Spec Mode explicitly asks the user to state "how Droid should verify the work" up front. That is the closest commercial analogue to Shipwright's evidence-per-item idea, but here the verification criteria are written per task, not fixed.
- Devin's admitted weakness with mid-task requirement changes points the same way: these products bet on a good upfront plan plus checks at the end, not on re-planning a lot during the run.
- Adaptation during the run is documented only for Factory Missions (orchestrator adds fix features) and implied by Cursor's to-do lists; I found no official doc saying Devin or Jules plans are rewritten mid-run.

### Gaps
- Could not confirm from official docs whether Jules plans auto-approve after a timeout, or whether a Devin Interactive Planning plan auto-proceeds; the direct Devin docs fetch failed.
- No official doc fetched on whether the Copilot coding agent shows a live checklist in the PR body (earlier 2025 behaviour, not re-verified here).

## 2. How each proves the work is done (tests, CI, browser/screenshots, self-review, separate reviewer, evidence on PR)

### Takeaway
Verification is post-hoc and largely agent-driven: Copilot runs tests/linters plus CodeQL, secret scanning, dependency checks and a Copilot code review of its own patch before opening the PR; Jules runs a "critic" adversarial review of the patch before submission; Factory Missions runs separate validation workers that drive the running app per milestone; Cursor cloud agents build/test, use a computer/browser and attach screenshots, videos and logs; Devin relies more on human review plus Devin Review for PRs. None closes steps on CLI-checked evidence the way Shipwright does; the evidence is logs/artifacts for a human to read.

### Cited Findings
- **Copilot**: since 2025-10-28 the coding agent analyzes new code with CodeQL, checks new dependencies against the GitHub Advisory Database, runs secret scanning, and tries to fix findings before finishing the PR — [GitHub changelog 2025-10-28](https://github.blog/changelog/2025-10-28-copilot-coding-agent-now-automatically-validates-code-security-and-quality/) (search snippet)
- **Copilot**: runs Copilot code review on its own changes before opening the PR, iterates, and tags humans only after; scanning entries show in session logs (2026-02-26) — [GitHub blog: What's new](https://github.blog/ai-and-ml/github-copilot/whats-new-with-github-copilot-coding-agent/)
- **Copilot**: validation tools (CodeQL, Advisory DB, secret scanning, Copilot code review) are configurable (2026-03-18) — [GitHub changelog 2026-03-18](https://github.blog/changelog/2026-03-18-configure-copilot-coding-agents-validation-tools/) (search snippet)
- **Copilot**: edits files and runs tests and linters in a cloud dev environment; "Agent Merge" with "Watch and fix" monitors a PR and works on failed Actions workflows and merge conflicts; session logs "don't replace your own review and testing" (docs current as of Oct-Nov 2026) — [GitHub docs: About Copilot coding agent](https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-coding-agent)
- **Copilot**: custom agents in `.github/agents/` (example: a performance agent that benchmarks first, changes, then re-measures) — [GitHub blog: What's new](https://github.blog/ai-and-ml/github-copilot/whats-new-with-github-copilot-coding-agent/)
- **Jules critic** (2025-08-12): every proposed change gets adversarial review after patch generation and before submission; reviews patch plus description for correctness/robustness without a reference implementation (examples: logic errors on unseen inputs, dropped parameters, inefficient algorithms); flags issues for Jules to fix and re-reviews until clean; it does not fix code itself and is distinct from tests/linters ("a patch can pass all tests and still contain a subtle logic error"); v1 is one-shot, not tool-using; no metrics given — [Google Developers Blog: Meet Jules' sharpest critic](https://developers.googleblog.com/en/meet-jules-sharpest-critic-and-most-valuable-ally/)
- **Jules**: changelog entries for the Critic Agent (Aug 2025) and improved critic feedback (Sep 2025) — [Jules changelog 2025-08-05](https://jules.google/docs/changelog/2025-08-05), [Jules changelog 2025-09-03](https://jules.google/docs/changelog/2025-09-03) (search snippets)
- **Factory Missions**: validation workers run at the end of each milestone and verify by exercising the running app (users are advised to provide start-up scripts, file logs, input tooling); QA validation can be disabled; budget estimate ≈ #features + 2 × #milestones runs — [Factory docs: Missions planning](https://docs.factory.com/missions/planning)
- **Factory Missions**: validation workers launch the app, navigate flows, check pages render, flag visual/functional issues (vendor launch post) — [Factory news: Missions](https://factory.ai/news/missions) (search snippet)
- **Cursor cloud agents**: build and test what they change, use computers to control desktop and browser, and "produce screenshots, videos, and logs so you can see exactly what changed"; teammates can take remote-desktop control; output described as "merge-ready PRs with artifacts" (vendor docs, undated) — [Cursor docs: Cloud agents](https://cursor.com/docs/cloud-agent)
- **Cursor Bugbot** (separate PR reviewer): resolution rate (flagged bugs fixed before merge) reported at 76% and 78% in different sources/dates; one write-up says 52%→76% over six months (vendor/secondary; not reconciled) — [Cursor changelog](https://www.cursor.com/changelog) and [Towards AI article](https://pub.towardsai.net/cursor-3-just-launched-cloud-agents-i-just-tested-it-and-its-bigger-than-it-looks-613ba4a997ce) (search snippets)
- **Devin** (2025-11-14): verification "relies mostly on humans": tasks work best with verifiable outcomes; humans check unit-test logic, code owners confirm coverage, humans review Devin's reviews; "code quality isn't straightforwardly verifiable" — [Cognition: 2025 Performance Review](https://cognition.com/blog/devin-annual-performance-review-2025)
- **Devin Review**: automated first-pass PR review for correctness and org best practices; every PR links to Devin Review to make large diffs easier to read — [Devin docs: SDLC integration](https://docs.devin.ai/essential-guidelines/sdlc-integration) (search snippet)

### Inferences
- The products have converged on three proof layers: (1) execution evidence (tests, linters, builds; Cursor/Factory add driving the real app); (2) an automated reviewer pass separate from the author (Jules critic, Copilot self-review via Copilot code review, Devin Review, Cursor Bugbot); (3) the human PR review as the final gate.
- Shipwright's "fresh-context cause recheck" and "two-axis review" match layer (2). Its "red repro command on main before any theory" and "failing test first" have no direct commercial equivalent in the docs reviewed. The vendors check the result, not the order in which the work was done.
- Factory's per-milestone validation (cost ≈ 2 runs/milestone) is the clearest example of verification placed at chosen points in the plan instead of after every step. That is a model for a todo plan that keeps evidence gates only where they pay off.

### Gaps
- No vendor publishes how often its own self-review/critic catches real defects (Jules gives no numbers; Copilot gives one anecdote).
- Could not verify whether Copilot coding agent PR CI runs still require a human to approve Actions workflows (documented in 2025; not re-confirmed in fetched 2026 pages).

## 3. When each stops and asks a human, and how

### Takeaway
Stop points are few and fixed by the product: plan approval (Jules by default, Factory Spec/Missions, Devin optional), the PR review (all five; agents cannot merge their own work by default), and ad-hoc questions through chat surfaces (Slack/Linear/Teams for Devin, Cursor, Factory; browser notifications for Jules; PR comments/Agents panel for Copilot). Autonomy is a dial that admins can cap (Factory autonomy levels, Copilot repo rulesets/branch protection).

### Cited Findings
- **Jules**: user approves the plan before code changes; notifies in browser when a task completes or needs input — [Jules docs](https://jules.google/docs)
- **Factory**: approval via `ExitSpecMode` at a chosen autonomy level; org Maximum Autonomy Level can hide higher options; during Missions you can steer and intervene from the CLI and monitor in Mission Control — [Factory docs: Spec mode](https://docs.factory.com/cli/user-guides/specification-mode), [Factory docs: Missions planning](https://docs.factory.com/missions/planning)
- **Factory + Linear**: progress updates posted back to the Linear issue — [Linear: Factory integration](https://linear.app/integrations/factory) (search snippet)
- **Devin**: works across Slack, Teams and other collaboration tools; can open PRs from a handed-off task; recurring work via automations — [Devin docs: Interactive planning page/index](https://docs.devin.ai/work-with-devin/interactive-planning.md)
- **Cursor**: triggered from Slack/Linear/GitHub `@cursor`; teammates can send follow-ups only if an admin enables team follow-ups; remote-desktop takeover for testing; the docs do not describe when an agent pauses for input — [Cursor docs: Cloud agents](https://cursor.com/docs/cloud-agent)
- **Copilot**: you review proposed changes and can request refinements before a PR is created; repo rulesets/branch protection can block PR creation or updates (admins may grant Copilot a bypass); Actions-based sessions capped at 59 minutes, one repo, one branch, one PR per task; cloud sandbox sessions can span multiple repos in one org (from 2026-10-28) — [GitHub docs: About Copilot coding agent](https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-coding-agent)
- **Copilot**: humans are tagged for review only after the agent's self-review loop — [GitHub blog: What's new](https://github.blog/ai-and-ml/github-copilot/whats-new-with-github-copilot-coding-agent/)

### Inferences
- Every product's last stop is a PR for human review, the same as Shipwright's draft PR plus handoff. Only Jules and Factory make the plan-approval stop the default; Copilot and Cursor lean "go and come back with a PR".
- For Shipwright, the plan-approval stop in Jules and Factory is where a per-ticket todo plan would sit naturally, with autonomy levels as the setting for how often the agent may stop.

### Gaps
- No product documents a rule for when the agent should stop on its own because of uncertainty (for example a confidence threshold mid-run). Devin's confidence scores apply at ticket triage, not mid-run.

## 4. Context handling: repo knowledge files, memory, environment setup

### Takeaway
All five read repo instruction files (AGENTS.md is now near-universal) and most add persistent memory and a snapshot/setup-script environment. Devin has the richest separation: Knowledge (conventions), Playbooks (procedures), DeepWiki (generated docs).

### Cited Findings
- **Jules**: reads `AGENTS.md` at repo root automatically to make plans and completions more relevant; optional environment setup scripts — [Jules docs](https://jules.google/docs)
- **Jules**: snapshots the environment when a setup script is provided and reloads it on the next task — [Jules changelog](https://jules.google/docs/changelog) (search snippet)
- **Jules memory**: only an unofficial manual claims long-term memory of past-task learnings; no official doc found — [attogram Jules manual](https://attogram.github.io/agents/agents/jules.html) (search snippet, unofficial)
- **Devin**: Knowledge vs Playbooks split — [Devin docs: SDLC integration](https://docs.devin.ai/essential-guidelines/sdlc-integration) (search snippet); human-written unit-testing playbooks applied by a fleet of Devins across a few hundred repos; DeepWiki gives always-updating docs used for onboarding and planning (2025-11-14) — [Cognition: 2025 Performance Review](https://cognition.com/blog/devin-annual-performance-review-2025)
- **Cursor**: environments via agent-led setup, saved snapshot, or Dockerfile in `.cursor/environment.json`; Builds pre-prepare environments; `.cursor/hooks.json` hooks run in the cloud; self-hosted cloud agents available — [Cursor docs: Cloud agents](https://cursor.com/docs/cloud-agent)
- **Cursor**: Memories introduced in 1.0, GA in 1.2 (mid-2025) with user approval for background-generated memories — [Cursor changelog 1.2](https://cursor.com/changelog/1-2) (search snippet)
- **Copilot**: custom instructions (personal, repo, org), Copilot Spaces, custom agents, agent skills, MCP servers, hooks; Copilot Memory builds persistent understanding across sessions; Actions sessions support custom setup/compute/self-hosted runners, cloud sandboxes do not support Actions setup steps — [GitHub docs: About Copilot coding agent](https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-coding-agent)
- **Factory**: Missions advise providing start-up scripts, logs and input tooling so validation can exercise the app; approved specs persisted as Markdown in `.factory/docs` — [Factory docs: Missions planning](https://docs.factory.com/missions/planning), [Factory docs: Spec mode](https://docs.factory.com/cli/user-guides/specification-mode)

### Inferences
- The procedural knowledge Shipwright puts in its fixed checklist is, in Devin, a Playbook chosen per task type, and in Copilot a custom agent or skill. That supports splitting Shipwright into a per-ticket plan that draws on reusable procedures (a bug-repro playbook, for example) instead of one mandatory list.
- Saved approved plans (Factory `.factory/docs`) are a ready pattern for keeping the per-ticket todo plan as an auditable artifact.

### Gaps
- Factory's AGENTS.md support and Droid memory were not confirmed in fetched pages (Factory's docs pages fetched did not mention them).
- Copilot's `AGENTS.md` and `copilot-setup-steps.yml` support were documented in 2025 but not re-verified in the 2026 pages fetched.

## 5. Measured results: merge rates, benchmarks, case studies, failure modes

### Takeaway
Independent studies of GitHub PRs (the AIDev dataset, 2025-2026) put agent PR merge rates at roughly 43-83% depending on agent and filtering, with Codex highest and Copilot/Devin lowest. The main reasons for non-merge are reviewer abandonment, duplicate or unwanted PRs, and CI failures, more often than wrong code. Vendor numbers (Devin 67% merge rate; Bugbot 76-78% resolution) are higher and not independently checked.

### Cited Findings
**Measured (independent)**
- AIDev-pop, 33,596 agent PRs in >100-star repos (arXiv 2601.15195, Jan 2026): overall 71.48% merged; Codex 82.59% (18,004/21,799), Cursor 65.22% (1,005/1,541), Claude Code 59.04% (271/459), Devin 53.76% (2,595/4,827), Copilot 43.04% (2,139/4,970) — [Where Do AI Coding Agents Fail? (arXiv 2601.15195)](https://arxiv.org/html/2601.15195)
- Same study, 562 coded rejected PRs: reviewer abandonment 38%; duplicate PRs 23%; CI/test failures 17%; unwanted features 4%; incorrect implementation 3%; incomplete 2%; misaligned with reviewer instructions 1% — [arXiv 2601.15195](https://arxiv.org/html/2601.15195)
- Same study: each additional failed CI check cuts merge odds by ~15%; larger PRs (more LOC/files) merge less; merge rate highest for docs (84%), CI (79%), build (74%), lowest for performance (55%) and fixes (64%) — [arXiv 2601.15195](https://arxiv.org/html/2601.15195)
- Task-stratified study, 7,156 PRs: Codex 79.9%, Cursor 74.4%, Claude Code 72.6%, Devin and Copilot 68.0%; Devin's acceptance reportedly rose ~60%→80% over time — [arXiv 2602.08915](https://arxiv.org/html/2602.08915v2) (search snippet)
- Original AIDev paper (2025): Codex 64%, Devin 49%, Copilot 35% vs 76.8% human baseline (different filtering) — [arXiv 2507.15003](https://www.alphaxiv.org/abs/2507.15003) (search snippet)
- Bug-fix PRs, 9,052 PRs: Devin lowest at 44.26%, Codex highest at 85.17%; agentic PRs accepted less often than human PRs — [ACM: Bug-Fixing in the Age of AI](https://dl.acm.org/doi/full/10.1145/3793302.3793570) (search snippet)
- Conflict: the per-agent figures differ a lot between studies (Copilot 35%, 43%, 68%) because of sampling and filtering; treat rankings, not exact rates, as the robust finding — sources above.

**Vendor claims**
- Devin (2025-11-14): PR merge rate 67% (vs 34% a year earlier); "hundreds of thousands" of PRs merged; 4x faster problem solving; security fixes 1.5 min vs 30 min human; bank ETL migration 3-4 h/file vs 30-40 h; Java migrations 14x faster per repo; customer test coverage 50-60% → 80-90%; Litera +40% coverage, 93% faster regression cycles; EightSleep 3x data features; named customers Goldman Sachs, Santander, Nubank — [Cognition: 2025 Performance Review](https://cognition.com/blog/devin-annual-performance-review-2025)
- Factory: Droid ranked #1 (Claude Opus 4.1, 58.8%) and #3 (GPT-5, 52.5%) on Terminal-Bench as of 2025-09-24 (time-sensitive leaderboard) — [SiliconANGLE, 2025-09-25](https://siliconangle.com/?p=712989), [Factory changelog](https://docs.factory.ai/changelog/1-8) (search snippets)
- Cursor Bugbot resolution rate 76-78% (vendor; see section 2).
- Jules and Copilot: no vendor merge-rate or SWE-bench figures found in sources fetched.

**Known failure modes (reported)**
- Devin, vendor-admitted: weak on ambiguous requirements and on requirements added mid-task; visual work needs exact specs; unverifiable outcomes need extra review — [Cognition: 2025 Performance Review](https://cognition.com/blog/devin-annual-performance-review-2025)
- Jules critic v1 is one-shot and not tool-using — [Google Developers Blog](https://developers.googleblog.com/en/meet-jules-sharpest-critic-and-most-valuable-ally/)
- Copilot: output "can be incorrect or insecure"; 59-minute cap on Actions sessions; one PR per task — [GitHub docs](https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-coding-agent)

### Inferences
- Bug-fix PRs merge less often than other agent PRs (64% vs 84% for docs; Devin 44% on bug fixes). That is the category Shipwright's strict bug checklist targets, so independent data supports keeping strong verification for bugs specifically, even if the plan structure becomes per ticket.
- CI failures and duplicate/unwanted PRs drive non-merge more than wrong logic, so gates like "red repro, failing test, gates green before PR" and "check main for existing work" address the measured failure modes directly. A per-ticket todo plan should keep these as required items, not optional ones.
- Devin's self-reported 34%→67% rise coincided with adding planning, knowledge/playbooks and review features. That correlation is vendor-reported, not causal evidence.

### Gaps
- No current SWE-bench Verified scores found for the products as products (benchmarks are mostly reported per underlying model). Devin's 13.86% SWE-bench (March 2024) is outdated and was not re-fetched.
- No independent study isolates the effect of plan approval, or of fixed vs adaptive plans, on merge rate.
- Factory and Jules have no measured merge-rate data in the AIDev studies found (not among the agents tracked).
