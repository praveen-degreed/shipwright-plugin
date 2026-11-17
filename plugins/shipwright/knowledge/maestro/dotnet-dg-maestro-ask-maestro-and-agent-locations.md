---
title: Where Ask Maestro, dg-maestro and agent code lives
sources: Degreed:trunk/Degreed.Web.vNext/Controllers/Api/DgMaestroController.cs, Degreed:trunk/Degreed.Web.vNext/Controllers/Api/AskMaestroController.cs, Degreed:trunk/Degreed.Web.vNext/Controllers/Api/MaestroAgentController.cs, Degreed:trunk/Degreed.Web.vNext/Mcp/Controllers/MaestroConversationBridgeController.cs
updated: 2026-11-17
---
The dg-maestro chat (the agent-style Maestro) is served by DgMaestroController at api/dg-maestro, which proxies to the Python degreed-assistant through DgMaestroOrchestrator in trunk/Degreed.Web.vNext/DgMaestro. Its conversation storage is exposed through IMaestroConversationOrchestrator, also used by MaestroConversationBridgeController for the MCP bridge. Ask Maestro is AskMaestroController (api/AskMaestro) with AskMaestroOrchestrator, and MaestroAgentController (api/maestro/agent) uses MaestroAgentOrchestrator toward coach-builder. The in-house .NET agent runtime is the separate projects trunk/Degreed.Agents and trunk/Degreed.AgentService (for example the MaestroCoachAuthorAgent family under Degreed.AgentService/Agents).
> "[Route("api/dg-maestro")]" - Degreed:trunk/Degreed.Web.vNext/Controllers/Api/DgMaestroController.cs
> "private readonly IMaestroConversationOrchestrator _conversations;" - Degreed:trunk/Degreed.Web.vNext/Controllers/Api/DgMaestroController.cs
> "[Route("api/maestro/agent")]" - Degreed:trunk/Degreed.Web.vNext/Controllers/Api/MaestroAgentController.cs
> "private readonly IAskMaestroOrchestrator _askMaestroOrchestrator;" - Degreed:trunk/Degreed.Web.vNext/Controllers/Api/AskMaestroController.cs
