---
title: The LLM provider is resolved per org and modality in app/ai/resolver.py
sources: degreed-coach-builder:backend/app/ai/resolver.py, degreed-coach-builder:backend/app/ai/providers/factory.py, degreed-assistant:backend/dg_maestro/main.py
updated: 2026-11-17
---
coach-builder routes every model call through the `app.ai` package; the org's provider family from .NET (AzureOpenAI or Gemini) is expanded to a concrete provider per modality (text, embedding, voice). Azure-family orgs use Azure OpenAI for text but OpenAI directly for realtime voice; Gemini orgs use Vertex. Direct SDK construction outside `app/ai` is banned by a CI lint, so do not call a model SDK from feature code. degreed-assistant dg-maestro instead builds a pydantic-ai model in `_build_model` (Azure OpenAI unless the `MAESTRO_MODEL` env var is set).
> """"Resolve an organization to a concrete provider, per modality." - degreed-coach-builder:backend/app/ai/resolver.py
> "PROVIDER_AZURE = "azure_openai"" - degreed-coach-builder:backend/app/ai/providers/factory.py
> "This module is the **only** place in the service permitted to import a model" - degreed-coach-builder:backend/app/ai/providers/factory.py
> "def _build_model() -> Any:" - degreed-assistant:backend/dg_maestro/main.py
