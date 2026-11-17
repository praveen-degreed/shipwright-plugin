---
title: A coach text turn is a POST connect followed by an SSE GET stream
sources: degreed-coach-builder:backend/app/api/sse.py, degreed-coach-builder:backend/app/agents/router.py, degreed-assistant:backend/dg_maestro/main.py
updated: 2026-11-17
---
For coach text chat the .NET backend first POSTs the turn to `/llm-text-connect/{session_id}` (under `/dgcb/api/sse`), then opens `GET /llm-text-sse/{sessionId}` and relays the stream. The stream is an `EventSourceResponse` of JSON messages that ends only when a message has `is_final` true, so every code path must emit a final message or the stream hangs. The agent experiences repeat the pattern on `/agent/connect/{session_id}` and `/agent/chat/{session_id}`. In degreed-assistant the dg-maestro `POST /chat` streams the Vercel AI protocol over SSE instead.
> "@router.post("/llm-text-connect/{session_id}")" - degreed-coach-builder:backend/app/api/sse.py
> "@router.get("/llm-text-sse/{sessionId}")" - degreed-coach-builder:backend/app/api/sse.py
> "without one the stream hangs indefinitely." - degreed-coach-builder:backend/app/api/sse.py
> """"Stream a Maestro chat turn via the Vercel AI protocol over SSE." - degreed-assistant:backend/dg_maestro/main.py
