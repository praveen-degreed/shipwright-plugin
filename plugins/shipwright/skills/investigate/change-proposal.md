# Change proposal (feature, task, or a check of what is available)

Read by the `investigate` skill when the ticket is not a bug. The same rules hold: read-only, nothing implemented, cited lines, ends at one proposal shown in the conversation.

Same checker (`shipwright proposal check FILE`), JSON with `"kind":"change"`:
```
{"kind":"change","ticket":"KEY","summary":"...","request_kind":"feature|task|analysis",
 "verdict":"already_delivered|partial|new|inventory_only",
 "existing_prs":[{"url":"https://github.com/degreed/R/pull/N","covers":"all|part|none","note":"which of the proposed changes it already makes, read from its diff"}],
 "available":[{"what":"what already exists for this request","status":"delivered|partial","repo":"R","path":"p","line":1,"note":"..."}],
 "searched":["terms you looked for (needed for verdict new)"],
 "gaps":["what the request needs that is not there"],
 "dependencies":[{"repo":"R","path":"p","line":1,"relation":"calls|called_by|reads|writes|renders|configured_by","why":"..."}],"dependencies_note":"if none: what you checked",
 "surfaces":[{"layer":"fe|api|db|test|config|docs|infra","repo":"R","path":"p","change":"modify|create|delete","why":"...","cite":{"path":"p","line":1}}],
 "work_items":[{"id":"W1","title":"...","surfaces":[0],"depends_on":[]}],
 "verify_areas":[{"area":"existing behaviour that could break, or the new behaviour","how":"test or check","repo":"R"}],
 "open_questions":[{"question":"...","answer":"from code","cite":{"repo":"R","path":"p","line":1}} or {"question":"...","ask_human":true}],
 "repos_considered":[{"name":"Degreed|fe-workspace|degreed-coach-builder|degreed-assistant","status":"read|not_read","note":"what you read, or why it is not on the path"}],
 "evidence_sources":[{"name":"code|git history|route trace","status":"checked|not_checked","note":"what it showed, or why not"}],
 "open_items":[{"question":"...","needs":"who or what can answer it","tried":["what you looked up first"]}]}
```
Cross-layer requests (UI and backend both read): **the chief relays between the layers; the layers never talk directly.** (1) Spawn `repo-mapper` on the backend repo(s) with the ask "what exists for this request: routes, models, fields, settings"; it answers as JSON with citations. (2) Give that answer to a `repo-mapper` on fe-workspace: "what does the UI already do with this, what does it need that the backend answer does not offer". (3) Send each gap or mismatch back to the backend one with a specific question, at most two rounds in all. (4) Record the exchange in `dialogue` (`{"round":1,"from":"chief","to":"backend","kind":"ask|answer","text":"...","cites":[...]}`: an answer must cite code) and the outcome in `contract`: `[{"need":"GET ... returns teamMembers","needed_by":{ref},"offered_by":{ref},"verdict":"exists|missing|mismatch","resolution":"surface 2 or an open item"}]`. Use `shipwright trace find` for the chains; do not spend a round on what the trace already shows.

Every one of the four code repos gets a `repos_considered` entry and every one of the three sources an `evidence_sources` entry. A citation always names its repo (`"repo"` on the entry or inside its `cite`).

**Open PRs first.** `shipwright triage start` lists the open PRs whose title or branch names the ticket. Each one goes in `existing_prs`, read from its diff (`gh pr diff N --repo degreed/R`): what of your proposed changes it already makes. When they cover the change, the proposal is a review of those PRs and what is left, not the same change again; the checker refuses a proposal that leaves one out.

Rules: `already_delivered` needs a cited `available` entry with status delivered and no gaps; `partial` needs available, gaps and the list of changes; `new` needs `searched`, gaps and changes; `inventory_only` needs available and no changes. Surfaces follow the surface-map rules (modify and delete must be existing files, create must be new). Producers (API, database) come before consumers (UI, agents) in the work items. Search with plain words too (the scout expands "team context" to `TeamContext`, `team_context`, `team-context`): an existing feature is often found only that way.

