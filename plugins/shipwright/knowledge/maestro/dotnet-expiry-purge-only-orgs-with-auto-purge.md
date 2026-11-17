---
title: Expiry purge only touches auto-purge orgs
sources: Degreed:trunk/Degreed.SqlDb/aicoach/Stored Procedures/Conversations_Delete.sql, Degreed:trunk/WebJob.Core.Standard/AppScheduler/PurgeExpiredConversations.cs
updated: 2026-11-17
---
The daily web job PurgeExpiredConversations (2:30 AM UTC) calls CoachOrchestrator.PurgeExpiredConversationsAsync, which runs aicoach.Conversations_Delete with @PurgeExpired = 1 in batches of 1000. The procedure picks only conversations whose owner belongs to an org with MaestroConversationAutoPurgeEnabled = true, using the owner's org rather than the coach's org. Owners in no org, or in orgs without auto-purge, are never purged by this job, so it is not a substitute for user deletion.
> "int purgedCount = await _coachOrchestrator.PurgeExpiredConversationsAsync();" - Degreed:trunk/WebJob.Core.Standard/AppScheduler/PurgeExpiredConversations.cs
> "else if(@PurgeExpired = 1)" - Degreed:trunk/Degreed.SqlDb/aicoach/Stored Procedures/Conversations_Delete.sql
> "and e.ConfigValue = 'true'" - Degreed:trunk/Degreed.SqlDb/aicoach/Stored Procedures/Conversations_Delete.sql
