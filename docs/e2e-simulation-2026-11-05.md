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
