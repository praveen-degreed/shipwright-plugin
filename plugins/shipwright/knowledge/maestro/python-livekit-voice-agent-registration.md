---
title: Voice calls are registered via /realtime and handled by a LiveKit AgentServer
sources: degreed-coach-builder:backend/app/api/realtime.py, degreed-coach-builder:backend/app/realtime.py
updated: 2026-11-17
---
.NET registers a voice call by POSTing to a `/realtime/register-*-call` endpoint (coach, roleplay, guided conversation, skill check-in). The endpoint builds a LiveKit access token whose room config carries a `RoomAgentDispatch` with the session id, and returns the token and socket URL. The worker in `backend/app/realtime.py` is a LiveKit `AgentServer` whose `rtc_session` entrypoint is named by `LIVEKIT_AGENT_NAME` (or the `_CLOUD` variant); voice code lives under `backend/app/realtime/`.
> "@router.post("/register-coach-call", tags=["Realtime"])" - degreed-coach-builder:backend/app/api/realtime.py
> "api.RoomAgentDispatch(" - degreed-coach-builder:backend/app/api/realtime.py
> "server = AgentServer(" - degreed-coach-builder:backend/app/realtime.py
> "@server.rtc_session(agent_name=_agent_name)" - degreed-coach-builder:backend/app/realtime.py
