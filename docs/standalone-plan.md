# Plan: Shipwright as a standalone, autonomous, locally-testing harness

Status: proposal, 2026-11-05. Nothing here is built yet. Complements `docs/improvement-plan.md` (measure first) and uses the findings in `docs/ai-native-comparison.md`, `docs/local-stack-setup.md` and `docs/research/layers.md`.

## Goal
Take a ticket (epic, story, task or bug) end to end on its own: understand, plan, build, run the change on a **local stack**, test it, and hand a human a draft PR they can reproduce locally. Reach a human only when needed. Spend money in proportion to risk. Ship as one package that checks and sets up what it needs.

Never: merge, deploy, run against production, store credentials, record approvals on a human's behalf.

## Workstreams

| ID | Workstream | Why | Size |
|---|---|---|---|
| F | Cost proportional to risk | A $5.93 run did what a $0.14 run did on H2H-1; $4.68 went on triage and planning before the tier was chosen | M |
| E | Escalation policy and reaching a human | "Only when needed" must be a rule, not fixed checkpoints | M |
| C | Standalone setup (`shipwright setup`) | The package should check its own prerequisites and guide the user | M |
| D | Knowledge packs per repo | Stop re-deriving architecture every run; cited and checkable | M |
| A | Local verification loop | Test locally instead of waiting for a remote deploy | L |
| B | Reuse ai_native by reference | Its Maestro journeys and stack skills already exist | S |
| G | Fair measurement | The H2H experiment was biased and n=1 | M |

## Order and dependencies

```
Wave 0 (no credentials, no real ticket)    F  ->  E (policy part)  ->  G (rubric written first)
Wave 1 (needs the user for a few steps)    C  ->  D
Wave 2 (needs a real ticket + approver)    A  ->  B  ->  E (notification)
Wave 3                                      G (run the benchmark), then tune from data
```

F goes first because every later run pays for it. G's rubric is written before any run so it cannot be tuned to the answer.

## F. Cost proportional to risk
1. Decide the tier **before** triage, from named triggers: production code, SQL or contract change, UI change, more than one repo, security-sensitive files. No trigger means `small`.
2. `small`: no `rca`, `claim-verifier` or `plan-reviewer`; cheap review; one human stop (the PR).
3. A hard dollar ceiling per tier (starting guess: small 0.75, standard 4.00; tune from data). At the ceiling: stop and ask.
4. Per-agent and per-phase cost recorded in the run output; any agent with no measured effect gets cut.
5. Trim `chief.md` under 8,000 characters; move read-only checks to cheaper models where results do not drop.

Done when: re-running H2H-1 costs at most about $1 with the same verifier result (and the stricter robustness cases from G), and the cost breakdown names each agent.

## E. Escalation policy and reaching a human
1. Policy as data in each playbook:
   - always ask: merge or deploy (never done), production data, security-sensitive change, writes to shared systems, access or credentials;
   - ask only if the code cannot answer: requirement ambiguity, a design choice with different outcomes, an unavailable environment;
   - never ask: reading, tests, fixes within budget, equivalent choices (record them).
2. The chief and the Stop hook read the policy; every human stop records why.
3. Budget-triggered pause (from F).
4. One real notification channel, tested with a person actually waiting. Channel not chosen yet: Slack, Jira comment or terminal only.

Done when: a `small` ticket has one human stop (the PR) and a `standard` one has two (plan, PR); a stop reaches the named human through the chosen channel; no answer is ever supplied on their behalf.

## C. Standalone setup
`shipwright setup` (and `doctor`, read-only):
1. Repos: check Degreed, fe-workspace, degreed-coach-builder, degreed-assistant per playbook. Missing: ask where it is or whether to clone (needs the user's GitHub access); never clone silently.
2. Tools: Python, .NET 8, PowerShell and psake, `gh`, Jira CLI, Docker or colima, Node via fnm, `agent-browser`, and Playwright with Chromium for journey verification (see `docs/journey-verification.md`). Setup checks each one, says what is missing and what installing it changes (Playwright's browsers are a large download), and installs only after the user says yes, with a pinned version. It never installs silently.
3. Credentials: check that they exist and work (GitHub token with SSO and a package feed, `az` login, Azure OpenAI keys, optional `LIVEKIT_*`); never read or print values. Tell the user the exact step for anything missing.
4. `local-stack`: locate the ai_native checkout or clone a **pinned commit**; vendor it only with the owner's permission.
5. Build or refresh the knowledge packs (D) and run a stack smoke test (A).

Done when: on a clean account, `shipwright setup` ends with a pass list or a precise list of what only the user can do.

## D. Knowledge packs
Follow Anthropic's documented pattern from `docs/research/layers.md`: short, owner-reviewed context (nested `CLAUDE.md`, `.claude/rules` with `paths:`) produced by a read-only mapping agent, every claim cited to a file and line, and a freshness check that fails when a cited path or quote moves. Add ast-grep helpers for repeatable surface discovery. Defer graph MCPs; pilot one only if cross-repo blast radius stays weak. Context7 (external library docs, as ai_native uses it) is optional for the researcher and implementer, behind a flag, pinned.

Done when: each of the four repos has a pack that passes the freshness check, and a triage on a known ticket reads the pack instead of re-exploring (measured by tokens).

## A. Local verification loop
1. After the build, `stack up` on the task commit (named human approves; shared Dev database stays read-only unless the human allows writes).
2. Health check of each layer touched (proven today for .NET and Python from `main`).
3. Run the real user journey for the surface touched, not the whole suite. Map surface to ai_native `test-*` skill (see B); a human logs in, Shipwright never handles credentials.
4. Capture evidence (results, screenshots, log excerpts) into the task.
5. PR gets a "how to test locally" section: stack commands, URL, test user notes, what was and was not verified, links to evidence.
6. Tear the stack down or leave it, as the human prefers.

Done when: one real ticket goes from ticket to draft PR with a journey run against the local stack and a human able to repeat it from the PR text.

## B. Reuse ai_native by reference
Map surface to test skill (coach chat, Ask Maestro, forms, skill check-in, roleplay), and load the stack skills for domain knowledge, pinned to a commit with a check at run time. Known issue to guard: its skills carry stale facts (Angular 20 vs the real 22), so Shipwright's own cited packs win on conflict.

## G. Fair measurement
Written before any run:
- at least 5 tickets I did not write, chosen from the real backlog (small, UI, cross-repo);
- a verifier and rubric fixed in advance, including hidden robustness cases (the H2H-1 verifier missed `LLM_*` pollution);
- 3 repeats per arm, equal conditions, ai_native run interactively with its MCP servers authorized by the user;
- a human reviewer grades diffs blind to the arm.
Report cost, wall time, human minutes, correctness and robustness, with the limits.

## What only the user can supply
- A real, low-risk ticket and a named approver (first real run).
- The notification channel.
- Permission from the ai_native owner before vendoring anything.
- Their own credentials and logins for local runs.
- The decision on "standards met": cited rules plus gates, or also a full read-through by a review agent.

## Risks
- Depending on ai_native's skills ties us to its changes and mistakes: pin, verify, prefer our packs.
- Local runs hit the shared Dev database: read-only by default.
- More automation raises the damage of a wrong action: hooks, named approvers and the never-list stay mandatory.
- Cost: every new check needs a measured effect or it is removed.
