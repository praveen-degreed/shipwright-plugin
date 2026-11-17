---
title: Learner routes for each Maestro experience type
sources: fe-workspace:apps/lxp/src/app/degreed-coach/degreed-coach.routes.ts, fe-workspace:apps/lxp/src/app/degreed-coach/shared/constants.ts
updated: 2026-11-17
---
Learner Maestro experiences live in apps/lxp/src/app/degreed-coach (routes in degreed-coach.routes.ts, mounted lazily at /maestro). Each type has its own route and guard: Ask Maestro (ask-maestro), Forms/quiz (form/:quizId), Roleplay (roleplay/:roleplayId), Guided Conversation (guided-conversation/:coachId), Skill Check-In (skill-check-in/:coachId) and coach experiences (experiences/:coachId). The code names the quiz type "form" in URLs but "quiz" in guards and APIs, so search for both.
> "path: 'ask-maestro'," - fe-workspace:apps/lxp/src/app/degreed-coach/degreed-coach.routes.ts
> "path: 'form/:quizId'," - fe-workspace:apps/lxp/src/app/degreed-coach/degreed-coach.routes.ts
> "path: 'roleplay/:roleplayId'," - fe-workspace:apps/lxp/src/app/degreed-coach/degreed-coach.routes.ts
> "path: 'skill-check-in/:coachId'," - fe-workspace:apps/lxp/src/app/degreed-coach/degreed-coach.routes.ts
