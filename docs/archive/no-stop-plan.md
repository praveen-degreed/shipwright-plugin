# Plan: Shipwright resolves its own questions and stops only when it must

> Appendix of `docs/PLAN.md`, the single source of truth. If this file disagrees with PLAN.md, PLAN.md wins.

Written 2026-11-13. Technical build plan. Every task names the files, the skill, hook, agent or script to change, the exact behavior, tests and a done-when check. Status: change set A (T3, T4, T8) is built on branch `feat/no-stop-set-a` (worktree `~/Degreed/worktrees/shipwright-plugin-seta`, 280 tests, uncommitted); everything else is open. Line numbers were dropped from this file because set A moved them: anchor by file, function or heading name, and re-read the text before editing. A fresh-context read on 2026-11-13 found the first version of T1, T2, T5, T6, T7, T9 and T11 not buildable as written; they were rewritten. **Built differences (set A):** `task default` without `--class` is treated as `other`, but a question whose wording points at an ask-class (auth, schema, prompts, privacy, production, deploy, merge words) also needs `--evidence`, so leaving the class out does not skip the rule; `need-human` requires `--evidence` for every class; the Degreed `ask_classes` have auth, schema and prompts only (no privacy paths found), and auth now includes `Degreed.IdentityService/*` (134 files at the repo root) next to `trunk/Degreed.Identity*` and `Degreed.IdentityService/*`.

## 0. Read this first

**State check (Verified 2026-11-13, after the cleanup landed).** HEAD is `087d8e0` on branch `chore/remove-driver-cost-slack-jira-epics`, version 0.9.0, tests 277 passed. The unattended side is gone: `driver/`, `bin/shipwright-driver`, cost accounting, the Slack bridge, the Jira listener, epics, checkpoints, the notes gate and the subagent budget are removed. Anchors re-checked against the new code and unchanged: `skills/ship/SKILL.md` (the ask-and-wait bullet), `skills/triage/SKILL.md` steps 0 and 9, `agents/reproducer.md` (the STOP rules), `agents/chief.md` "How you run", `scripts/sw.py` `browser_check`, `sub == "default"`, `pr_body`, and `scripts/finish_gate.py` `decide` (blocks once, then allows on `stop_hook_active`). So tasks T1 to T11 apply as written; T12 is final. With no unattended path, "cannot ask" now means "running as a subagent".

**Evidence labels.** Verified = read in the code or run. Assumed = inferred, check first.

## 1. The problem, with where it comes from

Reported symptoms: the run stops waiting for input at browser validation; questions the code could answer reach the person; the ending is a list of verified and unverified items and then waits.

Root causes in this codebase (all Verified by reading, none from a run transcript):

| # | Cause | Where |
|---|---|---|
| C1 | Interactive sessions are told to ask and wait at each checkpoint | `skills/ship/SKILL.md` ("Ask the human in chat. At each human checkpoint ... wait for their reply"); `agents/chief.md` ("How you run", first bullet) |
| C2 | Triage collects questions, asks, waits; defaults are taken only when it "cannot ask" | `skills/triage/SKILL.md` step 9 |
| C3 | Preflight puts a sign-in request into that waiting batch | `skills/triage/SKILL.md` step 0 |
| C4 | The reproducer is told to stop when signed out, and a `blocked` result returns to triage | `agents/reproducer.md` (session check paragraph and Rules); `skills/bug/SKILL.md` step 2 |
| C5 | The preflight checks only the saved profile's URL (staging); a UI fix is verified on `https://localhost:<port>`, where cookies are separate | `scripts/sw.py` `browser_check`; `agents/acceptance-verifier.md` step 2 |
| C6 | The Stop hook blocks once, then allows (`stop_hook_active`), so the agent can end a turn with work unfinished | `scripts/finish_gate.py` `decide` |
| C7 | Other ask or stop points: full-stack "ask the human how to run it"; fix-round `ESCALATE` "stop and tell the human" | `agents/chief.md` (verify step 3; "When something fails") |
| C8 | The ending is specified as "what changed, the evidence, what was not verified" | `skills/ship/SKILL.md` step 2.4; `skills/pr-review/SKILL.md` step 5; `agents/chief.md` ("State and hand-off") |

Already in the codebase and reused: `shipwright task default --question --chose [--changes-scope]` (`scripts/sw.py`, branch `sub == "default"`; stored in `t["defaults"]`; rendered by `pr_body` as "Defaults taken", scope-changing first; counted in `taskstate.snapshot`; tested in `tests/test_sw.py`). `acceptance-verifier` already records `unverified` and goes on. `bug` and `feature` skills already say to record a UI criterion `unverified` and go on.

## 2. The behavior to build

**R1. Resolve, don't ask.** For any question, in this order: (1) the code and its history (callers, tests, `git log`, `git blame`); (2) the ticket's comments and linked tickets; (3) the repo's `CLAUDE.md`, standards, and the knowledge notes; (4) a run (a test, the local stack, a read-only request). If that settles it, record the answer and evidence. If not, take the most conservative reversible option, record it, and go on.

**R2. Ask-classes.** Ask the person only for a decision that is hard to undo or that the code cannot make safe: authentication or authorization, schema or data migration, prompts or guardrails, personal data or privacy, production, deploy, merge, or a product choice nothing in the sources decides. Ask once, in one message, and keep working on the default; fold the answer in when it arrives.

**R3. Never wait on access.** A signed-out browser, a missing stack or an expired token is recorded and routed around, never waited on.

**R4. The ending reports outcome and decisions.** Final message: (1) outcome or the one thing blocking; (2) decisions made for the person, each with choice, evidence and how to change it; (3) only what the person must do, with the exact command. The verified and not-verified checklist lives in the PR body and `handoff.md`, not in chat.

**R5. A stop is a recorded event.** An agent may end a turn with the task unfinished only if it recorded why (`need-human` with a class, or an exhausted fix round). Everything else is blocked by the Stop hook.

## 3. Task list

Legend: Type is skill, agent, hook, script, config or test. Effort S (under half a day), M (a day), L (several days). All paths are relative to `plugins/shipwright/` unless they start with `tests/` or `docs/`.

### T1. Rule text in the skills, agents and two messages (skill, agent and script text) — S

**Edits (re-read each anchor first; several sentences wrap across lines, so match on collapsed whitespace).**
- `skills/ship/SKILL.md`: the bullet that starts "**Ask the human in chat.**" continues onto the next line ("Ask only at triage, once, in one batch ..."): replace both lines with the R1 and R2 text below. In "## 2. Start" item 4, replace "then hand off: what changed, the evidence, what was not verified." with "then hand off as in Final message below." Create the section `## Final message` (it does not exist yet) before `## Rules that always hold`, holding R4.
- `agents/chief.md`, "How you run": rewrite the Interactive bullet to point at R1 and R2 and the Checkpoints bullet to "Checkpoints are only decisions in an ask-class; the PR is where the person reviews". "Verify after every worker" step 3: replace the `full-stack` sentence ending "ask the human how to run it" with "verify each side on its own (`api-verifier`, then `acceptance-verifier`) and list the gap in the PR". "When something fails": replace "Exit 3 (ESCALATE): stop and tell the human what still fails and why" with "Exit 3: the fix rounds are used. Finish every independent part, write what you tried, what still fails and your best next step into the handoff, record `shipwright task need-human --class stuck --question ... --default ... --evidence ...`, then stop". "State and hand-off": replace the "Hand off: what changed per repo, the evidence ..., what was not checked" sentence with "Hand off in the order of the Final message rule in `shipwright:ship`".
- `skills/triage/SKILL.md` step 0 (preflight) and step 9 (ask): replace with the texts below.
- `skills/bug/SKILL.md` intro: replace "Ask only at triage, once (" with "Resolve before you ask (the rule in `shipwright:ship`). Ask only at triage, once, and only for what is hard to undo or that the code cannot make safe (". Step 2 is T6.
- `skills/feature/SKILL.md`: add one line after the `# Feature` heading pointing at the rule; in step 1, restrict the sentence that sends everything unknown to "one batch of questions now" to ask-classes ("everything else is resolved or defaulted").
- `skills/pr-review/SKILL.md` step 5: replace "**Stop** with the PR link, what was verified, and what was not." with "**Stop** with the PR link, led as in the Final message rule of `shipwright:ship`; the verified and not-verified detail goes in the PR body."
- `scripts/taskstate.py`, `phase()`: the two "Done:" texts end with "Give the PR link, what was verified and what was not." (and a variant): end them with "Give the PR link, led as in the Final message rule of `shipwright:ship`."
- `scripts/sw.py`, the `fix-round` branch: the ESCALATE message says "Stop and report to the human what still fails and why." Replace the sentence with "Record `shipwright task need-human --class stuck ...`, write what you tried and your best next step into the handoff, finish every independent part, then stop."

**Text to insert (R1 and R2) in `ship`:**
"**Resolve, don't ask.** A question is answered by looking. In this order: the code and its history (callers, tests, `git log`), the ticket's comments and linked tickets, the repo's `CLAUDE.md`, standards and the knowledge notes, then a run (a test, the local stack, a read-only request); `shipwright resolve` does the first steps in one command. If that settles it, record the answer and its evidence in the scratchpad and go on. If not, take the most conservative reversible option, record it with `shipwright task default --question ... --chose ... [--class C --evidence E]`, and go on; the PR lists these so the person can change one. Ask the person only for a decision that is hard to undo or that the code cannot make safe: authentication or authorization, schema or data migration, prompts or guardrails, personal data, production, deploy, merge, or a product choice nothing in the sources decides. Record it with `shipwright task need-human`, write the question once in one message, and keep working on the default; apply the answer when it arrives. Never end a turn to ask 'shall I continue' or to report progress."

**Text for triage step 0:** "0. **Preflight, before anything that needs a browser:** run `shipwright browser plan`, then `shipwright browser check --host A --host B` for the origins it prints. SIGNED OUT is not a stop and not a question: note it in the proposal, try a saved login (`agent-browser auth list`), and carry on; the browser steps use the fallbacks in the reproducer and acceptance-verifier. Put one line in your final report telling the person how to sign in once. Never sign in for the person."

**Text for triage step 9:** "9. **Resolve, then ask once.** Every question gets an answer from looking first (see Resolve, don't ask in `shipwright:ship`): write the answer and its evidence in the proposal. If looking does not settle it, take the most conservative reversible option with `shipwright task default --question TEXT --chose TEXT` (add `--changes-scope` when the default adds or drops a repo, a layer or part of the fix, and `--class` and `--evidence` for an ask-class decision), and go on; defaults lead your report and the PR body. Only an ask-class decision goes to the person: record it with `shipwright task need-human`, write all of them in one message, and keep working on the default; fold the answer in when it arrives. If you cannot ask (you are a subagent), take the default for these too. After triage there are no more questions and no approvals."

**Done when.** `tests/test_no_stop_wording.py` (T10) passes and the banned phrases are gone from `skills/`, `agents/`, `scripts/taskstate.py` and `scripts/sw.py`.

### T2. `shipwright resolve`, one command that checks the code for the answer (script) — M

**Why.** Today "check the code" is prose. One command makes it the cheap first move and saves model turns.

**Files.** New `scripts/resolve.py`; wire into `scripts/sw.py` `main` following the existing `scout` branch (`a[:1] == ["scout"]`). Reuse what exists (Verified): `gitref.Tree` (`grep_files(term)`, `grep_lines(rel, patterns, per)`, `log(rel, n, fmt)`, reading `origin/main` after `fetch_main`), `investigate.suspects(repo, files, days, terms, limit, run=)` (it **requires a file list**: `--terms` only ranks commits), `scout.plain_terms(text, limit)` for term extraction, `sw.find_repos()` for repo name to clone path. There is no existing knowledge search, no blame helper and no offline ticket reader: write small ones in `resolve.py`.

**Interface.**
```
shipwright resolve "QUESTION TEXT" --repo NAME [--terms a,b,c] [--ticket KEY]
```
**Algorithm.**
1. Terms: `--terms`, else `scout.plain_terms(question)`.
2. Code: for each term `Tree.grep_files(term)` (cap 20 files), then `Tree.grep_lines(rel, [term])` for the first 10 files; print `path:line  excerpt`.
3. History: take the files from step 2 and call `investigate.suspects(repo, files, days=60, terms=terms)`; if it returns nothing, repeat with `days=180`. Also `Tree.log(rel, 5)` for the top 3 files.
4. Notes: read every `knowledge/**/*.md`, print the note path and the matching line for any term (new helper, a plain substring search).
5. Ticket: with `--ticket`, read comments from `$SHIPWRIGHT_HOME/triage/<key in lower case>/ticket.json` (written by `shipwright triage start`; its `--out` can change the place); no network call. Print matching comment lines.
6. Print sections `CODE`, `HISTORY`, `NOTES`, `TICKET`, then one line: "evidence found in N places" or "no evidence found: take the conservative default (shipwright task default ...)". It gathers; the model decides. Exit 0 always. It writes nothing except stdout.

**Tests.** `tests/test_resolve.py` with a real temporary git repo (no monkeypatching of `subprocess`): a committed file containing a term, a second commit touching it, a `knowledge/` note, a `ticket.json`; assert each section appears, the no-evidence line appears for an unknown term, and `git status --porcelain` stays empty afterward (it never writes).

**Done when.** The R1 text names `shipwright resolve` as the first step of the ladder.

### T3. Decision records carry class and evidence (script) — S

**Files.** `scripts/sw.py` branch `sub == "default"`; `scripts/sw.py` `pr_body` (the "Defaults taken" block); `scripts/taskstate.py` `snapshot`.

**Change.**
- Add optional flags `--class auth|schema|prompts|privacy|prod|deploy|merge|product|other` and `--evidence TEXT` and `--reversible yes|no` to `task default`. Store them in the same `t["defaults"]` entry next to `question`, `chose`, `changes_scope`. Old entries without them keep rendering.
- Rename the PR heading from "Defaults taken (nobody could be asked; the person should confirm)" to "Decisions made for you (change any of these on the PR)" and render each as `- [class] question: chose X; evidence: Y; to change: Z`. Keep sorting scope-changing first. `tests/test_sw.py` asserts the old heading text "Defaults taken": update that assertion in the same change.
- Refuse (exit 2, one-line message) a default for an ask-class (T8) when `--evidence` is missing, so the agent has to show what it checked.

**Done when.** A unit test creates two defaults, one ask-class without evidence (refused) and one with, and checks the PR body section and the snapshot count.

### T4. `shipwright task need-human`, the only legitimate reason to stop (script) — M

**Files.** `scripts/sw.py` `_task_cmd` (new `sub == "need-human"`); `scripts/taskstate.py` (new field `need_human: []` in `new_task`, helper `open_needs(t)`).

**Interface.**
```
shipwright task need-human --class CLASS --question TEXT --default TEXT [--evidence TEXT]
shipwright task need-human --answer N --text TEXT        # records the person's answer, closes entry N
```
**Behavior.**
- `CLASS` must be an ask-class (T12) or `stuck` (fix rounds exhausted) or `access-unrecoverable` (reserved; see T6 and use sparingly).
- Appends `{n, class, question, default, evidence, at, status: "open"}`, and also writes the same default through `task default` so the work continues on it.
- Prints exactly: "Recorded. Write this question once, in one message, and keep working on the default. Apply the answer when it arrives."
- Validation: `auth`, `schema`, `prompts`, `privacy` classes are cross-checked with `scripts/route.py` `RISKY` triggers and the playbook `ask_classes` globs against the files changed so far (`git diff --name-only`); a class that matches no changed or planned path prints a warning "no changed file is in this class: consider a default" (warning only).

**Done when.** The Stop hook (T5) reads `open_needs`; tests cover record, answer, class validation.

### T5. Stop hook v2: block idle stops, allow recorded dead ends (hook) — M

> **DEFERRED (2026-11-13, `PLAN.md` Phase 4).** Build it only if the counts from set F (T9) show that stops continue after sets A to D. The text below stays as the spec.

**Ownership:** T5 owns `scripts/finish_gate.py`. W2's harness-run gates must use a separate hook (undecided which), not this file. Check first whether a native `prompt` or `agent` hook handler can replace the regex ask detector (S1).

**Files.** `scripts/finish_gate.py` `decide`; new `tests/test_finish_gate.py`; `scripts/taskstate.py` (counter `stop_blocks`). `hooks/hooks.json` is unchanged (the Stop entry already runs this script).

**Today (Verified).** `decide`: if `stop_hook_active` return None; find the task; `taskstate.refresh_repo_review(t, root)`; `unmet(t)`; block with the reasons. The existing test `test_finish_gate_blocks_once_and_loop_guard_allows` in `tests/test_sw.py` asserts exactly that (first call blocks, `stop_hook_active` allows). **Delete that test and replace it with the new file in the same change.**

**New logic.**
```python
MAX_BLOCKS = 3                                      # per phase and per kind (ask / idle)
STUCK = ("stuck", "access-unrecoverable")
ASK_RE = re.compile(r"(\?\s*$)|\b(shall i|should i|do you want|would you like|let me know|waiting (for|on)|awaiting|please confirm|need your input)\b", re.I)

def decide(event):
    root, t = taskstate.find_task(event.get("cwd") or os.getcwd())
    if not t or t.get("status") != "active": return None
    if any(n.get("class") in STUCK for n in taskstate.open_needs(t)): return None       # a recorded dead end may stop
    taskstate.refresh_repo_review(t, root)                                               # kept from today's code
    reasons = taskstate.unmet(t)
    if not reasons: return None
    phase, nxt = taskstate.phase(t)
    asks = bool(ASK_RE.search(last_assistant_tail(event.get("transcript_path"))))
    key = "%s:%s" % (phase, "ask" if asks else "idle")
    n = t.setdefault("stop_blocks", {}).get(key, 0)
    if n >= MAX_BLOCKS: return None                                                      # the loop guard: never trap a session
    t["stop_blocks"][key] = n + 1; taskstate.save(root, t)
    why = "You ended a turn with the task unfinished (phase: %s). " % phase
    if asks:
        why += ('Do not ask. Look first: `shipwright resolve "<question>"`. If it is still open and not an ask-class, record '
                '`shipwright task default ...` and continue. If it is an ask-class, `shipwright task need-human ...` and continue on the default. ')
    why += "If the person asked you something else, answer it and then continue the task. Next: %s\nReasons:\n- %s" % (nxt, "\n- ".join(reasons))
    return {"decision": "block", "reason": why}
```
- `stop_hook_active` is **no longer a pass**: the counter is the loop guard. Confirm in https://code.claude.com/docs/en/hooks that Claude Code does not need the flag honored to avoid an endless loop; if it does, honor it only when `n >= 1`.
- An open **ask-class** need does **not** permit an idle stop: the work continues on the default. Stops are allowed at `done`, for a recorded `stuck` or `access-unrecoverable` need (T4), or after `MAX_BLOCKS`. There is no `escalated` field; the `stuck` need replaces it (T1 makes the chief record it).
- `last_assistant_tail(path)`: **Assumed shape, confirm first.** Open one real transcript under `~/.claude/projects/*/` and check: each line is JSON; assistant turns have `"type": "assistant"` and `message.content` a list of blocks with `{"type": "text", "text": ...}`. Read the last 200 lines, join the text blocks of the last assistant entry, return its last 400 characters; return "" on any error (a missing or corrupt path must not crash the hook).

**Tests** (`tests/test_finish_gate.py`, using `taskstate.save` fixtures as the old test did): (a) no task: None; (b) an unmet task with no ask text: blocks 3 times, the 4th call is None; (c) an open ask-class need does not allow a stop with unmet work; (d) an open `stuck` need allows it; (e) a last message ending "Shall I continue?" blocks with the "Do not ask" text up to `MAX_BLOCKS`, then allows; (f) a missing or corrupt `transcript_path` does not raise; (g) a done task is None.

**Risk.** A false block annoys the person; the cap and the "answer something else" sentence limit that. Track blocks per run (T9) before raising `MAX_BLOCKS`.

### T6. Browser sign-in without stops (script, config, agent text) — M

**Files.** `scripts/sw.py` (`browser_check`, the `["browser", "check"]` branch of `main`, the `["profile", "add"]` branch), `scripts/profiles.py` (`add_profile`, `list_profiles`), `skills/triage/SKILL.md` step 0 (text in T1), `agents/reproducer.md`, `agents/acceptance-verifier.md` (step 1 "Serve the branch"), `skills/bug/SKILL.md` step 2, `skills/local-verify/SKILL.md`.

**Script changes.**
1. `profiles.py`: `add_profile(name, url, user, org="", session="", note="", make_default=False, serve_port="")` stores `serve_port` when given. The `profile add` branch in `main` calls it positionally today: pass `serve_port=_arg(a, "--serve-port", "")` as a keyword. `list_profiles` already passes extra fields through; `profile list` appends ` [serve port N]`.
2. `browser_check(profile="", host="", run=subprocess.run, hosts=None)`: with `hosts` (a list), run today's single-host logic per host using the same session and return `{"signed_in": all, "results": {host: bool}, "text": "<one line per host>"}`. Without `hosts` the return shape is unchanged. The signed-out text must keep the substrings "SIGNED OUT", "Never sign in" and "--headed" (asserted by `test_browser_check_says_signed_out_and_never_signs_in` in `tests/test_sw.py`). New wording: "SIGNED OUT on URL (session S). Not a stop: try a saved login (`agent-browser auth list`), otherwise record the browser criteria unverified and go on. Never sign in for the person; to fix once: `agent-browser --session S --headed open URL/account/login`, or save a login with `agent-browser auth save`."
3. CLI: `_arg` returns only the first value. Add a helper `_args(args, flag)` returning every value after each occurrence of the flag (`[args[i + 1] for i, x in enumerate(args) if x == flag and i + 1 < len(args)]`); the `browser check` branch collects `--host` values with it and passes `hosts=` when there is more than one. Exit 0 if all are signed in, else 1.
4. New `shipwright browser plan [--profile NAME]`: prints the origins a run should check, one per line: the profile's `url` (staging) and, when the profile has `serve_port`, `https://localhost:<serve_port>`; then the ready-to-run command `shipwright browser check --host A --host B`. It needs no task and no playbook (the playbook's `ui_paths` are file suffixes and only fe-workspace has them, so they cannot drive this).
5. `agents/acceptance-verifier.md` step 1 currently says to pick "a free port (not 44300 ...)": change it to "use the profile's `serve_port` when `shipwright profile list` shows one (a fixed port keeps a saved login matching); otherwise a free port that is not 44300". The fe-workspace playbook `local_env` uses a different port scheme (stack slots); leave it alone.

**Agent and skill text.**
- `agents/reproducer.md`: replace "report `blocked: the session <name> is not signed in` with that URL and stop for the person to sign in (never type a credential)" and the Rules sentence "If you land on a login page, STOP and report `blocked: the session is not signed in`" (it wraps across two lines) with the ladder: (1) a saved login (`agent-browser auth list`, then `agent-browser auth login NAME`); (2) another surface showing the same symptom (a read-only API request, an existing test, `shipwright stack main --ticket KEY`); (3) only then report `blocked: the session is not signed in` with the fallbacks tried and the one command that fixes it. Add: "`blocked` ends your job, not the run."
- `skills/bug/SKILL.md` step 2: `not_reproduced` still returns to triage. `blocked` does not stop the run: go on to the worktree; the failing test written first (`shipwright task repro-test PATH --run "<cmd>"`) is the reproduction (a test that passes before the fix still sends the work back to triage), and the PR lists the browser reproduction as not done.
- `agents/acceptance-verifier.md`: where it says to record `unverified` with the reason "needs a one-time sign-in", first try another route to the same proof (a rendered-component test of the criterion, a real API request, the local stack) and record `pass` only if it really shows what the criterion says; otherwise `unverified` with the one-time fix, then the next criterion. Never wait.
- `skills/local-verify/SKILL.md`: add "cookies are per host, so check every origin up front (`shipwright browser plan`)".

**Tests** (`tests/test_sw.py`): two hosts, one signed in and one signed out, give `signed_in` false and a per-host result; the single-host return shape and the three asserted substrings are unchanged; `profile add --serve-port 44350` round-trips through `profile list`; `browser plan` prints the localhost origin only for a profile with `serve_port`.

**Done when.** A run with a signed-out localhost origin finishes with `unverified` criteria and a draft PR, with no stop.

### T7. Ending format and `handoff.md` generated from state (script and skill) — S

**Files.** `scripts/sw.py` (the `handoff` branch of `_task_cmd`), `skills/ship/SKILL.md`, `skills/pr-review/SKILL.md`.

**Today (Verified).** `task handoff` requires `--note TEXT` and appends a dated line to `<worktree>/.shipwright/handoff.md`; `scripts/session_start.py` reads its tail and `scripts/status.py` checks it exists. `skills/bug/SKILL.md` and `skills/feature/SKILL.md` also tell the model to write `$SHIPWRIGHT_HOME/tasks/KEY/handoff.md` by hand.

**Change.** `shipwright task handoff --final` (no `--note` needed; skip that check when `--final` is given) appends a final section to the same worktree file and copies the whole file to `$SHIPWRIGHT_HOME/tasks/KEY/handoff.md`, so the two paths hold the same text instead of competing. The section, in order: outcome (PR URL or the blocker); "Decisions made for you" (from `t["defaults"]`, rendered with `decision_line` from set A); "Needs you" (open `need_human` entries, and unverified criteria with the one-time fix command); then the verified checklist (gates, criteria checks, reviews, blast radius). The R4 order of the chat message is an instruction in the skills; a script cannot enforce it.

**Tests.** A fixture task with a default, an unverified criterion and an open need renders every section in order; with none, "Needs you" says "nothing"; `--final` without `--note` exits 0; the task-folder copy equals the worktree file.

### T8. Ask-class paths per repo in the playbooks (config) — S

**Files.** `playbooks/fe-workspace.json`, `Degreed.json`, `degreed-coach-builder.json`, `degreed-assistant.json`; loader `playbook_for` in `scripts/sw.py` and `scripts/capabilities.py`.

**Change.** New key `ask_classes`: `{class: [globs]}`. Starting values from the 2026-11-13 repo investigation (Reported; verify each path exists on main before committing):

| Repo | auth | schema | prompts | privacy |
|---|---|---|---|---|
| Degreed | `trunk/Degreed.Identity*/**`, `trunk/Degreed.Mcp/**`, `Degreed.Authorization/**`, `Degreed.JwksService/**` | `trunk/Degreed.SqlDb/**` | `trunk/Degreed.Agents/**`, `trunk/Degreed.AgentService/**`, `**/*.Prompt.cs`, `trunk/Degreed.GenAI/**` | none defined yet (no dedicated masking module found) |
| degreed-coach-builder | `backend/app/**/internal_auth*`, any edit adding to `UNAUTHENTICATED_PATHS` | none (Redis) | `backend/app/llm/**`, `backend/app/agents/**/prompt*`, `backend/app/services/guardrails/**`, `backend/app/ai/safety.py` | `backend/app/utils/masking_user_data.py`, `backend/app/services/pii_provider.py`, `backend/app/log_manager.py` |
| degreed-assistant | `backend/**/auth*` | none | `backend/genai/prompts/**`, `backend/dg_maestro/**` | `backend/dg_maestro/trace_log.py` |
| fe-workspace | `libs/**/auth*`, `apps/lxp/src/app/data-privacy/**` | n/a | n/a | `apps/lxp/src/app/data-privacy/**` |

`prod`, `deploy` and `merge` are class names with no paths: they apply to any step that targets production, a deploy or merge, already refused by `guard.py` and the repo rules.

**Use.** T3 and T4 validate `--class` against these; `scripts/route.py` stays the router for risk tier and is not changed.

### T9. Count stops and decisions per run (script and mod) — S

**Files.** `scripts/taskstate.py` `snapshot`; `scripts/status.py` `render`; `types/index.d.ts` (`TaskView`); `hooks/live.tsx`; `hooks/live.test.tsx`.

**Today (Verified).** `snapshot` already reports `defaults` (a count); `need_human` is not counted; `status.render` shows no defaults.

**Change.** `snapshot` adds `human_stops` (number of `need_human` entries), `needs_open` (`len(open_needs(t))`), `unverified` (criteria whose result is `unverified`) and, after T5, `idle_blocks` (the sum of `stop_blocks`). Add the fields to `TaskView` in `types/index.d.ts`. `live.tsx` renders them and **must bump its atom `shape: 'tasks-1'`** (the file's own comment requires a bump when the snapshot changes); update the fixtures in `hooks/live.test.tsx`. `status.render` prints defaults and open needs. These numbers feed the run record (W10) and the eval set (W5).

**Tests.** A snapshot of a task with two needs (one answered) reports `human_stops` 2 and `needs_open` 1; `live.test.tsx` passes with the bumped shape.

### T10. Guard rails for the wording and the behavior (tests) — S

**Files.** New `tests/test_no_stop_wording.py`; new `tests/test_finish_gate.py` (T5); new `tests/test_resolve.py` (T2); additions to `tests/test_sw.py` (T3, T4, T6, T7).

**`test_no_stop_wording.py`.** Scan every `skills/*/SKILL.md`, every `agents/*.md`, and the strings in `scripts/taskstate.py` and `scripts/sw.py`; collapse all whitespace to single spaces first (several sentences wrap across lines, for example the reproducer's "STOP and report"). Fail on these phrases (update the list when wording changes on purpose): "wait for their reply", "wait for the answers", "stop for the person to sign in", "ask the human how to run it", "stop and tell the human what still fails", "STOP and report", "Stop and report to the human", "what was verified and what was not". This stops the old wording coming back through a merge.

### T11. Scenarios for the eval set (W5) — M, partly blocked

**Blocked part.** There is no eval harness yet (W5 is open): no runner, no stub environment, no fixture format. Scenarios 1 and 2 need a stubbed browser and cannot be built as automated runs until W5 provides one.

**Buildable now.** Write the six scenarios as a spec file `docs/no-stop-scenarios.md` (setup, the action that used to stop, expected stops, defaults, criteria unverified, whether a PR opens), and implement scenarios 3 to 6 as unit tests on the commands built in sets A, C and E: (3) a scope question the code answers: `shipwright resolve` finds the evidence, zero questions; (4) a question nothing answers, not an ask-class: a default recorded with no stop; (5) an auth-class question nothing answers: exactly one `need-human` recorded and a default continuing; (6) fix rounds exhausted: a `stuck` need recorded and a stop allowed by `finish_gate`. Scenarios 1 and 2 (signed-out reproduction; signed-out localhost) stay as spec until the W5 harness exists.

**Pass condition for the set.** Stops equal the number of ask-class scenarios (here two, scenarios 5 and 6), not more.



## 4. Build order

1. T8 (config), T3 and T4 (records): small, no behavior risk, unblock the rest.
2. T6 script part (multi-host `browser_check`, `serve_port`, `browser plan`): removes the most common stop.
3. T2 (`resolve`).
4. T1 and the T6 agent and skill text (prompts), with T10 wording test in the same change.
5. T5 (Stop hook v2) last, after T4 exists, because it depends on `open_needs`.
6. T7, T9, T11.

Suggested change sets (each ends with the suite green): (A) T8+T3+T4+tests; (B) T6 script+tests; (C) T2+tests; (D) T1+T6 text+T10; (E) T5+tests; (F) T7+T9+T11.

## 5. Risks and open questions

- **Over-autonomy.** Defaults on conservative options can still be wrong. Mitigations: R2 keeps ask-classes human; T3 requires evidence for ask-class defaults; the PR lists every decision at the top; the person can still reject the PR.
- **Hook false blocks (T5).** Capped at 3 per phase and a no-op without an active task. Review the `idle_blocks` count after a week.
- **Assumed Stop-hook fields.** `transcript_path` must be confirmed.
- **Where to build.** One branch or worktree and one pull request per change set A to F (section 4). Set A is on `feat/no-stop-set-a`.
