---
title: Guardrails, prompt strategies and the eval suites that prove a change
sources: degreed-coach-builder:backend/app/services/guardrails/definitions.py, degreed-coach-builder:backend/app/api/v1/prepare_guardrails.py, degreed-coach-builder:CLAUDE.md, degreed-assistant:tests/evals/test_presentation_tool_selection.py
updated: 2026-11-17
---
Guardrail text for roleplay and coach lives in `backend/app/services/guardrails/definitions.py` (system guardrails are non-overridable, platform ones overridable); `GuardrailsAnalyzer` checks admin metadata for conflicts, exposed to Studio as `/{experience_type}/prepare-guardrails`. Prompts are built under `backend/app/llm/prompt_strategies/` (coach, roleplay, guided conversation, skill check-in components); degreed-assistant dg-maestro uses `backend/dg_maestro/system_prompt.md`. Prompt changes are proved with the coach-builder LLM eval suite (`backend/tests/pytest_llm_eval`, `-m smoke`, also a CI workflow) or, in degreed-assistant, the opt-in `tests/evals`.
> "ROLEPLAY_GUARDRAILS = {" - degreed-coach-builder:backend/app/services/guardrails/definitions.py
> ""/{experience_type}/prepare-guardrails"," - degreed-coach-builder:backend/app/api/v1/prepare_guardrails.py
> "cd backend/tests/pytest_llm_eval && pytest -m smoke" - degreed-coach-builder:CLAUDE.md
> "RUN_MODEL_EVALS=1 python -m pytest tests/evals/ -v" - degreed-assistant:tests/evals/test_presentation_tool_selection.py
