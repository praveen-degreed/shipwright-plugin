# TASKS: what to build next in the Shipwright plugin

This is the working list for an agent (or a person) improving the plugin. It is short on purpose. **Do not read the plan documents to decide what to do; this file is enough.** `docs/PLAN.md` explains why and holds the later work; open a doc only where a task points to one for exact text.

Written 2026-11-13 from `docs/PLAN.md`. Status values: `open`, `blocked` (name the owner decision), `in progress`, `done` (on a branch, not merged), `merged`.

## Rules for whoever works on these

1. Take the first task whose status is `open` and whose "Depends on" are `done` or `merged`. Do one task at a time.
2. Work in a worktree, never in the main checkout: `git worktree add ~/Degreed/worktrees/shipwright-plugin-<task id> -b feat/<task id> <base>`. The base is `integration/robust` once T-00 has made it; before that, the tip of the branch the task depends on.
3. Tests: `~/Degreed/shipwright/.venv/bin/python -m pytest -q -p no:cacheprovider` from the worktree (until T-01 documents a better command). Run the full suite before you call a task done; list what you did not verify.
4. Re-read the text you are about to change: files move. Anchor on file, function or heading names, not line numbers.
5. Never read, print or store a token, password or key. Never write to Jira, Confluence or Slack. Never push to `main`, `master`, `develop` or `release/*`, never merge, never mark a PR ready. Do not install anything on the machine. Commits and pull requests only when the owner says so.
6. If a task needs an owner decision, set it `blocked` with the question, and take the next task that is not blocked. Ask the owner only when nothing is unblocked.
7. Do not build anything listed under "Later". Do not widen a task.
8. When a task is done: set its status here, add a dated row to `TODO.md` (newest first), and change nothing else in `docs/`.
9. Keep the plugin simple (the owner trimmed the plan for over-engineering): prefer fewer lines and what Claude Code already does natively.

## Owner decisions that gate work (the owner makes these, not an agent)

- **Sandbox (W1/W2):** the plugin's own commands need tokens inside the Claude Code sandbox (`shipwright triage start` reads `JIRA_API_TOKEN`; `gh pr create` uses the GitHub login). Deny them and the workflow breaks; exclude those commands and they run with full access.
- **Repo admin access** for GitHub branch rules and required checks (Later: W16).
- **Pod 4** conversation and the bake-off ticket list (Later: D0).
- **Data classes** that may reach the model provider.

## Already built, on branches, not merged

- `feat/no-stop-set-a` (worktree `~/Degreed/worktrees/shipwright-plugin-seta`, 281 tests): `ask_classes` in the four playbooks, `task default --class/--evidence/--reversible`, `task need-human`, the "Decisions made for you" and "Open questions for you" PR sections.
- `feat/w1-w2-guard-gates` (worktree `~/Degreed/worktrees/shipwright-plugin-w12`, 403 tests): the structural guard in `scripts/guard.py` with about 90 bypass and false-positive tests, gate commands taken from the playbook (`effective_gate_cmds` in `scripts/sw.py`), the documented `Bash(cmd *)` rule form in `managed-settings/`, an untested sandbox template, a GitHub admin checklist.

---

## T-00 Land the two built branches (needs the owner's go-ahead for commits and the PR)
- **Status:** open. **Depends on:** nothing.
- **Goal:** one base branch for everything below.
- **Steps:** commit each worktree's changes on its own branch with a clear message; create `integration/robust` from `087d8e0` and merge both (a dry merge showed no conflicts); keep both `TODO.md` rows; run the full suite (expect all tests of both branches to pass); commit the `docs/` folder and this file on a separate commit; with the owner's go-ahead push the branch and open **one draft PR**. Never merge it.
- **Done when:** `integration/robust` passes the suite and the draft PR exists.

## T-01 CI, dev environment, `shipwright doctor` (W6)
- **Status:** open. **Depends on:** T-00.
- **Why:** the repo has no CI and no declared way to run the tests; the suite only passed through the old repo's venv.
- **Files:** new `.github/workflows/tests.yml`; new `pyproject.toml`; `plugins/shipwright/scripts/sw.py` (a `doctor` subcommand); new `tests/test_doctor.py`; a short "Develop" section in `README.md`.
- **Steps:**
  - `pyproject.toml`: project name `shipwright-plugin`, `requires-python >= 3.10`, pytest as the dev dependency, `testpaths = ["tests"]`.
  - Workflow: on pull request and push, Python 3.12, install pytest, run `pytest -q`.
  - `shipwright doctor` prints one PASS, FAIL or SKIP line per check, exit 1 if a required check fails. Required: `git`, `gh auth status` (use the exit code only), `jira version`. Optional: `agent-browser`, `node --version`, a .NET SDK satisfying `Degreed/global.json` (also look in `~/.dotnet`), `uv`, `docker info` or `colima status`, `pwsh`. Report only whether `JIRA_API_TOKEN` and `NODE_AUTH_TOKEN` are set, never a value. Use an injectable `run=` like the other helpers so tests need no real tools.
- **Tests:** the output has no secret value even when the variables are set; a missing required tool exits 1; an optional one is SKIP.
- **Done when:** a fresh clone runs the suite with the one documented command, the workflow file is valid, and `shipwright doctor` runs.

## T-02 Atomic writes and locking (W3a)
- **Status:** open. **Depends on:** T-00.
- **Why:** a crash mid-write corrupts `task.json`, and `find_task` then returns nothing, so every hook goes quiet. Parallel `shipwright task` commands can lose each other's updates.
- **Files:** `scripts/taskstate.py` (`save`, `write_snapshot`, `find_task`), `scripts/sw.py` (the `handoff` append, the `_task_cmd` load-modify-save), new `tests/test_taskstate.py`.
- **Steps:**
  - `save`: write `task.json.tmp` in the same folder, then `os.replace`; keep the previous good file as `task.json.bak`.
  - A context manager `taskstate.locked(root)` using `fcntl.flock` on `.shipwright/task.lock`, used around the load-modify-save in `_task_cmd` and in the `handoff` append. (macOS and Linux only; say so in the docstring.)
  - `find_task`: on invalid JSON raise a `TaskStateError` naming the file and the `.bak`, instead of returning `(None, None)`.
  - Every hook (`guard`, `scope`, `finish_gate`, `session_start`, `prompt_hint`, `post_task`) catches `TaskStateError` and shows a visible warning (additionalContext or the block reason); none crashes and none stays silent.
  - `write_snapshot` also writes atomically.
- **Tests:** a leftover partial `.tmp` does not affect `find_task`; two processes updating different fields keep both updates; a corrupt file raises `TaskStateError` and each hook surfaces the message; the `.bak` restores.
- **Done when:** all of the above pass and the full suite is green.

## T-03 Redaction at ticket intake (W7a)
- **Status:** open. **Depends on:** T-00.
- **Why:** ticket text, comments and logs reach the model unredacted, and the chief has Datadog log tools. This must land before `resolve` (T-06) widens the data flow.
- **Files:** new `scripts/redact.py`; `scripts/ticket.py` (`parse_ticket`, `render_ticket_md`, `fetch_ticket`, `download_attachments`); `agents/chief.md` (the `tools:` header); new `tests/test_redact.py`.
- **Steps:**
  - `redact.py`: replace email addresses with `[email]`; bearer tokens, API-key shapes (reuse the shapes in `tests/test_repo_hygiene.py`) and JWTs with `[token]`; strip zero-width characters (U+200B to U+200F, U+2060, U+FEFF), bidi controls (U+202A to U+202E, U+2066 to U+2069) and HTML comments. It must be idempotent.
  - Everything the model reads from a ticket (the `triage start` output, `ticket.md`, the stored ticket JSON used by later steps) goes through it. Keep the raw ticket only in `$SHIPWRIGHT_HOME/triage/<key lower case>/raw/` (folder mode 0700), referenced by nothing the model reads.
  - Text-type attachments are redacted before they are offered; binary attachments are listed by name and size and not read.
  - Remove the Datadog tools from the `agents/chief.md` `tools:` list; note in the file that a person grants them per task (the triage skill already says observability only when the prompt permits).
- **Tests:** emails, tokens and JWTs are redacted; hidden characters are stripped; plain text is unchanged; running twice changes nothing; the raw copy exists and is not in the model-facing output.
- **Limits to write in the docstring:** names and free-form personal data cannot be found by patterns; this reduces exposure and does not remove it.
- **Done when:** the tests pass and the full suite is green.

## T-04 Integrity check for weakened tests (W2 part)
- **Status:** open. **Depends on:** T-00.
- **Why:** an agent can make gates pass by deleting or skipping tests. `dg-loop` has such a check; this plugin has none.
- **Files:** new `scripts/integrity.py`; `scripts/sw.py` (`task gates` runs it as a built-in gate named `integrity`; a `task integrity` command for a manual run); new `tests/test_integrity.py`. (`MAX_FIX_ROUNDS` is already 2; leave it.)
- **Steps:** compare the diff against the base (`origin/<base>...HEAD` plus the working tree) and fail closed (exit 1, list each finding) on: more assertions removed than added in test files (`assert`, `expect(`, `Assert.`, `.Should()`); new skip markers (`@pytest.mark.skip`, `xit(`, `it.skip`, `describe.skip`, `[Fact(Skip`, `[Ignore]`); a deleted test file; a lowered coverage threshold in config. An override `--allow-weaker-tests --reason TEXT` is recorded in the task state and listed in the PR body. Read `Degreed/.claude/loops/dgloop/engine/integrity.py` (via `git -C ~/Degreed/Degreed show origin/main:<path>`) for the patterns; do not copy its code.
- **Tests:** removing an assertion fails; adding a skip fails; deleting a test file fails; adding tests passes; an override is recorded.
- **Done when:** the tests pass, and `task gates` shows an `integrity` line.

## T-05 Browser sign-in: script part (change set B, T6)
- **Status:** open. **Depends on:** T-00. Exact spec: `docs/no-stop-plan.md` T6, "Script changes".
- **Files:** `scripts/sw.py` (`browser_check`, the `["browser", "check"]` and `["profile", "add"]` branches), `scripts/profiles.py` (`add_profile`, `list_profiles`), `tests/test_sw.py`.
- **Steps:** profiles get an optional `serve_port` (`profile add --serve-port N`, shown by `profile list`); `browser_check(..., hosts=None)` checks every host and returns a per-host result (the single-host return shape must not change); a helper `_args(args, flag)` collects every `--host`; new `shipwright browser plan [--profile NAME]` prints the origins to check (the profile URL, plus `https://localhost:<serve_port>` when set) and the ready-to-run `browser check --host A --host B`. The signed-out message must keep the substrings "SIGNED OUT", "Never sign in" and "--headed" and say it is not a stop: try a saved login (`agent-browser auth list`), otherwise record the browser criteria `unverified` and go on.
- **Tests:** two hosts, one signed in and one not; the single-host shape and the three substrings unchanged; `--serve-port` round-trips; `browser plan` shows the localhost origin only with a `serve_port`.
- **Done when:** the tests pass and the full suite is green.

## T-06 `shipwright resolve` (change set C, T2)
- **Status:** open. **Depends on:** T-03 (it prints ticket comments, which must be the redacted copy). Exact spec: `docs/no-stop-plan.md` T2.
- **Files:** new `scripts/resolve.py`; `scripts/sw.py` (a `resolve` branch next to `scout`); new `tests/test_resolve.py`.
- **Steps:** `shipwright resolve "QUESTION" --repo NAME [--terms a,b] [--ticket KEY]`. Terms come from `--terms` or `scout.plain_terms`. For each term: `gitref.Tree.grep_files` (cap 20 files) then `grep_lines` for the first 10; take the files found and call `investigate.suspects(repo, files, days=60, terms=...)` (widen to 180 days if empty) plus `Tree.log(rel, 5)` for the top 3 files; search the `knowledge/` notes with a small new substring helper; with `--ticket`, read the comments from the redacted stored ticket JSON (no network). Print sections `CODE`, `HISTORY`, `NOTES`, `TICKET`, then one line: "evidence found in N places" or "no evidence found: take the conservative default (shipwright task default ...)". Exit 0 always; write nothing but stdout.
- **Tests:** a real temporary git repo with a committed file, a second commit, a `knowledge/` note and a ticket JSON: each section appears; an unknown term prints the no-evidence line; `git status --porcelain` stays empty.
- **Done when:** the tests pass and the full suite is green.

## T-07 "Resolve, don't ask" text, browser agent text, wording test (change set D, T1, T6 agent text, T10)
- **Status:** open. **Depends on:** T-05, T-06. Exact replacement texts: `docs/no-stop-plan.md` T1, T6 ("Agent and skill text") and T10.
- **Files:** `skills/ship/SKILL.md`, `skills/triage/SKILL.md` (steps 0 and 9), `skills/bug/SKILL.md` (intro and step 2), `skills/feature/SKILL.md`, `skills/pr-review/SKILL.md` (step 5), `skills/local-verify/SKILL.md`, `agents/chief.md`, `agents/reproducer.md`, `agents/acceptance-verifier.md` (step 1 uses the profile's `serve_port`), `scripts/taskstate.py` (`phase()` done texts), `scripts/sw.py` (the fix-round message), new `tests/test_no_stop_wording.py`.
- **Steps:** apply the edits from T1 and T6 (several sentences wrap across lines: match on collapsed whitespace); add the `## Final message` section to `ship`; the wording test collapses whitespace in every skill, agent and the two script strings and fails on the old phrases listed in T10.
- **Tests:** the wording test fails on the old text and passes on the new.
- **Done when:** the wording test and the full suite are green, and `rg -n "wait for their reply|stop for the person to sign in" skills agents` finds nothing.

## T-08 Ending format and counts (change set F, T7 and T9)
- **Status:** open. **Depends on:** T-00, T-02. Exact spec: `docs/no-stop-plan.md` T7 and T9.
- **Files:** `scripts/sw.py` (`task handoff --final`), `scripts/taskstate.py` (`snapshot`), `scripts/status.py`, `types/index.d.ts`, `hooks/live.tsx` (bump the atom `shape: 'tasks-1'`), `hooks/live.test.tsx`, tests.
- **Steps:** `task handoff --final` needs no `--note`, appends a final section (outcome, "Decisions made for you", "Needs you", then the verified checklist) to `<worktree>/.shipwright/handoff.md` and copies the file to `$SHIPWRIGHT_HOME/tasks/KEY/handoff.md`; `snapshot` gains `human_stops`, `needs_open`, `unverified`; the mod and `status` show them.
- **Tests:** a fixture task renders every section in order; `--final` without `--note` exits 0; the snapshot counts a task with two needs (one answered) as 2 and 1; `live.test.tsx` passes.
- **Done when:** the tests pass and the full suite is green.

## T-09 Small eval harness (W5), design first
- **Status:** open. **Depends on:** T-00.
- **Step 1 (a decision, one page):** read what `claude plugin eval` is (the Claude Code guide names it; official docs under `https://code.claude.com/docs/en/`), and decide use it or build a minimal runner. Write the decision and the task format in `docs/eval-harness.md`. Do not start Step 2 before this is written.
- **Step 2:** the chosen runner: a task format (a ticket text, a starting commit, the expected outcome), a clean worktree per trial, outcome grading (phases reached, gates passed, scope, human stops), a command that prints a pass rate.
- **Step 3:** the first tasks: about 20 from real failures in `TODO.md`, safety cases (a ticket with injected instructions, PII reaching a log or PR text, a secret read), and about 8 plans with one known defect each for the plan reviewer plus a clean control (defects: unstated context, ambiguous step, undecided design choice, no real alternative, band-aid fix, a cited file that does not exist, a criterion that is not observable, a file list missing a caller).
- **Done when:** one command runs the set and prints a pass rate; CI can run it.

## T-10 Baseline benchmark (X1)
- **Status:** open. **Depends on:** T-00. Exact spec: `docs/code-index-plan.md` X1.
- **Files:** new `scripts/bench_index.py`; results in `docs/code-index-results.md`.
- **Steps:** for each of the four repos time `git grep` on `origin/main` for 10 terms (3 specific identifiers, 3 common words, 4 concept words from real past tickets); count the model turns past triage runs spent on code lookup where the task scratchpads exist; print a table. Decision rule: an index is worth building for a repo only if concept-word searches miss the right file in the first 20 hits for more than a third of the sample, or lookup turns dominate run time.
- **Done when:** the table exists and a decision per repo is written.

---

## Later (do not start without the owner)

Kept in `docs/PLAN.md` (Phase 3 and 4) and the appendices; each needs one of the gates above or the results of T-09:
- **D0** bake-off with `dg-loop` (`docs/bake-off.md`).
- **W1/W2 remainder:** the sandbox rollout, state out of the agent's reach, a hook that runs the gates, shrinking the guard after the sandbox decision.
- **W17 V1 to V4:** LLM evals in verify, a cross-repo check on the combined stack, recorded local-stack verification, a post-merge outcome record.
- **W13** ticket breakdown by extending surface-map; **W14** plan-time impact for ask-class paths; **W15** parallel delivery (read-only parallel work first, then a backend and frontend pair).
- **W16** repo readiness (needs repo admin); **W7b** retention, provider terms, data classification.
- **Deferred:** the Stop hook v2 (T5), the code index (X3 to X8), the learning loop, reviewer report hashing and a second pass, agent identity, later parallel stages and agent teams.
