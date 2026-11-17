---
title: coach-builder serves each learner experience through its own router
sources: degreed-coach-builder:backend/app/api/__init__.py, degreed-coach-builder:backend/app/agents/router.py, degreed-coach-builder:backend/app/agents/agent_registry.py
updated: 2026-11-17
---
degreed-coach-builder is the Python backend for the Maestro learner experiences and Maestro Studio authoring. Plain coach (conversation) chat is served by `backend/app/api/sse.py`; forms/quiz, roleplay text and the other agent types are looked up by `experienceType` through the agent registry and `backend/app/agents/router.py`. Guided conversation and skill check-in also have their own session routers (`guided_conversation_session.py`, `skill_checkin_session.py`), and Studio authoring uses the coach_builder and quiz_builder routers. New routers must be registered in `backend/app/api/__init__.py`.
> "api_router.include_router(sse_router, prefix="/sse", tags=["SSE"])" - degreed-coach-builder:backend/app/api/__init__.py
> "api_router.include_router(guided_conversation_session_router, prefix="/guided_conversation", tags=["Guided Conversation"])" - degreed-coach-builder:backend/app/api/__init__.py
> "register_agent(FormsAgent())" - degreed-coach-builder:backend/app/agents/agent_registry.py
> "@router.post("/fill-coach-fields", tags=["Coach Builder"])" - degreed-coach-builder:backend/app/api/fill_coach_fields.py
