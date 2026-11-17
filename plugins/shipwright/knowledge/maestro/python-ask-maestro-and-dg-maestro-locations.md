---
title: Ask Maestro lives in coach-builder, degreed-assistant hosts dg-maestro
sources: degreed-coach-builder:backend/app/api/__init__.py, degreed-coach-builder:backend/ask_maestro/api/v1/orchestrator.py, degreed-assistant:backend/application.py, degreed-assistant:backend/dg_maestro/main.py
updated: 2026-11-17
---
The Ask Maestro LangGraph supervisor/agent service is a package inside degreed-coach-builder (`backend/ask_maestro`), mounted under `/ask-maestro` and exposing connect, message, stream, resume and cancel routes per thread. degreed-assistant hosts the newer "dg-maestro" agent chat (pydantic-ai agent with MCP tools) under `/dg-maestro` and `/dg-maestro/v1`, reached through the .NET DgMaestroController proxy, next to its legacy quick-action `/connect` and `/chat` routes. Check which repo a ticket's endpoint path belongs to before editing.
> "api_router.include_router(ask_maestro_orchestrator_router, prefix="/ask-maestro", tags=["Ask Maestro"])" - degreed-coach-builder:backend/app/api/__init__.py
> "@router.get("/stream/{thread_id}")" - degreed-coach-builder:backend/ask_maestro/api/v1/orchestrator.py
> "app.include_router(_dgm_router, prefix="/dg-maestro")" - degreed-assistant:backend/application.py
> "@app.post("/connect")" - degreed-assistant:backend/application.py
