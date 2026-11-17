---
title: Maestro conversation retention org settings
sources: Degreed:trunk/Degreed.Data.Standard/Enums/OrganizationSetting.cs, Degreed:trunk/Degreed.Common.Standard/Orchestrators/CoachOrchestrator.cs, Degreed:trunk/Degreed.SqlDb/Data/org.OrganizationConfigurations_Data.sql, Degreed:trunk/Degreed.SqlDb/aicoach/Stored Procedures/Conversations_SelectExpiring.sql
updated: 2026-11-17
---
Three org settings control retention: MaestroConversationAutoPurgeEnabled (opt-in, default false), MaestroConversationRetentionDays (default 7, unpinned) and MaestroConversationMaxRetentionDays (default 60, pinned and fallback). They are enum members of OrganizationSetting, seeded in org.OrganizationConfigurations with visibility OpsTool only. They are read in C# by CoachOrchestrator.GetRetentionConfigAsync, which returns nothing unless auto-purge is on, and in SQL through org.OrganizationConfigurationValues_Get inside aicoach.Conversations_Delete and aicoach.Conversations_SelectExpiring.
> "MaestroConversationAutoPurgeEnabled," - Degreed:trunk/Degreed.Data.Standard/Enums/OrganizationSetting.cs
> "OrganizationSetting.MaestroConversationMaxRetentionDays);" - Degreed:trunk/Degreed.Common.Standard/Orchestrators/CoachOrchestrator.cs
> "( 786, 'MaestroConversationRetentionDays', 2, 'DegreedFeatures', 1, NULL, NULL, NULL, NULL, N'7'," - Degreed:trunk/Degreed.SqlDb/Data/org.OrganizationConfigurations_Data.sql
> "outer apply org.OrganizationConfigurationValues_Get('MaestroConversationRetentionDays', enabledOrg.OrganizationId, null, 1) as ocv" - Degreed:trunk/Degreed.SqlDb/aicoach/Stored Procedures/Conversations_SelectExpiring.sql
