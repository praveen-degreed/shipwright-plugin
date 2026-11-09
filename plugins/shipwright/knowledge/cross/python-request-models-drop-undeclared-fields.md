---
title: Python request models only receive the fields they declare
sources: degreed-coach-builder:backend/app/request_and_response/request.py
updated: 2026-11-09
---
.NET serialises a rich object, but the FastAPI route validates it into a pydantic model; fields the model does not declare never reach the Python code. On PD-137744 the Python `Quiz` model had no `SourceLanguage`, so a Python-side fallback on the quiz's language was impossible until the field was added. `shipwright trace find FRAGMENT --terms word` prints, per chain, the .NET fields the Python model does not declare.
> "class Quiz(BaseModel):" - degreed-coach-builder:backend/app/request_and_response/request.py
> "class QuizInferenceRequest(BaseSessionRequestModel):" - degreed-coach-builder:backend/app/request_and_response/request.py
