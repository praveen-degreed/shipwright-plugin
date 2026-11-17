---
title: Maestro experiences call the .NET /api via COACH_API constants
sources: fe-workspace:apps/lxp/src/app/degreed-coach/shared/constants.ts
updated: 2026-11-17
---
All learner and admin Maestro experiences (coach, roleplay, guided conversation, skill check-in, Ask Maestro) take their URLs from the COACH_API object in apps/lxp/src/app/degreed-coach/shared/constants.ts. The frontend only calls same-origin Degreed paths (/api/... for SSE, other paths through the HTTP client); fe-workspace has no URL to a Python service: .NET calls coach-builder and degreed-assistant on the browser's behalf (see `maestro/dotnet-calls-python-services.md`). If a ticket needs a new endpoint, add the constant here and mind the .NET contract.
> "ROLEPLAY_TEXT_CHAT: '/api/roleplay/Chat/'," - fe-workspace:apps/lxp/src/app/degreed-coach/shared/constants.ts
> "ASK_MAESTRO_CHAT: '/api/askmaestro/orchestrator/stream/'," - fe-workspace:apps/lxp/src/app/degreed-coach/shared/constants.ts
> "GUIDED_CONVERSATION_LEARNER_CHAT: '/api/guidedconversation/Chat/'," - fe-workspace:apps/lxp/src/app/degreed-coach/shared/constants.ts
> "SKILL_CHECK_IN_CHAT: '/api/skillcheckin/chat/'," - fe-workspace:apps/lxp/src/app/degreed-coach/shared/constants.ts
