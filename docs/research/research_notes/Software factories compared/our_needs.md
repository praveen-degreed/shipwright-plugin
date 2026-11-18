# What Degreed's repositories need from a software factory

Research date: 2026-11-18. Sources are local only. Each product repo was read through git at its locally fetched `origin/main` (no fetch was run, so "main" means the last fetch on this machine). The Shipwright plugin was read from the worktree `~/Degreed/worktrees/shipwright-plugin-checklist`. No web sources were used.

| Repo | `origin/main` read at |
|---|---|
| `fe-workspace` | `22817f98c1` |
| `Degreed` | `d0cd5f10844` |
| `degreed-coach-builder` | `7dcd58ba1` |
| `degreed-assistant` | `201386b` |
| `degreed-data-science` | `cb50af30` (read briefly; see the note below) |

There is no `degreed-dbt` clone under `~/Degreed`, so these notes do not cover dbt. `degreed-data-science` (Python 3.11 ML services, ETL, AKS; `CLAUDE.md`) is not one of the four repos Shipwright targets (`README.md` of the plugin), so it gets one line only. Other clones of factory-related tooling exist and are named where they matter: `review-skills`, `dex`, `ai-native-stack`, `degreed-claude-agents`.

Paths in the form `repo:path` are files at `origin/main` of that repo. Paths starting with `shipwright:` are files in the plugin worktree.

---

## 1. fe-workspace (Angular front end)

### Stack and versions
- Nx monorepo, Angular v22. `apps/lxp` (project `app-lxp`) is the main app and `apps/lxp-docs` is the ng-doc site. Libraries live in `libs/lxp/*` and `libs/shared/*` (apollo, core, rsm, tinymce). Source: `fe-workspace:CLAUDE.md` § Overview.
- Versions in `fe-workspace:package.json`: `@angular/core` 22.2.3, `nx` and `@nx/workspace` 23.3.0, TypeScript 6.0.3, Jest ^30.4.2, `@ngneat/spectator` ^22.1.0, `ng-mocks` ^14.15.2, Tailwind ^3.4.4, RxJS ~7.8.0, `@ngneat/elf` ^2.1.0, ESLint ^9.39.2, Cypress 16.2.0. Node is pinned exactly: `"engines": {"node": "=26.1.0"}`.
- The Apollo design system is an in-repo library (`libs/shared/apollo`; `fe-workspace:CLAUDE.md`; `kb/repo-instructions/standards/design.md`).
- Stale instruction file: `fe-workspace:.github/copilot-instructions.md` still says "Angular 19" and "standalone components (default)". This contradicts `CLAUDE.md` (Angular v22) and `kb/repo-instructions/standards/angular.md` (do not set `standalone: true`). A factory must read `CLAUDE.md` and `kb/repo-instructions/`, not the Copilot file.

### Coding standards an agent must follow
- **Ingestion gate.** Two "Tier 1" files must be read before any work: `kb/repo-instructions/lifecycle.md` and `kb/repo-instructions/standards/angular.md`. Then the agent prints `✅ repository ingested`. Source: `fe-workspace:CLAUDE.md` § Confirm ingestion.
- **Counter-intuitive Angular rules.** Do not set `standalone: true`. Do not set `OnPush`. Use `@Service` over `@Injectable`. Source: `fe-workspace:CLAUDE.md` § Tier 1; `kb/repo-instructions/standards/angular.md`.
- **Delegation is mandatory.** "All work is done by handing off to a sub-agent. The main thread orchestrates; it does not implement." Implementation goes to `angular-expert`. Apollo plan and review go to `apollo-expert`. A narrow "trivial exception" lets the main thread make small one-file edits. Built-in agents (`Explore`, `general-purpose`) must be given the KB starting points and tooling rules in their prompt because they do not read the repo files. Source: `fe-workspace:kb/repo-instructions/lifecycle.md` § "You already have permission to delegate", § "The trivial exception", § 1 "What every scout prompt must contain", § 2.
- **Writing style.** Use Simplified Technical English (ASD-STE100) for comments, docs, `kb/**`, commit messages, PR text and replies. Source: `fe-workspace:CLAUDE.md` § Writing style.
- **Accessibility (non-negotiable).** All new code must meet WCAG 2.2 AA, with zero a11y lint errors or warnings in new code and no `eslint-disable` for a11y rules. If a developer asks to skip a11y, push back twice. Source: `fe-workspace:CLAUDE.md` § Accessibility; rules in `kb/repo-instructions/standards/a11y.md`. Specs should add axe-core checks for critical screens (`kb/repo-instructions/standards/testing.md:8`).
- **i18n.** Use `translateWithDefaults(...)` in TypeScript and the `dgxTranslate` pipe in templates, with the default first. Keys are registered server-side, so there is no key manifest and no compile-time check. Never put `{{param}}` in an English default. Registered values use double braces. Use one `i18n` object per class. Translate whole sentences, not fragments. Source: `fe-workspace:kb/repo-instructions/standards/i18n.md`. Registering keys is a separate server step; a user-level skill does it (`i18n-push`, the UpdateResource API).
- **Design and Tailwind.** Use Apollo first. Use the `tw-` prefix and tokens. No inline styles, no `!important`, no `::ng-deep`. Source: `kb/repo-instructions/standards/design.md` (index in `kb/repo-instructions/INDEX.md`).
- **`data-dgat` attributes** are the analytics and Cypress E2E contract and are required on interactive elements. Re-keying one is a breaking change. Source: `fe-workspace:kb/repo-instructions/standards/quality.md:17-19`. The Cypress tests that select on them live in the other repo (`Degreed:trunk/Degreed.Web/CypressTests`).
- **Nx boundaries** are enforced by `@nx/enforce-module-boundaries` at lint. Source: `kb/repo-instructions/standards/nx.md`; `fe-workspace:CLAUDE.md`.
- **Tool discipline.** Use Read, Grep, Glob and Edit rather than shell text processing, because shell commands cause permission prompts. Source: `kb/repo-instructions/lifecycle.md` § Tool discipline.
- **PR text.** There is a PR template (`fe-workspace:.github/PULL_REQUEST_TEMPLATE.md`). Commit messages are checked by commitlint (`.commitlintrc.js`). Title prefixes are checked by `pr-title-checker.yml`.

### Gates and verification
- **Cost discipline (non-negotiable):** never run `nx test <project>`, `nx affected -t test`, or a workspace lint locally. Use targeted Jest on the changed specs, `nx lint <project>` for touched projects only, and **one** `nx affected -t build` at the very end ("A build is the most expensive thing in this workspace"). Source: `fe-workspace:kb/repo-instructions/lifecycle.md` § 5, § 6, § Cost discipline.
- **Targeted Jest pitfall.** `npx jest --config <config> --no-coverage --forceExit --testPathPatterns=...`. The config is `apps/lxp/jest.config.dev.mts` for app specs and `<lib-root>/jest.config.mts` for libraries. The wrong config silently reports "No tests found", which is a failure, not a pass. Source: `fe-workspace:kb/repo-instructions/project-commands.md` § Testing; skill `dgx-test-runner`.
- **Failure loop.** At most two attempts per gate, then stop and report. Source: `lifecycle.md` § The failure loop.
- **Formatting** is done only by the pre-commit hook (`.husky/pre-commit` runs `lint-staged`, which runs `prettier --write`; `.lintstagedrc.js`). Never run it as a check.
- **CI** (`.github/workflows/cicd-pr.yml`): `nx format:check`, `nx affected -t lint`, `nx affected -t test e2e-ci`, then the affected builds and a production build per deployable app. The AI PR review runs on open and ready-for-review, or on a `/review` comment (`.github/workflows/claude-pr-review.yml`). There are PR preview environments with cleanup workflows (`lxp-fe-prenv-cleanup*.yml`, `lxpwebfe-pr-destroy.yml`). Front-end PR environments are `https://lxpfepr<N>.degreed.dev` (`Degreed:.claude/skills/_shared/pr-change-testing.md` § 1).
- **Local run.** `npm run start:lxp` serves the app. The dev server proxies to a real backend, by default staging (`DEFAULT_HOST = 'https://degreedstg.staging.degreed.dev'`, local port 44300; `fe-workspace:apps/lxp/proxy.conf.js`). Local front-end verification therefore needs a staging sign-in, or the full local stack.
- **Browser verification.** The repo's own `browser-verify` agent drives the real app with Playwright CLI or MCP (`.claude/agents/browser-verify.md`). The `browser-session` skill gets credentials from the `BROWSER_SESSION_USERNAME/PASSWORD` environment variables, set through a 1Password item that the person must name ("Do not proceed without credentials"; `.claude/skills/browser-session/SKILL.md`).
- **Hard parts:** authentication (1Password, and sign-ins are per host), node pinned to 26.1.0, and the build cost. The backend contract lives in other repos: `Degreed` controllers, and coach-builder for Maestro (`degreed-coach-builder:CLAUDE.md` § Cross-Repo Integration).

### Its own agents and skills (reuse, do not duplicate)
- Agents (`fe-workspace:.claude/agents/`): `angular-expert` (writes code, runs targeted Jest and lint), `apollo-expert` (PLAN and REVIEW modes, read-only), `browser-verify` (drives the real app, verifies against designs and ACs), `pm-expert` (sharpens requirements, read-only).
- Skills (`fe-workspace:.claude/skills/`): `fe-review` (standards and a11y review of the local diff, or applying a PR's posted bot review), `dgx-test-runner` (correct Jest config), `browser-session`, `playwright`, `apollo-usage`, `convert-legacy-to-apollo`, `convert-simple-modal-to-confirm`, `dgx-a11y-warn` (a11y pre-check of a ticket), `fe-security-fix` (Dependabot, CodeQL, INFOSEC tickets), `fe-implementation-notes`, `rebac*` (5 skills), `proto*` (3), `test-kb` (regression test of the instruction layer).
- Knowledge base: `kb/index.md`, `kb/MAP.md`, `kb/SOURCE-MAP.md`, `kb/features/**`, `kb/test-scenarios.md`. The KB is a starting point to verify, not a source of truth (`lifecycle.md` § 1).
- Outside the repo: the `review-prs` skill and its `fe-*` reviewer agents (in the `review-skills` clone; `review-skills:README.md`).

---

## 2. Degreed (.NET backend monolith)

### Stack and versions
- .NET 8 for most components. .NET Standard 2.0 only for the Roslyn source generators. Two .NET Framework 4.7.2 holdouts are Windows-only: `trunk/Degreed.Operations.Web` and `trunk/Degreed.Web` (dead code). C# 11 in `trunk`, C# 12 in Foundation and the services. Source: `Degreed:CLAUDE.md` § Technology Stack, § Degreed-Specific Standards.
- Data: SQL Server with Entity Framework and stored procedures, Redis, Elasticsearch. Messaging: ServiceBus, plus EventHub on some ingestion paths. Source: `Degreed:CLAUDE.md`.
- Tests: xUnit, FluentAssertions, Moq. EF integration tests run in Docker SQL Server. Cypress E2E tests are in `trunk/Degreed.Web/CypressTests/`. Source: `Degreed:CLAUDE.md` § Testing.
- The SDK is pinned to 8.0.100 with `rollForward: latestFeature` (`global.json`, as reported in `shipwright:docs/bake-off.md`).
- Node 26.1.0 and npm 11.13.0 are still required locally for build tooling (`Degreed:docs/local-development-setup.md` § Prerequisites).

### Coding standards an agent must follow
- The `.sql` files in `trunk/Degreed.SqlDb` are the source of truth for every DB object. "Never infer schema from EF models." A table change needs `./dg.ps1 db-add-migration`. Source: `Degreed:CLAUDE.md` § Database; `trunk/Degreed.SqlDb/CLAUDE.md`.
- Central Package Management: versions go in `Directory.Packages.props`, never inline. Do not scaffold new services or `.csproj` files without asking. `Degreed.Foundation` is consumed as NuGet packages, so an edit in place does not reach consumers. Source: `Degreed:CLAUDE.md`.
- Lanes are dev, staging, release, beta and production. An org ID is unique within a lane only. Source: `Degreed:CLAUDE.md`.
- There are 15 `CLAUDE.md` files: the root plus nested ones such as `trunk/Degreed.Agents/CLAUDE.md`, `trunk/Degreed.Web.vNext/Mcp/CLAUDE.md`, `trunk/Degreed.SqlDb/CLAUDE.md` and `trunk/Degreed.Web/CypressTests/CLAUDE.md` (`git ls-tree` at `origin/main`). There are also path-scoped rules in `.claude/rules/` (`sql.md`, `mcp-tools.md`, `composites-migrations.md`). The README there records a test showing these rules load only when a matching file is Read, Written or Edited, not when the session opens (`Degreed:.claude/rules/README.md`).
- House formatting for C# and SQL: the `dg-format` skill, plus a PostToolUse hook `format_cs.py` that runs after every Edit or Write (`Degreed:.claude/settings.json`).
- PR templates: `.github/PULL_REQUEST_TEMPLATE.md`, plus `apis.md` and `integrations.md` variants.

### Gates and verification
- Everyday work uses the `dotnet` CLI. On macOS and Linux, build `trunk/Degreed.Mac.slnf`; the net472 shells fail with `MSB4019`. The `./dg.ps1` tasks `build`, `t`, `rmc` and `b-ci` work **only on Windows**; DB and Docker tasks are cross-platform. Source: `Degreed:CLAUDE.md` § Build & Commands; `docs/local-development-setup.md` (AB-199 tracks the macOS gaps).
- `Degreed.Architecture.Test.Unit` checks that the Mac solution filter matches the holdout list (`Degreed:CLAUDE.md`). Shipwright runs it as an automatic gate (`shipwright:plugins/shipwright/playbooks/Degreed.json`).
- **Stop hook.** The agent cannot end a turn while the build is red. The hook builds up to 3 projects owning C# files edited in that turn, with a 540 s budget inside a 600 s hook timeout. It skips when `DGLOOP_PROFILE` is set. Source: `Degreed:.claude/hooks/stop_build.py`; `.claude/settings.json`. Bash and prompt guard hooks also run (`guard_bash.py`, `guard_prompt.py`).
- **Required checks on `main`:** `Default merge check`, `Degreed.Operations.Web.Frontend.PR`, `Degreed.Web.AngularX.PR`, `Degreed.Web.Backend.PR`, `Degreed.Web.AngularJS.PR`. CI runs specific suites based on the files changed. A bot approval never satisfies the human gate, and a push makes earlier approvals stale (`bot-approval-guard.yml`). Source: `Degreed:docs/gate-policy.md` § 2; `CLAUDE.md` § Testing.
- **Always-human actions:** auth (`trunk/Degreed.Identity/OAuthServer/`, `trunk/Degreed.Mcp/` owned by `@degreed/architecture`), schema changes, prompts (`.claude/skills`, rules and recipes, "Not enforced yet"), deploy and merge. Every pipeline PR is a draft, and the person who marks it ready has read the whole diff. No self-approval ("Not enforced yet"). Source: `Degreed:docs/gate-policy.md` § 2, § "Drafts and who approves".
- **LLM evals:** `.github/workflows/agent-evals.yml` runs nightly (`cron '0 3 * * *'`) with `AGENT_EVAL_*` secrets. The tests are skipped when those variables are absent. Shipwright maps prompt changes to `dotnet test trunk/Degreed.Agents.Tests ... --filter "Category=Evaluation"` (`shipwright:plugins/shipwright/playbooks/Degreed.json` `llm_evals`).
- **End to end.** Backend PR environments are `https://pr<N>.degreed.dev` on the staging data tier. Staging is `https://degreedstg.staging.degreed.dev`. Test runners accept only staging, PR hosts and localhost. An admin of org 1 is often needed. Credentials must stay in the developer's terminal, never in the chat. Source: `Degreed:.claude/skills/_shared/pr-change-testing.md` § 1.
- **Local.** The default database is the shared dev database. The local SQL Server and Docker options "ship severely limited seed data". Setup needs `./dg.ps1 set-aadcred` (az login). Source: `Degreed:docs/local-development-setup.md`.
- **Heavy and slow:** the dg-loop README reports 10 to 20 min to the first human gate, and 1.7 to 5.7 h measured (attended) for build, verify and review on the first tickets (`Degreed:.claude/loops/README.md` § Operating the loop). A local-stack .NET build took about 95 s, and the whole stack took about 341 s to start (`shipwright:docs/local-stack-setup.md` § Verified end to end).

### Its own agents and skills (reuse, do not duplicate)
- **dg-loop, the repo's own delivery factory** (`Degreed:.claude/loops/`, 288 files; command `/dg-loop`). It is a LangGraph-checkpointed engine with recipes `dg-backend-change`, `dg-mcp-tool` and `dg_dashboard`. Its stages are isolate, brief, resolve, backend, brief_gate, build, fix, verify, jira_validate, review, integrity, final_proof, commit_pr and functional. It has bounded verify⇄repair and review⇄fix rings, an anti-reward-hack integrity check, resume after any stop, worktree isolation, a decision journal, a per-ticket lock and an eval harness (`dgloop/eval/`). Source: `Degreed:.claude/loops/README.md`; `.claude/commands/dg-loop.md`.
- **Hosted Jira-triggered runs:** `.github/workflows/pod4-ai-build.yml`. A Jira label starts a run on a hosted runner. The run pauses at the brief gate, and a Jira reply or label resumes it. The Jira bridge is `dgloop/bridge/jira_bridge.py`. The agent identity (PD-136570) is undecided. Source: header of `pod4-ai-build.yml`; `docs/gate-policy.md`.
- **The verifier fails closed:** a test filter that matches no tests is red, and a brief with empty `tests[]` is red (`Degreed:.claude/loops/dgloop/recipes/dg_backend_change/README.md`).
- **Skills** (`Degreed:.claude/skills/`, 68 in all). For a factory, the key ones are:
  - Implement: `dg-backend-change`, `dg-mcp-tool`, `dg-servicebus-consumer`, `dg-rebac-implement`.
  - Ticket to PR: `dg-jira-to-pr` (ticket to reviewed draft PR with adversarial review rounds).
  - Investigate: `dg-jira-investigate`, `dg-jira-readiness`, `dg-integrations-investigate`, `dg-datadog`, `dg-db-query`.
  - Review: `dg-pr-review`, `dg-wip-review`, `dg-maestro-review`, `dg-rebac-review`, `dg-sdd-review`.
  - Format: `dg-format`, `dg-tsql-formatting`.
  - Test: `dg-pr-test` (at least 10 scenarios per change on the PR environment), `dg-agent-smoke`, `dg-ui-smoke` (Playwright with an LLM judge and a PDF report), `dg-agent-a11y`, the `cypress-*` skills, `sql-approval-tests`.
  - Review comments: `dg-pr-comment-fixer`.
  - Database: `database-deployment` and related skills.
  - There is also spec-kit (`.claude/commands/speckit.*`, `.specify/`) and three older `.claude-agents/*.md` test generators.
- **Outside the repo:** `review-prs-net` routes to `dg-pr-review` and `dg-maestro-review` (`review-skills:README.md`).

---

## 3. degreed-coach-builder (Maestro backend, Python)

### Stack and versions
- Python 3.12, FastAPI, Azure OpenAI ("GPT-5.1"), Redis as the primary data store and vector search, LiveKit (WebRTC voice), DataDog and AKS. Source: `degreed-coach-builder:CLAUDE.md` (the file header says "Last updated: 2026-05-26", so parts may lag). Google Gemini runs through AI Studio or Vertex AI, with a `GOOGLE_GENAI_USE_VERTEXAI` flag (same file § Vertex AI).
- Pins in `backend/requirements.txt`: `fastapi==0.133.1`, `pydantic==2.13.5`, `pydantic-settings==2.10.1`, `langgraph>=1.0.0,<2.0.0`, `langgraph-checkpoint-redis==0.4.1`, `langchain>=1.2.11`, `langchain-mcp-adapters==0.2.2`, `langchain-anthropic>=0.3.0`, `openai>=2.40.0`, `google-genai==2.13.0`, `livekit-agents==1.8.0` (also in `requirements-realtime.txt`), `redis==5.3.1`, `pytest==8.4.1`, `pytest-asyncio==1.0.0`.
- Inconsistent Python versions: `CLAUDE.md` says 3.12, `LOCAL_DEVELOPMENT_SETUP.md` says 3.11, and the LLM eval workflow uses 3.11 (`.github/workflows/pytest-llm-eval.yml`).

### Coding standards an agent must follow
- Every endpoint is `async def` with `@tracer.wrap(..., service="degreed-coach-builder", resource="maestro_experiences")`, Pydantic request models, and router registration in `backend/app/api/__init__.py`. Source: `degreed-coach-builder:CLAUDE.md` § New Endpoint.
- No `print()`. DataDog logging is billable, so log at decision points only. Keep docstrings short and comments minimal. Source: `CLAUDE.md` § Logging & Style.
- Settings live only in `core/settings.py` (pydantic-settings, Azure App Config with Key Vault). Never hardcode config. Use Redis, not SQL; "Don't create SQL migrations". All routes sit under the `/dgcb` root. Source: `CLAUDE.md` § Settings, § Common Gotchas.
- Tests: pytest with `asyncio_mode = auto`. Autouse conftest fixtures mock embeddings and Redis: "Do not re-mock these". Source: `CLAUDE.md` § Testing.
- No autoformatter. Pre-commit runs `detect-secrets`, `bandit`, `checkov`, `hadolint` and others (`.pre-commit-config.yaml`).

### Gates and verification
- Unit tests: `PYTHONPATH=backend pytest backend/app/tests/`. Imports break silently without `PYTHONPATH` (`CLAUDE.md` § Development Commands). In CI: `python -m pytest app/tests/ -q --timeout=60 -n 4`, job timeout 30 min (`.github/workflows/unit-tests.yml`).
- **LLM evals are a separate suite** in `backend/tests/pytest_llm_eval/` (188 files): DeepEval-style metrics (faithfulness, hallucination, bias, toxicity, relevancy), text and voice, multilingual, and a browser driven by Playwright. They need `--env`, a username and password, and an evaluation model (`backend/tests/pytest_llm_eval/CLAUDE.md`). In CI they run on manual dispatch, a daily cron against staging, or a `workflow_call` (45 min timeout; `pytest-llm-eval.yml`). PR CI is Docker build, deploy-dev, deploy-staging (manual approval), then the LLM eval on staging (`CLAUDE.md` § CI/CD; `.github/workflows/prcheck.yml`, environment `ai-staging`). Shipwright's playbook notes the eval "cannot judge a branch that is not deployed" (`shipwright:plugins/shipwright/playbooks/degreed-coach-builder.json` `llm_evals`).
- Other AI-specific gates: `promptfoo-redteam-pr.yml`, `promptfoo-redteam.yml`, `promptfoo-regression.yml`, `privacy-infosec-review.yml`, `pr-review-claude-ai.yml`, `openai-cost-report.yml` (`.github/workflows/`).
- **End to end is cross-repo.** The request path is Angular front end, then the .NET gateway, then the Python service. To test locally, a developer edits the .NET orchestrators (`trunk/Degreed.Common.Standard/Orchestrators/CoachOrchestrator.cs` and others) to point `_baseUrl` at the local FastAPI. Source: `degreed-coach-builder:LOCAL_DEVELOPMENT_SETUP.md` § Integration with .NET Service. PR deployments exist (`pr-N.dgcoachbuilder-api.degreed.dev`, as used by the `maestro-pr-backend-test` user skill). Voice needs LiveKit Cloud configuration (`LOCAL_DEVELOPMENT_SETUP.md` § LiveKit Cloud Setup).

### Its own agents and skills (reuse, do not duplicate)
- `cb-pr-review` (agents: general, python, security-privacy, tests, architect), `cb-wip-review`, `cb-add-env-var` (Helm values and workflows for each environment), `degreed-privacy-infosec-review` (GDPR, EU AI Act, AI Addendum; with scripts, tests and a CI job), `fix-vuln-ticket` (container CVE tickets), `maestro-voice-qa` (real-voice QA in English and Canadian French, scored against controls). Source: `degreed-coach-builder:.claude/skills/*/SKILL.md`.
- Outside the repo: `review-prs-be` with up to 12 `py-*` reviewer agents, which include a cross-repo `py-contract-checker` and an LLM fairness reviewer (`review-skills:README.md`). The `maestro-qa-plugin` also has API and UI feature and smoke testers.

---

## 4. degreed-assistant (learning assistant chatbot, Python)

### Stack and versions
- Python 3.12, FastAPI, Azure OpenAI ("GPT-5.1", 4o fallback), LangChain, Redis, WebSocket chat, DataDog and Kubernetes. Hexagonal layout: `api/` adapters, `genai/` domain, `storage/` ports. Source: `degreed-assistant:CLAUDE.md` ("Last updated: 2026-05-20").
- `backend/requirements.txt`: `fastapi>=0.141.1`, `langchain>=1.4.0`, `openai>=3.8.0`, `pydantic>=2.13.5`, `pydantic-ai==2.40.0`, `redis==8.1.0`, `pytest==9.1.1`. These versions differ from coach-builder's, so the two Python services cannot share one environment.

### Coding standards an agent must follow
- "MUST be `async def`". "ALWAYS use `@tracer.wrap()`" with `service="degreed-assistant"`. "NEVER use `print()`". Validate bodies with Pydantic. Never remove the `/dgassistant` root or `SkipHealthFilter`. Never change CORS without a security review. Do not re-mock `get_redis_client` or `ddtrace.tracer`. Source: `degreed-assistant:CLAUDE.md` § HOW, § Common Gotchas.
- Style: `ruff format backend/ tests/` and `ruff check backend/ tests/` before commit (`CLAUDE.md` § Development Commands).

### Gates and verification
- `pytest tests/` and coverage with `pytest --cov=backend tests/` (`CLAUDE.md`). Live-model evals are opt-in: `RUN_MODEL_EVALS=1 python -m pytest tests/evals` (`tests/evals/test_routing_live.py`, `test_presentation_tool_selection.py`; mapped in `shipwright:plugins/shipwright/playbooks/degreed-assistant.json`).
- PR CI is build-and-push, deploy, CodeQL, plus an AI PR review (`CLAUDE.md` § CI/CD; `.github/workflows/pr-check.yml`, `pr-review-claude-ai.yml`).
- End to end: the conftest `BASE_URL` points at a .NET PR environment (`https://pr46287.degreed.dev`; `CLAUDE.md` § Test environment). In the local stack the assistant is only an external URL layer, not a managed one (`shipwright:plugins/shipwright/playbooks/degreed-assistant.json` `local_env`).

### Its own agents and skills
- `da-add-env-var` and `fix-vuln-ticket` only (`degreed-assistant:.claude/skills/`). Review comes from `review-prs-be` outside the repo.

---

## 5. Ticket types seen in the files

- **Volume (non-merge commits on `origin/main` since 2026-08-18):** fe-workspace 2332 (subject types: 970 `fix:`, 567 `feat:`, 270 `refactor:`), Degreed 6174 (most subjects start with a `PD-` key), coach-builder 905 (361 `fix:`), assistant 257. Source: `git log origin/main` in each clone.
- **Cross-repo tickets:** of 1524 distinct ticket keys found in commit subjects in that window, 76 appear in more than one repo. The most common pairs are fe-workspace and Degreed (55) and Degreed and coach-builder (11). This undercounts, because many fe-workspace subjects carry no key. Source: same `git log`, grep for `PD|AIDATASCI|DV|AB|DEGASSIST-<n>`.
- **Prefixes:** PD (product engineering, most tickets), AB (architecture board), DV (DevOps) (`Degreed:CLAUDE.md` § Issue Tracking). AIDATASCI is used in coach-builder and in Shipwright runs.
- **Kinds named by the repos' own tooling:**
  - Ordinary backend changes and MCP tools: the dg-loop recipes.
  - Container CVE and vulnerability tickets: `fix-vuln-ticket` in both Python repos, and `fe-security-fix`.
  - Integrations bugs and features: the `dg-integrations-*` skills.
  - Database deployment: `database-deployment`.
  - Analytics events across the FE and .NET repos: the user-level `maestro-analytics-event` skill.
  - Prototypes: `proto`.
- **Shipwright's real runs:**
  - AIDATASCI-5195: front-end Maestro roleplay admin validation bug.
  - AIDATASCI-5086: two PRs, coach-builder #1764 and Degreed #58245.
  - PD-138018: a prompt and grant change that reopened a data leak.
  - PD-138398: a unit-test gate with pre-existing failures on main.
  - PD-132025, PD-137117, PD-138497 and PD-138652: more bug runs.
  - Sources: `shipwright:docs/bake-off.md`; `shipwright:TODO.md` Requests log; `shipwright:README.md` § Status.

---

## What our factory must handle

| # | Need or constraint | Evidence |
|---|---|---|
| 1 | **Multi-repo tickets with contract coupling.** A change can span the FE, the .NET gateway and Python. The Python service is reached only through the .NET orchestrators, so a backend contract change may need PRs in two or three repos, opened in order. | `degreed-coach-builder:LOCAL_DEVELOPMENT_SETUP.md` § Integration with .NET Service; `degreed-coach-builder:CLAUDE.md` § Cross-Repo Integration; 76 multi-repo keys in `git log`; AIDATASCI-5086 (`shipwright:docs/bake-off.md`) |
| 2 | **Front-end changes need real browser verification with authentication.** Credentials come from 1Password or the environment, never the chat. Sign-ins are per host. PR environments are `lxpfepr<N>`. | `fe-workspace:.claude/skills/browser-session/SKILL.md`; `Degreed:.claude/skills/_shared/pr-change-testing.md` § 1; `shipwright:TODO.md` (second sign-in on localhost:4301 stopped a run) |
| 3 | **LLM, prompt and agent changes need real-model evals, repeated runs and red-team checks.** These suites mostly need a deployed environment and secrets. One run proves nothing (`repeat: 3`). Measure on main before editing a prompt. | `degreed-coach-builder:backend/tests/pytest_llm_eval/CLAUDE.md`; `.github/workflows/pytest-llm-eval.yml`, `promptfoo-*.yml`; `Degreed:.github/workflows/agent-evals.yml`; `degreed-assistant:tests/evals/test_routing_live.py`; `Degreed:.claude/skills/_shared/pr-change-testing.md` § 3; PD-138018 in `shipwright:TODO.md` |
| 4 | **Strict, repo-specific standards** that a generic agent gets wrong: WCAG 2.2 AA with no a11y lint suppressions, i18n defaults and braces, Simplified Technical English, Apollo first, `data-dgat` contract, "no standalone/OnPush", SQL as source of truth, CPM, `@tracer.wrap`, no `print()`. | `fe-workspace:CLAUDE.md`; `fe-workspace:kb/repo-instructions/standards/{a11y,i18n,design,quality}.md`; `Degreed:CLAUDE.md`; `degreed-coach-builder:CLAUDE.md`; `degreed-assistant:CLAUDE.md` |
| 5 | **The repo's delegation model must be followed.** fe-workspace requires sub-agents (`angular-expert`, `apollo-expert`) and a Tier 1 ingestion step. Built-in sub-agents must be given the KB pointers in their prompt. | `fe-workspace:kb/repo-instructions/lifecycle.md` |
| 6 | **Heavy, expensive gates that need exact commands:** targeted Jest with the right config ("No tests found" is a failure), lint per project, one affected build at the end, the .NET Mac solution filter, Windows-only `dg.ps1` tasks, the stop-hook build budget, and per-file pytest with `PYTHONPATH`. | `fe-workspace:kb/repo-instructions/{lifecycle,project-commands}.md`; `Degreed:CLAUDE.md`; `Degreed:.claude/hooks/stop_build.py`; `degreed-coach-builder:CLAUDE.md` |
| 7 | **Pre-existing red tests on main** must not block a correct fix. They must also not hide a new failure. | PD-138398 in `shipwright:TODO.md` (baseline-aware gates, pytest only) |
| 8 | **The local full stack is costly and needs credentials:** dotnet 8, pwsh, Docker, Node 26.1.0, `az login`, a GitHub PAT with SSO, and Azure OpenAI keys. About 341 s to start. The shared dev DB is the only well-seeded option. Voice needs LiveKit. | `shipwright:docs/local-stack-setup.md`; `Degreed:docs/local-development-setup.md`; AIDATASCI-5086 audit (token expired, stack never started) in `shipwright:TODO.md` |
| 9 | **Human gates that are enforced, not habits:** draft PRs only, no merge, no self-approval, bot approvals do not count, and ask-class areas (auth, schema, prompts, deploy). Agent identity is still undecided. | `Degreed:docs/gate-policy.md`; `.github/workflows/pod4-ai-build.yml` (PD-136570) |
| 10 | **Reuse each repo's own review and test skills from main,** not copies: `fe-review`, `dg-pr-review`, `dg-maestro-review`, `cb-pr-review`, `dg-pr-test`, `dg-ui-smoke`, `dgx-test-runner`, `browser-verify`, and the `review-prs*` family. | §§ 1–4 above; `shipwright:docs/design.md` principle 1 |
| 11 | **An in-house factory already exists (dg-loop)** for .NET backend tickets, with resume, integrity and eval features. It has no Angular recipe. Our factory must coexist with it, reuse it or be compared with it. | `Degreed:.claude/loops/README.md`; `shipwright:docs/bake-off.md` |
| 12 | **Long runs need resume and no silent stops.** dg-loop takes hours. Shipwright runs ended mid-task and could not recover after an API error. | `Degreed:.claude/loops/README.md` (1.7–5.7 h); `shipwright:TODO.md` (PD-137117, "stops on an API error") |
| 13 | **Privacy, security and secrets:** never log sensitive data, DataDog cost, detect-secrets and bandit at pre-commit, a privacy and infosec review for AI changes, and container CVE tickets. | `Degreed:CLAUDE.md` § Logging; `degreed-coach-builder:.pre-commit-config.yaml`; `.claude/skills/degreed-privacy-infosec-review/`; `fix-vuln-ticket` |
| 14 | **Instruction drift:** some instruction files are stale (Copilot file says Angular 19; CLAUDE.md dates in May; Python 3.11 vs 3.12). The factory must treat code and the live standards as authoritative and say when the docs disagree. | `fe-workspace:.github/copilot-instructions.md`; `degreed-coach-builder:CLAUDE.md`; `degreed-coach-builder:LOCAL_DEVELOPMENT_SETUP.md` |
| 15 | **Each repo's PR template and title pattern must be followed.** | `.github/PULL_REQUEST_TEMPLATE.md` in all four repos; `pr-title-checker.yml`; AIDATASCI-5195 (PR did not follow the template) in `shipwright:TODO.md` |
| 16 | **Cost control:** a one-file fix used 8 subagents and $6.12. The word "Production" in a ticket made a 10-line fix high-risk (about $8). | `shipwright:TODO.md` (AIDATASCI-5195 and AIDATASCI-5116 rows); `fe-workspace:.claude/settings.json` (model guidance announcement) |

---

## Shipwright today

### Structure
- A Claude Code plugin (version 0.14.14) that takes a Jira bug, story or epic to a reviewed draft PR across `fe-workspace`, `Degreed`, `degreed-coach-builder` and `degreed-assistant`. It "builds on Claude Code and the repos' own skills and agents; it does not replace them." Source: `shipwright:README.md`.
- **Skills** (`plugins/shipwright/skills/`):
  - Entry: `ship`.
  - Workflows: `bug` (one guided checklist) and `feature`.
  - Steps: `triage` (how-to for bug items 1–8), `claim-verify`, `surface-map`, `plan`, `implement`, `drift-check`, `blast-radius`, `local-verify`, `browser-verify`, `figma-verify`, `pr-review`, `investigate`, `learn`, `setup`.
- **Agents** (`plugins/shipwright/agents/`):
  - Orchestrator: `chief`.
  - Workers: `implementer`, `test-author`, `angular-nx-expert`, `dotnet-expert`, `fastapi-expert`, `llm-expert`.
  - Checkers: `independent-reviewer`, `interrogator`, `plan-reviewer`, `acceptance-verifier`, `api-verifier`, `design-verifier`, `ux-critic`, `reproducer`.
  - Mapper: `repo-mapper`.
  - The stack experts are fallbacks when the repo has no agent of its own (agent descriptions).
- **Code and state** (`plugins/shipwright/scripts/`, CLI `bin/shipwright`): task state under `~/.shipwright/tasks/KEY/`, an append-only scratchpad, `integrity.py` (weakened tests), `redact.py` (ticket text), `resolve.py`, `worktree.py`, `guard.py` and `scope.py` hooks, `finish_gate.py` (Stop hook), `resume.py`, and a bundled `tools/local-stack`. Source: `shipwright:docs/design.md` § Parts.
- **Bug checklist** (`plugins/shipwright/checklists/bug.json`), 15 items, each closed only on evidence the CLI checks (a cite of `PATH:LINE` plus a quote, a run with a command and its exit and symptom, a pushed commit, a draft PR):
  1. Read the ticket
  2. Expected and actual
  3. A command that goes red
  4. Minimise the repro
  5. The code on the path
  6. What changed and what was recorded
  7. Ranked hypotheses
  8. Cause rechecked in a fresh context
  9. Worktree from the latest main
  10. Red test at a correct seam
  11. Fix
  12. Gates and no debug code
  13. Two-axis review
  14. Draft PR on the reviewed commit
  15. Handoff

  Items after the fix reopen when the code changes. A `confirm.json` checklist handles tickets that are already fixed.
- **Playbooks per repo** (`plugins/shipwright/playbooks/*.json`) hold the gates (with source line citations into each repo), `llm_evals`, `experts`, `local_env`, `ask_classes`, `browser_verify` and `ui_paths` (fe-workspace only).
- **Principles:** reuse the repo's skills, "resolve, don't ask" (only ask-class decisions go to the person), read main through git and build in a worktree from the latest main, verify for real and record `unverified`, block irreversible actions with a hook, no dependencies outside Degreed's repos, and the repo's experts write the code. Source: `shipwright:docs/design.md` § Principles.
- **Safety:** it never merges, deploys, marks a PR ready or writes to Jira, Confluence or Slack. The guard hook "is a convenience, not a security boundary." Source: `shipwright:README.md` § Safety.

### Status and what is proven
- Items 1 to 15 ran end to end to a draft PR on PD-138497 (2026-11-18). PD-138652 reached a draft PR. Behaviour evals passed 4 of 4 (`evals/`, about 4 min and $1). **No eval covers items 9 to 15.** Not built: cross-repo verification on the combined stack, parallel delivery, and Jira child tickets for an epic. Source: `shipwright:README.md` § Status.
- `docs/design.md` § "Not built or not proven" says the feature workflow has not run on a real ticket, no one but the authors has used it, there is no measured comparison with plain Claude, and there is no test of whether Claude follows the skill text.

### Recorded pain points

**Stops and recovery**
- The run ended its turn by itself. The chief announced a review and ended the turn without starting it, because the Stop hook could not see a task run from a worktree. This is fixed for tasks that have a snapshot; the triage phase is still open (PD-137117, `shipwright:TODO.md`).
- An API error killed a run. `shipwright resume` now finds unfinished work, but "nothing can wake a dead session by itself", and the fix was never tried through a real API error (`shipwright:TODO.md`).
- Too many stops for the person: per-host sign-ins, turn-ending status messages, and asking questions mid-run. The target is "zero after triage" (`shipwright:TODO.md`, the AIDATASCI-5116 row).

**Scope and measurement**
- On PD-138018 the run patched an existing broad PR. It designed a prompt and grant change from reading the code, and only then replayed on main, where the case already passed 15/15. New rules: measure on main first; grant text is an ask-class decision (`shipwright:TODO.md`).

**Gates**
- Tests already red on main blocked the PR gate. Baseline-aware gates now exist, for pytest only (PD-138398, `shipwright:TODO.md`).

**Local stack and verification**
- The local stack never started on AIDATASCI-5086 (expired GitHub token). The run then stopped for a person twice. Triage read from a checkout copy against the rules. No handoff was written. A worktree failed on a stale ref lock in the person's clone (`shipwright:TODO.md`). The `stack up` flow was tested only against a fake tool from Shipwright itself. A manual `stack.py up` on main was verified on 2026-11-05 without login, chat or voice (`shipwright:TODO.md` "Planned, not built"; `shipwright:docs/local-stack-setup.md`).

**Cost and process**
- A one-file fix used 8 subagents and $6.12, and the claim recheck was skipped. The PR did not follow the repo template. The plugin could not run the browser test by itself (AIDATASCI-5195, `shipwright:TODO.md`).
- An audit found about 20 contradictions between the `ship`, `chief`, `bug`, `feature`, `plan` and `triage` skills and the hooks. The plan is one machine-readable process definition and a lint test (`shipwright:TODO.md`, "any plans to improve" row).
- Briefs named the repo's skills but not the repo's agents (`angular-expert`, `apollo-expert`, `browser-verify`) or the `kb/repo-instructions/standards/*.md` files. The implementer and test-author never read them (`shipwright:TODO.md`, AIDATASCI-5116 row).

**Evidence (proposed, not built; `shipwright:docs/quality-evidence-todo.md` Q1–Q10)**
- Gate and review results are not tied to the code they checked. A pass followed by an edit can still look current. A missing or interrupted review could be recorded as done.
- The plan: an evidence contract, a worktree fingerprint, stale detection, PR reporting, and a frozen evaluation set with interruption cases.
- Task state stays agent-writable, so this would detect drift, not tampering.

**External comparison and bake-off**
- `docs/research/github-factories-2026-11-14.md` compared six factories: Open Software Factory, Zeroshot, Lvvphole/Software-Factory, watt-mind/factory, Symphony and SWE-AF, plus HAR. Its priorities: a validation record tied to the staged or committed tree, a manual resume and reconciliation contract (partial output, partial edits, an already-created PR), behaviour evals from known failures, and an external supervisor only if unattended recovery becomes a requirement ("compare the existing `dg-loop` first").
- `docs/bake-off.md` defines a protocol, **not yet run**, to compare Shipwright and dg-loop on 5 to 8 tickets with known fixes, using blind review of the diffs. It is blocked on a ticket list, the SDK 8 PATH setup, `NODE_AUTH_TOKEN`, Pod 4's input, reviewers and a budget.

**Still to do, from `shipwright:TODO.md` "Older open items"**
- Real scored runs with a real approver: a Figma UI change, a .NET change, and a real PR.
- An always-on host with scoped tokens and a per-run sandbox.
- Playbook review by each repo's owners.
- UI detection beyond fe-workspace.
