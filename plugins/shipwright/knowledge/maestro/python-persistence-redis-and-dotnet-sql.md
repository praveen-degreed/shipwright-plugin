---
title: Python keeps state in Redis and writes SQL aicoach rows only via .NET
sources: degreed-coach-builder:backend/app/db/redis_checkpoint_saver.py, degreed-coach-builder:backend/app/agents/roleplay/agent.py, degreed-coach-builder:backend/app/dg_component/api_service/endpoint_registry.py, degreed-assistant:backend/dg_maestro/storage.py
updated: 2026-11-17
---
Session state, chat history and LangGraph checkpoints live in Redis (`ckpt:*` keys with a 24-hour TTL via `RedisCheckpointSaver`; Ask Maestro builds its checkpointer on Redis too). The SQL tables such as `aicoach.ConversationMessages` are written by .NET: Python calls .NET endpoints listed in `endpoint_registry.py` (for example save-chat-message) rather than touching SQL. degreed-assistant dg-maestro likewise persists conversations through the monolith's mcp-bridge API (`DotnetConversationStore`). SQLAlchemy is listed in `backend/requirements.txt`, but no module under `backend/` imports it (checked 2026-11-17). A ticket that adds a stored field therefore needs a .NET change too.
> "ckpt:{thread_id}:{ns}:{checkpoint_id}" - degreed-coach-builder:backend/app/db/redis_checkpoint_saver.py
> """"Write this turn to ``aicoach.ConversationMessages`` via .NET." - degreed-coach-builder:backend/app/agents/roleplay/agent.py
> "web_path="/api/maestro/agent/{session_id}/save-chat-message"," - degreed-coach-builder:backend/app/dg_component/api_service/endpoint_registry.py
> "implementation is ``conversation_store.DotnetConversationStore`` (the" - degreed-assistant:backend/dg_maestro/storage.py
