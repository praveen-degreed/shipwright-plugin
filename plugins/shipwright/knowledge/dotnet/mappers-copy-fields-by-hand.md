---
title: .NET quiz mappers copy fields by hand, and one can forget a field
sources: Degreed:trunk/Degreed.Common.Standard/Helpers/QuizHelper.cs
updated: 2026-11-17
---
A field that exists on a .NET response type can still arrive empty because a hand-written mapper never assigns it. In `QuizHelper.cs`, `ShallowCopyWithQuestions` (which builds the quiz sent to quiz-inference) copied about twenty fields and omitted `SourceLanguage` until commit 06c86cfdaa6 (2026-11-10, PD-137744) added it. When a value is null downstream, list every place that builds that object and check each one sets the field.
> "public static QuizResponse ShallowCopyWithQuestions(QuizResponse source, List<QuizQuestionResponse> questions) => new()" - Degreed:trunk/Degreed.Common.Standard/Helpers/QuizHelper.cs
> "SourceLanguage = source.SourceLanguage," - Degreed:trunk/Degreed.Common.Standard/Helpers/QuizHelper.cs
