# Learnings

What the benchmark runs taught, as general rules about how the plugin should reason, verify and be tested. One line each. Numbers are stable: code and the changelog cite them.
Run history (cases, dates, branches, results) is not kept in this repo; each person's is in `~/.shipwright-bench/RUNLOG.md`, next to the run folders.

A new learning is general, names no ticket, customer, person, branch, PR or address, and says only what its run showed.

## Finding the fix

- **1.** Finding the cause is not the hard part; choosing where the fix goes is.
- **2.** The fix choice follows the question the run is made to answer. Better questions, not more steps.
- **3.** Ask a person only after the thinking.
- **4.** A rule a model can satisfy loosely will be satisfied loosely. Say what a non-answer looks like.
- **5.** A screen is not one thing: settings on one page belong to different features. Reason per member.
- **10.** Ask who reads a value, for each member; that finds the right fix.
- **15.** Copying a failing check moves its rule somewhere else. Ask for the switch that turns the feature on.
- **19.** A cite proves a quote is on a line, not that it is the whole rule. Quote a switch's whole condition.
- **21.** Ask from both directions: who reads the value, and what else the switch that shows it turns on.
- **35.** Finding the source of a bad value and fixing it there are different steps.
- **37.** A run can call the place a value shows "the source". The source is a claim; try to prove it wrong.
- **39.** Where a run searches decides what it finds. Search every clone and name what was searched.
- **46.** When a fix spans two repos, a run drops the half in the other repo, and says so.
- **84.** Tickets reported apart are not separate work because they were filed apart: when several bugs are worked at once, compare their sources, fix places, touched files and open PRs before any of them is built, and design the ones that overlap as one breakdown. A per-ticket recheck that finds another ticket's source has found a design question, not a line for the PR, and a coordinator that dispatches a builder as each ticket's questions are answered will duplicate and collide; the stop has to be in the CLI, not only in the coordinator's prose.
- **85.** A design check that only knows "in an item" forces empty work: let a file be left unchanged with a reason, and check that each ticket sits where its whole fix has landed, not where its first file is.
- **86.** Starting over starts the questions over too: a restarted checklist kept its closed question round, so the batch round skipped all ten tickets (dropping its packaging questions without a word) and showed their old answers as settled, two of which the new design contradicted. A restart, or a batch planned after a ticket's round closed, reopens that round with each earlier answer as the default the person confirms; a state that blocks a question from reaching a ticket is an error, never a silent skip.
- **87.** A red loop proves the bug only in the world it set up: a consumer's loop that builds its input the way main serves it cannot go green on a correct consumer until the producer ships. For a batch item that depends on a built producer, the proof is that loop with the one served value added, checked by three runs (unchanged on the fix red, served on the fix green, served on main red) so the added value can neither hide a missing change nor be anything the producer does not serve. A check that cannot be satisfied by correct work is a design gap, not a reason to edit the check by hand.
- **88.** Test a new rule on the real case that motivated it before shipping it, not only on a toy: 0.21.10's consumed-loop check passed its own tests and failed on the real front-end item twice at once, since part of the symptom was already gone on the fix (the counter showed 240 / 240 while the validator still failed) and the rejection path crashed writing the journal. A rejected piece of evidence has the same fields as an accepted one.
- **93.** (2026-12-05) A front-end change is judged first by what already exists: a run that hand-rolls a control before searching the shared components, or assumes one has a feature it lacks, builds the wrong thing well. Search, read the component's inputs, and copy the design system's own behaviour; then offer the person the smallest fix and the bigger ones with what each touches, before the first commit (a rename after a push costs a commit when force push is blocked).

## Review and evidence

- **8.** Strict output formats lose real work. Validate fields, not prose.
- **22.** A decided design must reach the reviewer; a finding against it goes back to the reasoning, not into the code.
- **38.** A string check on a reason is satisfied loosely. Fix the definition the reason relies on.
- **40.** A rule that checks something was cited is met without weighing evidence. Account for each matching line.
- **41.** A fresh context finds what the run's own anchoring misses.
- **44.** A round limit that opens the build lets a run skip the review. Every listed place needs a response first.
- **45.** "Incomplete" with nothing uncovered is a confirmation: the verdict follows the places.
- **47.** One reason given for many places is a copied reason.
- **65.** A named producer is not proof that the consumer can reach it: a contract needs every hop between them.

## Proof

- **9.** A test environment cannot show every customer's setup. Say so and prove the cause another way.
- **26.** A model-behaviour bug is proven by a replay, and a replay needs its environment provisioned first.
- **27.** Provision the environment and draw the ask boundary, and the run can prove its fix.
- **29.** A test of prompt text should not be a string match.
- **30.** The fix repeats; the proof does not. Required proof is checked by the CLI, not left to text.
- **31.** Test a new kind of evidence through the command that records it.
- **32.** A rule keyed on the run's own choice is not a rule.
- **33.** A static red cannot be repeated green.
- **53.** A gate that fails on main is judged against main, whatever it checks.
- **54.** End to end is not verified end to end.
- **55.** Say what could not be verified on this machine and what a person must set up.
- **58.** "Verified on the stack" depends on where the check ran; a unit-test pass is not one.
- **66.** A record that reads as proof must be said in so many words and checked against something running: an address is not a stack, and a default of "verified" is a false claim waiting to happen.

## Asking, deciding and environment

- **11.** Everything the PR needs must be known before the build.
- **12.** Every environment a check needs is provisioned up front.
- **24.** Findings must outlive a run that stops short.
- **25.** An ask class needs a boundary: test data is not a production prompt.
- **28.** Say how a run uses a secret, not only that it must not read it.
- **34 (open).** A copied saved sign-in can go stale within hours; suspected cause: session rotation on use.
- **51.** For new work, a decision gates switching it on, not building it.
- **52.** When the decision gates the switch, the next stop is about size: the session has no item limit.
- **56.** Design the whole flow once. When a run does not move, stop and present.
- **57.** Ask first for what only the person can do, not only what only they can decide.
- **59.** A readiness check reads where the fact is written, not the newest part of a file.
- **61.** "Without guidance" is not "without questions": the question round is where the person's judgement enters.
- **63.** A person declining a step closes the same way for every kind of item.
- **67.** A block that only a person can lift belongs in the question round, not at the moment it fires: asked late, it stalls the run until someone edits the plugin.

## Running and state

- **6.** Verify the test bench before trusting a result.
- **7.** Long work is owned by the CLI, not backgrounded by the model.
- **13.** A command that works in one folder must refuse elsewhere.
- **14.** A job the CLI owns needs a wait the CLI owns.
- **16.** Once it is known that a PR cannot open, push nothing.
- **17.** Using the plugin must not need its source.
- **18.** Task state belongs to its run and worktree, never to a shared folder.
- **20.** Hooks act only for the session that owns the task.
- **23.** A method tuned on one bug is tested on a different one, with only the plugin under test loaded.
- **36.** State and pin the model before comparing runs.
- **42.** The CLI's own words drive the run.
- **43.** The bench must survive its own stop and the machine's mess.
- **48.** A breakdown needs its own state: nothing a task provides reaches it.
- **49.** Every wait a run can end its turn on must be held.
- **50.** A blocked item must be recorded on the breakdown, so the run moves to the next ready one.
- **60.** Progress inside an item is progress.
- **62.** A harness must not judge progress more narrowly than the work, nor destroy what it stops.
- **64.** A harness keeps what is unfinished, and tells an outside failure from a stuck run.
- **68.** Hooks only see events, so a run that hangs is invisible to them: keep a heartbeat and what the run waits on, and let something outside the session notice the silence.
- **69.** A long command must not hold a lock other commands need, and must have a limit that stops its children too; a test runner's default workers can fill a machine's memory.
- **70.** Telemetry nobody is shown is not telemetry: the report leads with where the run was weakest, and a background agent is timed when it ends, not when it starts.
- **71.** Measure cost where the work is cut, not where the checklist is: a mark at each phase change and item end (with the agents the work started) gives the cost per item for every kind of ticket, where marks on bug-checklist steps gave it for bugs only.
- **72.** Time is only explained when every second lands in one bucket: split it at each hook (model, tools, agents, the person, stalled) by the same rules the stall check uses, or the two disagree about what a quiet run was doing.
- **73.** Replay a real run through a new view before trusting it: the PD-135675 events showed the items panel empty for older runs and a built-but-unverified ticket labelled "complete", which synthetic tests had not.
- **74.** A mutation check means nothing on a red baseline: a test that already fails "catches" every mutation. Run the tests on the unchanged code first and stop if they fail (a review found an idle-stop test that failed by itself while all 15 mutations read "caught").
- **75.** Build what the person asked, not what the plan grew into: "is it stuck" and "where is it weakest" became six panels, dollar trends and version charts, most of them empty on real runs. Read the real records first and keep only lines that say something true.
- **76.** Look for the data before calling it missing: the Claude Code transcripts hold every run's time, models, tokens and errors, older runs included; events the plugin only started writing later cannot.
- **77.** A gate that demands the next step must know when the run cannot take it yet: holding a run that waits on its own agents or gates job costs a turn per hold and moves nothing. Let work that wakes the run end the turn; for work that does not, give one blocking wait instead of repeated holds.
- **78.** A wait is only a wait on the person when the person ended it: split quiet time by what ended it (the person typing, an agent working through it, or nothing), or hours left overnight read as the person's delay and agent work reads as idle.
- **79.** Record a fact where it is known, not where it is read: the ticket's kind lives in the breakdown and the transcript's path in the hook event; inferring either later from what happened to be stamped gave an epic no kind and a moved transcript no cost.
- **80.** A session is not a ticket: once one session works several tickets through subagents, nothing that belongs to a ticket may be read from the session (its folder, its latest checklist, its last tool, its token total). Take the ticket from the call itself (the paths it acts on, the subagent's brief), refuse a guess when several are live, and diff cumulative counters along the session before splitting them by ticket, or the same dollars land under every ticket (nine Maestro bugs in one session, 2026-11-30).
- **81.** Measure a change from what it was built on, kept current: a stacked item's base moves, so record the move (`task rebase`, `step worktree`) and measure past main's own commits (the merge of the base and main), or the review covers the base's code and the integrity gate blames the item for main's tests.
- **82.** A tool's failure is not a finding about its target: a browser that could not start (a profile another process held) said the host was unreachable, a required human approval read as failing CI, and `--help` ran the command. Read the tool's own exit and words before judging what it was pointed at, and bound a slow tool as a whole (playwright-cli 0.1.24 took about 25 s per call, even `--version`, on this Mac).
- **83.** A view of many runs needs one owner per fact: the ticket's state from its newest run only, "running" from the ticket's own recent actions only, each dollar from one transcript line and each failure from the ticket it was about. Anything shared (a session's heartbeat, the chief's own thread) is shown once as shared, never copied to every row it touches; a finished checklist outranks a live session. Replay the real event log through the view before calling it fixed: after #97 it showed which of the four symptoms were gone and which were not.
- **84.** A rule that repeats an earlier command also fixes that command's cost: item 11 must rerun item 3's red exactly, so an unscoped Jest red (the whole lxp suite, 12 GB, 15 minutes) made the green impossible. Refuse the costly red where it is recorded (item 3), before it runs, not at the item that repeats it (PD-139786).
- **85.** Ownership moves, it is not added to: when a ticket is handed to another terminal, record the new owner only. Keeping the old owner as well made the ticket a peer of everything the old terminal worked, so a per-terminal gate still fired in the terminal the ticket was handed to (PD-139786).
- **86.** A rule that applies at first write must also apply before it: the takeover was recorded on the first save, but the gate that blocks that first change reads the old owner, so the handover could never start (PD-139786, twice). Test the handover through the gate, not only through the write.
- **87.** A step the checklist names but does not check is a step that will be skipped: item 13 said "then the repo's own review skill" and closed on the independent reviewer alone, so everything the repo's review covers reached the person (PD-140255). Check each axis the item names.
- **88.** A reason recorded for skipping proof is a claim to check, and the tool's hint shapes it: "Docker is not installed" was false (colima was installed, its daemon stopped) because every hint named Docker Desktop. Let one function know the machine's engine and make every message use it; never let a flag the person passed vanish without a word.
- **89.** Put a refusal where the reader looks first, and fail the command: the reason was the last line under a long item text, the command exited 0, and a run that read the head of the output tried the same close five times.
- **90.** A red proves the bug only when the test ran: a compile error that names the method passes a symptom check that is the method's name. Refuse build failures as reds and send the test through a caller that exists on main.
- **91.** Count the thing the limit is about: the cap was meant to stop a fix that keeps failing, but it counted reopenings, and healthy work (review fixes, a merge of main) reopens items too, so two tickets were stopped with everything green (PD-140255, PD-140451). Count failed proofs, once per version of the code.
- **92.** A rule that protects a person's decision must accept the decision once the person makes it: "a PR must be a draft" stopped the run from marking it ready, and then refused the PR the person had marked ready (PD-140255). Check who made the change, not only the state.
- **94.** (2026-12-05) A self-review that does not hold the repo review's rules lets their findings reach the person: names, comment length and a deferred callback acting on stale state were all findable before the push. Give the writer and the reviewer the repo's rule files, and break-check each new guard by removing it and watching a test fail. A test runner that only transpiles (Jest) is not a type check, and a mocked translator hides a missing parameter.
- **95.** (2026-12-17) A rule written for one route is not a rule: only the bug skill said to read a ticket's comments, so a fallback that fetched the description alone (the Jira CLI had failed) went through plan, reviews and a question round on a narrower ticket than the one filed. Put the reading in one command every route calls, let the command record what it read (`comments_read`, the count, the owner) and let the gates (`ask open`, `task approve`) refuse on that record, not on the prose. A fallback tool must come out as the same saved record as the primary one, or it is a second method that drifts; and a ticket assigned to someone else is raised from the same record before any work.
- **96.** (2026-12-18) A review that passes can still miss what a person finds, so make the record carry what the review cannot see: the commit it ran on (a later change makes it stale), its findings in words, and a check that every claim a comment or the PR text makes about another system was read in that system's code. Advice in a lessons file is not enforced; a refusal in `done` is.
- **97.** (2026-12-18) Merge-test before the PR, not after it: a branch is opened against the base as it is now, with `git merge-tree`, and refused with the conflicting files. A body that is rewritten on every push replaces its generated block and removes the old ones; replacing every match with the new block, or appending, leaves stale evidence for a reviewer to read.
- **98.** (2026-12-18) Read who owns the work before building it, not after: the ticket's assignee and the open PRs that name it or change the same files stop the build with a plain message, and only the person's own recorded words let it go on. A default in a question round is not their answer.
- **99.** (2026-12-18) Never promise what a pipeline will do: read the PR's checks and say which are skipped and why (a draft PR skips whole pipelines), or say they could not be read. A run that drops a unit of work on purpose needs a recorded drop with its reason, or the gate that tracks the work keeps demanding it.
- **100.** (2026-12-18) Take the person to ask from a field, not from prose: a ticket's text said "Chris Whitchurch", Jira has two Whitchurchs, and the reporter field was a third person (PD-141456). Read the reporter and creator by accountId, look a written name up and record it, show the person who is who, and draft the question (one concrete timeline example, the cost of the safe version, numbered options) for them to post: the plugin stays read-only on Jira.
