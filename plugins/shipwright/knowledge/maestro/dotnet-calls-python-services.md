---
title: How .NET calls coach-builder and degreed-assistant
sources: Degreed:trunk/Degreed.Common.Standard/Constants/CoachAIBackendRoutes.cs, Degreed:trunk/Degreed.Common.Standard/Helpers/InternalApiKeyHandler.cs, Degreed:trunk/Degreed.Common.Standard/Orchestrators/CoachOrchestrator.cs, Degreed:trunk/Degreed.Web.vNext/DgMaestro/DgMaestroOrchestrator.cs, Degreed:trunk/Degreed.Common.Standard/Orchestrators/DegreedAssistantOrchestrator.cs
updated: 2026-11-17
---
There is no typed client class: orchestrators use named HttpClients from IHttpClientFactory. Coach-builder uses client "CoachAIBackend", base URL setting DGAICoachBackendURL, paths under /dgcb. degreed-assistant uses clients "DegreedAssistant" and "DgMaestro", base URL setting DGAssistantURL (a bare host), paths under /dgassistant. Every request gets an X-Internal-Key header from the MaestroInternalApiKey setting. Identity: coach-builder streams get X-Cookie, X-Host and X-UserProfileKey headers; dg-maestro gets X-Maestro-User-Id and X-Maestro-Org-Id. Language is not a header: it travels in the request body (a Language object on the connect/register request, overlaid with the learner language) for coach-builder, and as a LanguageContext on the assistant connect model.
> "public const string ConfigKey = "DGAICoachBackendURL";" - Degreed:trunk/Degreed.Common.Standard/Constants/CoachAIBackendRoutes.cs
> "public const string ConfigKey = "DGAssistantURL";" - Degreed:trunk/Degreed.Common.Standard/Constants/CoachAIBackendRoutes.cs
> "private const string HeaderName = "X-Internal-Key";" - Degreed:trunk/Degreed.Common.Standard/Helpers/InternalApiKeyHandler.cs
> "{ "X-UserProfileKey", userProfileKey.ToString() }" - Degreed:trunk/Degreed.Common.Standard/Orchestrators/CoachOrchestrator.cs
