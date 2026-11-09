---
name: dotnet-build
description: Build or change .NET backend code in the Degreed monolith: load the repo's cited rules and its dg-* skills, implement in existing projects, keep SQL and package rules, and verify with real requests. Use for any Degreed change after the plan is approved.
---

# .NET build (Degreed)

1. **Load the standards:** `shipwright playbook show --dir <worktree>`, the repo CLAUDE.md files that apply (root, `trunk/`, `trunk/Degreed.SqlDb/`, `trunk/Degreed.Composites/`), the approved plan, the surface map and the
   knowledge pack. On macOS or Linux build `trunk/Degreed.Mac.slnf`; `./dg.ps1` build, test and `rmc` are Windows-only.
2. **Where code goes:** in an existing project. Never scaffold a new service or `.csproj` unilaterally (new services need architecture and platform sign-off). Never add to
   the net472 holdouts (`Degreed.Operations.Web`, `Degreed.Web`). Frontend lives in fe-workspace, not here.
3. **Rules** (cited in the playbook; `shipwright conform` checks the mechanical ones): every new async method ends with `CancellationToken cancellationToken = default` forwarded to every awaited call that
   accepts one; log with `Microsoft.Extensions.Logging` and never log sensitive data; repository pattern with EF and stored procedures; async decoupled work through ServiceBus (EventHub only for specific
   ingestion paths; use the `dg-servicebus-consumer` skill); package versions only in the area's `Directory.Packages.props`, never inline in a `.csproj` (`dg-nuget-versioning` for Foundation and shared packages);
   do not edit `Degreed.Foundation` in place expecting consumers to follow.
4. **Repo skills to use:** `dg-mcp-tool` for MCP tools (design brief signed off first), `dg-format`, `dg-tsql-formatting`, `sql-approval-tests`, `database-deployment`, `composites-migration-to-dbup`
   (same change as any Composites EF migration; never hand-write Composites migrations), then `dg-wip-review` print-only. Never use a repo skill that pushes, opens a PR or writes to Jira.
5. **Database changes:** hand to `shipwright:sql-build`.
6. **Tests:** `test-author` writes xUnit tests in the most relevant `*.Tests` or `*.Unit` project; run `dotnet test` on that project. The architecture tests keep the macOS solution filter and the holdout list in sync.
7. **End to end:** `api-verifier` checks each criterion with a real request against a local run or staging, including the failure side (the 400 that must still happen). Cross-repo contracts (frontend,
   coach-builder, assistant) are checked at both ends, not only here.
