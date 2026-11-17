---
title: Admin Maestro Studio routes under orgs/:id/maestro/experiences
sources: fe-workspace:apps/lxp/src/app/maestro-studio/maestro-studio.routes.ts, fe-workspace:apps/lxp/src/app/degreed-coach/shared/constants.ts, fe-workspace:apps/lxp/src/app/orgs/orgs-routing.module.ts
updated: 2026-11-17
---
Admins build and preview experiences in Maestro Studio, in apps/lxp/src/app/maestro-studio (maestro-studio.routes.ts, exported as MAESTRO_ROUTES and mounted by the orgs routing module at maestro). The full admin URL is /orgs/<orgId>/maestro/experiences, with child routes per type (guided-conversation, roleplay, skill-check-in, form), each with create, :id and preview children. Change builder behaviour here, not in the learner folder.
> "MAESTRO_EXPERIENCES: '/orgs/<orgId>/maestro/experiences'," - fe-workspace:apps/lxp/src/app/degreed-coach/shared/constants.ts
> "path: 'guided-conversation'," - fe-workspace:apps/lxp/src/app/maestro-studio/maestro-studio.routes.ts
> "path: 'skill-check-in'," - fe-workspace:apps/lxp/src/app/maestro-studio/maestro-studio.routes.ts
> "(m) => m.MAESTRO_ROUTES" - fe-workspace:apps/lxp/src/app/orgs/orgs-routing.module.ts
