---
title: Two Maestro conversation stores (aicoach and agents)
sources: Degreed:trunk/Degreed.Data.Standard/Contexts/AgentConversationContext.cs, Degreed:trunk/Degreed.Data.Standard/Services/AgentConversationDataService.cs, Degreed:trunk/Degreed.Data.Standard/Services/CoachDataService.cs, Degreed:trunk/Degreed.Web.vNext/Controllers/Api/CoachController.cs, Degreed:trunk/Degreed.SqlDb/aicoach/Tables/Conversations.sql
updated: 2026-11-17
---
Coach, roleplay, skill check-in, quiz and guided-conversation chats are stored in aicoach.Conversations and aicoach.ConversationMessages (EF CoachContext, written by CoachDataService.CreateConversationAsync and CreateMessageAsync via the Conversations/Create and Messages/Create endpoints on CoachController and GuidedConversationController). The dg-maestro chat is stored in agents.Conversations, ConversationRuns, ConversationMessages and ConversationToolCalls (AgentConversationContext). Those writes go through the agents.ConversationRuns_Begin and ConversationRuns_Complete procedures in AgentConversationDataService, not EF inserts. Which Python caller hits the aicoach create endpoints was not confirmed from this repo.
> "[aicoach].[Conversations](" - Degreed:trunk/Degreed.SqlDb/aicoach/Tables/Conversations.sql
> "await _coachContext.Conversations.AddAsync(conversation);" - Degreed:trunk/Degreed.Data.Standard/Services/CoachDataService.cs
> "dg-maestro conversation storage: <c>agents.Conversations</c>, <c>ConversationRuns</c>," - Degreed:trunk/Degreed.Data.Standard/Contexts/AgentConversationContext.cs
> "var command = new ConversationRuns_Begin(" - Degreed:trunk/Degreed.Data.Standard/Services/AgentConversationDataService.cs
