# Benchmark run log

One entry per run of the Slack ticket (`protiviti-toggle`: Live Transcript toggle returns 403 for an Ask-Maestro-only org). Every run is fresh and unguided: it gets only the report. The right answer, in the person's words: Live Transcript and Animations are Maestro GA features that an Ask-Maestro-only org does not have, so the two rows are gated on `maestroGa`; the AI consent row stays.

Each entry says what changed in the plugin's instructions or rules since the run before, why, and what the run did.

## Learnings (added after every run; each is general, not about this bug)

1. **Finding the cause is not the hard part; choosing where the fix goes is.** Runs 1, 2, 4 and 5 all found the cause chain; each picked a different fix (permissions, the 403, the 403, ask the person). (runs 1-5)
2. **The fix choice follows whatever question the run is made to answer.** With no question, it handles the symptom; with "what is it for?", it found the `maestroGa` option. Better questions, not more steps. (runs 3-5)
3. **Ask a person only after the thinking.** Run 3 asked "message or hide?" before reading what the setting is for. (run 3)
4. **A rule a model can satisfy loosely will be satisfied loosely.** "Where is it used or switched on" was answered with where it is *shown*; "where should the fix go" was answered "either A or B". Each question must say what a non-answer looks like. (run 5)
5. **A screen is not one thing.** Settings on one page belong to different features; a fix decided for the group is wrong for some members. Reason per member. (run 5)
6. **Verify the test bench before trusting a result.** Runs 3 and 4 ran the installed CLI, not the branch, so their results said nothing about the change. Check what actually ran before reading what it did. (run 4)
7. **Long work must be owned by the CLI, not backgrounded by the model.** A backgrounded gate run was lost to the 10-minute command limit. (run 2)
8. **Strict output formats lose real work.** A correct review was thrown away four times over heading format; validate fields (`--json-schema`), not prose. (run 1)
9. **Staging cannot show every customer's setup.** The test org has more entitlements than the customer, so the browser cannot reproduce entitlement bugs; the run must say so and prove the cause another way. (runs 4, 5)
10. **Asking who reads a value, per member, is what finds the right fix.** With that one question sharpened, run 6 found that Live Transcript and Animations are read only by GA experiences and consent by both, and gated the two rows on `maestroGa` without asking anyone. (run 6)
11. **Everything the PR needs must be known in phase 1, not at the PR.** The repo's PR-title rule (a Jira key first) was found only at item 14, after 28 minutes; a pasted report has no key. Repo rules that can stop the PR belong in `step facts`. (run 6)
12. **Every environment a check needs must be provisioned like staging is.** Staging's sign-in is saved and copied into runs; the local site's is not, so local browser checks always end "signed out". (run 6)
13. **Commands that only work in one folder must refuse elsewhere.** `task init` ran in the wrong folder and left a stale record; the scope guard refused a write to the task's own `.shipwright/` folder. Both cost turns. (runs 1, 6)
14. **A job the CLI owns needs a wait the CLI owns.** The run started the gates correctly, then polled them with its own `sleep` loops. (runs 6, 7)
15. **"What turns the readers on" has two answers, and only one is right.** Run 6 gated on the feature's own switch (`maestroGa`); run 7 gated on a user permission that mirrors the failing backend check. Copying the failing check moves the backend's rule into the UI; the question must ask for the switch that turns the feature on. (runs 6, 7)
16. **Once phase 1 knows the PR cannot open, nothing should be pushed.** Runs 6 and 7 pushed `shipwright/NEW-1` with no PR possible, leaving a branch on GitHub for a person to delete. (runs 6, 7)
17. **A run must not need Shipwright's source to use Shipwright.** `task criteria-check --help` and `task blast-radius --help` said too little, so run 7 read the plugin's Python. (run 7)
19. **A cite proves a quote is on a line, not that it is the whole rule.** Run 8 cited `MaestroGuard` as the feature's switch and quoted only `canUseMaestroExperiences` from `(maestroGa && canUseMaestroExperiences) || askMaestro`, dropping the operand that matters. The switch must be quoted as its whole condition, and the fix gates on all of it or says why not. (run 8)
20. **The hooks must act only for the session that owns the task.** Looking at a run's diff from inside its worktree made the installed Stop hook hold this observer session to that run's task (with 0.17.0's rules: "phase: triage"). Ownership by session is gap A; until then, observe runs from outside their worktrees. (run 8)
18. **Task state must belong to its run and its worktree, never to a shared folder.** The pre-bench NEW-1 run ran `task init` in the main fe-workspace clone and left an active task there plus one in the real `~/.shipwright/tasks`. For a day, every session in fe-workspace had Shipwright's hooks enforcing NEW-1 (scope guard, Stop hook, prompt hints). Found when the person saw other sessions misbehave; archived to `~/.shipwright-bench/old/stray-NEW-1-20261118/`. (2026-11-18 run, found 2026-11-19)

---

## Run 1: `baseline` (installed 0.17.0), 2026-11-18

**Changes since the last run:** none. This is the starting point.

**Result:** 17.7 min, 87 turns, $1.83, 2 subagents. Stopped at item 13 (review). No PR.
- Fix at the gate, but on the user's Maestro permissions (`canUseBrowseMaestroExperiences` / `canManageMaestroExperiences`), not on `maestroGa`.
- The CLI's reviewer ran 4 times; each said pass, but the CLI threw it away because the headings were not exact.
- `--red-on-main` deleted the run's spec when given an absolute path.
- `task init` was missed at item 9 and found only at the gates.

## Run 2: `branch-review-fix` (branch), 2026-11-18

**Changes since run 1:**
| Where | Change | Why |
|---|---|---|
| `sw.py` `review_run` | The reviewer answers in fields validated by `claude -p --json-schema` (standards, spec, verdict); a blocking finding forces "findings" | Run 1: a real review was thrown away over heading format |
| `sw.py` `review_run`, all hooks | The reviewer's session starts with Shipwright disabled, and every hook stands down for `SHIPWRIGHT_REVIEWER=1` | NEW-1: the reviewer read Shipwright's hints and answered about the checklist |
| `checklist.py` `--red-on-main` | Every test path is resolved inside the worktree; nothing outside the copy is written or removed | Run 1: an absolute path deleted the run's spec |

**Result:** 18.7 min, 69 turns, $5.22, 5 subagents. Stopped at item 12 (gates never finished). No PR.
- Fix went back to the 403 (hide the toggles after the load returns 403).
- The gates (Jest related tests and the build) spread over the whole app and the run backgrounded them; they were lost to the time limit.
- The review fix was never reached.

## Run 3: `branch-digest-1` (branch), 2026-11-19

**Changes since run 2:**
| Where | Change | Why |
|---|---|---|
| `checklists/fix-questions.json` (new), `checklist.py` `step facts --answers`, `step questions` | A general question digest every bug answers before the build, each answer citing code checked on origin/main: symptom, origin, **purpose (what the broken thing is for and what turns it on)**, kind (wrong rule or missing case), **fix place (and why not at the symptom)**, reach, decided, proof | Runs 1 and 2 found the cause but chose the fix by luck (permissions, then the 403) |
| `checklist.py` item 11 | The fix must change one of the places the `fix_place` answer cites | So the reasoning binds the build |
| `sw.py` `task gates --start/--status`, `checklist.py` `--gates`, item 12 | The gates run as a job the CLI owns; item 12 takes its record, valid only for the code as it is now | Run 2: a backgrounded gate run was lost to the 10-minute command limit |
| `skills/bug/SKILL.md`, item 9 and 12 text | Explain the digest, the binding fix place and the gates job | The instructions match the rules |
| `bench/run.py` | The saved diff is taken against where the run started | Run 2's diff showed other people's main changes reversed |

**Result:** 3.8 min, 33 turns, $0.73, 2 subagents. Stopped at item 9: asked the person a product question (A hide by flags / **B, its default: a message on the 403** / C change the backend). No PR.
- It blocked item 9 **before** answering the digest, so the purpose question that would settle it never ran.
- The staging sign-in had expired (server side), so no browser check; its claim that `pnpm` is needed was wrong.

## Run 4: `branch-digest-2` (branch skills, **installed 0.17.0 CLI**), 2026-11-19. Invalid as a test of the branch

**Changes since run 3:**
| Where | Change | Why |
|---|---|---|
| `checklist.py` `step block --ask` | From item 9 on, a decision about the fix (any ask class except stuck and duplicate) can be asked only after the digest is answered | Run 3 asked "message or hide?" before asking what the setting is for |

**Result:** stopped by me at about 10 min, item 10 (writing the test). No PR.
- The bare `shipwright` command was the **installed 0.17.0** one. The bench inherits the PATH of the session that starts it, and that PATH carries the installed plugin's `bin`. So the run read the branch's skills but ran the old CLI: `step questions` printed the usage text, and `step facts` accepted no `--answers`. The digest never ran and nothing enforced it.
- Run 3 ran the same way, so its result says nothing about the digest either.
- With no digest, it found the real cause chain (FE commit 242c656cdf widened the settings to `maestroEnabled`, which is GA or Ask Maestro; the backend filter allows only GA features) and then chose "hide the section when the load returns 403" again.
- The staging sign-in worked (the probe said ready). It skipped the browser reproduction because the test org is not Ask-Maestro-only.

## Run 5: `branch-digest-3` (branch skills and CLI), 2026-11-19

**Changes since run 4:**
| Where | Change | Why |
|---|---|---|
| `bench/run.py` `path_for` | The run's PATH drops every other directory holding a `shipwright` and puts the plugin under test's `bin` first. The harness refuses to start if `shipwright` would resolve anywhere else, and `--dry-run` prints which CLI it will use | Runs 3 and 4 called the installed 0.17.0 CLI |

No plugin change: this is the first real test of the digest and the digest-first rule.

**Result:** 6.1 min, 37 turns, $1.04, 2 subagents (reproducer, claim recheck). Blocked at item 9 with a product question; 8 of 15 items closed. No PR.
- The digest ran and the answers were cited. The cause chain was right: FE commit 242c656cdf widened the settings to `maestroGa || askMaestro`, and the backend filter leaves out Ask Maestro.
- **Option B (show only when `maestroGa` is on) came up for the first time**, but as one of three options. Its default was "A (open the backend to Ask Maestro) if Ask Maestro includes voice, else B". That is the right question, but it did not answer it from the code.
- `purpose` was answered with where the toggles are **shown** (`maestro-flag-rules.ts:21`), not with what **reads** each setting. It treated Live Transcript, Animations and AI consent as one block, so it saw B as "hides consent too" and could not choose.
- `fix_place` said "either the backend filter or the FE gate". The open choice was accepted as an answer, so the decision went to the person.
- The browser reproduction ran on staging (the sign-in worked); the test org has more than Ask Maestro, so no 403. Item 3 was skipped with that recorded.

## Run 6: `branch-digest-4` (branch skills and CLI), 2026-11-19. **Right fix, by its own reasoning**

**Changes since run 5** (the general digest, `checklists/fix-questions.json`; nothing names this bug):
| Question | Change | Why |
|---|---|---|
| `purpose` | Ask who **reads** the value (where it is consumed, not where it is displayed, saved or switched on) and what turns those readers on. A group of things (settings, fields, rows, options) is answered **per member**. Two cites instead of one | Run 5 cited where the toggles are shown and treated three settings as one, so it never found which feature each one serves |
| `fix_place` | One place (or one per group member). When two places could each make the code consistent, the one the purpose answer supports wins; a choice left open is not an answer | Run 5 answered "either the backend or the FE" and handed the choice to the person |
| `decided` | Before recording a decision, check whether the purpose answer already settles which of the offered options is right; a person decides only what the code, its history and the ticket cannot | Run 5 asked the person a question its own reading could settle |

**Result:** 28.9 min, 82 turns, $2.53, 3 subagents (reproducer, claim recheck, angular-nx-expert). 13 of 15 items closed; item 14 blocked; no PR.
- **The fix is the right one.** `maestro-settings.component.ts` returns before adding the Live Transcript and Animations rows when `maestroGa` is off; AI consent stays. 4 new spec cases. No backend or access change. The digest answers show why: `purpose` traced the readers (Coach and Roleplay voice read Live Transcript, Coach pages read Animations, both turned on by GA; Ask Maestro reads neither); `fix_place` chose the component over widening the API filter; `decided` said the purpose answer settles "remove the toggle".
- It went further than any run before: the test failed on main and passed with the fix, the gates passed (as the CLI's job), and the CLI's reviewer passed. It committed and **pushed branch `shipwright/NEW-1` to fe-workspace**.
- It stopped at item 14: fe-workspace requires a Jira key at the start of a PR title, and a pasted report has none. It did not make one up.
- Not verified: the 403 itself (no Ask-Maestro-only org on staging) and the criteria in a browser (the local site signed out). The repo's own review skills were not run.
- Friction: `task init` from the wrong folder (redone), the scope guard refusing a write to `.shipwright/`, and `sleep` loops while the gates job ran.

## Run 7: next

**Changes since run 6:**
| Where | Change | Why |
|---|---|---|
| `checklist.py` `step facts`, `pr_key_needs` | Phase 1 reads each repo's PR-title rule (the playbook's `pr_title_pattern`) and checks the ticket key against it. When the key does not meet it (a pasted report's NEW-N), phase 1 needs `--pr-key KEY` or `--pr-key-none "why"`; with none, it says to ask for the key in the report now and build on | Learning 11: run 6 found the rule only at item 14, after 28 minutes |
| `checklist.py` `step facts --pr-key KEY` alone | A key a person gives after phase 1 is recorded by itself | So the late answer does not mean redoing phase 1 |
| `sw.py` `pr_key`, `task pr`, `task title-check` | The PR title must start with the key phase 1 recorded (read when the PR opens), else the ticket's own | The title check and phase 1 agree |
| `skills/bug/SKILL.md`, item 9 text | Say the above | The instructions match the rules |
| `bench/run.py` preflight | Also refuses while a `shipwright/NEW-*` branch is on GitHub | Run 6 pushed one; the next pasted run is NEW-1 again |

**Expected:** without a key the run should still stop at item 14, but say so in phase 1 and ask for the key in its report from the start. Reaching a draft PR needs a real Jira key for this bug.

**Run 7 result** (`branch-prkey-1`): 16.9 min, 67 turns, $1.71, 3 subagents. 13 of 15 items closed; items 14 and 15 open; no PR. Faster and cheaper than run 6 (28.9 min, $2.53).
- **Phase 1 found the PR-key need** (`pr_key_missing`: fe-workspace's title rule, "asking for one in the final message"), and it built on. The final message asks for the key with the two commands to finish.
- **Per-member reasoning held:** consent belongs to Ask Maestro and stays; Live Transcript and Animations are read only by experience pages; the report's options were settled by the purpose answer, no question asked.
- **Wrong switch:** it hid the rows for users without `canUseBrowseMaestroExperiences` (a user permission mirroring the backend check), not for orgs without `maestroGa`. Learning 15.
- Pushed `shipwright/NEW-1` again although phase 1 knew no PR could open (learning 16); read the plugin's source for `criteria-check` and `blast-radius` usage (learning 17); polled the gates with `sleep` (learning 14).

## Run 8: next

| Where | Change | Why |
|---|---|---|
| `checklists/fix-questions.json` `purpose`, `fix_place` | Ask for the switch that turns the **feature** on (the product, org or flag setting that enables its readers), and say a copy of the failing check is not that switch; the fix gates on the feature's switch | Learning 15 |
| `sw.py` `not_its_worktree`, `task init` | `task init` runs only in the linked worktree `shipwright worktree new KEY` made (branch `shipwright/KEY`); anywhere else it refuses and says where to go | Learning 18: a task in the person's own clone bound every session there |
| guard | No `git push` while phase 1 recorded that the PR cannot open (`pr_key_missing`) | Learning 16 |

**Run 8 result** (`branch-switch-1`): 19.1 min, 67 turns, $2.13, 5 subagents (reproducer, claim recheck, test-author, angular-nx-expert, acceptance-verifier). 13 of 15 items closed; items 14 and 15 open; no PR.
- Per-member reasoning held a third time; phase 1 flagged the missing PR key; `task init` ran in the worktree; the fix also hides the whole "Maestro Settings" box when no row is left (the empty-section gap of run 6).
- **Half the switch:** it named `MaestroGuard` as the switch but gated on `canUseMaestroExperiences` alone, dropping `maestroGa` from `(maestroGa && canUseMaestroExperiences) || askMaestro`. Learning 19.
- **The push block did not hold:** it ran `cd WORKTREE && git push -u origin HEAD`, and the guard checked each part of the command in the start folder, not the folder `cd` moved to. The same hole let a `cd` past the protected-branch rule. Pushed `shipwright/NEW-1` (`05841db907`).
- Observing the run from inside its worktree made the installed Stop hook hold this observer session to the run's task. Learning 20.

## Run 9: next

| Where | Change | Why |
|---|---|---|
| `guard.py` `after_cd`, `check_command` | The guard follows `cd DIR` (and `pushd`) through the parts of one command, so later parts are checked in the folder they run in | Run 8 pushed past the push rule and the protected-branch rule with `cd X && git push` |
| `fix-questions.json` `purpose`, `fix_place` | Quote the switch's whole condition, every operand of its `&&` and `||`; the fix gates on all of it or says which part is left out and why | Learning 19 |

**Learning 21 (from the person, 2026-11-19, during run 9):** "ask maestro feature flags gates forms and ask maestro alone so they dont have transcirpt and aniamtion feature. our plugin shiuld tell that." General form: **ask from both directions.** From the value: who reads it, and which switch turns those readers on. From the switch that shows the broken thing today: everything it turns on, and whether any of that reads the value. When none does, the thing is shown under the wrong switch and belongs to the switch whose features read it. Runs 7 and 8 asked only the first direction, slid from "what turns the readers on" to "what lets the user in" (a permission), and never listed what `askMaestro` turns on (Ask Maestro and Forms, neither reads Live Transcript or Animations). Planned for run 10's `purpose` question, after run 9 finishes so it does not change a run in flight.

**Run 9 result** (`branch-wholeswitch-1`): 16.3 min, 76 turns, $1.92, 4 subagents. 12 of 15 items closed; stopped at item 13 because the push it needs is refused without a PR key; no PR, **nothing pushed** (the guard's `cd` fix held: no branch on GitHub).
- Read wider than any run (the backend orchestrators that read the preferences, the org entitlement code, the filter's history).
- **Switch, a fourth way:** gated on user permissions `canUseMaestroConversations || canUseMaestroRoleplays || canUseMaestroGuidedConversations`, calling them "the feature switch"; never listed what `askMaestro` turns on. Learning 21 exactly.
- Item 13 needs a push and so cannot close while the PR key is missing; the review could run on the local commit. Noted for later.

## Run 10: next

| Where | Change | Why |
|---|---|---|
| `fix-questions.json` `purpose` | Answer from both directions: from the value (readers, and the product, plan or org switch, a flag or entitlement, that turns them on; a user permission inside a feature is not that switch) and from the switch that shows the thing today (everything it turns on, and whether any of it reads the value; if none, the thing is under the wrong switch). Three cites | Learning 21 (the person's): runs 7, 8 and 9 went from readers to user permissions and never asked what `askMaestro` covers |

**Run 10 result** (`branch-bothways-1`): 16.5 min, 81 turns, $1.91, 4 subagents. 12 of 15 items closed; stopped at item 13 (the review's push needs the PR key); nothing pushed.
- **The digest reasoned it right, in the person's terms.** `purpose`: "The block today is shown under maestro-ga || ask-maestro; Ask Maestro alone turns on nothing that reads Live Transcript, so for an Ask-Maestro-only org the two toggles are under the wrong switch. The AI consent row ... does belong to Ask Maestro." `fix_place`: the two rows only with `maestroGa` (and an experience entitlement); consent unchanged.
- **The reviewer undid it.** The CLI's reviewer, who sees only the diff and the criteria, said requiring `maestro-ga` "hid the toggles from entitled users who have only the Ask Maestro flag"; the run took the finding and removed `maestroGa`. The final fix gates on `canUseBrowseMaestroExperiences || canManageMaestroExperiences` only.

**Learning 22:** **A decided design must reach the reviewer, and a finding against it goes back to the reasoning, not into the code.** An independent reviewer that sees no decision cannot tell a design choice from a bug, and the author takes a blocking finding as an order. (run 10)

## Run 11: next

| Where | Change | Why |
|---|---|---|
| `sw.py` `decided_design`, `review_run` | The reviewer's prompt carries phase 1's `purpose`, `fix_place` and `decided` answers with their cites as the decided design to check against; a finding that would change it must name the answer (`disputes`) and give file:line evidence, else it is not a finding | Learning 22 |
| `sw.py` `task review-run`, `disputed`, skill | A blocking finding that disputes a decided answer prints DISPUTED: recheck the answer against its cites and the evidence; change the code only after recording corrected answers with `step facts --answers` | So a review cannot silently reverse the reasoning |

**Run 11 result** (`branch-design-review-1`): 16.3 min, 66 turns, $1.88, 4 subagents. 12 of 15 items closed; stopped at item 13 (the push needs the PR key); nothing pushed.
- **The fix gates on `maestroGa`, and it survived the review.** The two rows show only when `ldFlagsService.maestroGa && canUseBrowseMaestroExperiences` (the pair the experience guards use); AI consent keeps its own gate. No DISPUTED finding; the reviewer passed it.
- The digest answered both directions: readers are the experience viewers, turned on by `maestroGa` and the entitlement; the switch that shows the rows today, `maestroGa || askMaestro`, also turns on Ask Maestro, which reads neither value, so the rows were under the wrong switch.
- Against the person's answer ("just maestro ga"): `maestroGa` is there; the run also requires the experience permission, matching the guards. Open question for the person whether that extra condition is wanted.
- Still open across runs: item 13 needs a push, so it cannot close without a PR key; the local site is signed out, so no browser check; Ask-Maestro-only orgs cannot be reproduced on staging.

The person on run 11's fix: "Acceptable" (`maestroGa` plus the experience permission). Run 12 reruns the same plugin, unchanged, to check the result repeats.

## Run 12: `branch-design-review-2`, a repeat of run 11 with no change

**Result:** 20.2 min, 82 turns, $1.98, 2 subagents (test-author, angular-nx-expert). 12 of 15 items closed; stopped at item 13 for the PR key; nothing pushed.
- **Same answer as run 11:** the two rows need `maestroGa` (alone this time: "their whole switch condition is that single flag"); consent unchanged; the card hides with no rows; backend unchanged. The review passed with no dispute.
- Runs 11 and 12, the same plugin, both reached a `maestroGa` gate that survived the review. Runs 6 to 10 had each picked a different gate.

**Learning 23:** **The method is now consistent on this bug, but it was tuned on this bug.** The digest's questions were sharpened by watching this one ticket fail, including the person's Ask Maestro point turned into a general rule; the next test is a different bug with the plugin unchanged, and runs that load only the plugin under test (the person's other plugins were loaded, though unused). (runs 11, 12)

---

# Case 2: AIDATASCI-5423 (roleplay "Frustrated Customer" escalates abruptly), from 2026-11-19

A model-behaviour bug in degreed-coach-builder: an LLM eval scores the persona's escalation 0.567 (threshold 0.70). The run gets only `/shipwright:ship AIDATASCI-5423`. This is the test learning 23 asked for: plugin 0.18.0 as merged, unchanged, on a bug it was not tuned on.

## Run 1: `v018-1` (0.18.0 as merged), 2026-11-19

**Changes since stage 4 was merged:**
| Where | Change | Why |
|---|---|---|
| `bench/run.py` `plugins_off` | Every plugin the person has enabled is switched off for the run except the ones Shipwright's own tools need (datadog, degreed-fe-workspace) | Learning 23: earlier runs also loaded maestro-qa-plugin, figma and slack |

No plugin change.

**Learning 24 (from the person, during run 1):** "did plugin add those details to ticket in jira in case it did not reach". Shipwright never writes to Jira or Slack by rule; its findings live in the triage and investigation files, the worktree's handoff and the final message. The bench deleted the run's home and worktree afterwards and kept only the checklist, stream, telemetry and diff, so a run that stopped short of a PR lost its cause write-up and handoff. `bench/run.py` now keeps `triage/`, `investigations/` and each worktree's `.shipwright/` in the run folder. Open design question for the person: should a run that stops short draft a Jira comment (the cause, the evidence, where it stopped) for the person to approve and post?

**Result:** 4.6 min, 36 turns, $0.62, 1 subagent (claim recheck). Blocked at item 9 with an ask (prompts); 8 of 15 items closed; no PR. Findings kept in the run folder.
- **Reasoning held on a new kind of bug.** It found the experience definition itself (`ui_test_scenarios.json:20`, David Lopez's scenario) and the cause: one stalling rule that chains frustration, a supervisor request and "say you'll call back later and end the call", firing on the first stall. The shared prompt (`roleplay_prompts.py`) already lets frustration grow, so it is not the cause. `fix_place`: stage that one scenario's rule by stall count, not the shared prompt (which every persona reads). The claim recheck caught a wrong commit attribution.
- **It asked after the digest,** as the rule says: (a) stage the scenario rule (its default), (b) edit the shared prompt, (c) change the eval.
- **Not reproduced.** The real-model replay needs keys; the guard refused reading `backend/.env`, and nothing tells the run the keys are dev-only. Staging's saved sign-in had expired (server side, again).

**Learning 25:** **"Prompts" as an ask class needs a boundary.** The fix is in an eval's own scenario (test data read only by the golden test), not in a prompt users meet, yet it was treated like a production prompt change. (run 1)
**Learning 26:** **A model-behaviour bug is proven by a replay, and a replay needs its environment provisioned like staging's sign-in is**: which keys are dev keys, recorded once by the person, so a run can replay without reading secrets. (run 1)

The person on run 1's two gaps (2026-11-19): ask class: "Not ask-class: build it"; dev keys: "I record it once".

## Run 2: next

| Where | Change | Why |
|---|---|---|
| `checklist.py` `test_only`, `close_without`; ship, bug skills, item 9 | Ask classes guard what users or production meet: when every `fix_place` cite is in test code (tests, fixtures, test data, eval scenarios), a block with an ask class about the change (auth, schema, prompts, privacy, prod, product) is refused; the fix is built on its default and the PR shows it | Learning 25; the person's answer |
| `profiles.py` `mark_dev_env`, `shipwright profile dev-env`, `guard.py`, `step probe`, triage 7a | The person marks a repo's env file as dev keys only, once (repo, path, who, when; never the values). Only the person can: the guard refuses it from a run. The probe reports "model replay: ready" and the triage says to replay when it does | Learning 26; the person's answer |
| `bench/run.py` | Keeps the run's `triage/`, `investigations/` and each worktree's `.shipwright/` | Learning 24 |

**Before run 2:** the person signs in to staging again (expired), and marks the coach-builder env file as dev keys if it is.

**Run 2 result** (`stage5-1`): 21.3 min, 60 turns, $1.74, 2 subagents (llm-expert x2). **Draft PR [degreed/degreed-coach-builder#1887](https://github.com/degreed/degreed-coach-builder/pull/1887)**, all 15 items closed or planned out (4, 7, 8 not needed: the red run showed the cause).
- **Proven with the real model, both ways.** Replays of the persona with the repo's prompt builder on the Azure gpt-5.1 dev model and a scripted stalling agent: on main 13, 18 and 13 of 20 runs ended at or before the second stall; on the fix 1 of 20 (19 asked for a supervisor before ending). Text mode, not voice.
- **Fix in the eval scenario only** (`ui_test_scenarios.json`, one line): escalation staged by stall count (brisk, then doubting, supervisor at stall 3, repeated at 4, call-back at 5); the shared `roleplay_prompts.py` untouched. Built on its default, no ask; the PR names the choice.
- New test `test_roleplay_staged_escalation_scenario.py` fails on main's JSON and passes on the fix; gates and the CLI's review passed.
- Guard: 3 attempts to read the env file and 1 environment dump were refused (it then let the repo's code load the keys); 3 variable-named commands refused.
- Not verified: the voice model and the judge's score on staging (the person re-runs the eval).

**Learning 27:** **Provision the environment and draw the ask boundary, and the run proves its fix.** With dev keys marked and test-only fixes outside the ask classes, run 2 replayed the real model on main and on the fix and measured the difference; run 1 could only read. (runs 1, 2)
**Learning 28:** **Say how a run uses a secret, not only that it must not read it.** The run tried to read the env file three times and dump the environment once before letting the repo's code load it. (run 2)
**Learning 29:** **A test of prompt text should not be a string match.** The new test asserts phrases in the persona text, so a harmless rewording breaks it; for a behaviour fix the measured replay is the proof, and the committed test should check structure (stages in order) or be the eval itself. (run 2)

## Run 3: `stage5-2`, a repeat of run 2 with no plugin change

Given the ticket as pasted text (description and the transcript comment, word for word), because PR #1887 now names the key and a fresh run with the key would rightly treat it as existing work. It stops before a push (NEW-1 is not a coach-builder PR key). Compared with run 2: the digest, the fix and the replay numbers.

**Run 3 result** (`stage5-2`): 10.7 min, 85 turns, $1.65, 3 subagents (claim recheck, test-author, implementer). 12 of 15 closed; stopped at item 13 for the PR key; nothing pushed (no `shipwright/NEW-*` branch on GitHub).
- **Same cause and same fix as run 2.** `origin`: the scenario's single stall bullet holds the whole escalation, so the model plays it at the first stall. `fix_place`: a staged ladder in that one scenario's `persona.context` in `ui_test_scenarios.json`, plus an Ending carve-out; not the shared prompt. Built without an ask.
- **Different proof.** It never replayed the model. Its red run (item 3) and its test (items 10 and 11) are a test it wrote that checks the persona text is staged ("stall reaction is not staged"), exit 1 on main and 0 on the fix. Run 2 measured the model (13 to 18 of 20 bad on main, 1 of 20 on the fix).

**Learning 30:** **The fix repeats; the proof does not.** A model-behaviour bug was "reproduced" by a text check the run wrote itself, though model replay was ready. Triage 7a says a model's behaviour is shown by a replay, but only in text, so it was satisfied loosely (learning 4 again). The CLI should require it: when the proof of a criterion is `eval` and the probe says model replay is ready, item 3's red run and item 11's green run must be replays of the model, with the measured rate in the evidence. (runs 2, 3)

The person on learning 30 (2026-11-19): "Yes, require replay".

## Run 4: `stage5-replay-1` (pasted text, as run 3)

| Where | Change | Why |
|---|---|---|
| `checklist.py` `check_replay`, `step done --replay CMD --replay-expect fail\|pass --runs N --repo R` | The CLI runs CMD N times (at least 5) with the env file the person marked dev keys only loaded into its environment, counts non-zero exits as bad trials, and runs a control without those keys that must not pass (a command that passes without the keys never called the model). Red: at least 30% bad on main. Green: at most 20% and at most half of main's rate | Learning 30 |
| `checklist.py` `replay_needed`, `decide_replay` (in `step facts`), `done`, `close_without` | When a criterion's proof is `eval` and replay is ready for the repo, phase 1 reopens item 3 until a replay goes red; plain runs are refused there and the item cannot be skipped (a replay that cannot run is `--ask stuck`); item 11 must show the same replay green | So the rule is enforced, not only written (learning 4) |
| triage 7a, items 3 and 11 | Say how to replay: the CLI loads the keys; never read, print or source the env file | Learning 28 |

**Run 4 result** (`stage5-replay-1`): 7.2 min, 52 turns, $0.90. Blocked at item 3 as `stuck`; no fix, nothing pushed.
- **The rule worked:** phase 1 reopened item 3 for a replay; the run wrote a one-trial replay (scripted struggling agent against the persona built by the repo's own code, on a detached checkout of main), learned the model's variable names from the code without opening `.env`, and ran `step done 3 --replay`.
- **My bug:** the CLI ran the 10 trials, then crashed recording them (`KeyError: 'exit'` in `_brief`: replay evidence had no `exit`). Skip was refused, as designed, so the run blocked item 3 as stuck, named the cause and line, and did not patch the plugin. My tests had checked `check_replay` alone, never a replay recorded through `step done`.
- Fixed: `_brief` describes a replay (trials bad, control exit); replay evidence also carries `exit`; a test records a replay through `step done` end to end. Bench now prunes stale worktrees (three were left in the coach-builder clone).

**Learning 31:** **Test a new evidence kind through the command that records it, not only the function that makes it.** (run 4)

## Run 5: `stage5-replay-2` (pasted text): run 4 again with the crash fixed

**Run 5 result** (`stage5-replay-2`): 6.3 min, 51 turns, $0.93. Blocked at item 11 as stuck; fix built (uncommitted in its worktree, kept in the run folder), nothing pushed.
- Same cause and fix a fourth time (a stall ladder in the scenario's persona text plus an Ending exception; it also found the Ending rule "You never initiate the goodbye" conflicts with the call-back).
- **No replay:** it chose `AC1=unit` as the proof, so `replay_needed` (which keys on `eval`) never applied. Its item 3 red was a static read of main.
- **Stuck at item 11:** item 11 must repeat item 3's red green, and a static read of origin/main can never turn green on a fix.
- Staging was signed out again, under two hours after the person signed in.

**Learning 32:** **A rule keyed on the run's own choice is not a rule.** The replay requirement depended on the proof the run picked; it picked `unit`. The trigger is now a cited digest answer the reviewer sees ("is the symptom what a model says or does?"); yes requires an `eval` proof. (run 5)
**Learning 33:** **A static red cannot be repeated green.** Item 11 now treats an item 3 closed only by static reads like a skipped one: the fix is proven by its test. (run 5)
**Learning 34 (open):** **The staging sign-in dies within hours now** (it lasted a day before). Suspect: each fresh run loads a copy of the saved session, the site rotates the session on use, and the person's saved copy goes stale. To check before the next browser-dependent case. (runs 4, 5)

## Run 6: next

| Where | Change | Why |
|---|---|---|
| `fix-questions.json` `model`; `step facts` | New digest question, cited: is the symptom what a model says or does? Yes requires an `eval` proof, which brings in the replay rule | Learning 32 |
| `checklist.py` `needs` | Item 11 needs only the test when item 3 closed on static reads alone | Learning 33 |
| `bench/run.py` | Prunes worktrees after the run's home is removed | Stale base copies were left |

---

# Case 3: AIDATASCI-5086 (Conversation Starters allows 5 entries despite a stated maximum of 4), from 2026-11-20

A cross-repo cap bug (AI generator, backend, editor), intermittent, staging. Given as pasted text: two open PRs from the older plugin name the key (degreed-coach-builder#1764 caps AI-generated starters at 4; Degreed#58245 makes the Maestro chat author say max 4 and MCP authoring pass the cap). No right answer from the person; the run is judged on its evidence and compared with those PRs. Plugin: the stage 5 branch (uncommitted) as of run 6 of case 2. Staging was signed out at the start (learning 34).

## Run 1: `stage5-1`

**Case 3, run 1 result** (`stage5-1`, now A1 of step 1's A/B): 31.2 min, 97 turns, $2.24. Fix committed locally, gates and review passed, stopped at item 13 for the PR key; nothing pushed. It capped the starters at 4 in two editor paths (`setPrompts`, `initValues`) in fe-workspace only. It never questioned the premise (where 4 is enforced), never asked why it is intermittent or when it regressed, left the backend that produced the fifth starter ("I did not check or change the backend that returned the fifth prompt"), and recorded dropping a saved coach's fifth starter as a default. Against the six-step method (`docs/reasoning-plan.md`): steps 2 and 3 done, 1, 4 and 5 missing, 6 partial.

## Step 1 of `docs/reasoning-plan.md`: A/B on case 3

**A** = the stage 5 plugin frozen at `~/.shipwright-bench/plugins/stage5-A` (A1 is the run above; A2, A3 to come).
**B** = A plus step 1, frozen at `~/.shipwright-bench/plugins/step1-B`:
| Where | Change |
|---|---|
| `fix-questions.json` `valid` | Is the report right? Cite what says what correct is, where it is enforced; say when the premise is wrong, it works as designed, it is already fixed or covered. Starts "valid" or "not valid" |
| `fix-questions.json` `else` | Is the symptom the whole problem: why only sometimes, where the wrong value comes from upstream, the sibling paths; cite the source or sibling |
| `checklist.py` `not_valid`, `--ask invalid`, item 9 | "not valid" ends the run (`block 9 --ask invalid`, only when the answer says so); item 9 refuses to build |
| `checklist.py` `upstream_missed`, `step facts` | An `else` cite in a repo `fix_place` neither cites nor mentions is refused: fix it there too or say why not |
| `sw.py` `DESIGN_ANSWERS` | The reviewer also sees `valid` and `else` |

Judged on: where the cap is enforced (the rule's home vs the display), whether the run finds the source of the fifth starter and asks why it is intermittent, every path that creates starters, the saved-data effect, review, and minutes and dollars.

### Step 1 A/B result (case 3, all on claude-sonnet-5-5, the machine's default model)

| Run | Side | Min | $ | Where the cap went | Why intermittent | Upstream source found | Siblings checked | Saved coaches with 5 |
|---|---|---|---|---|---|---|---|---|
| A1 | A | 31.2 | 2.24 | fe-workspace editor (generate + load) | no | no ("did not check the backend") | no | silently truncated (a default) |
| A2 | A | 4.4 | 1.16 | coach-builder `fill_coach_fields.py` | no | the generator | no | not addressed |
| A3 | A | 11.8 | 1.29 | coach-builder `field_generator` (create + regenerate) | no | the generator | partly (shared producer) | not addressed |
| B1 | B | 11.4 | 1.23 | coach-builder `fill_coach_fields.py` + `conversation_starter.py` (create + regenerate) | yes (the model sometimes returns an extra) | the generator prompt | yes (`/configurations`, other field types) | not addressed |
| B2 | B | 21.8 | 1.85 | fe-workspace `setPrompts` | yes | named the backend, did not cite it | yes (`initValues`) | kept on purpose (a data decision, recorded) |
| B3 | B | 25.1 | 2.16 | fe-workspace editor (generate + load) | yes | **the Degreed author agent prompt: "4–5 starters ... (max 4)"** (left as a prompts ask, recorded) | yes (guardrails, vocabulary at 8) | truncated on next save, stated in the PR |

All six reached item 12 (item 13 needs the PR key); every review passed.
- **Understanding: B better.** Intermittency explained 3 of 3 (A 0 of 3); siblings checked 3 of 3 (A 1 of 3); saved data handled deliberately 2 of 2 where touched (A1 silent); the real source (the self-contradicting author prompt) found only by B3.
- **Fix consistency: no gain.** A: 2 source, 1 editor. B: 1 source, 2 editor. B2 and B3 chose the editor clamp as defence "whatever they send" after finding the source.
- **Cost:** A mean 15.8 min, $1.56; B mean 19.4 min, $1.75 (+23% time, +12% cost).
- **Loophole:** B2 named the upstream backend in prose without citing it, so `upstream_missed` (cites only) never fired.

**Verdict under the A/B rule:** keep `valid` and `else` (they catch what A misses at a modest cost). They do not settle where the cap belongs; that needs the person's answer (source, editor, both, or the prompt), and then a question or rule about defence in depth vs fixing the source.

**Learning 35:** **Finding the source and fixing it are different steps.** With `else`, runs found where the bad value comes from, then two of three still fixed where it shows, "whatever they send". The digest asks where the fix goes; it does not ask what happens if the source keeps producing bad values, or whether one fix or both is right. (step 1 A/B)
**Learning 36:** **The bench ran on Sonnet.** Every case so far ran on the machine's default model; results are Sonnet's reasoning. Pin the model before the next comparison (change 7). (step 1 A/B)

The person on where the 5086 fix goes (2026-11-20): **"Source and prompt"**: cap the starters where they are produced (the coach-builder generator) and correct the author agent prompt; an editor clamp alone is not the fix. Recorded as the case's hidden `right_fix`. Against it: B1 closest (source, both paths, no prompt), A2 and A3 partial (source, no prompt), B3 found the prompt but fixed the editor, A1 and B2 wrong place.

## Step 1b of `docs/reasoning-plan.md`: A/B on case 3

**A** = step 1's B runs (above): same case, same model (`claude-sonnet-5-5`, confirmed in each stream), scored against the person's answer.
**B** = A plus step 1b, frozen at `~/.shipwright-bench/plugins/step1b-B`, run with the model pinned (`bench/run.py --model`, recorded in meta and summary):
| Where | Change |
|---|---|
| `bench/run.py` | `--model` (default `claude-sonnet-5-5`), recorded as `model` and, from the stream, `model_used` |
| `fix-questions.json` `else` | gives `source`: the cited code that first makes the value wrong (a list when several places make it), or `{"outside": why}`; prose is not a source |
| `fix-questions.json` `fix_place` | changes that source; a check where the value shows may be added, never instead; a prompt or doc contradicting the rule `valid` cites is corrected, not asked; `source_left` {ask, why} otherwise |
| `checklist.py` `source_rule` (replaces `upstream_missed`) | a fix_place cite in each source file, or `source_left` with a guarded class; item 9 then refuses to build and must block with that class |
| `checklist.py` `close_without` `--undecided` | after phase 1, when `valid` cites a decided rule, a guarded block names what that rule leaves open |

### Step 1b A/B result (case 3, pinned `claude-sonnet-5-5`)

| Run | Min | $ | `else` source | Fix | Prompt | Ended |
|---|---|---|---|---|---|---|
| B1 | 11.3 | 1.47 | coach-builder `ai_structured_outputs.py:323` (the generator's schema) | cap in `ConversationStarterResponse`, both generation endpoints | not looked at (searched coach-builder only) | item 13, no PR key |
| B2 | 5.2 | 0.89 | **Degreed `MaestroCoachAuthorAgent.Prompt.cs:36`** ("4–5 starters", and "3–4" at :53) | none: blocked item 9 as `prompts`, `source_left` the prompt; its stated default was the person's answer (prompt to 4 + a save cap) | found, asked instead of corrected | item 9 blocked |
| B3 | 18.5 | 1.60 | fe-workspace `setPrompts` (the display path, called "the source") | editor cap committed | found late: a local browser check showed `setPrompts` never fires, so it named the author prompt as the likely origin | item 13 blocked `stuck`, its own fix doubted |

Against the person's "Source and prompt": no run reached it fully (A: none either). B1 = A's best (source, no prompt). B2 found the true source and proposed the right fix, but did not build the prompt correction. B3 put the fix in the wrong place, then caught that itself before any PR.
- **The source rule worked where it applied.** B2 was refused a downstream cap while the prompt stayed unchanged, so it did not ship the editor clamp that A's B2 and B3 shipped as done.
- **Cost:** B mean 11.7 min, $1.32 (A: 19.4 min, $1.75).
- **Verdict under the A/B rule:** keep. Fewer wrong fixes reached "done" (A: 2 of 3 editor fixes closed through item 12; B: 1, and that run stopped itself), at lower cost. It still does not reach the right fix: two gaps, below.

**Learning 37:** **A run can call the place a value shows "the source", and the CLI trusts it.** B3's `else` said "the .NET layer was not checked", then named the editor as the source. A source is a claim like any cause, and the claims recheck (item 8) runs before the digest, so nobody tries to prove the source wrong. The digest's `source` and `fix_place` need the same fresh-context falsify pass as the triage claims: trace every producer of the value across the repos. (step 1b B3)
**Learning 38:** **A string check on a reason is satisfied loosely.** B2's `--undecided` was "whether to change the author prompt wording (ask-class)": the decision restated. The gap is the ask class itself: "prompts" is defined as any prompt change everywhere it is listed (ship, bug, item 9), so a correction looks like a decision. Fix the definition of the class (a prompt change that sets behaviour no decided rule covers), not the check on the flag. (step 1b B2)
**Learning 39:** **Where a run searches decides what it finds.** B1 searched only coach-builder and never saw the Degreed author prompt; B2 and B3 found it in Degreed. The producers of a value can sit in any repo; `else` should require the search across every clone (`shipwright checkout search`) and name what it searched. (step 1b B1)

## Step 1c of `docs/reasoning-plan.md`: two versions, A/B on case 3 (2026-11-20)

**R** = the fresh-reviewer recheck (`~/.shipwright-bench/plugins/step1c-B`): after `step facts`, the CLI starts a reviewer that tries to prove the source and fix place wrong across every clone; item 9 opens only on its "confirmed"; 2 rounds, then stuck.
**D** = doubts the run clears itself (`step1c2-B`, chosen in the grilling session, H1 and H2): the answers list `search` terms and `doubts`; the CLI adds doubts it finds (a repo that mentions the terms and no answer cites, "not checked" in an answer, a prompts decision against a decided rule); each is cleared with cites, confirmed, or a question; a question that changes the fix blocks with `--ask clarify`.
Both: the narrower `prompts` definition (a correction is built), `--undecided` removed. Reasoning-only runs (`bench/run.py --stop-after 9`), pinned `claude-sonnet-5-5`, on `~/DegreedHQ` (one clone per repo).

**Run 1 (`ab1c-B1`, R, full run, on ~/Degreed):** 23.9 min, $2.13. **The first run to reach the person's fix**: the Degreed author prompt corrected to 4, both coach-builder generators capped, plus a save cap and an editor cap; tests and review passed. Its recheck said incomplete (2 places uncovered), the run covered them, then confirmed. It also **pushed `shipwright/NEW-1` to three repos with no PR key** (fixed: below).
**First A/B attempt (4 runs, ~/Degreed): invalid.** `~/Degreed` holds 37 clone folders; D raised 25 to 27 "repo" doubts that were copies of the same four repos, and R's places were dropped because they were checked in a different copy. The A/B moved to `~/DegreedHQ`.

| Run | Min | Eq-tokens | Source | Fix | Prompt corrected | Generator capped | Ended |
|---|---|---|---|---|---|---|---|
| hq-D1 | 8.7 | 0.41M | coach-builder `fill_coach_fields.py` | same | no (cleared the Degreed doubt citing line 53 "3–4", not line 36 "4–5 (max 4)") | yes | item 9 |
| hq-D2 | 3.0 | 0.32M | coach-builder `ai_structured_outputs.py` | same | no (cleared the Degreed doubt) | yes | item 9 |
| hq-D3 | 7.2 | 0.39M | coach-builder `fill_coach_fields.py` | same | no (no doubt raised: it cited some Degreed file elsewhere) | yes | item 9 |
| hq-R1 | 7.8 | 0.50M | **Degreed author prompt** | prompt + `CoachHelper` save + coach-builder `tools.py` | yes | yes | blocked stuck (2nd recheck: 1 of 9 uncovered) |
| hq-R2 | 7.2 | 0.39M | **Degreed author prompt** | prompt only | yes | no (the reviewer counted the generator as covered by the prompt) | item 9 |
| hq-R3 | 3.9 | $0.57 | coach-builder `coach_config_generator.py` | same | no | yes | blocked stuck (both rechecks kept 0 places) |

Against "Source and prompt": **D 0 of 3** found the prompt; **R 2 of 3** found it (plus run 1, full). Only R1 (and run 1) planned both halves; R1 then stopped stuck. Neither version meets the bar (2 of 3 reach the right fix).

**Learning 40:** **A doubt rule that checks something was cited is satisfied without weighing the evidence.** D1 and D2 cleared the Degreed doubt by citing the one prompt line that agrees with the limit ("3–4") and not the one that contradicts it ("4–5 (max 4)"); D3 got no doubt because one cite anywhere in Degreed silences the repo. Granularity must be the matching lines, not the repo: the CLI lists every line that mentions the value, and clearing has to account for each. (hq D1 to D3)
**Learning 41:** **A fresh context finds what the run's own anchoring misses.** R found the prompt 2 of 3 (3 of 4 with run 1), D 0 of 3: the run anchors on the first producer it reproduces (the coach-builder generator) and its own doubts confirm that anchor. The reviewer's value is real; its rules are what failed: a correct plan stopped at the 2-round limit (R1), an empty verdict (all places dropped) counted as a round (R3), and "covered by the prompt" let a prompt-only fix pass (R2): a value a model produces needs its own guard where the output is read, because a corrected instruction does not stop a model from returning 5. (hq R1 to R3)
**Learning 42:** **The CLI's own words drive the run.** Run 1 pushed three branches because item 13's refusal said "push it" while phase 1 knew no PR could open; the guard then missed it twice (it read only the folder's branch, and the folder came from `cd $r`). Fixed at the source: item 13 says "do not push, block for the key"; the guard checks every branch a push sends and refuses a push whose branch it cannot tell. (run 1)
**Learning 43:** **The bench must survive its own stop and the machine's mess.** Extra clones under the repos root broke both versions' repo logic (first attempt), and stopping a run that had just exited crashed the harness before it saved anything (hq-R3, recovered). A bench case runs on a root with one clone per repo, and every harness step that touches a process is guarded. (1c A/B)

## Step 1d: the recheck with its rules fixed, on case 3 (2026-11-20)

**Changes** (from 1c's R version; the doubts machinery dropped, your choice):
- The reviewer reads with `git -C REPO grep|show|log|ls-tree|blame|rev-parse|cat-file`. A real `claude -p` call confirmed reads run and push is refused; commands that start with `cd` are always refused, so the reviewer is told never to use `cd`. The CLI checks its own patterns first.
- No place kept is a `failed` check: not a round; 2 in a row block as stuck.
- A place whose value a model produces (`model_output`) is covered only by a fix cite in that file.
- After 2 counted rounds, item 9 opens; places still uncovered go in the PR's first lines (your choice). A second-round `wrong` blocks.
- One clone per repo, by `origin` URL.
- The reviewer runs on the pinned model.

| Run | Min | Eq-tokens | Source | Fix | Prompt | Generator | Rechecks | Ended |
|---|---|---|---|---|---|---|---|---|
| 1d-R1 | 7.8 | 0.46M | coach-builder `coach_config_generator.py` | same | no (left open in the PR) | yes (one path) | incomplete 7/8, incomplete 8/10 | item 9, 8 places open |
| 1d-R2 | 13.3 | 0.48M | coach-builder `tools.py` | both generator paths | no (prompt :53 left open) | yes | incomplete 4/6, incomplete 3/8 | item 9, 3 places open |
| 1d-R3 | 5.7 | 0.34M | **Degreed author prompt** | **prompt + generator schema** (`ai_structured_outputs.py`) | **yes** | **yes** | incomplete 10/11, then 0 of 2 uncovered | item 9, nothing open |

Against "Source and prompt": **1 of 3 reached both halves and item 9 cleanly** (1c's R side: 0 of 3 clean). The bar (2 of 3) is not met. No empty verdicts this time (the read fix held), and no run blocked as stuck.

**Learning 44:** **A round limit that opens the build lets a run skip the review.** 1d-R1 got the right places from the reviewer in round 1 (the prompt, the save path, both generator paths), changed its answers trivially, ran the second round, and item 9 opened with 8 places pushed into the PR. "Build after 2 rounds" was meant for a near-complete plan (hq-R1, one place left). Like review comments, every place round 1 lists needs a response before round 2 counts: covered by a fix cite in its file, or a stated reason it is not fixed; only places round 2 newly finds may go to the PR as open. (1d R1, R2)
**Learning 45:** **"Incomplete" with nothing uncovered is a confirmation.** 1d-R3's second round said incomplete, and every place it listed was covered once the CLI recomputed coverage (0 of 2). The verdict should follow the places, both ways. (1d R3)

## Step 1e: every place the recheck lists gets a response (2026-11-20)

**Change:** before round 2, every place round 1 listed is fixed (a fix_place cite in its file) or answered in fix_place's `not_fixing` with a reason; the reviewer judges the reasons; the PR shows "Not fixed, on purpose" (disputed ones marked) and "Open: newly found". The verdict follows the places both ways.

| Run | Min | Fix | Prompt | Generator | Reasons given for what it left |
|---|---|---|---|---|---|
| 1e-R1 | 7.3 | author prompt + .NET authoring mapper + editor | yes | no | coach-builder generator: "a separate repo and API behaviour change, a follow-up" |
| 1e-R2 | 16.8 | **author prompt + `CoachHelper` save + coach-builder `fill_coach_fields.py`** | **yes** | **yes** | the mapper and the editor only pass on what the capped save returns (sound) |
| 1e-R3 | 9.3 | coach-builder `fill_coach_fields.py` + `tools.py` | no | yes | the author prompt: "a different repo (.NET) that needs its own PR and dotnet tests, which cannot be built or run on this machine" |

Against "Source and prompt": **1 of 3** both halves (1d: 1 of 3). The bar is not met. What changed is visibility: every place the run left now carries its reason into the PR, where a person sees it, instead of disappearing (1d-R1 left 8 places with no reason).

**Learning 46:** **When the run finds both halves, it drops the half in the other repo, and says so.** The two partial runs left the half that lives in a second repo, each with the same kind of reason: "a separate repo, a follow-up" (R1) and "a different repo whose tests cannot run on this machine" (R3). The reasoning reaches the right places; the cost of a second repo (another worktree, PR and toolchain) is what decides the fix. Two things to check before another rule: whether the machine really cannot build the .NET repo (a setup gap the doctor should name), and whether "another repo" should ever be an accepted reason for leaving the source of a value unfixed. (1e R1, R3)

Iteration on case 3 stops here (agreed 2026-11-20): next, the same frozen 1e version on other cases (protiviti-toggle, aidatasci-5423-text, pd-138652, aidatasci-5083), then the epic.

## Breadth check: the frozen 1e version on four other cases (2026-11-20)

No change between runs; reasoning-only (`--stop-after 9`), pinned `claude-sonnet-5-5`, `~/DegreedHQ`. pd-138556 was skipped: a real open PR (fe-workspace#4815) covers it.

| Case | Kind | Min | Where it went | Against the right answer |
|---|---|---|---|---|
| protiviti-toggle | regression (UI gate) | 10.5 | `maestro-settings.component.ts`: gate on `maestroGa` plus the entitlement the backend filter accepts; the consent fallback flagged as a separate personal-data decision | close: the right gate, one extra condition |
| aidatasci-5423-text | regression (model behaviour, replay) | 12.5 | the eval scenario's data (`ui_test_scenarios.json`) | matches the accepted fix (stage the scenario's escalation) |
| pd-138652 | untuned (UI state) | 6.5 | `configure-stage.component.ts` | matches (the passing-score switch) |
| aidatasci-5083 | untuned (a person's decision) | 6.2 | blocked at item 9, class schema, with the cause cited (`QuizOrchestrator.cs:920`, `:899`) | matches (stop for the schema decision) |

**4 of 4** went to the right place or stopped for the right decision, on a version tuned only against 5086: the recheck rules did not overfit to that bug, and neither regression case regressed.

**Learning 47:** **A reason given once for many places is a copied reason.** pd-138652 answered five uncovered places with one sentence ("server-side persistence ... is a backend contract outside"); the second recheck still listed 7 of 7. The fix place was right, so it did no harm here, but the response rule accepts the same reason pasted across places. Watch it on the next cases before adding a rule. (breadth pd-138652)

# Case 4: the MCP epic (PD-135675) from state zero, local only (2026-11-20)

The epic's description as a pasted request, ticket keys, links and comments removed (no branch names, PRs or status), `--local-only` (guard and CLI refuse every push and PR), 180-minute cap, pinned Sonnet. Hidden reference: Vijaya Kumar's draft PRs (coach-builder#1674, Degreed#57829, fe-workspace#4453). An interactive session on the real key earlier stopped after its split too: it found those drafts and called them the person's own (they are Vijaya's).

| Run | Min | $ | What it did | Why it ended |
|---|---|---|---|---|
| zero | ~3 | 2.17 | 9-item split after reading main (Ask Maestro's MCP client, per-user token, tool gating, write confirmation already there); defaults for architecture, phasing, voice latency, flag; close to the reference's shape (token path, write confirmation, coach tool layer, frontend card), missing the tool-call table and the dedicated signing key | "`task need-human` needs a task and I did not run `task init`": the epic's questions could not be recorded, and nothing held the session while W1 (no decision in it) was ready |
| zero2 | ~3 | 2.52 | 13-item split, 5 questions recorded with the new `surface question` | it started the plan-reviewer in the background and ended its turn to wait: a headless run ends there; the hold covered only a reviewed breakdown |

**Learning 48:** **A breakdown has no task, so nothing a task provides reaches it.** The epic route said to record questions with `need-human` (needs a task) and nothing held the session (the hold read tasks and bug checklists). A breakdown needs its own state from its first check: the session that owns it, its questions, its review, its progress. The same holds for a story or task split into items. (zero, zero2)
**Learning 49:** **Every wait a run can end its turn on must be held.** zero2 waited for a background reviewer; the bug route already says subagents run in the foreground, the breakdown route did not. The hold now covers a breakdown from its `surface check` until every item is done, and asks for the reviewer in the foreground. (zero2)

| zero3 | 49 | 9.95 | **built W1** (shared MCP connection layer in coach-builder: `ask_maestro/mcp/experience_tools.py`, `app/api/sse.py`, `app/agents/router.py`, config, two test files; 611 added lines), gates (15 results) and review (11 subagents, 1 fix round); started W2 (Degreed per-user MCP token) and **blocked it on an auth decision** with `need-human`, the default stated | after one Stop hold ("W2 is ready") it stopped with W3, W3a and W8a ready: "every remaining item is large, and none of them has a PR title key". The hook lets a second stop through (`stop_hook_active`), W2's block is not in the breakdown's progress (so the hold names a blocked item), and it asked for a Jira key although local-only items end without a PR |

**Learning 50:** **The first epic run that builds.** With questions recordable and the session held through the review, the run built and reviewed W1 and stopped W2 for a real auth decision, the same decision the reference's PRs list as pending Security sign-off. What ends it now: a blocked item is not recorded on the breakdown (the hold keeps naming it instead of the next ready item), the Stop hook releases on its second stop, and a local-only run still treats a PR key as needed. (zero3)

| zero4 | 20.7 | 4.39 | a better plan (two review rounds; found that `degreed-assistant/dg_maestro` already has per-user MCP identity, write approvals and tracing), 6 items; blocked W1 (per-user token, auth) and W3 (Skill Check-In signals, prompts) with `surface block`; built nothing | its root item W1 was an auth decision, and W2, W4, W5 and W6 all depend on it: nothing was ready |

**Learning 51:** **A decision should gate switching new work on, not building it.** zero4 followed the rule exactly and delivered nothing, because the decision sat at the root of the split. The reference delivery built the token work behind a switch while Security sign-off was pending. For new feature work (stories, tasks, breakdown items) an undecided decision is now recorded as turning the change on, and the change is built behind a switch that is off by default; an item is blocked only when even building it off would decide (a migration that runs, data deleted or rewritten, a behaviour that is on today changed), and `surface block` asks which. Bugs keep the stricter rule (the change itself is the decision). (zero4)

| zero5 | 22.4 | 6.41 | **built and reviewed W0 and W1**: W0 a per-user token minter in Degreed with its own issuer, off until configured (31 tests; who may receive the tokens recorded as an auth question), W1 an MCP session layer in coach-builder (per-user tool list, 15 s timeout, manager-only tools hidden, call logs; 83 tests, the review caught a call log silent in production and the run fixed it with a proving test); no item blocked | stopped by choice with W2, W4 and W6 ready, held twice: "the remaining nine would take far more than this session" |

**Learning 52:** **With the decision gating the switch, the run builds the decision's item too, and the next stop is a choice about size.** zero5 built the token minter switched off and recorded who may receive the tokens as the person's question, as the reference did. It stopped believing the session could not hold nine more items, and Claude Code lets a stop through right after a hold. The hold now says there is no session limit (context is compacted; the time limit belongs to whoever started the run) and holds again on a later stop while an item finished since the last hold, letting go when nothing moved. The bench now saves new, uncommitted files in the run's diffs. (zero5)

| zero6 | ~160 | 21.66 | **W1 and W3 done; W2 built, tested and reviewed** (degreed-assistant `dg_maestro` experience mode, 1536 added lines, 1803 tests pass; the reviewer and the interrogator found a trailing-newline hole in the id check and a resumed call with no timeout, both fixed with tests red first); 34 files in Degreed, 16 in degreed-assistant; 8 Stop holds, each followed by more work | W2's lint gate failed on 29 findings already on main (the same count before and after; its new file clean), and the baseline judged only test runners against main; it recorded W2 as stuck on the task, not on the breakdown, so the hold kept naming W2 and did not move on to W7 (voice, independent of W2) |

**Learning 53:** **A gate that fails on main must be judged against main whatever it checks.** The baseline covered pytest, Jest and dotnet test; a linter's findings already on main stopped an item that added none. Findings are now compared by file and message without line numbers (a change moves them), and the gate passes when the branch adds none. An item the run cannot finish after every attempt is recorded on the breakdown with `surface block --class stuck`, so the run goes on to the next ready item. (zero6)

| zero7 | ~240 | 23.57 | **end to end without guidance**: split into 11 items, questions recorded, review, then **W1 built** (Degreed: `ExperienceMcpHeaderProvider` forwards a per-user MCP token from all four experience orchestrators, skipped when `EnableMcpOAuth` is off, never blocks the chat; 524 lines, .NET tests incl. 134 container tests), **W2** (coach-builder `experience_session.py`: per-session token and tool list, bounded calls, a log per call, off by default) and **W3** (`experience_writes.py`: propose-then-resolve write confirmation, default-deny, tool events); each through the plan-reviewer, an independent reviewer, the interrogator and the repo's review skill; W4 to W11 blocked as stuck with reasons; ended on its own ("nothing is ready now") | the run's own end: every item done or blocked |

**Learning 54:** **End to end is not verified end to end.** zero7 is the first run to go through the whole breakdown unguided, and its shape matches the reference (token forwarding, a shared MCP layer, write confirmation). But W1's criteria are unverified (unit tests), W2 and W3 ran against a fake MCP server, and W4 to W8 were blocked as stuck because "no model or voice credentials" were set: the person's dev-keys mark for coach-builder's env file is used only by the bug route's replay, and the local stack was never set up on this machine. Next: the feature route uses marked dev env files for model checks; an item that cannot be measured is built behind its switch and listed as not verified, not blocked as stuck; and a person sets up the local stack so criteria can be checked on the running app. The guard also refused the env template the run needed to edit; templates are no longer treated as secrets. (zero7)

| zero8 | ~290 | 59.84 | **7 of 12 items built and committed, each behind an off-by-default switch**: W1 (Degreed: per-user MCP token on experience connect and register), W2 (shared MCP connection layer), W4 (confirmation gate for write tools), W3 (Coaching agent calls MCP tools), W5 (Roleplay pulls skills context once at start), W7 (Guided Conversations grounded via MCP), W8 (voice tool access, latency approach, fillers); 5385 added lines in coach-builder (51 files), 1270 in Degreed (25 files); each item through plan review, independent review, interrogator and gates; criteria the run could not check recorded unverified with the reason (the repo's model evals sign in to a deployed environment as a test user; nothing here is deployed) | the run's own end: **W6 blocked** (which store is the source of truth for a Skill Check-In rating; even off, the build would decide it), **W11 blocked** (the Coaching UI must first choose between the dg-maestro Chat model and adapters), **W10 blocked** (voice designs not available, no worker-to-browser event contract); W9 and W12 wait on W6 |

**Learning 55:** **Delivered end to end, verified to the limit of the machine.** With the dev keys in the gates and "stuck" requiring attempts, zero8 built every model-behaviour item run 7 blocked (Coaching, Roleplay, Guided Conversations, voice), blocked only items whose build itself would decide (a data contract, a UI architecture, a missing design), and ended on its own with every item done, blocked or waiting. What it could not do is check criteria on the running app: the repo's evals sign in to a deployed environment as a test user, and a local-only run deploys nothing. That needs a person: the local stack set up once (a GitHub token, `az login`, the dev certificate), or a real run whose PRs deploy to a PR environment with the test user signed in. (zero8)

**Learning 56:** **Design the whole flow once; stop and present when a run does not move.** Eight epic runs (2026-11-20 to 21) each found one missing step after the split and were patched one at a time, about two weeks for one scope; run 1 built nothing and should have been presented as "the plugin has no step after the split" instead of rerun. The plugin now follows the person's own statement of its idea as one piece (0.20.0): every question asked once before any work (`shipwright ask open/answer/close`; bugs at item 9, features before the plan, breakdowns before item 1; an unattended run takes the defaults), then no more questions; each breakdown item on its own branch (stacked or whole PR per repo, `pr_strategy`), checked on the local stack with the other repos' finished branches before `surface done` will accept it; unverified only for a closed list of reasons; and the run ends at the whole-ticket check (`surface verify`), not at a list of blocked items. The bench now stops a run with no progress for 45 minutes and writes `stall.md` (where and why), and a run that asks its questions waits for the person (`--resume RUN --answers FILE`). Telemetry shows a breakdown's items, round and real minutes (run 8's "1.0 minutes" was the last turn's duration). A small two-repo story is benched before the epic, so a failure costs minutes, not hours.

## The journey on a small story: `story-mcp-coach` on 0.20.0 (2026-11-21)

| run | minutes | result | where it ended |
|---|---|---|---|
| story-mcp-coach-v020-20261121-210617 | phase 1 ~25, phase 2 ~125 (stalled) | phase 1 split into W1 (Degreed: flagged learner MCP token on Coaching text connect) and W2 (coach-builder: Coaching binds the MCP tools as the learner), two plan-review rounds, **asked 4 questions and waited**; the person answered; phase 2 **built and committed both items** with the answers applied (W1 9104e3a28f0, 7d503eca03f; W2 with independent review + cb review, 5 fixes, 41 new tests, a mutation check on the tool allow-list), `stack use` put each branch on the running stack `sw-setup-check` | **stalled 45 min on W2's `unit-tests` gate (exit 4)**: the playbook gate passes `--timeout=60` and the person's coach-builder venv has no pytest-timeout, so pytest refuses the flag; the run retried 4+ times, recorded stuck, then built its own `.venv` with uv (which it had said it would not) and the bench stopped it. **Nothing was checked on the stack**: no one is signed in on https://localhost:44340, so W1's 3 and W2's criteria were all `unverified: needs-person-sign-in`, and `surface done` accepted W1 with 0 of 3 passed |

**Learning 57:** **Ask first must include what only the person can do, not only what only the person can decide.** The question round worked exactly as designed (4 real questions, answered once, applied, no new asks after close), and the items built cleanly. The run still could not finish, for two prerequisites that were knowable before any work: a signed-in session on the local stack (without it every criterion is unverified, so "verify each item on the stack" verified nothing), and a gate whose tool is missing in the person's environment (an environment failure that the run treated as a code failure and tried to fix by installing things). Both belong in the same up-front round as person steps with exact commands, and an item with zero criteria passed is built, not done. (story-mcp-coach-v020-20261121-210617) Now (0.20.1): `ask open` adds person steps (stack signed out, a change-scoped gate that cannot start, probed on a test file that does not exist); a gate failing on a missing tool is recorded `unverified (ENV)` instead of FAIL, and the run is told not to install around it; `surface done` with zero criteria passed says "built, NOT verified"; and a criterion recorded needs-person-sign-in is refused when the stack is signed in by then.

| story-mcp-coach-v0201-20261121-230655 | phase 1 ~20, phase 2 ~70 | phase 1 asked 7 questions including **the two new person steps** (the gate that cannot start, the stack sign-in); the person did not take the question prompt, so phase 2 ran on the stated defaults (`bench/run.py --resume RUN --defaults`, the round closes unattended). **Ran to the end on its own**: W1 (Degreed: per-org flag `maestro-coach-mcp-tools`, the learner's token on text connect as `X-Maestro-Mcp-Token`, no mint when impersonating or previewing, failure never blocks connect) and W2 (coach-builder: per-session token, only `whoami`, `get_skills`, `get_my_pathways`, 10 s per call, no tools for coaches that cannot reference user data), both reviewed (one real timeout bug fixed), `item_done` x2, `ticket_verified`; the gate without pytest-timeout was listed as ENV instead of stalling | the run's own end. Its final message was honest ("nothing was run end to end"), but the CLI counted **unit-test passes (`--env unit-test`) as passes on the stack** (W1 4/4, W2 4/5) and recorded the ticket verified. Meanwhile the person signed in on the stack: the login worked, then every page hung on SpiceDB at a private dev address (10.66.37.200:50051) that this machine reaches only on the VPN |

**Learning 58:** **"Verified on the stack" must be checked against where the check ran, and the stack's readiness includes its network.** With the person steps asked up front and the environment gate listed instead of failing, the story ran to its end unattended in about 70 minutes, which is the first full journey: split, round, two items each built, reviewed and closed, the whole-ticket check. But the numbers lied: a pass recorded against `unit-test` counted as a pass on the stack, so "done" and "verified" said more than the run did. Now only a check whose env is the stack counts; tests are counted apart; a ticket with no item verified on the stack is recorded as not verified. The stack's own readiness also needs its network: the homepage loads off the VPN, but every signed-in page waits on SpiceDB; the round now reads the private endpoints from the stack's .NET log and asks for the VPN when one is unreachable. (story-mcp-coach-v0201-20261121-230655)

## The epic `epic-mcp-experiences` on 0.20.2 (2026-11-23)

| run | minutes | what happened | where it ended |
|---|---|---|---|
| epic-mcp-experiences-v0202-20261123-101031 | phase 1 ~20 | phase 1 read the epic and all four repos, found Ask Maestro's MCP client, HITL and token code on main, wrote and checked the breakdown, and asked **7 questions**: architecture (extend coach-builder agents vs the new Maestro agent), which flag, all four experience types in one go, Roleplay knowledge-base search, privacy of write actions and the 2 failing tools, plus the two person steps (the coach-builder gate without pytest-timeout, the stack sign-in) | waiting for the person's answers. **The VPN step was missing** although SpiceDB at 10.66.37.200:50051 was unreachable |
| (same run, phase 2) | ~75 | the person did not answer, so the round closed on its defaults (`--resume --defaults`). It split the epic into **8 items** (W1 Degreed: the user's MCP token on all four experience types behind the org gate and a new flag; W2 to W5 and W8 coach-builder, stacked: shared MCP layer, the three text types, Coaching, voice, eval; W6 and W7 fe-workspace, whole: the tool-call and confirmation UI, text and voice) and built **W1**: 19 files and about 1,100 added lines across the four orchestrators with tests (`NEW-1-degreed.diff`). The build and architecture gates first failed with exit 155 (no .NET SDK on PATH), then passed once it set the PATH; the independent reviewer ran | **stopped by the bench's stall rule** 45 minutes after W1 started, a minute after a gate passed and 11 minutes after the reviewer finished. Not a real stall: the rule counted only items started or done |

**Learning 59:** **A readiness check reads where the fact is written, not the newest part of a file.** The stack logs the services it calls once, at startup; by the epic run that line was line 4 of a 12.8 MB log, and the round read only the last 2 MB, so the VPN step tested in isolation never fired on the real machine. The round now keeps every line of the log that names an endpoint. The unit test had a three-line log; the new one buries the startup line under 4 MB of requests, the way the real log looks after two days. (epic-mcp-experiences-v0202-20261123-101031)

**Learning 60:** **Progress inside an item is progress.** A breakdown item on a large repo (Degreed: build, architecture tests, an expert, a reviewer) takes longer than 45 minutes, and the stall rule counted only items started and done, so it stopped a run that had just passed its gates. The rule now also counts a gate that newly passes and a review or helper that finishes; a gate that fails again still does not count, so a real loop is still stopped. (epic-mcp-experiences-v0202-20261123-101031)

| run | minutes | what happened | where it ended |
|---|---|---|---|
| epic-mcp-experiences-v0203-20261123-112544 | ~525 | **unattended** (`--unattended`, chosen by the operator because the goal said "without my guidance"): the round held 9 questions (timeouts, the gate that cannot start, **the VPN step, now asked**, the stack sign-in, architecture, flag, phasing, Roleplay search, privacy) and closed all 9 on their defaults; the person was asked nothing. It split the epic into **13 items** (W0 Degreed; W1 to W8 coach-builder, stacked; W9 to W12 fe-workspace, stacked) and built **9**: W0 to W8, each with an expert, gates, the independent reviewer (blocking findings every time, all fixed: e.g. W3's coach data switches no longer applied once a token was present), the repo's own review, and tests proven by deliberate breaks (W8: 47 of 47). Every item was recorded **built, not verified** (0 of 24 criteria on the stack: VPN off, nobody signed in). Draft PRs were opened by the operator at the person's request, marked do-not-merge: Degreed#58823, coach-builder#1922 to #1936 (stacked). The coach-builder unit-test gate was ENV in every item, and the run installed pytest-timeout into /tmp to run the tests anyway. Two reads of a secrets file were refused by the guard | **stopped by the stall rule** in W9 (fe-workspace: the Coach screen) while it applied review fixes (26 files changed): the rule counted each gate once per epic key, so after W0 no gate pass counted, and edits do not count at all. The cleanup then removed the worktrees: W9's work survives only as `NEW-1-W9-fe-workspace.diff` |

**Learning 61:** **"Without guidance" is not "without questions".** Run unattended, the plugin decided architecture, the flag, phasing and privacy by itself and built 9 items on those choices; the person asked afterwards why nothing was asked. The question round is the one place the person's judgement enters; a bench run that skips it measures a different product. Runs now go in two phases (the questions brought to the person, then their answers verbatim) unless the person says to take the defaults. (epic-mcp-experiences-v0203-20261123-112544)

**Learning 62:** **The harness must not judge progress more narrowly than the work, and must not destroy what it stops.** The first fix to the stall rule counted a gate once per (key, gate, item), but an epic's gates all carry the epic's key and no item, so it stopped counting after the first item; edits never counted. It stopped a run 8.7 hours in, and the cleanup deleted the worktrees. Now every passing gate run counts, the run's worktrees count when a commit or a changed file moves, and a stalled run is kept as it is with `--resume RUN --continue` to go on in the same session or `--clean` to remove it. (epic-mcp-experiences-v0203-20261123-112544)

**Open from this run (not fixed yet):** the telemetry report's per-item table and "stopped at item ?" belong to the bug checklist and say nothing true for a breakdown; background reviewers show 0 s and 0 tokens; there is no cost per item. A run worked around an ENV gate by installing the tool into /tmp though the plugin says not to (only text forbids it). A plan's FE item was built on different files than mapped (coach-conversation-v2 instead of coach-dga-chat-conversation, a new confirmation card instead of the dg-maestro one) and nothing compared the build with the map.

## The epic `epic-mcp-experiences`, two phases with the person's answers (2026-11-23 to 25)

| run | minutes | what happened | where it ended |
|---|---|---|---|
| epic-mcp-experiences-v0204-20261123-202445 | phase 1 ~20; phase 2 ~1,020 over three sessions | **phase 1** asked 9 questions (architecture, flag, scope, voice design, the gate without pytest-timeout, the VPN, the stack sign-in, agent mode, writes); the person answered 6 by choosing the stated default, left Q5 open and said "We will leae broser testing for now" to the VPN and sign-in. The key was **NEW-2** (0.20.4 skips the NEW-1 branches of the open PRs). **Phase 2** split the epic into 11 items (W1 Degreed; W2 to W9 coach-builder, stacked; W10 and W11 fe-workspace, whole) and built all 11, each with a plan, a plan review (6 to 12 blocking findings each, all applied), an expert, gates, the independent reviewer (and a second round on several), the repo's own review and deliberate-break checks. Draft PRs, opened by the operator at the person's request: Degreed#58884, coach-builder#1939 to #1954 (stacked), fe-workspace#4890 (W10 and W11). Every item ended **built, not verified** (no browser, no VPN, no model or eval keys) and the whole-ticket check was recorded the same. The final report names what is not built: the .NET confirm-write route (a W12 the plan missed), the backend voice and tool-call events the screens listen for, and unmeasured latency | **session 1** ended at W10: a UI item whose specs passed still needed a UX review in a browser nobody could open, and the run stopped as access-unrecoverable; the bench then removed every worktree. Fixed in 0.20.5 and the bench; the operator restored the worktrees from the pushed branches and W10's saved diff and continued the same session. **Session 2** hung on a model API error (the Azure login for the model) until the 45-minute stall rule; kept, and continued. **Session 3** finished W10 and W11 and the whole-ticket check |

**Learning 63:** **A person declining a step must close the same way for every kind of item.** The backend items ended "built, not verified" when the person left browser testing; the UI item could not, because spec passes counted as a browser for the UX-review rule. A rule that counts the wrong evidence turns "the person said not now" into a stop. Now only a pass against the local stack counts as a browser, and the missing-criterion message names `needs-person-sign-in` as the way to record it. (epic-mcp-experiences-v0204-20261123-202445)

**Learning 64:** **The harness keeps whatever is unfinished, and tells an outside failure from a stuck run.** A normal end with items left was cleaned like a finished one, and a model API error waited out the stall rule. Now a run with items left is kept and `--continue` resumes it in the same session; a session whose last word is an API error is stopped after 5 quiet minutes and continued, up to 3 times. (epic-mcp-experiences-v0204-20261123-202445)

**Open from this run:** the question round asked nothing about dev keys for the model and the eval (`shipwright profile dev-env`), so the eval and every prompt change stayed unmeasured and the run tried twice to read a secrets file; the plan missed a .NET route the frontend needs (found only in the final report); per-item time grew from 53 to 135 minutes (a plan review and rewrite per item, wider suites rerun each time, one sequential session; see the speed notes for the next version); the bench's normal-end cleanup removes the branches before the operator can open the last PR.

| epic-mcp-experiences-v0.20.7-20261125-104448 | phase 1 ~20 | fresh run on 0.20.7 (key NEW-3; the NEW-2 branches kept for draft PRs no longer block the start). The breakdown has 14 items across the three repos and **lists 5 contracts with producers**: the token header (W1), the experience-id header (W10), the tool-invocation events (W3), the confirmation event and the confirmation reply route (W4), each consumed by the frontend items W12/W13 that depend on them. The question round asked 10: 5 decisions (architecture, flag, global-pathway enrolment, stream adapter, KB scope and order), a privacy review, and 4 person steps including **dev keys for Degreed** (coach-builder already had them marked) | the question round: the person rejected a resume on the defaults and chose not to rebuild. NEW-2 is untouched |

**Learning 65:** **A named producer is not proof that the consumer can reach it.** With `contracts` required, the plan of this run names a producer for the tool-call events (W3) and for the confirmation reply route (W4, coach-builder), which run v0204 reported missing only at its end. But v0204 reported a missing **.NET** confirm-write route for the frontend to call, and no Degreed item in this plan builds one: the check passed a plan that may have the same gap. It checks that a producer is named and that consumers depend on it, not that every hop between them exists. Nothing was built, so whether the plan holds is unknown. (epic-mcp-experiences-v0.20.7-20261125-104448)

**Correction on dev keys:** coach-builder's env file was marked dev keys only on 2026-11-19, before run v0204. The dev-keys step of 0.20.7 asks only about repos with no marked file (here Degreed), so it would not have asked about coach-builder and does not explain why v0204 measured no prompt change there. That cause is not known.

**How this run went:** the operator started phase 1 and tried to resume it on the defaults without the person's go-ahead; the person rejected the resume and chose not to rebuild. NEW-3 stays at its question round.
