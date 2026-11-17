---
title: Learner experience controllers and orchestrators
sources: Degreed:trunk/Degreed.Web.vNext/Controllers/Api/CoachController.cs, Degreed:trunk/Degreed.Web.vNext/Controllers/Api/RoleplayController.cs, Degreed:trunk/Degreed.Web.vNext/Controllers/Api/SkillCheckInController.cs, Degreed:trunk/Degreed.Web.vNext/Controllers/Api/QuizController.cs, Degreed:trunk/Degreed.Web.vNext/Controllers/Api/GuidedConversationController.cs
updated: 2026-11-17
---
Each Maestro learner experience has its own web controller under trunk/Degreed.Web.vNext/Controllers/Api (route api/[controller]) and its own orchestrator in trunk/Degreed.Common.Standard/Orchestrators (CoachOrchestrator, RoleplayOrchestrator, SkillCheckInOrchestrator, QuizOrchestrator, GuidedConversationOrchestrator). Mobile variants live in Controllers/Api/Mobile with the same names. MaestroController and MaestroStudioController (route api/maestro) sit across several experiences for browsing and authoring, so check them as well as the per-experience controller before changing shared behaviour.
> "public class RoleplayController : ControllerBase" - Degreed:trunk/Degreed.Web.vNext/Controllers/Api/RoleplayController.cs
> "private readonly ISkillCheckInOrchestrator _skillCheckInOrchestrator;" - Degreed:trunk/Degreed.Web.vNext/Controllers/Api/SkillCheckInController.cs
> "private readonly IQuizOrchestrator _quizOrchestrator;" - Degreed:trunk/Degreed.Web.vNext/Controllers/Api/QuizController.cs
> "private readonly IGuidedConversationOrchestrator _guidedConversationOrchestrator;" - Degreed:trunk/Degreed.Web.vNext/Controllers/Api/GuidedConversationController.cs
