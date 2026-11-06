# Design: journey verification with Playwright (draft, 2026-11-06)

Status: proposal. Nothing here is built. It is workstream A of `docs/standalone-plan.md`, narrowed to the browser step.

## Problem
Today a UI criterion is checked by the `acceptance-verifier` agent through agent-browser, and `shipwright task criteria-check --result pass` accepts the pass when an evidence file exists and a URL is given (`sw.py`, `criteria-check`). So a pass rests on the model's word: the screenshot proves a page was captured, not that the criterion held, and nothing can re-run it. The H2H and recorded UI runs showed the mechanics working on throwaway repos only. Maestro experiences (chat, forms, roleplay, skill check-in) have no journey at all.

## Idea
Keep agent-browser for what an agent is good at (exploring the live page, finding the elements, reproducing a bug). Make the thing that **gates** a Playwright script whose exit code the CLI records, the same way gates already work. The model writes the script once; running it costs almost nothing and a human can re-run it from the PR.

| Step | Tool | Who | Evidence |
|---|---|---|---|
| Explore the page, find role and label locators | agent-browser (snapshot) | `acceptance-verifier` | none (scratch) |
| Write one spec per criterion | Playwright test (TypeScript) | `acceptance-verifier` | the spec file |
| Run it | `npx playwright test` via the CLI | `shipwright task journey run`, not the model | exit code, trace, screenshots, log |
| Record the result | `criteria-check` | the CLI, from the exit code | recorded with the run id |

## Commands (new)
- `shipwright task journey init --ac N`: creates `.shipwright/journeys/ac<N>.spec.ts` from a template (base URL from the task's recorded access, never hard-coded) and a `playwright.config.ts` kept under `.shipwright/`, not in the repo.
- `shipwright task journey lint --ac N`: static checks that the spec is not vacuous: at least one `expect(`; no `test.skip`, `test.fixme`, `.catch(() => {})`, blanket `{ force: true }` or `page.waitForTimeout` as the only wait; the spec names the criterion number and text in its title; no hard-coded production host.
- `shipwright task journey run --ac N`: runs the spec against the task's recorded environment with trace, screenshot and video on failure, stores output under `.shipwright/evidence/ac<N>/`, and **calls `criteria-check` from the exit code**: 0 is pass with the HTML report as evidence, non-zero is fail. The verifier cannot record a pass by hand for a journey-backed criterion.
- `shipwright task journey red --ac N` (optional, for the `high-risk` route): runs the same spec against the base commit's stack and expects it to fail, proving the spec can fail. It needs a second stack layer, so it is not the default.

Refuse to run against production, as `criteria-check` already does.

## Login: the open decision
`acceptance-verifier` and the chief prompt say a human signs in and nothing stores a password, token or cookie. Playwright's usual `storageState` is a cookie file, which would break that rule. Options:
1. **Attach over CDP (recommended).** `agent-browser` exposes a CDP URL for the session the human signed in to (`agent-browser cdp-url`, `agent-browser connect`). The Playwright config uses `chromium.connectOverCDP(url)` so the script drives that live signed-in browser. No cookie file exists. To verify before relying on it: that the CDP URL is stable for the session, and that Playwright test fixtures work with an attached browser.
2. **A local profile directory** outside every repo (`~/.shipwright/browser/<profile>`, mode 0700, never committed, removed with `shipwright profile remove`). It holds cookies on disk, so it relaxes the rule. Only with the user's explicit decision.

Cookies are per host, not per port, so one signed-in session per stack.

## Where it runs
Against the **local stack** (`shipwright stack up`, verified for .NET and Python from `main`) or a PR preview, never production. The stack uses the shared Dev or Staging database, so journeys are read-only unless the human allows writes.

## Routing and cost
- Only for tasks with `verify: ui` or `full-stack`, and never for the `trivial-safe` route.
- Script writing is the only model cost (one agent pass per criterion); re-running is free, which also makes a failed-then-fixed loop cheap (the existing two-round limit still applies).
- The route budget (`budget.json`) already caps the run.

## PR hand-off
The PR gets a "How to test locally" section: the stack commands, the signed-in session note, and `npx playwright test .shipwright/journeys/ac1.spec.ts` with the base URL variable, plus the trace and report paths. If the human wants the spec kept, it can be moved into the repo's own e2e folder as a normal test.

## Maestro journeys
ai_native has `test-*` skills (coach chat, Ask Maestro, forms, skill check-in, roleplay). They are agent-driven skills, not scripts, and Shipwright has not run them. Plan: for a criterion about a Maestro experience, the verifier reads the matching skill for the steps and expected behaviour and **turns them into a Playwright spec** instead of calling the skill at gate time, so the gate stays deterministic. Their own limits (for example voice speech not verified) go in the PR.

## Build order and "done when"
1. **Mechanics on a throwaway page, no Maestro needed.** Add the three commands; prove with a tiny local static page and a fake spec: a passing spec records `pass` from exit code 0, a failing one records `fail`, a vacuous spec is refused by `lint`, a production URL is refused, and a hand-recorded pass for a journey-backed criterion is refused. Unit tests for all of these. Playwright is not installed here (`playwright` not found; `agent-browser` is). Installing it is a setup step and needs the user's say.
2. **CDP attach check** with a signed-in agent-browser session on the local stack: confirm option 1 works or fall back to asking about option 2.
3. **One real UI ticket** end to end on the local stack: explore, write spec, run, record, PR section. Measure cost and human minutes.
4. **One Maestro journey** (coach chat) converted from its `test-*` skill.
5. **Plant a known bug** in a feature and confirm the journey fails; this belongs to the benchmark (workstream G).

## What this does not solve
- A spec can still test the wrong thing; `lint` and the optional red run reduce that, and a human reading the spec in the PR is the final check.
- Visual and design fidelity stay with `design-compare` and `ux-critic`.
- Voice and audio cannot be checked by a browser script.

## Decisions needed from the user
1. CDP attach (recommended) or a local profile directory.
2. Permission to install Playwright and its browsers on this machine (a large download). This is a one-time step of `shipwright setup` (workstream C of `docs/standalone-plan.md`): setup checks for it, asks, and installs a pinned version of Chromium only. Until setup exists, the same step is done by hand: `npx playwright install chromium`.
3. A real UI ticket and a named person to sign in to the browser session.
