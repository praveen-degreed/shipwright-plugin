---
title: dbo.DeleteUser erases agents data but not aicoach
sources: Degreed:trunk/Degreed.SqlDb/dbo/Stored Procedures/DeleteUser.sql, Degreed:trunk/Degreed.SqlDb/agents/Stored Procedures/Conversations_DeleteForUsers.sql
updated: 2026-11-17
---
The final erasure procedure dbo.DeleteUser has no aicoach delete (no aicoach reference in the file). It does remove the user's dg-maestro conversations in every org by calling agents.Conversations_DeleteForUsers with no @OrganizationId. Do not assume a fully erased user has no aicoach rows unless an earlier step already removed them.
> "-- dg-maestro conversations in every org (tool calls, messages and runs with them)" - Degreed:trunk/Degreed.SqlDb/dbo/Stored Procedures/DeleteUser.sql
> "exec agents.Conversations_DeleteForUsers" - Degreed:trunk/Degreed.SqlDb/dbo/Stored Procedures/DeleteUser.sql
> "@UserProfileKeys = @AgentConversationUsers;" - Degreed:trunk/Degreed.SqlDb/dbo/Stored Procedures/DeleteUser.sql
