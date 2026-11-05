# Shipwright: todo

## Open (needs a person, or a real run)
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
