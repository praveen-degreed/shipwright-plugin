---
name: surface-map
description: Map a ticket to the surfaces it changes (frontend, API, database, tests, config), what already exists versus what is new, the work items with dependencies, and the open questions answered from code or handed to the human in one batch. Use after triage and before planning.
---

# Surface map

Input: the ticket and the triage report if any, read against main of the local repos.

1. **Surfaces.** Every place the ticket changes, one entry each: `layer` (fe, api, db, test, config, docs, infra), `repo`, `path`, `change`
   (modify, create, delete), `why`, and a `cite` for anything that already exists. `modify` and `delete` must be existing files; `create` must be a new
   file in an existing folder. This is the exists-versus-new analysis: if the thing is already there, say so and cite it instead of re-building it.
   Cross-repo changes (an API shape the frontend or coach-builder consumes) list both ends.
1a. **Breakdown (an epic always; a story or task when it touches more than one repo or yields more than three work items).** Add `ticket_kind` (`epic`, `story` or `task`) to the file. Then each work item also has `repo`, `layer` (db, api, agent, fe, test, config, docs, infra), `criteria` (a list of observable statements, at least one) and, when you can tell, `ask_classes_touched`; one repo per item (a cross-repo change is one item per repo plus a contract); a producer never `depends_on` its consumer; at most 15 items. An epic also has `children` (`[{"key": "PD-1" or "proposed", "title": "..."}]`): run this skill for the epic's goals and for each child. `shipwright surface check` enforces all of it. Then `shipwright surface review KEY --verdict ... --file REPORT` after the plan-reviewer, and `shipwright surface next KEY [--all]` for the next ready item(s); `shipwright surface done KEY ITEM` when one is delivered. Record the breakdown's open questions with `shipwright surface question KEY --class C --question Q --default D --evidence E` (no task needed; each item's PR lists them), then start the first ready item at once: the split is not the end of the run.
2. **Work items.** Group surfaces into work items (`id`, `title`, `surfaces`, `depends_on`): producers (API, database) before consumers (UI, agents); tests belong with the
   item they prove. No cycles. A story or task is usually one to three items.
3. **Open questions.** Write down every question the work raises. Answer each from the code first (`answer` plus `cite`). Only what the code cannot answer
   (product intent, data you cannot see, a decision that is the human's) gets `ask_human: true`, and each of those takes a recorded default (`shipwright task default`), or `shipwright task need-human` when it is an ask-class decision.
   **Falsify each answer.** An answer from code is a claim. Before it stands, run a second pass in a fresh context (the `claim-verify` skill, or a subagent given only the question and the cite): try to prove it wrong by opening the cited line, the callers, the history and a counter-example. An answer that does not survive becomes `ask_human: true` with a default, or is corrected; record `"checked": true` on those that survived.
   The file's exact shape (`shipwright surface check` rejects anything else with a message):
   ```json
   {"ticket": "KEY", "summary": "...",
    "surfaces": [{"layer": "fe", "repo": "fe-workspace", "path": "apps/x/y.ts", "change": "modify", "why": "...", "cite": {"path": "apps/x/y.ts", "line": 26}}],
    "work_items": [{"id": "W1", "title": "...", "surfaces": [0, 1], "depends_on": []}],
    "open_questions": [{"question": "...", "answer": "...", "repo": "fe-workspace", "cite": {"path": "apps/x/y.ts", "line": 29}, "ask_human": false}]}
   ```
   A work item refers to its surfaces by their position (0, 1, ...), not by path. A `cite` is an object with a `path` and a `line` (the repo comes from its surface or question); a `create` surface has no `cite`.
4. **Check and record:**
   - write `$SHIPWRIGHT_HOME/surfaces/<ticket>.json` (default `~/.shipwright`) (`ticket`, `summary`, `surfaces`, `work_items`, `open_questions`);
   - `shipwright surface check <file>` must accept it (paths and citations verified on disk);
   - `shipwright task surfaces --file <file>`.
5. **Hand off:** a short summary to the plan: what changes where, the order, what exists, and the questions asked of the human. The plan's scope
   (the allowed files) comes from these surfaces.
