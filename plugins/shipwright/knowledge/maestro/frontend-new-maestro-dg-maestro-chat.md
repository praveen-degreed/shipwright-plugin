---
title: New Maestro chat at /maestro/new-maestro uses AI SDK transport
sources: fe-workspace:apps/lxp/src/app/learner-experience/v3/learner-experience.module.ts, fe-workspace:libs/lxp/features/dg-maestro/src/lib/services/chat.service.ts, fe-workspace:libs/lxp/features/dg-maestro/src/lib/models/dg-maestro-config.ts
updated: 2026-11-17
---
"New Maestro" is a separate, newer chat in libs/lxp/features/dg-maestro (import @degreed/lxp/ui/dg-maestro), routed at /maestro/new-maestro, ahead of the legacy /maestro route. It streams through the AI SDK DefaultChatTransport (not the EventSource services) to a .NET endpoint, default /api/dg-maestro/chat, using same-origin cookies and XSRF headers. Conversation history uses /api/dg-maestro/conversations.
> "path: 'maestro/new-maestro'," - fe-workspace:apps/lxp/src/app/learner-experience/v3/learner-experience.module.ts
> "transport: new DefaultChatTransport({" - fe-workspace:libs/lxp/features/dg-maestro/src/lib/services/chat.service.ts
> "/** Backend chat endpoint. Default: /api/dg-maestro/chat */" - fe-workspace:libs/lxp/features/dg-maestro/src/lib/models/dg-maestro-config.ts
