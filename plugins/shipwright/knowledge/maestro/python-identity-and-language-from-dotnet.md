---
title: Org, user and language identity arrive in the request body or proxy headers
sources: degreed-coach-builder:backend/app/request_and_response/request.py, degreed-assistant:backend/dg_maestro/identity.py
updated: 2026-11-17
---
In coach-builder every session request model extends `BaseSessionRequestModel`, which carries `userProfileKey` and `organizationId` (PascalCase aliases accepted) plus a nested `language` object that .NET sends (display language, content language primary/secondary, experience language) and which is the single source of truth. Legacy flat language fields are read-only accessors over it. In degreed-assistant dg-maestro there is no body identity: the .NET proxy sets `X-Maestro-User-Id` and `X-Maestro-Org-Id` headers and a missing user id is a 400.
> "class BaseSessionRequestModel(BaseModel):" - degreed-coach-builder:backend/app/request_and_response/request.py
> "# .NET ships a nested ``Language: { userDisplayLanguage," - degreed-coach-builder:backend/app/request_and_response/request.py
> "user_id = request.headers.get("x-maestro-user-id")" - degreed-assistant:backend/dg_maestro/identity.py
> "org_id = request.headers.get("x-maestro-org-id") or None" - degreed-assistant:backend/dg_maestro/identity.py
