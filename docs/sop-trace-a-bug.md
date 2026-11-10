# SOP: trace a bug (from the ticket to a verified cause)

Built from what was actually done on PD-137738 (logs, trace, code), PD-135551 and PD-137744. Read-only throughout. Never copy personal data from logs, traces or tickets into a record; keep ids, timestamps, counts and error messages only.

## 0. Before starting
- Machine ready for the repos involved: `shipwright:local-setup` (one table, ask only for what is missing).
- Datadog: the official Datadog plugin installed, site set, **signed in by the person**; the MCP reports whether the credentials may write (we only use read tools). Agents that query it list `ToolSearch` and the read-only tools (a test enforces this).
- Environment decided first. `staging` and `release` are internal lanes (allowed). `beta` and `production` are customer lanes: only when the person says so, and the region is asked, never guessed.

## 1. Read everything the ticket has
`shipwright triage start KEY`: description, fields, comments, linked tickets, attachments (downloaded, screenshots opened). Note: the environment, the exact failing request, the time window, who reported it, anything already tried. Comments after the investigation began can contain the answer: when testing the tool itself, withhold them.

## 2. Say what kind of bug it is (this picks the method)
UI behaviour, API response, data or report, background job, or a recent change. Most are recent changes: ask first **"who changed this, and when did it reach this environment?"**

## 3. Trace the code across the layers (no model cost first)
`shipwright checkout NAME` (fresh `origin/main`), `shipwright scout KEY`, `shipwright trace find FRAGMENT --terms word,word`: browser call, .NET action, route constant, Python route, and which fields cross each hop. Then read both sides of every hop the failure crosses. Write down the first place the wrong value is produced (the origin), not where it shows.

## 3b. Is the code alive? (before it goes into the cause or the fix)
Code found is not code in use. Static: who calls it (controller route, the screen or service that reaches it, a job, a flag, a registration); a redirect or a removed route makes a page legacy. Runtime: traffic for the route in each environment over the last two weeks, grouped by client (a real browser versus a Python script): this showed on PD-137738 that the quiz builder's old page now redirects to a new flow and the quiz fill endpoint is hit only by an automated client, none in production. Record alive, legacy, unreachable or unknown for the origin and every named location (`bug.liveness`); the proposal checker requires it. Legacy code stays out of a hotfix unless a person says otherwise.

## 4. Recent changes (git, then deploys)
`shipwright lookup suspects|history|before|release`. Then Datadog: change stories for the service and the environment, and change-tracking events. Pod names carry the deployment revision: grouping a web app's logs by `host` shows when a new revision started serving (this dated the rollout on PD-137738). A missing `version` tag or an empty change list is not proof that nothing was deployed.

## 5. Logs: the failure, the working period, the change point
Use Datadog's own guide first (`load_datadog_skill datadog/logs`, `datadog/ddsql` for counts) and Degreed's conventions (`dg-datadog` skill in the Degreed repo: `env`, `source` not `service`, `@seid`, UTC). Keep every window short; start wide only to find the edges, then narrow to **under 40 minutes** around the failure. Record each query, environment and window.
1. The error text, as log patterns, around the reported window: first and last time seen, counts.
2. The same endpoint over a longer window, grouped by status: when it last worked, when it first failed, and whether there was traffic in between (no traffic means the break cannot be dated closer).
3. Change stories and events for the service in that gap.
4. The ids in the failing log line (session, call, conversation): search every service for them in the 40 minutes before. If a layer never saw the id that another layer used a moment earlier, an id is being translated or dropped between them.
5. The same user and org in the layer that should have handled the earlier steps: which ids did it use?
6. **Tie two ids together with a shared trace id.** A log line from each layer for the same request carries the same `trace_id` (for example the .NET line for `/api/maestro/chat/<browser id>` and the coach-builder line "Received SSE request for call_id: <server id>"): that proves the two ids are the same conversation (this closed the loop on PD-137738).

## 6. One request end to end (APM trace)
Take `trace_id` from a failing log line: `get_datadog_trace` (service entry spans first). It shows each hop, its duration and where the error is raised, with the stack trace lines. Cross-check the lines with the code trace.

## 7. Try to disprove it
A different agent (`claim-verifier`) reads the cited lines and tries to refute the cause. List the competing explanations and say what ruled each out. Everything not shown is written as `not_checked` with the exact query for a person.

## 8. Verify live (staging first)
Reproduce the ticket's steps in a browser session the **person signed in** (agent-browser headed or Playwright; never sign in for them; staging writes only with their yes). Capture the failing network call and its trace id, then repeat step 5 and 6 for that request in `env:staging`. A cause is verified when the live request shows the same mismatch the logs and code predicted.

## 9. Record and hand over
Evidence file with every query and result (no personal data), the proposal with cited lines (`quote` on evidence), the run record, the issues found in the process. The fix goes through `shipwright-driver build` with the person's approval; after the fix, repeat step 8 on the fixed build.

## What makes this fast
Code trace and git history cost nothing; Datadog lookups are read-only and short; the logs are used to confirm or kill a theory, not to find one from scratch. On PD-137738 the cause was found in the code and confirmed in the logs within the window the person set.
