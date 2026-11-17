---
title: User file and API deletes skip aicoach data
sources: Degreed:trunk/Degreed.SqlDb/org/Stored Procedures/Employee_Load_JSON.sql, Degreed:trunk/Degreed.SqlDb/dbo/Stored Procedures/Organization_DeleteUser_Bulk.sql
updated: 2026-11-17
---
A user file row with Delete=Y and the external API both reach org.Employee_Load_JSON, which calls dbo.Organization_DeleteUser_Bulk. That bulk procedure has no aicoach reference at all (a grep for aicoach in the file finds nothing), so these deletes leave aicoach.Conversations and its children behind. It does delete the dg-maestro data, through agents.Conversations_DeleteForUsers scoped to the org. If a ticket says deleted users still have Maestro conversations, this gap is the likely cause, and the aicoach delete in Organization_DeleteUser is the reference to copy.
> "exec dbo.Organization_DeleteUser_Bulk" - Degreed:trunk/Degreed.SqlDb/org/Stored Procedures/Employee_Load_JSON.sql
> "/* agents / dg-maestro conversations */" - Degreed:trunk/Degreed.SqlDb/dbo/Stored Procedures/Organization_DeleteUser_Bulk.sql
> "exec agents.Conversations_DeleteForUsers" - Degreed:trunk/Degreed.SqlDb/dbo/Stored Procedures/Organization_DeleteUser_Bulk.sql
