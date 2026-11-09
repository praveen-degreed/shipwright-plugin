---
title: Ask first who changed this code recently
sources: told by praveen-degreed, 2026-11-08
updated: 2026-11-09
---
Most bugs follow a recent change. Before theorising, read the git history of the cited code (`shipwright lookup history|suspects`) and say who changed it, when it shipped and what it intended. Example: coach-builder commit 48df3fbe4 (2026-06-16, first in tag v1.2.26) added the strict-English fallback on purpose, which is why a missing language yields English.
