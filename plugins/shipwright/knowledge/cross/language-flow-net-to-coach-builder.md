---
title: Language is sent from .NET; coach-builder defaults to English when it is missing
sources: Degreed:trunk/Degreed.Common.Standard/Orchestrators/QuizOrchestrator.cs, degreed-coach-builder:backend/app/services/forms/quiz_inference.py
updated: 2026-11-17
---
Maestro features that call coach-builder rely on .NET to pass the learner's language. When it is null, coach-builder falls back to a strict English instruction, so output is English whatever the content language. Seen on PD-137744 (quiz feedback in English for a French quiz): .NET only set the language when it differed from the quiz's source language; commit 06c86cfdaa6 (2026-11-10) fixed the quiz flow to always send it. Check any other flow you touch does the same.
> "LanguageContext inferenceLanguage = LanguageContext.SingleLanguage(resolvedLanguage);" - Degreed:trunk/Degreed.Common.Standard/Orchestrators/QuizOrchestrator.cs
> ") or default_language_instruction(PromptMode.STRICT_PERSISTED)" - degreed-coach-builder:backend/app/services/forms/quiz_inference.py
