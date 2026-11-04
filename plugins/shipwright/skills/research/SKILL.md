---
name: research
description: Research phase for a new feature before planning: what the current code already offers, then better open-source or paid options, validated, with a recommendation the plan will include. Use for any feature, or when the user asks what exists or what library or tool to use.
---

# Research (features)

Bugs go through triage instead. For a feature, before anyone plans:

1. Create the task in the worktree: `shipwright task init KEY --kind feature` (add `--ui` for a UI change). Edits stay refused until research is recorded.
2. Spawn the `researcher` agent with the ticket, the repo paths and the output path `~/.shipwright/research/<key>.json`.
   It checks the repo first, then open-source and paid options, and validates each.
3. `shipwright research check <file>` must accept the report (sources on https, license or price, version, validation, a named
   recommendation; citations into the repo are verified on disk).
4. Show the human a short summary: what exists, the options with trade-offs, the recommendation. A new dependency or paid
   service needs their explicit approval; do not install or sign up for anything.
5. Record it: `shipwright task research <file>`. If the human says research is not needed for this feature, record their decision
   with `shipwright task skip-research --by NAME --reason "..."`; never skip on your own.
6. The plan phase starts from this report: its alternatives are the report's candidates, and the chosen one is stated in the plan.
