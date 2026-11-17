---
title: SQL schema source and approval tests
sources: Degreed:trunk/Degreed.SqlDb/aicoach/Stored Procedures/Conversations_Delete.sql, Degreed:trunk/Database/SQL/ApprovalTests/aicoach/Conversations_Delete.sql, Degreed:trunk/Database/SQL/ApprovalTests/agents/Conversations_Delete-DeleteForUsers.sql, Degreed:trunk/Database/SQL/ApprovalTests/dbo/Organization_DeleteUser.sql
updated: 2026-11-17
---
Tables and stored procedures live in trunk/Degreed.SqlDb, one folder per schema (aicoach, agents, dbo, org) with Tables and Stored Procedures subfolders; the .NET TolerableSql generated classes call them. SQL approval tests are in trunk/Database/SQL/ApprovalTests, each a .sql script marked DB_TEST with an .approved.json. Maestro coverage: aicoach/Conversations_Delete, aicoach/Coaches_Delete, aicoach/GetNextQuestionWithProgress-UnitTest, the agents conversation procedures (Begin/Complete/UpdateTitle and Delete/DeleteForUsers), plus dbo/Organization_DeleteUser and Organization_DeleteUser_Bulk. No approval test names the PurgeExpired mode.
> "Test Suite for aicoach.Conversations_Delete" - Degreed:trunk/Database/SQL/ApprovalTests/aicoach/Conversations_Delete.sql
> "agents.Conversations_DeleteForUsers" - Degreed:trunk/Database/SQL/ApprovalTests/agents/Conversations_Delete-DeleteForUsers.sql
> "exec dbo.Organization_DeleteUser" - Degreed:trunk/Database/SQL/ApprovalTests/dbo/Organization_DeleteUser.sql
> "create procedure [aicoach].[Conversations_Delete]" - Degreed:trunk/Degreed.SqlDb/aicoach/Stored Procedures/Conversations_Delete.sql
