# Shipwright knowledge notes

Short, sourced notes on how Degreed behaves across repos, for the investigator to read first. They are leads to check against the code, never the answer. We never write into a product repo or its CLAUDE.md; everything lives here.

Format: one fact per file, lowercase-hyphen name, grouped by area (`cross/`, `dotnet/`, `env/`, `maestro/`, `process/`). `maestro/` is a pack mapped across the four repos on 2026-11-17: file names start with the layer (`frontend-`, `dotnet-`, `python-`).
```
---
title: short title
sources: Degreed:path/to/file.cs, degreed-coach-builder:backend/app/x.py
updated: 2026-11-09
---
The claim in a sentence or two.
> "exact text from the source" - Degreed:path/to/file.cs
```
- Every quote line must appear word for word in the cited file (`shipwright knowledge check` verifies it against origin/main of your clone, read through git).
- A note whose cited file changed after `updated` is reported stale: re-read the code, then fix or delete the note.
- A fact told by a person has no quote: write `told by NAME, DATE` in `sources`.
- Runs propose notes into `$SHIPWRIGHT_HOME/knowledge-proposed/`; a person accepts them into this folder by PR. Do not write here from a run.
