# End-to-end simulation, 2026-11-05

A full delivery run by the real `shipwright:chief` through the driver, on a throwaway repo. It is a SIMULATION: no real ticket, no remote (nothing could be pushed),
and a simulated approver named `sim-approver` answered the checkpoints (the answers were written by the person running the test, labelled as simulated; nothing was recorded
under a real person's name).

**Task:** add `GET /version` returning `{"version": "1.0.0"}` from a module-level constant to a 30-line `http.server` service; keep `/health`.

## What ran, with real agents
`task init` (api verification mode) -> `repo-mapper` (cited knowledge pack, `pack check` accepted) -> surface map (`surface check`, `task surfaces`) -> plan with three alternatives and numbered
criteria -> `plan-reviewer` (fresh context, passed, 4 minor findings folded in) -> checkpoint (plan) -> human approval and access -> `test-author` (failing tests first; `repro-test` recorded
the failure) -> `implementer` -> gate `unit` (run by the chief) -> `api-verifier` (real requests to the locally running service) -> `blast-radius` (level 4: old and new handler compared over 39 method/path
pairs, with a deliberately broken copy proving the check can fail) -> `drift-check` -> `independent-reviewer` (7 mutations all caught by the tests) -> `interrogator` (different model: no proven findings) -> `task done`.

## Checked independently afterwards (not taken from the chief's report)
- the diff is two lines of production code and touches only `app.py` and `test_app.py` (the approved scope);
- `python3 -m unittest -q`: 7 tests pass;
- the new tests against the ORIGINAL `app.py`: 1 failure and 3 errors (so they fail before the change);
- a real `GET /version` returns 200 `application/json`; `/health` is unchanged and `/nope` is 404;
- the evidence files exist.

## Cost
About $2.29 in total for the session (the driver reported $10.57 because it added each resumed leg's cumulative figure together; fixed). Roughly $2 for a two-line change is heavy: a risk tier that
trims verification for tiny changes is on the todo.

## Bugs this run found (all fixed)
1. `task surfaces` could not record a surface map in a repo without a playbook, although `--verify api` made the map mandatory (the chief correctly raised a `blocked` checkpoint and did not bypass its enforcement).
2. `task approve` parsed criteria written inline on one line ("AC1: ... AC2: ...") as a single criterion.
3. The driver added cumulative per-leg costs together.
(Earlier live run on a degreed-assistant clone found: `task init --help` created a task keyed `--help`; `surface check` used the clean clone instead of the worktree.)

## Not shown by this run
A real repo with a playbook through to a finished change; a UI change (browser verification, Figma, UX critic); a cross-repo delivery; a real approver. Those need real tickets and people.

---

# Second simulation: a UI change in a real browser (same day)

Same setup (throwaway repo, no remote, simulated approver `sim-approver`). **Task:** add a Save button to a static plan-card page: label, a `#status` live region that shows "Saved" on click, keyboard operable with a visible focus
outline, and a look that matches design values in a file. The Figma values were SIMULATED (a person wrote them by hand) because the Figma MCP is not authenticated here; the browser, the design comparison and the UX review were real.

**Ran with real agents:** `repo-mapper`, `plan-reviewer` (found one blocking issue: padding written as shorthand could not be matched to the design values; fixed before the human saw the plan), `test-author`, `implementer` (twice), `acceptance-verifier`
(real Chromium via agent-browser, 7 criteria), `design-verifier` (computed styles vs the values file, 7 properties, 0 mismatches at 0px tolerance), `ux-critic`, `independent-reviewer`, `interrogator`. Final state `done`, blast radius level 5.

**The review loop did its job:** both reviewers proved, with mutations, that the static unit tests still passed when the feature was broken. The chief sent that back as a fix brief; afterwards all 17 reported mutations failed the gate.

**Checked independently afterwards:** in a fresh Chromium session the button's computed styles match the values (14px, 600, 8px/16px padding, rgb(26,115,232), 8px radius); Tab focuses the button with a solid 2px blue outline; Enter shows "Saved"; the new tests fail
against the original files (8 failures) and pass now; the change is 10 lines of markup and CSS.

**Cost:** about $3.50 (cumulative session cost; the driver no longer double-counts).

**Finding:** the test-author wrote 238 test lines for a 10-line change and the fix round made it larger. Guidance on proportionality was added to the `test-author` agent.

**Not shown:** a real Figma file, a real repo with a playbook, a cross-repo delivery, a real approver.

---

# Third simulation: a cross-repo, full-stack delivery (same day)

Two throwaway repos with no remote (an `http.server` API on 8801 and a static page on 8802) and the simulated approver `sim-approver`. **Task:** show the service version in the dashboard footer: the API adds `GET /version`; the page fetches it
from the live API and shows "Version unavailable" when it cannot. The two ports are different origins, so the API must send a CORS header: a gotcha the chief had to find on its own.

**Ran with real agents, one delivery record and one task per repo:** `repo-mapper` (x2), `plan-reviewer` (x2), `test-author` (x5), `implementer` (x2), `api-verifier`, `acceptance-verifier` (full stack, real browser), `ux-critic`, `independent-reviewer` (x2),
`interrogator` (x2). Both tasks reached `done`; the delivery record held a 5-clause shared contract (path, status and body, CORS header on `/version` only, the UI's named API base constant, the failure states).

**What the chief did well:** it found the cross-origin requirement itself and asked a batched, well-formed question set with recommendations; it wrote one plan with three alternatives (a same-origin proxy was rejected because `python3 -m http.server` cannot proxy); it built the producer first;
it verified all of loading, success, connection refused, and an API that accepts and never answers (the 3 s timeout), in a real browser with both servers up; it proved its console-error capture works by injecting an error.

**Checked independently afterwards:** API `/version` returns 200 JSON with `Access-Control-Allow-Origin: *`, `/health` has no CORS header; the page shows "Dashboard Version 1.0.0" with the API up and "Dashboard Version unavailable" after the API is killed and the page reloaded; both test suites pass; the new UI tests fail against the original UI.

**Findings**
1. The first resumed leg stopped at the 40-minute per-leg limit while the plan-reviewer's shell commands stalled on a permission classifier. Nothing was lost (the plan and contract were on disk), but the driver could not resume a failed run: added `swdriver resume`.
2. The `ux-critic` found a real product point: the footer reads as one phrase, "Dashboard Version 1.0.0", which could be taken as the Dashboard's own version. Reported to the human as a decision, not changed.
3. Cost about $5.44 for a two-repo change with every agent running (cumulative session cost).

**Not shown:** a real repo with a playbook, a real Figma file, a real approver; the layer skills for the Degreed repos.

---

# Terminal trigger, tested live (same day)

In a plain `claude -p` session with the plugin loaded (no `--agent`, no slash command), the prompt "Use shipwright to deliver SCRATCH-7: add a farewell() function to app.py that returns 'bye'." produced: the `shipwright:ship` skill invoked first, the chief playbook
(`agents/chief.md`) read, `shipwright triage start` run, and a stop at the first human checkpoint with a question in chat (the Jira CLI could not read the made-up key, so it treated the prompt as the description, proposed the `small` tier without setting it, and asked
for the name to record for approvals). 5 turns, about $0.10. This is the intended terminal experience: mention Shipwright with a ticket or request and the full delivery starts in the same session.
