---
name: sql-build
description: Change SQL Server objects in the Degreed monolith: the .sql files are the source of truth, with the repo's naming rules, migration rule and approval tests. Use for any table, procedure, view or function change.
---

# SQL build (Degreed)

1. **Source of truth:** the `.sql` files under `trunk/Degreed.SqlDb/{schema}/{object_type}/{Name}.sql`. Find the object by globbing `Degreed.SqlDb/**/Tables/{TableName}.sql`; never infer schema from EF models, migrations or the sibling `Database/` folder. Read `trunk/Degreed.SqlDb/CLAUDE.md` first.
2. **Rules** (cited; `shipwright conform` checks the first two on added lines): list the columns in every `insert` (no naked inserts or selects); no `TBL_` or `SP_` prefixes; constraints named `Prefix_Schema_Table_Column`; format with the `dg-tsql-formatting` skill.
3. **Migrations:** after a TABLE schema change run `./dg.ps1 db-add-migration` from `trunk/` (Windows PowerShell task; say so if the platform cannot run it, and hand it to a human). Procedures, views and functions deploy from their `.sql` with no migration. Composites changes follow `composites-migration-to-dbup`.
   Deployment script placement is the `database-deployment` skill's job.
4. **Tests:** `sql-approval-tests` skill for stored procedures; `./dg.ps1 ef-test` and `db-verify-docker` need Docker, so run them only when the change touches SQL or EF and Docker is available.
5. **Blast radius:** SQL objects are invisible to static impact tools: search every caller (procedures, EF mappings, other databases, reports) by name and prove the one safety fact by running the object where possible (`shipwright:blast-radius`).
