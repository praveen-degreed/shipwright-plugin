---
title: Text chat streams over EventSource SSE, voice over LiveKit
sources: fe-workspace:apps/lxp/src/app/degreed-coach/services/coach-chat.service.ts, fe-workspace:apps/lxp/src/app/degreed-coach/services/openai-realtime.service.ts, fe-workspace:apps/lxp/src/app/degreed-coach/shared/constants.ts
updated: 2026-11-17
---
Text chat in coach, roleplay, guided conversation and skill check-in goes through CoachChatService: a POST connect call, then a GET on the chat URL opened as an EventSource (SSE). Voice uses LiveKit: a register-call endpoint returns credentials and OpenAIRealtimeService joins the room with livekit-client (optional E2EE). Ask Maestro has its own AskMaestroChatService, also EventSource.
> "this.eventSource = new EventSource(url);" - fe-workspace:apps/lxp/src/app/degreed-coach/services/coach-chat.service.ts
> "REGISTER_CALL: '/coach/registercall'," - fe-workspace:apps/lxp/src/app/degreed-coach/shared/constants.ts
> "} from 'livekit-client';" - fe-workspace:apps/lxp/src/app/degreed-coach/services/openai-realtime.service.ts
> "this.eventSource = new EventSource(" - fe-workspace:apps/lxp/src/app/ask-maestro/shared/services/ask-maestro-chat.service.ts
