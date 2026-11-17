---
title: maestroFlagRules decides which Maestro home surface shows
sources: fe-workspace:libs/lxp/services/src/services/ld-flags-service/maestro-flag-rules.ts, fe-workspace:apps/lxp/src/app/degreed-coach/shared/maestro.guard.ts, fe-workspace:apps/lxp/src/app/orgs/services/guards/maestro-admin.guard.ts
updated: 2026-11-17
---
maestroFlagRules combines maestro-ga, ask-maestro and new-maestro: New Maestro supersedes Ask Maestro, which supersedes Quick Actions. Learner guards (MaestroGuard and per-type guards in degreed-coach/shared) add entitlements; admin guards in orgs/services/guards require canManageOrganization and manageCoaches plus a flag. Use these rules instead of re-implementing flag logic.
> "quickActions: maestroGa && !askMaestro && !newMaestro," - fe-workspace:libs/lxp/services/src/services/ld-flags-service/maestro-flag-rules.ts
> "askMaestro: askMaestro && !newMaestro," - fe-workspace:libs/lxp/services/src/services/ld-flags-service/maestro-flag-rules.ts
> "return manageCoaches && canManageOrganization && maestroGa;" - fe-workspace:apps/lxp/src/app/orgs/services/guards/maestro-admin.guard.ts
