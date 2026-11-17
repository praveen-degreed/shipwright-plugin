---
title: Who owns Maestro code: two repos name a Maestro team, the .NET repo names nobody
sources: fe-workspace:CODEOWNERS, degreed-coach-builder:CODEOWNERS, degreed-assistant:CODEOWNERS, Degreed:CODEOWNERS, told by Vijeta Hingorani on PD-132025, 2026-11-05
updated: 2026-11-17
---
The frontend Maestro app is owned by @degreed/maestro-fe-team, and the two Python services by @degreed/maestro-all-engineers. In the .NET `Degreed` repo no CODEOWNERS line covers the Maestro controllers, `Degreed.SqlDb` or the user-removal procedures, so a ticket there (retention, deletion, the `aicoach` tables) has no named owner: on PD-132025 CE said it does not own the user-removal procedure or the Maestro clean-up code, and that it is probably AI Experiences. Name the owner in the PR rather than assume one, and read recent authors with `git log` on the cited files.
> "apps/lxp/src/app/degreed-coach/                                 @degreed/maestro-fe-team" - fe-workspace:CODEOWNERS
> "backend/ @degreed/maestro-all-engineers" - degreed-coach-builder:CODEOWNERS
> "backend/ @degreed/maestro-all-engineers" - degreed-assistant:CODEOWNERS
