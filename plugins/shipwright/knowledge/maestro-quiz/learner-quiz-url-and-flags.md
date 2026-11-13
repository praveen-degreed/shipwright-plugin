---
title: Maestro quizzes are "Forms": learner URL /maestro/form/ID, and GET /api/quiz/ID shows the retake flags
sources: fe-workspace:apps/lxp/src/app/degreed-coach/degreed-coach.routes.ts, fe-workspace:apps/lxp/src/app/maestro-quiz/services/quiz.service.ts
updated: 2026-11-12
---
In the admin list (Maestro > Experiences) a quiz has the type "Form". The learner opens it at `/maestro/form/<quizId>` (the old `quiz/<quizId>` redirects there, and the route sits under the learner `maestro` path with no org slug). A read-only `GET /api/quiz/<quizId>` in a signed-in browser returns the quiz with `AllowQuestionRetake` and `AllowQuizRetake`, which tells you at once whether a quiz has retakes (correct answers are hidden until the last attempt when it does). Found while reproducing AIDATASCI-5116, where about eight steps were spent finding a retake-enabled quiz.
> "path: 'form/:quizId'," - fe-workspace:apps/lxp/src/app/degreed-coach/degreed-coach.routes.ts
> "GET_QUIZ_FOR_LEARNER: '/quiz/<quizId>'," - fe-workspace:apps/lxp/src/app/maestro-quiz/services/quiz.service.ts
