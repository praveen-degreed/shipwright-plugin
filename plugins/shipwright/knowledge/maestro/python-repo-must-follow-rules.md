---
title: CLAUDE.md rules - PYTHONPATH, async endpoints, tracer.wrap
sources: degreed-coach-builder:CLAUDE.md, degreed-assistant:CLAUDE.md
updated: 2026-11-17
---
Both repos require every endpoint to be `async def` and wrapped in `@tracer.wrap()` with a fixed DataDog service name (`degreed-coach-builder` with resource `maestro_experiences`, or `degreed-assistant`). coach-builder commands need `PYTHONPATH=backend` or imports break silently, and new routers are registered in `backend/app/api/__init__.py`. Neither repo allows `print()`; use the repo logger.
> "All commands require `PYTHONPATH=backend`" - degreed-coach-builder:CLAUDE.md
> "- All endpoints must be `async def`" - degreed-coach-builder:CLAUDE.md
> "resource is `"maestro_experiences"`)" - degreed-coach-builder:CLAUDE.md
> "- ALWAYS use `@tracer.wrap()` for DataDog (service is always `"degreed-assistant"`)" - degreed-assistant:CLAUDE.md
