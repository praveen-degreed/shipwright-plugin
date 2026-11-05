---
name: python-build
description: Build or change Python/FastAPI code in degreed-coach-builder or degreed-assistant: load the repo's cited rules, implement with its conventions, check contracts with the .NET and frontend callers, and verify. Use for any change in those two repos after the plan is approved.
---

# Python build (degreed-coach-builder, degreed-assistant)

1. **Load the standards:** `shipwright playbook show --dir <worktree>`, the repo CLAUDE.md, the approved plan, the surface map and the knowledge pack. Run everything with `PYTHONPATH=backend` (coach-builder: imports break silently without it).
2. **Rules** (cited; `shipwright conform` checks the mechanical ones): every endpoint is `async def` and carries `@tracer.wrap(...)` (coach-builder: `service="degreed-coach-builder"`; assistant: `service="degreed-assistant"`);
   validate input with a Pydantic model; never `print()` (use `log_info/log_error/log_debug/log_warn` from the logger helpers); configuration through settings or environment, never hardcoded, secrets as `SecretStr` where the repo does;
   do not call blocking code in `async def` without `asyncio.to_thread`; Redis only through the repo's client modules; explicit timeouts and bounded retries on every external call.
3. **Contracts:** coach-builder routes live under `/dgcb/api/...` and are called by the .NET backend and the frontend; assistant keeps the `/dgassistant` root path. Keep Pydantic models compatible with the sender (aliases for PascalCase) and check both ends with a cross-repo
   citation (`surface-map` and the knowledge pack's `cross_repo`). Never remove `SkipHealthFilter`. In assistant, do not touch CORS without security review.
4. **Layering (assistant):** hexagonal: `api/` adapters, `genai/` domain, `storage/` ports, FastAPI `Depends` injection. New env vars follow the repo's `da-add-env-var` or `cb-add-env-var` skill.
5. **Prompts (coach-builder):** an instruction or prompt edit needs LLM-eval coverage and a blast-radius check on shared prompts (`shipwright:blast-radius`). LLM evals call a live model and cost money: run them only when asked.
6. **Tests:** `test-author` adds tests under the repo's test folder (coach-builder `backend/app/tests/`, assistant `tests/test_*.py`) and relies on the auto-use conftest fixtures instead of re-mocking Redis or ddtrace. Assistant: `ruff format` and `ruff check` per CLAUDE.md (CI does not run them).
7. **Review and proof:** `cb-pr-review` or `cb-wip-review` (coach-builder) print-only; `api-verifier` for each criterion against a local run or staging.
