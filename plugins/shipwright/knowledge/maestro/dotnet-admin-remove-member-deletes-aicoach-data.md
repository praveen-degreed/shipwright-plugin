---
title: Admin Remove member deletes aicoach data
sources: Degreed:trunk/Degreed.Web.vNext/Controllers/Api/OrganizationsController.cs, Degreed:trunk/Degreed.Data.Standard/Services/UserOrganizationService.cs, Degreed:trunk/Degreed.SqlDb/dbo/Stored Procedures/Organization_DeleteUser.sql
updated: 2026-11-17
---
The admin UI Remove member path is OrganizationsController, then OrganizationAccountOrchestrator.RemoveMemberAsync, then UserOrganizationService.RemoveUserFromOrganizationAsync, which runs dbo.Organization_DeleteUser. That procedure has an aicoach / Maestro section (around line 617) that deletes the user's aicoach.Conversations, messages, tool calls, feedback, skill check-in, quiz and inference data, and it also calls agents.Conversations_DeleteForUsers for the org. Commit 2d3f033ddf8 (2025-11-20, "Delete User SP updated") added the aicoach delete to this single-user procedure only, so other delete paths do not inherit it.
> "await _organizationAccountOrchestrator.RemoveMemberAsync(orgUser.OrganizationId, orgUser.UserId.Value," - Degreed:trunk/Degreed.Web.vNext/Controllers/Api/OrganizationsController.cs
> "var command = new Organization_DeleteUser(organizationId, userProfileKey);" - Degreed:trunk/Degreed.Data.Standard/Services/UserOrganizationService.cs
> "/* aicoach / Maestro */" - Degreed:trunk/Degreed.SqlDb/dbo/Stored Procedures/Organization_DeleteUser.sql
> "-- delete user's conversation data (deepest children first)" - Degreed:trunk/Degreed.SqlDb/dbo/Stored Procedures/Organization_DeleteUser.sql
