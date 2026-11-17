---
title: LaunchDarkly flag names gating Maestro and each experience
sources: fe-workspace:libs/lxp/services/src/services/ld-flags-service/ld-flags.service.ts
updated: 2026-11-17
---
LDFlagsService (libs/lxp/services) exposes the Maestro flags; use its getters, not raw keys. maestro-ga is the consolidated flag for all experiences, ask-maestro swaps the home to Ask Maestro, new-maestro enables the new chat, and per-type flags gate guided conversations, skill check-in and studio authoring. Route guards also check user permissions such as permissions.maestro.canUseMaestroExperiences.
> "return this.getFlag('maestro-ga', false);" - fe-workspace:libs/lxp/services/src/services/ld-flags-service/ld-flags.service.ts
> "return this.getFlag('ask-maestro', false);" - fe-workspace:libs/lxp/services/src/services/ld-flags-service/ld-flags.service.ts
> "return this.getFlag('new-maestro', false);" - fe-workspace:libs/lxp/services/src/services/ld-flags-service/ld-flags.service.ts
> "return this.getFlag('maestro-guided-conversations', false);" - fe-workspace:libs/lxp/services/src/services/ld-flags-service/ld-flags.service.ts
> "return this.getFlag('maestro-skill-checkin-experience', false);" - fe-workspace:libs/lxp/services/src/services/ld-flags-service/ld-flags.service.ts
