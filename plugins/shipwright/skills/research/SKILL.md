---
name: research
description: Research phase for a new feature before planning: what the current code already offers, then better open-source or paid options, validated, with a recommendation the plan will include. Use when the ticket introduces a new capability, or when the user asks what exists or what library or tool to use; a routine feature or change skips it.
---

# Research (new ideas only)

Use this only when the ticket introduces a new capability or idea, a new dependency or paid service, or the human asks what is
available or what is best. A routine feature or change skips it (no `--research` flag): do not run it and do not explore the
whole codebase. Bugs go through triage instead. If you realise mid-task that a real choice of tool or library is needed, run
`shipwright task needs-research` and then follow the steps below.

Before anyone plans:

1. Create the task in the worktree: `shipwright task init KEY --kind feature --research` (add `--verify ui` for a UI change). Edits stay refused until research is recorded.
2. **Repo first:** spawn the `researcher` agent with the ticket, the repo paths and the output path
   `$SHIPWRIGHT_HOME/research/<key>.json`. It records what the code already offers and names the questions that need outside sources
   (is there a library for X, what does Y cost, is Z maintained).
3. **Outside options:** for each such question run the `research` skill (mattpocock/skills, primary sources only, runs as a
   background agent, writes a Markdown note with a source per claim) with the note saved under `$SHIPWRIGHT_HOME/research/<key>/`.
   If that skill is not installed, the `researcher` agent does the same itself with the same rule: official docs, source code,
   registry and vendor pages only. The agent then turns the notes into the candidates, and each candidate's `notes` field points at its note.
4. `shipwright research check <file>` must accept the report (sources on https, license or price, version, validation, a named
   recommendation; citations into the repo are verified on disk).
5. Show the human a short summary: what exists, the options with trade-offs, the recommendation. A new dependency or paid
   service needs their explicit approval; do not install or sign up for anything.
6. Record it: `shipwright task research <file>`. If the human says research is not needed for this feature, record their decision
   with `shipwright task skip-research --by NAME --reason "..."`; never skip on your own.
7. The plan phase starts from this report: its alternatives are the report's candidates, and the chosen one is stated in the plan.
