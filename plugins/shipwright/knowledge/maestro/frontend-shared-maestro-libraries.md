---
title: Shared Maestro libraries and folders to reuse
sources: fe-workspace:tsconfig.base.json, fe-workspace:libs/lxp/features/maestro/services/README.md
updated: 2026-11-17
---
Reuse the Nx libraries instead of copying code: @degreed/lxp/maestro/services (transport, API, state), @degreed/lxp/maestro/ui (presentational components), @degreed/lxp/maestro/access (audience access), @degreed/lxp/services/maestro-studio, and @degreed/lxp/ui/dg-maestro (chat widget). App-level shared code sits in apps/lxp/src/app/maestro-shared (tinymce editor, autosave drafts).
> ""@degreed/lxp/maestro/services": [" - fe-workspace:tsconfig.base.json
> ""@degreed/lxp/maestro/ui": ["libs/lxp/features/maestro/ui/src/index.ts"]," - fe-workspace:tsconfig.base.json
> ""@degreed/lxp/ui/dg-maestro": [" - fe-workspace:tsconfig.base.json
> "The chat widget stays in `lxp-features-dg-maestro` (`@degreed/lxp/ui/dg-maestro`)." - fe-workspace:libs/lxp/features/maestro/services/README.md
