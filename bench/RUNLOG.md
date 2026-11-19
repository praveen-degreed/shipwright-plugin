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
